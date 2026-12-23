# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configuração (RF-01) e HTTP: /saude e autenticação (RF-07, http-agente.md)."""
import contextlib
import io
import json
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from agente import config, servidor, zabbix

AMOSTRA = str(Path(__file__).parent / "fixtures" / "zabbix-amostra.json")
TOKEN = "t" * 24


class Configuracao(unittest.TestCase):
    def test_rf01_diz_qual_variavel_falta(self):
        with self.assertRaises(config.ErroConfig) as erro:
            config.carregar({"ZABBIX_URL": "https://zabbix.invalid"})
        self.assertIn("ZABBIX_TOKEN", str(erro.exception))
        self.assertIn("AGENTE_TOKEN", str(erro.exception))
        self.assertNotIn("ZABBIX_URL", str(erro.exception))

    def test_rf01_processo_sai_com_codigo_2(self):
        saida = io.StringIO()
        with mock.patch.dict("os.environ", {}, clear=True), contextlib.redirect_stderr(saida):
            self.assertEqual(servidor.main(), 2)
        self.assertIn("ZABBIX_URL", saida.getvalue())

    def test_amostra_dispensa_o_zabbix_e_token_curto_e_recusado(self):
        cfg = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN})
        self.assertEqual((cfg.porta, cfg.ciclo_estrutura_s, cfg.ciclo_estado_s), (8090, 900, 60))
        with self.assertRaises(config.ErroConfig):
            config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": "curto"})

    def test_url_e_completada(self):
        base = {"ZABBIX_TOKEN": "x", "AGENTE_TOKEN": TOKEN}
        for url in ("https://zabbix.invalid", "https://zabbix.invalid/", "https://zabbix.invalid/api_jsonrpc.php"):
            self.assertEqual(config.carregar({**base, "ZABBIX_URL": url}).zabbix_url,
                             "https://zabbix.invalid/api_jsonrpc.php")


class Http(unittest.TestCase):
    def setUp(self):
        cfg = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN, "AGENTE_PORTA": "0"})
        self.coletor = zabbix.Coletor(zabbix.Amostra(AMOSTRA), cfg)
        self.srv = servidor.criar(self.coletor, cfg)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def pedir(self, rota, token=None):
        pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{rota}")
        if token:
            pedido.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return resposta.status, json.load(resposta)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_saude(self):
        self.assertEqual(self.pedir("/saude"), (503, {"erro": "sem_dados", "detalhe": "nenhuma leitura completa ainda"}))
        self.coletor.passo()
        codigo, corpo = self.pedir("/saude")
        self.assertEqual((codigo, corpo["ok"], corpo["hosts"], corpo["ia"]), (200, True, 14, "nenhum"))
        self.assertLessEqual(corpo["idade_s"], 5)

    def test_saude_503_com_leitura_velha(self):
        self.coletor.passo()
        with mock.patch("time.time", return_value=self.coletor.leitura.lido_em + servidor.IDADE_MAXIMA_S + 1):
            self.assertEqual(self.pedir("/saude")[0], 503)

    def test_demais_rotas_exigem_o_token(self):
        self.assertEqual(self.pedir("/api/v1/topologia")[0], 401)
        self.assertEqual(self.pedir("/api/v1/topologia", "errado" * 4)[0], 401)
        self.assertEqual(self.pedir("/api/v1/topologia", TOKEN)[0], 404)  # a rota chega na 003


if __name__ == "__main__":
    unittest.main()
