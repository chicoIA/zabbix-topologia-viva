# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-38 (feature 015): os itens de tráfego que uma pessoa associa a uma porta, do pedido ao Desfazer, e o que isso ensina."""
import json
import unittest
from unittest import mock

from agente import banco, conversa, mcp, provas, tipos, trafego, zabbix
from agente.tests.test_contrato import entrada
from agente.tests.test_conversa import ANA, ComConversa


class Puras(unittest.TestCase):
    def linhas(self, hid, porta, itens, em=1, dono=None):
        return [{**trafego.linha(f"host:{hid}", porta, papel, chave, dono), "decidido_em": em} for papel, chave in itens.items()]

    def test_a_associacao_de_uma_porta_e_a_chave_que_ela_ensina(self):
        decisoes = [*self.linhas("2", "ether2", {"entrada": "outra.rx[ether2]"}, 9), *self.linhas("1", "ether1", {"entrada": "wan.rx[ether1]", "saida": 'wan.tx["ether1",total]'}, 5),
                    {"id": "tipo:host:1", "a": "host:1", "veredito": "olt", "decidido_em": 1}, {"id": "lig:0123456789ab", "a": "host:1", "veredito": "aceita", "decidido_em": 1}]
        self.assertEqual(trafego.da_porta(decisoes, ["1", "7"], "ether1"), {
            "hosts": ["1", "7"], "itens": {"entrada": "wan.rx[ether1]", "saida": 'wan.tx["ether1",total]'},
            "modelos": [{"papel": "entrada", "chave": "wan.rx[{porta}]"}, {"papel": "saida", "chave": 'wan.tx["{porta}",total]'},
                        {"papel": "entrada", "chave": "outra.rx[{porta}]"}]})   # a mais nova por último: é a que vence
        self.assertEqual(trafego.da_porta(decisoes, ["7", "1"], "ether1")["itens"].keys(), {"entrada", "saida"})   # de qualquer visão (RD-02)
        self.assertEqual(trafego.da_porta(decisoes, ["1"], "ether9")["itens"], {})

    def test_so_ensina_a_chave_em_que_a_porta_e_um_parametro_inteiro(self):
        for chave, porta, modelo in (("a[ether1]", "ether1", "a[{porta}]"), ("a[1.3.6.1.2,'ether1']", "ether1", "a[1.3.6.1.2,'{porta}']"),
                                     ("a[ether10]", "ether1", None), ("ether1.in", "ether1", None), ("a[ifHCInOctets.5]", "5", None),
                                     ("ifInOctets[2]", "2", None), ("a[x,x]", "x", None), ("a[ge-0/0/1]", "ge-0/0/1", "a[{porta}]")):
            self.assertEqual(trafego._modelo(chave, porta), modelo, chave)

    def test_a_associacao_nao_e_tipo_de_equipamento_nem_de_ligacao(self):
        self.assertEqual(tipos.definicoes([], self.linhas("1", "ether1", {"entrada": "olt", "saida": "gre"}, dono="host:9")), {})

    def test_chave_que_nao_e_chave(self):
        for chave, vale in (("net.if.in[ifHCInOctets.1]", True), ("sozinha", True), ("tem espaço", False), ("a[b", False), ("a[\n]", False), ("", False),
                            ("a[" + "x" * 1100 + "]", False)):
            self.assertEqual(trafego.chave_valida(chave), vale, chave[:20])


class Zabbix:
    """O `item.get` de verdade filtra; aqui basta o que a conversa pede."""
    ITENS = [{"itemid": "11", "hostid": "101", "name": "WAN A", "key_": "wan.rx[1]", "units": "bps", "value_type": "3", "status": "0"},
             {"itemid": "12", "hostid": "101", "name": "WAN B", "key_": "wan.tx[1]", "units": "bps", "value_type": "0", "status": "0"},
             {"itemid": "13", "hostid": "101", "name": "Texto", "key_": "wan.nome", "units": "", "value_type": "4", "status": "0"},
             {"itemid": "14", "hostid": "101", "name": "Parado", "key_": "wan.velho", "units": "", "value_type": "3", "status": "1"}]

    def __init__(self):
        self.pedidos = []

    def chamar(self, metodo, params):
        self.pedidos.append((metodo, params))
        return [i for i in self.ITENS if i["hostid"] in params["hostids"] and i["itemid"] in params.get("itemids", [i["itemid"]])
                and i["key_"] in params.get("filter", {}).get("key_", [i["key_"]])]


