# SPDX-License-Identifier: AGPL-3.0-or-later
"""O contrato da 013: os campos novos no esquema, e o par de amostras que o agente, a página e o módulo usam nos testes deles
(`zabbix-tipos.json`, a entrada, e `topologia-tipos.json`, a resposta esperada)."""
import copy
import json
import unittest

from agente import correlacao, estado, mesa
from agente.tests.test_gabarito import ESQUEMA, FIXTURES, jsonschema, ler

TIPOS = json.loads((FIXTURES / "topologia-tipos.json").read_text(encoding="utf-8"))
RESPOSTA = TIPOS["resposta"]


def entrada() -> dict:
    return json.loads((FIXTURES / "zabbix-tipos.json").read_text(encoding="utf-8"))


def valores(definicao: str, campo: str) -> set:
    return set(ESQUEMA["$defs"][definicao]["properties"][campo]["enum"])


class Contrato(unittest.TestCase):
    @unittest.skipUnless(jsonschema, "instale agente/requirements-teste.txt para validar o contrato")
    def test_a_amostra_segue_o_esquema_e_o_esquema_poe_cada_campo_no_lugar_dele(self):
        valida = jsonschema.Draft202012Validator(ESQUEMA).is_valid
        self.assertTrue(valida(RESPOSTA))
        host = next(i for i, no in enumerate(RESPOSTA["nos"]) if no["id"] == "host:201")
        proxy = next(i for i, no in enumerate(RESPOSTA["nos"]) if no["tipo"] == "proxy")
        viva = next(i for i, l in enumerate(RESPOSTA["ligacoes"]) if l["estado"] == "vivo" and "tecnologia" not in l)
        for lista, i, mais in (("nos", proxy, {"desde": 1}), ("nos", proxy, {"fabricante": "huawei"}),
                               ("nos", proxy, {"sessoes": [{"ip": "203.0.113.9", "estado": "vivo", "donos": []}]}),
                               ("nos", host, {"sessoes": []}), ("nos", host, {"sessoes": [{"ip": "203.0.113.9", "estado": "vivo"}]}),
                               ("ligacoes", viva, {"desde": 1}), ("ligacoes", viva, {"definido": True}),
                               ("ligacoes", viva, {"tecnologia": "mpls_te"})):
            torta = copy.deepcopy(RESPOSTA)
            torta[lista][i].update(mais)
            self.assertFalse(valida(torta), mais)

    def test_a_amostra_tem_um_exemplo_de_cada_valor_novo(self):
        nos, ligacoes = RESPOSTA["nos"], RESPOSTA["ligacoes"]
        self.assertEqual({no.get("papel") for no in nos if no["tipo"] == "host"}, valores("no", "papel") - {"outro"} | {None})
        self.assertEqual({no.get("fabricante") for no in nos}, valores("no", "fabricante") | {None})
        self.assertEqual({l.get("tecnologia") for l in ligacoes}, valores("ligacao", "tecnologia") | {None})
        self.assertEqual({t for l in ligacoes for t in l["transporte"]}, {"tcp", "udp", "vpn", "radio"})
        self.assertEqual({len(s["donos"]) for no in nos for s in no.get("sessoes", ())}, {0, 1, 2})
        self.assertTrue(all(any("desde" in x for x in lista) and any("definido" in x for x in lista) for lista in (nos, ligacoes)))

    def test_rd29_o_id_de_cada_ligacao_e_o_das_pontas_dela(self):
        for l in RESPOSTA["ligacoes"]:
            self.assertEqual(l["id"], correlacao._id(l["a"], l["porta_a"], l["b"], l["porta_b"], l["camada"]))

    def test_a_entrada_e_a_resposta_falam_da_mesma_rede(self):
        """A resposta do agente à entrada é a da amostra, campo a campo, menos no `desde` das ligações, que pede duas leituras."""
        leitura = ler(entrada())
        resultado = estado.calcular(correlacao.estruturar(leitura, (), TIPOS["definicoes"]), leitura)
        hoje = correlacao.topologia(estado.com_desde(resultado, leitura, {})[0])
        if jsonschema:
            self.assertTrue(jsonschema.Draft202012Validator(ESQUEMA).is_valid(hoje))
        for lista, so_exemplo in (("nos", ()), ("ligacoes", ("desde",))):
            achado, esperado = ({x["id"]: {c: v for c, v in x.items() if c not in so_exemplo} for x in r[lista]} for r in (hoje, RESPOSTA))
            self.assertEqual(achado.keys(), esperado.keys())
            for ident in esperado:
                with self.subTest(ident):
                    self.assertEqual(achado[ident], esperado[ident])

    def test_rd26_o_tipo_da_ligacao_e_o_que_seria_sem_o_host_oculto(self):
        """Um host oculto por vez: cada ligação que a pessoa vê tem o tipo que teria se ele não fosse host do Zabbix."""
        def rodar(fora=None):
            dados = entrada()
            for lista in ("host.get", "item.get"):
                dados[lista] = [x for x in dados[lista] if x["hostid"] != fora]
            leitura = ler(dados)
            return estado.calcular(correlacao.estruturar(leitura, (), TIPOS["definicoes"]), leitura)

        def tipos(visao) -> dict:
            return {l["id"]: l.get("tecnologia") for l in visao.ligacoes}

        hosts, inteira, conferidas = {h["hostid"] for h in entrada()["host.get"]}, rodar(), 0
        for oculto in sorted(hosts):
            com, sem = tipos(mesa.Visao(inteira, hosts - {oculto})), tipos(mesa.Visao(rodar(oculto)))
            conferidas += len(com.keys() & sem.keys())
            self.assertEqual({i: t for i, t in com.items() if i in sem and sem[i] != t}, {}, oculto)
        self.assertGreater(conferidas, 200)


if __name__ == "__main__":
    unittest.main()
