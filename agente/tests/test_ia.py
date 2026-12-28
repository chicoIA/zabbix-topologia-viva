# SPDX-License-Identifier: AGPL-3.0-or-later
"""Provedores de IA (feature 005) sem IA de verdade e sem internet: um servidor local faz as vezes da API compatível
com OpenAI, e um script em pasta temporária faz as vezes das CLIs."""
import json
import os
import signal
import socket
import stat
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from agente import config, ia

ESQUEMA = {"type": "object", "properties": {"propostas": {"type": "array"}}, "required": ["propostas"]}
FERRAMENTAS = [{"type": "function", "function": {"name": "ver_host", "parameters": {"type": "object"}}}]


def chamada(nome: str, argumentos, ident: str = "c1") -> dict:
    """Mensagem do assistente pedindo uma ferramenta. `argumentos` em texto vai como veio (para testar JSON ruim)."""
    texto = argumentos if isinstance(argumentos, str) else json.dumps(argumentos, ensure_ascii=False)
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": ident, "type": "function", "function": {"name": nome, "arguments": texto}}]}


def texto(conteudo: str) -> dict:
    return {"role": "assistant", "content": conteudo}


class ApiFalsa:
    """Servidor local no lugar de `chat/completions`. `responder(corpo)` devolve a mensagem do assistente, ou
    (código HTTP, objeto de erro). Guarda cada pedido: corpo cru, corpo lido e cabeçalhos."""

    def __init__(self, caso: unittest.TestCase, responder, tokens: int = 100):
        self.crus, self.corpos, self.cabecalhos = [], [], []
        api = self

        class Manipulador(BaseHTTPRequestHandler):
            def do_POST(self):
                cru = self.rfile.read(int(self.headers["Content-Length"])).decode()
                api.crus.append(cru)
                api.corpos.append(json.loads(cru))
                api.cabecalhos.append(dict(self.headers))
                resposta = responder(api.corpos[-1])
                codigo, objeto = resposta if isinstance(resposta, tuple) else (
                    200, {"choices": [{"message": resposta}], "usage": {"total_tokens": tokens}})
                dados = json.dumps(objeto).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

            def log_message(self, *args):
                pass

        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manipulador)
        self.url = f"http://127.0.0.1:{self._servidor.server_address[1]}/v1/chat/completions"
        threading.Thread(target=self._servidor.serve_forever, args=(0.02,), daemon=True).start()
        caso.addCleanup(self._servidor.server_close)
        caso.addCleanup(self._servidor.shutdown)

    def provedor(self) -> ia.Compativel:
        return ia.Compativel("thinker", self.url, "chave-de-teste", "modelo-de-teste")


def servidor_cru(caso: unittest.TestCase, resposta: bytes) -> tuple[str, list]:
    """Servidor TCP que devolve `resposta` como está e fecha, para o que um servidor HTTP de verdade não faria:
    corpo cortado, texto que não é HTTP, redirecionamento. Devolve o endereço e a lista dos pedidos recebidos."""
    escuta, pedidos = socket.create_server(("127.0.0.1", 0)), []
    caso.addCleanup(escuta.close)

    def servir():
        while True:
            try:
                conexao, _ = escuta.accept()
            except OSError:  # o teste acabou
                return
            with conexao:
                pedido = b""
                while b"\r\n\r\n" not in pedido:
                    pedido += conexao.recv(65536)
                cabecalho, _, corpo = pedido.partition(b"\r\n\r\n")
                tamanho = [linha.split(b":")[1] for linha in cabecalho.split(b"\r\n") if linha.lower().startswith(b"content-length")]
                while tamanho and len(corpo) < int(tamanho[0]):
                    corpo += conexao.recv(65536)
                pedidos.append(cabecalho.decode())
                conexao.sendall(resposta)

    threading.Thread(target=servir, daemon=True).start()
    return f"http://127.0.0.1:{escuta.getsockname()[1]}/v1/chat/completions", pedidos