class Associar(ComConversa):
    def setUp(self):
        super().setUp()
        self.coletor.api = self.zabbix = Zabbix()
        self.host = "host:101"
        self.porta = next(p["nome"] for no in self.coletor.resultado.nos if no["id"] == self.host for p in no["portas"])

    def confirmar(self, usuario=ANA):
        return self.pedir("confirmar", usuario)["mensagens"][-1]["texto"]

    def da_porta(self):
        return trafego.da_porta(banco.decisoes(self.con), ["101"], self.porta)["itens"]

    def test_do_pedido_ao_desfazer(self):
        nome = next(no["nome"] for no in self.coletor.resultado.nos if no["id"] == self.host)
        antes = self.coletor.resultado
        frase = f"Associar o tráfego de {nome} (porta {self.porta}): entrada por wan.rx[1]; saída por wan.tx[1]"
        self.assertIn(frase, self.acao("associar_item", host="101", porta=self.porta.upper(), entrada="11", saida="wan.tx[1]"))
        (item,) = self.rascunho()
        self.assertEqual((item["tipo"], item["texto"], item["sai"], item["entra"]), ("associar", frase, [], []))
        self.assertEqual(self.da_porta(), {})   # rascunho não vale para ninguém (RD-32)
        self.assertEqual(self.confirmar(), f"Correção 1 aplicada: {frase}.")
        self.assertEqual(self.da_porta(), {"entrada": "wan.rx[1]", "saida": "wan.tx[1]"})
        self.assertEqual((self.coletor.resultado.ligacoes, self.coletor.resultado.nos), (antes.ligacoes, antes.nos))   # o mapa não muda
        self.assertEqual(self.acao("associar_item", host="101", porta=self.porta, entrada="11"), conversa._JA_ASSOCIADO)
        # O papel que não vem fica como está, também o que já estava no rascunho: uma IA pede um de cada vez.
        self.acao("associar_item", host="101", porta=self.porta, erros_entrada="12")
        self.acao("associar_item", host="101", porta=self.porta, erros_saida="11")
        self.confirmar()
        self.assertEqual(self.da_porta(), {"entrada": "wan.rx[1]", "saida": "wan.tx[1]", "erros_entrada": "wan.tx[1]", "erros_saida": "wan.rx[1]"})
        ligacao = next((l for l in self.coletor.resultado.ligacoes if (l["a"], l["porta_a"]) == (self.host, self.porta)
                        or (l["b"], l["porta_b"]) == (self.host, self.porta)), None)
        if ligacao:
            self.assertIn("associado por uma pessoa: entrada por wan.rx[1] (correção 1); saída por wan.tx[1] (correção 1); erros de entrada por wan.tx[1] (correção 2)",
                          self.acao("explicar_ligacao", ligacao=ligacao["id"]))
        # Desfazer a primeira não espera a segunda, que é de outros papéis.
        self.acao("desfazer", correcao=1)
        self.confirmar()
        self.assertEqual(self.da_porta(), {"erros_entrada": "wan.tx[1]", "erros_saida": "wan.rx[1]"})
        self.acao("desfazer", correcao=2)
        self.confirmar()
        self.assertEqual(self.da_porta(), {})

    def test_desfazer_com_o_host_tira_a_associacao_do_rascunho(self):
        self.acao("associar_item", host="101", porta=self.porta, entrada="11")
        self.assertEqual(self.acao("desfazer", host="101"), "Item 1 tirado do rascunho.")

    def test_quatro_papeis_sao_duas_perguntas_ao_zabbix(self):
        self.acao("associar_item", host="101", porta=self.porta, entrada="11", saida="12", erros_entrada="wan.rx[1]", erros_saida="wan.tx[1]")
        self.assertEqual(len(self.zabbix.pedidos), 2)

    def test_rd02_a_chave_de_uma_visao_oculta_nao_aparece(self):
        """O 102 passa a ter o IP do 101: os dois são um equipamento só, e o item é do 102."""
        ip = next(h for h in self.dados["host.get"] if h["hostid"] == "101")["interfaces"][0]["ip"]
        next(h for h in self.dados["host.get"] if h["hostid"] == "102")["interfaces"][0]["ip"] = ip
        self.reler()
        principal, outra = provas.visoes(self.coletor.leitura)["101"]
        self.zabbix.ITENS = [{"itemid": "21", "hostid": outra, "name": "SEGREDO", "key_": "segredo.rx[1]", "units": "bps", "value_type": "3", "status": "0"}]
        porta = next(p["nome"] for no in self.coletor.resultado.nos if no["id"] == f"host:{principal}" for p in no["portas"])
        self.acao("associar_item", host=principal, porta=porta, entrada="21")
        self.confirmar()
        ligacao = next((l["id"] for l in self.coletor.resultado.ligacoes if (f"host:{principal}", porta) in ((l["a"], l["porta_a"]), (l["b"], l["porta_b"]))), None)
        for quem, ve in ((ANA, True), (self.operador(outra), False)):
            correcoes = json.dumps(self.pedir("correcoes", quem)["correcoes"], ensure_ascii=False)
            self.assertEqual("segredo" in correcoes, ve)
            if ligacao:
                self.assertEqual("segredo" in self.acao("explicar_ligacao", quem, ligacao=ligacao), ve)

    def test_o_que_nao_serve_e_recusado(self):
        for args, frase in (({"porta": self.porta, "entrada": "11"}, conversa._FALTA_PORTA), ({"host": "101", "porta": self.porta}, conversa._FALTA_ITEM),
                            ({"host": "101", "porta": self.porta, "entrada": "99"}, conversa._NAO_E_ITEM),
                            ({"host": "101", "porta": self.porta, "entrada": "13"}, conversa._NAO_E_ITEM),   # texto não vira gráfico
                            ({"host": "101", "porta": self.porta, "entrada": "nao.ha[1]"}, conversa._NAO_E_ITEM),
                            ({"host": "101", "porta": self.porta, "entrada": "tem espaço"}, conversa._NAO_E_ITEM),
                            ({"host": "999", "porta": self.porta, "entrada": "11"}, conversa._HOST_SUMIU)):
            self.assertEqual(self.acao("associar_item", **args), frase, args)
        self.assertIn("não tem essa porta", self.acao("associar_item", host="101", porta="nao-existe", entrada="11"))
        for acao, args in (("associar_item", {"host": "101", "porta": self.porta, "entrada": "11"}), ("procurar_itens", {"host": "101"})):
            self.assertEqual(self.acao(acao, self.comum(), **args), conversa._SO_QUEM_CORRIGE)
        self.assertEqual(self.rascunho(), [])
        with mock.patch.object(self.zabbix, "chamar", side_effect=zabbix.ErroZabbix("x")):
            self.assertEqual(self.acao("procurar_itens", host="101", texto="wan"), conversa._SEM_ZABBIX)

    def test_procurar_so_numericos_ligados_e_com_o_numero_que_a_ia_devolve(self):
        texto = self.acao("procurar_itens", host="101", texto="wan")
        self.assertEqual([linha.split(":")[0] for linha in texto.split("\n")[1:]], ["- item 11", "- item 12"])
        metodo, params = self.zabbix.pedidos[-1]
        self.assertEqual((metodo, params["hostids"], params["search"]), ("item.get", ["101"], {"name": ["*wan*"], "key_": ["*wan*"]}))
        self.assertIn("item 11", self.conversa.executar(ANA, "procurar_itens", {"host": "101", "texto": "wan"}, True)[0])

    def test_a_amostra_aceita_a_chave_e_nao_o_numero(self):
        self.coletor.api = mock.Mock(spec=zabbix.Amostra)
        self.coletor.api.chamar.return_value = []
        self.assertIn("No rascunho", self.acao("associar_item", host="101", porta=self.porta, entrada="qualquer[1]"))
        self.assertEqual(self.acao("associar_item", host="101", porta=self.porta, entrada="77"), conversa._NAO_E_ITEM)


class Lista(unittest.TestCase):
    def test_as_ferramentas_novas_tem_os_papeis_da_015(self):
        associar = next(f for f in mcp.FERRAMENTAS if f["name"] == "associar_item")
        self.assertEqual(set(associar["inputSchema"]["properties"]), {"host", "porta", *trafego.PAPEIS})


del ComConversa  # a base não é teste daqui
