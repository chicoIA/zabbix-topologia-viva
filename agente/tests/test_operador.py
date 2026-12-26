# SPDX-License-Identifier: AGPL-3.0-or-later
"""Quem corrige sem ser Super Admin (feature 013, RF-17 e RF-18; D-24 a D-27; RD-26, RD-31 a RD-33): a pessoa dos grupos
escolhidos enxerga só parte da rede. As varreduras escondem um host por vez e conferem que nada do que ela recebe, pelos botões
do painel ou pelo MCP, fala dele, e que o que ela propõe vale. O portão do PHP tem os testes dele."""
import itertools
import json
import sqlite3
import types
import unittest
from unittest import mock

from agente import banco, conversa, correlacao, mesa, servidor, tipos, zabbix
from agente.provas import Prova
from agente.tests.test_conversa import (AGORA, ALFA_BETA, ANA, A_TETA, GAMA_DELTA, NADA, RADIO, ComConversa, id_de)
from agente.tests.test_correlacao import do_host, entre, fontes, item, porta, rede, torre
from agente.tests.test_gabarito import CFG, Dados


def entre_hosts(ligacao: dict) -> bool:
    return ligacao["a"].startswith("host:") and ligacao["b"].startswith("host:")


class ComOperador(ComConversa):
    def setUp(self):
        super().setUp()
        self.nomes = {h["hostid"]: h["name"] for h in self.dados["host.get"]}

    def limpar(self) -> None:
        """Banco e conversa do zero, com a mesma leitura."""
        self.con.close()
        super().setUp()

    def com_ia(self, *propostas) -> None:
        """Tudo do zero, com estas propostas do investigador."""
        self.con.close()
        detetive = types.SimpleNamespace(propostas=propostas, mapas=(), avisar=lambda *_: None)
        self.con = banco.abrir()
        self.coletor = zabbix.Coletor(Dados(self.dados), CFG, ciclo=servidor.Ciclo(self.con, detetive))
        self.assertTrue(self.coletor.passo())
        self.conversa = self.criar(detetive=detetive)

    def ligacoes(self, *ocultos: str) -> list:
        """As ligações entre hosts do mapa de agora, sem as que têm uma ponta oculta."""
        fora = {f"host:{h}" for h in ocultos}
        return [l for l in self.coletor.resultado.ligacoes if entre_hosts(l) and not {l["a"], l["b"]} & fora]

    def vista(self, usuario: dict) -> dict:
        """O mapa como esta pessoa o enxerga: {id: ligação}."""
        return {l["id"]: l for l in mesa.Visao(self.coletor.resultado, usuario["hosts"] and frozenset(usuario["hosts"])).ligacoes}

    def cliente(self, usuario: dict, nome: str, **argumentos) -> str:
        """A mesma ação, pedida pelo agente da pessoa: o texto que ele recebe."""
        with self.trava:
            return self.conversa.pelo_cliente(usuario["id"], nome, argumentos)[0]

    def tudo(self, usuario: dict, *mais: str) -> list:
        """O que a pessoa consegue ler: o estado com cada assunto, as correções e, por botão e pelo agente dela, a explicação de cada
        ligação e de cada host da rede inteira, pelo id e pelo nome. `mais` são ids de ligação que já saíram do mapa."""
        ids = [l["id"] for l in self.coletor.resultado.ligacoes] + list(mais)
        recebido = [self.pedir("correcoes", usuario)]
        for assunto in [{"ligacao": i} for i in ids] + [{"host": h} for h in self.nomes]:
            recebido += [self.pedir("estado", usuario, assunto=assunto), self.cliente(usuario, "explicar_ligacao")]
        for argumentos in [{"ligacao": i} for i in ids] + [{"host": f"host:{h}"} for h in self.nomes] + [{"host": n} for n in self.nomes.values()]:
            recebido += [self.acao("explicar_ligacao", usuario, **argumentos), self.cliente(usuario, "explicar_ligacao", **argumentos)]
        return recebido

    def nada_de(self, ocultos, recebido, contexto=None) -> None:
        """Nem o nome, nem o id, nem o segmento de um oculto, nem o id de uma ligação que ele tem no mapa."""
        texto = json.dumps(recebido, ensure_ascii=False)
        proibidos = {l["id"] for l in self.coletor.resultado.ligacoes for h in ocultos if h in (mesa._dono(l["a"]), mesa._dono(l["b"]))}
        for h in ocultos:
            proibidos |= {self.nomes[h], f"host:{h}", f"segmento:{h}:"}
        self.assertEqual([p for p in sorted(proibidos) if p in texto], [], (ocultos, contexto))


