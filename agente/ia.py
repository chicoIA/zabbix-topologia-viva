# SPDX-License-Identifier: AGPL-3.0-or-later
"""Provedores de IA do investigador (feature 005) e o laço de ferramentas, escrito à mão (D-01).
Dois modos: ferramentas sobre `chat/completions` (D-02, Thinker ou qualquer API compatível com OpenAI) e dossiê
fechado, uma pergunta com resposta em JSON, para as CLIs de assinatura (D-03, D-04). Este arquivo não sabe o que é
host nem ligação: recebe texto pronto, já higienizado por `investigador.py`."""
import http.client
import json
import logging
import os
import signal
import subprocess
import tempfile
import urllib.error
import urllib.request

log = logging.getLogger("agente.ia")

PASSOS = 8  # por caso
CHAMADAS_POR_PASSO = 5  # de ferramenta; as que passarem disso em uma resposta são ignoradas
TEMPO_LIMITE_S = 60  # por chamada HTTP
TEMPO_CLI_S = 120  # a CLI faz o caso inteiro em uma chamada só
# O que a CLI precisa do ambiente para sair da rede da empresa: o proxy e a CA. O resto do ambiente do agente não passa.
DA_REDE = ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy", "NODE_EXTRA_CA_CERTS")
# Sem telemetria nem atualização sozinha (a imagem é só leitura). E poucas tentativas: com as 10 do padrão, o limite do plano e a
# falta de internet estouravam TEMPO_CLI_S, e a pessoa ficava sem saber o motivo (medido na 016 com a 2.1.358).
DO_CLAUDE = {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "CLAUDE_CODE_MAX_RETRIES": "2"}
SEM_SAIDA = 0  # no `status` do ErroIA: o pedido não chegou ao serviço
# RF-03 no codex: o sandbox somente leitura ainda deixa a CLI ler arquivos, então as ferramentas saem pela
# configuração. As chaves são as da referência de configuração do Codex; não foram rodadas com a CLI de verdade
# (pergunta da 005 em BANCADA.md).
CODEX_SEM_FERRAMENTAS = ("features.shell_tool=false", "features.view_image=false", "features.apps=false",
                         "features.multi_agent=false", 'web_search="disabled"')


class ErroIA(Exception):
    """A IA não respondeu. O texto é escrito aqui, sem nada do que o provedor devolveu: pode ir para o log."""
    tokens = 0  # o que o caso já tinha gasto quando falhou (RF-08); quem preenche é `resolver`

    def __init__(self, texto: str = "", status: int | None = None):
        super().__init__(texto)
        self.status = status  # o HTTP com que o serviço recusou, SEM_SAIDA, ou None: não se sabe


class SemFerramentas(ErroIA):
    """O provedor recusou `tools` (premissa do roadmap)."""


def _objeto(texto) -> dict:
    """O objeto JSON de uma resposta em texto, mesmo cercado de prosa ou de crases. Sem objeto, vazio."""
    texto = texto if isinstance(texto, str) else ""
    try:
        dados = json.loads(texto[texto.index("{"):texto.rindex("}") + 1])
    except (ValueError, RecursionError):  # sem objeto, ou JSON fundo demais
        return {}
    return dados if isinstance(dados, dict) else {}


def _estimar(*textos) -> int:
    # ponytail: provedor que não informa o uso entra por estimativa, 4 caracteres por token
    return sum(len(t) for t in textos) // 4


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    """A chave só vai para o endereço configurado: o redirecionamento não é seguido, vira erro HTTP."""

    def redirect_request(self, *args, **kwargs):
        return None


_abrir = urllib.request.build_opener(_SemRedirecionar).open


