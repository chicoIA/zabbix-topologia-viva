# SPDX-License-Identifier: AGPL-3.0-or-later
"""HTTP do agente e laço de leitura. Rotas em _reversa_sdd/contratos/http-agente.md."""
import hmac
import json
import logging
import os
import re
import signal
import sqlite3
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote

from . import banco, coleta, config, correlacao, estado, ia, investigador, relatorio, zabbix

log = logging.getLogger("agente.servidor")
IDADE_MAXIMA_S = 300
# Formatos da entrada, os mesmos que o PHP confere antes de chamar (actions/TopologiaVivaDados.php).
_MAPA = re.compile(r"[A-Za-z0-9:_.-]{1,64}")
_HOST = re.compile(r"[0-9]{1,20}")
_SALTOS = re.compile(r"[1-4]")
_LIGACAO = re.compile(r"lig:[0-9a-f]{12}")
_RAIZ_LIGACAO = "/api/v1/ligacao/"


def _pedido(caminho: str, consulta: dict):
    """Rota → (função de `correlacao`, argumentos). None se a rota não existe; argumentos None se a entrada não
    vale. Parâmetro repetido não vale, e o que a rota não conhece é ignorado."""
    def um(nome: str, formato, padrao: str = "") -> str | None:
        valores = consulta.get(nome, [padrao])
        return valores[0] if len(valores) == 1 and formato.fullmatch(valores[0]) else None

    if caminho == "/api/v1/topologia":
        mapa = um("mapa", _MAPA, "todos")
        return correlacao.topologia, None if mapa is None else (mapa,)
    if caminho == "/api/v1/vizinhanca":
        host, saltos = um("host", _HOST), um("saltos", _SALTOS, "1")
        return correlacao.vizinhanca, None if host is None or saltos is None else (host, int(saltos))
    if caminho == "/api/v1/mapas":
        return correlacao.lista_de_mapas, ()
    if caminho.startswith(_RAIZ_LIGACAO):
        ident = caminho[len(_RAIZ_LIGACAO):]
        return correlacao.ligacao, (ident,) if _LIGACAO.fullmatch(ident) else None
    return None