class Varredura(ComOperador):
    """Um host oculto por vez."""

    def test_rf18_o_ensaio_so_mostra_o_que_a_pessoa_enxerga_e_todo_item_aceito_vale(self):
        """Tirar cada ligação à vista e criar entre cada par, com um host oculto por vez, pelo agente e pelo painel. Sem o ensaio pela
        visão de quem pediu, todo item mostrava o host oculto, e nenhum passava no Confirmar."""
        aceitos = 0
        for oculto in self.nomes:
            caio = self.operador(oculto)
            pedidos = [{"ligacao": l["id"]} for l in self.ligacoes(oculto)]
            pedidos += [{"a": f"host:{a}", "b": f"host:{b}"} for a, b in itertools.combinations([h for h in self.nomes if h != oculto], 2)][::3]
            antes = self.vista(caio)
            self.pedir("estado", caio)
            for n, argumentos in enumerate(pedidos):
                resposta = self.cliente(caio, "propor_correcao", **argumentos) if n % 2 else self.acao("propor_correcao", caio, **argumentos)
                estado = self.pedir("estado", caio)
                self.nada_de([oculto], [resposta, estado, self.cliente(caio, "explicar_ligacao")], argumentos)
                if "No rascunho, item " not in resposta:
                    self.assertEqual(estado["rascunho"], [])
                    continue
                (item,), aceitos = estado["rascunho"], aceitos + 1
                feito = self.pedir("confirmar", caio)
                self.assertRegex(feito["mensagens"][-1]["texto"], r"^Correção \d+ aplicada: ", argumentos)
                depois = self.vista(caio)
                entram = {id_de(nova) for nova in item["entra"]}
                self.assertEqual((antes.keys() - depois.keys(), depois.keys() - antes.keys()), (set(item["sai"]), entram - antes.keys()), argumentos)
                correcoes = self.pedir("correcoes", caio)["correcoes"]
                self.acao("desfazer", caio, correcao=correcoes[0]["n"])
                self.nada_de([oculto], [feito, correcoes, self.pedir("estado", caio)], argumentos)
                self.assertRegex(self.pedir("confirmar", caio)["mensagens"][-1]["texto"], r"^Correção \d+ desfeita\.$", argumentos)
                self.assertEqual(self.vista(caio), antes, argumentos)
            self.pedir("nova", caio)
        self.assertGreater(aceitos, 300)

    def test_rf18_recusa_igual_para_o_oculto_e_para_o_que_nao_existe(self):
        for oculto, nome in self.nomes.items():
            caio, visto = self.operador(oculto), next(h for h in self.nomes if h != oculto)
            self.pedir("estado", caio)
            for pedir in (self.acao, lambda acao, quem, **a: self.cliente(quem, acao, **a)):
                for ponta in (f"host:{oculto}", oculto, nome):
                    for argumentos in ({"a": ponta, "b": f"host:{visto}"}, {"a": f"host:{visto}", "b": ponta},
                                       {"ligacao": next(l["id"] for l in self.ligacoes(oculto)), "b": ponta}):
                        nao_ha = {k: "host:999" if v == ponta else v for k, v in argumentos.items()}
                        self.assertEqual(pedir("propor_correcao", caio, **argumentos), pedir("propor_correcao", caio, **nao_ha), argumentos)
                for l in self.coletor.resultado.ligacoes:
                    if oculto in (mesa._dono(l["a"]), mesa._dono(l["b"])):
                        for acao in ("propor_correcao", "explicar_ligacao", "desfazer"):
                            self.assertEqual(pedir(acao, caio, ligacao=l["id"]), pedir(acao, caio, ligacao=NADA), (acao, l["id"]))
            self.assertEqual(self.rascunho(caio), [])

    def test_rd31_correcao_com_ponta_oculta_e_a_que_nao_existe(self):
        """A Ana, que vê tudo, tira cada ligação do host, cria uma com ele e troca por ele o vizinho de outra. Para quem não o enxerga
        elas não estão na lista, não se desfazem, pelo número ou pela ligação, e nada do que se lê depois fala do host."""
        for oculto, nome in self.nomes.items():
            self.limpar()
            caio, visiveis = self.operador(oculto), self.ligacoes(oculto)
            dele = [l["id"] for l in self.ligacoes() if l not in visiveis]
            for ligacao in dele:
                self.acao("propor_correcao", ligacao=ligacao)
            longe = next(h for h in reversed(self.nomes) if h != oculto and not entre(self.coletor.resultado, h, oculto))
            self.acao("propor_correcao", a=f"host:{oculto}", b=f"host:{longe}", camada="virtual")
            troca, clara = visiveis[0]["id"], visiveis[-1]["id"]
            self.acao("propor_correcao", ligacao=troca, b=f"host:{oculto}")
            feitas = len(self.rascunho())
            while self.rascunho():  # o item que o anterior mudou é redesenhado, e pede outro Confirmar
                self.pedir("confirmar")
            self.acao("propor_correcao", ligacao=clara)
            self.pedir("confirmar")
            correcoes = self.pedir("correcoes")["correcoes"]
            self.assertGreaterEqual(len(correcoes), 2, oculto)
            self.assertLessEqual(len(correcoes), feitas + 1, oculto)
            ocultas = {c["n"]: c for c in banco.correcoes(self.con) if any(f"host:{oculto}" in (e["depois"]["a"], e["depois"]["b"]) for e in c["decisoes"])}
            self.assertEqual([c["n"] for c in self.pedir("correcoes", caio)["correcoes"]], [c["n"] for c in correcoes if c["n"] not in ocultas])
            for pedir in (self.acao, lambda acao, quem, **a: self.cliente(quem, acao, **a)):
                nao_ha = pedir("desfazer", caio, correcao=999)
                self.assertIn(conversa._SEM_CORRECAO, nao_ha)
                for argumentos in [{"correcao": n} for n in ocultas] + [{"ligacao": i} for i in (*dele, troca)]:
                    self.assertEqual(pedir("desfazer", caio, **argumentos), nao_ha, (nome, argumentos))
            self.nada_de([oculto], self.tudo(caio, *dele, troca, clara), "depois das correções")

    def test_rf19_o_tipo_de_um_host_oculto_e_de_uma_ligacao_dele_nao_existem_para_quem_nao_o_enxerga(self):
        """A Ana define o tipo de cada host e de cada ligação, e deixa outros no rascunho. Um host oculto por vez."""
        for do_host, da_ligacao in (("nuvem", "dwdm"), ("outro", "cabo")):  # nenhum é o que o agente já inferiu: definir o mesmo é recusado
            self.pedir("confirmar")
            for alvo in [{"host": f"host:{h}", "tipo": do_host} for h in self.nomes] + [{"ligacao": l["id"], "tipo": da_ligacao} for l in self.ligacoes()]:
                self.acao("definir_tipo", **alvo)
        feitas = banco.correcoes(self.con)
        self.assertEqual((len(feitas), len(self.rascunho())), (len(self.nomes) + len(self.ligacoes()),) * 2)
        for oculto, nome in self.nomes.items():
            caio, visto = self.operador(oculto), next(h for h in self.nomes if h != oculto)
            estado = self.pedir("estado", caio)
            self.assertEqual({m.get("host") for m in estado["marcas"]} - {None}, {f"host:{h}" for h in self.nomes if h != oculto})
            dele = [l["id"] for l in self.ligacoes() if f"host:{oculto}" in (l["a"], l["b"])]
            ocultas = [c["n"] for c in feitas if any(f"host:{oculto}" in (e["depois"]["a"], e["depois"]["b"]) for e in c["decisoes"])]
            self.assertEqual(len(ocultas), 1 + len(dele))
            self.assertFalse(set(ocultas) & {c["n"] for c in self.pedir("correcoes", caio)["correcoes"]})
            for pedir in (self.acao, lambda acao, quem, **a: self.cliente(quem, acao, **a)):
                for ponta in (f"host:{oculto}", oculto, nome):
                    for argumentos in ({"tipo": "olt"}, {"tipo": "gre"}, {}):  # também a recusa do tipo torto
                        self.assertEqual(pedir("definir_tipo", caio, host=ponta, **argumentos), pedir("definir_tipo", caio, host="host:999", **argumentos))
                    self.assertEqual(pedir("desfazer", caio, host=ponta), pedir("desfazer", caio, host="host:999"))
                for ligacao in dele:
                    for tipo in ("gre", "l2vpn", "olt"):
                        self.assertEqual(pedir("definir_tipo", caio, ligacao=ligacao, tipo=tipo), pedir("definir_tipo", caio, ligacao=NADA, tipo=tipo))
                    self.assertEqual(pedir("desfazer", caio, ligacao=ligacao), pedir("desfazer", caio, ligacao=NADA))
                for n in ocultas:
                    self.assertEqual(pedir("desfazer", caio, correcao=n), pedir("desfazer", caio, correcao=999))
            self.assertEqual(self.rascunho(caio), [])
            self.nada_de([oculto], self.tudo(caio, *dele), "com tudo definido")
            # O que ele enxerga, define, confirma e desfaz, com o mapa de volta.
            antes = self.vista(caio)
            for argumentos in [{"host": f"host:{visto}", "tipo": "switch"}] + [{"ligacao": l["id"], "tipo": "gre"} for l in self.ligacoes(oculto)[:2]]:
                self.assertEqual(self.acao("definir_tipo", caio, **argumentos)[:18], "No rascunho, item ", argumentos)
                lido = [self.pedir("estado", caio), self.pedir("confirmar", caio)]
                self.assertRegex(lido[1]["mensagens"][-1]["texto"], r"^Correção \d+ aplicada: ")
                self.acao("desfazer", caio, **{k: v for k, v in argumentos.items() if k != "tipo"})
                lido += [self.pedir("estado", caio), self.pedir("confirmar", caio)]
                self.assertRegex(lido[3]["mensagens"][-1]["texto"], r"^Correção \d+ desfeita\.$")
                self.nada_de([oculto], lido, argumentos)
            self.assertEqual(self.vista(caio), antes)

    def test_rd35_o_diario_e_o_mesmo_com_ou_sem_o_rotulo_que_so_um_segmento_oculto_tira(self):
        """A ligação que só não é `nao_identificada` por causa de um segmento: quem não o enxerga lê o rótulo, e quem enxerga, não. A Ana, que
        enxerga, define o tipo; a frase da correção, que o Caio lê, não pode dizer que para ela não havia rótulo."""
        estruturar = correlacao.estruturar

        def com_segmento(*args):  # o que o funil mandará (RD-35), até a parte de dados chegar
            estrutura = estruturar(*args)
            for l in estrutura.ligacoes:
                if l["id"] == ALFA_BETA and "tecnologia" not in l:
                    l["segmentos"] = ["segmento:111:ether9"]
            return estrutura
        remendo = mock.patch.object(correlacao, "estruturar", com_segmento)
        remendo.start()
        self.addCleanup(remendo.stop)
        self.reler()
        caio = self.operador("111")
        self.assertIn("; hoje é Vizinhança não identificada", self.acao("definir_tipo", caio, ligacao=ALFA_BETA, tipo="gre"))
        self.pedir("descartar", caio)
        self.assertNotIn("hoje é", self.acao("definir_tipo", ligacao=ALFA_BETA, tipo="gre"))
        self.pedir("confirmar")
        (da_ana,) = [c["texto"] for c in self.pedir("correcoes", caio)["correcoes"]]
        self.assertIn("passa de GRE para Vizinhança não identificada", self.acao("desfazer", caio, ligacao=ALFA_BETA))
        self.pedir("confirmar", caio)
        self.acao("definir_tipo", caio, ligacao=ALFA_BETA, tipo="gre")
        self.pedir("confirmar", caio)
        self.assertEqual(self.pedir("correcoes", caio)["correcoes"][0]["texto"], da_ana)

    def test_rd32_o_aviso_de_que_outra_pessoa_decidiu_antes_nao_conta_a_ponta_oculta(self):
        """Medido: o aviso dizia que havia um vizinho naquela porta. O item dele não fica preso: é conferido contra o mapa dele."""
        porta_do_delta = {"a": "host:104", "porta_a": "gigabit-ethernet-1/1/5"}
        caio, bia = self.operador("111"), {**self.operador("110"), "id": "6", "nome": "Bia"}
        for quem in (caio, bia):
            self.acao("propor_correcao", quem, **porta_do_delta, b="host:109")
        antes = self.pedir("estado", caio)
        self.acao("propor_correcao", ligacao=A_TETA)  # a mesma porta do 104, com o 111
        self.pedir("confirmar")
        agora = self.pedir("estado", caio)
        self.assertEqual({**agora, "versao": 0}, antes)  # só a versão do diário anda: é ela que faz a página buscar o mapa
        self.assertNotIn('"para_revisar": true', self.cliente(caio, "explicar_ligacao"))
        self.assertEqual(self.pedir("estado", bia)["rascunho"][0]["revisar"], {"por": "Ana", "em": AGORA})  # quem vê as pontas é avisado
        self.assertIn("Ana decidiu antes", self.falas(bia)[-1])
        self.assertRegex(self.pedir("confirmar", caio)["mensagens"][-1]["texto"], r"^Correção \d+ aplicada: ")
        # O desfazer da correção também é uma escrita, com as mesmas pontas.
        self.acao("propor_correcao", caio, **porta_do_delta, b="host:110")
        self.acao("desfazer", correcao=1)
        self.pedir("confirmar")
        self.assertEqual(self.rascunho(caio)[0]["revisar"], None)

    def test_a_ligacao_que_outra_pessoa_trocou_por_uma_oculta_so_saiu_do_mapa(self):
        caio = self.operador("113")
        self.acao("propor_correcao", caio, ligacao=GAMA_DELTA)
        self.acao("propor_correcao", ligacao=GAMA_DELTA, b="host:113")
        self.pedir("confirmar")
        self.assertEqual(self.rascunho(caio)[0]["revisar"], None)
        estado = self.pedir("confirmar", caio)
        self.assertEqual((estado["mensagens"][-1]["texto"], estado["rascunho"], estado["versao"]),
                         ("O item 1 saiu do rascunho sem ser aplicado. A ligação não está mais no mapa.", [], 1))
        # E criar no lugar dela: quem barra é a rejeição da correção oculta, e o caminho dito não a cita.
        resposta = self.acao("propor_correcao", caio, a="host:103", b="host:104")
        self.assertNotIn("orreção 1", resposta)
        self.nada_de(["113"], [resposta, self.tudo(caio, GAMA_DELTA)])

    def test_a_recusa_nao_cita_a_correcao_que_a_pessoa_nao_ve(self):
        """A rejeição que barra a ligação nova veio de uma correção com ponta oculta: a frase é a de quem não tem o que desfazer, e o
        caminho que ela dá funciona."""
        caio = self.operador("113")
        self.acao("propor_correcao", a="host:101", porta_a="ether1", b="host:109")
        self.pedir("confirmar")
        (criada,) = entre(self.coletor.resultado, "101", "109")
        outra = {**criada, "b": "host:113", "id": correlacao._id("host:101", "ether1", "host:113", None, "fisica")}
        banco.corrigir(self.con, "trocar", "Trocar por uma com 10.13-SWT-IOTA", [
            {**criada, "veredito": "rejeitada", "fontes": ["manual"]}, {**outra, "veredito": "aceita", "fontes": []}],
            banco.chaves(criada, outra), "7", "Ana", AGORA)
        self.assertTrue(self.coletor.refazer())
        self.assertIn("(correção 2)", self.acao("propor_correcao", a="host:101", b="host:109"))  # quem vê as pontas lê o número
        self.pedir("estado", caio)
        for recusa in (self.acao("propor_correcao", caio, a="host:101", b="host:109"), self.cliente(caio, "propor_correcao", a="host:101", b="host:109")):
            self.assertIn("proponha a ligação com as portas da rejeitada", recusa)
            self.assertNotIn("orreção 2", recusa)
        self.acao("propor_correcao", caio, a="host:101", porta_a="ether1", b="host:109")
        self.assertRegex(self.pedir("confirmar", caio)["mensagens"][-1]["texto"], r"^Correção 3 aplicada: ")

    def test_desfazer_nao_conta_que_uma_correcao_oculta_decidiu_de_novo(self):
        caio = self.operador("113")
        self.acao("propor_correcao", ligacao=GAMA_DELTA)
        self.pedir("confirmar")
        rejeitada = banco.decisao(self.con, GAMA_DELTA)
        nova = {**rejeitada, "b": "host:113", "porta_b": None, "id": correlacao._id("host:103", "Eth-Trunk1", "host:113", None, "fisica")}
        banco.corrigir(self.con, "trocar", "Trocar por uma com 10.13-SWT-IOTA", [rejeitada, {**nova, "veredito": "aceita"}],
                       banco.chaves(rejeitada, nova), "8", "Bruno", AGORA)
        self.assertTrue(self.coletor.refazer())
        self.assertEqual(self.acao("desfazer", caio, ligacao=GAMA_DELTA)[:42], "No rascunho, item 1: desfazer a correção 1")
        self.assertEqual(self.pedir("confirmar", caio)["mensagens"][-1]["texto"], "Correção 1 desfeita.")

    def test_o_efeito_fora_da_vista_vale_e_nao_aparece(self):
        """Na torre, tirar 3-4 faz o funil ligar o 4 ao 1. Quem não enxerga o 1 não lê isso, a correção vale, e a 1-4 nasce no mapa."""
        self.dados.clear()
        self.dados.update(torre())
        self.reler()
        self.nomes = {h["hostid"]: h["name"] for h in self.dados["host.get"]}
        caio = self.operador("1")
        (enlace,) = entre(self.coletor.resultado, "3", "4")
        self.acao("propor_correcao", caio, ligacao=enlace["id"])
        self.assertEqual([(item["sai"], item["entra"]) for item in self.rascunho(caio)], [([enlace["id"]], [])])
        self.assertRegex(self.pedir("confirmar", caio)["mensagens"][-1]["texto"], r"^Correção 1 aplicada: ")
        self.assertEqual(fontes(entre(self.coletor.resultado, "1", "4")[0]), ["rede"])
        self.nada_de(["1"], self.tudo(caio))

    def test_a_proposta_da_ia_que_cita_o_oculto_nao_chega_a_quem_corrige_pelo_grupo(self):
        """RD-26: o motivo da IA é texto livre e pode citar um terceiro host. Quem corrige pelo grupo lê a frase fixa, e a ligação que só
        a proposta de um host oculto sustenta não existe para ele, nem no ensaio."""
        motivo = "proposta da IA: os dois passam pelo 10.11-SWT-TETA"
        self.com_ia(Prova("ia", "host:101", "host:101", "ether1", "host:109", None, motivo, peso=50),
                    Prova("ia", "host:111", "host:102", None, "host:109", None, motivo, peso=50))
        (clara,), (de_oculto,) = entre(self.coletor.resultado, "101", "109"), entre(self.coletor.resultado, "102", "109")
        self.assertIn(motivo, self.acao("explicar_ligacao", ligacao=clara["id"]))
        caio = self.operador("111")
        self.assertIn(mesa._SO_QUEM_DECIDE, self.acao("explicar_ligacao", caio, ligacao=clara["id"]))
        self.assertEqual(self.acao("explicar_ligacao", caio, ligacao=de_oculto["id"]), conversa._SUMIU)
        for argumentos in ({"ligacao": clara["id"]}, {"a": "host:102", "b": "host:109"}, {"a": "host:109", "b": "host:110"}):
            self.assertEqual(self.acao("propor_correcao", caio, **argumentos)[:18], "No rascunho, item ", argumentos)
            self.nada_de(["111"], [self.pedir("estado", caio), self.tudo(caio)], argumentos)
            self.assertRegex(self.pedir("confirmar", caio)["mensagens"][-1]["texto"], r"^Correção \d+ aplicada: ", argumentos)
            self.nada_de(["111"], self.tudo(caio, clara["id"]), argumentos)

    def test_a_decisao_sobre_a_ligacao_que_so_um_oculto_prova_nao_existe(self):
        """D-27: as pontas estão à vista, e a ligação não, porque a única prova dela veio do host oculto. A Ana a rejeita na mesa, a
        tira, define o tipo dela ou o desfaz: para o Caio, tudo responde como o que não existe. Quem enxerga o 111 lê e desfaz."""
        def rejeitar():
            banco.decidir(self.con, ligacao, "rejeitada", "7", AGORA)
            self.assertTrue(self.coletor.refazer())

        def pela_conversa(acao, **mais):
            self.assertEqual(self.acao(acao, ligacao=ligacao["id"], **mais)[:18], "No rascunho, item ")
            self.pedir("confirmar")
        for decidir in (rejeitar, lambda: pela_conversa("propor_correcao"), lambda: pela_conversa("definir_tipo", tipo="gre")):
            self.com_ia(Prova("ia", "host:111", "host:101", "ether1", "host:109", None, "motivo", peso=50))
            (ligacao,) = entre(self.coletor.resultado, "101", "109")
            caio, bia = self.operador("111"), {**self.operador("113"), "id": "6", "nome": "Bia"}
            self.acao("propor_correcao", caio, ligacao=RADIO)
            antes = self.pedir("estado", caio)
            decidir()
            (correcao,) = self.pedir("correcoes")["correcoes"]
            self.assertEqual([c["n"] for c in self.pedir("correcoes", bia)["correcoes"]], [correcao["n"]])
            self.assertEqual(self.pedir("correcoes", caio)["correcoes"], [])
            for pedir in (self.acao, lambda acao, quem, **a: self.cliente(quem, acao, **a)):
                self.assertEqual(pedir("desfazer", caio, correcao=correcao["n"]), pedir("desfazer", caio, correcao=999))
                self.assertEqual(pedir("desfazer", caio, ligacao=ligacao["id"]), pedir("desfazer", caio, ligacao=NADA))
            self.assertEqual(self.acao("desfazer", bia, correcao=correcao["n"])[:18], "No rascunho, item ")
            estado = self.pedir("estado", caio)
            self.assertEqual((estado["marcas"], estado["rascunho"]), ([], antes["rascunho"]))  # nem a marca de quem a está desfazendo
            self.pedir("confirmar", bia)
            self.assertEqual([l["id"] for l in entre(self.coletor.resultado, "101", "109")], [ligacao["id"]])
            self.assertEqual(self.pedir("correcoes", caio)["correcoes"], [])
            # A Bia perde o host: a correção que ela desfez deixa de existir para ela também.
            self.assertEqual(self.pedir("correcoes", {**self.operador("111"), "id": "6"})["correcoes"], [])

    def test_correcao_de_antes_da_013_nao_diz_de_quem_veio_a_prova(self):
        """O diário antigo só guarda as fontes: a rejeitada que só tinha a `ia` fica para o Super Admin."""
        for ligacao in (RADIO, GAMA_DELTA):
            self.acao("propor_correcao", ligacao=ligacao)
        self.pedir("confirmar")
        for c in banco.correcoes(self.con):
            (e,) = c["decisoes"]
            antiga = [{"depois": {**e["depois"], **({"fontes": ["ia"]} if e["depois"]["id"] == RADIO else {})}, "antes": e["antes"]}]
            with self.con:
                self.con.execute("UPDATE correcao SET decisoes = ? WHERE n = ?", (json.dumps(antiga), c["n"]))
        self.assertEqual([[c["n"] for c in self.pedir("correcoes", quem)["correcoes"]] for quem in (ANA, self.operador("111"))], [[2, 1], [2]])

    def test_a_ligacao_que_a_pessoa_ve_depois_nao_conta_que_foi_rejeitada_antes(self):
        """A prova do 111 foi rejeitada, e uma prova medida pelo 101 traz a ligação de volta (RD-28). O Caio passa a vê-la, e não lê a
        decisão de quando ela não existia para ele."""
        self.com_ia(Prova("ia", "host:111", "host:101", "ether1", "host:109", None, "motivo", peso=50))
        (ligacao,) = entre(self.coletor.resultado, "101", "109")
        banco.decidir(self.con, ligacao, "rejeitada", "7", AGORA)
        banco.guardar_provas(self.con, [Prova("lldp", "host:101", "host:101", "ether1", "host:109", None, "vizinho LLDP")], AGORA)
        self.assertTrue(self.coletor.refazer())
        self.assertIn(ligacao["id"], self.vista(self.operador("111")))
        self.assertIn("Decisão de pessoa: rejeitada", self.acao("explicar_ligacao", ligacao=ligacao["id"]))
        self.assertNotIn("Decisão de pessoa", self.acao("explicar_ligacao", self.operador("111"), ligacao=ligacao["id"]))

    def test_a_decisao_que_poe_no_mapa_a_ligacao_que_so_um_oculto_provava_existe_para_todos(self):
        """Aceita por uma pessoa, a ligação tem a prova `manual`, que todos leem: o Caio a vê, e desfaz."""
        self.com_ia(Prova("ia", "host:111", "host:102", None, "host:109", None, "motivo", peso=50))
        (ligacao,) = entre(self.coletor.resultado, "102", "109")
        banco.decidir(self.con, ligacao, "aceita", "7", AGORA)
        self.assertTrue(self.coletor.refazer())
        caio = self.operador("111")
        self.assertIn(ligacao["id"], self.vista(caio))
        self.assertEqual(self.acao("desfazer", caio, ligacao=ligacao["id"])[:18], "No rascunho, item ")
        self.assertEqual(self.pedir("confirmar", caio)["mensagens"][-1]["texto"], "Correção 1 desfeita.")
        self.assertNotIn(ligacao["id"], self.vista(caio))

    def test_linha_estragada_do_diario_so_o_super_admin_le(self):
        """Sem as decisões não há como saber de quem ela fala, e a frase guardada pode ter o nome de um host oculto."""
        self.acao("propor_correcao", ligacao=RADIO)
        self.pedir("confirmar")
        with self.con:
            self.con.execute("UPDATE correcao SET decisoes = '{estragado'")
        self.assertEqual([len(self.pedir("correcoes", quem)["correcoes"]) for quem in (ANA, self.operador())], [1, 0])

    def test_a_lista_de_correcoes_e_filtrada_antes_do_corte(self):
        """50 correções ocultas mais novas não escondem a que a pessoa enxerga."""
        self.acao("propor_correcao", ligacao=RADIO)
        self.pedir("confirmar")
        teta = next(l for l in self.coletor.resultado.ligacoes if l["id"] == A_TETA)
        for _ in range(60):
            banco.decidir(self.con, teta, "aceita", "7", AGORA)
        self.assertEqual([c["n"] for c in self.pedir("correcoes", self.operador("111"))["correcoes"]], [1])
        self.assertEqual(len(self.pedir("correcoes")["correcoes"]), 50)

    def test_o_vocabulario_que_vai_para_a_ia_e_o_de_quem_pediu(self):
        """RD-26: a palavra que passa pela higienização é a que está no nome de um host. Se o host é oculto, passar contaria isso."""
        self.dados["item.get"].append(porta("101", "ether7-LAMBDA"))
        self.reler()
        self.pedir("estado", self.operador("114"))
        self.assertIn("ether7-LAMBDA", self.acao("explicar_ligacao", self.operador("114"), ligacao=ALFA_BETA))  # a porta ela vê no Zabbix
        self.assertNotIn("LAMBDA", self.cliente(self.operador("114"), "explicar_ligacao", ligacao=ALFA_BETA))
        self.pedir("estado", self.operador("113"))
        self.assertIn("LAMBDA", self.cliente(self.operador("113"), "explicar_ligacao", ligacao=ALFA_BETA))


