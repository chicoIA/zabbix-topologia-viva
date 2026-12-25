# SPDX-License-Identifier: AGPL-3.0-or-later
"""O teste principal: a amostra inteira contra o gabarito, o contrato e o que não pode vazar (requirements, seção 7)."""
import json
import random
import unittest
from pathlib import Path

from agente import banco, config, correlacao, estado, servidor, zabbix
from agente.interfaces import SEM_PORTA

try:
    import jsonschema
except ImportError:  # só dependência de teste: agente/requirements-teste.txt
    jsonschema = None

FIXTURES = Path(__file__).parent / "fixtures"
AMOSTRA = str(FIXTURES / "zabbix-amostra.json")
GABARITO = json.loads((FIXTURES / "gabarito.json").read_text(encoding="utf-8"))
ESQUEMA = json.loads((Path(__file__).parents[2] / "_reversa_sdd/contratos/topologia.schema.json").read_text(encoding="utf-8"))
CFG = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": "t" * 24})


class Dados(zabbix.Amostra):
    """A amostra a partir de um dicionário que o teste já alterou."""

    def __init__(self, dados: dict):
        self._dados = dados


def amostra() -> dict:
    return json.loads(Path(AMOSTRA).read_text(encoding="utf-8"))


def ler(dados: dict | None = None):
    return zabbix.ler_estrutura(Dados(dados or amostra()), CFG)


def correr(dados: dict | None = None, lembradas=(), decisoes=()):
    """Amostra → resultado completo, sem IA e sem banco."""
    leitura = ler(dados)
    return estado.calcular(correlacao.estruturar(leitura, lembradas, decisoes), leitura)


def resumida(ligacao: dict) -> dict:
    """A ligação como o gabarito a descreve: sem o texto das provas, com o conjunto de fontes."""
    return {**{k: v for k, v in ligacao.items() if k != "provas"},
            "fontes": sorted({p["fonte"] for p in ligacao["provas"]})}


def resumidas(resultado) -> dict:
    return {ligacao["id"]: resumida(ligacao) for ligacao in resultado.ligacoes}


ESPERADAS = {ligacao["id"]: {**ligacao, "fontes": sorted(ligacao["fontes"])} for ligacao in GABARITO["ligacoes"]}


