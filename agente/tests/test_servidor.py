# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configuração (RF-01) e HTTP: /saude, autenticação (RF-07) e as rotas da 003 (http-agente.md)."""
import contextlib
import fnmatch
import io
import json
import socket
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from agente import banco, config, correlacao, servidor, trafego, zabbix
from agente.tests.test_correlacao import id_da_tag
from agente.tests.test_gabarito import Dados, amostra

AMOSTRA = str(Path(__file__).parent / "fixtures" / "zabbix-amostra.json")
TOKEN = "t" * 24
ROTAS = ("/api/v1/topologia", "/api/v1/vizinhanca?host=113", "/api/v1/mapas", "/api/v1/tags", "/api/v1/ligacao/lig:0623b814416b")


class Configuracao(unittest.TestCase):
    def test_rf01_diz_qual_variavel_falta(self):
        with self.assertRaises(config.ErroConfig) as erro:
            config.carregar({"ZABBIX_URL": "https://zabbix.invalid"})
        self.assertIn("ZABBIX_TOKEN", str(erro.exception))
        self.assertIn("AGENTE_TOKEN", str(erro.exception))
        self.assertNotIn("ZABBIX_URL", str(erro.exception))

    def test_rf01_processo_sai_com_codigo_2(self):
        saida = io.StringIO()
        with mock.patch.dict("os.environ", {}, clear=True), contextlib.redirect_stderr(saida):
            self.assertEqual(servidor.main(), 2)
        self.assertIn("ZABBIX_URL", saida.getvalue())

    def test_amostra_dispensa_o_zabbix_e_token_curto_e_recusado(self):
        cfg = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN})
        self.assertEqual((cfg.porta, cfg.ciclo_estrutura_s, cfg.ciclo_estado_s), (8090, 900, 60))
        with self.assertRaises(config.ErroConfig):
            config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": "curto"})

    def test_url_e_completada(self):
        base = {"ZABBIX_TOKEN": "x", "AGENTE_TOKEN": TOKEN}
        for url in ("https://zabbix.invalid", "https://zabbix.invalid/", "https://zabbix.invalid/api_jsonrpc.php"):
            self.assertEqual(config.carregar({**base, "ZABBIX_URL": url}).zabbix_url,
                             "https://zabbix.invalid/api_jsonrpc.php")

    def test_a_voz_nasce_desligada_e_o_que_nao_vale_diz_por_que(self):
        base = {"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN}
        cfg = config.carregar(base)
        self.assertEqual((cfg.voz_provedor, cfg.voz_modelo, cfg.voz_comando), ("nenhum", "parakeet_v3", "hex"))
        self.assertEqual(config.carregar({**base, "VOZ_PROVEDOR": " Hex "}).voz_provedor, "hex")
        for nome, valor in (("VOZ_PROVEDOR", "whisper"), ("VOZ_MODELO", "../models"), ("VOZ_MODELO", "parakeet_v3?language=en")):
            with self.assertRaisesRegex(config.ErroConfig, nome):
                config.carregar({**base, nome: valor})

    def test_a_imagem_do_agente_so_leva_de_tests_o_que_esta_na_lista(self):
        """O contexto do build é a pasta `agente/`, e o `.dockerignore` tira os testes arquivo por arquivo: ajudante novo
        que ninguém listou ia para a imagem de produção, como foi a IA de mentira do ensaio. Os serviços do compose de
        teste leem os ajudantes por volume, e não da imagem."""
        agente = Path(__file__).parents[1]
        fora = [linha.strip() for linha in (agente / ".dockerignore").read_text(encoding="utf-8").splitlines() if linha.strip()]
        entram = sorted(p.name for p in (agente / "tests").glob("*.py") if not any(fnmatch.fnmatchcase(f"tests/{p.name}", f) for f in fora))
        # Os roteiros do Zabbix de teste e o SNMP de mentira já entravam, e seguem: tirá-los é outra decisão.
        self.assertEqual(entram, ["__init__.py", "conferir_coleta.py", "conferir_zabbix.py", "snmp_de_mentira.py"])


class ComServidor(unittest.TestCase):
    def subir(self, dados: dict | None = None, motor=None):
        """O servidor em uma porta livre, com o funil inteiro atrás. `dados` troca a amostra por uma alterada."""
        cfg = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN, "AGENTE_PORTA": "0"})
        self.coletor = zabbix.Coletor(Dados(dados) if dados else zabbix.Amostra(AMOSTRA), cfg,
                                      ciclo=servidor.Ciclo(banco.abrir()))
        self.srv = servidor.criar(self.coletor, cfg, motor=motor)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def pedir(self, rota, token=None, metodo="GET"):
        pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{rota}", method=metodo)
        if token:
            pedido.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return resposta.status, json.load(resposta)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)


