# SPDX-License-Identifier: AGPL-3.0-or-later
"""HTTP do agente e laço de leitura. Rotas em _reversa_sdd/contratos/http-agente.md."""
import base64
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
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote

from . import (banco, coleta, config, conversa, correlacao, estado, guardados, ia, investigador, mcp, mesa, provas, relatorio, trafego, voz,
               zabbix)

log = logging.getLogger("agente.servidor")
IDADE_MAXIMA_S = 300
TEMPO_LIMITE_S = 10  # de cada espera na conexão: o PHP manda o pedido inteiro de uma vez
MAX_CORPO = 2 * 1024 * 1024  # do pedido da mesa e da conversa: o maior leva os hostids que um usuário comum enxerga
MAX_MCP = 64 * 1024  # do pedido de um cliente MCP
MAX_VOZ = 6 * 1024 * 1024  # de uma fala: 2 min 10 s de WAV são 4,2 MB, e um terço a mais em base64
MAX_COPIA = 32 * 1024 * 1024  # da cópia a restaurar (RD-40): até 12 MB de texto, dentro de um JSON em que cada aspa vira duas letras
_ROTA_MESA, _ROTA_CONVERSA, _ROTA_VOZ, _ROTA_MCP = "/api/v1/a2ui", "/api/v1/conversa", "/api/v1/voz", "/mcp"
_ROTA_POSICAO, _ROTA_COPIA = "/api/v1/posicao", "/api/v1/copia"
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
    if caminho == "/api/v1/tags":
        return correlacao.lista_de_tags, ()
    if caminho.startswith(_RAIZ_LIGACAO):
        ident = caminho[len(_RAIZ_LIGACAO):]
        return correlacao.ligacao, (ident,) if _LIGACAO.fullmatch(ident) else None
    return None


