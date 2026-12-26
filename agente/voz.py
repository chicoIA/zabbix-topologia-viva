# SPDX-License-Identifier: AGPL-3.0-or-later
"""A voz no servidor (feature 014, RD-37): o motor do Hex (`hex service --embedded`), filho deste processo, transcreve a fala que a
página gravou. Ele só atende em 127.0.0.1, em porta sorteada e com um token que só o pai recebe, e a entrada padrão aberta é a vida
dele: fechou, ou o agente morreu, ele sai.

O que foi dito, o áudio e o token não vão para log nem para disco. Do que o motor escreve, só o código do erro chega ao log."""
import contextlib
import http.client
import io
import json
import logging
import os
import re
import subprocess
import threading
import time
import wave
from pathlib import Path

log = logging.getLogger("agente.voz")

IDIOMA = "pt"
TAXA = 16000  # quadros por segundo
MAX_S = 130  # de uma fala: os 2 minutos da página e uma folga
PRAZO_S = 80  # de uma fala, com a espera: cabe nos 90 s do PHP (ClienteAgente::TEMPO_LIMITE_VOZ_S)
ESPERA_S = 20  # dele, no máximo, pela fala de outra pessoa
SUBIR_S = 30  # até o motor dizer que está pronto: ele ainda não carregou o modelo
PREPARAR_S = 60  # de cada espera no preparo, que dá sinal de vida a cada 5 s mesmo baixando o modelo
DETECTOR_S = 20  # pelo detector de fala (1,2 MB), que o motor baixa por fora e ainda pode faltar quando o modelo fica pronto
DE_NOVO_S = 300  # entre uma tentativa que falhou e a seguinte
MORTES = 3  # do motor, sem transcrever nada entre elas, até parar de religar na hora: cada subida lê 740 MB e ocupa os núcleos dele
# Do motor, no máximo. Solto, ele abre uma linha de execução por núcleo, até 8, e elas esperam girando: em máquina disputada, uma fala de
# 14 s levou de 41 a 70 s e 140 s de processador. Preso a 4, 2 s. O servidor do Zabbix vem antes da voz. São os últimos núcleos, longe do
# 0, que costuma atender as interrupções da máquina.
NUCLEOS = 4
_URL = re.compile(r"http://127\.0\.0\.1:([0-9]{1,5})")
_CODIGO = re.compile(r"[a-z-]{1,40}")
# O ambiente do motor é mínimo: sem os tokens do agente, e sem as variáveis que fariam o Hex guardar áudio em disco
# (HEX_RETAIN_DICTATION_AUDIO, TRANSCRIBE_DUMP_DIR). O proxy e o espelho passam, porque é ele quem baixa o modelo.
_PASSAM = ("PATH", "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy", "HF_ENDPOINT")
_DOENTE = {"service-gone", "model-load-failed"}  # o motor responde, mas não transcreve mais nada: só um novo resolve
_FRASES = {"voz_ocupada": "o motor de voz está com outra fala", "voz_preparando": "o motor de voz ainda está subindo",
           "voz_indisponivel": "o motor de voz falhou"}


class Recusa(Exception):
    """A fala não virou texto: o status HTTP e o código do contrato, com uma frase fixa."""

    def __init__(self, status: int, codigo: str, detalhe: str = ""):
        super().__init__(detalhe or _FRASES[codigo])
        self.status, self.codigo = status, codigo


def _codigo(valor) -> str:
    """O código de erro do motor, para o log. O que não tem cara de código não passa: podia ser a fala."""
    return valor if isinstance(valor, str) and _CODIGO.fullmatch(valor) else "erro"


def quadros(audio: bytes) -> int:
    """Quantos quadros tem a fala. Levanta `Recusa` se ela não é WAV PCM de 16 bits, mono, de 16 kHz, se veio cortada ou se é longa."""
    try:
        with wave.open(io.BytesIO(audio)) as w:
            formato, total = (w.getnchannels(), w.getsampwidth(), w.getframerate()), w.getnframes()
            inteira = formato == (1, 2, TAXA) and len(w.readframes(total)) == 2 * total
    except (wave.Error, EOFError, ValueError, RuntimeError):  # o que a biblioteca levanta com um cabeçalho torto
        inteira = False
    if not inteira:
        raise Recusa(400, "pedido_invalido", "o áudio tem de ser WAV PCM de 16 bits, mono, de 16 kHz")
    if total > MAX_S * TAXA:
        raise Recusa(400, "audio_longo", f"a fala passa de {MAX_S} s")
    return total