class Manipulador(BaseHTTPRequestHandler):
    server_version, sys_version = "agente", ""

    def do_GET(self):
        caminho, _, consulta = self.path.partition("?")
        if caminho == "/saude":
            return self._saude()
        if not self._autorizado():
            return self._erro(401, "nao_autorizado", "token ausente ou inválido")
        if caminho == "/api/v1/coleta":  # feature 004: a escada não passa pelo recorte de mapas
            return self._coleta()
        pedido = _pedido(unquote(caminho), parse_qs(consulta, keep_blank_values=True))
        if pedido is None:
            return self._erro(404, "nao_encontrado", "rota desconhecida")
        funcao, argumentos = pedido
        # O detalhe é sempre frase fixa: o que veio no pedido não volta na resposta (RD-27).
        if argumentos is None:
            return self._erro(400, "pedido_invalido", "parâmetro ausente ou fora do formato")
        resultado = self.server.coletor.resultado  # leitura velha continua servindo: a tela avisa pelo `gerado_em`
        if resultado is None:
            return self._erro(503, "sem_dados", "nenhuma leitura completa ainda")
        corpo = funcao(resultado, *argumentos)
        if corpo is None:
            return self._erro(404, "nao_encontrado", "não existe nesta leitura")
        self._json(200, corpo)

    def send_error(self, codigo, *_):
        """Por aqui passa tudo o que a biblioteca recusa sozinha; ela responderia em HTML, repetindo o pedido
        (RD-27). Método sem `do_*` (501) é rota que não existe, com o token conferido antes, como no GET. O resto
        é pedido malformado: linha torta, cabeçalho demais, URL grande demais."""
        if codigo != HTTPStatus.NOT_IMPLEMENTED:
            return self._erro(400, "pedido_invalido", "pedido malformado")
        if not self._autorizado():
            return self._erro(401, "nao_autorizado", "token ausente ou inválido")
        self._erro(404, "nao_encontrado", "rota desconhecida")

    def _autorizado(self) -> bool:
        recebido = self.headers.get("Authorization", "")
        return hmac.compare_digest(recebido.encode(), f"Bearer {self.server.token}".encode())

    def _saude(self):
        leitura = self.server.coletor.leitura
        if leitura is None:
            return self._erro(503, "sem_dados", "nenhuma leitura completa ainda")
        idade = int(time.time() - leitura.lido_em)
        if idade > IDADE_MAXIMA_S:
            return self._erro(503, "sem_dados", f"última leitura há {idade} s")
        corpo = {"ok": True, "idade_s": idade, "hosts": len(leitura.hosts), "ia": "nenhum"}
        if self.server.investigador:  # o provedor em uso ou `indisponivel`, e as contagens do último ciclo dele
            corpo.update(ia=self.server.investigador.situacao, investigador=self.server.investigador.contadores)
        self._json(200, corpo)

    def _coleta(self):
        """Feature 004: a escada de coleta. A lógica é toda de `coleta.resposta`."""
        coletor = self.server.coletor
        leitura, resultado = coletor.leitura, coletor.resultado
        if leitura is None or resultado is None:
            return self._erro(503, "sem_dados", "nenhuma leitura completa ainda")
        vazias = getattr(coletor._ciclo, "vazias", None)  # a contagem de coletas LLDP vazias mora no Ciclo
        self._json(200, coleta.resposta(resultado, leitura, vazias))

    def _json(self, codigo: int, corpo: dict):
        dados = json.dumps(corpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        if self.command != "HEAD":  # resposta a HEAD não leva corpo
            self.wfile.write(dados)

    def _erro(self, codigo: int, erro: str, detalhe: str):
        self._json(codigo, {"erro": erro, "detalhe": detalhe})

    def log_message(self, *args):  # sem log de acesso: o healthcheck bate a cada 30 s
        pass


def criar(coletor, cfg, investigador=None) -> ThreadingHTTPServer:
    servidor = ThreadingHTTPServer(("", cfg.porta), Manipulador)
    servidor.coletor, servidor.token, servidor.investigador = coletor, cfg.agente_token, investigador
    return servidor


class Ciclo:
    """O funil depois de cada leitura boa. Ciclo de estrutura refaz as ligações, com a memória e as decisões do
    SQLite e as propostas do investigador; ciclo de estado só recalcula estados sobre as ligações que já existem,
    a não ser que a mesa tenha decidido algo (RF-10) ou o investigador tenha proposto algo desde o último ciclo."""

    def __init__(self, con, investigador=None):
        self._con, self._estrutura, self._decisoes = con, None, []
        self.vazias = {}  # feature 004: coletas LLDP vazias seguidas, por host (coleta.contar_vazias)
        self._investigador, self._propostas = investigador, ()

    def _banco(self, funcao, *args, falta=None):
        """A memória é reforço, não pré-requisito do mapa (RF-09): se o SQLite falhar, o ciclo segue sem ela.
        O texto do erro fica fora do log (RD-26)."""
        try:
            return funcao(self._con, *args)
        except sqlite3.Error as e:
            log.error("banco falhou (%s): o ciclo segue sem ele", type(e).__name__)
            return falta

    def __call__(self, leitura, refazer: bool):
        inicio = time.monotonic()
        estrutura, decisoes = self._estrutura, self._banco(banco.decisoes, falta=self._decisoes)
        # RF-10: decisão nova refaz as ligações já neste ciclo, com a leitura que há, sem esperar a de estrutura.
        # As propostas chegam por referência, da linha do investigador: o ciclo nunca espera a IA.
        propostas = self._investigador.propostas if self._investigador else ()
        refeita = refazer or estrutura is None or decisoes != self._decisoes or propostas != self._propostas
        if refeita:
            lembradas = self._banco(banco.lembrar, leitura.agora, falta=())
            estrutura = correlacao.estruturar(leitura, lembradas, decisoes, propostas)
        resultado = estado.calcular(estrutura, leitura)
        if refeita:  # só agora: se o estado falhar, memória e ligações continuam as do resultado que está no ar
            self._banco(banco.guardar_provas, estrutura.memoraveis, leitura.agora)
            self._banco(banco.esquecer, estrutura.esquecer)
            self._estrutura, self._decisoes, self._propostas = estrutura, decisoes, propostas
            self.vazias = coleta.contar_vazias(leitura, self.vazias)
            if refazer and self._investigador:  # estrutura recém-lida: é a hora de investigar, em outra linha
                self._investigador.avisar(leitura, lembradas, decisoes)
        r = relatorio.resumo(resultado)  # só contagens: nome nenhum vai para o log (RD-26)
        por_fonte = " ".join(f"{fonte}={n}" for fonte, n in r["por_fonte"].items()) or "nenhuma"
        log.info("ciclo de %s: %d hosts, %d com vizinhança, %d só gerência, ligações por fonte: %s, %d conflitos, %.2f s",
                 "estrutura" if refeita else "estado", r["hosts"], r["com_vizinhanca"], r["so_gerencia"], por_fonte,
                 r["conflitos"], time.monotonic() - inicio)
        return resultado


def laco(coletor, intervalo_s: int):
    while True:
        coletor.passo()
        time.sleep(intervalo_s)


def ligar_investigador(cfg, caminho: str):
    """Feature 005: o investigador na linha de execução dele, com conexão própria ao banco, ou None sem provedor.
    Nada aqui derruba o agente: com a IA fora, o mapa é o das regras."""
    provedor = ia.criar(cfg)
    if provedor is None:
        return None
    try:
        detetive = investigador.Investigador(provedor, banco.abrir(caminho), cfg)
    except (OSError, ValueError) as e:  # arquivo de prompts ilegível
        log.error("investigador desligado: %s", e)
        return None
    threading.Thread(target=detetive.laco, daemon=True).start()
    return detetive


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cfg = config.carregar()
        api = zabbix.Amostra(cfg.amostra) if cfg.amostra else zabbix.Zabbix(cfg.zabbix_url, cfg.zabbix_token, cfg.ca)
        caminho = os.path.join(cfg.dados_dir, "agente.sqlite")
        con = banco.abrir(caminho)
    except (config.ErroConfig, OSError, ValueError) as e:
        print(f"agente: {e}", file=sys.stderr)
        return 2
    detetive = ligar_investigador(cfg, caminho)
    coletor = zabbix.Coletor(api, cfg, ciclo=Ciclo(con, detetive))
    threading.Thread(target=laco, args=(coletor, cfg.ciclo_estado_s), daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # o docker stop não espera 10 s
    servidor = criar(coletor, cfg, detetive)
    log.info("ouvindo na porta %d, modo %s, ia %s", cfg.porta, "amostra" if cfg.amostra else "zabbix",
             detetive.situacao if detetive else "nenhum")
    servidor.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