class DuasPessoas(ComOperador):
    def test_rf18_duas_pessoas_corrigindo_ao_mesmo_tempo_cada_uma_so_le_o_que_enxerga(self):
        """O Caio não enxerga um host, a Bia não enxerga outro, e a Ana corrige por cima. Os três têm rascunho ao mesmo tempo e confirmam
        um depois do outro. Nem a marca de edição, nem o aviso, nem a lista, nem o que se explica fala do oculto de cada um."""
        hosts = list(self.nomes)
        for n, do_caio in enumerate(hosts):
            self.limpar()
            da_bia = hosts[(n + 3) % len(hosts)]
            caio, bia = self.operador(do_caio), {**self.operador(da_bia), "id": "6", "nome": "Bia"}
            originais = [l["id"] for l in self.coletor.resultado.ligacoes]
            for quem, oculto, passo in ((caio, do_caio, 0), (bia, da_bia, 1), (ANA, None, 0)):
                self.pedir("estado", quem)
                for ligacao in self.ligacoes(oculto)[passo::2]:
                    self.acao("propor_correcao", quem, ligacao=ligacao["id"])
                vistos = [h for h in hosts if h != oculto]
                for h in vistos[passo::3]:
                    self.acao("definir_tipo", quem, host=h, tipo="switch" if quem is ANA else "olt")
                for a, b in zip(vistos, vistos[5 + passo:]):
                    self.cliente(quem, "propor_correcao", a=f"host:{a}", b=f"host:{b}", camada="virtual") if quem is not ANA else \
                        self.acao("propor_correcao", quem, a=f"host:{a}", b=f"host:{b}", camada="virtual")
            marcas = [len(self.pedir("estado", quem)["marcas"]) for quem in (caio, bia, ANA)]
            self.assertTrue(all(marcas), marcas)
            conferir = lambda quando: [self.nada_de([oculto], self.tudo(quem, *originais), quando) for quem, oculto in ((caio, do_caio), (bia, da_bia))]
            conferir("com os três rascunhos abertos")
            for quem in (caio, ANA, bia):
                for _ in range(3):  # o item redesenhado pede outro Confirmar
                    self.pedir("confirmar", quem)
            self.assertTrue({"Caio", "Ana"} <= {c["nome"] for c in self.pedir("correcoes")["correcoes"]}, do_caio)
            conferir("depois de confirmar")

    def test_as_marcas_de_edicao_do_item_do_operador_vao_para_quem_ve_as_pontas(self):
        self.acao("propor_correcao", self.operador("111"), ligacao=GAMA_DELTA, b="host:113")
        self.assertEqual([(m["ligacao"], m["nome"]) for m in self.pedir("estado")["marcas"]], [(GAMA_DELTA, "Caio"), (None, "Caio")])
        self.assertEqual([m["ligacao"] for m in self.pedir("estado", self.comum("113"))["marcas"]], [GAMA_DELTA])

    def test_rd31_o_operador_desfaz_a_correcao_do_super_admin_se_enxerga_todas_as_pontas(self):
        self.acao("propor_correcao", ligacao=RADIO)
        self.pedir("confirmar")
        caio = self.operador("111")
        self.acao("desfazer", caio, correcao=1)
        self.pedir("confirmar", caio)
        (correcao,) = self.pedir("correcoes")["correcoes"]
        self.assertEqual((correcao["nome"], correcao["desfeita_nome"], len(entre(self.coletor.resultado, "107", "108"))), ("Ana", "Caio", 1))