class Gabarito(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.resultado = correr()
        cls.resposta = correlacao.topologia(cls.resultado)

    def vlans(self, sem_porta: bool) -> list:
        return [(no["id"], porta["nome"], vlan) for no in self.resposta["nos"] for porta in no["portas"]
                for vlan in porta["vlans"] if (porta["nome"] == SEM_PORTA) == sem_porta]

    def test_rf03_rf04_ligacoes_iguais_as_do_gabarito(self):
        """RD-15, RD-17 e RD-29: id, pontas, portas, camada, transporte, VLANs, estado, epicentro, confiança,
        veredito, conflito e fontes de cada ligação. As duas de `gigabit-ethernet-1/1/5` saem em conflito."""
        self.assertEqual(len(self.resposta["ligacoes"]), len(ESPERADAS))
        self.assertEqual(resumidas(self.resultado), ESPERADAS)
        em_conflito = {l["b"] for l in self.resposta["ligacoes"] if l["conflito"]}
        self.assertEqual(em_conflito, {"host:111", "host:113"})

    def test_rf07_rd21_orfao_zero_e_cobertura(self):
        self.assertEqual(self.resposta["cobertura"], GABARITO["cobertura"])
        ligados = {no for l in self.resposta["ligacoes"] for no in (l["a"], l["b"])}
        self.assertFalse([no["id"] for no in self.resposta["nos"] if no["id"] not in ligados])

    def test_rf08_rd22_estado_dos_nos(self):
        self.assertEqual({no["id"]: no["estado"] for no in self.resposta["nos"]}, GABARITO["estado_nos"])
        self.assertEqual(next(no for no in self.resposta["nos"] if no["id"] == "host:113")["severidade"], 3)

    def test_rf05_rd18_segmento(self):
        segmentos = {no["id"]: {"nao_monitorados": no["nao_monitorados"]}
                     for no in self.resposta["nos"] if no["tipo"] == "segmento"}
        self.assertEqual(segmentos, GABARITO["segmentos"])
        self.assertEqual(next(no["nome"] for no in self.resposta["nos"] if no["tipo"] == "segmento"),
                         "Segmento em sfp-sfpplus1")

    def test_rf06_rd11_vlan_aninhada_na_porta(self):
        aninhadas = [{"no": no, "porta": porta, "vlan": v["id"], "interface": v["interface"], "aninhamento": v["aninhamento"]}
                     for no, porta, v in self.vlans(sem_porta=False)]
        self.assertEqual(aninhadas, GABARITO["aninhamento"])

    def test_rd12_vlan_sem_porta_nunca_some(self):
        soltas = [{"no": no, "vlan": v["id"], "interface": v["interface"]} for no, _, v in self.vlans(sem_porta=True)]
        self.assertEqual(soltas, GABARITO["vlans_sem_porta"])

    def test_rd08_lag_com_membros(self):
        lags = [{"no": no["id"], "porta": porta["nome"], "membros": porta["membros"]}
                for no in self.resposta["nos"] for porta in no["portas"] if "membros" in porta]
        self.assertEqual(lags, GABARITO["lag"])

    @unittest.skipUnless(jsonschema, "instale agente/requirements-teste.txt para validar o contrato")
    def test_respostas_validam_contra_o_esquema(self):
        validar = jsonschema.Draft202012Validator(ESQUEMA).validate
        validar(self.resposta)
        for mapa in self.resultado.mapas:
            validar(correlacao.topologia(self.resultado, mapa["id"]))
        for host in amostra()["host.get"]:
            validar(correlacao.vizinhanca(self.resultado, host["hostid"], 2))
        uma = jsonschema.Draft202012Validator({"$ref": "#/$defs/ligacao", "$defs": ESQUEMA["$defs"]})
        for ligacao in self.resposta["ligacoes"]:
            uma.validate(correlacao.ligacao(self.resultado, ligacao["id"]))
        # RD-30: a origem de um mapa é uma das quatro do esquema, e o id é o da origem.
        um = jsonschema.Draft202012Validator({"$ref": "#/$defs/mapa", "$defs": ESQUEMA["$defs"]})
        mapas = correlacao.lista_de_mapas(self.resultado)["mapas"]
        self.assertEqual({mapa["origem"] for mapa in mapas}, {"zabbix", "tag"})
        for mapa in mapas:
            um.validate(mapa)

    def test_rd26_nada_de_nao_vaza_na_resposta_no_log_nem_no_banco(self):
        con = banco.abrir()
        coletor = zabbix.Coletor(zabbix.Amostra(AMOSTRA), CFG, ciclo=servidor.Ciclo(con))
        with self.assertLogs("agente", level="DEBUG") as log:
            self.assertTrue(coletor.passo())
        resultado = coletor.resultado
        textos = {
            "resposta": json.dumps(correlacao.topologia(resultado), ensure_ascii=False),
            "mapas": json.dumps(correlacao.lista_de_mapas(resultado), ensure_ascii=False),
            "pendentes": json.dumps(resultado.pendentes, ensure_ascii=False),
            "log": "\n".join(log.output),
            "banco": "\n".join(con.iterdump()),
        }
        for proibido in GABARITO["nao_vaza"]:
            for onde, texto in textos.items():
                self.assertNotIn(proibido, texto, f"{proibido} apareceu em {onde}")

    def test_mesma_entrada_mesma_saida_na_mesma_ordem(self):
        """Determinismo: nem a ordem em que o Zabbix entrega os dados muda o resultado."""
        dados = amostra()
        sorteio = random.Random(7)
        for chave in ("host.get", "item.get", "proxy.get"):
            sorteio.shuffle(dados[chave])
        outro = correr(dados)
        for campo in ("nos", "ligacoes", "mapas", "comunidades", "cobertura", "pendentes"):
            self.assertEqual(json.dumps(getattr(outro, campo), ensure_ascii=False),
                             json.dumps(getattr(self.resultado, campo), ensure_ascii=False), campo)


if __name__ == "__main__":
    unittest.main()