class Http(ComServidor):
    def setUp(self):
        self.subir()

    def test_saude(self):
        self.assertEqual(self.pedir("/saude"), (503, {"erro": "sem_dados", "detalhe": "nenhuma leitura completa ainda"}))
        self.coletor.passo()
        codigo, corpo = self.pedir("/saude")
        self.assertEqual((codigo, corpo["ok"], corpo["hosts"], corpo["ia"]), (200, True, 14, "nenhum"))
        self.assertLessEqual(corpo["idade_s"], 5)

    def test_saude_503_com_leitura_velha(self):
        self.coletor.passo()
        with mock.patch("time.time", return_value=self.coletor.leitura.lido_em + servidor.IDADE_MAXIMA_S + 1):
            self.assertEqual(self.pedir("/saude")[0], 503)

    def test_demais_rotas_exigem_o_token(self):
        self.coletor.passo()
        for rota in (*ROTAS, "/api/v1/nao-existe"):
            for token in (None, "errado" * 4, TOKEN[:-1], TOKEN + "t"):
                self.assertEqual(self.pedir(rota, token),
                                 (401, {"erro": "nao_autorizado", "detalhe": "token ausente ou inválido"}), rota)
        for rota in ROTAS:
            self.assertEqual(self.pedir(rota, TOKEN)[0], 200, rota)
        for rota in ("/api/v1/nao-existe", "/api/v1/topologia/", "/api/v1/ligacao", "/"):
            self.assertEqual(self.pedir(rota, TOKEN), (404, {"erro": "nao_encontrado", "detalhe": "rota desconhecida"}), rota)

    def test_metodo_que_nao_e_get_exige_o_token_e_responde_no_formato_do_contrato(self):
        """http-agente.md: só `GET /saude` dispensa o token, e erro é sempre `{"erro","detalhe"}`. Sem isto a
        biblioteca respondia 501 em HTML, com o método do pedido no texto, antes de olhar o token."""
        self.coletor.passo()
        for metodo in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS", "QUALQUER"):
            for rota in (*ROTAS, "/saude", "/api/v1/nao-existe"):
                self.assertEqual(self.pedir(rota, None, metodo),
                                 (401, {"erro": "nao_autorizado", "detalhe": "token ausente ou inválido"}), (metodo, rota))
                self.assertEqual(self.pedir(rota, TOKEN, metodo),
                                 (404, {"erro": "nao_encontrado", "detalhe": "rota desconhecida"}), (metodo, rota))

    def cru(self, pedido: bytes) -> tuple:
        """Pedido escrito à mão, para o que o `urllib` não deixa mandar. Devolve (linha de status, cabeçalhos, corpo)."""
        with socket.create_connection(("127.0.0.1", self.srv.server_address[1]), timeout=5) as s:
            s.sendall(pedido)
            resposta = b"".join(iter(lambda: s.recv(65536), b""))
        cabeca, _, corpo = resposta.partition(b"\r\n\r\n")
        status, _, cabecalhos = cabeca.decode().partition("\r\n")
        return status, cabecalhos, corpo

    def test_conexao_parada_e_fechada_pelo_tempo_limite(self):
        """Quem abre a conexão e não manda o pedido inteiro prendia uma linha de execução do agente até desistir, e
        para isso nem precisa do token. Vale para a linha do pedido, para os cabeçalhos e para o corpo do POST."""
        self.assertEqual(servidor.Manipulador.timeout, servidor.TEMPO_LIMITE_S)
        self.assertTrue(0 < servidor.TEMPO_LIMITE_S <= 30)
        self.coletor.passo()
        mesa = b"POST /api/v1/a2ui HTTP/1.1\r\nAuthorization: Bearer " + TOKEN.encode() + b"\r\nContent-Length: 1000\r\n\r\n"
        with mock.patch.object(servidor.Manipulador, "timeout", 0.2):
            for enviado in (b"", b"GET /saude HTT", b"GET /saude HTTP/1.1\r\nX-Lento: 1\r\n", mesa + b'{"abrir":'):
                with socket.create_connection(("127.0.0.1", self.srv.server_address[1]), timeout=5) as s:
                    s.sendall(enviado)
                    self.assertEqual(s.recv(65536), b"", enviado[:30])  # o agente fechou, sem resposta
        self.assertEqual(self.pedir("/saude")[0], 200)  # e continua atendendo

    def test_head_segue_a_mesma_regra_e_nao_leva_corpo(self):
        for token, codigo in ((b"", b"401"), (b"Authorization: Bearer " + TOKEN.encode() + b"\r\n", b"404")):
            status, cabecalhos, corpo = self.cru(b"HEAD /api/v1/mapas HTTP/1.1\r\n" + token + b"\r\n")
            self.assertEqual((status.split()[1].encode(), corpo), (codigo, b""))
            self.assertIn("application/json", cabecalhos)

    def test_rd27_pedido_malformado_e_400_em_json_sem_repetir_o_que_veio(self):
        """O que a biblioteca recusa antes das rotas (linha torta, cabeçalho demais) também sai no formato do
        contrato; a página de erro dela repetia a linha do pedido."""
        for pedido in (b"GET /api/v1/mapas texto-de-fora HTTP/1.1\r\n\r\n",
                       b"GET /api/v1/mapas HTTP/1.1\r\n" + b"X-Texto-De-Fora: 1\r\n" * 101 + b"\r\n"):
            status, cabecalhos, corpo = self.cru(pedido)
            self.assertEqual(status.split()[1], "400", pedido[:40])
            self.assertIn("application/json", cabecalhos)
            self.assertEqual(json.loads(corpo), {"erro": "pedido_invalido", "detalhe": "pedido malformado"})
            self.assertNotIn(b"exto-", corpo)


