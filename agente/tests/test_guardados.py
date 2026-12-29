# SPDX-License-Identifier: AGPL-3.0-or-later
"""Feature 018: a posição padrão do mapa (RD-39) e a cópia que serve em outro Zabbix (RD-40), pelo HTTP e com o funil atrás."""
import copy
import json
import os
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from agente import banco, config, correlacao, guardados, provas, servidor, trafego, zabbix
from agente.tests.test_gabarito import AMOSTRA, Dados, amostra

TOKEN = "t" * 24
ANA = {"id": "7", "nome": "Ana"}


def outro_zabbix() -> dict:
    """A mesma rede em outro Zabbix: nenhum host, mapa ou proxy tem o id de antes, e a ordem de texto dos hosts é a contrária."""
    texto = json.dumps(amostra(), ensure_ascii=False)
    texto = re.sub(r'"hostid": "(\d+)"', lambda m: f'"hostid": "{900 - int(m[1])}"', texto)
    texto = re.sub(r'"((?:assigned_)?proxyid)": "([1-9]\d*)"', lambda m: f'"{m[1]}": "{70 + int(m[2])}"', texto)
    return json.loads(re.sub(r'"sysmapid": "(\d+)"', lambda m: f'"sysmapid": "{50 + int(m[1])}"', texto))


class Zabbix(Dados):
    """A amostra com os filtros de `host.get` que a cópia usa: o host desligado só vem para quem pergunta por ele."""

    def chamar(self, metodo: str, params=None):
        linhas, params = super().chamar(metodo, params), params or {}
        if metodo == "host.get":
            filtro = {campo: [str(v) for v in (valor if isinstance(valor, list) else [valor])] for campo, valor in (params.get("filter") or {}).items()}
            linhas = [h for h in linhas if ("hostids" not in params or h["hostid"] in params["hostids"])
                      and all(str(h.get(campo, "0")) in valores for campo, valores in filtro.items())]
        return linhas


class Instalacao:
    """Um agente inteiro, com banco em arquivo e servidor HTTP."""

    def __init__(self, caso: unittest.TestCase, dados: dict | None = None):
        self.pasta = tempfile.mkdtemp()
        cfg = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN, "AGENTE_PORTA": "0", "DADOS_DIR": self.pasta})
        caminho = os.path.join(self.pasta, "agente.sqlite")
        self.con, do_ciclo = banco.abrir(caminho), banco.abrir(caminho)
        self.api = Zabbix(dados or amostra())
        self.coletor = zabbix.Coletor(self.api, cfg, ciclo=servidor.Ciclo(do_ciclo))
        self.srv = servidor.criar(self.coletor, cfg, con=self.con)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        for feito in (self.con.close, do_ciclo.close, self.srv.server_close, self.srv.shutdown):
            caso.addCleanup(feito)
        self.coletor.passo()
        self.nome = {f"host:{h['hostid']}": h["name"] for h in self.coletor.leitura.hosts}
        self.id = {nome: i for i, nome in self.nome.items()}

    def pedir(self, rota: str, corpo=None, token: str = TOKEN):
        pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/v1/{rota}",
                                        data=None if corpo is None else json.dumps(corpo).encode())
        pedido.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(pedido, timeout=10) as resposta:
                return resposta.status, json.load(resposta)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def baixar(self) -> dict:
        return json.loads(self.pedir("copia")[1]["copia"])

    def restaurar(self, copia, confirmar: bool = True):
        return self.pedir("copia", {"usuario": ANA, "copia": copia if isinstance(copia, str) else json.dumps(copia), "confirmar": confirmar})

    def ligacoes(self) -> set:
        """As ligações pelo nome das pontas, para comparar duas instalações. Quem não é host fica com o tipo."""
        nome = lambda no: self.nome.get(no) or no.split(":")[0]
        return {(frozenset(((nome(l["a"]), l["porta_a"]), (nome(l["b"]), l["porta_b"]))), l["camada"], l.get("tecnologia"), l.get("definido"))
                for l in self.coletor.resultado.ligacoes}

    def tabelas(self) -> dict:
        return banco.das_pessoas(self.con)

    def desligar(self, nome: str) -> None:
        next(h for h in self.api._dados["host.get"] if h["name"] == nome)["status"] = "1"
        self.coletor._proxima_estrutura = 0
        self.coletor.passo()


