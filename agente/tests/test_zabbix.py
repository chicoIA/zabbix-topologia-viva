# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cliente: só leitura (RF-03), amostra (RF-02), dois ritmos (RF-05) e última leitura boa (RF-06)."""
import io
import json
import unittest
from pathlib import Path
from unittest import mock

from agente import config, zabbix

AMOSTRA = str(Path(__file__).parent / "fixtures" / "zabbix-amostra.json")
CFG = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": "t" * 24})


class Gravador:
    """Amostra que anota as chamadas e pode simular a API fora do ar."""

    def __init__(self):
        self._api, self.chamadas, self.fora = zabbix.Amostra(AMOSTRA), [], False

    def agora(self):
        return self._api.agora()

    def chamar(self, metodo, params=None):
        if self.fora:
            raise zabbix.ErroZabbix(f"{metodo}: sem resposta válida")
        self.chamadas.append((metodo, params or {}))
        return self._api.chamar(metodo, params)


class Cliente(unittest.TestCase):
    def test_rf03_escrita_e_recusada_antes_da_rede(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("foi para a rede")):
            for api in (zabbix.Zabbix("https://zabbix.invalid/api_jsonrpc.php", "segredo"), zabbix.Amostra(AMOSTRA)):
                for metodo in ("host.update", "host.create", "configuration.import", "script.execute", "host.get.x"):
                    with self.assertRaises(zabbix.ErroZabbix):
                        api.chamar(metodo, {})

    def test_pedido_leva_bearer_e_erro_diz_o_metodo(self):
        respostas = [b'{"jsonrpc":"2.0","result":[{"hostid":"1"}],"id":1}',
                     b'{"jsonrpc":"2.0","error":{"code":-32602,"message":"Invalid params.","data":"No permissions"},"id":1}']
        pedidos = []

        def urlopen(pedido, **_):
            pedidos.append(pedido)
            return io.BytesIO(respostas[len(pedidos) - 1])

        api = zabbix.Zabbix("https://zabbix.invalid/api_jsonrpc.php", "segredo")
        with mock.patch("urllib.request.urlopen", urlopen):
            self.assertEqual(api.chamar("host.get", {"output": ["hostid"]}), [{"hostid": "1"}])
            with self.assertRaises(zabbix.ErroZabbix) as erro:
                api.chamar("map.get")
        self.assertEqual(pedidos[0].get_header("Authorization"), "Bearer segredo")
        self.assertEqual(json.loads(pedidos[0].data)["method"], "host.get")
        self.assertIn("map.get", str(erro.exception))
        self.assertNotIn("segredo", str(erro.exception))

    def test_rf02_le_a_amostra(self):
        leitura = zabbix.ler_estrutura(zabbix.Amostra(AMOSTRA), CFG)
        self.assertEqual((len(leitura.hosts), len(leitura.itens), len(leitura.mapas), len(leitura.proxies)),
                         (14, 33, 1, 2))
        self.assertEqual(len(leitura.problemas), 1)
        self.assertEqual(leitura.agora, 1800000000)

    def test_proxy_que_mede_host_e_nao_veio_na_lista_vira_aviso(self):
        """No Zabbix 8.0 o usuário só recebe os proxies liberados ao grupo dele, e a API não diz que faltou algum."""
        api = zabbix.Amostra(AMOSTRA)
        with self.assertNoLogs("agente.zabbix", level="WARNING"):
            zabbix.ler_estrutura(api, CFG)
        api._dados["proxy.get"] = []
        with self.assertLogs("agente.zabbix", level="WARNING") as log:
            zabbix.ler_estrutura(api, CFG)
        self.assertEqual(len(log.output), 1)
        self.assertIn("proxy.get: 2.", log.output[0])
        self.assertNotIn("proxy-um", log.output[0])  # RD-26

    def test_rf05_dois_ritmos(self):
        api, relogio = Gravador(), [0.0]
        coletor = zabbix.Coletor(api, CFG, relogio=lambda: relogio[0])

        self.assertTrue(coletor.passo())
        self.assertIn("host.get", [m for m, _ in api.chamadas])

        api.chamadas.clear()
        relogio[0] = 60.0
        self.assertTrue(coletor.passo())
        self.assertEqual({m for m, _ in api.chamadas}, {"item.get", "trigger.get", "proxy.get"})
        self.assertIn("lastchange", next(params["output"] for m, params in api.chamadas if m == "trigger.get"))  # RD-24
        pedidas = {p for m, params in api.chamadas if m == "item.get" for p in params["search"]["key_"]}
        self.assertEqual(pedidas, {*zabbix.CHAVES_PING, *CFG.chaves_status})
        self.assertEqual(len(coletor.leitura.itens), 33)  # o estado atualiza, não encolhe a estrutura

        api.chamadas.clear()
        relogio[0] = 60.0 + CFG.ciclo_estrutura_s
        self.assertTrue(coletor.passo())
        self.assertIn("host.get", [m for m, _ in api.chamadas])

    def test_rf06_falha_mantem_a_ultima_leitura_boa(self):
        api = Gravador()
        coletor = zabbix.Coletor(api, CFG)
        self.assertTrue(coletor.passo())
        boa = coletor.leitura
        api.fora = True
        with self.assertLogs("agente.zabbix", level="WARNING"):
            self.assertFalse(coletor.passo())
        self.assertIs(coletor.leitura, boa)


if __name__ == "__main__":
    unittest.main()