class Rotas(ComServidor):
    """Feature 003: `topologia`, `vizinhanca`, `mapas` e `ligacao`. As rotas só validam a entrada; quem recorta é
    `correlacao`, e a resposta HTTP tem de ser a mesma que a função devolve."""

    def setUp(self):
        self.subir()
        self.coletor.passo()

    def ok(self, rota: str) -> dict:
        codigo, corpo = self.pedir(rota, TOKEN)
        self.assertEqual(codigo, 200, rota)
        return corpo

    def ids(self, rota: str) -> list:
        return [no["id"] for no in self.ok(rota)["nos"]]

    def recusado(self, codigo: int, erro: str, *rotas):
        for rota in rotas:
            recebido, corpo = self.pedir(rota, TOKEN)
            self.assertEqual((recebido, corpo.get("erro"), set(corpo)), (codigo, erro, {"erro", "detalhe"}), rota)
            self.assertNotIn(TOKEN, corpo["detalhe"])

    def test_rf10_503_sem_dados_antes_da_primeira_leitura(self):
        self.subir()  # outro servidor, que ainda não leu nada
        self.recusado(503, "sem_dados", *ROTAS)
        self.assertEqual(self.pedir(ROTAS[0])[0], 401)  # sem token nem isso se fica sabendo

    def test_rf07_topologia_inteira_e_recorte_do_mapa_com_os_vizinhos_diretos(self):
        resultado = self.coletor.resultado
        tudo = self.ok("/api/v1/topologia")
        self.assertEqual(tudo, json.loads(json.dumps(correlacao.topologia(resultado))))
        self.assertEqual((tudo["versao"], tudo["mapa"], len(tudo["nos"])), (1, "todos", 17))
        self.assertEqual(self.ok("/api/v1/topologia?mapa=todos"), tudo)  # `mapa` ausente = `todos`
        # O mapa do Zabbix só tem 104, 111 e 112; 103 e 113 entram por serem vizinhos diretos.
        recorte = self.ok("/api/v1/topologia?mapa=zabbix:1")
        self.assertEqual([no["id"] for no in recorte["nos"]], ["host:103", "host:104", "host:111", "host:112", "host:113"])
        self.assertEqual((recorte["mapa"], recorte["cobertura"]["hosts"], len(recorte["ligacoes"])), ("zabbix:1", 5, 4))
        # O mapa que a tag `tv:mapa` dos hosts pede (RD-30), pelo id dele. Mapa automático não existe mais.
        self.assertEqual(self.ids("/api/v1/topologia?mapa=" + id_da_tag("Anel ALFA").replace(":", "%3A")),
                         ["host:101", "host:102", "host:114", "segmento:101:sfp-sfpplus1"])
        self.recusado(404, "nao_encontrado", "/api/v1/topologia?mapa=zabbix:404", "/api/v1/topologia?mapa=auto:101",
                      "/api/v1/topologia?mapa=auto%3Aproxy%3A2")
        self.recusado(400, "pedido_invalido", "/api/v1/topologia?mapa=", "/api/v1/topologia?mapa=zabbix%201",
                      "/api/v1/topologia?mapa=" + "a" * 65, "/api/v1/topologia?mapa=zabbix:1&mapa=auto:101")

    def test_rf07_vizinhanca_de_1_a_4_saltos(self):
        self.assertEqual(self.ids("/api/v1/vizinhanca?host=113"), ["host:104", "host:113"])  # sem `saltos`, 1
        self.assertEqual(self.ids("/api/v1/vizinhanca?host=113&saltos=1"), ["host:104", "host:113"])
        self.assertEqual(self.ids("/api/v1/vizinhanca?saltos=2&host=113"), ["host:103", "host:104", "host:111", "host:113"])
        self.assertIn("host:112", self.ids("/api/v1/vizinhanca?host=113&saltos=4"))
        self.assertEqual(self.ok("/api/v1/vizinhanca?host=113&saltos=2")["mapa"], "vizinhanca:113")
        self.recusado(404, "nao_encontrado", "/api/v1/vizinhanca?host=999")
        self.recusado(400, "pedido_invalido", "/api/v1/vizinhanca", "/api/v1/vizinhanca?host=", "/api/v1/vizinhanca?host=host:113",
                      "/api/v1/vizinhanca?host=113&saltos=0", "/api/v1/vizinhanca?host=113&saltos=5",
                      "/api/v1/vizinhanca?host=113&saltos=2.0", "/api/v1/vizinhanca?host=113&saltos=",
                      "/api/v1/vizinhanca?host=113&host=104")

    def test_rf07_mapas(self):
        mapas = self.ok("/api/v1/mapas")
        self.assertEqual(mapas, json.loads(json.dumps(correlacao.lista_de_mapas(self.coletor.resultado))))
        self.assertEqual(mapas["mapas"][0], {"id": "zabbix:1", "nome": "POP-TETA", "origem": "zabbix",
                                             "hosts": ["104", "111", "112"], "estado": "queda"})
        self.assertEqual([(m["origem"], m["nome"]) for m in mapas["mapas"][1:]],
                         [("tag", "Acesso DELTA"), ("tag", "Anel ALFA"), ("tag", "Torre ETA")])  # RD-30: nenhum automático

    def test_014_tags_do_cadastro_dos_hosts(self):
        self.assertEqual(self.ok("/api/v1/tags"), {"tags": []})  # na amostra só há `tv:mapa`, que não entra
        dados = amostra()
        next(h for h in dados["host.get"] if h["hostid"] == "101")["tags"].append({"tag": "pop", "value": "Centro"})
        self.subir(dados)
        self.coletor.passo()
        self.assertEqual(self.ok("/api/v1/tags"), {"tags": [{"tag": "pop", "valor": "Centro", "hosts": ["101"]}]})

    def test_015_o_que_uma_pessoa_associou_a_porta(self):
        rota, porta = "/api/v1/trafego?host=101&porta=", "sfp sfpplus1/é"
        nada = {"hosts": ["101"], "itens": {}, "modelos": []}
        self.assertEqual(self.ok(rota + quote(porta)), nada)
        banco.corrigir(self.srv.con, "decisao", "", [trafego.linha("host:101", porta, {"entrada": f"wan[{porta}]"})], [], "7", "Ana", 1)
        self.assertEqual(self.ok(rota + quote(porta)), {**nada, "itens": {"entrada": f"wan[{porta}]"}, "modelos": [{"papel": "entrada", "chave": "wan[{porta}]"}]})
        self.assertEqual(self.ok(rota + "outra")["itens"], {})
        for ruim in ("/api/v1/trafego", "/api/v1/trafego?host=101", "/api/v1/trafego?host=x&porta=a", rota + "a" * 256, rota + "a&porta=b"):
            self.recusado(400, "pedido_invalido", ruim)

    def test_rf08_ligacao_pelo_id(self):
        ligacao = self.ok("/api/v1/ligacao/lig:0623b814416b")
        self.assertEqual((ligacao["id"], ligacao["transporte"]), ("lig:0623b814416b", ["radio"]))
        self.assertEqual(self.ok("/api/v1/ligacao/lig%3A0623b814416b"), ligacao)
        self.recusado(404, "nao_encontrado", "/api/v1/ligacao/lig:000000000000")
        self.recusado(400, "pedido_invalido", "/api/v1/ligacao/", "/api/v1/ligacao/0623b814416b", "/api/v1/ligacao/lig:0623B814416B",
                      "/api/v1/ligacao/lig:0623b814416b/provas", "/api/v1/ligacao/lig:0623b814416")

    def test_rf02_prova_vem_de_uma_ponta_do_dono_do_segmento_ou_do_servidor(self):
        """O filtro do PHP (FiltroPermissao::ligacao) só mantém a prova cujo `de` é uma ponta da ligação, o host
        dono de um segmento ou `servidor`; outro valor tira a prova, e ligação sem prova some do mapa."""
        pelo_servidor, vistos = amostra(), set()
        next(h for h in pelo_servidor["host.get"] if h["hostid"] == "109")["proxyid"] = "0"  # órfão medido pelo servidor
        for dados in (None, pelo_servidor):
            self.subir(dados)
            self.coletor.passo()
            for ligacao in self.ok("/api/v1/topologia")["ligacoes"]:
                pontas = (ligacao["a"], ligacao["b"])
                aceitos = {*pontas, "servidor", *(f"host:{p.split(':')[1]}" for p in pontas if p.startswith("segmento:"))}
                self.assertTrue(ligacao["provas"], ligacao["id"])
                self.assertFalse([p for p in ligacao["provas"] if p["de"] not in aceitos], ligacao["id"])
                self.assertEqual(self.ok("/api/v1/ligacao/" + ligacao["id"]), ligacao)
                vistos.update("segmento" if p["de"] not in pontas else p["de"].split(":")[0] for p in ligacao["provas"])
        self.assertEqual(vistos, {"host", "proxy", "servidor", "segmento"})  # o teste passou pelos quatro casos

    def test_d04b_estado_do_mapa_e_o_pior_queda_cego_problema_desconhecido_vivo(self):
        """O PHP refaz o estado de um mapa que perdeu host com esta mesma ordem (FiltroPermissao::PIOR)."""
        dados = amostra()
        next(i for i in dados["item.get"] if i["hostid"] == "109" and i["key_"].startswith("icmpping"))["lastvalue"] = ""
        escada = ("111", "110", "113", "109", "108")  # queda, cego, problema, desconhecido, vivo
        for n, hosts in enumerate(zip(escada, escada[1:]), start=2):
            dados["map.get"].append({"sysmapid": str(n), "name": f"MAPA-{n}", "links": [], "selements": [
                {"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in hosts]})
        dados["map.get"].append({"sysmapid": "6", "name": "MAPA-6", "links": [], "selements": [
            {"selementid": "108", "elementtype": "0", "elements": [{"hostid": "108"}]}]})
        self.subir(dados)
        self.coletor.passo()
        dos_nos = {no["id"]: no["estado"] for no in self.ok("/api/v1/topologia")["nos"]}
        self.assertEqual([dos_nos[f"host:{h}"] for h in escada], ["queda", "cego", "problema", "desconhecido", "vivo"])
        dos_mapas = {m["id"]: m["estado"] for m in self.ok("/api/v1/mapas")["mapas"]}
        self.assertEqual([dos_mapas[f"zabbix:{n}"] for n in range(2, 7)], ["queda", "cego", "problema", "desconhecido", "vivo"])


if __name__ == "__main__":
    unittest.main()