def definir_de_tudo(i: Instalacao) -> None:
    """Um pouco de cada coisa que uma pessoa define: tirar, tirar e desfazer, tipo de host e de ligação, item, mapa e posição."""
    entre = [l for l in i.coletor.resultado.ligacoes if l["a"] in i.nome and l["b"] in i.nome]
    com_porta = [l for l in entre if l["porta_a"]]
    tira, volta, define = com_porta[0], entre[-1], next(l for l in entre if l not in (com_porta[0], entre[-1]) and l["camada"] == "fisica")
    for l in (tira, volta):
        banco.corrigir(i.con, "tirar", "Tirar", [{**l, "veredito": "rejeitada", "fontes": sorted({p["fonte"] for p in l["provas"]})}],
                       banco.chaves(l), "7", "Ana", 1000)
    banco.desfazer(i.con, 2, "8", "Bia", 1100)
    banco.corrigir(i.con, "decisao", "Tipo", [{**define, "id": "tipo:" + define["id"], "veredito": "dwdm", "fontes": []}],
                   {define["id"], "tipo:" + define["id"]}, "7", "Ana", 1200)
    no, porta = tira["a"], tira["porta_a"]
    for d in ({"id": "tipo:" + no, "a": no, "porta_a": None, "b": no, "porta_b": None, "camada": "", "veredito": "olt", "fontes": []},
              trafego.linha(no, porta, "entrada", f"wan.rx[{porta}]")):
        banco.corrigir(i.con, "decisao", "Definir", [d], {d["id"]}, "7", "Ana", 1300)
    dois = [no[5:] for no in list(i.nome)[:2]]
    banco.guardar_mapa(i.con, {"id": "manual:0123456789ab", "nome": "Meu mapa", "hosts": dois, "origem": "manual",
                               "tags": [{"tag": "pop", "valor": "Centro"}]}, "7", 1400)
    sysmap = next(m["id"] for m in i.coletor.resultado.mapas if m["id"].startswith("zabbix:"))
    lugares = {no: [n * 10, -n, sysmap if n % 2 else "ilha:" + no] for n, no in enumerate(i.nome)}
    for mapa in ("total", sysmap, "manual:0123456789ab"):
        banco.guardar_posicao(i.con, mapa, lugares, "7", "Ana", 1500)
    i.coletor.refazer()


class Posicao(unittest.TestCase):
    def setUp(self):
        self.i = Instalacao(self)

    def salvar(self, lugares, mapa="total", **campos):
        return self.i.pedir("posicao", {"usuario": ANA, "mapa": mapa, "lugares": lugares, **campos})

    def test_rd39_salva_devolve_troca_e_tira(self):
        self.assertEqual(self.i.pedir("posicao?mapa=total"), (200, {"em": 0, "nome": "", "lugares": {}}))
        lugares = {"host:101": [10, -20, "zabbix:1"], "servidor": [0, 0], "segmento:101:ether1": [3, 4], "proxy:2": [1, 2]}
        status, r = self.salvar(lugares)
        self.assertEqual(status, 200)
        self.assertEqual(self.i.pedir("posicao?mapa=total"), (200, {"em": r["em"], "nome": "Ana", "lugares": lugares}))
        self.assertEqual(self.i.pedir("posicao?mapa=todos")[1]["em"], 0)  # um por mapa
        with mock.patch("time.time", return_value=r["em"] - 100):  # no mesmo segundo, ou com o relógio atrasado, é outro padrão
            self.assertEqual(self.salvar({"host:101": [1, 1]})[1]["em"], r["em"] + 1)
        self.assertEqual(self.salvar(None), (200, {"em": 0}))
        self.assertEqual(self.i.pedir("posicao?mapa=total")[1], {"em": 0, "nome": "", "lugares": {}})

    def test_so_mapa_que_existe_e_lugar_no_formato(self):
        self.assertEqual(self.salvar({"host:101": [1, 1]}, "zabbix:999")[0], 404)
        self.assertEqual(self.salvar({"host:101": [1, 1]}, "zabbix:1")[0], 200)
        for torto in ({}, [], "x", {"host:101": [1]}, {"host:101": [1, "2"]}, {"host:101": [True, 2]}, {"host:101": [1, 2, 3]},
                      {"host:101": [1, 2, "a", "b"]}, {"host:101": [1e9, 2]}, {"<b>": [1, 2]}, {"host:101": {"x": 1}}):
            self.assertEqual(self.salvar(torto)[0], 400, torto)
        self.assertEqual(self.salvar({"host:101": [1, 1]}, 7)[0], 400)
        self.assertEqual(self.salvar({"host:101": [1, 1]}, usuario=None)[0], 400)
        self.assertEqual(self.i.pedir("posicao", ["torto"])[0], 400)
        self.assertEqual(self.i.pedir("posicao?mapa=../x")[0], 400)
        self.assertEqual(self.i.pedir("posicao?mapa=total", token="errado" * 4)[0], 401)
        self.assertEqual(self.i.pedir("posicao?mapa=total")[1]["em"], 0)

    def test_apagar_o_mapa_apaga_o_padrao_dele(self):
        banco.guardar_mapa(self.i.con, {"id": "manual:0123456789ab", "nome": "M", "hosts": ["101"], "origem": "manual"}, "7", 1)
        banco.guardar_posicao(self.i.con, "manual:0123456789ab", {"host:101": [1, 2]}, "7", "Ana", 5)
        banco.apagar_mapa(self.i.con, "manual:0123456789ab")
        self.assertEqual(banco.posicao(self.i.con, "manual:0123456789ab")["em"], 0)