class CaboDaSessao(ComOperador):
    """RD-35: o cabo que o agente tirou da sessão OSPF e da descrição da porta se corrige como qualquer outro."""

    def rede(self) -> dict:
        ospf = [item(a, f"ospf.neighbor.state[192.0.2.{b}]", valor="8") for a, b in ("12", "21")]
        return rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.3-SWT-CHARLIE", "10.4-SWT-BRAVO",
                    itens=[*ospf, porta("1", "ether1", "BRAVO"), porta("3", "ether5")])

    def test_trocar_o_vizinho_e_desfazer(self):
        caio, (antes,) = self.operador(), entre(self.coletor.resultado, "1", "2")
        self.assertIn("No rascunho", self.acao("propor_correcao", caio, ligacao=antes["id"], b="10.3-SWT-CHARLIE", porta_b="ether5"))
        (no_rascunho,) = self.rascunho(caio)
        self.assertEqual((no_rascunho["sai"][0], [(l["porta_a"], l["b"], l["porta_b"]) for l in no_rascunho["entra"]]),
                         (antes["id"], [("ether1", "host:3", "ether5"), (None, "proxy:1", None)]))  # o 2 fica sem vizinho (RD-21)
        self.pedir("confirmar", caio)
        self.assertEqual([(entre(self.coletor.resultado, "1", b) != []) for b in "23"], [False, True])
        self.acao("desfazer", caio, correcao=self.pedir("correcoes", caio)["correcoes"][0]["n"])
        self.pedir("confirmar", caio)
        self.assertEqual([l["id"] for l in entre(self.coletor.resultado, "1", "2")], [antes["id"]])


