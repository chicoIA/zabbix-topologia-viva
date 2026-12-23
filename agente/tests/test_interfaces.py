# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-04 a RD-10, com os cenários da seção 7 do requirements da 001."""
import json
import unittest
from pathlib import Path

from agente import interfaces

FIXTURES = Path(__file__).parent / "fixtures"


class Normalizacao(unittest.TestCase):
    def test_rd04_nome_em_hexadecimal(self):
        self.assertEqual(interfaces.decodificar_hex("41 6E 74 C3 B4 6E 69 6F"), "Antônio")
        for intacto in ("sfp-sfpplus1", "02 00 00 00 00 A1", "10 20", "FF FE"):
            self.assertEqual(interfaces.decodificar_hex(intacto), intacto)

    def test_rd05_porta_remota(self):
        casos = {
            "bridge1/sfp-sfpplus1": "sfp-sfpplus1",
            "bridge/sfp-sfpplus2": "sfp-sfpplus2",
            "bridge1/ether1": "ether1",
            "ten-gigabit-ethernet-1/1/1": "ten-gigabit-ethernet-1/1/1",
            "100GE0/0/1": "100GE0/0/1",
            "vlan803": "vlan803",
        }
        for anuncio, porta in casos.items():
            self.assertEqual(interfaces.limpar_porta_remota(anuncio), porta)

    def test_rd26_parece_porta(self):
        """Porta anunciada pela rede: passa o que tem forma de interface; texto livre, MAC e nome longo, não."""
        for nome in ("sfp1", "sfp-sfpplus1", "bridge1/bond1", "gigabit-ethernet-1/1/5", "100GE0/0/1",
                     "GigabitEthernet0/0/1", "Eth-Trunk1", "lag-1", "Port-channel1", "Gi1/0/1", "vlan803", "Vlanif807",
                     "ath0.928", "13", "1/1/5", "Eth 1/5"):
            self.assertTrue(interfaces.parece_porta(nome), nome)
        for texto in ("cliente-ficticio-01", "aldeia-ficticia", "RouterOS", "02:00:00:00:00:A1", "02:00:00:00:00:04",
                      "", " ether1", "ether1 da sala", "ether" + "1" * 64):
            self.assertFalse(interfaces.parece_porta(texto), texto)

    def test_rd06_interface_e_descricao(self):
        casos = [
            ("Interface X-928 (CORE-1 (RESERVA-(Y))) (status)", "snmp.net.status.if[X-928]",
             ("X-928", "CORE-1 (RESERVA-(Y))")),
            ("Interface sfp-sfpplus1 () (status)", "snmp.net.status.if[sfp-sfpplus1]", ("sfp-sfpplus1", "")),
            ("Interface Vlanif807 (SWT-DELTA-VL807-Eth-Trunk1) (status)", "snmp.net.status.if.vlanif[Vlanif807]",
             ("Vlanif807", "SWT-DELTA-VL807-Eth-Trunk1")),
            # template de fábrica: a chave traz o índice SNMP, então o nome vem do item
            ("Interface ether1(NOBREAK): Operational status", "net.if.status[ifOperStatus.2]", ("ether1", "NOBREAK")),
            ("Interface ether10(): Operational status", "net.if.status[ifOperStatus.10]", ("ether10", "")),
            ("ICMP ping", "icmpping", None),
        ]
        for nome, chave, esperado in casos:
            self.assertEqual(interfaces.interface_do_item(nome, chave), esperado)

    def test_rd07_rotulo_de_mapa(self):
        portas = ["ten-gigabit-ethernet-1/1/1", "lag-1", "gigabit-ethernet-1/1/5"]
        self.assertEqual(interfaces.porta_do_rotulo("GE 5", portas), "gigabit-ethernet-1/1/5")
        self.assertEqual(interfaces.porta_do_rotulo("TEN 1", portas), "ten-gigabit-ethernet-1/1/1")
        self.assertIsNone(interfaces.porta_do_rotulo("GE 9", portas))
        self.assertIsNone(interfaces.porta_do_rotulo("link principal", portas))
        self.assertEqual(interfaces.porta_do_rotulo("EHT 14", ["ether14", "Eth-Trunk14"]), "ether14")
        # duas interfaces da classe com o mesmo número final: não vira porta
        self.assertIsNone(interfaces.porta_do_rotulo("GE 1", ["GigabitEthernet0/0/1", "GigabitEthernet0/1/1"]))
        self.assertEqual(interfaces.lados_do_rotulo("ETH 1 -> GE1"), ("ETH 1", "GE1"))
        self.assertEqual(interfaces.lados_do_rotulo("GE 5"), ("GE 5", None))

    def test_rd09_ignorar(self):
        for nome in ("lo", "lo0", "LoopBack0", "InLoopBack0", "NULL0", "Console9/0/0", "MEth0/0/1",
                     "gre0", "teql0", "airview1"):
            self.assertTrue(interfaces.ignorar(nome), nome)
        for nome in ("loja-centro", "ether1", "gre01", "sfp-sfpplus1"):
            self.assertFalse(interfaces.ignorar(nome), nome)

    def test_rd10_vlan(self):
        casos = {
            "vlan803": (True, 803), "VLAN803-PTP-BETA": (True, 803), "Vlanif807": (True, 807),
            "VL710": (True, 710), "ath0.928": (True, 928), "vlan-gerencia": (True, None),
            "sfp-sfpplus2": (False, None), "Eth-Trunk1": (False, None), "X-928": (False, None),
        }
        for nome, esperado in casos.items():
            self.assertEqual(interfaces.vlan(nome), esperado, nome)

    def test_rd08_lag_e_membros_batem_com_o_gabarito(self):
        amostra = json.loads((FIXTURES / "zabbix-amostra.json").read_text(encoding="utf-8"))
        gabarito = json.loads((FIXTURES / "gabarito.json").read_text(encoding="utf-8"))
        achados = []
        for hostid in sorted({i["hostid"] for i in amostra["item.get"]}):
            for porta in interfaces.do_host([i for i in amostra["item.get"] if i["hostid"] == hostid]):
                if porta.lag:
                    achados.append({"no": f"host:{hostid}", "porta": porta.nome, "membros": porta.membros})
        self.assertEqual(achados, gabarito["lag"])


if __name__ == "__main__":
    unittest.main()
