# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-34 a RD-36: as listas de tipo, iguais no agente, no esquema e na página, e o tipo que uma pessoa definiu, do pedido ao mapa."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agente import banco, conversa, correlacao, estado, servidor, tipos
from agente.tests import ia_de_mentira
from agente.tests.test_conversa import ANA, BRUNO, NADA, ComConversa, ComIA
from agente.tests.test_contrato import RESPOSTA, TIPOS, entrada, valores
from agente.tests.test_gabarito import amostra, ler

RAIZ = Path(__file__).parents[2]
AGORA = 1800000000


def correr(decisoes=(), dados=None):
    leitura = ler(dados or entrada())
    return estado.calcular(correlacao.estruturar(leitura, (), decisoes), leitura)


def definicao(alvo: dict, tipo: str, em: int = 1) -> dict:
    """A linha da tabela `definicao` para uma ligação do mapa, ou para um host (`{"id": "host:1"}`)."""
    host = {"a": alvo["id"], "porta_a": None, "b": alvo["id"], "porta_b": None, "camada": ""} if alvo["id"].startswith("host:") else {}
    return {**{c: alvo.get(c) for c in ("a", "porta_a", "b", "porta_b", "camada")}, **host, "id": tipos.PREFIXO + alvo["id"], "veredito": tipo,
            "fontes": [], "autor": "7", "decidido_em": em}


def entre(resultado, a: str, b: str) -> dict:
    return next(l for l in resultado.ligacoes if (l["a"], l["b"]) == (f"host:{a}", f"host:{b}"))


class Listas(unittest.TestCase):
    def test_as_listas_sao_as_do_esquema_e_a_pagina_tem_os_mesmos_nomes(self):
        self.assertEqual((set(tipos.PAPEIS), set(tipos.TECNOLOGIAS)), (valores("no", "papel"), valores("ligacao", "tecnologia")))
        self.assertFalse(tipos.PAPEIS.keys() & tipos.TECNOLOGIAS.keys())  # o tipo diz sozinho de que lista ele é
        js = (RAIZ / "assets/js/viva/tipos.js").read_text(encoding="utf-8")
        for nome, lista in (("PAPEIS", tipos.PAPEIS), ("TECNOLOGIAS", tipos.TECNOLOGIAS)):
            corpo = re.search(rf"export const {nome} = new Map\(\[(.*?)\n\]\);", js, re.S).group(1)
            self.assertEqual(dict(re.findall(r"\['(\w+)', '([^']+)'", corpo)), lista, nome)
        prompt = (RAIZ / "agente/prompts/conversa.md").read_text(encoding="utf-8")
        for inicio, lista in (("- De host: ", tipos.PAPEIS), ("- De ligação: ", tipos.TECNOLOGIAS)):
            linha = next(l for l in prompt.splitlines() if l.startswith(inicio))
            self.assertEqual(re.findall(r"`(\w+)`", linha), list(lista), inicio)