class VistaQueMuda(ComOperador):
    """O que a pessoa enxerga muda no Zabbix com a página aberta: a consulta seguinte já é a nova."""

    def test_quem_perde_um_host_recomeca_a_conversa_e_o_rascunho(self):
        """O que ela leu antes, na conversa, na proposta e no aviso, falava do host. Nada daquilo vira correção."""
        antes = self.operador()
        self.acao("explicar_ligacao", antes, ligacao=A_TETA)
        self.acao("propor_correcao", antes, ligacao=A_TETA)
        self.acao("propor_correcao", antes, ligacao=RADIO)
        self.acao("propor_correcao", ligacao=A_TETA)
        depois = self.operador("111")
        estado = self.pedir("confirmar", depois, edicao=2)
        self.assertEqual(([m["texto"] for m in estado["mensagens"]], estado["rascunho"], banco.versao(self.con)), ([conversa._VISTA_MENOR, conversa._VAZIO], [], 0))
        self.nada_de(["111"], [estado, self.tudo(depois, A_TETA)])
        # Ganhar um host, ou continuar com os mesmos em outra ordem, não mexe em nada.
        self.acao("propor_correcao", depois, ligacao=RADIO)
        for vista in ({**depois, "hosts": depois["hosts"][::-1]}, antes):
            self.assertEqual(len(self.rascunho(vista)), 1)

    def test_super_admin_rebaixado_ao_grupo_tambem_recomeca(self):
        self.acao("propor_correcao", ligacao=A_TETA)
        estado = self.pedir("estado", {**self.operador("111"), "id": ANA["id"]})
        self.assertEqual(([m["texto"] for m in estado["mensagens"]], estado["rascunho"], estado["pode_corrigir"]), ([conversa._VISTA_MENOR], [], True))

    def test_com_o_banco_fora_a_conversa_de_quem_perdeu_o_host_e_o_acesso_somem_assim_mesmo(self):
        self.pedir("abrir_mcp", self.operador())
        self.acao("propor_correcao", self.operador(), ligacao=A_TETA)
        fora = {**self.operador("111"), "corrige": False}
        with mock.patch.object(banco, "guardar_acessos", side_effect=sqlite3.OperationalError("disk I/O error")), self.assertRaises(sqlite3.Error):
            self.pedir("estado", fora)
        estado = self.pedir("estado", fora)
        self.assertEqual(([m["texto"] for m in estado["mensagens"]], estado["rascunho"], self.conversa._acessos), ([conversa._VISTA_MENOR], [], []))

    def test_quem_sai_do_grupo_perde_o_rascunho_na_consulta_seguinte_e_a_marca_dele_some(self):
        caio = self.operador()
        self.acao("propor_correcao", caio, ligacao=RADIO)
        self.assertEqual(len(self.pedir("estado")["marcas"]), 1)
        estado = self.pedir("estado", {**caio, "corrige": False})
        self.assertEqual((estado["pode_corrigir"], estado["rascunho"], "acessos" in estado), (False, [], False))
        self.assertEqual(self.pedir("estado")["marcas"], [])
        self.assertEqual(self.acao("propor_correcao", {**caio, "corrige": False}, ligacao=RADIO), conversa._SO_QUEM_CORRIGE)

    def test_o_turno_da_ia_usa_a_vista_de_agora_e_nao_a_da_pergunta(self):
        """A IA pode levar minutos. Se a pessoa perde o host no meio, a ação seguinte já não o alcança."""
        caio, textos = self.operador(), []
        self.pedir("estado", caio)
        sessao = self.conversa._sessoes[caio["id"]]

        def perguntar(material, executar, gasto, orcamento):
            textos.append(executar("explicar_ligacao", {"ligacao": A_TETA})[0])
            self.pedir("estado", self.operador("111"))
            textos.append(executar("explicar_ligacao", {"ligacao": A_TETA})[0])
            return [("ia", "O vizinho é o 10.11-SWT-TETA.")]
        with mock.patch.object(self.conversa, "_perguntar", perguntar):
            self.conversa._turno({**caio, "assunto": None}, sessao, "", sessao.conversa, 1000)
        self.assertIn("10.11-SWT-TETA", textos[0])
        self.assertIn(conversa._SUMIU, textos[1])
        self.assertNotIn("TETA", json.dumps(self.falas(self.operador("111"))))  # e a resposta, feita com a vista antiga, não entra