class Compativel:
    """`POST {IA_URL}/chat/completions`, por urllib."""

    def __init__(self, nome: str, url: str, chave: str = "", modelo: str = ""):
        self.nome, self._url, self._chave, self._modelo = nome, url, chave, modelo
        self.com_ferramentas = True
        self._aceitou = False  # o provedor já respondeu a um pedido com `tools`?

    def conversar(self, mensagens: list, ferramentas=None) -> tuple[dict, int]:
        """Uma chamada → (mensagem do assistente, tokens gastos)."""
        corpo = {"messages": mensagens}
        if self._modelo:
            corpo["model"] = self._modelo
        if ferramentas:
            corpo["tools"] = ferramentas
        cabecalhos = {"Content-Type": "application/json"}
        if self._chave:
            cabecalhos["Authorization"] = f"Bearer {self._chave}"
        enviado = json.dumps(corpo, ensure_ascii=False)
        pedido = urllib.request.Request(self._url, data=enviado.encode(), headers=cabecalhos)
        try:
            with _abrir(pedido, timeout=TEMPO_LIMITE_S) as resposta:
                dados = json.load(resposta)
            mensagem = dados["choices"][0]["message"]
            uso = dados.get("usage") or {}
            # Uso negativo não abate do gasto do dia; uso que não é número derruba a resposta.
            tokens = max(0, int(uso.get("total_tokens")
                                or (uso.get("prompt_tokens") or 0) + (uso.get("completion_tokens") or 0)))
        except urllib.error.HTTPError as e:
            # O corpo do erro só serve para reconhecer a recusa de `tools`; não vai para lugar nenhum. E só vale
            # como recusa enquanto o provedor nunca aceitou ferramentas: depois disso, 400 que fala em "tool"
            # (contexto estourado, por exemplo) é erro comum daquele caso.
            with e:
                recusou = (bool(ferramentas) and not self._aceitou and e.code in (400, 404, 422, 501)
                           and b"tool" in e.read(4000).lower())
            if recusou:
                raise SemFerramentas(f"o provedor recusou as ferramentas (HTTP {e.code})") from None
            raise ErroIA("limite do provedor (HTTP 429)" if e.code == 429 else f"HTTP {e.code}", e.code) from None
        except (OSError, ValueError, LookupError, TypeError, AttributeError, http.client.HTTPException,
                RecursionError, OverflowError):  # conexão cortada, resposta que não é HTTP, JSON fundo, uso absurdo
            raise ErroIA("sem resposta válida") from None
        if not isinstance(mensagem, dict):
            raise ErroIA("sem resposta válida")
        self._aceitou = self._aceitou or bool(ferramentas)
        return mensagem, tokens or _estimar(enviado, json.dumps(mensagem, ensure_ascii=False))

    def perguntar(self, sistema: str, texto: str, esquema: dict) -> tuple[dict, int]:
        """Dossiê fechado pela mesma rota: uma pergunta, resposta em JSON."""
        pedido = (texto + "\n\nResponda só com um objeto JSON neste esquema:\n"
                  + json.dumps(esquema, ensure_ascii=False))
        mensagem, tokens = self.conversar([{"role": "system", "content": sistema},
                                           {"role": "user", "content": pedido}])
        return _objeto(mensagem.get("content")), tokens


def _recusa(dados: dict) -> tuple[str, int | None]:
    """Do JSON com que o `claude` sai em erro → (o que dizer no log, o `status`). Só o número: o texto dele não vai adiante."""
    status = dados.get("api_error_status")
    if type(status) is int:
        return f" (HTTP {status})", status
    return (" (sem chegar ao serviço)", SEM_SAIDA) if dados.get("terminal_reason") == "api_error" else ("", None)