class Definicoes(unittest.TestCase):
    def test_rd36_a_etiqueta_entra_no_fim_e_nao_muda_mais_nada(self):
        antes, depois = correr(), correr(TIPOS["definicoes"])
        esperado = {x["id"]: x.get("papel") or x["tecnologia"] for x in (*RESPOSTA["nos"], *RESPOSTA["ligacoes"]) if x.get("definido")}
        self.assertEqual(len(esperado), 3)
        for campo, lista in (("papel", "nos"), ("tecnologia", "ligacoes")):
            for a, d in zip(getattr(antes, lista), getattr(depois, lista), strict=True):
                if d["id"] in esperado:
                    self.assertEqual((d[campo], d["definido"]), (esperado.pop(d["id"]), True))
                    d = {**{k: v for k, v in d.items() if k not in (campo, "definido")}, **({campo: a[campo]} if campo in a else {})}
                self.assertEqual(a, d)
        self.assertEqual(esperado, {})

    def test_rd28_a_definicao_segue_a_ligacao_que_troca_de_id_e_espera_a_que_some(self):
        par = {"a": "host:1", "b": "host:2", "camada": "virtual", "porta_a": None, "porta_b": None}
        sessao, cabo = {**par, "id": "lig:s"}, {**par, "id": "lig:c", "camada": "fisica", "porta_a": "ether1", "porta_b": "ether2"}
        outro, terceiro = {**cabo, "id": "lig:d", "porta_a": "ether3"}, {**sessao, "id": "lig:t", "b": "host:3"}

        def vale(ligacoes, *definidas) -> dict:
            return {ident: d["veredito"] for ident, d in tipos.definicoes(ligacoes, definidas).items()}

        dwdm = definicao(sessao, "dwdm")
        self.assertEqual(vale([sessao, terceiro], dwdm), {"lig:s": "dwdm"})
        self.assertEqual(vale([cabo], dwdm), {"lig:c": "dwdm"})  # o LLDP passou a ver as portas: a camada mudou, o cabo é o mesmo
        self.assertEqual(vale([cabo, outro], dwdm), {})  # dois cabos no par: nenhum recebe palpite
        self.assertEqual(vale([terceiro], dwdm), {})  # a ligação sumiu: a definição espera
        self.assertEqual(vale([cabo], definicao(sessao, "gre")), {})  # túnel não passa para o cabo que apareceu
        self.assertEqual(vale([{**cabo, "porta_b": None}], definicao(cabo, "dwdm")), {"lig:c": "dwdm"})
        self.assertEqual(vale([cabo, outro], definicao(cabo, "dwdm")), {"lig:c": "dwdm"})  # com o id certo não há dúvida
        self.assertEqual(vale([sessao], definicao(sessao, "gre", 2), {**definicao(cabo, "cabo", 1)}), {"lig:s": "gre"})  # a mais nova
        # Decisão de ligação não é tipo, e tipo que esta versão não conhece, ou da outra lista, não vai para o mapa.
        self.assertEqual(vale([sessao], {**dwdm, "id": "lig:s", "veredito": "aceita"}, definicao(sessao, "olt"), definicao({"id": "host:1"}, "gre")), {})
        self.assertEqual(vale([], definicao({"id": "host:1"}, "olt")), {"host:1": "olt"})

    def test_rd02_a_definicao_de_uma_visao_vale_para_a_principal(self):
        dados = entrada()
        dados["host.get"].append({**dados["host.get"][15], "hostid": "299", "host": "CAIXA-STIGMA-B", "name": "CAIXA-STIGMA-B"})
        nos = {no["id"]: no.get("papel") for no in correr([definicao({"id": "host:299"}, "olt")], dados).nos}
        self.assertEqual((nos["host:216"], nos["host:299"]), ("olt", None))

    def test_rd02_as_definicoes_do_resultado_sao_as_do_mapa_quando_a_principal_muda(self):
        """O 314 tem o IP do 214 e passa a ser a principal: a definição guardada com o 214 vale para os ids de hoje."""
        dados = entrada()
        dados["host.get"].append({**next(h for h in dados["host.get"] if h["hostid"] == "214"), "hostid": "314", "host": "CAIXA-DIGAMA-B", "name": "CAIXA-DIGAMA-B"})
        guardadas = [definicao(entre(correr(dados=dados), "203", "214"), "gre"), definicao({"id": "host:214"}, "olt")]
        dados["map.get"].append({"sysmapid": "91", "name": "TORRE", "links": [], "selements": [
            {"selementid": "1", "elementtype": "0", "elements": [{"hostid": "314"}]}]})
        resultado = correr(guardadas, dados)
        ligacao = entre(resultado, "203", "314")
        self.assertEqual({ident: (d["id"], d["veredito"]) for ident, d in resultado.definicoes.items()},
                         {ligacao["id"]: (guardadas[0]["id"], "gre"), "host:314": ("tipo:host:214", "olt")})
        self.assertEqual({x["id"] for x in (*resultado.nos, *resultado.ligacoes) if x.get("definido")}, set(resultado.definicoes))