class Visoes(ComOperador):
    """RD-02: o 3 é o 2, medido de outra origem. Quem responde no mapa é o 2, que lê as portas."""

    def rede(self) -> dict:
        dados = rede("10.1-RTR-ALFA", "10.2-SWT-BRAVO", "10.2-VISTA-SUL", "10.4-SWT-CHARLIE", itens=[porta("2", "ether1"), porta("2", "ether2-SEGREDO")])
        do_host(dados, "3")["interfaces"][0]["ip"] = "192.0.2.2"
        return dados

    def test_rd02_com_a_principal_oculta_a_outra_visao_responde_como_host_que_nao_existe(self):
        """Medido: a recusa de porta entregava o id e as interfaces da principal oculta."""
        caio = self.operador("2")
        self.pedir("estado", caio)
        for pedir in (self.acao, lambda acao, quem, **a: self.cliente(quem, acao, **a)):
            nao_ha = pedir("propor_correcao", caio, a="host:999", b="host:4")
            self.assertIn(conversa._HOST_SUMIU, nao_ha)
            for argumentos in ({}, {"porta_a": "ether1"}, {"porta_a": "ether9"}, {"porta_a": "porta torta"}, {"b": "host:1"}):
                self.assertEqual(pedir("propor_correcao", caio, **{"a": "host:3", "b": "host:4", **argumentos}), nao_ha, argumentos)
        self.nada_de(["2"], self.tudo(caio))
        self.assertNotIn("SEGREDO", json.dumps(self.tudo(caio)))

    def test_rd02_correcao_no_equipamento_cuja_principal_e_oculta_nao_aparece(self):
        """A Ana corrige o equipamento. Quem só enxerga a outra visão, ou só a principal de outro dia, não lê nada disso."""
        self.acao("propor_correcao", a="host:3", porta_a="ether1", b="host:4")
        self.pedir("confirmar")
        (decisao,) = banco.decisoes(self.con)
        self.assertEqual((decisao["a"], decisao["b"]), ("host:2", "host:4"))
        caio = self.operador("2")
        self.assertEqual(self.pedir("correcoes", caio)["correcoes"], [])
        self.assertEqual(self.acao("desfazer", caio, correcao=1), conversa._SEM_CORRECAO)
        self.nada_de(["2"], self.tudo(caio, decisao["id"]))
        # Com a principal à vista e a outra oculta, ele corrige o equipamento, e o nome da outra não aparece.
        do_sul = self.operador("3")
        self.assertEqual([c["n"] for c in self.pedir("correcoes", do_sul)["correcoes"]], [1])
        self.nada_de(["3"], self.tudo(do_sul))
        # A principal muda: as portas passam a ser lidas pelo 3. A correção é do 2, mas hoje quem responde é o 3, que ele não vê.
        for item in self.dados["item.get"]:
            if item["key_"].startswith("snmp."):
                item["hostid"] = "3"
        self.reler()
        self.assertEqual(entre(self.coletor.resultado, "3", "4")[0]["porta_a"], "ether1")
        self.assertEqual((self.pedir("correcoes", do_sul)["correcoes"], self.acao("desfazer", do_sul, correcao=1)), ([], conversa._SEM_CORRECAO))
        self.nada_de(["3"], self.tudo(do_sul, decisao["id"]))
        # E quem vê o 3 e não vê o 2: a ligação dele está no mapa, mas a frase da correção tem o nome do 2.
        self.assertEqual((self.pedir("correcoes", caio)["correcoes"], self.acao("desfazer", caio, correcao=1)), ([], conversa._SEM_CORRECAO))
        self.nada_de(["2"], self.tudo(caio, decisao["id"]))

    def test_rd02_o_tipo_do_equipamento_cuja_principal_e_oculta_nao_se_define_nem_se_desfaz(self):
        self.acao("definir_tipo", host="host:3", tipo="olt")  # vai para a principal, e a frase diz o nome dela
        self.assertEqual((self.rascunho()[0]["alvo"], "10.2-SWT-BRAVO" in self.rascunho()[0]["texto"]), ("host:2", True))
        self.pedir("confirmar")
        caio = self.operador("2")
        self.pedir("estado", caio)
        for pedir in (self.acao, lambda acao, quem, **a: self.cliente(quem, acao, **a)):
            for acao, mais in (("definir_tipo", {"tipo": "switch"}), ("desfazer", {})):
                self.assertEqual(pedir(acao, caio, host="host:3", **mais), pedir(acao, caio, host="host:999", **mais))
        self.assertEqual(self.pedir("correcoes", caio)["correcoes"], [])
        self.nada_de(["2"], self.tudo(caio))

    def test_rd02_o_item_cuja_principal_passou_a_ser_oculta_nao_e_aplicado(self):
        do_sul = self.operador("3")
        self.acao("definir_tipo", do_sul, host="host:2", tipo="olt")
        self.acao("propor_correcao", do_sul, a="host:2", b="host:4")
        for item in self.dados["item.get"]:
            if item["key_"].startswith("snmp."):
                item["hostid"] = "3"
        self.reler()
        estado = self.pedir("confirmar", do_sul)
        self.assertEqual((estado["mensagens"][-1]["texto"], estado["versao"]), (f"O item 2 saiu do rascunho sem ser aplicado. {conversa._HOST_SAIU}", 0))
        self.assertEqual(estado["mensagens"][-2]["texto"], f"O item 1 saiu do rascunho sem ser aplicado. {conversa._HOST_SUMIU}")
        self.nada_de(["3"], estado)


if __name__ == "__main__":
    unittest.main()