class Cli:
    """Assinatura do Claude ou da OpenAI pela CLI do fornecedor (RF-03): sem ferramentas, uma pergunta por caso.
    O subprocesso recebe ambiente mínimo, e do erro dele só o código de saída vai adiante."""

    com_ferramentas = False

    def __init__(self, nome: str, token: str, modelo: str, pasta: str, executavel: str = ""):
        self.nome, self._modelo, self._pasta, self._executavel = nome, modelo, pasta, executavel or nome
        # Pasta gravável que não é a do agente: lá a CLI guarda o que precisar e não acha projeto para ler.
        self._ambiente = {"PATH": os.environ.get("PATH", os.defpath), "HOME": pasta, "TMPDIR": pasta,
                          **{nome_: os.environ[nome_] for nome_ in DA_REDE if os.environ.get(nome_)},
                          **(DO_CLAUDE if nome == "claude" else {})}
        if nome == "codex":
            self._ambiente["CODEX_HOME"] = pasta
        if token:
            self._ambiente["CLAUDE_CODE_OAUTH_TOKEN" if nome == "claude" else "CODEX_API_KEY"] = token

    def _rodar(self, comando: list, entrada: str) -> str:
        try:
            # Sessão própria: no tempo limite morre o grupo inteiro, e não só o lançador, que sobe a CLI de verdade
            # como filho. A saída de erro pode trazer o token ou o material do caso: nem é lida.
            with subprocess.Popen(comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  encoding="utf-8", errors="replace", env=self._ambiente, cwd=self._pasta,
                                  start_new_session=True) as processo:
                try:
                    saida, _ = processo.communicate(entrada, timeout=TEMPO_CLI_S)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(processo.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    raise ErroIA(f"{self.nome} não respondeu em {TEMPO_CLI_S} s") from None
        except FileNotFoundError:
            raise ErroIA(f"executável {self.nome} não encontrado (monte a imagem do alvo cli ou voz-cli)") from None
        except OSError:
            raise ErroIA(f"não consegui executar {self.nome}") from None
        if processo.returncode != 0:
            motivo, status = _recusa(_objeto(saida))
            raise ErroIA(f"{self.nome} saiu com código {processo.returncode}{motivo}", status)
        return saida

    def perguntar(self, sistema: str, texto: str, esquema: dict) -> tuple[dict, int]:
        modelo = ["--model", self._modelo] if self._modelo else []
        try:
            os.makedirs(self._pasta, exist_ok=True)
            if self.nome == "claude":  # D-03. A pergunta vai pela entrada padrão: não aparece na lista de processos
                saida = self._rodar(
                    [self._executavel, "-p", "--output-format", "json", "--json-schema", json.dumps(esquema),
                     "--tools", "", "--strict-mcp-config", "--no-session-persistence", "--system-prompt", sistema,
                     *modelo], texto)
                dados = json.loads(saida)
                if not isinstance(dados, dict) or dados.get("is_error"):
                    motivo, status = _recusa(dados if isinstance(dados, dict) else {})
                    raise ErroIA(f"claude devolveu erro{motivo}", status)
                objeto = dados.get("structured_output")
                uso = dados.get("usage") or {}
                tokens = sum(int(uso.get(campo) or 0) for campo in (
                    "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                return (objeto if isinstance(objeto, dict) else _objeto(dados.get("result")),
                        tokens or _estimar(sistema, texto, saida))
            # D-04: codex exec com esquema de saída, sandbox somente leitura, ferramentas desligadas e sem guardar a
            # sessão em disco (opções do `exec` conferidas no codex-cli 0.180.0). Não informa o uso.
            with tempfile.TemporaryDirectory(dir=self._pasta) as pasta:
                arquivo_esquema, arquivo_resposta = os.path.join(pasta, "esquema.json"), os.path.join(pasta, "r.json")
                with open(arquivo_esquema, "w", encoding="utf-8") as f:
                    json.dump(esquema, f)
                self._rodar([self._executavel, "exec", "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral",
                             *(parte for chave in CODEX_SEM_FERRAMENTAS for parte in ("-c", chave)),
                             "--output-schema", arquivo_esquema,
                             "--output-last-message", arquivo_resposta, *modelo, "-"], sistema + "\n\n" + texto)
                with open(arquivo_resposta, encoding="utf-8") as f:
                    resposta = f.read()
            return _objeto(resposta), _estimar(sistema, texto, resposta)
        except (OSError, ValueError, TypeError, AttributeError, RecursionError, OverflowError):
            raise ErroIA(f"{self.nome} não devolveu resposta válida") from None


def _chamada(chamada, executar) -> tuple[str, bool]:
    funcao = chamada.get("function") if isinstance(chamada, dict) else None
    try:
        argumentos = json.loads(funcao.get("arguments") or "{}")
    except (AttributeError, TypeError, ValueError, RecursionError):  # o último: JSON fundo demais
        argumentos = None
    if not isinstance(argumentos, dict):
        return "argumentos inválidos: mande um objeto JSON", False
    return executar(funcao.get("name"), argumentos)


def resolver(provedor, sistema: str, texto: str, ferramentas: list, executar, esquema: dict,
             passos: int = PASSOS, orcamento: int | None = None) -> tuple[dict | None, int]:
    """Um caso, do começo ao fim → (resposta, tokens). Com ferramentas, a IA navega e registra as propostas por
    `executar(nome, argumentos) → (texto, fim?)`, e a resposta é None. Sem ferramentas (CLI, ou provedor que as
    recusou), a resposta é o objeto do `esquema`. RF-08: o caso para em `passos`, ou quando gasta `orcamento`
    tokens. Se a IA falhar no meio, o ErroIA leva em `tokens` o que já foi gasto."""
    tokens = 0
    try:
        if provedor.com_ferramentas:
            mensagens = [{"role": "system", "content": sistema}, {"role": "user", "content": texto}]
            try:
                for _ in range(passos):
                    mensagem, gasto = provedor.conversar(mensagens, ferramentas)
                    tokens += gasto
                    chamadas = mensagem.get("tool_calls")
                    if not isinstance(chamadas, list) or not chamadas:
                        # Respondeu em texto: fim do caso. Se o texto for o objeto do esquema, vale como resposta.
                        return _objeto(mensagem.get("content")) or None, tokens
                    chamadas = chamadas[:CHAMADAS_POR_PASSO]  # o excesso nem volta na conversa
                    mensagens.append({"role": "assistant", "content": mensagem.get("content"), "tool_calls": chamadas})
                    fim = False
                    for chamada in chamadas:
                        saida, acabou = _chamada(chamada, executar)
                        fim = fim or acabou
                        mensagens.append({"role": "tool", "content": saida,
                                          "tool_call_id": chamada.get("id") if isinstance(chamada, dict) else None})
                    if fim:
                        return None, tokens
                    if orcamento is not None and tokens >= orcamento:
                        log.info("caso parou no limite de tokens")  # o que já foi proposto continua valendo
                        return None, tokens
                log.info("caso parou no limite de %d passos", passos)  # idem
                return None, tokens
            except SemFerramentas as e:
                provedor.com_ferramentas = False  # daqui em diante, dossiê fechado
                log.warning("%s: %s; sigo em dossiê fechado", provedor.nome, e)
        resposta, gasto = provedor.perguntar(sistema, texto, esquema)
        return resposta, tokens + gasto
    except ErroIA as e:
        e.tokens = tokens
        raise


def criar(cfg):
    """RF-01: o provedor pedido em IA_PROVEDOR, ou None. Sem endereço ou sem token, avisa e o agente segue sem IA."""
    nome, pasta = cfg.ia_provedor, os.path.join(cfg.dados_dir, "cli")
    if nome == "thinker" and cfg.ia_url:
        return Compativel(nome, cfg.ia_url, cfg.ia_chave, cfg.ia_modelo)
    if nome == "claude" and cfg.claude_token:
        return Cli(nome, cfg.claude_token, cfg.ia_modelo, pasta)
    if nome == "codex" and (cfg.ia_chave or os.path.exists(os.path.join(pasta, "auth.json"))):
        return Cli(nome, cfg.ia_chave, cfg.ia_modelo, pasta)
    if nome != "nenhum":
        falta = {"thinker": "IA_URL", "claude": "CLAUDE_CODE_OAUTH_TOKEN",
                 "codex": "IA_CHAVE ou o auth.json do codex em DADOS_DIR/cli"}[nome]
        log.warning("IA_PROVEDOR=%s sem %s: o agente segue sem IA", nome, falta)
    return None
