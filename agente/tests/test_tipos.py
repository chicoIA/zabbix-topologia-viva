# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-34 a RD-36: as listas de tipo, iguais no agente, no esquema e na página, e o tipo que uma pessoa definiu, do banco ao mapa."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agente import banco, correlacao, estado, servidor, tipos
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