def em_ordem(*respostas):
    """Responde com cada item, na ordem; o último se repete."""
    fila = list(respostas)
    return lambda corpo: fila.pop(0) if len(fila) > 1 else fila[0]


class Laco(unittest.TestCase):
    def setUp(self):
        self.executadas = []

    def executar(self, nome, argumentos):
        self.executadas.append((nome, argumentos))
        return f"resultado de {nome}", nome == "encerrar"

    def resolver(self, api, provedor=None):
        return ia.resolver(provedor or api.provedor(), "sistema", "caso", FERRAMENTAS, self.executar, ESQUEMA)

    def test_rf02_navega_com_as_ferramentas_ate_encerrar(self):
        api = ApiFalsa(self, em_ordem(chamada("ver_host", {"id": "104"}), chamada("propor_ligacao", {"a": "104"}),
                                      chamada("encerrar", {"motivo": "pronto"})))
        self.assertEqual(self.resolver(api), (None, 300))  # sem resposta em texto; os tokens dos três passos
        self.assertEqual([nome for nome, _ in self.executadas], ["ver_host", "propor_ligacao", "encerrar"])
        self.assertEqual(self.executadas[0][1], {"id": "104"})
        primeiro, segundo = api.corpos[0], api.corpos[1]
        self.assertEqual((primeiro["model"], primeiro["tools"]), ("modelo-de-teste", FERRAMENTAS))
        self.assertEqual([m["role"] for m in primeiro["messages"]], ["system", "user"])
        self.assertEqual(api.cabecalhos[0]["Authorization"], "Bearer chave-de-teste")
        # o resultado da ferramenta volta na conversa, ligado à chamada
        self.assertEqual(segundo["messages"][-1], {"role": "tool", "content": "resultado de ver_host", "tool_call_id": "c1"})

    def test_rf02_ferramenta_invalida_volta_como_texto_e_o_caso_segue(self):
        api = ApiFalsa(self, em_ordem(chamada("ver_host", "{isto não é json"), chamada("ver_host", "[1, 2]"),
                                      {"role": "assistant", "tool_calls": [{"id": "c9"}]},
                                      chamada("encerrar", {})))
        self.assertEqual(self.resolver(api)[0], None)
        self.assertEqual([nome for nome, _ in self.executadas], ["encerrar"])  # as três ruins nem chegam a executar
        for corpo in api.corpos[1:]:
            self.assertIn("argumentos inválidos", corpo["messages"][-1]["content"])

    def test_rf08_para_no_limite_de_passos(self):
        api = ApiFalsa(self, em_ordem(chamada("ver_host", {"id": "104"})))
        with self.assertLogs("agente.ia", level="INFO") as registro:
            self.assertEqual(self.resolver(api), (None, 100 * ia.PASSOS))
        self.assertEqual(len(api.corpos), ia.PASSOS)
        self.assertIn("limite de 8 passos", registro.output[0])

    def test_rf08_no_maximo_cinco_chamadas_de_ferramenta_por_passo(self):
        muitas = {"role": "assistant", "content": None, "tool_calls": [
            {"id": f"c{n}", "type": "function", "function": {"name": "ver_host", "arguments": "{}"}} for n in range(300)]}
        api = ApiFalsa(self, em_ordem(muitas, chamada("encerrar", {})))
        self.resolver(api)
        self.assertEqual([nome for nome, _ in self.executadas], ["ver_host"] * ia.CHAMADAS_POR_PASSO + ["encerrar"])
        volta = api.corpos[1]["messages"]  # o excesso nem volta na conversa
        self.assertEqual([len(m.get("tool_calls") or ()) for m in volta], [0, 0, ia.CHAMADAS_POR_PASSO] + [0] * ia.CHAMADAS_POR_PASSO)
        self.assertEqual([m["role"] for m in volta[3:]], ["tool"] * ia.CHAMADAS_POR_PASSO)

    def test_rf08_o_caso_para_ao_gastar_o_orcamento_de_tokens(self):
        api = ApiFalsa(self, em_ordem(chamada("ver_host", {"id": "104"})))
        with self.assertLogs("agente.ia", level="INFO") as registro:
            resposta = ia.resolver(api.provedor(), "sistema", "caso", FERRAMENTAS, self.executar, ESQUEMA, orcamento=250)
        self.assertEqual((resposta, len(api.corpos)), ((None, 300), 3))
        self.assertIn("limite de tokens", registro.output[0])

    def test_rf08_erro_no_meio_do_caso_leva_os_tokens_ja_gastos(self):
        passo = chamada("ver_host", {"id": "104"})
        with self.assertRaises(ia.ErroIA) as erro:
            self.resolver(ApiFalsa(self, em_ordem(passo, passo, (429, {"error": "x"}))))
        self.assertEqual(erro.exception.tokens, 200)
        with self.assertRaises(ia.ErroIA) as erro:  # falhou na primeira chamada: nada gasto
            self.resolver(ApiFalsa(self, em_ordem((429, {"error": "x"}))))
        self.assertEqual(erro.exception.tokens, 0)

    def test_rf08_429_vira_erro_sem_o_corpo_da_resposta(self):
        api = ApiFalsa(self, em_ordem((429, {"error": {"message": "cota de fulano-ficticio esgotada"}})))
        with self.assertRaises(ia.ErroIA) as erro:
            self.resolver(api)
        self.assertIn("429", str(erro.exception))
        self.assertNotIn("fulano", str(erro.exception))
        self.assertTrue(api.provedor().com_ferramentas)  # 429 não é recusa de ferramentas

    def test_premissa_tools_recusado_cai_no_dossie_fechado_e_fica_nele(self):
        def responder(corpo):
            if "tools" in corpo:
                return 400, {"error": {"message": "this model does not support tools"}}
            return texto('Segue:\n```json\n{"propostas": [{"a": "104"}]}\n```')

        api = ApiFalsa(self, responder)
        provedor = api.provedor()
        with self.assertLogs("agente.ia", level="WARNING"):
            self.assertEqual(self.resolver(api, provedor), ({"propostas": [{"a": "104"}]}, 100))
        self.assertFalse(provedor.com_ferramentas)
        self.assertEqual(["tools" in corpo for corpo in api.corpos], [True, False])
        self.assertIn(json.dumps(ESQUEMA), api.corpos[1]["messages"][1]["content"])  # o esquema vai na pergunta
        self.resolver(api, provedor)
        self.assertEqual(len(api.corpos), 3)  # o caso seguinte já vai direto, sem tentar ferramentas
        self.assertEqual(self.executadas, [])

    def test_premissa_erro_400_que_fala_em_tool_depois_de_aceitar_ferramentas_e_erro_comum(self):
        contexto = (400, {"error": {"message": "context_length_exceeded: reduce the length of the messages or tools"}})
        api = ApiFalsa(self, em_ordem(chamada("ver_host", {"id": "104"}), contexto))
        provedor = api.provedor()
        for chamadas in (2, 3):  # no meio de um caso e na primeira chamada do caso seguinte
            with self.assertRaises(ia.ErroIA) as erro:
                self.resolver(api, provedor)
            self.assertEqual(str(erro.exception), "HTTP 400")
            self.assertTrue(provedor.com_ferramentas)
            self.assertEqual(["tools" in corpo for corpo in api.corpos], [True] * chamadas)  # nem tentou o dossiê fechado

    def test_resposta_em_texto_encerra_e_objeto_solto_vale_como_resposta(self):
        self.assertEqual(self.resolver(ApiFalsa(self, em_ordem(texto("não achei nada")))), (None, 100))
        self.assertEqual(self.resolver(ApiFalsa(self, em_ordem(texto('{"propostas": []}')))), ({"propostas": []}, 100))

    def test_cenario_ia_fora_do_ar_e_resposta_torta_viram_erro_ia(self):
        fora = ia.Compativel("thinker", "http://127.0.0.1:1/v1/chat/completions")  # porta fechada
        with self.assertRaises(ia.ErroIA):
            ia.resolver(fora, "sistema", "caso", FERRAMENTAS, self.executar, ESQUEMA)
        for torta in ((200, {"choices": []}), (200, ["lista"]), (500, {"error": "x"})):
            with self.assertRaises(ia.ErroIA):
                self.resolver(ApiFalsa(self, em_ordem(torta)))

    def test_cenario_ia_fora_do_ar_resposta_cortada_ou_que_nao_e_http_vira_erro_ia(self):
        cortada = b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 5000\r\n\r\n{"choices": ['
        for resposta in (cortada, b"lixo que nao e http\r\n\r\n"):
            url, _ = servidor_cru(self, resposta)
            with self.assertRaises(ia.ErroIA):
                ia.Compativel("thinker", url).conversar([{"role": "user", "content": "x"}])

    def test_json_fundo_demais_nos_argumentos_volta_como_texto_e_o_caso_segue(self):
        api = ApiFalsa(self, em_ordem(chamada("ver_host", "[" * 100000 + "]" * 100000), chamada("encerrar", {})))
        self.assertEqual(self.resolver(api)[0], None)
        self.assertEqual([nome for nome, _ in self.executadas], ["encerrar"])
        self.assertIn("argumentos inválidos", api.corpos[1]["messages"][-1]["content"])
        fundo = ApiFalsa(self, em_ordem(texto('{"propostas": ' + "[" * 100000 + "]" * 100000 + "}")))
        self.assertEqual(self.resolver(fundo)[0], None)  # resposta em texto que não dá para ler: sem resposta

    def test_a_chave_nao_segue_redirecionamento(self):
        outro, recebidos = servidor_cru(self, b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
        desvio, _ = servidor_cru(self, b"HTTP/1.1 302 Found\r\nLocation: " + outro.replace("127.0.0.1", "localhost").encode()
                                 + b"\r\nContent-Length: 0\r\n\r\n")
        with self.assertRaises(ia.ErroIA) as erro:
            ia.Compativel("thinker", desvio, "chave-de-teste").conversar([{"role": "user", "content": "x"}])
        self.assertEqual(str(erro.exception), "HTTP 302")
        self.assertEqual(recebidos, [])  # ninguém bateu no outro endereço, com chave ou sem

    def test_sem_uso_informado_os_tokens_sao_estimados(self):
        api = ApiFalsa(self, em_ordem(texto("x" * 400)), tokens=0)
        self.assertGreater(self.resolver(api)[1], 100)  # 4 caracteres por token

    def test_uso_negativo_nao_abate_do_gasto_e_uso_absurdo_vira_erro_ia(self):
        self.assertGreater(self.resolver(ApiFalsa(self, em_ordem(texto("x" * 400)), tokens=-500000))[1], 100)  # estimado
        with self.assertRaises(ia.ErroIA):
            self.resolver(ApiFalsa(self, em_ordem(texto("x")), tokens=float("inf")))


# Faz as vezes do `claude` e do `codex`: anota como foi chamado e responde o que o teste deixou em resposta.json.
_CLI_FALSA = """#!{python}
import json, os, sys
pasta = os.path.dirname(os.path.abspath(__file__))
json.dump({{"argv": sys.argv[1:], "entrada": sys.stdin.read(), "ambiente": dict(os.environ), "pasta": os.getcwd()}},
          open(os.path.join(pasta, "chamada.json"), "w"))
resposta = json.load(open(os.path.join(pasta, "resposta.json")))
if resposta.get("erro"):
    sys.stderr.write(resposta["erro"])
    sys.stdout.write(resposta.get("saida", ""))
    sys.exit(3)
if "--output-last-message" in sys.argv:
    open(sys.argv[sys.argv.index("--output-last-message") + 1], "w").write(resposta["saida"])
else:
    sys.stdout.write(resposta["saida"])
"""


class CliFalsa:
    def __init__(self, caso: unittest.TestCase, nome: str):
        pasta = tempfile.TemporaryDirectory()
        caso.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.executavel = self.pasta / nome
        self.executavel.write_text(_CLI_FALSA.format(python=sys.executable), encoding="utf-8")
        self.executavel.chmod(self.executavel.stat().st_mode | stat.S_IXUSR)
        self.trabalho = str(self.pasta / "dados" / "cli")  # o provedor cria
        self.provedor = ia.Cli(nome, "token-de-assinatura", "modelo-de-teste", self.trabalho, str(self.executavel))

    def responder(self, **resposta):
        (self.pasta / "resposta.json").write_text(json.dumps(resposta), encoding="utf-8")

    def chamada(self) -> dict:
        return json.loads((self.pasta / "chamada.json").read_text(encoding="utf-8"))


class Clis(unittest.TestCase):
    def test_d03_claude_dossie_fechado_com_esquema_e_sem_ferramentas(self):
        cli = CliFalsa(self, "claude")
        cli.responder(saida=json.dumps({"type": "result", "is_error": False, "result": "",
                                        "structured_output": {"propostas": []},
                                        "usage": {"input_tokens": 900, "output_tokens": 50, "cache_read_input_tokens": 50}}))
        with mock.patch.dict("os.environ", {"ZABBIX_TOKEN": "segredo-do-zabbix", "AGENTE_TOKEN": "segredo-do-agente"}):
            for nome in ia.DA_REDE:
                os.environ.pop(nome, None)
            self.assertEqual(cli.provedor.perguntar("sistema", "o dossiê", ESQUEMA), ({"propostas": []}, 1000))
        feita = cli.chamada()
        argv = feita["argv"]
        for opcao in ("-p", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(opcao, argv)
        self.assertEqual(argv[argv.index("--output-format") + 1], "json")
        self.assertEqual(json.loads(argv[argv.index("--json-schema") + 1]), ESQUEMA)
        self.assertEqual(argv[argv.index("--tools") + 1], "")  # nenhuma ferramenta: sem disco e sem rede
        self.assertEqual(argv[argv.index("--system-prompt") + 1], "sistema")
        self.assertEqual(argv[argv.index("--model") + 1], "modelo-de-teste")
        self.assertEqual(feita["entrada"], "o dossiê")  # a pergunta vai pela entrada padrão
        self.assertNotIn("o dossiê", argv)
        # Ambiente mínimo: caminho, pasta de trabalho, o token e o que cala a telemetria. Nada do Zabbix nem do agente.
        proprias = {"__CF_USER_TEXT_ENCODING", "LC_CTYPE"}  # postas pelo sistema e pelo Python no processo filho
        self.assertEqual(set(feita["ambiente"]) - proprias, {"PATH", "HOME", "TMPDIR", "CLAUDE_CODE_OAUTH_TOKEN", *ia.DO_CLAUDE})
        self.assertEqual(feita["ambiente"]["CLAUDE_CODE_OAUTH_TOKEN"], "token-de-assinatura")
        self.assertEqual(os.path.realpath(feita["pasta"]), os.path.realpath(cli.trabalho))  # fora da pasta do agente

    def test_claude_sem_structured_output_le_o_texto_e_erro_declarado_vira_erro_ia(self):
        cli = CliFalsa(self, "claude")
        cli.responder(saida=json.dumps({"is_error": False, "result": 'Aqui: {"propostas": [1]}'}))
        self.assertEqual(cli.provedor.perguntar("s", "t", ESQUEMA)[0], {"propostas": [1]})
        for saida in (json.dumps({"is_error": True, "result": "Invalid API key"}), "isto não é json"):
            cli.responder(saida=saida)
            with self.assertRaises(ia.ErroIA):
                cli.provedor.perguntar("s", "t", ESQUEMA)

    def test_erro_da_cli_nao_vai_inteiro_para_o_log(self):
        cli = CliFalsa(self, "claude")
        cli.responder(erro="OAuth token token-de-assinatura rejected for cliente-ficticio-01")
        with self.assertRaises(ia.ErroIA) as erro:
            cli.provedor.perguntar("s", "t", ESQUEMA)
        self.assertEqual(str(erro.exception), "claude saiu com código 3")

    def test_016_o_proxy_e_a_ca_da_empresa_chegam_a_cli(self):
        with mock.patch.dict("os.environ", {"HTTPS_PROXY": "http://proxy.exemplo:3128", "NODE_EXTRA_CA_CERTS": "/dados/ca.pem", "NO_PROXY": ""}):
            cli = CliFalsa(self, "claude")
        cli.responder(saida=json.dumps({"result": "{}"}))
        cli.provedor.perguntar("s", "t", ESQUEMA)
        ambiente = cli.chamada()["ambiente"]
        self.assertEqual((ambiente["HTTPS_PROXY"], ambiente["NODE_EXTRA_CA_CERTS"], "NO_PROXY" in ambiente),
                         ("http://proxy.exemplo:3128", "/dados/ca.pem", False))

    def test_016_o_erro_leva_o_motivo_e_nao_o_texto_da_cli(self):
        """As saídas são as da CLI 2.1.358: ela sai com código 1 e diz o HTTP no JSON."""
        cli = CliFalsa(self, "claude")
        for saida, status, texto_ in (({"api_error_status": 401}, 401, " (HTTP 401)"), ({"api_error_status": None}, ia.SEM_SAIDA, " (sem chegar ao serviço)"),
                                      ({"api_error_status": None, "terminal_reason": "max_turns"}, None, "")):
            cli.responder(erro="x", saida=json.dumps({"is_error": True, "terminal_reason": "api_error", "result": "token-de-assinatura", **saida}))
            with self.assertRaises(ia.ErroIA) as erro:
                cli.provedor.perguntar("s", "t", ESQUEMA)
            self.assertEqual((erro.exception.status, str(erro.exception)), (status, "claude saiu com código 3" + texto_))

    def test_executavel_ausente_e_erro_ia_que_aponta_a_imagem_cli(self):
        with tempfile.TemporaryDirectory() as pasta:
            ausente = ia.Cli("claude", "t", "", pasta, os.path.join(pasta, "nao-existe"))
            with self.assertRaises(ia.ErroIA) as erro:
                ausente.perguntar("s", "t", ESQUEMA)
        self.assertIn("-cli", str(erro.exception))

    def test_tempo_limite_mata_tambem_o_que_o_lancador_subiu(self):
        with tempfile.TemporaryDirectory() as raiz:
            lancador = Path(raiz, "codex")  # como o lançador do pacote npm: sobe a CLI de verdade como filho e espera
            lancador.write_text(f"#!/bin/sh\nsh -c 'echo $$ > {raiz}/filho.pid; exec sleep 30' &\nwait\n", encoding="utf-8")
            lancador.chmod(0o755)
            provedor = ia.Cli("codex", "token-de-assinatura", "", os.path.join(raiz, "cli"), str(lancador))
            with mock.patch.object(ia, "TEMPO_CLI_S", 1), self.assertRaises(ia.ErroIA) as erro:
                provedor.perguntar("s", "t", ESQUEMA)
            self.assertEqual(str(erro.exception), "codex não respondeu em 1 s")
            filho = int(Path(raiz, "filho.pid").read_text(encoding="utf-8"))
            prazo = time.monotonic() + 3
            while time.monotonic() < prazo:
                try:
                    os.kill(filho, 0)
                except ProcessLookupError:
                    return  # morreu junto, com o token que tinha no ambiente
                time.sleep(0.02)
            os.kill(filho, signal.SIGKILL)
            self.fail("o filho do lançador continuou vivo depois do tempo limite")

    def test_d04_codex_exec_com_esquema_de_saida_e_sandbox_somente_leitura(self):
        cli = CliFalsa(self, "codex")
        cli.responder(saida='{"propostas": []}')
        resposta, tokens = cli.provedor.perguntar("sistema", "o dossiê", ESQUEMA)
        self.assertEqual(resposta, {"propostas": []})
        self.assertGreater(tokens, 0)  # o codex não informa o uso: estimativa
        feita = cli.chamada()
        argv = feita["argv"]
        self.assertEqual(argv[:3], ["exec", "--sandbox", "read-only"])
        self.assertEqual(argv[-1], "-")
        self.assertEqual(feita["entrada"], "sistema\n\no dossiê")
        for opcao in ("--skip-git-repo-check", "--ephemeral", "--output-schema", "--output-last-message"):
            self.assertIn(opcao, argv)
        # RF-03: somente leitura ainda lê arquivo; comando, imagem, conector, subagente e busca saem pela configuração.
        desligadas = [argv[n + 1] for n, opcao in enumerate(argv) if opcao == "-c"]
        self.assertEqual(desligadas, ["features.shell_tool=false", "features.view_image=false", "features.apps=false",
                                      "features.multi_agent=false", 'web_search="disabled"'])
        self.assertEqual(feita["ambiente"]["CODEX_API_KEY"], "token-de-assinatura")
        self.assertEqual(feita["ambiente"]["CODEX_HOME"], cli.trabalho)
        self.assertEqual(os.listdir(cli.trabalho), [])  # esquema e resposta saem da pasta ao fim


class Criar(unittest.TestCase):
    BASE = {"ZABBIX_AMOSTRA": "x.json", "AGENTE_TOKEN": "t" * 24, "DADOS_DIR": "/nao-existe"}

    def cfg(self, **env):
        return config.carregar({**self.BASE, **env})

    def test_rf01_trocar_de_provedor_e_so_configuracao(self):
        thinker = ia.criar(self.cfg(IA_URL="https://thinker.invalid/v1/", IA_CHAVE="k", IA_MODELO="m"))
        self.assertEqual((type(thinker), thinker.nome, thinker._url, thinker.com_ferramentas),
                         (ia.Compativel, "thinker", "https://thinker.invalid/v1/chat/completions", True))
        claude = ia.criar(self.cfg(IA_PROVEDOR="claude", CLAUDE_CODE_OAUTH_TOKEN="tok"))
        self.assertEqual((type(claude), claude.nome, claude.com_ferramentas), (ia.Cli, "claude", False))
        self.assertEqual(ia.criar(self.cfg(IA_PROVEDOR="codex", IA_CHAVE="k")).nome, "codex")
        self.assertIsNone(ia.criar(self.cfg(IA_PROVEDOR="nenhum", IA_URL="https://thinker.invalid/v1")))

    def test_sem_url_ou_token_o_provedor_vira_nenhum_com_aviso(self):
        for env, falta in (({}, "IA_URL"), ({"IA_PROVEDOR": "claude"}, "CLAUDE_CODE_OAUTH_TOKEN"),
                           ({"IA_PROVEDOR": "codex"}, "IA_CHAVE")):
            with self.assertLogs("agente.ia", level="WARNING") as registro:
                self.assertIsNone(ia.criar(self.cfg(**env)))
            self.assertIn(falta, registro.output[0])
        with self.assertNoLogs("agente.ia", level="WARNING"):  # pedir `nenhum` não é motivo de aviso
            self.assertIsNone(ia.criar(self.cfg(IA_PROVEDOR="nenhum")))

    def test_t002_variaveis_ia_padroes_e_valores_recusados(self):
        cfg = self.cfg()
        self.assertEqual((cfg.ia_provedor, cfg.ia_url, cfg.ia_casos_ciclo, cfg.ia_tokens_dia), ("thinker", "", 40, 300000))
        self.assertEqual(self.cfg(IA_URL="http://thinker.invalid/v1/chat/completions").ia_url,
                         "http://thinker.invalid/v1/chat/completions")
        for env in ({"IA_PROVEDOR": "gpt"}, {"IA_URL": "thinker.invalid"}, {"IA_CASOS_CICLO": "muitos"}):
            with self.assertRaises(config.ErroConfig):
                self.cfg(**env)


if __name__ == "__main__":
    unittest.main()
