# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mesa de investigação (feature 006): as cinco superfícies, as ações e a rota `POST /api/v1/a2ui`. Toda resposta
passa por `conferir`: o validador do A2UI 1.0 (`a2ui-core`, como o `catalogo.md` ensina) e as regras do contrato
que ele não olha. As propostas da IA entram por um investigador de mentira, já como provas `ia`. No fim, o mapa
que uma pessoa cria na página e o botão que apaga (RD-30)."""
import contextlib
import dataclasses
import io
import json
import re
import sys
import threading
import types
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from agente import banco, coleta, config, correlacao, mesa, servidor, zabbix
from agente.provas import Prova
from agente.tests.test_correlacao import do_host, entre, fontes, item, walk_loc, walk_rem
from agente.tests.test_gabarito import AMOSTRA, Dados, ler
from agente.tests.test_investigador import uniao

with mock.patch.object(sys, "path", [str(Path(__file__).parent), *sys.path]):  # o roteiro importa o vizinho como script
    import conferir_zabbix

try:
    from a2ui.core import STRICT_VALIDATION, A2uiError, Catalog, MessageProcessor, MessageProcessorOptions
    from a2ui.core.basic_catalog import BasicCatalog
except ImportError:  # só dependência de teste: agente/requirements-teste.txt
    Catalog = None

CONTRATO = (Path(__file__).parents[2] / "_reversa_forward/006-mesa-a2ui/catalogo.md").read_text(encoding="utf-8")
BLOCOS = {f"{tipo}:{nome}": json.loads(texto)
          for tipo, nome, texto in re.findall(r"```json (exemplo|documento|pedido)=(\w+)\n(.*?)\n```", CONTRATO, re.S)}
PADRAO = ["Text", "Row", "Column", "List", "Card", "Divider", "Button", "TextField"]
TOKEN = "t" * 24
AGORA = 1800000123
SUPER = {"id": "7", "super": True, "hosts": None}
MALICIOSO = '<img src=x onerror=alert(1)> [clique](javascript:alert(1))'
# Duas propostas para o 104 da amostra `uniao`: uma com as portas, que cita um terceiro host no motivo, e uma sem.
COM_PORTA = Prova("ia", "host:104", "host:104", "gigabit-ethernet-1/1/7", "host:120", "ether3",
                  f'proposta da IA: só o 10.20 cita o host de volta, e não o 10.21-RB-POP-UNIAO {MALICIOSO} '
                  '(cita "POP-UNIAO"; "LINK-DELTA-7")', peso=55)
SEM_PORTA = Prova("ia", "host:121", "host:121", None, "host:104", None, "proposta da IA: palpite pelo nome", peso=40)
RECORTE = {"id": "ia:0123456789ab", "nome": "Anel do POP ALFA", "origem": "ia", "hosts": ["101", "102", "114"]}
A_TETA, A_IOTA = "lig:0f26af6fa189", "lig:ca6ca71d72ed"  # as duas versões de gigabit-ethernet-1/1/5 do 104 (RD-17)
ALFA_BETA = "lig:8899601a18b3"

if Catalog:
    _completo = BasicCatalog("1.0")
    CATALOGOS = [_completo.copy_with(components=[_completo.components[n] for n in PADRAO], functions=[]),
                 Catalog.from_json(BLOCOS["documento:catalogo"])]


def validar(envelopes) -> None:
    """Levanta `A2uiError` se a mesa recusaria a resposta (seção 4 do catálogo). Sem o `a2ui-core`, não confere."""
    if Catalog:
        MessageProcessor(CATALOGOS, options=MessageProcessorOptions(
            validation_config=STRICT_VALIDATION)).process_messages(envelopes)


def tudo(valor):
    """Todo objeto, lista e valor de uma resposta, em profundidade."""
    yield valor
    for filho in valor.values() if isinstance(valor, dict) else valor if isinstance(valor, list) else ():
        yield from tudo(filho)


def acao(qual: str, /, **contexto) -> dict:
    """O pedido que chega quando um botão é acionado (seção 6 do catálogo), ainda sem `usuario`."""
    return {"mensagem": {"version": "1.0", "action": {
        "name": qual, "surfaceId": "mesa", "sourceComponentId": "botao", "timestamp": "2026-12-23T06:30:21.034Z",
        "context": contexto}}}


class ComMesa(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.con, self.dados = banco.abrir(), uniao()
        self.detetive = types.SimpleNamespace(propostas=(COM_PORTA, SEM_PORTA), mapas=(RECORTE,),
                                              avisar=lambda *args: None)
        self.ciclo = servidor.Ciclo(self.con, self.detetive)
        self.lido_em = AGORA - 300  # cada leitura é 200 s depois da anterior, e cada pedido, 100 s depois da leitura
        self.girar(True)

    def girar(self, refazer: bool = False):
        """Uma leitura e um ciclo do funil: é nele que a decisão gravada passa a valer."""
        self.lido_em += 200
        self.resultado = self.ciclo(dataclasses.replace(ler(self.dados), lido_em=self.lido_em), refazer)
        return self.resultado

    def conferir(self, envelopes) -> dict:
        """As regras da seção 1 do catálogo, e o validador. Devolve o `createSurface`."""
        self.assertEqual(envelopes, json.loads(json.dumps(envelopes)))  # é JSON, e sobrevive à ida e volta pelo PHP
        validar(envelopes)
        apaga, cria = envelopes  # regra 1: sempre a tela inteira
        self.assertEqual(apaga, {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}})
        self.assertEqual((cria["version"], set(cria)), ("1.0", {"version", "createSurface"}))
        tela = cria["createSurface"]
        self.assertEqual((tela["surfaceId"], tela["catalogId"]), ("mesa", mesa.PADRAO))
        componentes = json.dumps(tela["components"], ensure_ascii=False)
        ids = [c["id"] for c in tela["components"]]
        self.assertEqual(len(ids), len(set(ids)))
        for ident in ids:  # regra 4
            self.assertRegex(ident, r"\A[A-Za-z0-9_]+\Z")
        for no in self.resultado.nos:  # regra 5: texto da rede só no dataModel, lido por @path
            self.assertNotIn(no["nome"], componentes)
        for prova in self.detetive.propostas:
            self.assertNotIn(prova.texto, componentes)
        self.assertNotIn("alert(1)", componentes)
        for valor in tudo(envelopes):  # regra 6: o PHP devolveria `{}` como `[]`, e chaves "0", "1"… como lista
            if isinstance(valor, dict):
                self.assertTrue(valor)
                self.assertFalse(all(chave.isdigit() for chave in valor), valor)
                self.assertNotIn("@call", valor)  # regra 8: nenhuma função
                if "event" in valor:  # regra 7
                    self.assertIn(valor["event"]["name"], mesa.ACOES)
                    self.assertTrue(valor["event"]["context"])
        for componente in tela["components"]:
            self.assertEqual(componente.get("@catalogId"), None if componente["component"] in PADRAO else mesa.PROPRIO)
        return tela

    def pedir(self, pedido: dict, usuario: dict = SUPER) -> dict:
        """Pedido à mesa → o `dataModel` da tela, com os componentes em `self.componentes`, por id."""
        envelopes = mesa.atender({**pedido, "usuario": usuario}, self.resultado, ler(self.dados), self.con,
                                 self.ciclo.vazias, self.detetive, relogio=lambda: self.lido_em + 100)
        tela = self.conferir(envelopes)
        self.componentes = {c["id"]: c for c in tela["components"]}
        return tela["dataModel"]

    def comum(self, *ocultos: str) -> dict:
        hosts = [h["hostid"] for h in self.dados["host.get"] if h["hostid"] not in ocultos]
        return {"id": "9", "super": False, "hosts": hosts}

    def propostas(self) -> tuple[str, str]:
        """Os ids das duas propostas, na ordem da fila: da mais confiável para a menos."""
        return entre(self.resultado, "104", "120")[0]["id"], entre(self.resultado, "104", "121")[0]["id"]


class Validacao(ComMesa):
    @unittest.skipUnless(Catalog, "instale agente/requirements-teste.txt para validar o A2UI")
    def test_o_validador_recusa_o_que_o_painel_recusaria(self):
        """Sem isto, um `validar` que aceitasse tudo passaria despercebido."""
        boa = mesa.atender({"abrir": "fila", "usuario": SUPER}, self.resultado, ler(self.dados), self.con)
        validar(boa)
        for estrago in ({"id": "solto", "component": "Text", "text": "x"},  # componente que a raiz não alcança
                        {"id": "root", "component": "Column", "children": ["posicao"], "cor": "azul"},
                        {"id": "posicao", "component": "Image", "url": "x"},  # fora dos oito aceitos
                        {"id": "cartao", "component": "CartaoLigacao", "@catalogId": mesa.PROPRIO}):  # sem `ligacao`
            ruim = json.loads(json.dumps(boa))
            pecas = ruim[1]["createSurface"]["components"]
            ruim[1]["createSurface"]["components"] = [p for p in pecas if p["id"] != estrago["id"]] + [estrago]
            with self.assertRaises(A2uiError, msg=estrago):
                validar(ruim)

    def test_todas_as_superficies_tem_a_forma_do_exemplo_do_catalogo(self):
        """Os mesmos componentes, com os mesmos ids, e as mesmas chaves no `dataModel`: é o que o painel espera."""
        feitas = {"dossie": {"abrir": "dossie", "alvo": ALFA_BETA}, "fila": {"abrir": "fila"},
                  "conflito": {"abrir": "conflito"}, "escada": {"abrir": "escada"}, "mapas": {"abrir": "mapas"},
                  "fila_vazia": acao("abrir_dossie", id="lig:000000000000")}
        for nome, pedido in feitas.items():
            dados, exemplo = self.pedir(pedido), BLOCOS[f"exemplo:{nome}"][1]["createSurface"]
            self.assertEqual({ident: c["component"] for ident, c in self.componentes.items()},
                             {c["id"]: c["component"] for c in exemplo["components"]}, nome)
            self.assertEqual(set(dados), set(exemplo["dataModel"]), nome)

    def test_rd30_os_pedidos_de_mapa_escritos_no_catalogo_valem_como_estao_e_dao_a_resposta_do_exemplo(self):
        """O diálogo "Criar mapa" da página é escrito a partir do `catalogo.md`: o pedido que está lá tem de passar
        pelo agente sem retoque, e a resposta tem de ser a do exemplo, com `salvo` só quando gravou."""
        self.detetive.mapas = ()
        for qual, nome in (("salvar_mapa", "mapas_salvo"), ("apagar_mapa", "mapas_apagado")):
            pedido, exemplo = json.loads(json.dumps(BLOCOS[f"pedido:{qual}"])), BLOCOS[f"exemplo:{nome}"]
            validar(exemplo)
            if qual == "apagar_mapa":  # apaga o mapa que o primeiro pedido criou
                pedido["mensagem"]["action"]["context"]["id"] = self.con.execute("SELECT id FROM mapa_aceito").fetchone()[0]
            dados, exemplo = self.pedir(pedido), exemplo[1]["createSurface"]
            self.assertEqual(self.componentes, {c["id"]: c for c in exemplo["components"]}, nome)
            do_exemplo = exemplo["dataModel"]
            if qual == "salvar_mapa":  # o id nasce no agente: o do exemplo é só um exemplo
                self.assertRegex(dados["salvo"], r"\Amanual:[0-9a-f]{12}\Z")
                do_exemplo = json.loads(json.dumps(do_exemplo).replace(do_exemplo["salvo"], dados["salvo"]))
            self.assertEqual(dados, do_exemplo, nome)
        # A tela do exemplo `mapas` também é a que o agente monta: uma sugestão, um mapa criado e um recorte aceito.
        exemplo = BLOCOS["exemplo:mapas"][1]["createSurface"]
        (sugestao,), (criado, aceito) = exemplo["dataModel"]["mapas"], exemplo["dataModel"]["guardados"]
        self.detetive.mapas = ({"id": sugestao["id"], "nome": sugestao["nome"], "origem": "ia", "hosts": ["107", "108"]},)
        for mapa, origem, hosts in ((aceito, "ia", ["101", "102", "114"]), (criado, "manual", ["101", "114"])):
            banco.guardar_mapa(self.con, {"id": mapa["id"], "nome": mapa["nome"], "origem": origem, "hosts": hosts}, "7", AGORA)
        self.assertEqual((self.pedir({"abrir": "mapas"}), self.componentes),
                         (exemplo["dataModel"], {c["id"]: c for c in exemplo["components"]}))


class Superficies(ComMesa):
    def test_rf01_dossie_explica_a_ligacao(self):
        dados = self.pedir({"abrir": "dossie", "alvo": ALFA_BETA})
        self.assertEqual(dados["ligacao"], {
            "id": ALFA_BETA, "nome_a": "10.1-CRS-POP-ALFA", "porta_a": "sfp-sfpplus2", "nome_b": "10.2-RB-POP-BETA",
            "porta_b": "sfp-sfpplus1", "camada": "fisica", "transporte": [], "estado": "vivo", "epicentro": False,
            "confianca": 95, "veredito": "confirmada", "conflito": False})
        # RD-14: cada prova pesa a base da fonte, no prato de quem a forneceu.
        self.assertEqual(dados["prato_a"]["titulo"], "10.1-CRS-POP-ALFA")
        self.assertEqual([(p["fonte"], p["peso"]) for p in dados["prato_a"]["provas"]],
                         [("lldp", 90), ("lldp", 90), ("descricao", 65), ("descricao", 65)])
        self.assertIn('vizinho LLDP "9.2-RB-POP-BETA"', dados["prato_a"]["provas"][0]["texto"])
        self.assertEqual(dados["prato_b"], {"titulo": "10.2-RB-POP-BETA", "provas": []})
        self.assertEqual(dados["vizinhanca"], {
            "nos": [{"id": "host:101", "nome": "10.1-CRS-POP-ALFA"}, {"id": "host:102", "nome": "10.2-RB-POP-BETA"},
                    {"id": "segmento:101:sfp-sfpplus1", "nome": "Segmento em sfp-sfpplus1"}],
            "ligacoes": [{"a": "host:101", "b": "host:102", "foco": True},
                         {"a": "host:101", "b": "segmento:101:sfp-sfpplus1"}]})
        # A ligação com o segmento: a prova do dono pesa no prato do segmento. E a de gerência, no de quem mede.
        segmento = self.pedir({"abrir": "dossie", "alvo": "lig:54d7450f2abe"})
        self.assertEqual((segmento["prato_a"]["provas"], segmento["prato_b"]["titulo"], len(segmento["prato_b"]["provas"])),
                         ([], "Segmento em sfp-sfpplus1", 1))
        gerencia = self.pedir({"abrir": "dossie", "alvo": "lig:5feb5922f087"})
        self.assertEqual((gerencia["ligacao"]["nome_b"], gerencia["prato_b"]["provas"][0]["peso"]), ("proxy-um", 10))
        # O botão "Ver o dossiê completo" da fila chega como ação e dá a mesma tela.
        self.assertEqual(self.pedir(acao("abrir_dossie", id=ALFA_BETA)), dados)

    def test_rf02_fila_uma_proposta_por_vez_com_aceitar_rejeitar_e_pular(self):
        primeira, segunda = self.propostas()
        dados = self.pedir({"abrir": "fila"})
        self.assertEqual((dados["posicao"], dados["ligacao"]["id"], dados["ligacao"]["confianca"]),
                         ("Proposta 1 de 2", primeira, 55))
        self.assertEqual(dados["motivo"], COM_PORTA.texto)  # o motivo da IA é um valor, lido por @path
        self.assertEqual(self.componentes["motivo"]["text"], {"@path": "/motivo"})
        self.assertEqual(dados["prato_a"]["provas"], [{"fonte": "ia", "peso": 55, "texto": COM_PORTA.texto}])
        self.assertIn({"a": "host:104", "b": "host:120", "proposta": True}, dados["vizinhanca"]["ligacoes"])
        # Um botão de cada, para os atalhos A, R e P, todos com o id da proposta no contexto.
        botoes = {c["action"]["event"]["name"]: c["action"]["event"]["context"]
                  for c in self.componentes.values() if c["component"] == "Button"}
        self.assertEqual(botoes, dict.fromkeys(("aceitar_ligacao", "rejeitar_ligacao", "pular_ligacao", "abrir_dossie"),
                                               {"id": primeira}))

        dados = self.pedir(acao("pular_ligacao", id=primeira))
        self.assertEqual((dados["posicao"], dados["ligacao"]["id"], dados["prato_b"]["provas"][0]["peso"]),
                         ("Proposta 2 de 2", segunda, 40))  # a prova veio do 121, a ponta `b`
        self.assertEqual(self.pedir(acao("pular_ligacao", id=segunda)), {
            "aviso": "Fim da fila. Propostas que ficaram sem decisão: 2. Abra a fila de novo para revê-las."})
        self.assertEqual(banco.decisoes(self.con), [])  # pular não decide nada

    def test_cenario_aceitar_uma_proposta_grava_autor_e_hora_e_vale_100_no_ciclo_seguinte(self):
        primeira, segunda = self.propostas()
        dados = self.pedir(acao("aceitar_ligacao", id=primeira))
        self.assertEqual((dados["posicao"], dados["ligacao"]["id"]), ("Proposta 1 de 1", segunda))  # traz a próxima
        self.assertNotIn("aviso", dados)
        (decisao,) = banco.decisoes(self.con)
        self.assertEqual((decisao["id"], decisao["veredito"], decisao["autor"], decisao["decidido_em"], decisao["fontes"]),
                         (primeira, "aceita", "7", AGORA, ["ia"]))
        self.assertEqual(self.pedir({"abrir": "fila"})["ligacao"]["id"], segunda)  # antes mesmo do ciclo seguinte
        (aceita,) = entre(self.girar(), "104", "120")  # pelo funil, em ciclo de estado: a decisão o refaz
        self.assertEqual((aceita["id"], fontes(aceita), aceita["confianca"], aceita["veredito"]),
                         (primeira, ["ia", "manual"], 100, "confirmada"))
        self.assertEqual(self.pedir({"abrir": "fila"})["posicao"], "Proposta 1 de 1")

    def test_cenario_ligacao_ja_decidida_em_outra_tela_explica_e_mostra_a_proxima(self):
        primeira, segunda = self.propostas()
        self.pedir(acao("rejeitar_ligacao", id=primeira))
        outra_pessoa = {"id": "8", "super": True, "hosts": None}
        for vez in ("antes do ciclo", "depois do ciclo"):
            dados = self.pedir(acao("aceitar_ligacao", id=primeira), outra_pessoa)
            self.assertEqual((dados["aviso"], dados["ligacao"]["id"]),
                             ("A ligação já tinha sido decidida em outra tela.", segunda), vez)
            self.assertEqual(self.componentes["root"]["children"][0], "aviso")
            self.assertEqual([(d["id"], d["veredito"], d["autor"]) for d in banco.decisoes(self.con)],
                             [(primeira, "rejeitada", "7")], vez)  # a primeira decisão não é trocada
            self.assertEqual(entre(self.girar(), "104", "120"), [], vez)  # RD-28: rejeitada não volta
        # Decidida a última, a fila acaba: a tela explica, sem erro. Ligação que nunca foi proposta também não se decide.
        self.assertEqual(self.pedir(acao("rejeitar_ligacao", id=segunda)), {"aviso": "Não há propostas esperando decisão."})
        self.assertEqual(self.pedir(acao("aceitar_ligacao", id=ALFA_BETA)), {
            "aviso": "A ligação já tinha sido decidida em outra tela. Não há propostas esperando decisão."})
        self.assertEqual(len(banco.decisoes(self.con)), 2)

    def test_rf03_conflito_mostra_as_duas_versoes_e_escolher_uma_rejeita_a_outra(self):
        dados = self.pedir({"abrir": "conflito"})
        self.assertEqual((dados["versao_a"]["id"], dados["versao_b"]["id"]), (A_TETA, A_IOTA))  # a mais confiável primeiro
        self.assertEqual(dados["explica"], "A porta gigabit-ethernet-1/1/5 de 10.4-SWT-DELTA aponta para dois hosts. "
                                           "Ficar com uma versão rejeita a outra. Conflitos em aberto: 1.")
        self.assertEqual((dados["ficar_a"], dados["ficar_b"]), ("Ficar com 10.11-SWT-TETA", "Ficar com 10.13-SWT-IOTA"))
        self.assertEqual((dados["versao_a"]["conflito"], dados["versao_a"]["epicentro"], dados["versao_a"]["estado"]),
                         (True, True, "queda"))
        self.assertEqual(dados["prato_a"], {"titulo": "10.11-SWT-TETA", "provas": [
            {"fonte": "mapa", "peso": 75, "texto": 'mapa do Zabbix "POP-TETA", rótulo "GE 5"'}]})
        self.assertEqual([(p["fonte"], p["peso"]) for p in dados["prato_b"]["provas"]], [("descricao", 65)])
        self.assertEqual(self.componentes["ficar_b"]["action"]["event"],
                         {"name": "resolver_conflito", "context": {"vencedora": A_IOTA, "perdedora": A_TETA}})
        self.assertEqual(self.componentes["ficar_b_texto"]["text"], {"@path": "/ficar_b"})  # nome de host é dado

        self.assertEqual(self.pedir(acao("resolver_conflito", vencedora=A_IOTA, perdedora=A_TETA)),
                         {"aviso": "Nenhuma porta em conflito."})
        self.assertEqual([(d["id"], d["veredito"], d["autor"], d["decidido_em"]) for d in banco.decisoes(self.con)],
                         [(A_TETA, "rejeitada", "7", AGORA)])
        self.girar()  # no ciclo seguinte a perdedora some, e a vencedora perde a marca e recupera os 20 pontos
        self.assertEqual(entre(self.resultado, "104", "111"), [])
        (fica,) = entre(self.resultado, "104", "113")
        self.assertEqual((fica["conflito"], fica["confianca"]), (False, 65))
        # De novo, ou com duas ligações que não disputam porta nenhuma: a tela explica, e nada é gravado.
        for vencedora, perdedora in ((A_IOTA, A_TETA), (ALFA_BETA, A_IOTA), (A_IOTA, A_IOTA)):
            self.assertEqual(self.pedir(acao("resolver_conflito", vencedora=vencedora, perdedora=perdedora)), {
                "aviso": "Este conflito já tinha sido resolvido em outra tela. Nenhuma porta em conflito."})
        self.assertEqual(len(banco.decisoes(self.con)), 1)

    def test_rd28_ligacao_rejeitada_que_volta_por_fonte_nova_pode_ser_decidida_de_novo(self):
        """A mesa só esconde a decisão que o resultado ainda não viu. A antiga o funil já aplicou: se a ligação voltou
        ao mapa, por prova de fonte nova com base 85 ou mais, o conflito dela aparece de novo."""
        self.pedir(acao("resolver_conflito", vencedora=A_IOTA, perdedora=A_TETA))
        self.assertEqual(self.pedir({"abrir": "conflito"}), {"aviso": "Nenhuma porta em conflito."})  # antes do ciclo
        self.girar()
        self.assertEqual(self.pedir({"abrir": "conflito"}), {"aviso": "Nenhuma porta em conflito."})  # e depois dele
        self.dados["item.get"] += [  # agora o 104 anuncia o TETA por LLDP, na mesma porta
            item("104", "tv.lldp.rem.walk", valor=walk_rem((5, 1, "10.11-SWT-TETA", ""))),
            item("104", "tv.lldp.loc.walk", valor=walk_loc({5: "gigabit-ethernet-1/1/5"}))]
        (voltou,) = entre(self.girar(True), "104", "111")
        self.assertEqual((voltou["id"], fontes(voltou), voltou["conflito"]), (A_TETA, ["lldp", "mapa"], True))
        dados = self.pedir({"abrir": "conflito"})
        self.assertEqual((dados["versao_a"]["id"], dados["versao_b"]["id"]), (A_TETA, A_IOTA))
        self.pedir(acao("resolver_conflito", vencedora=A_TETA, perdedora=A_IOTA))
        self.assertEqual(entre(self.girar(), "104", "113"), [])
        self.assertEqual({d["id"]: d["decidido_em"] for d in banco.decisoes(self.con)},
                         {A_TETA: AGORA, A_IOTA: AGORA + 400})  # duas leituras depois

    def test_rf04_escada_usa_os_degraus_da_004(self):
        degraus = coleta.resposta(self.resultado, ler(self.dados), self.ciclo.vazias, True)["degraus"]
        dados = self.pedir({"abrir": "escada"})
        self.assertEqual(dados["resumo"], f"Hosts na escada de coleta: {len(degraus)}. O próximo passo de cada um:")
        self.assertEqual([d["nome"] for d in dados["degraus"]], [d["nome"] for d in degraus])
        # O 103 já tem o item LLDP, com uma coleta vazia só: o passo é esperar, não vincular o que já está vinculado.
        do_103 = next(d for d in dados["degraus"] if d["nome"] == "10.3-SWT-GAMA")
        self.assertEqual(do_103, {"nome": "10.3-SWT-GAMA", "acao": "Aguardar a próxima coleta e conferir o item no Zabbix.",
                                  "motivo": "Huawei · " + next(d["motivo"] for d in degraus if d["host"] == "103")})
        self.assertIn("já está vinculado", do_103["motivo"])
        self.assertEqual(next(d for d in dados["degraus"] if d["nome"] == "10.4-SWT-DELTA"), {
            "nome": "10.4-SWT-DELTA", "acao": "Vincular o template TV Vizinhança por SNMP Datacom.",
            "motivo": "Datacom · O host responde por SNMP e não tem item LLDP."})
        for degrau in dados["degraus"]:  # o passo mostrado nunca contradiz o motivo do mesmo host
            self.assertFalse("Vincular" in degrau["acao"] and "já está vinculado" in degrau["motivo"], degrau)
        self.assertEqual({d["degrau"] for d in degraus} - set(mesa._PASSO), set())
        self.assertEqual(set(mesa._PASSO), {"aplicar_snmp", "aguardar_coleta", "liberar_mib", "outra_ponta", "roteador", "ssh",
                                            "formato_desconhecido", "tag", "cego"})
        # A segunda coleta vazia, contada pelo ciclo, muda o passo na mesa também.
        self.ciclo.vazias = {"103": ("1800003570", 2)}
        do_103 = next(d for d in self.pedir({"abrir": "escada"})["degraus"] if d["nome"] == "10.3-SWT-GAMA")
        self.assertEqual(do_103["acao"], "Ligar o LLDP no equipamento ou liberar a MIB LLDP na visão SNMP.")

    def test_rf05_mapas_aceitar_ou_renomear_e_o_aceito_aparece_no_seletor(self):
        dados = self.pedir({"abrir": "mapas"})
        self.assertEqual(dados, {
            "resumo": "Recortes sugeridos pelo investigador: 1. Ajuste o nome, se quiser, e aceite.",
            "mapas": [{"id": RECORTE["id"], "nome": "Anel do POP ALFA",
                       "hosts": "Hosts (3): 10.1-CRS-POP-ALFA, 10.2-RB-POP-BETA, 10.14-RB-LAMBDA"}],
            "resumo_guardados": "Nenhum mapa criado na página nem recorte aceito.", "guardados": []})
        # O campo escreve em `nome` do item e a ação lê o mesmo `nome`: é assim que a pessoa renomeia.
        self.assertEqual(self.componentes["sugestao_nome"]["value"], {"@path": "nome"})
        self.assertEqual(self.componentes["sugestao_aceitar"]["action"]["event"],
                         {"name": "aceitar_mapa", "context": {"id": {"@path": "id"}, "nome": {"@path": "nome"}}})

        renomeado = "  Anel\tnorte\n" + MALICIOSO + "x" * 80
        # Uma linha, no tamanho dos nomes da IA, sem o espaço que o corte deixaria no fim; continua sendo só texto.
        nome = "Anel norte <img src=x onerror=alert(1)>"
        self.assertEqual(("Anel norte " + MALICIOSO)[:40], nome + " ")
        self.assertEqual(self.pedir(acao("aceitar_mapa", id=RECORTE["id"], nome=renomeado)), {
            "aviso": "Mapa aceito: aparece no seletor na próxima leitura.",
            "resumo": "Nenhum recorte sugerido pelo investigador.", "mapas": [],
            "resumo_guardados": "Mapas criados na página ou aceitos: 1. Apagar tira o mapa do seletor; os hosts "
                                "continuam no mapa total.",
            "guardados": [{"id": RECORTE["id"], "nome": nome, "hosts": "Sugerido pela IA e aceito · Hosts (3): "
                           "10.1-CRS-POP-ALFA, 10.2-RB-POP-BETA, 10.14-RB-LAMBDA"}]})
        self.assertEqual(self.con.execute("SELECT * FROM mapa_aceito").fetchall(),
                         [(RECORTE["id"], nome, '["101", "102", "114"]', "7", AGORA, "ia", "[]")])
        aceito = {"id": RECORTE["id"], "nome": nome, "origem": "ia", "hosts": ["101", "102", "114"], "estado": "vivo"}
        self.assertNotIn(aceito, correlacao.lista_de_mapas(self.resultado)["mapas"])
        self.girar()  # ciclo de estado: o mapa aceito refaz a estrutura, como a decisão
        self.assertEqual(correlacao.lista_de_mapas(self.resultado)["mapas"][-1], aceito)
        self.assertEqual([no["id"] for no in correlacao.topologia(self.resultado, RECORTE["id"])["nos"]],
                         ["host:101", "host:102", "host:114", "segmento:101:sfp-sfpplus1"])
        # Aceitar de novo, ou um id que a IA não sugeriu, só explica. Nome vazio fica com o sugerido.
        for ident in (RECORTE["id"], "ia:ffffffffffff"):
            self.assertEqual(self.pedir(acao("aceitar_mapa", id=ident, nome="Outro"))["aviso"],
                             "Este recorte já tinha sido aceito, ou não é mais sugerido.")
        self.detetive.mapas = ({**RECORTE, "id": "ia:ba9876543210", "hosts": ["105", "106", "999"]},)
        self.assertEqual(self.pedir({"abrir": "mapas"})["mapas"][0]["hosts"], "Hosts (2): PTP-EPSILON-ZETA, PTP-ZETA-EPSILON")
        self.pedir(acao("aceitar_mapa", id="ia:ba9876543210", nome=" \n "))
        # Host que saiu do Zabbix sai do mapa aceito; a lista do contrato continua em dia. Ele vai em `ausentes`, só
        # para o filtro de permissão do módulo: o recorte foi aceito com ele, e só o recebe quem enxergava o conjunto.
        self.assertEqual(correlacao.lista_de_mapas(self.girar())["mapas"][-1],
                         {"id": "ia:ba9876543210", "nome": "Anel do POP ALFA", "origem": "ia", "hosts": ["105", "106"],
                          "ausentes": ["999"], "estado": "vivo"})

    def test_rd27_nome_do_mapa_aceito_sai_sem_caractere_de_controle(self):
        """O nome digitado é dado (RD-27). NUL, ESC e a marca que inverte a escrita (U+202E) não são espaço: o
        `split` sozinho os deixaria no nome que vai para o seletor de mapas."""
        self.pedir(acao("aceitar_mapa", id=RECORTE["id"], nome="Anel\x00norte\x1b[31m \u202eAFLA"))
        self.assertEqual(self.con.execute("SELECT nome FROM mapa_aceito").fetchall(), [("Anel norte [31m AFLA",)])

    def test_sem_ia_e_sem_nada_a_decidir_cada_superficie_explica(self):
        """Fila vazia não é falha (seção 1 do catálogo): é uma tela com um texto."""
        self.dados["map.get"] = []  # sem o mapa do Zabbix, a porta 5 do 104 só aponta para o 113
        self.detetive.propostas, self.detetive.mapas = (), ()
        self.girar(True)
        self.assertEqual(self.pedir({"abrir": "fila"}), {"aviso": "Não há propostas esperando decisão."})
        self.assertEqual(self.pedir({"abrir": "conflito"}), {"aviso": "Nenhuma porta em conflito."})
        self.assertEqual(self.pedir({"abrir": "mapas"}), {"resumo": "Nenhum recorte sugerido pelo investigador.", "mapas": [],
                                                           "resumo_guardados": "Nenhum mapa criado na página nem recorte aceito.", "guardados": []})
        # Proxy não dá passagem: o dossiê de um órfão não traz os outros órfãos que o mesmo proxy mede.
        self.assertGreater(sum(ligacao["b"] == "proxy:1" for ligacao in self.resultado.ligacoes), 1)
        self.assertEqual(self.pedir({"abrir": "dossie", "alvo": "lig:5feb5922f087"})["vizinhanca"], {
            "nos": [{"id": "host:109", "nome": "SITE-INSTITUCIONAL"}, {"id": "proxy:1", "nome": "proxy-um"}],
            "ligacoes": [{"a": "host:109", "b": "proxy:1", "foco": True}]})
        vazia = mesa._escada([])
        self.conferir(vazia)
        self.assertEqual(vazia[1]["createSurface"]["dataModel"], {
            "resumo": "Nenhum host na escada de coleta: todos têm vizinhança medida.", "degraus": []})


class Permissao(ComMesa):
    def test_rf08_nenhuma_superficie_cita_host_fora_de_usuario_hosts(self):
        """Um host oculto por vez, o dossiê de cada ligação: nem o nome nem o id dele aparecem, em lugar nenhum."""
        nomes = {h["hostid"]: h["name"] for h in self.dados["host.get"]}
        sumiu = {"aviso": mesa._SUMIU}
        for oculto, nome in nomes.items():
            for ligacao in self.resultado.ligacoes:
                dados = self.pedir({"abrir": "dossie", "alvo": ligacao["id"]}, self.comum(oculto))
                resposta = json.dumps(dados, ensure_ascii=False)
                self.assertNotIn(nome, resposta, (oculto, ligacao["id"]))
                self.assertNotIn(f"host:{oculto}", resposta, (oculto, ligacao["id"]))
                self.assertNotIn(f"segmento:{oculto}:", resposta, (oculto, ligacao["id"]))
                tem_ponta_oculta = oculto in (mesa._dono(ligacao["a"]), mesa._dono(ligacao["b"]))
                self.assertEqual(dados == sumiu, tem_ponta_oculta, (oculto, ligacao["id"]))

    def test_rf08_mini_vizinhanca_e_dossie_de_quem_nao_ve_o_teta(self):
        # Quem vê tudo: a vizinhança do 104–113 mostra o 111, e a ligação está em conflito com a do 111.
        tudo_ = self.pedir({"abrir": "dossie", "alvo": A_IOTA}, self.comum())
        self.assertIn({"id": "host:111", "nome": "10.11-SWT-TETA"}, tudo_["vizinhanca"]["nos"])
        self.assertEqual((tudo_["ligacao"]["conflito"], tudo_["ligacao"]["confianca"]), (True, 45))
        # Quem não vê o 111: ele some do desenho, e com ele a marca de conflito e os 20 pontos, que o denunciariam.
        dados = self.pedir({"abrir": "dossie", "alvo": A_IOTA}, self.comum("111"))
        self.assertEqual([no["id"] for no in dados["vizinhanca"]["nos"]],
                         ["host:104", "host:113", "host:103", "host:120", "host:121"])
        self.assertEqual({no for l in dados["vizinhanca"]["ligacoes"] for no in (l["a"], l["b"])},
                         {no["id"] for no in dados["vizinhanca"]["nos"]})
        self.assertEqual((dados["ligacao"]["conflito"], dados["ligacao"]["confianca"], dados["ligacao"]["veredito"]),
                         (False, 65, "provavel"))
        # Ponta oculta responde igual a ligação que não existe.
        self.assertEqual(self.pedir({"abrir": "dossie", "alvo": A_TETA}, self.comum("111")),
                         self.pedir({"abrir": "dossie", "alvo": "lig:000000000000"}, self.comum("111")))
        # Segmento some com o dono, e a prova fornecida por nó oculto sai: sem prova, a ligação não aparece.
        self.assertEqual(self.pedir({"abrir": "dossie", "alvo": "lig:54d7450f2abe"}, self.comum("101")), {"aviso": mesa._SUMIU})

    def test_rf08_motivo_da_ia_so_para_quem_decide(self):
        """O motivo é texto livre da IA e cita o 10.21, que este usuário não enxerga."""
        primeira, _ = self.propostas()
        resposta = json.dumps(self.pedir({"abrir": "dossie", "alvo": primeira}, self.comum("121")), ensure_ascii=False)
        self.assertNotIn("10.21-RB-POP-UNIAO", resposta)
        self.assertIn(mesa._SO_QUEM_DECIDE, resposta)
        self.assertIn("10.21-RB-POP-UNIAO", json.dumps(self.pedir({"abrir": "dossie", "alvo": primeira}), ensure_ascii=False))

    def test_rf08_nome_do_sysmap_so_para_quem_decide(self):
        """O nome do mapa do Zabbix é texto livre de um objeto com permissão própria, que o agente não conhece:
        pode citar host ou cliente que este usuário não enxerga."""
        self.dados["map.get"][0]["name"] = "CLIENTE-FICTICIO - anel do 10.13-SWT-IOTA"
        self.girar(True)
        dados = self.pedir({"abrir": "dossie", "alvo": A_TETA}, self.comum("113"))
        self.assertEqual(dados["prato_a"]["provas"], [{"fonte": "mapa", "peso": 75, "texto": "mapa do Zabbix"}])
        resposta = json.dumps(dados, ensure_ascii=False)
        for oculto in ("FICTICIO", "IOTA"):
            self.assertNotIn(oculto, resposta)
        self.assertEqual(self.pedir({"abrir": "dossie", "alvo": A_TETA})["prato_a"]["provas"][0]["texto"],
                         'mapa do Zabbix "CLIENTE-FICTICIO - anel do 10.13-SWT-IOTA", rótulo "GE 5"')

    def test_rf08_ponto_desenhado_nao_conta_o_estado_nem_os_mapas_de_quem_o_usuario_nao_ve(self):
        """O ponto junta o estado de todos os ligados nele: quem não enxerga todos lê o mesmo com os ocultos de pé ou não."""
        def torre(ident):
            return {"sysmapid": ident, "name": f"TORRE-{ident}", "links": [
                {"linkid": h, "selementid1": h, "selementid2": "9", "label": ""} for h in ("111", "112")], "selements": [
                *({"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in ("111", "112")),
                {"selementid": "9", "elementtype": "4", "elements": []}]}
        self.dados["map.get"] += [torre("71"), torre("72")]
        self.girar(True)
        alvo = next(l for l in self.resultado.ligacoes if (l["a"], l["b"]) == ("host:111", "segmento:111:desenho"))
        self.assertEqual(alvo["estado"], "sombra")  # o 111 e o 112 estão caídos
        visao = mesa.Visao(self.resultado, {h["hostid"] for h in self.dados["host.get"]} - {"112"}).ligacao(alvo["id"])
        self.assertEqual((visao["estado"], visao["epicentro"]), ("queda", True))
        self.assertEqual([p["texto"] for p in visao["provas"]], ["mapa do Zabbix"])
        self.assertEqual(len(mesa.Visao(self.resultado).ligacao(alvo["id"])["provas"]), 2)

    def test_rd35_a_vizinhanca_que_so_um_segmento_oculto_explica_e_nao_identificada(self):
        """A mesma regra do filtro do PHP: a falta do rótulo contaria que há um host oculto entre os dois."""
        def vista(campos, hosts):
            ligacoes = tuple({**l, **campos} if l["id"] == ALFA_BETA else l for l in self.resultado.ligacoes)
            return mesa.Visao(dataclasses.replace(self.resultado, ligacoes=ligacoes), hosts).ligacao(ALFA_BETA)
        todos = {h["hostid"] for h in self.dados["host.get"]}
        do_111 = {"segmentos": ["segmento:111:ether1"]}
        self.assertEqual(vista(do_111, todos - {"111"}), vista({"tecnologia": "nao_identificada"}, todos - {"111"}))
        self.assertEqual(vista(do_111, todos), vista({}, todos))
        self.assertEqual(vista({**do_111, "tecnologia": "gre"}, todos - {"111"})["tecnologia"], "gre")
        # A LAN-to-LAN com um host oculto nas portas que a guarda conferiu é a que não passou nela.
        lan = {"tecnologia": "lan_to_lan", "vistos": ["host:103", "host:111"]}
        for campos, ocultos, tipo in ((lan, "", "lan_to_lan"), (lan, "111", "nao_identificada"), ({**lan, "segmentos": ["segmento:104:ether1"]}, "111", None),
                                      ({**lan, **do_111}, "111", "nao_identificada"), ({**lan, "definido": True}, "111", "lan_to_lan")):
            l = vista(campos, todos - {ocultos})
            self.assertEqual((l.get("tecnologia"), "vistos" in l), (tipo, False), (campos, ocultos))

    def test_rf08_as_frases_fixas_sao_as_do_filtro_do_php(self):
        """O dossiê da 003 (PHP) e o da mesa trocam o texto das mesmas fontes pelas mesmas frases: fonte de texto
        livre que entrar em um filtro e não no outro vaza em uma das duas telas."""
        php = (Path(__file__).parents[2] / "topology/FiltroPermissao.php").read_text(encoding="utf-8")
        fontes_do_php = php.split("public const FONTES = [")[1].split("];")[0]
        self.assertEqual(dict(re.findall(r"'(\w+)'\s*=>\s*'([^']*)'", fontes_do_php)), mesa._RESERVADO)

    def test_rf08_so_super_admin_decide_e_so_ele_abre_as_outras_superficies(self):
        primeira, _ = self.propostas()
        comum = self.comum()
        proibidos = [acao("aceitar_ligacao", id=primeira), acao("rejeitar_ligacao", id=primeira),
                     acao("pular_ligacao", id=primeira), acao("resolver_conflito", vencedora=A_IOTA, perdedora=A_TETA),
                     acao("aceitar_mapa", id=RECORTE["id"], nome="x"), acao("salvar_mapa", nome="x", hosts=["101"]),
                     acao("apagar_mapa", id=RECORTE["id"]),
                     {"abrir": "fila"}, {"abrir": "conflito"}, {"abrir": "escada"}, {"abrir": "mapas"}]
        usuarios = [comum, {**comum, "super": "true"}, {**comum, "super": 1}, {**comum, "hosts": None},
                    {"id": "9", "super": True, "hosts": comum["hosts"]}]  # `hosts` é null só com super, e vice-versa
        for pedido in proibidos:
            for usuario in usuarios:
                with self.assertRaises(mesa.Recusa, msg=(pedido, usuario)):
                    self.pedir(pedido, usuario)
        self.assertEqual(banco.decisoes(self.con), [])
        self.assertEqual(self.con.execute("SELECT count(*) FROM mapa_aceito").fetchone(), (0,))
        self.assertIn("ligacao", self.pedir(acao("abrir_dossie", id=ALFA_BETA), comum))  # o que o usuário comum pode

    def test_pedido_fora_do_contrato_e_recusado(self):
        primeira, _ = self.propostas()
        ruins = [{}, {"abrir": "fila", **acao("pular_ligacao", id=primeira)}, {"abrir": "painel"}, {"abrir": ["fila"]},
                 {"abrir": "dossie"}, {"abrir": "dossie", "alvo": "lig:XYZ"}, {"abrir": "dossie", "alvo": 7},
                 {"mensagem": "aceitar"}, {"mensagem": {"action": {"name": "apagar_tudo", "context": {"id": primeira}}}},
                 {"mensagem": {"action": {"name": ["aceitar_ligacao"], "context": {"id": primeira}}}},
                 acao("aceitar_ligacao"), acao("aceitar_ligacao", id="lig:1"), acao("aceitar_ligacao", id=None),
                 acao("resolver_conflito", vencedora=A_IOTA), acao("abrir_dossie", ligacao=primeira)]
        for pedido in ruins:
            with self.assertRaises(mesa.Recusa, msg=pedido):
                self.pedir(pedido)
        for usuario in (None, "7", {}, {"id": 7, "super": True, "hosts": None}, {"id": "", "super": True, "hosts": None},
                        {"id": "7", "hosts": None}, {"id": "9", "super": False, "hosts": "101"},
                        {"id": "9", "super": False, "hosts": [101]}):
            with self.assertRaises(mesa.Recusa, msg=usuario):
                self.pedir({"abrir": "dossie", "alvo": ALFA_BETA}, usuario)
        for pedido in (None, [], "fila"):
            with self.assertRaises(mesa.Recusa):
                mesa.atender(pedido, self.resultado, ler(self.dados), self.con)
        self.assertEqual(banco.decisoes(self.con), [])


class MapasGuardados(ComMesa):
    """RD-30: o mapa que uma pessoa cria na página, escolhendo os hosts, e o botão que apaga o criado e o aceito."""

    def guardados(self) -> list:
        return [(mapa["origem"], mapa["nome"], mapa["hosts"]) for mapa in banco.mapas_guardados(self.con)]

    def test_rd30_salvar_mapa_cria_com_id_proprio_e_com_o_id_troca_nome_e_hosts(self):
        dados = self.pedir(acao("salvar_mapa", nome="  Anel\tnorte\n" + MALICIOSO + "x" * 80, hosts=["114", "101", "999999"]))
        ident, nome = dados["salvo"], "Anel norte <img src=x onerror=alert(1)>"  # a limpeza e o corte do `aceitar_mapa`
        self.assertRegex(ident, r"\Amanual:[0-9a-f]{12}\Z")
        self.assertEqual(dados["aviso"], "Mapa criado. Hosts que não estão na leitura do Zabbix e ficaram de fora: 1.")
        self.assertEqual(dados["guardados"], [{"id": ident, "nome": nome,
                                               "hosts": "Criado na página · Hosts (2): 10.1-CRS-POP-ALFA, 10.14-RB-LAMBDA"}])
        self.assertEqual(self.con.execute("SELECT * FROM mapa_aceito").fetchall(),
                         [(ident, nome, '["101", "114"]', "7", AGORA, "manual", "[]")])
        self.assertEqual(self.componentes["guardado_apagar"]["action"]["event"],
                         {"name": "apagar_mapa", "context": {"id": {"@path": "id"}}})
        # Os mesmos casos de `tests/PortaoMesaTest.php`, com o mesmo resultado: a limpeza do portão é a do agente.
        for digitado, limpo in (("Anel\x00norte\x1b[31m \u202eAFLA", "Anel norte [31m AFLA"), ("á" * 41, "á" * 40),
                                ("Anel\xa0\u2003do\u2028norte", "Anel do norte"), ("a" * 39 + " b", "a" * 39)):
            self.assertEqual(mesa._nome_de_mapa(digitado), limpo)
        # No ciclo seguinte o mapa está na lista do contrato, no fim, e abre com os hosts dele e os vizinhos diretos.
        self.assertNotIn(ident, [m["id"] for m in correlacao.lista_de_mapas(self.resultado)["mapas"]])
        self.assertEqual(correlacao.lista_de_mapas(self.girar())["mapas"][-1],
                         {"id": ident, "nome": nome, "origem": "manual", "hosts": ["101", "114"], "estado": "vivo"})
        self.assertEqual([no["id"] for no in correlacao.topologia(self.resultado, ident)["nos"]],
                         ["host:101", "host:102", "host:114", "segmento:101:sfp-sfpplus1"])
        # Com o id, o mesmo mapa muda de nome e de hosts, e o id fica.
        dados = self.pedir(acao("salvar_mapa", id=ident, nome="Só o BETA", hosts=["102"]))
        self.assertEqual((dados["salvo"], dados["aviso"], self.guardados()), (ident, "Mapa atualizado.", [("manual", "Só o BETA", ["102"])]))
        # Sem o id é outro mapa, mesmo com o mesmo nome e os mesmos hosts.
        outro = self.pedir(acao("salvar_mapa", nome="Só o BETA", hosts=["102"]))["salvo"]
        self.assertNotEqual(outro, ident)
        self.assertEqual(self.guardados(), [("manual", "Só o BETA", ["102"])] * 2)

    def test_rd30_salvar_mapa_recusa_o_que_foge_do_contrato_e_explica_o_que_nao_gravou(self):
        ruins = [dict(hosts=["101"]), dict(nome="", hosts=["101"]), dict(nome=" \n\x00 ", hosts=["101"]), dict(nome=7, hosts=["101"]),
                 dict(nome="x"), dict(nome="x", hosts=[]), dict(nome="x", hosts="101"), dict(nome="x", hosts={"0": "101"}),
                 dict(nome="x", hosts=[101]), dict(nome="x", hosts=["host:101"]), dict(nome="x", hosts=["101", "101"]),
                 dict(nome="x", hosts=["1" * 21]), dict(nome="x", hosts=["١٠١"]), dict(nome="x", hosts=["101\n"]),
                 dict(nome="x", hosts=[str(n) for n in range(501)]),
                 dict(nome="x", hosts=["101"], id="ia:0123456789ab"), dict(nome="x", hosts=["101"], id="manual:XYZ"),
                 dict(nome="x", hosts=["101"], id=""), dict(nome="x", hosts=["101"], id=7)]
        for contexto in ruins:
            with self.assertRaises(mesa.Recusa, msg=contexto):
                self.pedir(acao("salvar_mapa", **contexto))
        # 500 hostids cabem. Nenhum deles está na leitura: o mapa não é gravado, e a tela diz por quê.
        dados = self.pedir(acao("salvar_mapa", nome="x", hosts=[str(n) for n in range(900000, 900500)]))
        self.assertEqual(dados["aviso"], "Nenhum dos hosts escolhidos está na leitura do Zabbix: o mapa não foi salvo.")
        self.assertNotIn("salvo", dados)
        # Com o id de um mapa que já não existe, apagado em outra tela, nada nasce no lugar dele.
        dados = self.pedir(acao("salvar_mapa", id="manual:0123456789ab", nome="x", hosts=["101"]))
        self.assertEqual(dados["aviso"], "Este mapa não existe mais: pode ter sido apagado em outra tela. Nada foi salvo.")
        self.assertNotIn("salvo", dados)
        self.assertEqual(self.guardados(), [])

    def test_014_salvar_mapa_por_tag_e_o_que_fica_vazio_continua_na_mesa(self):
        for hid, valor in (("101", "Centro"), ("114", "Centro"), ("102", MALICIOSO)):
            do_host(self.dados, hid)["tags"].append({"tag": "pop", "value": valor})
        self.girar(True)
        centro, qualquer = {"tag": "pop", "valor": "Centro"}, {"tag": "pop", "valor": ""}
        dados = self.pedir(acao("salvar_mapa", nome="POP Centro", hosts=[], tags=[{**centro, "outro": "x"}]))
        ident = dados["salvo"]
        self.assertEqual((dados["aviso"], dados["guardados"]), ("Mapa criado.", [
            {"id": ident, "nome": "POP Centro", "hosts": "Criado na página · Tags: pop: Centro · Hosts (2): 10.1-CRS-POP-ALFA, 10.14-RB-LAMBDA"}]))
        guardado = {"id": ident, "nome": "POP Centro", "origem": "manual", "hosts": [], "tags": [centro]}
        self.assertEqual(banco.mapas_guardados(self.con), [guardado])
        self.assertEqual(correlacao.lista_de_mapas(self.girar())["mapas"][-1], {**guardado, "hosts": ["101", "114"], "fixos": [], "estado": "vivo"})
        # Com o id, troca também as tags; sem `tags`, o mapa fica só com os escolhidos a dedo.
        dados = self.pedir(acao("salvar_mapa", id=ident, nome="POP", hosts=["103"], tags=[qualquer]))
        self.assertEqual(dados["guardados"][0]["hosts"], "Criado na página · Tags: pop: qualquer valor · Hosts (4): "
                         "10.1-CRS-POP-ALFA, 10.2-RB-POP-BETA, 10.3-SWT-GAMA, 10.14-RB-LAMBDA")
        self.pedir(acao("salvar_mapa", id=ident, nome="POP", hosts=["103"]))
        self.assertEqual(banco.mapas_guardados(self.con), [{"id": ident, "nome": "POP", "origem": "manual", "hosts": ["103"]}])
        # Sem nenhum host agora, não grava; com um escolhido a dedo, a tag que ninguém tem ainda pode esperar.
        ninguem = {"tag": "pop", "valor": "Sul"}
        dados = self.pedir(acao("salvar_mapa", id=ident, nome="Sul", hosts=[], tags=[ninguem, {"tag": "tv:mapa", "valor": ""}]))
        self.assertEqual((dados["aviso"], dados.get("salvo")),
                         ("Nenhum host tem as tags escolhidas na leitura do Zabbix: o mapa não foi salvo.", None))
        self.assertEqual(self.guardados(), [("manual", "POP", ["103"])])
        self.assertEqual(self.pedir(acao("salvar_mapa", id=ident, nome="Sul", hosts=["103"], tags=[ninguem]))["salvo"], ident)
        # A tag que some dos hosts tira o mapa do seletor, e não da mesa, onde ele se apaga.
        self.pedir(acao("salvar_mapa", id=ident, nome="POP Centro", hosts=[], tags=[centro]))
        for hid in ("101", "114"):
            do_host(self.dados, hid)["tags"].pop()
        self.assertNotIn(ident, [m["id"] for m in correlacao.lista_de_mapas(self.girar(True))["mapas"]])
        self.assertEqual(self.pedir({"abrir": "mapas"})["guardados"],
                         [{"id": ident, "nome": "POP Centro", "hosts": "Criado na página · Tags: pop: Centro · Nenhum host agora"}])
        self.assertEqual(self.pedir(acao("apagar_mapa", id=ident))["guardados"], [])
        # O que foge do contrato é recusa: os mesmos casos de `tests/PortaoMesaTest.php`.
        for tags in ("pop", {"tag": "pop", "valor": ""}, ["pop"], [{"tag": "pop"}], [{"valor": "Centro"}], [{"tag": "", "valor": "x"}],
                     [{"tag": 7, "valor": "x"}], [{"tag": "pop", "valor": None}], [{"tag": "x" * 256, "valor": ""}],
                     [{"tag": "pop", "valor": "x" * 256}], [centro, centro], [{"tag": "pop", "valor": str(n)} for n in range(21)]):
            with self.assertRaises(mesa.Recusa, msg=tags):
                self.pedir(acao("salvar_mapa", nome="x", hosts=["101"], tags=tags))
        with self.assertRaises(mesa.Recusa):
            self.pedir(acao("salvar_mapa", nome="x", hosts=[], tags=[]))
        with self.assertRaises(mesa.Recusa):
            self.pedir(acao("salvar_mapa", nome="x", tags=[centro]))

    def test_rd30_apagar_mapa_vale_para_o_criado_e_para_o_aceito_por_engano(self):
        ident = self.pedir(acao("salvar_mapa", nome="Anel norte", hosts=["101", "114"]))["salvo"]
        self.pedir(acao("aceitar_mapa", id=RECORTE["id"], nome=""))
        dados = self.pedir({"abrir": "mapas"})
        # Na tela e na lista do contrato, o criado na página vem antes do recorte aceito. Aceito, o recorte não é mais sugestão.
        self.assertEqual(([m["id"] for m in dados["guardados"]], dados["mapas"]), ([ident, RECORTE["id"]], []))
        self.assertEqual([m["id"] for m in correlacao.lista_de_mapas(self.girar())["mapas"][-2:]], [ident, RECORTE["id"]])
        # Apagado, o recorte aceito por engano volta a ser só sugestão; o mapa criado continua.
        dados = self.pedir(acao("apagar_mapa", id=RECORTE["id"]))
        self.assertEqual(dados["aviso"], "Mapa apagado: Anel do POP ALFA. Os hosts dele continuam no mapa total.")
        self.assertEqual(([m["id"] for m in dados["mapas"]], [m["id"] for m in dados["guardados"]]), ([RECORTE["id"]], [ident]))
        dados = self.pedir(acao("apagar_mapa", id=ident))
        self.assertEqual((dados["guardados"], self.con.execute("SELECT count(*) FROM mapa_aceito").fetchone()), ([], (0,)))
        # No ciclo seguinte os dois saem da lista de mapas, e os hosts deles seguem no mapa total.
        self.assertEqual({m["origem"] for m in correlacao.lista_de_mapas(self.girar())["mapas"]}, {"zabbix", "tag"})
        self.assertLessEqual({"host:101", "host:114"}, {no["id"] for no in correlacao.topologia(self.resultado)["nos"]})
        # De novo, ou um id que ninguém guardou, só explica. O que a mesa não guarda, ou vem fora do formato, é recusa.
        for sumido in (ident, "ia:ffffffffffff"):
            self.assertEqual(self.pedir(acao("apagar_mapa", id=sumido))["aviso"], "Este mapa já tinha sido apagado.")
        for ruim in ("zabbix:1", "tag:71ab40637eb6", "manual:XYZ", "ia:1", "auto:101", 7, None, ["manual:0123456789ab"]):
            with self.assertRaises(mesa.Recusa, msg=ruim):
                self.pedir(acao("apagar_mapa", id=ruim))

    def test_o_roteiro_do_zabbix_de_teste_apaga_o_mapa_que_criou_mesmo_que_a_lista_nao_o_traga(self):
        """`conferir_zabbix.py` cria um mapa pelo PHP e não pode deixá-lo no ambiente, nem quando o que está quebrado é a
        lista de mapas, que ele também confere: o id vem da resposta do `salvar_mapa`. E a lista sem o mapa não prova que
        ele foi apagado: a última conferência só passa com o `apagar_mapa` respondido. Aqui o roteiro fala com a mesa do
        agente; o portão do PHP no meio é o da simulação, fora da suíte."""
        def rodar(lista_quebrada: bool, apagar_proibido: bool = False) -> tuple[list, list]:
            """O roteiro → (as linhas dele, as ações que chegaram à mesa)."""
            pedidos = []

            def pela_mesa(pedido: dict):
                pedidos.append(pedido["mensagem"]["action"]["name"])
                if apagar_proibido and pedidos[-1] == "apagar_mapa":
                    return 403, {"erro": "proibido"}
                return 200, mesa.atender({**pedido, "usuario": SUPER}, self.resultado, ler(self.dados), self.con,
                                         self.ciclo.vazias, self.detetive, relogio=lambda: self.lido_em + 100)

            def listar() -> list:
                return [] if lista_quebrada else banco.mapas_guardados(self.con)

            def abrir(ident: str) -> dict:
                hosts = [h for m in listar() if m["id"] == ident for h in m["hosts"]]
                return {"nos": [{"id": f"host:{h}"} for h in hosts]} if hosts else {"erro": "nao_encontrado"}

            saida = io.StringIO()
            with contextlib.redirect_stdout(saida):
                conferir_zabbix.conferir_mapa_criado(pela_mesa, listar, abrir, ["101", "114"], conferir_zabbix.Placar())
            return [linha.split()[0] for linha in saida.getvalue().splitlines()], pedidos

        self.assertEqual((rodar(False), self.guardados()), ((["ok"] * 5, ["salvar_mapa", "apagar_mapa"]), []))
        # A lista não traz o mapa: as duas conferências dela falham, e o mapa é apagado assim mesmo.
        self.assertEqual((rodar(True), self.guardados()),
                         ((["ok", "FALHA", "FALHA", "ok", "ok"], ["salvar_mapa", "apagar_mapa"]), []))
        # O apagar também não funciona: o mapa fica, e nenhuma das duas últimas conferências diz que ele saiu.
        self.assertEqual(rodar(True, apagar_proibido=True), (["ok", "FALHA", "FALHA", "FALHA", "FALHA"], ["salvar_mapa", "apagar_mapa"]))
        self.assertEqual(self.guardados(), [("manual", conferir_zabbix.MAPA_DO_ROTEIRO, ["101", "114"])])
        # A sobra de uma execução interrompida sai no começo da seguinte, pelo nome.
        self.assertEqual((rodar(False), self.guardados()), ((["ok"] * 5, ["apagar_mapa", "salvar_mapa", "apagar_mapa"]), []))


class TextoComoDado(ComMesa):
    def test_cenario_motivo_com_marcacao_maliciosa_aparece_como_texto_puro(self):
        """A IA não gera A2UI: o motivo dela, com `<img onerror>` e link, é só o valor de um dado (RD-27). O mesmo
        para o que vem da rede: nome de host e descrição de porta."""
        do_host(self.dados, "113")["name"] = "10.13-SWT-IOTA" + MALICIOSO
        self.girar(True)
        fila = self.pedir({"abrir": "fila"})  # `conferir` já garante que nada disso está nos componentes
        self.assertEqual(fila["motivo"], COM_PORTA.texto)
        self.assertIn(MALICIOSO, fila["motivo"])
        self.assertEqual(fila["prato_a"]["provas"][0]["texto"], COM_PORTA.texto)
        self.assertEqual({c["component"] for c in self.componentes.values()},
                         {"Column", "Row", "Text", "Button", "CartaoLigacao", "BalancaDeProvas", "MiniVizinhanca"})
        conflito = self.pedir({"abrir": "conflito"})
        self.assertEqual(conflito["ficar_b"], "Ficar com 10.13-SWT-IOTA" + MALICIOSO)
        self.assertEqual(conflito["versao_b"]["nome_b"], "10.13-SWT-IOTA" + MALICIOSO)
        escada = self.pedir({"abrir": "escada"})
        self.assertIn("10.13-SWT-IOTA" + MALICIOSO, [d["nome"] for d in escada["degraus"]])
        dossie = self.pedir({"abrir": "dossie", "alvo": self.propostas()[0]})
        self.assertIn(MALICIOSO, dossie["prato_a"]["provas"][0]["texto"])
        # Em toda superfície, texto só chega por `Text` e `TextField` com caminho, ou por componente próprio.
        for componente in self.componentes.values():
            if componente["component"] not in ("Text", "Button", "Column", "Row", "List", "Card", "TextField"):
                self.assertEqual({chave for chave, valor in componente.items() if isinstance(valor, dict)},
                                 set(componente) - {"id", "component", "@catalogId"})


class Rota(unittest.TestCase):
    """`POST /api/v1/a2ui` de ponta a ponta: token, corpo, leitura, mesa, banco e o ciclo seguinte."""

    def setUp(self):
        cfg = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN, "AGENTE_PORTA": "0"})
        self.con = banco.abrir()
        detetive = types.SimpleNamespace(propostas=(COM_PORTA,), mapas=(), avisar=lambda *args: None)
        self.coletor = zabbix.Coletor(Dados(uniao()), cfg, ciclo=servidor.Ciclo(self.con, detetive))
        self.srv = servidor.criar(self.coletor, cfg, None, self.con)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def pedir(self, corpo, token=TOKEN, rota="/api/v1/a2ui", metodo="POST"):
        dados = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
        pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{rota}", dados, method=metodo)
        if token:
            pedido.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return resposta.status, json.load(resposta)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_t006_rota_exige_token_leitura_e_pedido_no_contrato(self):
        fila = {"abrir": "fila", "usuario": SUPER}
        self.assertEqual(self.pedir(fila, token=None)[0], 401)
        self.assertEqual(self.pedir(fila), (503, {"erro": "sem_dados", "detalhe": "nenhuma leitura completa ainda"}))
        self.coletor.passo()
        recusa = (400, {"erro": "pedido_invalido", "detalhe": "pedido fora do contrato da mesa"})
        for ruim in (b"", b"{isto nao e json", b"[" * 100000, b"\xff\xfe", {"abrir": "fila"}, [fila],
                     {"abrir": "fila", "usuario": {"id": "9", "super": False, "hosts": ["104", "120"]}},
                     {"abrir": "<script>alert(1)</script>", "usuario": SUPER}):
            self.assertEqual(self.pedir(ruim), recusa, str(ruim)[:40])
        for rota in ("/api/v1/a2ui/", "/api/v1/a2ui?x=1", "/api/v1/mapas"):
            self.assertEqual(self.pedir(fila, rota=rota), (404, {"erro": "nao_encontrado", "detalhe": "rota desconhecida"}))
        self.assertEqual(self.pedir(fila, metodo="GET")[0], 404)  # a mesa só atende POST

        codigo, envelopes = self.pedir(fila)
        self.assertEqual(codigo, 200)
        validar(envelopes)
        self.assertEqual([next(iter(e.keys() - {"version"})) for e in envelopes], ["deleteSurface", "createSurface"])

    def test_cenario_aceitar_pela_rota_vale_100_no_ciclo_seguinte(self):
        self.coletor.passo()
        (proposta,) = entre(self.coletor.resultado, "104", "120")
        codigo, envelopes = self.pedir({**acao("aceitar_ligacao", id=proposta["id"]), "usuario": SUPER})
        self.assertEqual((codigo, envelopes[1]["createSurface"]["dataModel"]),
                         (200, {"aviso": "Não há propostas esperando decisão."}))
        self.assertEqual([(d["id"], d["veredito"], d["autor"]) for d in banco.decisoes(self.con)],
                         [(proposta["id"], "aceita", "7")])
        self.coletor.passo()  # ciclo de estado, 60 s depois
        pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/v1/ligacao/{proposta['id']}",
                                        headers={"Authorization": f"Bearer {TOKEN}"})
        with urllib.request.urlopen(pedido, timeout=5) as resposta:
            aceita = json.load(resposta)
        self.assertEqual((aceita["confianca"], fontes(aceita)), (100, ["ia", "manual"]))

    def ligacao(self, ident: str):
        pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/v1/ligacao/{ident}",
                                        headers={"Authorization": f"Bearer {TOKEN}"})
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return json.load(resposta)
        except urllib.error.HTTPError as e:
            return e.code

    def test_o_mapa_que_busca_de_novo_depois_da_decisao_ja_a_recebe(self):
        """Seção 7 do catálogo: ao receber a resposta de uma decisão, a mesa dispara `tv:mesa-decidiu` e o mapa busca
        os dados de novo. A decisão refaz o resultado antes da resposta, com a leitura que há: esperando o ciclo
        seguinte do agente (60 s), essa busca traria o estado antigo."""
        self.coletor.passo()
        leitura = self.coletor.leitura
        (proposta,) = entre(self.coletor.resultado, "104", "120")
        self.pedir({**acao("aceitar_ligacao", id=proposta["id"]), "usuario": SUPER})
        aceita = self.ligacao(proposta["id"])
        self.assertEqual((aceita["confianca"], fontes(aceita)), (100, ["ia", "manual"]))
        self.pedir({**acao("resolver_conflito", vencedora=A_IOTA, perdedora=A_TETA), "usuario": SUPER})
        self.assertEqual((self.ligacao(A_TETA), self.ligacao(A_IOTA)["conflito"]), (404, False))
        self.assertIs(self.coletor.leitura, leitura)  # o Zabbix não foi lido de novo
        # O que não decide nada não refaz nada: abrir uma superfície, pular, repetir a decisão.
        resultado = self.coletor.resultado
        for pedido in ({"abrir": "fila"}, {"abrir": "conflito"}, acao("pular_ligacao", id=proposta["id"]),
                       acao("resolver_conflito", vencedora=A_IOTA, perdedora=A_TETA)):
            self.assertEqual(self.pedir({**pedido, "usuario": SUPER})[0], 200)
        self.assertIs(self.coletor.resultado, resultado)
        self.assertTrue(self.coletor.passo())  # e o ciclo seguinte segue normal, com a mesma decisão
        self.assertEqual(self.ligacao(proposta["id"])["confianca"], 100)

    def test_rd30_o_mapa_criado_pela_rota_ja_esta_na_lista_quando_a_resposta_chega(self):
        """O diálogo da página busca a lista de mapas assim que a resposta chega: ela já tem de trazer o mapa novo, e
        deixar de trazê-lo assim que ele é apagado, sem esperar o ciclo seguinte nem ler o Zabbix de novo."""
        def mapas() -> list:
            pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/v1/mapas",
                                            headers={"Authorization": f"Bearer {TOKEN}"})
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return json.load(resposta)["mapas"]

        self.coletor.passo()
        leitura = self.coletor.leitura
        self.assertEqual({m["origem"] for m in mapas()}, {"zabbix", "tag"})
        codigo, envelopes = self.pedir({**BLOCOS["pedido:salvar_mapa"], "usuario": SUPER})
        validar(envelopes)
        ident = envelopes[1]["createSurface"]["dataModel"]["salvo"]
        self.assertEqual((codigo, mapas()[-1]), (200, {"id": ident, "nome": "Anel norte", "origem": "manual",
                                                       "hosts": ["101", "114"], "estado": "vivo"}))
        self.assertEqual(self.pedir({**acao("apagar_mapa", id=ident), "usuario": SUPER})[0], 200)
        self.assertNotIn(ident, [m["id"] for m in mapas()])
        self.assertIs(self.coletor.leitura, leitura)

    def test_rd26_falha_da_mesa_nao_leva_texto_da_rede_ao_log_nem_a_resposta(self):
        self.coletor.passo()
        self.srv.con = types.SimpleNamespace(total_changes=0, execute=lambda *args: (_ for _ in ()).throw(
            RuntimeError("cliente-ficticio-01")))
        with self.assertLogs("agente.servidor", level="ERROR") as registro:
            resposta = self.pedir({"abrir": "fila", "usuario": SUPER})
        self.assertEqual(resposta, (500, {"erro": "erro_interno", "detalhe": "a mesa não conseguiu montar a resposta"}))
        self.assertIn("mesa falhou (RuntimeError em ", registro.output[0])
        self.assertNotIn("ficticio", registro.output[0])


if __name__ == "__main__":
    unittest.main()
