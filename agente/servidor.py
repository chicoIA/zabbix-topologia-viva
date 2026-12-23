# SPDX-License-Identifier: AGPL-3.0-or-later
"""HTTP do agente e laço de leitura. Rotas em _reversa_sdd/contratos/http-agente.md."""
import hmac
import json
import logging
import os
import signal
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import banco, config, correlacao, estado, relatorio, zabbix

log = logging.getLogger("agente.servidor")
IDADE_MAXIMA_S = 300


class Manipulador(BaseHTTPRequestHandler):
    server_version, sys_version = "agente", ""

    def do_GET(self):
        if self.path.partition("?")[0] == "/saude":
            return self._saude()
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
        self._json(200, {"ok": True, "idade_s": idade, "hosts": len(leitura.hosts), "ia": "nenhum"})

    def _json(self, codigo: int, corpo: dict):
        dados = json.dumps(corpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _erro(self, codigo: int, erro: str, detalhe: str):
        self._json(codigo, {"erro": erro, "detalhe": detalhe})

    def log_message(self, *args):  # sem log de acesso: o healthcheck bate a cada 30 s
        pass


def criar(coletor, cfg) -> ThreadingHTTPServer:
    servidor = ThreadingHTTPServer(("", cfg.porta), Manipulador)
    servidor.coletor, servidor.token = coletor, cfg.agente_token
    return servidor


class Ciclo:
    """O funil depois de cada leitura boa. Ciclo de estrutura refaz as ligações, com a memória e as decisões do
    SQLite; ciclo de estado só recalcula estados sobre as ligações que já existem, a não ser que a mesa tenha
    decidido algo desde o último ciclo (RF-10)."""

    def __init__(self, con):
        self._con, self._estrutura, self._decisoes = con, None, []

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
        refeita = refazer or estrutura is None or decisoes != self._decisoes
        if refeita:
            lembradas = self._banco(banco.lembrar, leitura.agora, falta=())
            estrutura = correlacao.estruturar(leitura, lembradas, decisoes)
        resultado = estado.calcular(estrutura, leitura)
        if refeita:  # só agora: se o estado falhar, memória e ligações continuam as do resultado que está no ar
            self._banco(banco.guardar_provas, estrutura.memoraveis, leitura.agora)
            self._banco(banco.esquecer, estrutura.esquecer)
            self._estrutura, self._decisoes = estrutura, decisoes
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


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cfg = config.carregar()
        api = zabbix.Amostra(cfg.amostra) if cfg.amostra else zabbix.Zabbix(cfg.zabbix_url, cfg.zabbix_token, cfg.ca)
        con = banco.abrir(os.path.join(cfg.dados_dir, "agente.sqlite"))
    except (config.ErroConfig, OSError, ValueError) as e:
        print(f"agente: {e}", file=sys.stderr)
        return 2
    coletor = zabbix.Coletor(api, cfg, ciclo=Ciclo(con))
    threading.Thread(target=laco, args=(coletor, cfg.ciclo_estado_s), daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # o docker stop não espera 10 s
    servidor = criar(coletor, cfg)
    log.info("ouvindo na porta %d, modo %s", cfg.porta, "amostra" if cfg.amostra else "zabbix")
    servidor.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
