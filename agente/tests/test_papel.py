# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-34: o tipo e o fabricante de cada equipamento, e o que fica sem resposta."""
import unittest

from agente import coleta, correlacao, investigador, papel
from agente.tests.test_contrato import RESPOSTA, TIPOS, entrada
from agente.tests.test_gabarito import ler


def host(nome: str, *templates: str) -> dict:
    return {"name": nome, "parentTemplates": [{"name": t} for t in templates]}


class Papel(unittest.TestCase):
    def conferir(self, casos: dict):
        for (nome, *templates), esperado in casos.items():
            self.assertEqual(papel.do_host(host(nome, *templates)), esperado, (nome, templates))

    def test_rd34_a_palavra_do_nome(self):
        self.conferir({
            ("10.1-SWT-ALFA",): "switch", ("CRS326-ALFA",): "switch", ("10.2-OLT-BETA",): "olt", ("RB5009-GAMA",): "roteador",
            ("ALFA-CCR01",): "roteador", ("BNG-ALFA",): "roteador", ("fw01-alfa",): "firewall", ("SRV-DELTA",): "servidor",
            ("PROXY-ALFA",): "proxy", ("NUVEM-ALFA",): "nuvem", ("PAINEL-ALFA-BETA",): "radio",
            ("10.3-SWT-OLT-ALFA",): "switch",  # vale a primeira palavra conhecida: a outra é o lugar
            ("CIR123-MGMT-AP-ALFA",): "radio"})  # circuito e gerência não são o começo do nome

    def test_rd34_palavra_que_so_vale_no_comeco(self):
        """No meio do nome, são sigla de lugar ou nome de cliente."""
        self.conferir({("AP-ALFA",): "radio", ("10.4-ST-ALFA",): "radio", ("RADIO-ALFA",): "radio", ("PE-ALFA",): "roteador",
                       ("ALFA-AP",): None, ("POP-RADIO-BETA",): None, ("ALFA-PE",): None, ("CLIENTE-NUVEM",): None})

    def test_rd34_o_nome_vence_o_template_e_sem_prova_nao_ha_palpite(self):
        self.conferir({
            ("10.2-OLT-BETA", "Datacom Switch"): "olt", ("CAIXA-ALFA", "Datacom Switch"): "switch", ("CAIXA-ALFA", "Datacom OLT"): "olt",
            ("CAIXA-ALFA", "Linux by Zabbix agent", "Zabbix proxy health"): "proxy", ("CAIXA-ALFA", "Linux by Zabbix agent"): "servidor",
            ("CAIXA-ALFA", "Ubiquiti Air"): "radio", ("CAIXA-ALFA", "Mikrotik Radio Wlan"): "radio", ("CAIXA-ALFA", "Mikrotik"): None,
            ("CAIXA-ALFA", "ICMP Ping"): None, ("CAIXA-ALFA",): None, ("",): None,
            ("CAIXA-ALFA", "Huawei NE8000 BGP4"): "roteador", ("CAIXA-ALFA", "Huawei NE8000 BGP4", "Huawei Switch"): None,
            ("BGP-ALFA", "Huawei NE8000 BGP4", "Huawei Switch"): "roteador",
            ("CAIXA-ALFA", "MTR Router Mikrotik"): None,  # quem mede de longe não diz o que o host é
            ("CAIXA-ALFA", coleta.TEMPLATE_SNMP): None})

    def test_d06_o_template_que_mede_de_longe_nao_diz_o_fabricante(self):
        self.assertEqual(coleta.fabricante(host("ALFA", "MTR Mikrotik")), "outro")
        self.assertEqual(coleta.fabricante(host("ALFA", "MTR Mikrotik", "Huawei Switch")), "huawei")

    def test_a_amostra_dos_tipos_sai_com_o_papel_e_o_fabricante_esperados(self):
        esperado = {no["id"]: (None if no.get("definido") else no.get("papel"), no.get("fabricante")) for no in RESPOSTA["nos"]}
        nos = correlacao.estruturar(ler(entrada())).nos
        self.assertEqual({no["id"]: (no.get("papel"), no.get("fabricante")) for no in nos}, esperado)
        self.assertFalse([no for no in nos if None in no.values() or no.get("fabricante") == "outro"])  # sem resposta, sem campo

    def test_a_ia_le_o_mesmo_tipo_do_mapa_inclusive_o_que_uma_pessoa_definiu(self):
        mundo = investigador.Mundo(ler(entrada()), (), TIPOS["definicoes"])
        self.assertEqual([mundo.host(hid)["papel"] for hid in ("207", "214", "216")], ["olt", "outro", "switch"])


if __name__ == "__main__":
    unittest.main()
