# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-24, a hora da queda: quando o agente a viu começar, através de reinício, de medida cega e de host que some."""
import tempfile
import unittest

from agente import banco, servidor
from agente.tests.test_correlacao import do_host, do_item, entre, ler, no, porta, rede
from agente.tests.test_contrato import entrada

T = 1800000000


def dia(minuto: int, a="1", b="1", ligada="1", alertas=(), proxy="2") -> dict:
    """O ALFA e o BRAVO, ligados pela ether1, no minuto dado. `a` e `b` são o ping, None é o host fora da leitura, e `ligada`, a porta.
    `alertas`: (hostid, prioridade, lastchange)."""
    dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[porta("1", "ether1", "10.2-RTR-BRAVO", valor=ligada)])
    dados["agora"] = T + 60 * minuto
    dados["proxy.get"][0]["state"] = proxy
    dados["trigger.get"] = [{"triggerid": str(n), "description": "x", "priority": p, "value": "1", "lastchange": str(quando),
                             "hosts": [{"hostid": h}]} for n, (h, p, quando) in enumerate(alertas)]
    for hid, ping in (("1", a), ("2", b)):
        do_item(dados, hid, "icmpping").update(lastvalue=ping, lastclock=str(dados["agora"]))
        if ping is None:
            dados["host.get"].remove(do_host(dados, hid))
            dados["item.get"] = [i for i in dados["item.get"] if i["hostid"] != hid]
    return dados


class HoraDaQueda(unittest.TestCase):
    def setUp(self):
        self.con = banco.abrir()
        self.addCleanup(self.con.close)

    def horas(self, *dias, ciclo=None) -> list:
        """Em minutos depois de T, por dia: a hora do BRAVO e a da ligação dele, ou None sem hora."""
        ciclo, saida = ciclo or servidor.Ciclo(self.con), []
        for dados in dias:
            resultado = ciclo(ler(dados), True)
            ligacoes = entre(resultado, "1", "2")
            vistos = [n for n in resultado.nos if n["id"] == "host:2"] + ligacoes
            saida.append(tuple((x["desde"] - T) // 60 if "desde" in x else None for x in vistos))
        return saida

    def test_vale_a_hora_em_que_o_agente_viu_cair_e_ela_nao_anda(self):
        alerta = [("2", "4", T - 6000)]  # não é o primeiro encontro: o alerta não conta
        self.assertEqual(self.horas(dia(0), dia(1, b="0", alertas=alerta), dia(2, b="0"), dia(3)), [(None, None), (1, 1), (1, 1), (None, None)])

    def test_quem_volta_e_cai_de_novo_ganha_hora_nova(self):
        self.assertEqual(self.horas(dia(0), dia(1, b="0"), dia(2), dia(3, b="0")), [(None, None), (1, 1), (None, None), (3, 3)])
        # O problema também é host de pé.
        self.assertEqual(self.horas(dia(4, alertas=[("2", "4", T)]), dia(5, b="0")), [(None, None), (5, 5)])

    def test_o_reinicio_nao_zera_a_hora(self):
        with tempfile.TemporaryDirectory() as pasta:
            for dados, esperado in ((dia(0), (None, None)), (dia(1, b="0"), (1, 1)), (dia(9, b="0", alertas=[("2", "4", T + 300)]), (1, 1))):
                con = banco.abrir(f"{pasta}/a.sqlite")
                self.assertEqual(self.horas(dados, ciclo=servidor.Ciclo(con)), [esperado])
                con.close()

    def test_no_primeiro_encontro_vale_a_mudanca_mais_recente_dos_alertas_e_so_no_host(self):
        alertas = [("2", "5", T - 86400), ("2", "3", T - 600), ("1", "5", T - 60)]  # o mais grave é antigo; o do ALFA é de outro
        self.assertEqual(self.horas(dia(0, b="0", alertas=alertas), dia(1, b="0", alertas=[("2", "3", T + 30)])), [(-10, None), (-10, None)])

    def test_sem_alerta_nao_ha_hora_nem_depois(self):
        self.assertEqual(self.horas(dia(0, b="0"), dia(1, b="0", alertas=[("2", "3", T + 30)])), [(None, None), (None, None)])
        self.assertEqual(self.horas(dia(2), dia(3, b="0")), [(None, None), (3, 3)])  # voltou: daí em diante, a hora é a do agente

    def test_medida_cega_nao_e_volta(self):
        self.assertEqual(self.horas(dia(0), dia(1, b="0"), dia(2, b="0", proxy="1"), dia(3, b="0"), dia(4, b="")),
                         [(None, None), (1, 1), (None, None), (1, 1), (None, None)])
        # Visto pela primeira vez cego, ainda não foi visto: o primeiro encontro é o de depois.
        outro = servidor.Ciclo(banco.abrir())
        self.assertEqual(self.horas(dia(0, proxy="1"), dia(5, b="0", alertas=[("2", "4", T + 120)]), ciclo=outro), [(None, None), (2, None)])

    def test_a_ligacao_cai_uma_vez_so_mesmo_quando_as_duas_pontas_param(self):
        # Porta, depois uma ponta, depois as duas (sombra, sem hora), e uma volta: a ligação não esteve de pé no meio.
        self.assertEqual(self.horas(dia(0), dia(1, ligada="2"), dia(2, b="0"), dia(3, a="0", b="0"), dia(4, b="0")),
                         [(None, None), (None, 1), (2, 1), (2, None), (2, 1)])

    def test_quem_some_da_leitura_e_esquecido_e_volta_como_primeiro_encontro(self):
        alerta = [("2", "4", T + 90)]
        self.assertEqual(self.horas(dia(0), dia(1, b="0"), dia(2, b=None), dia(3, b="0", alertas=alerta)),
                         [(None, None), (1, 1), (), (1, None)])
        self.assertEqual(self.horas(dia(4, b=None), dia(5), dia(6, b="0")), [(), (None, None), (6, 6)])

    def test_a_amostra_dos_tipos_tem_a_hora_do_host_que_ja_estava_caido(self):
        resultado = servidor.Ciclo(self.con)(ler(entrada()), True)
        self.assertEqual({n["id"]: n["desde"] for n in resultado.nos if "desde" in n}, {"host:215": 1799996400})
        self.assertEqual(no(resultado, "host:215")["severidade"], 5)


if __name__ == "__main__":
    unittest.main()