class NoBanco(unittest.TestCase):
    def setUp(self):
        self.con = banco.abrir()
        self.addCleanup(self.con.close)

    def definir(self, alvo: dict, tipo: str, agora: int) -> int:
        d = definicao(alvo, tipo)
        return banco.corrigir(self.con, "decisao", f"o tipo é {tipo}", [d], [alvo["id"], d["id"]], "7", "Ana", agora)

    def test_rd31_definir_duas_vezes_e_desfazer_uma_a_uma(self):
        ligacao = entre(correr(), "203", "214")
        primeira, segunda = self.definir(ligacao, "eoip", AGORA), self.definir(ligacao, "gre", AGORA + 1)

        def no_mapa():
            return entre(correr(banco.decisoes(self.con)), "203", "214").get("tecnologia")

        self.assertEqual(no_mapa(), "gre")
        self.assertEqual(banco.decisao(self.con, "tipo:" + ligacao["id"])["veredito"], "gre")
        self.assertIsNone(banco.decisao(self.con, ligacao["id"]))  # tirar ou aceitar a mesma ligação é outra decisão
        self.assertEqual(self.con.execute("SELECT count(*) FROM decisao").fetchone(), (0,))
        banco.desfazer(self.con, segunda, "7", "Ana", AGORA + 2)
        self.assertEqual(no_mapa(), "eoip")
        banco.desfazer(self.con, primeira, "7", "Ana", AGORA + 3)
        self.assertNotEqual(no_mapa(), "eoip")
        self.assertEqual(banco.decisoes(self.con), [])

    def test_o_ciclo_poe_no_mapa_o_tipo_que_acabou_de_ser_definido(self):
        ciclo, leitura = servidor.Ciclo(self.con), ler(entrada())
        ligacao = entre(ciclo(leitura, True), "203", "214")
        self.definir(ligacao, "pptp", AGORA)
        self.assertEqual(entre(ciclo(leitura, False), "203", "214")["tecnologia"], "pptp")  # no ciclo de estado, sem esperar o de estrutura