class Manipulador(BaseHTTPRequestHandler):
    server_version, sys_version = "agente", ""
    # Conexão que para no meio do pedido (ou que nem o começa, e para isso não precisa de token) é fechada, sem
    # resposta: sem o limite, cada uma prenderia uma linha de execução até o cliente desistir.
    timeout = TEMPO_LIMITE_S

    def do_GET(self):
        caminho, _, consulta = self.path.partition("?")
        if caminho == "/saude":
            return self._saude()
        if caminho == _ROTA_MCP:
            return self._so_post()
        if not self._autorizado():
            return self._erro(401, "nao_autorizado", "token ausente ou inválido")
        if caminho == "/api/v1/coleta":  # feature 004: a escada não passa pelo recorte de mapas
            return self._coleta()
        if caminho == "/api/v1/trafego":
            return self._trafego(parse_qs(consulta, keep_blank_values=True))
        if caminho == _ROTA_POSICAO:
            return self._posicao(parse_qs(consulta, keep_blank_values=True))
        if caminho == _ROTA_COPIA:
            return self._copia()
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

    def do_POST(self):
        """Feature 006: `POST /api/v1/a2ui`, a mesa, com a lógica toda em `mesa.atender`. A feature 009 soma a conversa
        e o `/mcp`, que tem token próprio. Em outro caminho a rota não existe, com o token conferido antes, como nos
        demais métodos (`send_error`)."""
        if self.path == _ROTA_MCP:
            return self._mcp()
        if not self._autorizado():
            return self._erro(401, "nao_autorizado", "token ausente ou inválido")
        if self.path == _ROTA_CONVERSA:
            return self._conversa()
        if self.path == _ROTA_VOZ:
            return self._voz()
        if self.path == _ROTA_POSICAO:
            return self._guardar(self._salvar_posicao, MAX_CORPO)
        if self.path == _ROTA_COPIA:
            return self._guardar(self._restaurar, MAX_COPIA)
        if self.path != _ROTA_MESA:
            return self._erro(404, "nao_encontrado", "rota desconhecida")
        pedido = self._corpo(MAX_CORPO)
        coletor = self.server.coletor
        leitura, resultado = coletor.leitura, coletor.resultado
        if leitura is None or resultado is None:
            return self._erro(503, "sem_dados", "nenhuma leitura completa ainda")
        try:
            with self.server.trava:  # uma ação por vez: duas pessoas podem decidir a mesma ligação ao mesmo tempo
                con = self.server.con
                gravadas = con.total_changes
                envelopes = mesa.atender(pedido, resultado, leitura, con,
                                         getattr(coletor._ciclo, "vazias", None), self.server.investigador)
                if con.total_changes != gravadas:
                    # Decisão, ou mapa guardado ou apagado: o funil roda antes da resposta, porque ao recebê-la a
                    # tela busca o mapa de novo (`tv:mesa-decidiu`) e traria o resultado de antes da decisão.
                    # ponytail: roda dentro do pedido, que o PHP espera por 20 s. Se o funil da rede real chegar
                    # perto disso, acordar o laço e responder sem esperar.
                    coletor.refazer()
                    self.server.padroes = banco.posicoes(con)  # o mapa apagado leva o padrão dele (RD-39)
        except mesa.Recusa:  # frase fixa: o que veio no pedido não volta na resposta (RD-27)
            return self._erro(400, "pedido_invalido", "pedido fora do contrato da mesa")
        except Exception as e:  # o texto do erro pode trazer nome vindo da rede (RD-26): só o tipo e o lugar
            onde = traceback.extract_tb(e.__traceback__)[-1]
            log.error("mesa falhou (%s em %s:%d)", type(e).__name__, os.path.basename(onde.filename), onde.lineno)
            return self._erro(500, "erro_interno", "a mesa não conseguiu montar a resposta")
        self._json(200, envelopes)

    def do_DELETE(self):
        """Só existe para o `/mcp` responder 405: é com DELETE que um cliente MCP encerra a sessão de protocolo, que
        aqui não há. Fora dele é método sem rota, como os outros."""
        if self.path.partition("?")[0] == _ROTA_MCP:
            return self._so_post()
        self.send_error(HTTPStatus.NOT_IMPLEMENTED)

    def _so_post(self):
        self._json(405, {"erro": "metodo_nao_permitido", "detalhe": "esta rota só atende POST"}, {"Allow": "POST"})

    def _tamanho(self) -> int:
        try:
            return int(self.headers.get("Content-Length", ""))
        except ValueError:
            return 0

    def _corpo(self, maximo: int):
        """O corpo do pedido, lido como JSON, ou None: sem tamanho, grande demais, JSON torto ou fundo demais."""
        tamanho = self._tamanho()
        try:
            if 0 < tamanho <= maximo:
                return json.loads(self.rfile.read(tamanho))
            if maximo < tamanho <= MAX_CORPO:
                self.rfile.read(tamanho)  # lido e jogado fora: fechar com o corpo por ler pode cortar a recusa no caminho
        except (ValueError, RecursionError):
            pass
        return None

    def _conversa(self):
        """Feature 009: `POST /api/v1/conversa` (roadmap, 5.2). A mesma trava da mesa, e o funil roda antes da resposta
        quando a conversa escreveu decisões: ao recebê-la, a página busca o mapa de novo."""
        pedido = self._corpo(MAX_CORPO)
        coletor = self.server.coletor
        if coletor.leitura is None or coletor.resultado is None:
            return self._erro(503, "sem_dados", "nenhuma leitura completa ainda")
        try:
            with self.server.trava:
                con = self.server.con
                diario = banco.versao(con)  # e não as linhas escritas: guardar o acesso de um agente não muda o mapa
                try:
                    estado_ = self.server.conversa.atender(pedido)
                finally:  # correção já gravada vale mesmo que o resto do pedido falhe
                    if banco.versao(con) != diario:
                        coletor.refazer()
        except mesa.Recusa:  # frase fixa: o que veio no pedido não volta na resposta (RD-27)
            return self._erro(400, "pedido_invalido", "pedido fora do contrato da conversa")
        except Exception as e:  # o texto do erro pode trazer nome vindo da rede (RD-26): só o tipo e o lugar
            onde = traceback.extract_tb(e.__traceback__)[-1]
            log.error("conversa falhou (%s em %s:%d)", type(e).__name__, os.path.basename(onde.filename), onde.lineno)
            return self._erro(500, "erro_interno", "a conversa não conseguiu montar a resposta")
        self._json(200, estado_)

    def _voz(self):
        """Feature 014: `POST /api/v1/voz`, a fala gravada na página, em WAV e base64 → o texto dela. Fora da trava: só espera quem
        falou, e o mapa e a conversa dos outros seguem. Também não depende de leitura do Zabbix."""
        pedido, motor = self._corpo(MAX_VOZ), self.server.motor
        if motor is None:
            return self._erro(503, "voz_nenhuma", "este agente está sem o motor de voz")
        try:
            return self._json(200, {"texto": motor.transcrever(base64.b64decode(pedido["audio"], validate=True))})
        except voz.Recusa as e:
            return self._erro(e.status, e.codigo, str(e))
        except (ValueError, LookupError, TypeError):  # sem corpo, sem `audio` ou fora do base64
            return self._erro(400, "pedido_invalido", "pedido fora do contrato da voz")

    def _mcp(self):
        """Features 009 e 012: `POST /mcp` (roadmap da 009, 5.3), para o agente que a pessoa usa na máquina dela. O token é o
        do acesso que ela gerou no painel; o do agente do mapa não vale aqui. Nenhum navegador fala com esta rota: com
        `Origin`, é recusa."""
        if self.headers.get("Origin") is not None:
            return self._erro(403, "proibido", "esta rota não atende navegador")
        recebido = self.headers.get("Authorization", "")
        with self.server.trava:
            dono = self.server.conversa.do_token(recebido[7:]) if recebido.startswith("Bearer ") else None
        if dono is None:
            return self._erro(401, "nao_autorizado", "token de acesso ausente, inválido ou vencido")
        grande, pedido = self._tamanho() > MAX_MCP, self._corpo(MAX_MCP)
        if grande:
            return self._erro(413, "pedido_invalido", "corpo maior que 64 KiB")
        if pedido is None:
            return self._json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
        try:
            with self.server.trava:  # uma ação por vez, como na mesa
                # O token é conferido de novo na hora de executar: o acesso pode ter sido encerrado enquanto o corpo chegava.
                status, corpo = mcp.atender(pedido, self.headers, lambda nome, argumentos: self.server.conversa.pelo_cliente(
                    self.server.conversa.do_token(recebido[7:]), nome, argumentos))
        except Exception as e:  # idem: só o tipo e o lugar
            onde = traceback.extract_tb(e.__traceback__)[-1]
            log.error("mcp falhou (%s em %s:%d)", type(e).__name__, os.path.basename(onde.filename), onde.lineno)
            return self._json(500, {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": "Internal error"}})
        if corpo is None:  # notificação: aceita, sem corpo
            self.send_response(status)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        self._json(status, corpo)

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
        self._json(200, coleta.resposta(resultado, leitura, vazias, bool(self.server.investigador)))

    def _trafego(self, consulta: dict):
        """Feature 015: o que uma pessoa associou a uma porta (RD-38), para o módulo, que é quem lê o Zabbix."""
        host, porta = (valores[0] if len(valores := consulta.get(nome, [])) == 1 else "" for nome in ("host", "porta"))
        if not _HOST.fullmatch(host) or not 0 < len(porta) <= trafego.MAX_PORTA:
            return self._erro(400, "pedido_invalido", "parâmetro ausente ou fora do formato")
        leitura = self.server.coletor.leitura
        if leitura is None:
            return self._erro(503, "sem_dados", "nenhuma leitura completa ainda")
        with self.server.trava:
            decisoes = banco.decisoes(self.server.con)
        self._json(200, trafego.da_porta(decisoes, self._visoes(leitura).get(host, [host]), porta))

    def _posicao(self, consulta: dict):
        """Feature 018: a posição padrão de um mapa (RD-39), para o módulo, que tira dela o que a pessoa não enxerga."""
        mapa = consulta.get("mapa", ["todos"])
        if len(mapa) != 1 or not _MAPA.fullmatch(mapa[0]):
            return self._erro(400, "pedido_invalido", "parâmetro ausente ou fora do formato")
        # Da memória, sem a trava: o módulo pergunta a cada leitura do mapa, e quem procura item no Zabbix a segura por segundos.
        self._json(200, self.server.padroes.get(mapa[0]) or {"em": 0, "nome": "", "lugares": {}})

    def _copia(self):
        """Feature 018: a cópia do que as pessoas definiram (RD-40), para baixar. Vai como texto, que ninguém no caminho abre: o PHP
        devolveria `[]` no lugar de cada `{}`, e a restauração recusaria o arquivo."""
        leitura = self.server.coletor.leitura
        if leitura is None:
            return self._erro(503, "sem_dados", "nenhuma leitura completa ainda")
        with self.server.trava:
            tabelas = banco.das_pessoas(self.server.con)
        try:
            copia = guardados.exportar(tabelas, leitura, self.server.coletor.api)
        except guardados.Recusa as e:
            return self._erro(400, "copia_recusada", str(e))
        self._json(200, {"criada_em": copia["criada_em"], "copia": json.dumps(copia, ensure_ascii=False)})

    def _guardar(self, fazer, maximo: int):
        """As duas escritas da 018. O módulo já conferiu que é Super Admin, e diz quem é."""
        pedido = self._corpo(maximo)
        if self.server.coletor.leitura is None or self.server.coletor.resultado is None:
            return self._erro(503, "sem_dados", "nenhuma leitura completa ainda")
        try:
            quem = pedido["usuario"]
            if not all(isinstance(quem[campo], str) and quem[campo] for campo in ("id", "nome")):
                raise ValueError
            with self.server.trava:
                corpo = fazer(pedido, quem)
                self.server.padroes = banco.posicoes(self.server.con)
        except guardados.Recusa as e:  # frase fixa, feita para a pessoa
            return self._erro(400, "copia_recusada", str(e))
        except (KeyError, TypeError, ValueError):
            return self._erro(400, "pedido_invalido", "pedido fora do contrato")
        except Exception as e:  # o texto do erro pode trazer nome vindo da rede (RD-26): só o tipo e o lugar
            onde = traceback.extract_tb(e.__traceback__)[-1]
            log.error("guardar falhou (%s em %s:%d)", type(e).__name__, os.path.basename(onde.filename), onde.lineno)
            return self._erro(500, "erro_interno", "não foi possível guardar")
        if corpo is None:
            return self._erro(404, "nao_encontrado", "não existe nesta leitura")
        self._json(200, corpo)

    def _salvar_posicao(self, pedido: dict, quem: dict) -> dict | None:
        """RD-39: troca a posição padrão de um mapa que existe, ou a tira, com `lugares` nulo."""
        mapa, lugares = pedido["mapa"], pedido["lugares"]
        if not isinstance(mapa, str) or not (lugares is None or (lugares and guardados.lugares_validos(lugares))):
            raise ValueError
        if mapa not in guardados.DA_REDE_INTEIRA and not any(m["id"] == mapa for m in self.server.coletor.resultado.mapas):
            return None
        return {"em": banco.guardar_posicao(self.server.con, mapa, lugares, quem["id"], quem["nome"], int(time.time()))}

    def _restaurar(self, pedido: dict, quem: dict) -> dict:
        """RD-40: confere a cópia e diz o que ela traz; com `confirmar`, guarda a de antes e põe esta no lugar."""
        coletor, con = self.server.coletor, self.server.con
        try:
            copia = json.loads(pedido["copia"])
        except (ValueError, RecursionError):
            raise guardados.Recusa("Este arquivo não é uma cópia da Topologia Viva.") from None
        prontas, resumo = guardados.preparar(copia, coletor.leitura, coletor.api)
        if pedido.get("confirmar") is not True:
            return {"resumo": resumo}
        try:
            guardados.guardar(guardados.exportar(banco.das_pessoas(con), coletor.leitura, coletor.api), self.server.copias,
                              time.strftime("antes-de-restaurar-%Y-%m-%d-%H%M%S-") + f"{time.time_ns() % 10 ** 9:09d}")
        except OSError:
            raise guardados.Recusa("O agente não conseguiu guardar a cópia do que há hoje, e por isso nada foi mudado. "
                                   "Veja o espaço e a permissão da pasta de dados dele.") from None
        banco.trocar_das_pessoas(con, prontas, int(time.time()))
        self.server.conversa.esquecer_rascunhos()
        coletor.refazer()
        log.info("cópia restaurada")
        return {"resumo": resumo, "restaurada": True}

    def _visoes(self, leitura) -> dict:
        """As visões de cada equipamento (RD-02), montadas uma vez por leitura."""
        if self.server.visoes[0] is not leitura:
            self.server.visoes = (leitura, provas.visoes(leitura))
        return self.server.visoes[1]

    def _json(self, codigo: int, corpo, mais=None):
        # Meio par substituto, de um emoji cortado na resposta da IA ou no `id` de um cliente MCP, não tem UTF-8:
        # sem a troca a resposta nem saía, e a conexão fechava muda.
        dados = json.dumps(corpo, ensure_ascii=False).encode(errors="replace")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        for nome, valor in (mais or {}).items():
            self.send_header(nome, valor)
        self.end_headers()
        if self.command != "HEAD":  # resposta a HEAD não leva corpo
            self.wfile.write(dados)

    def _erro(self, codigo: int, erro: str, detalhe: str):
        self._json(codigo, {"erro": erro, "detalhe": detalhe})

    def log_message(self, *args):  # sem log de acesso: o healthcheck bate a cada 30 s
        pass


def criar(coletor, cfg, investigador=None, con=None, provedor=None, motor=None) -> ThreadingHTTPServer:
    """`con` é a conexão da mesa com o banco (feature 006), só dela: a do ciclo é de outra linha de execução. Sem
    ela, as decisões ficam em um banco de memória, que serve a teste. `provedor` é o de IA da conversa (feature 009),
    só dela; sem ele, a conversa anda pelos botões. `motor` é o da voz (feature 014); sem ele, a página usa a do navegador."""
    servidor = ThreadingHTTPServer(("", cfg.porta), Manipulador)
    servidor.coletor, servidor.token, servidor.investigador = coletor, cfg.agente_token, investigador
    servidor.con, servidor.trava, servidor.motor = banco.abrir() if con is None else con, threading.Lock(), motor
    servidor.copias, servidor.padroes = os.path.join(cfg.dados_dir, "copias"), banco.posicoes(servidor.con)
    servidor.visoes = (None, {})  # (leitura, as visões dela), para `_trafego`
    servidor.conversa = conversa.Conversa(cfg, coletor, servidor.con, servidor.trava, provedor, investigador, motor=motor)
    return servidor


class Ciclo:
    """O funil depois de cada leitura boa. Ciclo de estrutura refaz as ligações, com a memória e as decisões do
    SQLite e as propostas do investigador; ciclo de estado só recalcula estados sobre as ligações que já existem,
    a não ser que a mesa tenha decidido algo (RF-10) ou guardado ou apagado um mapa (feature 006, RD-30), ou o
    investigador tenha proposto algo desde o último ciclo."""

    def __init__(self, con, investigador=None):
        self._con, self._estrutura, self._decisoes, self._guardados = con, None, [], []
        # Feature 004: coletas LLDP vazias seguidas, por host (coleta.contar_vazias). Ficam no banco: a escada não
        # recomeça a conta quando o agente reinicia.
        self.vazias = self._banco(banco.vazias, falta={})
        self._mudancas = self._banco(banco.mudancas, falta={})  # RD-24: desde quando cada um está como está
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
        guardados = self._banco(banco.mapas_guardados, falta=self._guardados)
        # RF-10: decisão nova refaz as ligações já neste ciclo, com a leitura que há, sem esperar a de estrutura.
        # As propostas chegam por referência, da linha do investigador: o ciclo nunca espera a IA.
        propostas = self._investigador.propostas if self._investigador else ()
        refeita = (refazer or estrutura is None or decisoes != self._decisoes or propostas != self._propostas
                   or guardados != self._guardados)
        if refeita:
            lembradas = self._banco(banco.lembrar, leitura.agora, falta=())
            estrutura = correlacao.estruturar(leitura, lembradas, decisoes, propostas, guardados)
        resultado, mudancas = estado.com_desde(estado.calcular(estrutura, leitura), leitura, self._mudancas)
        if mudancas != self._mudancas:
            self._banco(banco.guardar_mudancas, mudancas)
            self._mudancas = mudancas
        if refeita:  # só agora: se o estado falhar, memória e ligações continuam as do resultado que está no ar
            self._banco(banco.guardar_provas, estrutura.memoraveis, leitura.agora)
            self._banco(banco.esquecer, estrutura.esquecer)
            self._estrutura, self._decisoes, self._propostas, self._guardados = estrutura, decisoes, propostas, guardados
            vazias = coleta.contar_vazias(leitura, self.vazias)
            if vazias != self.vazias:
                self._banco(banco.guardar_vazias, vazias)
            self.vazias = vazias
            if refazer and self._investigador:  # estrutura recém-lida: é a hora de investigar, em outra linha
                self._investigador.avisar(leitura, lembradas, decisoes)
        r = relatorio.resumo(resultado)  # só contagens: nome nenhum vai para o log (RD-26)
        por_fonte = " ".join(f"{fonte}={n}" for fonte, n in r["por_fonte"].items()) or "nenhuma"
        log.info("ciclo de %s: %d hosts, %d com vizinhança, %d só gerência, ligações por fonte: %s, %d conflitos, %.2f s",
                 "estrutura" if refeita else "estado", r["hosts"], r["com_vizinhanca"], r["so_gerencia"], por_fonte,
                 r["conflitos"], time.monotonic() - inicio)
        return resultado


def laco(coletor, intervalo_s: int, copia_do_dia=None):
    while True:
        coletor.passo()
        if copia_do_dia and coletor.leitura:
            copia_do_dia(coletor.leitura)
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
        con, con_mesa, con_copia = (banco.abrir(caminho) for _ in range(3))  # uma por trabalho: ciclo, HTTP e a cópia do dia
    except (config.ErroConfig, OSError, ValueError) as e:
        print(f"agente: {e}", file=sys.stderr)
        return 2
    detetive = ligar_investigador(cfg, caminho)
    coletor = zabbix.Coletor(api, cfg, ciclo=Ciclo(con, detetive))
    threading.Thread(target=laco, daemon=True,
                     args=(coletor, cfg.ciclo_estado_s, guardados.CopiaDoDia(con_copia, api, os.path.join(cfg.dados_dir, "copias")))).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # o docker stop não espera 10 s
    # A conversa tem o provedor dela (D-02), criado só quando o investigador subiu: sem IA configurada, `ia.criar`
    # repetiria o aviso que ele já deu.
    motor = voz.criar(cfg)
    servidor = criar(coletor, cfg, detetive, con_mesa, ia.criar(cfg) if detetive else None, motor)
    log.info("ouvindo na porta %d, modo %s, ia %s", cfg.porta, "amostra" if cfg.amostra else "zabbix",
             detetive.situacao if detetive else "nenhum")
    try:
        servidor.serve_forever()
    finally:
        if motor:
            motor.fechar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
