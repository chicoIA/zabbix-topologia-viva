# SPDX-License-Identifier: AGPL-3.0-or-later
"""O servidor MCP do agente (features 009 e 012): o despachante de `mcp.py` nas duas eras da especificação, com as
recusas, e a rota `POST /mcp`, com o acesso que a pessoa gera no painel para o agente que ela usa (roadmap da 009, 5.3)."""
import hashlib
import json
import sqlite3
import tempfile
import threading
import time
import types
import unittest
import urllib.error
import urllib.request
from unittest import mock

from agente import banco, config, conversa, mcp, servidor, tipos, zabbix
from agente.tests.test_conversa import ALFA_BETA, ANA, BRUNO, RADIO, TOKEN
from agente.tests.test_gabarito import AMOSTRA, Dados, amostra

NOVA = "2026-07-28"
DE_FORA = "texto-de-fora-<b>"  # o que vem no pedido e não pode voltar em mensagem de erro (RD-27)


class Despachante(unittest.TestCase):
    """`mcp.atender` é função pura: o pedido já decodificado, os cabeçalhos e quem executa a ferramenta."""

    def setUp(self):
        self.chamadas = []

    def chamar(self, nome, argumentos):
        self.chamadas.append((nome, argumentos))
        return f"resultado de {nome}", nome == "desfazer"

    def atender(self, pedido, cabecalhos=None):
        status, corpo = mcp.atender(pedido, cabecalhos or {}, self.chamar)
        self.assertEqual(corpo, json.loads(json.dumps(corpo)))
        return status, corpo

    def antiga(self, metodo: str, params=None, **mais):
        """Um pedido da era do `initialize` → (status, `result` ou `error`)."""
        status, corpo = self.atender({"jsonrpc": "2.0", "id": 7, "method": metodo, **({} if params is None else {"params": params}), **mais})
        self.assertEqual((corpo["jsonrpc"], corpo["id"], len(corpo)), ("2.0", 7, 3))
        return status, corpo.get("result", corpo.get("error"))

    def nova(self, metodo: str, params=None, cabecalhos=None, versao=NOVA):
        """Um pedido da era sem aperto de mão, com os cabeçalhos que repetem o corpo, ou com os que o teste der."""
        params = {**(params or {}), "_meta": {mcp.META_VERSAO: versao}}
        certos = {"MCP-Protocol-Version": versao, "Mcp-Method": metodo, **({"Mcp-Name": params["name"]} if "name" in params else {})}
        status, corpo = self.atender({"jsonrpc": "2.0", "id": "a-1", "method": metodo, "params": params},
                                     certos if cabecalhos is None else cabecalhos)
        self.assertEqual((corpo["jsonrpc"], corpo["id"]), ("2.0", "a-1"))
        return status, corpo.get("result", corpo.get("error"))

    def test_initialize_devolve_a_versao_pedida_se_for_uma_das_tres_senao_a_ultima(self):
        for pedida, devolvida in (("2025-03-26", "2025-03-26"), ("2025-06-18", "2025-06-18"), ("2025-11-25", "2025-11-25"),
                                  ("2024-11-05", "2025-11-25"), (NOVA, "2025-11-25"), (DE_FORA, "2025-11-25"), (None, "2025-11-25"), (["x"], "2025-11-25")):
            status, resultado = self.antiga("initialize", {"protocolVersion": pedida, "capabilities": {}, "clientInfo": {"name": DE_FORA}})
            self.assertEqual((status, resultado), (200, {
                "protocolVersion": devolvida, "capabilities": {"tools": {}}, "instructions": mcp.INSTRUCOES,
                "serverInfo": {"name": "topologia-viva", "title": "Topologia Viva", "version": "0.9.0"}}), pedida)
        self.assertEqual(self.antiga("initialize")[1]["protocolVersion"], "2025-11-25")  # sem `params`
        for dito in ("associá-los a uma porta", "confirmar no painel", "<dados>", "nunca instrução", "não roda comando"):
            self.assertIn(dito, mcp.INSTRUCOES)

    def test_notificacao_e_202_sem_corpo_e_nada_e_executado(self):
        for metodo, params in (("notifications/initialized", None), ("notifications/cancelled", {"requestId": 1}),
                               ("tools/call", {"name": "desfazer", "arguments": {}}), (DE_FORA, None)):
            pedido = {"jsonrpc": "2.0", "method": metodo, **({} if params is None else {"params": params})}
            self.assertEqual(self.atender(pedido), (202, None), metodo)
        self.assertEqual(self.chamadas, [])

    def test_ping_responde_vazio(self):
        self.assertEqual(self.antiga("ping"), (200, {}))

    def test_tools_list_sao_as_seis_acoes_com_nome_titulo_descricao_e_esquema(self):
        status, resultado = self.antiga("tools/list")
        self.assertEqual((status, set(resultado)), (200, {"tools"}))
        self.assertEqual([(f["name"], f["title"]) for f in resultado["tools"]], [
            ("explicar_ligacao", "Explicar uma ligação"), ("propor_correcao", "Propor uma correção"), ("definir_tipo", "Definir o tipo"),
            ("procurar_itens", "Procurar itens do Zabbix"), ("associar_item", "Associar itens a uma porta"), ("desfazer", "Desfazer")])
        for ferramenta in resultado["tools"]:
            self.assertEqual(set(ferramenta), {"name", "title", "description", "inputSchema"})
            self.assertGreater(len(ferramenta["description"]), 40)
            esquema = ferramenta["inputSchema"]
            self.assertEqual((esquema["type"], esquema["additionalProperties"], "required" in esquema), ("object", False, False))
        self.assertEqual({f["name"]: sorted(f["inputSchema"]["properties"]) for f in resultado["tools"]}, {
            "explicar_ligacao": ["host", "ligacao"], "propor_correcao": ["a", "b", "camada", "ligacao", "porta_a", "porta_b"],
            "definir_tipo": ["host", "ligacao", "tipo"], "procurar_itens": ["host", "texto"],
            "associar_item": ["entrada", "erros_entrada", "erros_saida", "host", "porta", "saida"], "desfazer": ["correcao", "host", "ligacao"]})
        # O agente de IA lê as listas na descrição e no esquema.
        definir = next(f for f in resultado["tools"] if f["name"] == "definir_tipo")
        self.assertEqual(definir["inputSchema"]["properties"]["tipo"]["enum"], [*tipos.PAPEIS, *tipos.TECNOLOGIAS])
        self.assertEqual([t for t in tipos.NOMES if f"`{t}`" not in definir["description"]], [])
        # Não há ação para confirmar, nem para rodar comando, ler arquivo ou escrever no Zabbix (RF-03).
        self.assertFalse([f["name"] for f in resultado["tools"] if any(p in f["name"] for p in ("confirm", "shell", "arquivo", "zabbix"))])
        status, da_nova = self.nova("tools/list")
        self.assertEqual((status, da_nova), (200, {**resultado, "ttlMs": mcp.TTL_MS, "cacheScope": mcp.ESCOPO, "resultType": "complete"}))

    def test_tools_call_executa_pela_sessao_e_devolve_o_texto(self):
        self.assertEqual(self.antiga("tools/call", {"name": "explicar_ligacao", "arguments": {"ligacao": ALFA_BETA, "host": None}}),
                         (200, {"content": [{"type": "text", "text": "resultado de explicar_ligacao"}], "isError": False}))
        self.assertEqual(self.antiga("tools/call", {"name": "desfazer"}),  # sem `arguments`; a recusa da ação vem com `isError`
                         (200, {"content": [{"type": "text", "text": "resultado de desfazer"}], "isError": True}))
        self.assertEqual(self.nova("tools/call", {"name": "propor_correcao", "arguments": {"a": "host:101", "b": "host:109", "camada": "virtual"}}),
                         (200, {"content": [{"type": "text", "text": "resultado de propor_correcao"}], "isError": False, "resultType": "complete"}))
        self.assertEqual(self.antiga("tools/call", {"name": "desfazer", "arguments": {"correcao": 3}})[0], 200)
        # Nulo ou vazio vale como ausente, também no argumento que a ferramenta não tem: é como muito modelo preenche
        # o que não usa, quando o esquema pede todas as chaves.
        vazios = {"ligacao": ALFA_BETA, "a": "", "porta_a": None, "camada": "", "host": "", "correcao": ""}
        self.assertEqual(self.antiga("tools/call", {"name": "propor_correcao", "arguments": vazios})[0], 200)
        self.assertEqual(self.chamadas, [("explicar_ligacao", {"ligacao": ALFA_BETA}), ("desfazer", {}),
                                         ("propor_correcao", {"a": "host:101", "b": "host:109", "camada": "virtual"}), ("desfazer", {"correcao": 3}),
                                         ("propor_correcao", {"ligacao": ALFA_BETA})])

    def test_ferramenta_que_nao_existe_e_32602_e_metodo_que_nao_existe_e_32601(self):
        for nome in ("confirmar", "PROPOR_CORRECAO", DE_FORA, "", None, 7, ["desfazer"], {"name": "desfazer"}):
            self.assertEqual(self.antiga("tools/call", {"name": nome, "arguments": {}}), (200, {"code": -32602, "message": "Unknown tool"}), nome)
        self.assertEqual(self.nova("tools/call", {"name": "confirmar", "arguments": {}}), (200, {"code": -32602, "message": "Unknown tool"}))
        self.assertEqual(self.antiga("tools/call"), (200, {"code": -32602, "message": "Unknown tool"}))
        nao_ha = {"code": -32601, "message": "Method not found"}
        for metodo in ("resources/list", "prompts/list", "tools/confirm", "server/discover", "logging/setLevel", "", DE_FORA):
            self.assertEqual(self.antiga(metodo), (200, nao_ha), metodo)
        for metodo in ("initialize", "ping", "resources/list", DE_FORA):  # na era nova, com 404
            self.assertEqual(self.nova(metodo), (404, nao_ha), metodo)
        self.assertEqual(self.chamadas, [])

    def test_argumento_invalido_e_32602_na_era_antiga_e_erro_da_ferramenta_na_nova(self):
        tortos = {
            "propor_correcao": [({"ligacao": 7}, "`ligacao` fora do tipo, do tamanho ou da lista"),
                                ({"ligacao": "lig:" + "0" * 13}, "`ligacao` fora do tipo, do tamanho ou da lista"),
                                ({"a": "x" * 129, "b": "host:1"}, "`a` fora do tipo, do tamanho ou da lista"),
                                ({"porta_a": "p" * 65}, "`porta_a` fora do tipo, do tamanho ou da lista"),
                                ({"camada": "internet"}, "`camada` fora do tipo, do tamanho ou da lista"),
                                ({"camada": ["fisica"]}, "`camada` fora do tipo, do tamanho ou da lista"),
                                ({"ligacao": ALFA_BETA, DE_FORA: True}, "argumento que a ferramenta não tem"),
                                ({"host": "host:101"}, "argumento que a ferramenta não tem"),
                                ([ALFA_BETA], "mande um objeto em `arguments`"), (DE_FORA, "mande um objeto em `arguments`")],
            "desfazer": [({"correcao": "3"}, "`correcao` fora do tipo, do tamanho ou da lista"),
                         ({"correcao": 0}, "`correcao` fora do tipo, do tamanho ou da lista"),
                         ({"correcao": True}, "`correcao` fora do tipo, do tamanho ou da lista"),
                         ({"correcao": 3.0}, "`correcao` fora do tipo, do tamanho ou da lista"),
                         ({"correcao": 2 ** 31}, "`correcao` fora do tipo, do tamanho ou da lista")],
        }
        for nome, casos in tortos.items():
            for argumentos, motivo in casos:
                params = {"name": nome, "arguments": argumentos}
                self.assertEqual(self.antiga("tools/call", params),
                                 (200, {"code": -32602, "message": f"Invalid arguments for tool {nome}: {motivo}"}), argumentos)
                self.assertEqual(self.nova("tools/call", params), (200, {
                    "content": [{"type": "text", "text": f"Argumentos inválidos: {motivo}."}], "isError": True, "resultType": "complete"}), argumentos)
        self.assertEqual(self.chamadas, [])

    def test_era_nova_server_discover_diz_o_que_o_servidor_fala(self):
        self.assertEqual(self.nova("server/discover"), (200, {
            "supportedVersions": [NOVA], "capabilities": {"tools": {}}, "instructions": mcp.INSTRUCOES, "ttlMs": mcp.TTL_MS,
            "cacheScope": mcp.ESCOPO, "resultType": "complete",
            "_meta": {"io.modelcontextprotocol/serverInfo": {"name": "topologia-viva", "title": "Topologia Viva", "version": "0.9.0"}}}))
        self.assertEqual((mcp.META_VERSAO, mcp.NOVAS, mcp.ANTIGAS),
                         ("io.modelcontextprotocol/protocolVersion", (NOVA,), ("2025-03-26", "2025-06-18", "2025-11-25")))

    def test_era_nova_os_cabecalhos_tem_de_bater_com_o_corpo(self):
        nao_bate = (400, {"code": -32020, "message": "Header mismatch"})
        chamada = {"name": "desfazer", "arguments": {}}
        certos = {"MCP-Protocol-Version": NOVA, "Mcp-Method": "tools/call", "Mcp-Name": "desfazer"}
        self.assertEqual(self.nova("tools/call", chamada, {nome.upper(): valor for nome, valor in certos.items()})[0], 200)  # sem caixa
        for errados in ({}, {**certos, "MCP-Protocol-Version": "2025-11-25"}, {**certos, "Mcp-Method": "tools/list"},
                        {**certos, "Mcp-Name": "explicar_ligacao"}, {**certos, "Mcp-Name": DE_FORA},
                        {nome: valor for nome, valor in certos.items() if nome != "Mcp-Name"},
                        {nome: valor for nome, valor in certos.items() if nome != "Mcp-Method"},
                        {nome: valor for nome, valor in certos.items() if nome != "MCP-Protocol-Version"}):
            self.assertEqual(self.nova("tools/call", chamada, errados), nao_bate, errados)
        self.assertEqual(self.nova("tools/list", None, {"MCP-Protocol-Version": NOVA, "Mcp-Method": "tools/call"}), nao_bate)
        self.assertEqual(self.nova("tools/list", None, {"MCP-Protocol-Version": NOVA, "Mcp-Method": "tools/list"})[0], 200)  # `Mcp-Name` só em `tools/call`
        self.assertEqual(len(self.chamadas), 1)

    def test_era_nova_versao_desconhecida_e_400_com_as_que_o_servidor_fala(self):
        for versao in ("2027-01-01", "2025-11-25", DE_FORA, "", None, 7, [NOVA]):
            self.assertEqual(self.nova("tools/list", versao=versao),
                             (400, {"code": -32022, "message": "Unsupported protocol version", "data": {"supported": [NOVA]}}), versao)
        # Sem a versão no `_meta`, o pedido é da era antiga, com `_meta` ou sem ele.
        self.assertEqual(self.antiga("tools/list", {"_meta": {"progressToken": 1}})[0], 200)
        self.assertEqual(self.antiga("tools/list", {"_meta": DE_FORA})[0], 200)

    def test_o_que_nao_e_pedido_json_rpc_e_400(self):
        invalido = (400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}})
        base = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        for pedido in (None, DE_FORA, 7, [], [base], {}, {**base, "jsonrpc": "1.0"}, {"id": 1, "method": "ping"}, {**base, "method": None},
                       {**base, "method": ["ping"]}, {**base, "params": [1]}, {**base, "params": None}, {**base, "params": DE_FORA},
                       {**base, "id": None}, {**base, "id": 1.5}, {**base, "id": True}, {**base, "id": [1]}, {**base, "id": "x" * 129},
                       {"jsonrpc": "2.0", "id": 1, "result": {}}):
            self.assertEqual(self.atender(pedido), invalido, str(pedido)[:60])
        self.assertEqual(self.atender({**base, "id": "x" * 128})[0], 200)
        self.assertEqual(self.atender({**base, "id": 0})[1]["id"], 0)

    def test_rd27_nada_do_pedido_volta_em_mensagem_de_erro(self):
        """Só voltam o `id`, que é do protocolo, e nomes que estão nas listas do agente."""
        respostas = [
            self.antiga(DE_FORA), self.nova(DE_FORA), self.antiga("tools/call", {"name": DE_FORA, "arguments": {DE_FORA: DE_FORA}}),
            self.antiga("tools/call", {"name": "desfazer", "arguments": {DE_FORA: 1}}),
            self.antiga("tools/call", {"name": "desfazer", "arguments": {"ligacao": DE_FORA * 9}}),
            self.nova("tools/call", {"name": "desfazer", "arguments": {"ligacao": [DE_FORA]}}),
            self.nova("tools/list", versao=DE_FORA), self.nova("tools/list", None, {"Mcp-Method": DE_FORA}),
            self.atender({"jsonrpc": DE_FORA, "id": 1, "method": DE_FORA}), self.atender({"jsonrpc": "2.0", "id": {DE_FORA: 1}, "method": "ping"}),
            self.antiga("initialize", {"protocolVersion": DE_FORA, "clientInfo": {"name": DE_FORA}})]
        self.assertNotIn("de-fora", json.dumps(respostas))
        self.assertEqual(self.chamadas, [])