class Definir(ComConversa):
    """RF-19: `definir_tipo`, do pedido ao Desfazer, com o funil de verdade."""

    def rede(self) -> dict:
        return entrada()

    def lig(self, a: str, b: str) -> dict:
        return entre(self.coletor.resultado, a, b)

    def confirmar(self, usuario: dict = ANA) -> str:
        return self.pedir("confirmar", usuario)["mensagens"][-1]["texto"]

    def sem_tipo(self) -> list:
        """O mapa inteiro, sem os tipos."""
        return [{k: v for k, v in x.items() if k not in ("papel", "tecnologia", "definido")}
                for x in (*self.coletor.resultado.nos, *self.coletor.resultado.ligacoes)]

    def test_rd36_definir_trocar_e_desfazer_um_a_um_pela_conversa(self):
        antes, ligacao = self.sem_tipo(), self.lig("203", "214")["id"]
        nomes = {no["id"]: no["nome"] for no in self.coletor.resultado.nos}
        de = f"o tipo da ligação entre {nomes['host:203']} e {nomes['host:214']}"
        hoje = self.coletor.resultado
        inferido = self.lig("203", "214").get("tecnologia")  # o que o funil diz sozinho, se diz
        self.acao("definir_tipo", ligacao=ligacao, tipo="wireguard")
        (item,) = self.rascunho()
        era = f"; hoje é {tipos.NOMES[inferido]}" if inferido else ""
        self.assertEqual(item, {"n": 1, "tipo": "definir", "texto": f"Definir {de} como WireGuard{era}", "alvo": ligacao, "tipo_novo": "wireguard",
                                "sai": [], "entra": [], "revisar": None})
        self.assertIs(self.coletor.resultado, hoje)  # rascunho não muda o mapa (RD-32)
        self.assertEqual(self.confirmar(), f"Correção 1 aplicada: Definir {de} como WireGuard.")
        self.assertEqual((self.lig("203", "214")["tecnologia"], self.lig("203", "214")["definido"], self.sem_tipo()), ("wireguard", True, antes))
        self.assertIn("Tipo: WireGuard, definido por uma pessoa (correção 1).", self.acao("explicar_ligacao", ligacao=ligacao).split("\n"))
        self.assertIn("Tipo: WireGuard, definido por uma pessoa.", self.acao("explicar_ligacao", self.comum(), ligacao=ligacao).split("\n"))
        self.assertEqual(self.acao("definir_tipo", ligacao=ligacao, tipo="wireguard"), conversa._JA_E)

        self.assertEqual(self.acao("definir_tipo", ligacao=ligacao, tipo="gre"),
                         f"No rascunho, item 2: Definir {de} como GRE; hoje é WireGuard. Nada muda no mapa até você confirmar.")
        self.confirmar()
        # O diário é lido por outros: a frase dele não diz o tipo de antes, que cada um lê como enxerga (RD-35).
        self.assertEqual([c["texto"] for c in self.pedir("correcoes")["correcoes"]], [f"Definir {de} como GRE", f"Definir {de} como WireGuard"])
        self.assertEqual(self.acao("desfazer", ligacao=ligacao), f"No rascunho, item 3: desfazer a correção 2; {de} passa de GRE para WireGuard. "
                                                                 "Nada muda no mapa até você confirmar.")
        self.assertEqual([(i["alvo"], i["tipo_novo"], i["sai"], i["entra"]) for i in self.rascunho()], [(ligacao, "wireguard", [], [])])
        self.assertEqual(self.confirmar(), "Correção 2 desfeita.")
        self.assertEqual(self.lig("203", "214")["tecnologia"], "wireguard")
        self.acao("desfazer", correcao=1)
        self.confirmar()
        self.assertEqual((self.lig("203", "214").get("tecnologia"), "definido" in self.lig("203", "214"), banco.decisoes(self.con)), (inferido, False, []))

    def test_rd36_o_tipo_de_um_host_por_nome_pelo_agente_e_desfeito_por_ele(self):
        no = next(n for n in self.coletor.resultado.nos if n["id"] == "host:216")
        self.pedir("estado")
        pelo_agente = lambda nome, **a: self.conversa.pelo_cliente("7", nome, a)
        texto, recusa = pelo_agente("definir_tipo", host=no["nome"], tipo="olt")
        self.assertEqual((recusa, texto.startswith("<dados>\nNo rascunho, item 1: Definir o tipo de "), "(host:216) como OLT" in texto,
                          "confirmar no painel" in texto), (False, True, True, True))
        self.assertIn('"alvo": "host:216", "tipo_novo": "olt"', pelo_agente("explicar_ligacao")[0])
        # Outra pessoa vê que o host está em edição: a marca é dele, e não uma ligação dele com ele mesmo.
        self.assertEqual(self.pedir("estado", BRUNO)["marcas"], [{"host": "host:216", "nome": "Ana"}])
        self.assertEqual(self.pedir("estado", self.comum("216"))["marcas"], [])
        self.assertIn("Item 1 tirado do rascunho.", pelo_agente("desfazer", host="216")[0])
        pelo_agente("definir_tipo", host="216", tipo="olt")
        self.confirmar()
        self.assertEqual({n["id"]: n["papel"] for n in self.coletor.resultado.nos if n.get("definido")}, {"host:216": "olt"})
        self.assertIn("Tipo: OLT, definido por uma pessoa (correção 1).", self.acao("explicar_ligacao", host="host:216"))
        self.assertEqual(self.pedir("estado", assunto={"host": "216"})["assunto"]["tipo"], "olt")
        self.assertIn("passa de OLT para", pelo_agente("desfazer", host="host:216")[0])
        self.confirmar()
        self.assertEqual([n["id"] for n in self.coletor.resultado.nos if n.get("definido")], [])
        self.assertEqual(self.acao("desfazer", host="host:216"), conversa._SEM_CORRECAO)

    def test_d29_l2vpn_so_em_ligacao_virtual_e_o_rascunho_diz_que_ela_sai_de_todas(self):
        virtual, fisica = self.lig("203", "214")["id"], self.lig("205", "206")["id"]
        self.assertEqual(self.acao("definir_tipo", ligacao=fisica, tipo="l2vpn"), conversa._SO_VIRTUAL)
        self.assertNotIn("l2vpn", self.pedir("estado", assunto={"ligacao": fisica})["assunto"]["tipos"])
        self.assertIn("l2vpn", self.pedir("estado", assunto={"ligacao": virtual})["assunto"]["tipos"])
        self.assertIn(conversa._SAI_DE_TODAS, self.acao("definir_tipo", ligacao=virtual, tipo="l2vpn"))
        self.assertIn(conversa._SAI_DE_TODAS, self.rascunho()[0]["texto"])
        self.confirmar()
        for pedir in (lambda: self.acao("definir_tipo", ligacao=virtual, tipo="gre"), lambda: self.acao("desfazer", ligacao=virtual)):
            pedir()
            self.assertIn(conversa._VOLTA_A_TODAS, self.rascunho()[0]["texto"])
            self.pedir("descartar")

    def test_pedido_torto_e_recusado_e_nada_entra_no_rascunho(self):
        ligacao = self.lig("203", "214")["id"]
        gerencia = next(l["id"] for l in self.coletor.resultado.ligacoes if l["b"].startswith("proxy:"))
        for argumentos, recusa in (
                ({"ligacao": ligacao}, "Falta o tipo, ou ele é da outra lista. De ligação: cabo, dwdm, "),
                ({"ligacao": ligacao, "tipo": "olt"}, "Falta o tipo, ou ele é da outra lista. De ligação: cabo, dwdm, "),
                ({"host": "host:203", "tipo": "gre"}, "Falta o tipo, ou ele é da outra lista. De equipamento: roteador, "),
                ({"ligacao": ligacao, "host": "host:203", "tipo": "olt"}, conversa._UM_DOS_DOIS), ({"tipo": "olt"}, conversa._UM_DOS_DOIS),
                ({"ligacao": NADA, "tipo": "gre"}, conversa._SUMIU), ({"host": "host:999", "tipo": "olt"}, conversa._HOST_SUMIU),
                ({"ligacao": gerencia, "tipo": "gre"}, conversa._SO_HOSTS), ({"ligacao": ligacao, "tipo": "mpls"}, "Argumentos inválidos: `tipo`"),
                ({"ligacao": ligacao, "tipo": "gre", "camada": "fisica"}, "Argumentos inválidos: ")):
            self.assertEqual(self.acao("definir_tipo", **argumentos)[:len(recusa)], recusa, argumentos)
        self.assertEqual(self.acao("definir_tipo", self.comum(), ligacao=ligacao, tipo="gre"), conversa._SO_QUEM_CORRIGE)
        self.assertEqual(self.acao("desfazer", host="host:203", ligacao=ligacao), conversa._UM_SO)
        self.assertEqual(self.rascunho(), [])
        self.assertNotIn("tipos", self.pedir("estado", self.comum(), assunto={"ligacao": ligacao})["assunto"])  # quem não corrige não escolhe
        self.assertNotIn("tipos", self.pedir("estado", assunto={"ligacao": gerencia})["assunto"])

    def test_a_ligacao_trocada_leva_o_tipo_e_desfazer_a_troca_o_devolve(self):
        cabo = self.lig("205", "206")
        self.assertIn("; hoje é DWDM", self.acao("definir_tipo", ligacao=cabo["id"], tipo="cabo"))  # o que o agente inferiu, pela descrição
        self.acao("propor_correcao", ligacao=cabo["id"], porta_a="gigabit-ethernet-1/1/7")  # são dois itens: um não toma o lugar do outro
        self.assertEqual([i["tipo"] for i in self.rascunho()], ["definir", "trocar"])
        self.assertEqual(self.confirmar()[:30], "O item 2 não foi aplicado: o q")  # a proposta não dizia que o tipo vai junto (RD-32)
        self.assertTrue(self.rascunho()[0]["texto"].endswith("; a nova fica com o tipo que uma pessoa definiu, Cabo"), self.rascunho())
        self.confirmar()
        nova = self.lig("205", "206")
        self.assertEqual((nova["porta_a"], nova["tecnologia"], nova["definido"]), ("gigabit-ethernet-1/1/7", "cabo", True))
        self.assertNotIn("a nova fica", self.pedir("correcoes")["correcoes"][0]["texto"])
        self.acao("desfazer", correcao=2)
        self.confirmar()
        self.assertEqual({k: self.lig("205", "206").get(k) for k in ("id", "tecnologia")}, {"id": cabo["id"], "tecnologia": "cabo"})

    def test_a_ligacao_que_trocou_de_id_tem_o_tipo_redefinido_e_desfeito_pelo_id_de_hoje(self):
        cabo = self.lig("205", "206")
        antiga = {**cabo, "id": "lig:aaaaaaaaaaaa", "camada": "virtual", "porta_a": None, "porta_b": None}  # de quando só havia a sessão
        banco.corrigir(self.con, "decisao", "Definir como cabo", [definicao(antiga, "cabo")], [antiga["id"], tipos.PREFIXO + antiga["id"]], "7", "Ana", AGORA)
        self.assertTrue(self.coletor.refazer())
        self.assertEqual(self.lig("205", "206")["tecnologia"], "cabo")
        self.acao("definir_tipo", ligacao=cabo["id"], tipo="dwdm")
        self.confirmar()
        self.assertEqual(self.lig("205", "206")["tecnologia"], "dwdm")
        for numero, fica in ((2, "cabo"), (1, None)):
            self.assertIn(f"desfazer a correção {numero}; ", self.acao("desfazer", ligacao=cabo["id"]))
            self.confirmar()
            self.assertEqual("cabo" if self.lig("205", "206").get("definido") else None, fica)
        # Entre a que tocou a ligação e a que lhe deu o tipo com outro id, vale a mais nova.
        banco.decidir(self.con, cabo, "aceita", "7", AGORA)
        banco.corrigir(self.con, "decisao", "x", [definicao(antiga, "cabo")], [antiga["id"], tipos.PREFIXO + antiga["id"]], "7", "Ana", AGORA)
        self.assertTrue(self.coletor.refazer())
        self.assertIn("desfazer a correção 4; ", self.acao("desfazer", ligacao=cabo["id"]))

    def test_a_correcao_que_responde_por_uma_decisao_nao_e_a_que_definiu_o_tipo(self):
        """A rejeitada que voltou por prova nova (RD-28) ganha um tipo. Quem a barra, se a prova sumir, segue sendo a rejeição."""
        cabo = self.lig("205", "206")
        banco.decidir(self.con, cabo, "rejeitada", "7", AGORA)
        banco.corrigir(self.con, "decisao", "x", [definicao(cabo, "dwdm")], [cabo["id"], tipos.PREFIXO + cabo["id"]], "7", "Ana", AGORA)
        vez = self.conversa._vez(ANA)
        self.assertEqual([self.conversa._de_quem(vez, i)["n"] for i in (cabo["id"], tipos.PREFIXO + cabo["id"])], [1, 2])

    def test_d10_dois_definem_a_mesma_ligacao_e_o_segundo_revisa(self):
        ligacao = self.lig("203", "214")["id"]
        self.acao("definir_tipo", ligacao=ligacao, tipo="gre")
        self.acao("definir_tipo", BRUNO, ligacao=ligacao, tipo="eoip")
        self.assertIn("Em edição por Bruno.", self.acao("explicar_ligacao", ligacao=ligacao))
        self.assertEqual(self.pedir("estado")["marcas"], [{"ligacao": ligacao, "a": "host:203", "b": "host:214", "nome": "Bruno"}])
        self.confirmar()
        self.assertEqual(self.rascunho(BRUNO)[0]["revisar"]["por"], "Ana")
        self.confirmar(BRUNO)
        self.assertEqual(self.lig("203", "214")["tecnologia"], "gre")

    def test_rd32_o_tipo_de_hoje_mudou_depois_da_proposta_e_o_item_e_redesenhado(self):
        ligacao = self.lig("203", "214")
        self.acao("definir_tipo", ligacao=ligacao["id"], tipo="gre")
        banco.corrigir(self.con, "decisao", "x", [definicao(ligacao, "pptp")], [], "7", "Ana", AGORA)
        self.assertIn("O desenho dele foi refeito", self.confirmar())
        self.assertIn("; hoje é PPTP", self.rascunho()[0]["texto"])
        self.assertRegex(self.confirmar(), "^Correção 2 aplicada: ")
        # E o que já ficou como ela queria sai do rascunho.
        self.acao("definir_tipo", ligacao=ligacao["id"], tipo="sstp")
        banco.corrigir(self.con, "decisao", "x", [definicao(ligacao, "sstp", AGORA)], [], "7", "Ana", AGORA)
        self.assertIn(conversa._JA_E, self.confirmar())
        self.assertEqual(self.rascunho(), [])

    def test_a_ligacao_ou_o_host_que_saiu_do_mapa_nao_ganha_tipo(self):
        cabo = self.lig("205", "206")["id"]
        self.acao("definir_tipo", host="host:216", tipo="olt")
        self.acao("propor_correcao", ligacao=cabo)
        self.acao("definir_tipo", ligacao=cabo, tipo="cabo")
        self.dados["host.get"] = [h for h in self.dados["host.get"] if h["hostid"] != "216"]
        self.reler()
        self.confirmar()
        self.confirmar()
        falas = "\n".join(self.falas())
        self.assertIn(f"O item 1 saiu do rascunho sem ser aplicado. {conversa._HOST_SUMIU}", falas)
        self.assertIn(f"O item 3 saiu do rascunho sem ser aplicado. {conversa._SAIU_DO_MAPA}", falas)
        self.assertEqual([d["veredito"] for d in banco.decisoes(self.con)], ["rejeitada"])