class Motor:
    """O filho e a linha de execução que cuida dele. `situacao` é o `voz` do estado da conversa: `preparando`, `pronta` ou
    `indisponivel`."""

    def __init__(self, comando: str, modelo: str, pasta: str):
        self._comando, self._modelo, self._pasta = comando, modelo, pasta
        self.situacao = "preparando"
        self._filho, self._porta, self._token, self._mortes = None, 0, "", 0
        self._vez, self._fim = threading.Lock(), threading.Event()
        threading.Thread(target=self._cuidar, daemon=True).start()

    # ---- A vida do filho, na linha de execução dela: o agente nunca espera por ela, nem cai com ela. ----

    def _cuidar(self) -> None:
        """Sobe, prepara e, quando o motor morre, sobe de novo. Não espera a fala seguinte para isso: com a voz fora, a página usa a do
        navegador, e a fala que traria o motor de volta nunca chegaria. O que morre sem transcrever nada, vez após vez, espera como o
        que não subiu."""
        antes = None
        # O motor herda os dois: poucos núcleos, para sobrar máquina, e prioridade baixa, para o mapa passar na frente. No Linux eles valem
        # só para esta linha de execução; no macOS, que não tem o primeiro, o segundo valeria para o agente inteiro.
        if hasattr(os, "sched_setaffinity"):
            with contextlib.suppress(OSError):
                os.nice(10)
                os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[-NUCLEOS:])
        log.info("preparando a voz: o modelo que faltar em %s é baixado agora", os.path.join(self._pasta, "models"))
        while not self._fim.is_set():
            if antes is None:  # de novo, depois de falhar, segue "indisponivel": "preparando" desligaria o Falar de quem usa o do navegador
                self.situacao = "preparando"
            motivo = self._subir() or self._preparar() or self._detector()
            if motivo is None:
                self.situacao, antes = "pronta", None
                log.info("voz pronta, modelo %s", self._modelo)
                codigo = self._filho.wait()
                self._mortes += 1
                if self._mortes < MORTES and not self._fim.is_set():
                    self._largar()
                    log.warning("o motor de voz saiu com código %s: subindo de novo", codigo)
                    continue
                motivo = f"o motor saiu {self._mortes} vezes sem transcrever nenhuma fala, a última com código {codigo}"
            self._largar()
            self.situacao = "indisponivel"
            if motivo != antes and not self._fim.is_set():  # sem internet, o mesmo aviso sairia a cada tentativa
                log.error("sem voz no servidor: %s; tento de novo a cada %d s", motivo, DE_NOVO_S)
                antes = motivo
            self._fim.wait(DE_NOVO_S)

    def _subir(self) -> str | None:
        """Um filho novo, ouvindo. Devolve por que não deu, ou None."""
        ambiente = {nome: os.environ[nome] for nome in _PASSAM if nome in os.environ}
        # Tudo o que ele guarda fica na pasta dele: o resto do container é só de leitura.
        ambiente |= {"HEX_APPLICATION_SUPPORT_DIR": self._pasta, "HOME": self._pasta, "TMPDIR": self._pasta}
        try:
            os.makedirs(self._pasta, exist_ok=True)
            filho = self._filho = subprocess.Popen([self._comando, "service", "--embedded"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                   stderr=subprocess.DEVNULL, env=ambiente, cwd=self._pasta)
        except FileNotFoundError:
            return "o executável do VOZ_COMANDO não foi encontrado (a imagem do alvo voz o traz)"
        except OSError as e:
            return f"não consegui executar o motor ({type(e).__name__})"
        # Se a memória acaba, o sistema mata o motor, que sobe de novo, e não o agente, que é o mapa.
        with contextlib.suppress(OSError), open(f"/proc/{filho.pid}/oom_score_adj", "w", encoding="ascii") as pontos:  # só no Linux
            pontos.write("1000")
        relogio = threading.Timer(SUBIR_S, filho.kill)  # quem não diz nada é morto, e a leitura abaixo acaba
        relogio.start()
        linha = filho.stdout.readline(16384)
        relogio.cancel()
        try:
            pronto = json.loads(linha)
            url = _URL.fullmatch(pronto["url"])
            if pronto["type"] != "ready" or pronto["pid"] != filho.pid or not url or not re.fullmatch(r"[!-~]{1,512}", pronto["token"]):
                raise ValueError
        except (ValueError, LookupError, TypeError):
            return "o motor não subiu"
        self._porta, self._token = int(url[1]), pronto["token"]
        return None

    def _preparar(self) -> str | None:
        """O modelo no disco, conferido e carregado: segundos, ou minutos se o motor tiver de baixá-lo. Devolve como o `_subir`."""
        codigo = "sem-resposta"
        try:
            with self._pedir(f"/models/{self._modelo}/prepare?language={IDIOMA}", b"", PREPARAR_S) as resposta:
                if resposta.status != 200:
                    codigo = json.loads(resposta.read(4096))["code"]
                else:
                    for linha in resposta:  # SSE: o andamento e, no fim, `ok` ou `error`
                        evento = json.loads(linha[5:]) if linha.startswith(b"data:") else {}
                        if evento.get("type") == "ok":
                            return None
                        if evento.get("type") == "error":
                            codigo = evento["error"]["code"]
        except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError, AttributeError):
            pass
        return f"o modelo {self._modelo} não ficou pronto ({_codigo(codigo)})"

    def _detector(self) -> str | None:
        """Espera o arquivo com que o motor separa fala de ruído. Sem ele o motor transcreve assim mesmo, ruído vira frase, e a página a
        envia sozinha: melhor sem voz no servidor. Devolve como o `_subir`."""
        modelos, prazo = Path(self._pasta, "models"), time.monotonic() + DETECTOR_S
        while not any(modelos.glob("silero-vad*.gguf")):
            if time.monotonic() > prazo or self._fim.wait(0.2):
                return f"o silero-vad*.gguf, que separa fala de ruído, não chegou a {modelos}"
        return None

    def _largar(self) -> None:
        """Encerra o filho: fechar a entrada dele é o pedido, e quem não sai em 3 s é morto."""
        filho = self._filho
        if filho is None:
            return
        filho.stdin.close()
        try:
            filho.wait(3)
        except subprocess.TimeoutExpired:
            filho.kill()
            filho.wait()
        filho.stdout.close()

    def fechar(self) -> None:
        self._fim.set()
        self._largar()

    # ---- A fala. ----

    @contextlib.contextmanager
    def _pedir(self, caminho: str, corpo: bytes, limite: float):
        # http.client, e não urllib: sem proxy do ambiente e sem seguir redirecionamento.
        conexao = http.client.HTTPConnection("127.0.0.1", self._porta, timeout=limite)
        with contextlib.closing(conexao):
            conexao.request("POST", caminho, corpo, {"Authorization": f"Bearer {self._token}", "Content-Type": "audio/wav"})
            yield conexao.getresponse()

    def transcrever(self, audio: bytes) -> str:
        """O texto de uma fala, vazio se ninguém falou. Uma por vez: o motor é um só, e cada fala usa todos os núcleos dele."""
        if not quadros(audio):
            return ""
        prazo = time.monotonic() + PRAZO_S
        if not self._vez.acquire(timeout=ESPERA_S):
            raise Recusa(503, "voz_ocupada")
        try:
            if self.situacao != "pronta":
                raise Recusa(503, f"voz_{self.situacao}")
            with self._pedir(f"/transcriptions?model={self._modelo}&language={IDIOMA}", audio, prazo - time.monotonic()) as resposta:
                dito = json.loads(resposta.read())
            if resposta.status == 200:
                self._mortes = 0
                return dito["transcript"].strip()
            codigo = _codigo(dito["code"])
            log.warning("a transcrição falhou (%s)", codigo)
            if codigo in _DOENTE:
                self._filho.kill()
        except TimeoutError:  # ele segue na fala que ninguém mais espera, e prenderia as seguintes: morre, e `_cuidar` sobe outro
            log.warning("a fala não ficou pronta em %d s: o motor de voz foi encerrado", PRAZO_S)
            self._mortes = 0  # quem o encerra é o agente: ele está bom, e a fala curta de outra pessoa ainda passa
            self._filho.kill()
        except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError, AttributeError) as e:
            log.warning("a transcrição falhou (%s)", type(e).__name__)  # só o tipo: o texto do erro pode trazer a resposta
        finally:
            self._vez.release()
        raise Recusa(503, "voz_indisponivel")


def criar(cfg):
    """O motor pedido em VOZ_PROVEDOR, já subindo em outra linha de execução, ou None."""
    if cfg.voz_provedor != "hex":
        return None
    # O motor roda dentro da pasta dele: um DADOS_DIR relativo, ali, seria outra pasta.
    return Motor(cfg.voz_comando, cfg.voz_modelo, os.path.abspath(os.path.join(cfg.dados_dir, "voz")))
