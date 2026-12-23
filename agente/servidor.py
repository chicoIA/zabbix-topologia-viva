# SPDX-License-Identifier: AGPL-3.0-or-later
"""HTTP do agente e laço de leitura. Rotas em _reversa_sdd/contratos/http-agente.md."""
import hmac
import json
import logging
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config, zabbix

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


def laco(coletor, intervalo_s: int):
    while True:
        coletor.passo()
        time.sleep(intervalo_s)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cfg = config.carregar()
        api = zabbix.Amostra(cfg.amostra) if cfg.amostra else zabbix.Zabbix(cfg.zabbix_url, cfg.zabbix_token, cfg.ca)
    except (config.ErroConfig, OSError, ValueError) as e:
        print(f"agente: {e}", file=sys.stderr)
        return 2
    coletor = zabbix.Coletor(api, cfg)
    threading.Thread(target=laco, args=(coletor, cfg.ciclo_estado_s), daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # o docker stop não espera 10 s
    servidor = criar(coletor, cfg)
    log.info("ouvindo na porta %d, modo %s", cfg.porta, "amostra" if cfg.amostra else "zabbix")
    servidor.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