class Copia(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.aqui = Instalacao(self)
        definir_de_tudo(self.aqui)
        self.copia = self.aqui.baixar()

    def test_rd40_no_mesmo_zabbix_a_copia_volta_igual_e_a_versao_so_sobe(self):
        antes, versao = self.aqui.tabelas(), banco.versao(self.aqui.con)
        status, r = self.aqui.restaurar(self.copia)
        self.assertEqual((status, r["restaurada"], r["resumo"]["de_fora"]), (200, True, 0))
        self.assertGreater(banco.versao(self.aqui.con), versao)
        depois = self.aqui.tabelas()
        for lado in (antes, depois):
            for c in lado["correcao"]:
                c.pop("versao"), c.pop("desfeita_versao")
            for p in lado["posicao"]:
                p.pop("salvo_em")
        self.assertEqual(depois, antes)

    def test_rd40_em_outro_zabbix_tudo_cai_no_equipamento_de_mesmo_nome(self):
        la = Instalacao(self, outro_zabbix())
        self.assertFalse(set(la.nome) & set(self.aqui.nome))
        self.assertNotEqual(la.ligacoes(), self.aqui.ligacoes())  # sem a cópia, a que foi tirada aqui está lá
        status, r = la.restaurar(self.copia, confirmar=False)
        self.assertEqual((status, set(r)), (200, {"resumo"}))
        self.assertFalse(any(la.tabelas().values()))  # o resumo não escreve
        self.assertEqual({k: r["resumo"][k] for k in ("de_fora", "correcoes", "definicoes", "mapas", "posicoes")},
                         {"de_fora": 0, "correcoes": 4, "definicoes": 3, "mapas": 1, "posicoes": 3})
        self.assertEqual(la.restaurar(self.copia)[0], 200)
        self.assertEqual(la.ligacoes(), self.aqui.ligacoes())
        # A decisão tem o id que o mapa de lá dá à ligação, e não só o par: sem ela, a ligação volta com esse id.
        rejeitada = la.tabelas()["decisao"][0]
        self.assertEqual(banco.correcao(la.con, ligacao=rejeitada["id"])["n"], 1)  # e o diário a acha por ele
        banco.desfazer(la.con, 1, "7", "Ana", 2000)  # o diário restaurado ainda desfaz
        la.coletor.refazer()
        self.assertIn(rejeitada["id"], {l["id"] for l in la.coletor.resultado.ligacoes})
        # Posição, item e mapa: os mesmos nomes, com os ids de lá.
        lugares = banco.posicao(la.con, "total")["lugares"]
        self.assertEqual({la.nome[no]: lugar[:2] for no, lugar in lugares.items()},
                         {self.aqui.nome[no]: lugar[:2] for no, lugar in banco.posicao(self.aqui.con, "total")["lugares"].items()})
        self.assertEqual({lugar[2] for lugar in lugares.values()}, {"zabbix:51"} | {"ilha:" + no for no, l in lugares.items() if l[0] % 20 == 0})
        self.assertTrue(banco.posicao(la.con, "zabbix:51")["em"])
        self.assertEqual([la.nome["host:" + h] for h in la.tabelas()["mapa_aceito"][0]["hosts"]],
                         [self.aqui.nome["host:" + h] for h in self.aqui.tabelas()["mapa_aceito"][0]["hosts"]])
        item = next(d for d in la.tabelas()["definicao"] if d["id"].startswith("tipo:porta:"))
        self.assertEqual(trafego.da_porta([item], [item["a"][5:]], item["porta_a"])["itens"], {"entrada": item["veredito"]})
        # E a cópia tirada de lá volta para cá igual ao que havia.
        ida_e_volta = Instalacao(self)
        self.assertEqual(ida_e_volta.restaurar(la.baixar())[0], 200)
        self.assertEqual(ida_e_volta.tabelas()["definicao"], self.aqui.tabelas()["definicao"])

    def test_o_host_que_mudou_de_nome_tecnico_e_achado_pelo_visivel_se_for_de_um_so(self):
        dados = outro_zabbix()
        dados["host.get"][0]["host"] = "nome-novo"
        la = Instalacao(self, dados)
        self.assertEqual(la.restaurar(self.copia)[1]["resumo"]["de_fora"], 0)
        dados["host.get"][1]["name"] = dados["host.get"][0]["name"]
        la = Instalacao(self, dados)
        self.assertGreater(la.restaurar(self.copia)[1]["resumo"]["de_fora"], 0)

    def test_o_host_desligado_e_achado_pelo_nome_na_ida_e_na_volta(self):
        """O desligado não está no mapa, e o que se disse dele não se perde: nem ao tirar a cópia, nem ao restaurar, aqui ou em outro Zabbix."""
        nome = self.aqui.nome[self.aqui.tabelas()["decisao"][0]["a"]]
        antes = self.aqui.tabelas()
        self.aqui.desligar(nome)
        self.assertNotIn(nome, {n["nome"] for n in self.aqui.coletor.resultado.nos})
        copia = self.aqui.baixar()
        self.assertIn(nome, {h["nome"] for h in copia["hosts"].values()})
        self.assertEqual(self.aqui.restaurar(copia)[1]["resumo"]["de_fora"], 0)
        self.assertEqual(self.aqui.tabelas()["decisao"], antes["decisao"])
        la = Instalacao(self, outro_zabbix())
        la.desligar(nome)
        resumo = la.restaurar(copia)[1]["resumo"]
        self.assertEqual((resumo["de_fora"], resumo["achados"]), (0, resumo["equipamentos"]))

    def test_quem_nao_existe_fica_de_fora_mesmo_que_o_numero_dele_seja_de_outro_aqui(self):
        some = self.aqui.tabelas()["decisao"][0]["a"]
        dados = amostra()  # os mesmos números, como em um Zabbix clonado que seguiu outro caminho
        next(h for h in dados["host.get"] if h["hostid"] == some[5:]).update(host="CAMERA", name="CAMERA")
        la = Instalacao(self, dados)
        resumo = la.restaurar(self.copia)[1]["resumo"]
        self.assertEqual(resumo["achados"], resumo["equipamentos"] - 1)
        self.assertGreater(resumo["de_fora"], 0)
        tabelas = la.tabelas()
        self.assertFalse([d for t in ("decisao", "definicao") for d in tabelas[t] if some in (d["a"], d["b"])])
        self.assertNotIn(some, banco.posicao(la.con, "total")["lugares"])

    def test_o_mapa_que_perdeu_host_continua_so_do_super_admin(self):
        """RD-30: o módulo esconde de quem não é Super Admin o mapa com host em `ausentes`. O nome do mapa pode falar do que falta."""
        dois = self.copia["tabelas"]["mapa_aceito"][0]["hosts"]
        self.copia["tabelas"]["mapa_aceito"][0]["tags"] = []
        dados = amostra()
        dados["host.get"] = [h for h in dados["host.get"] if h["hostid"] != dois[0]]
        la = Instalacao(self, dados)
        la.restaurar(self.copia)
        mapa = next(m for m in la.pedir("mapas")[1]["mapas"] if m["id"] == "manual:0123456789ab")
        self.assertEqual((mapa["hosts"], mapa["ausentes"]), ([dois[1]], [guardados.NINGUEM]))
        self.assertEqual(la.restaurar(la.baixar())[1]["resumo"]["de_fora"], 0)  # e a cópia dele ainda volta

    def test_a_correcao_que_cita_quem_nao_existe_cai_inteira_e_a_corrente_do_desfazer_fecha(self):
        """1 cria X; 2 tira X; 3 troca Y por X, e Y tem o host que lá não existe. Sem a 3, X fica como a 2 deixou, e desfazer a 2 a devolve."""
        def lig(a, b, porta, veredito):
            return {"id": correlacao._id(a, porta, b, None, "fisica"), "a": a, "porta_a": porta, "b": b, "porta_b": None, "camada": "fisica",
                    "veredito": veredito, "fontes": []}
        aqui = Instalacao(self)
        x, y = ("host:101", "host:111", "p1"), ("host:101", "host:102", "p2")
        for escritas in ([lig(*x, "aceita")], [lig(*x, "rejeitada")], [lig(*y, "rejeitada"), lig(*x, "aceita")]):
            banco.corrigir(aqui.con, "criar", "t", escritas, banco.chaves(*escritas), "7", "Ana", 1000)
        dados = outro_zabbix()
        dados["host.get"] = [h for h in dados["host.get"] if h["hostid"] != "798"]  # o 102 de lá
        la = Instalacao(self, dados)
        self.assertEqual(la.restaurar(aqui.baixar())[1]["resumo"]["de_fora"], 1)
        self.assertEqual([(d["veredito"]) for d in la.tabelas()["decisao"]], ["rejeitada"])
        self.assertEqual([c["n"] for c in la.tabelas()["correcao"]], [1, 2])
        banco.desfazer(la.con, 2, "7", "Ana", 2000)
        self.assertEqual([(d["veredito"]) for d in la.tabelas()["decisao"]], ["aceita"])
        banco.desfazer(la.con, 1, "7", "Ana", 2000)
        self.assertEqual(la.tabelas()["decisao"], [])

    def test_rd02_a_visao_principal_de_la_responde_pelo_que_foi_dito_da_daqui(self):
        """Dois hosts com o mesmo IP são um equipamento, e a principal é a de menor id, que muda de um Zabbix para outro."""
        def com_visao(dados, novo):
            um = next(h for h in dados["host.get"] if h["name"] == nome)
            dados["host.get"].append({**copy.deepcopy(um), "hostid": novo, "host": nome + "-PING", "name": nome + "-PING"})
            dados["item.get"] = [i for i in dados["item.get"] if i["hostid"] != um["hostid"]]  # nenhuma das duas lê portas: decide o id
            dados["map.get"] = []
            return dados
        nome = "10.13-SWT-IOTA"
        aqui, la = Instalacao(self, com_visao(amostra(), "999")), Instalacao(self, com_visao(outro_zabbix(), "1"))
        no, la_no, outro = aqui.id[nome], "host:1", aqui.id["10.12-RB-KAPA"]
        a, b = sorted((no, outro))
        ligacao = {"id": correlacao._id(a, None, b, None, "fisica"), "a": a, "porta_a": None, "b": b, "porta_b": None, "camada": "fisica"}
        banco.corrigir(aqui.con, "criar", "t", [{**ligacao, "veredito": "aceita", "fontes": []}], banco.chaves(ligacao), "7", "Ana", 1000)
        d = {"id": "tipo:" + no, "a": no, "porta_a": None, "b": no, "porta_b": None, "camada": "", "veredito": "olt", "fontes": []}
        banco.corrigir(aqui.con, "decisao", "t", [d], {d["id"]}, "7", "Ana", 1000)
        banco.guardar_posicao(aqui.con, "total", {no: [7, 7]}, "7", "Ana", 1)
        banco.guardar_mapa(aqui.con, {"id": "manual:0123456789ab", "nome": "M", "hosts": [no[5:], outro[5:]], "origem": "manual"}, "7", 1)
        self.assertEqual(la.restaurar(aqui.baixar())[1]["resumo"]["de_fora"], 0)
        tabelas = la.tabelas()
        self.assertIn(tabelas["decisao"][0]["id"], {l["id"] for l in la.coletor.resultado.ligacoes})  # o id é o que o mapa de lá dá a ela
        self.assertEqual([d["id"] for d in tabelas["definicao"]], ["tipo:" + la_no])
        self.assertEqual(list(banco.posicao(la.con, "total")["lugares"]), [la.id[nome]])  # o lugar é de cada nó, pelo nome
        self.assertIn("1", tabelas["mapa_aceito"][0]["hosts"])

    def duas_visoes(self, dados: dict, nome: str, outro: str) -> dict:
        """Dois hosts da amostra com o mesmo IP, e nenhum mapa que os separe: são visões de um equipamento só."""
        um, dois = (next(h for h in dados["host.get"] if h["name"] == n) for n in (nome, outro))
        dois["interfaces"], dados["map.get"] = copy.deepcopy(um["interfaces"]), []
        return dados

    def test_cada_visao_do_equipamento_volta_ao_lugar_e_ao_mapa_dela(self):
        """RD-02: a visão que não responde pelo equipamento também é um nó do mapa. No mesmo Zabbix, restaurar não muda nada."""
        nomes = ("10.1-CRS-POP-ALFA", "10.14-RB-LAMBDA")
        aqui = Instalacao(self, self.duas_visoes(amostra(), *nomes))
        nos = [aqui.id[n] for n in nomes]
        principal = provas.visoes(aqui.coletor.leitura)[nos[0][5:]][0]
        outra = next(no for no in nos if no[5:] != principal)
        banco.guardar_posicao(aqui.con, "total", {outra: [0, 0], f"host:{principal}": [100, 100]}, "7", "Ana", 1)
        banco.guardar_mapa(aqui.con, {"id": "manual:0123456789ab", "nome": "M", "hosts": [outra[5:]], "origem": "manual"}, "7", 1)
        antes = aqui.tabelas()
        self.assertEqual(aqui.restaurar(aqui.baixar())[1]["resumo"]["de_fora"], 0)
        depois = aqui.tabelas()
        self.assertEqual([depois["posicao"][0]["lugares"], depois["mapa_aceito"]], [antes["posicao"][0]["lugares"], antes["mapa_aceito"]])

    def test_dois_equipamentos_que_aqui_sao_um_juntam_as_historias_na_ordem_do_diario(self):
        """Tudo na mesma hora, para a hora não ajudar. Vale o que se disse por último, e desfazer volta ao que se disse antes."""
        nomes = ("10.1-CRS-POP-ALFA", "10.14-RB-LAMBDA")
        aqui, la = Instalacao(self), Instalacao(self, self.duas_visoes(outro_zabbix(), *nomes))
        um, dois = (aqui.id[n] for n in nomes)
        for no, tipo in ((um, "olt"), (dois, "radio")):
            d = {"id": "tipo:" + no, "a": no, "porta_a": None, "b": no, "porta_b": None, "camada": "", "veredito": tipo, "fontes": []}
            banco.corrigir(aqui.con, "decisao", tipo, [d], {d["id"]}, "7", "Ana", 1000)
        for alvo in ("10.13-SWT-IOTA", "10.12-RB-KAPA", "PTP-ZETA-EPSILON", "SITE-INSTITUCIONAL"):  # vários, para o hash não acertar por sorte
            ligs = []
            for no, veredito in ((um, "rejeitada"), (dois, "aceita")):
                a, b = sorted((no, aqui.id[alvo]))
                ligs.append({"id": correlacao._id(a, None, b, None, "fisica"), "a": a, "porta_a": None, "b": b, "porta_b": None,
                             "camada": "fisica", "veredito": veredito, "fontes": []})
            banco.corrigir(aqui.con, "criar", alvo, [{**ligs[0], "veredito": "aceita"}], banco.chaves(ligs[0]), "7", "Ana", 1000)
            banco.corrigir(aqui.con, "trocar", alvo, ligs, banco.chaves(*ligs), "7", "Ana", 1000)  # de uma visão para a outra
        self.assertEqual(la.restaurar(aqui.baixar())[1]["resumo"]["de_fora"], 0)
        self.assertEqual([d["veredito"] for d in la.tabelas()["decisao"]], ["aceita"] * 4)
        self.assertEqual([d["veredito"] for d in la.tabelas()["definicao"]], ["radio"])
        banco.desfazer(la.con, 2, "7", "Ana", 2000)
        self.assertEqual([d["veredito"] for d in la.tabelas()["definicao"]], ["olt"])
        for n in range(10, 0, -1):
            banco.desfazer(la.con, n, "7", "Ana", 2000)
        self.assertEqual((la.tabelas()["decisao"], la.tabelas()["definicao"]), ([], []))

    def test_a_correcao_nao_cai_pelo_que_havia_antes_dela(self):
        """A entrada da porta era de um item da visão que sumiu, e uma pessoa a trocou por um item que existe: a troca vale."""
        aqui = Instalacao(self)
        for dono, chave in (("host:101", "base[ether1]"), ("host:114", "velho[ether1]"), ("host:101", "novo[ether1]")):
            d = trafego.linha("host:101", "ether1", "entrada", chave, dono)
            banco.corrigir(aqui.con, "decisao", chave, [d], {d["id"]}, "7", "Ana", 1000)
        dados = amostra()
        dados["host.get"] = [h for h in dados["host.get"] if h["hostid"] != "114"]
        la = Instalacao(self, dados)
        self.assertEqual(la.restaurar(aqui.baixar())[1]["resumo"]["de_fora"], 1)
        self.assertEqual([d["veredito"] for d in la.tabelas()["definicao"]], ["novo[ether1]"])
        banco.desfazer(la.con, 2, "7", "Ana", 2000)
        self.assertEqual([d["veredito"] for d in la.tabelas()["definicao"]], ["base[ether1]"])

    def test_a_prova_de_quem_nao_existe_aqui_nao_abre_a_correcao_a_quem_nao_a_via(self):
        """D-27: `de` diz para quem a ligação existia. Sem o host dele aqui, só o Super Admin a vê, e a correção não cai."""
        ligacao = {"id": correlacao._id("host:101", None, "host:102", None, "fisica"), "a": "host:101", "porta_a": None, "b": "host:102",
                   "porta_b": None, "camada": "fisica", "veredito": "rejeitada", "fontes": ["ia"], "provas": [{"de": "host:114"}]}
        aqui = Instalacao(self)
        banco.corrigir(aqui.con, "tirar", "t", [ligacao], banco.chaves(ligacao), "7", "Ana", 1000)
        dados = amostra()
        dados["host.get"] = [h for h in dados["host.get"] if h["hostid"] != "114"]
        la = Instalacao(self, dados)
        la.restaurar(aqui.baixar())
        self.assertEqual(la.tabelas()["correcao"][0]["decisoes"][0]["de"], [f"host:{guardados.NINGUEM}"])
        self.assertEqual(la.restaurar(la.baixar())[1]["resumo"]["de_fora"], 0)

    def test_apagar_o_mapa_pela_mesa_tira_o_padrao_da_memoria(self):
        i = Instalacao(self)
        banco.guardar_mapa(i.con, {"id": "ia:0123456789ab", "nome": "M", "hosts": ["101", "102"], "origem": "ia"}, "7", 1)
        i.coletor.refazer()
        self.assertEqual(i.pedir("posicao", {"usuario": ANA, "mapa": "ia:0123456789ab", "lugares": {"host:101": [1, 2]}})[0], 200)
        acao = {"version": "1.0", "action": {"name": "apagar_mapa", "surfaceId": "mesa", "sourceComponentId": "x",
                                             "timestamp": "2026-12-29T00:00:00.000Z", "context": {"id": "ia:0123456789ab"}}}
        self.assertEqual(i.pedir("a2ui", {"usuario": {"id": "7", "super": True, "hosts": None}, "mensagem": acao})[0], 200)
        self.assertEqual(i.pedir("posicao?mapa=ia:0123456789ab")[1]["em"], 0)

    def test_quem_decidiu_nao_vira_quem_tem_o_mesmo_numero_la(self):
        l = self.aqui.coletor.resultado.ligacoes[0]
        banco.decidir(self.aqui.con, l, "aceita", "7", 1000)  # a mesa não guarda o nome
        la = Instalacao(self, outro_zabbix())
        la.restaurar(self.aqui.baixar())
        bruno = {"id": "7", "nome": "Bruno", "super": True, "corrige": True, "hosts": None}
        r = la.pedir("conversa", {"usuario": bruno, "pedido": {"tipo": "correcoes"}})[1]
        self.assertNotIn("Bruno", {c["nome"] for c in r["correcoes"]})
        aceita = next(d["id"] for d in la.tabelas()["decisao"] if d["veredito"] == "aceita")
        r = la.pedir("conversa", {"usuario": bruno, "pedido": {"tipo": "acao", "nome": "explicar_ligacao", "argumentos": {"ligacao": aceita}, "desde": 0}})[1]
        self.assertRegex(r["mensagens"][-1]["texto"], r"Decisão de pessoa: aceita por usuário 7 em")

    def test_o_nome_de_quem_decidiu_vem_do_diario_tambem_para_quem_nao_ve_a_correcao_inteira(self):
        aqui = Instalacao(self)
        ligs = [{"id": correlacao._id("host:105", None, b, None, "fisica"), "a": "host:105", "porta_a": None, "b": b, "porta_b": None,
                 "camada": "fisica", "veredito": veredito, "fontes": []} for b, veredito in (("host:106", "rejeitada"), ("host:109", "aceita"))]
        banco.corrigir(aqui.con, "trocar", "t", ligs, banco.chaves(*ligs), "7", "Ana", 1000)
        aqui.coletor.refazer()
        bruno = {"id": "7", "nome": "Bruno", "super": True, "corrige": True, "hosts": None}  # o mesmo número, outra pessoa
        carla = {"id": "9", "nome": "Carla", "super": False, "corrige": True, "hosts": ["105", "109"]}
        aqui.pedir("conversa", {"usuario": bruno, "pedido": {"tipo": "estado", "desde": 0}})
        r = aqui.pedir("conversa", {"usuario": carla, "pedido": {"tipo": "acao", "nome": "explicar_ligacao", "argumentos": {"ligacao": ligs[1]["id"]}, "desde": 0}})[1]
        self.assertRegex(r["mensagens"][-1]["texto"], "aceita por Ana em")

    def test_toda_copia_que_o_agente_faz_ele_aceita_de_volta(self):
        """A chave do item é a do Zabbix, com o que ele aceitar nela, e os números não crescem até estourar, por mais voltas que se dê."""
        no = self.aqui.tabelas()["decisao"][0]["a"]
        for chave in ("net.if.in[ether1\u00a0WAN]", "x[" + "y" * 1100 + "]"):
            d = trafego.linha(no, "ether1", "saida", chave)
            banco.corrigir(self.aqui.con, "decisao", "t", [d], {d["id"]}, "7", "Ana", 1000)
        for _ in range(4):
            versao = banco.versao(self.aqui.con)
            self.assertEqual(self.aqui.restaurar(self.aqui.baixar())[0], 200)
            self.assertLessEqual(banco.versao(self.aqui.con) - versao, 2 * len(self.aqui.tabelas()["correcao"]))
        alta = self.aqui.baixar()
        alta["tabelas"]["correcao"][-1].update(n=2 ** 52, versao=2 ** 52)
        alta["tabelas"]["posicao"][0]["salvo_em"] = 2 ** 52
        self.assertEqual(self.aqui.restaurar(alta)[0], 200)
        self.assertLess(banco.versao(self.aqui.con), 1000)
        self.assertEqual(self.aqui.restaurar(self.aqui.baixar())[0], 200)

    def test_a_linha_que_o_funil_nao_engole_e_recusada_no_ensaio(self):
        """Ela pararia o mapa de todos a cada leitura, e sem uma leitura boa nem outra cópia se restauraria por cima."""
        with mock.patch.object(correlacao, "estruturar", side_effect=IndexError):
            self.assertEqual(self.aqui.restaurar(self.copia, confirmar=False)[1]["erro"], "copia_recusada")

    def test_o_padrao_restaurado_tem_hora_nova(self):
        """Senão o navegador que já tinha seguido esse mesmo padrão o tomaria por visto."""
        era = banco.posicao(self.aqui.con, "total")["em"]
        self.aqui.restaurar(self.copia)
        self.assertGreater(self.aqui.pedir("posicao?mapa=total")[1]["em"], era)

    def test_a_posicao_nao_espera_quem_esta_com_a_trava(self):
        with self.aqui.srv.trava:
            self.assertEqual(self.aqui.pedir("posicao?mapa=total")[0], 200)

    def test_zabbix_fora_diz_para_tentar_de_novo(self):
        self.aqui.desligar(self.aqui.nome[self.aqui.tabelas()["decisao"][0]["a"]])
        with mock.patch.object(self.aqui.api, "chamar", side_effect=zabbix.ErroZabbix("x")):
            for status, r in (self.aqui.pedir("copia"), self.aqui.restaurar(self.copia)):
                self.assertEqual((status, r["erro"], "Tente de novo" in r["detalhe"]), (400, "copia_recusada", True))

    def test_arquivo_que_nao_serve_nao_muda_nada(self):
        def com(mudar):
            torta = copy.deepcopy(self.copia)
            mudar(torta)
            return torta
        t = lambda c, tabela: c["tabelas"][tabela][0]
        tortas = {
            "não é JSON": "{", "outra coisa": "[]", "número": "7", "fundo": "[" * 100_000,
            "formato": com(lambda c: c.update(formato="x")), "versão nova": com(lambda c: c.update(versao=2)),
            "sem tabela": com(lambda c: c["tabelas"].pop("decisao")), "tabela a mais": com(lambda c: c["tabelas"].update(acesso_mcp=[])),
            "coluna a mais": com(lambda c: t(c, "decisao").update({"x) VALUES (1); --": "1"})),
            "coluna a menos": com(lambda c: t(c, "correcao").pop("texto")),
            "veredito": com(lambda c: t(c, "decisao").update(veredito="talvez")), "id": com(lambda c: t(c, "decisao").update(id="lig:x")),
            "ponta": com(lambda c: t(c, "decisao").update(a="<img>")), "camada": com(lambda c: t(c, "decisao").update(camada="xyz")),
            "segmento sem porta": com(lambda c: t(c, "decisao").update(b="segmento:101")), "tipo de coluna": com(lambda c: t(c, "correcao").update(feita_em="1")),
            "tipo que não há": com(lambda c: t(c, "definicao").update(id="tipo:host:101", veredito="nave")),
            "decisão na tabela errada": com(lambda c: c["tabelas"]["definicao"].append(t(c, "decisao"))),
            "escrita": com(lambda c: t(c, "correcao").update(decisoes=[{"depois": None, "antes": None}])),
            "mapa": com(lambda c: t(c, "mapa_aceito").update(id="zabbix:1")), "tag": com(lambda c: t(c, "mapa_aceito").update(tags=["x"])),
            "lugar": com(lambda c: t(c, "posicao").update(lugares={"host:101": "x"})), "nomes": com(lambda c: c.update(hosts={"101": "x"})),
            "repetida": com(lambda c: c["tabelas"]["mapa_aceito"].append(t(c, "mapa_aceito"))),
            "nenhum host daqui": com(lambda c: [h.update(host="x" + i, nome="x" + i) for i, h in c["hosts"].items()]),
        }
        antes = self.aqui.tabelas()
        for nome, torta in tortas.items():
            for confirmar in (False, True):
                status, r = self.aqui.restaurar(torta, confirmar)
                self.assertEqual((status, r["erro"]), (400, "copia_recusada"), nome)
            self.assertEqual(self.aqui.tabelas(), antes, nome)
        self.assertEqual(self.aqui.pedir("copia", {"usuario": ANA, "copia": {}})[0], 400)
        self.assertEqual(self.aqui.pedir("copia", token="errado" * 4)[0], 401)

    def test_restaurar_guarda_a_de_antes_e_descarta_o_rascunho(self):
        antes = self.aqui.tabelas()
        quem = {**ANA, "super": True, "corrige": True, "hosts": None}
        falar = lambda pedido: self.aqui.pedir("conversa", {"usuario": quem, "pedido": pedido})[1]
        ligacao = next(l for l in self.aqui.coletor.resultado.ligacoes if l["a"] in self.aqui.nome and l["b"] in self.aqui.nome)
        falar({"tipo": "acao", "nome": "propor_correcao", "argumentos": {"ligacao": ligacao["id"]}, "desde": 0})
        self.assertEqual(len(falar({"tipo": "estado", "desde": 0})["rascunho"]), 1)
        vazia = {**self.copia, "tabelas": {t: [] for t in self.copia["tabelas"]}}
        self.assertEqual(self.aqui.restaurar(vazia)[0], 200)
        self.assertFalse(any(self.aqui.tabelas().values()))
        estado = falar({"tipo": "estado", "desde": 0})
        self.assertEqual(estado["rascunho"], [])
        self.assertIn("restaurada", estado["mensagens"][-1]["texto"])
        pasta = os.path.join(self.aqui.pasta, "copias")
        (guardada,) = os.listdir(pasta)
        self.assertRegex(guardada, r"^antes-de-restaurar-[0-9-]+\.json$")
        self.assertEqual(os.stat(os.path.join(pasta, guardada)).st_mode & 0o777, 0o600)
        with open(os.path.join(pasta, guardada), encoding="utf-8") as f:
            self.assertEqual(self.aqui.restaurar(f.read())[0], 200)
        self.assertEqual(self.aqui.tabelas()["decisao"], antes["decisao"])

    def test_sem_lugar_para_a_de_antes_nada_muda(self):
        antes = self.aqui.tabelas()
        with mock.patch.object(guardados, "guardar", side_effect=OSError):
            self.assertEqual(self.aqui.restaurar(self.copia)[1]["erro"], "copia_recusada")
        self.assertEqual(self.aqui.tabelas(), antes)

    def test_a_copia_nao_leva_credencial_nem_nome_de_quem_ninguem_citou(self):
        banco.guardar_acessos(self.aqui.con, [{"usuario": "7", "agente": "Claude Code", "resumo": "segredo", "expira_em": 1, "usado_em": None, "nome": "Ana"}])
        texto = json.dumps(self.aqui.baixar(), ensure_ascii=False)
        self.assertNotIn("segredo", texto)
        sem_nada = Instalacao(self).baixar()
        self.assertEqual((sem_nada["hosts"], sem_nada["mapas"], sem_nada["proxies"]), ({}, {}, {}))

    def test_rd40_uma_por_dia_sempre_em_dia_e_ficam_as_30_ultimas(self):
        i, pasta = self.aqui, os.path.join(self.aqui.pasta, "copias")
        do_dia = guardados.CopiaDoDia(i.con, i.api, pasta)
        guardar = lambda: do_dia(i.coletor.leitura)
        guardar()
        (nome,) = os.listdir(pasta)
        ler = lambda: json.loads(Path(pasta, nome).read_text(encoding="utf-8"))
        self.assertEqual(ler()["tabelas"], i.tabelas())
        with mock.patch.object(guardados, "guardar") as de_novo:
            guardar()
        de_novo.assert_not_called()  # nada mudou
        banco.guardar_posicao(i.con, "livre", {"host:101": [1, 2]}, "7", "Ana", 9)
        guardar()  # no mesmo dia, o arquivo do dia acompanha
        self.assertEqual(ler()["tabelas"], i.tabelas())
        for dia in range(40):
            with mock.patch("time.strftime", return_value=f"copia-2025-01-{dia:02d}"):
                guardar()
        self.assertEqual(sorted(os.listdir(pasta)), [f"copia-2025-01-{d:02d}.json" for d in range(11, 40)] + [nome])
        with mock.patch("time.strftime", return_value="copia-2020-01-01"):  # relógio que voltou: a que acabou de sair fica
            guardar()
        self.assertEqual((len(os.listdir(pasta)), "copia-2020-01-01.json" in os.listdir(pasta)), (30, True))
        guardar()
        banco.trocar_das_pessoas(i.con, {tabela: [] for tabela in banco.DAS_PESSOAS}, 0)
        guardar()  # também quando alguém tira tudo
        self.assertFalse(any(ler()["tabelas"].values()))
        vazio = Instalacao(self)
        guardados.CopiaDoDia(vazio.con, vazio.api, os.path.join(vazio.pasta, "copias"))(vazio.coletor.leitura)
        self.assertFalse(os.path.exists(os.path.join(vazio.pasta, "copias")))

    def test_a_copia_do_dia_que_falha_nao_para_o_mapa_nem_come_o_disco(self):
        i, pasta = self.aqui, os.path.join(self.aqui.pasta, "copias")
        do_dia = guardados.CopiaDoDia(i.con, i.api, pasta)
        with mock.patch("json.dump", side_effect=OSError(28, "cheio")), self.assertLogs("agente.guardados", "ERROR"):
            do_dia(i.coletor.leitura)
        self.assertEqual(os.listdir(pasta), [])  # o pedaço escrito não fica
        do_dia(i.coletor.leitura)  # e tenta de novo
        self.assertEqual(len(os.listdir(pasta)), 1)
        i.con.execute("UPDATE definicao SET camada = 5, veredito = 'nave'")
        i.con.commit()
        with self.assertLogs("agente.guardados", "ERROR") as dito:  # a que ele não aceitaria de volta é avisada no dia, e não na troca de ambiente
            do_dia(i.coletor.leitura)
        self.assertIn("não serve", dito.output[0])


if __name__ == "__main__":
    unittest.main()