class DefinirFalando(ComIA):
    """A pessoa fala, e a IA propõe: a de mentira do ensaio, com a regra fixa dela."""

    def rede(self) -> dict:
        return entrada()

    def test_essa_vizinhanca_e_um_wireguard_e_esse_aqui_e_uma_olt(self):
        self.ligar(ia_de_mentira.responder)
        ligacao = entre(self.coletor.resultado, "203", "214")["id"]
        self.dizer("essa vizinhança é um WireGuard", assunto={"ligacao": ligacao})
        estado = self.dizer("Esse aqui é uma OLT", assunto={"host": "216"})
        self.assertEqual([(i["alvo"], i["tipo_novo"]) for i in estado["rascunho"]], [(ligacao, "wireguard"), ("host:216", "olt")])
        self.assertIn("definir_tipo", [f["function"]["name"] for f in self.api.corpos[0]["tools"]])


class HoraDaMudanca(unittest.TestCase):
    """A costura da RD-24: `estado.com_desde` decide, o `Ciclo` guarda no banco e devolve a ela no ciclo seguinte."""

    def test_o_que_com_desde_devolve_volta_no_ciclo_seguinte_e_depois_do_reinicio(self):
        with tempfile.TemporaryDirectory() as pasta:
            con, recebidos = banco.abrir(f"{pasta}/a.sqlite"), []
            guardadas = {"host:111": ("queda", 1799990000), "host:112": ("queda", None)}

            def com_desde(resultado, leitura, antes):
                recebidos.append(antes)
                return resultado, guardadas

            leitura = ler(amostra())
            with mock.patch.object(estado, "com_desde", com_desde):
                ciclo = servidor.Ciclo(con)
                ciclo(leitura, True)
                escritas = con.total_changes
                ciclo(leitura, False)
                self.assertEqual(con.total_changes, escritas)  # nada mudou: não escreve a cada minuto
                servidor.Ciclo(con)(leitura, True)
            self.assertEqual(recebidos, [{}, guardadas, guardadas])
            banco.guardar_mudancas(con, {"host:111": ("vivo", 1799999000)})
            self.assertEqual(banco.mudancas(con), {"host:111": ("vivo", 1799999000)})
            con.close()


if __name__ == "__main__":
    unittest.main()