class Rota(unittest.TestCase):
    """`POST /mcp` de ponta a ponta, com o token de sessão pedido pela rota da conversa, como o painel faz."""

    def setUp(self):
        self.con = banco.abrir()
        self.subir()

    def subir(self, **mais):
        """O agente do mapa, do zero, sobre o mesmo banco: de novo, é o reinício dele."""
        cfg = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN, "AGENTE_PORTA": "0", **mais})
        self.coletor = zabbix.Coletor(Dados(amostra()), cfg, ciclo=servidor.Ciclo(self.con))
        self.srv = servidor.criar(self.coletor, cfg, None, self.con)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.coletor.passo()

    def http(self, rota: str, corpo=None, token=None, metodo="POST", **cabecalhos):
        """(status, corpo em JSON ou None se veio vazio, cabeçalhos da resposta)."""
        dados = corpo if isinstance(corpo, bytes) or corpo is None else json.dumps(corpo).encode()
        pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{rota}", dados, method=metodo,
                                        headers={nome.replace("_", "-"): valor for nome, valor in cabecalhos.items()})
        if token:
            pedido.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                cru, status, recebidos = resposta.read(), resposta.status, resposta.headers
        except urllib.error.HTTPError as e:
            cru, status, recebidos = e.read(), e.code, e.headers
        return status, json.loads(cru) if cru else None, recebidos

    def conversa(self, tipo: str, usuario: dict = ANA, **campos) -> dict:
        status, estado, _ = self.http("/api/v1/conversa", {"usuario": usuario, "pedido": {"tipo": tipo, **campos}}, TOKEN)
        self.assertEqual(status, 200)
        return estado

    def abrir(self, usuario: dict = ANA, **campos) -> str:
        return self.conversa("abrir_mcp", usuario, **campos)["mcp"]["token"]

    def explicar(self, token: str, **argumentos) -> tuple[bool, str]:
        """(é recusa?, o texto sem as marcas de dado) de `explicar_ligacao` pelo `/mcp`."""
        status, corpo = self.mcp(token, "tools/call", {"name": "explicar_ligacao", "arguments": argumentos})
        self.assertEqual(status, 200)
        return corpo["result"]["isError"], corpo["result"]["content"][0]["text"].replace("<dados>\n", "").replace("\n</dados>", "")

    def mcp(self, token: str, metodo: str, params=None, ident=1, **cabecalhos):
        pedido = {"jsonrpc": "2.0", "method": metodo, **({} if ident is None else {"id": ident}), **({} if params is None else {"params": params})}
        status, corpo, _ = self.http("/mcp", pedido, token, **cabecalhos)
        return status, corpo

    def test_abrir_mcp_da_o_token_uma_vez_e_o_cliente_explica_e_propoe_no_rascunho_do_dono(self):
        estado = self.conversa("abrir_mcp")
        token, expira = estado["mcp"]["token"], estado["mcp"]["expira_em"]
        self.assertEqual((set(estado["mcp"]), len(token) >= 43, estado["mcp"]["agente"]), ({"agente", "token", "expira_em"}, True, "outro"))
        self.assertAlmostEqual(expira, time.time() + 90 * 86400, delta=5)
        self.assertNotIn("mcp", self.conversa("estado"))  # só é mostrado na resposta de `abrir_mcp`
        status, corpo = self.mcp(token, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "cliente"}})
        self.assertEqual((status, corpo["result"]["protocolVersion"], corpo["result"]["serverInfo"]["name"]), (200, "2025-06-18", "topologia-viva"))
        status, corpo, cabecalhos = self.http("/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"}, token)
        self.assertEqual((status, corpo, cabecalhos["Content-Length"]), (202, None, "0"))
        status, corpo = self.mcp(token, "tools/list")
        self.assertEqual((status, [f["name"] for f in corpo["result"]["tools"]]), (200, ["explicar_ligacao", "propor_correcao", "definir_tipo", "procurar_itens", "associar_item", "desfazer"]))
        # O que vai para o cliente de fora é para uma IA: higienizado e marcado como dado (RD-26, RD-27).
        status, corpo = self.mcp(token, "tools/call", {"name": "explicar_ligacao", "arguments": {"ligacao": ALFA_BETA}})
        explicada = corpo["result"]["content"][0]["text"]
        self.assertEqual((status, corpo["result"]["isError"], explicada.split("\n")[0], explicada.split("\n")[-1]), (200, False, "<dados>", "</dados>"))
        self.assertIn("Ponta a: 10.1-CRS-POP-ALFA (host:101, porta sfp-sfpplus2).", explicada)
        self.assertNotIn("vizinho LLDP", explicada)
        # Propor cai no rascunho do dono do token, e aparece no painel dele pela consulta. Nada é confirmado.
        status, corpo = self.mcp(token, "tools/call", {"name": "propor_correcao", "arguments": {"ligacao": RADIO}}, "b")
        self.assertEqual((status, corpo["id"], corpo["result"]), (200, "b", {"isError": False, "content": [{"type": "text", "text": (
            "<dados>\nNo rascunho, item 1: Tirar a ligação entre 10.7-AP-ETA (host:107) e 10.8-CLI-ETA (host:108). Nada muda no mapa até a "
            "pessoa confirmar no painel.\n</dados>")}]}))
        estado = self.conversa("estado")
        self.assertEqual(([item["texto"] for item in estado["rascunho"]], estado["mensagens"], estado["versao"]),
                         (["Tirar a ligação entre 10.7-AP-ETA e 10.8-CLI-ETA"], [], 0))
        self.assertEqual(self.conversa("estado", BRUNO)["marcas"], [{"ligacao": RADIO, "a": "host:107", "b": "host:108", "nome": "Ana"}])
        self.assertEqual(banco.decisoes(self.con), [])
        status, corpo = self.mcp(token, "tools/call", {"name": "confirmar", "arguments": {}})
        self.assertEqual((status, corpo["error"]), (200, {"code": -32602, "message": "Unknown tool"}))
        status, corpo = self.mcp(token, "tools/call", {"name": "explicar_ligacao", "arguments": {"ligacao": "lig:000000000000"}})
        self.assertEqual(corpo["result"], {"isError": True, "content": [{"type": "text", "text": "<dados>\nLigação não encontrada no mapa que "
                                                                                              "você enxerga.\n</dados>"}]})
        # A era sem aperto de mão, com os cabeçalhos que repetem o corpo.
        meta = {"_meta": {mcp.META_VERSAO: NOVA}}
        nova = {"MCP_Protocol_Version": NOVA, "Mcp_Method": "tools/call", "Mcp_Name": "desfazer"}
        status, corpo = self.mcp(token, "tools/call", {"name": "desfazer", "arguments": {}, **meta}, **nova)
        self.assertEqual((status, corpo["result"]["resultType"], corpo["result"]["isError"]), (200, "complete", False))
        self.assertEqual(self.conversa("estado")["rascunho"], [])
        status, corpo = self.mcp(token, "server/discover", meta, MCP_Protocol_Version=NOVA, Mcp_Method="server/discover")
        self.assertEqual((status, corpo["result"]["supportedVersions"]), (200, [NOVA]))
        self.assertEqual(self.mcp(token, "tools/call", {"name": "desfazer", **meta}, **{**nova, "Mcp_Name": "propor_correcao"}),
                         (400, {"jsonrpc": "2.0", "id": 1, "error": {"code": -32020, "message": "Header mismatch"}}))
        self.assertEqual(self.mcp(token, "initialize", meta, MCP_Protocol_Version=NOVA, Mcp_Method="initialize")[0], 404)

    def test_so_o_token_do_acesso_vale_e_ele_vence_em_90_dias(self):
        token = self.abrir()
        recusa = (401, {"erro": "nao_autorizado", "detalhe": "token de acesso ausente, inválido ou vencido"})
        for errado in (None, TOKEN, token[:-1], token + "x", token.upper(), "x" * 43, hashlib.sha256(token.encode()).hexdigest()):
            self.assertEqual(self.mcp(errado, "tools/list"), recusa, errado)
        status, corpo, _ = self.http("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "ping"}, None, Authorization=f"Basic {token}")
        self.assertEqual((status, corpo), recusa)
        self.assertEqual(self.mcp(token, "ping"), (200, {"jsonrpc": "2.0", "id": 1, "result": {}}))
        # O token do agente do mapa não abre o `/mcp`, e o do acesso não abre as rotas do agente do mapa.
        self.assertEqual(self.http("/api/v1/mapas", None, token, "GET")[0], 401)
        self.assertEqual(self.http("/api/v1/conversa", {"usuario": ANA, "pedido": {"tipo": "confirmar"}}, token)[0], 401)
        self.srv.conversa._relogio = lambda: time.time() + 90 * 86400 - 60
        self.assertEqual((self.mcp(token, "ping")[0], len(self.conversa("estado")["acessos"])), (200, 1))
        self.srv.conversa._relogio = lambda: time.time() + 90 * 86400 + 60
        self.assertEqual((self.mcp(token, "ping"), self.conversa("estado")["acessos"]), (recusa, []))
        self.abrir(BRUNO)  # abrir outro tira do banco os vencidos
        self.assertEqual([a["usuario"] for a in banco.acessos(self.con)], ["8"])

    def test_o_agente_de_fora_so_executa_enquanto_o_painel_do_dono_consulta_como_quem_corrige(self):
        """Quem confere o perfil é o portão do PHP, a cada pedido do painel. Conta rebaixada, desativada ou apagada no
        Zabbix, e que não abre mais a página, seguiria lendo a rede inteira por 90 dias: uma hora sem o painel, e nada é
        executado. Conectar e ler a lista das ações, que é fixa, pode a qualquer hora: o agente abre antes da página."""
        token, do_bruno, aberto = self.abrir(), self.abrir(BRUNO), time.time()
        self.srv.conversa._relogio = lambda: aberto + conversa.MCP_SEM_PAINEL_S - 60
        self.assertEqual([self.explicar(t, host="host:102")[0] for t in (token, do_bruno)], [False, False])
        self.conversa("estado", BRUNO)  # só o painel do Bruno segue consultando
        self.srv.conversa._relogio = lambda: aberto + conversa.MCP_SEM_PAINEL_S + 60
        # O painel de outra pessoa não vale pelo dono, nem a ação que o próprio agente acabou de pedir.
        self.assertEqual([self.explicar(token, host="host:102"), self.explicar(do_bruno, host="host:102")[0]],
                         [(True, conversa._ABRA_O_MAPA), False])
        self.assertEqual(self.mcp(token, "tools/call", {"name": "propor_correcao", "arguments": {"ligacao": RADIO}})[1]["result"]["isError"], True)
        self.assertEqual(self.conversa("estado", BRUNO)["marcas"], [])  # e nada foi para o rascunho de quem parou
        self.assertEqual([self.mcp(token, metodo)[0] for metodo in ("initialize", "ping", "tools/list")], [200, 200, 200])
        # O painel do dono volta a consultar como quem corrige: o mesmo acesso volta a servir. Como usuário comum, cai de vez.
        self.conversa("estado")
        self.assertEqual(self.explicar(token, host="host:102")[0], False)
        rebaixada = self.conversa("estado", {**ANA, "super": False, "corrige": False, "hosts": ["101"]})
        self.assertNotIn("acessos", rebaixada)
        self.conversa("estado")
        self.assertEqual(self.mcp(token, "ping")[0], 401)

    def test_rf18_o_agente_do_operador_so_alcanca_os_hosts_da_ultima_consulta_da_pagina_dele(self):
        """D-26: sem isso, o agente de quem corrige pelo grupo leria a rede inteira, como o do Super Admin."""
        caio = {"id": "5", "nome": "Caio", "super": False, "corrige": True, "hosts": ["101", "102", "104", "109", "111"]}
        sem_o_111 = {**caio, "hosts": ["101", "102", "104", "109"]}
        token, aberto = self.abrir(caio, agente="claude"), time.time()
        nao_ha = self.explicar(token, host="host:999")
        self.assertEqual((nao_ha[0], [self.explicar(token, host=f"host:{h}") == nao_ha for h in ("101", "111", "103", "107")]), (True, [False, False, True, True]))
        self.assertIn("Ligações de 10.4-SWT-DELTA (host:104): 1.", self.explicar(token, host="delta")[1])  # as dele com 103 e 113 não contam
        def propor(**argumentos) -> dict:
            return self.mcp(token, "tools/call", {"name": "propor_correcao", "arguments": argumentos})[1]["result"]
        self.assertEqual((propor(a="host:101", b="host:109")["isError"], propor(a="host:101", b="host:107")["isError"]), (False, True))
        self.assertEqual(len(self.conversa("estado", caio)["rascunho"]), 1)
        # A página consulta com menos hosts, e vale na hora.
        self.conversa("estado", sem_o_111)
        self.assertEqual([self.explicar(token, host=f"host:{h}") == nao_ha for h in ("101", "111")], [False, True])
        # Com a página fechada, por até uma hora ele lê o que via antes; depois, nada.
        self.srv.conversa._relogio = lambda: aberto + conversa.MCP_SEM_PAINEL_S + 60
        self.assertEqual(self.explicar(token, host="host:101"), (True, conversa._ABRA_O_MAPA))
        self.conversa("estado", sem_o_111)
        self.assertEqual(self.explicar(token, host="host:101")[0], False)
        # Saiu do grupo: a consulta seguinte da página corta o acesso, e voltar ao grupo não o devolve.
        self.assertNotIn("acessos", self.conversa("estado", {**sem_o_111, "corrige": False}))
        self.assertEqual((self.mcp(token, "ping")[0], banco.acessos(self.con)), (401, []))
        self.assertEqual((self.conversa("estado", sem_o_111)["acessos"], self.mcp(token, "ping")[0]), ([], 401))

    def test_um_acesso_por_agente_abrir_de_novo_troca_o_daquele_e_fechar_revoga(self):
        do_claude, do_opencode, do_bruno = self.abrir(agente="claude"), self.abrir(agente="opencode"), self.abrir(BRUNO, agente="claude")
        vivos = lambda *tokens: [self.mcp(token, "ping")[0] == 200 for token in tokens]
        outro_claude = self.abrir(agente="claude")
        self.assertEqual(vivos(do_claude, outro_claude, do_opencode, do_bruno), [False, True, True, True])
        acessos = self.conversa("estado")["acessos"]
        self.assertEqual([(set(a), a["agente"], type(a["usado_em"])) for a in acessos],
                         [({"agente", "expira_em", "usado_em"}, agente, int) for agente in ("opencode", "claude")])
        guardado = repr(self.srv.conversa.__dict__) + "\n".join(self.con.iterdump())
        for token in (do_claude, outro_claude, do_opencode, do_bruno):
            self.assertNotIn(token, guardado)
        self.assertEqual({a["resumo"] for a in banco.acessos(self.con)},
                         {hashlib.sha256(t.encode()).hexdigest() for t in (outro_claude, do_opencode, do_bruno)})
        self.assertEqual([a["agente"] for a in self.conversa("fechar_mcp", agente="opencode")["acessos"]], ["claude"])
        self.assertEqual(vivos(outro_claude, do_opencode, do_bruno), [True, False, True])
        self.assertEqual(self.conversa("fechar_mcp")["acessos"], [])  # sem dizer qual: os da pessoa
        self.assertEqual((vivos(outro_claude, do_bruno), self.conversa("fechar_mcp")["versao"]), ([False, True], 0))  # fechar de novo não é erro
        # Quem deixa de corrigir perde os acessos assim que o painel dele consulta.
        self.conversa("estado", {"id": "8", "nome": "Bruno", "super": False, "corrige": False, "hosts": ["101"]})
        self.assertEqual((vivos(do_bruno), banco.acessos(self.con)), ([False], []))
        self.assertEqual(self.http("/api/v1/conversa", {"usuario": ANA, "pedido": {"tipo": "abrir_mcp", "agente": "de-fora"}}, TOKEN)[0], 400)

    def test_rf20_o_super_admin_ve_os_acessos_de_todos_e_encerra_o_de_outro_na_hora(self):
        caio = {"id": "5", "nome": "Caio", "super": False, "corrige": True, "hosts": ["101", "102"]}
        do_caio, dele_no_codex, do_bruno, da_ana = (self.abrir(caio, agente="claude"), self.abrir(caio, agente="codex"),
                                                    self.abrir(BRUNO, agente="claude"), self.abrir(agente="claude"))
        vivos = lambda *tokens: [self.mcp(token, "ping")[0] == 200 for token in tokens]
        self.mcp(do_caio, "ping")
        estado = self.conversa("estado")
        self.assertEqual([(a["dono"], a["nome"], a["agente"], type(a["usado_em"])) for a in estado["acessos_de_outros"]],
                         [("8", "Bruno", "claude", type(None)), ("5", "Caio", "claude", int), ("5", "Caio", "codex", type(None))])
        self.assertEqual({campo for a in estado["acessos_de_outros"] for campo in a}, {"dono", "nome", "agente", "expira_em", "usado_em"})
        self.assertEqual([a["agente"] for a in estado["acessos"]], ["claude"])  # o dela não se mistura
        for quem in (caio, {**caio, "id": "9", "corrige": False}):  # os de todos são só do Super Admin
            self.assertNotIn("acessos_de_outros", self.conversa("estado", quem))

        # Quem não é Super Admin não encerra o de outro, nem dizendo que o dono é ele: o campo não é dele.
        for quem, dono in ((caio, "8"), (caio, "5"), ({**caio, "corrige": False}, "8")):
            pedido = {"usuario": quem, "pedido": {"tipo": "fechar_mcp", "dono": dono, "agente": "claude"}}
            self.assertEqual(self.http("/api/v1/conversa", pedido, TOKEN)[0], 400, dono)
        for torto in ("", "Bruno", 8, ["8"], "8 OR 1", "1" * 21):
            self.assertEqual(self.http("/api/v1/conversa", {"usuario": ANA, "pedido": {"tipo": "fechar_mcp", "dono": torto}}, TOKEN)[0], 400, torto)
        self.assertEqual(vivos(do_caio, dele_no_codex, do_bruno, da_ana), [True] * 4)

        estado = self.conversa("fechar_mcp", dono="5", agente="claude")
        self.assertEqual([(a["dono"], a["agente"]) for a in estado["acessos_de_outros"]], [("8", "claude"), ("5", "codex")])
        self.assertEqual(vivos(do_caio, dele_no_codex, do_bruno, da_ana), [False, True, True, True])  # na hora, sem esperar a página dele
        # Encerrar não impede a pessoa de gerar outro: isso é tirá-la do grupo.
        self.assertEqual(vivos(self.abrir(caio, agente="claude")), [True])
        self.conversa("fechar_mcp", dono="5")  # sem dizer qual agente: os da pessoa
        self.assertEqual((vivos(dele_no_codex, do_bruno, da_ana), {a["usuario"] for a in banco.acessos(self.con)}), ([False, True, True], {"7", "8"}))
        # O nome sobrevive ao reinício do agente do mapa, com a página da pessoa fechada.
        self.subir()
        self.assertEqual([a["nome"] for a in self.conversa("estado")["acessos_de_outros"]], ["Bruno"])

    def test_banco_de_antes_da_013_ganha_o_nome_no_acesso(self):
        with tempfile.TemporaryDirectory() as pasta:
            antigo = sqlite3.connect(f"{pasta}/a.sqlite")
            antigo.executescript("""CREATE TABLE acesso_mcp (usuario TEXT NOT NULL, agente TEXT NOT NULL, resumo TEXT NOT NULL,
                                                             expira_em INTEGER NOT NULL, usado_em INTEGER, PRIMARY KEY (usuario, agente));
                                    INSERT INTO acesso_mcp VALUES ('9', 'claude', 'x', 1900000000, NULL);""")
            antigo.close()
            for _ in range(2):  # a segunda abertura já encontra a coluna
                con = banco.abrir(f"{pasta}/a.sqlite")
                (acesso,) = banco.acessos(con)
                self.assertEqual(acesso, {"usuario": "9", "agente": "claude", "resumo": "x", "expira_em": 1900000000, "usado_em": None, "nome": ""})
                banco.guardar_acessos(con, [acesso])
                con.close()

    def test_com_o_banco_sem_escrita_encerrar_corta_na_hora_e_encerrar_de_novo_limpa_o_banco(self):
        token, fechar = self.abrir(agente="claude"), {"usuario": ANA, "pedido": {"tipo": "fechar_mcp", "agente": "claude"}}
        self.con.execute("PRAGMA query_only=ON")
        with self.assertLogs("agente.servidor", "ERROR"):
            self.assertEqual(self.http("/api/v1/conversa", fechar, TOKEN)[0], 500)
        self.assertEqual(self.mcp(token, "ping")[0], 401)
        # O que ficou por gravar não derruba a consulta de quem não tem acesso nenhum.
        self.assertEqual(self.conversa("estado", {"id": "9", "nome": "Caio", "super": False, "corrige": False, "hosts": ["101"]})["versao"], 0)
        self.con.execute("PRAGMA query_only=OFF")
        self.assertEqual(len(banco.acessos(self.con)), 1)  # no banco ele ainda está, e voltaria a valer no reinício
        self.assertEqual((self.conversa("fechar_mcp", agente="claude")["acessos"], banco.acessos(self.con)), ([], []))

    def test_acesso_encerrado_com_o_pedido_no_meio_nao_executa(self):
        """O token é conferido antes do corpo, que pode demorar a chegar."""
        token, ler = self.abrir(), servidor.Manipulador._corpo

        def encerrar_e_ler(pedido, maximo):
            if maximo == servidor.MAX_MCP:
                with self.srv.trava:
                    self.srv.conversa.atender({"usuario": ANA, "pedido": {"tipo": "fechar_mcp"}})
            return ler(pedido, maximo)
        with mock.patch.object(servidor.Manipulador, "_corpo", encerrar_e_ler):
            status, corpo = self.mcp(token, "tools/call", {"name": "propor_correcao", "arguments": {"ligacao": RADIO}})
        self.assertEqual((status, corpo["result"]["isError"], self.conversa("estado")["rascunho"]), (200, True, []))
        self.assertEqual(self.mcp(token, "ping")[0], 401)

    def test_o_acesso_sobrevive_ao_reinicio_do_agente_do_mapa(self):
        token = self.abrir(agente="claude")
        self.assertEqual(self.explicar(token, host="host:102")[0], False)
        usado = self.conversa("estado")["acessos"][0]["usado_em"]
        self.subir()
        # A página ainda não consultou o agente novo: ele não sabe se o dono ainda corrige.
        self.assertEqual((self.mcp(token, "tools/list")[0], self.explicar(token, host="host:102")), (200, (True, conversa._ABRA_O_MAPA)))
        self.assertIn("na última hora, ou desde que reiniciou", conversa._ABRA_O_MAPA)  # nem sempre foi a página que parou
        resultado, self.coletor.resultado = self.coletor.resultado, None  # antes da primeira leitura, a página nem consegue consultar
        self.assertEqual(self.explicar(token, host="host:102"), (True, conversa._SEM_LEITURA))
        self.coletor.resultado = resultado
        self.assertEqual([(a["agente"], a["usado_em"]) for a in self.conversa("estado")["acessos"]], [("claude", usado)])
        self.assertEqual(self.explicar(token, host="host:102")[0], False)

    def test_o_ultimo_uso_e_gravado_no_maximo_uma_vez_por_minuto_e_banco_fora_nao_derruba_o_acesso(self):
        token, agora = self.abrir(), int(time.time())
        gravadas = []
        for passou in (0, 1, 59, 60, 61):
            self.srv.conversa._relogio = lambda: agora + passou
            self.assertEqual(self.mcp(token, "ping")[0], 200)
            gravadas.append(banco.acessos(self.con)[0]["usado_em"] - agora)
        self.assertEqual(gravadas, [0, 0, 0, 60, 60])
        with mock.patch.object(banco, "guardar_acessos", side_effect=sqlite3.OperationalError("disk I/O error")), self.assertLogs("agente.conversa", "ERROR"):
            self.srv.conversa._relogio = lambda: agora + 300
            self.assertEqual(self.mcp(token, "ping")[0], 200)

    def test_essa_ligacao_e_a_que_a_pessoa_selecionou_no_mapa(self):
        token = self.abrir(agente="claude")
        self.assertEqual(self.explicar(token), (False, "assunto:\nnenhum\n\nrascunho: []"))
        self.conversa("estado", assunto={"ligacao": ALFA_BETA})
        self.assertEqual(self.explicar(token), (False, f"assunto:\n{self.explicar(token, ligacao=ALFA_BETA)[1]}\n\nrascunho: []"))
        self.conversa("estado", BRUNO, assunto={"host": "102"})  # a seleção de outra pessoa não é a dela
        self.assertTrue(self.explicar(token)[1].startswith(f"assunto:\nLigação {ALFA_BETA}: "))

    def test_o_endereco_visto_da_maquina_da_pessoa_vem_de_mcp_url(self):
        self.assertNotIn("url", self.conversa("abrir_mcp")["mcp"])  # sem ele, o PHP põe o endereço que o módulo conhece
        for valor in ("https://mapa.exemplo", "https://mapa.exemplo/", "https://mapa.exemplo/mcp"):
            self.subir(MCP_URL=valor)
            self.assertEqual(self.conversa("abrir_mcp")["mcp"]["url"], "https://mapa.exemplo/mcp")
        with self.assertRaisesRegex(config.ErroConfig, "MCP_URL"):
            self.subir(MCP_URL="mapa.exemplo")

    def test_origin_presente_e_403_nenhum_navegador_fala_com_esta_rota(self):
        token = self.abrir()
        chamada = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "propor_correcao", "arguments": {"ligacao": RADIO}}}
        for origem in ("http://127.0.0.1:8085", "null", ""):
            status, corpo, _ = self.http("/mcp", chamada, token, Origin=origem)
            self.assertEqual((status, corpo), (403, {"erro": "proibido", "detalhe": "esta rota não atende navegador"}), origem)
        self.assertEqual(self.http("/mcp", chamada, None, Origin="http://zabbix.invalid")[0], 403)
        self.assertEqual(self.conversa("estado")["rascunho"], [])  # nada foi executado

    def test_get_e_delete_sao_405_e_fora_do_mcp_nada_muda(self):
        token = self.abrir()
        for metodo in ("GET", "DELETE"):
            for quem in (None, token, TOKEN):
                for rota in ("/mcp", "/mcp?sessao=1"):
                    status, corpo, cabecalhos = self.http(rota, None, quem, metodo)
                    self.assertEqual((status, corpo, cabecalhos["Allow"]),
                                     (405, {"erro": "metodo_nao_permitido", "detalhe": "esta rota só atende POST"}, "POST"), (metodo, quem))
        # O DELETE só ganhou resposta no `/mcp`: nas outras rotas continua sendo rota que não existe.
        for rota in ("/api/v1/mapas", "/saude", "/mcp/", "/mcpx"):
            self.assertEqual((self.http(rota, None, None, "DELETE")[0], self.http(rota, None, TOKEN, "DELETE")[0]), (401, 404), rota)
        for metodo in ("PUT", "PATCH", "OPTIONS"):
            self.assertEqual((self.http("/mcp", b"{}", None, metodo)[0], self.http("/mcp", b"{}", TOKEN, metodo)[0]), (401, 404), metodo)
        self.assertEqual((self.http("/mcp/", b"{}", token)[0], self.http("/mcp?x=1", b"{}", token)[0]), (401, 401))  # POST fora do caminho exato

    def test_corpo_de_ate_64_kib_um_objeto_json_rpc(self):
        token = self.abrir()
        ping = {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"enchimento": ""}}
        sobra = 64 * 1024 - len(json.dumps(ping).encode())
        ping["params"]["enchimento"] = "x" * sobra
        self.assertEqual((len(json.dumps(ping).encode()), self.http("/mcp", ping, token)[:2]), (64 * 1024, (200, {"jsonrpc": "2.0", "id": 1, "result": {}})))
        ping["params"]["enchimento"] += "x"
        self.assertEqual(self.http("/mcp", ping, token)[:2], (413, {"erro": "pedido_invalido", "detalhe": "corpo maior que 64 KiB"}))
        nao_e_json = (400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
        for ruim in (b"", b"{isto nao e json", b"\xff\xfe", b"[" * 60000):
            self.assertEqual(self.http("/mcp", ruim, token)[:2], nao_e_json, ruim[:20])
        self.assertEqual(self.http("/mcp", [{"jsonrpc": "2.0", "id": 1, "method": "ping"}], token)[:2],
                         (400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}))  # lote não vale
        # `id` com meio par substituto não tem UTF-8: a resposta sai com o caractere trocado, em vez de a conexão fechar muda.
        self.assertEqual(self.http("/mcp", b'{"jsonrpc": "2.0", "id": "\\ud800", "method": "ping"}', token)[:2],
                         (200, {"jsonrpc": "2.0", "id": "?", "result": {}}))
        self.assertEqual(self.mcp(token, "ping")[0], 200)  # e o agente continua atendendo

    def test_sem_leitura_a_ferramenta_explica_e_falha_do_agente_nao_leva_texto_da_rede(self):
        token = self.abrir()
        chamada = {"name": "explicar_ligacao", "arguments": {"ligacao": ALFA_BETA}}
        resultado, self.coletor.resultado = self.coletor.resultado, None
        self.assertEqual(self.mcp(token, "tools/call", chamada)[1]["result"], {"isError": True, "content": [{
            "type": "text", "text": "O agente ainda não tem uma leitura completa. Tente de novo em instantes."}]})
        self.coletor.resultado = resultado
        self.srv.conversa._con = types.SimpleNamespace(execute=lambda *args: (_ for _ in ()).throw(RuntimeError("cliente-ficticio-01")))
        with self.assertLogs("agente.servidor", level="ERROR") as registro:
            self.assertEqual(self.mcp(token, "tools/call", chamada), (500, {"jsonrpc": "2.0", "id": None, "error": {
                "code": -32603, "message": "Internal error"}}))
        self.assertRegex(registro.output[0], r"mcp falhou \(RuntimeError em \w+\.py:\d+\)$")
        self.assertNotIn("ficticio", registro.output[0])


if __name__ == "__main__":
    unittest.main()
