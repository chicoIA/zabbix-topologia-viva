# SPDX-License-Identifier: AGPL-3.0-or-later
"""Conversa no mapa (feature 009): a sessão de cada usuário (conversa e rascunho, na memória), as ações, o
confirmar e o laço com a IA. O contrato é `_reversa_forward/009-conversa-no-mapa/roadmap.md`, seções 5.1 e 5.2.

As ações chegam por três portas (botão, IA do painel e o agente da pessoa, por MCP) e passam todas pelo despachante
de `mcp.py` (D-04). Propor, definir um tipo, associar item e desfazer só escrevem no rascunho de quem pediu (RD-32). O mapa de todos só muda em
`confirmar`, que nenhuma IA alcança, e cada item confirmado é uma correção do diário (RD-31). O que o item promete é
conferido com o funil de verdade, em ensaio, ao propor e ao confirmar: a conversa pergunta, em vez de prever. Tudo o
que o usuário vê, também o ensaio, sai da `mesa.Visao` dele: o que ele não enxerga responde igual ao que não existe (RF-08). O
que vai para uma IA, de dentro ou de fora, é higienizado e marcado como dado (RD-26, RD-27).

Quem corrige (feature 013) é o Super Admin, que enxerga a rede inteira, e as pessoas dos grupos que ele escolheu, que enxergam
parte dela. Do diário, a correção com uma ponta oculta, ou sobre ligação que só um host oculto provava, não existe para elas
(`_da_vista`), e nem a falta dela se diz.

Quem chama `atender`, `executar`, `do_token` e `pelo_cliente` já está com a trava do servidor na mão. A linha de execução da IA
(`_turno`) a pega sozinha, e nunca durante a pergunta."""
import dataclasses
import functools
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from . import banco, correlacao, ia, interfaces, investigador, mcp, provas, tipos, trafego, zabbix
from .mesa import Recusa, Visao, _dono, le_prova
from .provas import Prova

log = logging.getLogger("agente.conversa")

PROMPTS = Path(__file__).parent / "prompts" / "conversa.md"
# pedido.tipo → só quem corrige? A mesma tabela do portão (topology/PortaoConversa.php).
TIPOS = {"estado": False, "dizer": False, "acao": False, "nova": False, "confirmar": True, "descartar": True,
         "correcoes": True, "abrir_mcp": True, "fechar_mcp": True}
MAX_MENSAGENS = 40  # da conversa de cada usuário
MAX_TEXTO = 4000  # caracteres de uma mensagem guardada
MAX_FALA = 3000  # o que cabe em 2 minutos de voz (feature 014)
MAX_NOME = 60
MAX_ITENS = 50  # do rascunho de cada usuário
MAX_LINHAS = 40  # ligações de um host, em uma explicação
MAX_PORTAS = 60  # interfaces de um host, em uma explicação
MAX_ACHADOS = 30  # itens do Zabbix, em uma procura (feature 015)
PARADO_S = 30 * 60  # D-07
HISTORIA = 10  # mensagens que vão para a IA
PASSOS = 6  # do laço com ferramentas, por fala
CHAMADAS = 3  # de quem responde sem ferramentas
PERGUNTAS = 3  # a quem responde sem ferramentas, por fala: as de antes da última são para ler
SO_LEEM = ("explicar_ligacao", "procurar_itens")
TURNOS = 2  # perguntas à IA ao mesmo tempo, no agente inteiro
# ponytail: fração fixa, e a conta de cada um fica na memória (reiniciar o agente a zera; a do dia inteiro, que é a
# que segura o gasto, fica no banco). Vira variável de ambiente se a bancada pedir.
PARTE_COMUM = 10  # quem não é Super Admin gasta na conversa, por dia, até um décimo de IA_TOKENS_DIA
# De qual agente da pessoa é o acesso ao `/mcp` (feature 012): um de cada. A mesma lista do portão e do painel.
AGENTES = ("claude", "codex", "opencode", "gemini", "antigravity", "outro")
MCP_VALE_S = 90 * 86400  # conecta-se uma vez: quem segura o acesso no dia a dia é a página do dono, na linha de baixo
# ponytail: janela fixa. Quem corta é o Zabbix: fora do grupo, ou com a conta desativada, a página da pessoa deixa de consultar como
# quem corrige, e o acesso para.
MCP_SEM_PAINEL_S = 3600  # sem o painel do dono consultar como quem corrige por este tempo, o agente dele não executa nada
FALA = "Fala da pessoa:"  # o que vem depois disto, no material, é o pedido de agora
_LIGACAO = re.compile(r"lig:[0-9a-f]{12}")
_HOSTID = re.compile(r"[0-9]{1,20}")  # e o id de um usuário
_CAMADA = {"fisica": "física"}

# As frases são todas daqui: nada do que veio no pedido volta nelas (RD-27).
# A mesma para a ligação, ou o host, que não existe e para o que este usuário não enxerga (RF-08).
_SUMIU = "Ligação não encontrada no mapa que você enxerga."
_HOST_SUMIU = "Host não encontrado no mapa que você enxerga."
_SO_QUEM_CORRIGE = ("Só quem corrige o mapa propõe, confirma e desfaz correção: o Super Admin e os grupos que ele escolheu. Você pode "
                    "pedir a explicação do que enxerga.")
_SO_HOSTS = ("Aqui só se corrige ligação entre dois hosts. A que tem segmento, proxy ou servidor em uma ponta continua "
             "com a mesa e com a tag.")
_UM_DOS_DOIS = "Informe a ligação ou o host, um dos dois."
_ABRA_O_MAPA = ("O agente do mapa não viu a página da Topologia Viva da pessoa consultar na última hora, ou desde que reiniciou, e é "
                "ela que confirma a permissão no Zabbix. Peça que ela abra a página, com a Conversa aberta, e tente de novo; se ela já "
                "está aberta, espere meio minuto.")
_UM_SO = "Informe a correção, a ligação ou o host, um dos três."
_FALTA_ALVO = "Para tirar ou trocar, informe a ligação. Para criar, informe as duas pontas, a e b."
_MESMO_HOST = "As duas pontas dão no mesmo host."
_CAMADA_FICA = "Na troca, a camada é a da ligação antiga. Para mudar de camada, tire a ligação e crie outra."
_NADA_A_TROCAR = "A ligação já é assim: não há o que trocar."
_NAO_E_PORTA = ("O agente não conhece as interfaces desse host: a porta vai como texto, com forma de nome de interface "
                "física e até 64 caracteres. Sem ela, a porta fica não identificada.")
_FALTA_TIPO = "Falta o tipo, ou ele é da outra lista. De {}: {}."
_SO_VIRTUAL = "L2VPN só se define em ligação de camada virtual, e a desta é física."
_JA_E = "O mapa já mostra esse tipo: não há o que definir."
_SAI_DE_TODAS = ('a ligação deixa de aparecer em "Todas", salvo em queda ou se for a única de um equipamento, e fica no filtro L2VPN e no '
                 "painel de cada ponta")
_VOLTA_A_TODAS = 'a ligação volta a aparecer em "Todas"'
_CHEIO = f"O rascunho já tem {MAX_ITENS} itens. Confirme ou descarte antes de propor mais."
_SEM_CORRECAO = "Não há correção com esse número, para essa ligação ou para esse host que ainda valha: nada a desfazer."
# Para a pessoa e para a IA, nesta ordem (`voz.ia`).
_FALTA = ("Nada muda no mapa até você confirmar.", "Nada muda no mapa até a pessoa confirmar no painel.")
_VAZIO = "O rascunho está vazio."
_MUDOU = "O rascunho mudou depois do que o painel mostrou, e nada foi aplicado. Confira os itens e confirme de novo."
_OUTRO_DESENHO = ("O item {} não foi aplicado{}: o que ele muda no mapa já não é o que o rascunho mostrava. O desenho dele "
                  "foi refeito. Confira e confirme de novo.")
_ESPERE = "A IA ainda está respondendo, e pode mexer no rascunho. Espere a resposta dela e confirme."
_NAO_CUMPRE = ("O mapa não faria o que este item promete: com as provas que a rede tem hoje, a ligação se juntaria a outra "
               "entre esses hosts, mudaria outra de lugar, cairia em um segmento ou continuaria no mapa. Explique o host para "
               "ver as ligações dele, e corrija a que existe.")
_SAIU_DO_MAPA = "A ligação não está mais no mapa."
_HOST_SAIU = "Um dos hosts não está mais no mapa."
_VISTA_MENOR = "O que você enxerga no Zabbix mudou. A conversa e o rascunho recomeçaram."
_EXPIROU = "O rascunho ficou 30 minutos parado e foi descartado."
_SEM_LEITURA = "O agente ainda não tem uma leitura completa. Tente de novo em instantes."
_FORA_DA_LISTA = "Ação desconhecida. As ações são explicar_ligacao, propor_correcao, definir_tipo, procurar_itens, associar_item e desfazer."
_FALTA_PORTA = "Informe o host e a porta."
_FALTA_ITEM = "Informe ao menos um item: entrada, saida, erros_entrada ou erros_saida."
_NAO_E_ITEM = "Esse host não tem esse item numérico no Zabbix. Procure com procurar_itens, ou confira a chave."
_JA_ASSOCIADO = "Esses itens já estão associados a essa porta."
_SEM_ZABBIX = "O Zabbix não respondeu agora. Tente de novo em instantes."
_SEM_IA = "A conversa por texto pede uma IA configurada no agente. Os botões do painel fazem o mesmo sem ela."
_AGENTE_DA_PESSOA = ("O seu agente está conectado ao mapa, mas responde na janela dele, e não aqui. Pergunte lá, com esta página aberta: o "
                     "que ele propuser aparece neste rascunho. Para falar por este painel, falta uma IA no agente do mapa.")
_CLI_SO_SUPER = ("Com a IA que este agente usa, a conversa por texto é só do Super Admin. Os botões do painel seguem com você, e, se você "
                 "corrige o mapa, o agente que você já usa também: Conectar o meu agente.")
_UM_POR_VEZ = "Ainda estou respondendo à fala anterior. Espere a resposta e fale de novo."
_OCUPADA = "A IA está atendendo outras conversas. Tente de novo em instantes, ou use os botões."
_LIMITE = "Os tokens de IA de hoje acabaram. Os botões continuam funcionando."
_IA_FALHOU = "A IA não respondeu agora. Use os botões, ou tente de novo em instantes."
_BOTOES = " Os botões continuam funcionando."
# Por que ela não respondeu, quando se sabe: é o que quem instalou em um servidor longe precisa ler sem abrir o log.
_POR_QUE = {
    401: "A IA recusou o código de acesso: ele venceu, foi trocado ou está errado. Quem cuida do agente do mapa precisa gerar outro." + _BOTOES,
    403: "A conta da IA não pode ser usada agora: o plano acabou, ou a organização não deixa. Fale com quem cuida do agente do mapa." + _BOTOES,
    429: "A conta da IA chegou ao limite de uso. Tente de novo mais tarde." + _BOTOES,
    ia.SEM_SAIDA: "O agente do mapa não conseguiu chegar ao serviço da IA. Quem cuida dele precisa conferir a saída do servidor para a "
                  "internet, direta ou pelo proxy." + _BOTOES,
}
_IA_MUDA = "A IA não disse nada. Tente falar de outro jeito, ou use os botões."
_SEM_PASSOS = "A IA parou no limite de passos. Veja o rascunho e peça de novo o que faltou."


class _Nao(Exception):
    """A ação não pôde ser feita. O texto é a frase que volta a quem pediu, como recusa (`isError`)."""


class _Outro(Exception):
    """Ao confirmar, o item cumpre o que promete, mas o mapa não ficaria como o rascunho desenhou (RD-32)."""


class _Mapa(NamedTuple):
    """O mapa que o ensaio deu, como quem pediu o enxerga."""
    ligacoes: dict  # {id: ligação}
    tipos: dict  # {id do nó ou da ligação: tipo, ou None}


@dataclass
class Sessao:
    """A conversa e o rascunho de um usuário (D-07): na memória, perdidos quando o agente reinicia."""
    nome: str = ""
    mensagens: list = field(default_factory=list)
    rascunho: list = field(default_factory=list)
    n: int = 0  # da última mensagem
    itens: int = 0  # do último item do rascunho
    edicao: int = 0  # sobe a cada item que entra no rascunho, é trocado ou é redesenhado: `confirmar` devolve a que a página viu
    conversa: int = 0  # sobe em `nova`: a resposta de um turno da conversa apagada não entra na seguinte
    pensando: bool = False
    tocada_em: float = 0.0
    revista: int = 0  # versão do diário até onde os itens já foram conferidos (D-10)
    usuario: dict | None = None  # como o portão do PHP o trouxe da última vez: é com ele que o agente da pessoa age (D-26)
    corrige_em: float = 0.0  # a última vez que o portão o trouxe como quem corrige (`pelo_cliente`)
    # O que está selecionado no mapa da pessoa, como a página o mandou da última vez.
    # ponytail: um por pessoa. Com a página em duas janelas, vale a que consultou por último; se pesar, a página passa a
    # dizer qual janela é e quando a seleção mudou.
    assunto: dict | None = None


class _Vez:
    """Um pedido de um usuário sobre a leitura que há agora. A visão dele (RF-08) só é montada se o pedido olhar o
    mapa: a consulta do painel, a cada 3 s, quase nunca olha."""

    def __init__(self, usuario: dict, sessao: Sessao, resultado, leitura):
        self.usuario, self.sessao, self.resultado, self.leitura = usuario, sessao, resultado, leitura
        self.id, self.nome, self.corrige = usuario["id"], usuario["nome"], usuario["corrige"]
        self.hosts = None if usuario["hosts"] is None else frozenset(usuario["hosts"])  # None é o Super Admin, que vê tudo

    @functools.cached_property
    def visao(self) -> Visao:
        # ponytail: a visão de quem não é Super Admin é refeita a cada pedido que olha o mapa. Se pesar, guardar por resultado.
        return Visao(self.resultado, self.hosts)


class _Voz:
    """Como uma ação escreve para quem a chamou. Para a pessoa, o texto da rede vai como a visão dela o tem. Para uma
    IA, cada nome passa por `investigador.higienizar` (RD-26) e o nó leva o id, que é o que ela devolve nos
    argumentos."""

    def __init__(self, visao: Visao, palavras=None):
        self.visao, self.ia = visao, palavras is not None
        self.t = (lambda texto: investigador.higienizar(texto, palavras)) if self.ia else str

    def no(self, no: str) -> str:
        """O id de um nó, como vai para quem ouve."""
        if self.ia and no.startswith("segmento:"):
            # `segmento:<hostid>:<porta>` leva o nome da porta, que é texto do equipamento: para a IA vai higienizado,
            # como a porta (RD-26, RD-27). Cru só o id de host, o único que ela devolve em argumento (D-12).
            dono, _, onde = no[9:].partition(":")
            return f"segmento:{dono}:{self.t(onde)}"
        return no

    def ponta(self, no: str, porta=None, com_id: bool = False) -> str:
        dentro = [self.no(no)] * (self.ia or com_id) + [f"porta {self.t(porta)}"] * bool(porta)
        return self.t(self.visao.nome(no)) + (f" ({', '.join(dentro)})" if dentro else "")


def _chave(texto: str) -> str:
    """Para comparar nome de host: sem diferença de maiúscula, de acento nem de separador. Quem fala não diz o hífen."""
    return " ".join(re.findall(r"[^\W_]+", investigador._sem_acento(texto).casefold()))


def _natural(nome: str) -> list:
    """`ether2` antes de `ether10`."""
    return [int(parte) if parte.isdigit() else parte for parte in re.split(r"(\d+)", nome)]


def _resumo(ligacao: dict) -> str:
    return (f"camada {_CAMADA.get(ligacao['camada'], ligacao['camada'])}, estado {ligacao['estado']}, confiança "
            f"{ligacao['confianca']} ({ligacao['veredito']})" + (", em conflito" if ligacao["conflito"] else ""))


def _pontas(visao: Visao, *ligacoes) -> list:
    """As marcas de um item, (id da ligação ou None, a, b), uma por par de nós. O id só vai se a ligação está no
    mapa, e essa vale mais que a que ainda não está. Quando o que muda é o tipo de um host, as duas pontas são ele."""
    por_par = {}
    for ligacao in ligacoes:
        ident, par = ligacao["id"] if visao.ligacao(ligacao["id"]) else None, (ligacao["a"], ligacao["b"])
        if ident or par not in por_par:
            por_par[par] = (ident, *par)
    return list(por_par.values())


def _do_host(no: str) -> dict:
    """Um host na forma de ligação, com ele nas duas pontas: é como a definição do tipo dele se guarda (RD-36)."""
    return {"id": no, "a": no, "porta_a": None, "b": no, "porta_b": None, "camada": ""}


def _entre(ligacao: dict, voz: _Voz) -> str:
    return f"{voz.ponta(ligacao['a'], ligacao['porta_a'])} e {voz.ponta(ligacao['b'], ligacao['porta_b'])}"


def _tipo_de(alvo: dict, voz: _Voz) -> str:
    return "o tipo " + (f"de {voz.ponta(alvo['a'])}" if alvo["a"] == alvo["b"] else f"da ligação entre {_entre(alvo, voz)}")


def _efeito(visao: Visao, item: dict, voz: _Voz) -> str:
    """O que o item muda nos tipos, para vir depois da frase dele (RD-32). Não vai para o diário, que outros leem: o tipo de antes, e o
    de outra ligação, são como quem pediu os enxerga (RD-35, `segmentos`)."""
    antes, partes = visao.tipos if item["tipos"] else {}, []
    for ident, novo in item["tipos"].items():
        velho = antes.get(ident)
        if item["tipo"] == "definir":
            partes += [f"hoje é {tipos.NOMES[velho]}"] if velho else []
        else:
            partes.append(f"{_tipo_de(visao.ligacao(ident) or _do_host(ident), voz)} passa de {tipos.NOMES.get(velho, 'não informado')} "
                          f"para {tipos.NOMES.get(novo, 'não informado')}")
        partes += [_SAI_DE_TODAS] * (novo == "l2vpn") + [_VOLTA_A_TODAS] * (velho == "l2vpn")
    if item["leva"]:
        partes.append(f"a nova fica com o tipo que uma pessoa definiu, {tipos.NOMES[item['leva']]}")
    return "".join(f"; {parte}" for parte in partes)


def _frase(tipo: str, antiga, nova, voz: _Voz) -> str:
    """A frase de um item do rascunho, sem ponto no fim."""
    if tipo == "tirar":
        return f"Tirar a ligação entre {_entre(antiga, voz)}"
    if tipo == "criar":
        return f"Criar a ligação entre {_entre(nova, voz)}" + (", na camada virtual" if nova["camada"] == "virtual" else "")
    mudou = [lado for lado in ("a", "b") if antiga[f"porta_{lado}"] != nova[f"porta_{lado}"]]
    if (antiga["a"], antiga["b"]) == (nova["a"], nova["b"]) and len(mudou) == 1:
        de, para = (voz.t(porta) if porta else "não identificada"
                    for porta in (antiga[f"porta_{mudou[0]}"], nova[f"porta_{mudou[0]}"]))
        return f"Trocar a porta em {voz.ponta(nova[mudou[0]])}: de {de} para {para}"
    return f"Trocar a ligação entre {_entre(antiga, voz)} por uma entre {_entre(nova, voz)}"


def _de_antes(rejeitada: dict, voz: _Voz) -> str:
    """A recusa quando quem barra o item é uma rejeição de antes do diário (banco anterior à feature 009): não há
    correção a desfazer, e a saída é a decisão nova no mesmo id, que fica no lugar da rejeitada."""
    return ("Uma pessoa já rejeitou uma ligação entre esses hosts, e a decisão ainda vale. Ela é de antes do diário das "
            "correções, e não há o que desfazer: proponha a ligação com as portas da rejeitada, entre "
            f"{voz.ponta(rejeitada['a'], rejeitada['porta_a'])} e {voz.ponta(rejeitada['b'], rejeitada['porta_b'])}.")


def _usuario(usuario) -> dict | None:
    """O `usuario` do contrato, escrito pelo portão do PHP, ou None se não vale. `hosts` é null só com `super`, como
    na mesa, e `super` sempre corrige. O nome é dado: sai em uma linha, sem caractere de controle e com até 60 caracteres."""
    if not isinstance(usuario, dict):
        return None
    autor, nome, e_super, corrige, hosts = (usuario.get(campo) for campo in ("id", "nome", "super", "corrige", "hosts"))
    if (not isinstance(autor, str) or not autor or not isinstance(nome, str) or not isinstance(e_super, bool)
            or not isinstance(corrige, bool) or (e_super and not corrige) or (hosts is None) != e_super
            or not (hosts is None or (isinstance(hosts, list) and all(isinstance(h, str) for h in hosts)))):
        return None
    nome = " ".join("".join(c if c.isprintable() else " " for c in nome).split())[:MAX_NOME].rstrip()
    return {"id": autor, "nome": nome or f"usuário {autor}", "super": e_super, "corrige": corrige, "hosts": hosts}


def _assunto(assunto) -> bool:
    """`{"ligacao": "lig:…"}`, `{"host": "<hostid>"}` ou null."""
    if assunto is None:
        return True
    if not isinstance(assunto, dict) or len(assunto) != 1:
        return False
    (campo, valor), = assunto.items()
    formato = {"ligacao": _LIGACAO, "host": _HOSTID}.get(campo)
    return formato is not None and isinstance(valor, str) and bool(formato.fullmatch(valor))


class Conversa:
    """As sessões de todos os usuários e as portas por onde se chega a elas."""

    def __init__(self, cfg, coletor, con, trava, provedor=None, detetive=None, relogio=time.time, prompts=PROMPTS, motor=None):
        """`con` e `trava` são os da mesa: o banco das decisões e a trava do servidor, uma ação por vez. `provedor` é
        o da conversa, só dela; `detetive`, o investigador, com quem ela divide a conta de tokens do dia; `motor`, o da
        voz, que daqui só se lê a situação."""
        self._coletor, self._con, self._trava, self._relogio = coletor, con, trava, relogio
        self._provedor, self._detetive, self._tokens_dia = provedor, detetive, cfg.ia_tokens_dia
        self._sessoes, self._acessos = {}, banco.acessos(con)  # userid → Sessao; os acessos ao `/mcp`, que ficam no banco
        self._por_gravar = False  # a lista de acessos mudou, e o banco não aceitou a escrita
        self._mcp_url, self._motor = cfg.mcp_url, motor
        self._turnos, self._falhou, self._conta = 0, False, None
        self._gastos = {}  # userid → (dia, tokens que gastou na conversa): a parte de quem não é Super Admin
        self._lida, self._itens, self._do_host, self._visoes, self._palavras = None, {}, {}, {}, frozenset()
        if provedor is not None:
            try:
                self._prompts = investigador.carregar_prompts(prompts, ("conversa", "esquema conversa"))
            except (OSError, ValueError) as e:  # arquivo de prompts ilegível: os botões seguem, sem a IA
                log.error("conversa sem IA: %s", e)
                self._provedor = None
            # D-04: as ferramentas da IA do painel são as do MCP, pedidas ao mesmo despachante.
            lista = mcp.atender({"jsonrpc": "2.0", "id": 0, "method": "tools/list"}, {}, None)[1]["result"]["tools"]
            self._ferramentas = [{"type": "function", "function": {
                "name": f["name"], "description": f["description"], "parameters": f["inputSchema"]}} for f in lista]

    # ---- As portas: o painel (pelo PHP), o cliente MCP de fora e o token dele. ----

    def atender(self, corpo) -> dict:
        """`POST /api/v1/conversa` (roadmap, 5.2): `{"usuario", "pedido"}` → o estado. Levanta `Recusa` para o que
        foge do contrato e para o que o perfil não pode: o portão do PHP já barra os dois, e esta é a segunda
        conferência (RF-08)."""
        usuario, pedido = (_usuario(corpo.get("usuario")), corpo.get("pedido")) if isinstance(corpo, dict) else (None, None)
        tipo = pedido.get("tipo") if isinstance(pedido, dict) else None
        if usuario is None or not isinstance(tipo, str) or tipo not in TIPOS:
            raise Recusa("pedido fora do contrato")
        if TIPOS[tipo] and not usuario["corrige"]:
            raise Recusa("só quem corrige")
        desde, assunto, agente = pedido.get("desde", 0), pedido.get("assunto"), pedido.get("agente")
        if type(desde) is not int or desde < 0 or not _assunto(assunto) or agente not in (None, *AGENTES):
            raise Recusa("desde, assunto ou agente fora do formato")
        dono = pedido.get("dono")  # RF-20: só o Super Admin encerra o acesso de outra pessoa. O portão já barra, e aqui se confere de novo
        if dono is not None and not (usuario["super"] and isinstance(dono, str) and _HOSTID.fullmatch(dono)):
            raise Recusa("dono fora do formato, ou de quem não é Super Admin")
        self._chegou(usuario)
        vez, mais = self._vez(usuario), {}
        sessao = vez.sessao
        if tipo in ("estado", "dizer"):  # os que dizem o assunto. Largado, ou com o painel fechado, o campo vem nulo, e o portão o tira
            sessao.assunto = assunto
        if tipo != "estado":  # D-07: a consulta do painel não conta como mexer
            sessao.tocada_em = self._relogio()
        if tipo == "dizer":
            self._dizer(vez, pedido.get("texto"), assunto)
        elif tipo == "acao":
            self._falar(sessao, "agente", self._pelo_mcp(usuario, pedido.get("nome"), pedido.get("argumentos") or None)[0])
        elif tipo == "confirmar":
            edicao = pedido.get("edicao")
            if type(edicao) is not int or edicao < 0:
                raise Recusa("edicao fora do formato")
            self._confirmar(vez, edicao)
        elif tipo == "descartar":
            numero = pedido.get("item")
            if not (numero is None or type(numero) is int):
                raise Recusa("item fora do formato")
            ficam = [item for item in sessao.rascunho if numero is not None and item["n"] != numero]
            saiu, sessao.rascunho = len(sessao.rascunho) - len(ficam), ficam
            self._falar(sessao, "agente", f"Itens tirados do rascunho: {saiu}." if saiu else _VAZIO if numero is None
                        else "Esse item não está no rascunho.")
        elif tipo == "nova":
            sessao.mensagens, sessao.conversa = [], sessao.conversa + 1
        elif tipo == "correcoes":
            mais["correcoes"] = self._correcoes(vez)
        elif tipo == "abrir_mcp":
            mais["mcp"] = self._abrir_mcp(vez, agente or "outro")
        elif tipo == "fechar_mcp":  # o de um agente ou, sem dizer qual, os da pessoa: ela mesma, ou `dono`
            self._guardar_acessos([a for a in self._acessos if a["usuario"] != (dono or vez.id) or agente not in (None, a["agente"])])
        return {**self._estado(vez, desde, assunto), **mais}

    def executar(self, usuario: dict, nome: str, argumentos: dict, para_ia: bool = False) -> tuple[str, bool]:
        """Uma das ações (roadmap, 5.1), com a lista e os tipos já conferidos por `mcp.atender` → (texto, é
        recusa?). `para_ia`: o texto vai para uma IA, do painel ou de fora, e sai higienizado e marcado como dado
        (RD-26, RD-27). Sem ele vai para a pessoa, pela visão dela."""
        if self._coletor.resultado is None:
            return _SEM_LEITURA, True
        vez = self._vez(usuario)
        vez.sessao.tocada_em = self._relogio()  # D-07: a ação pedida pelo cliente MCP também é pedido da pessoa
        acao = {"explicar_ligacao": self._explicar_ligacao, "propor_correcao": self._propor_correcao,
                "definir_tipo": self._definir_tipo, "procurar_itens": self._procurar_itens, "associar_item": self._associar_item,
                "desfazer": self._desfazer}[nome]
        try:
            texto, recusa = acao(vez, argumentos, self._voz(vez, para_ia)), False
        except _Nao as e:
            texto, recusa = str(e), True
        return (investigador._dados(texto) if para_ia else texto), recusa

    def do_token(self, token: str) -> str | None:
        """O userid do dono de um acesso que ainda vale, ou None. Só o resumo SHA-256 do token fica guardado, e é sobre ele
        a comparação, em tempo constante. Com o token certo, o agente de fora se conecta e lê a lista das ações, que é
        fixa, a qualquer hora; executar uma é com `pelo_cliente`."""
        resumo, agora = hashlib.sha256(token.encode()).hexdigest(), int(self._relogio())
        acesso = next((a for a in self._acessos if hmac.compare_digest(a["resumo"], resumo) and a["expira_em"] > agora), None)
        if acesso is None:
            return None
        if agora - (acesso["usado_em"] or 0) >= 60:  # o painel mostra o último uso; uma escrita por minuto basta
            try:
                self._guardar_acessos([{**a, "usado_em": agora} if a is acesso else a for a in self._acessos])
            except sqlite3.Error as e:
                log.error("banco falhou (%s): o último uso do acesso MCP não foi guardado", type(e).__name__)
        return acesso["usuario"]

    def pelo_cliente(self, dono: str | None, nome: str, argumentos: dict) -> tuple[str, bool]:
        """Uma ação pedida pelo agente de fora, na sessão do dono do acesso → (texto, é recusa?). O agente do mapa não tem a
        quem perguntar o perfil do dono: quem confere é o portão do PHP, a cada consulta da página dele. Uma hora sem ela
        chegar como quem corrige (fora do grupo, conta desativada ou apagada no Zabbix, ou só a página fechada), e nada é
        executado; com a página de volta, o mesmo acesso volta a servir. Pedido pelo `/mcp` não renova nada. D-26: a ação roda
        com o que o portão disse por último, também a lista de hosts: o agente do operador não lê a rede inteira."""
        if self._coletor.resultado is None:  # antes da primeira leitura a página nem consegue consultar: não é ela que falta
            return _SEM_LEITURA, True
        sessao = self._sessoes.get(dono)
        if sessao is None or self._relogio() - sessao.corrige_em > MCP_SEM_PAINEL_S:
            return _ABRA_O_MAPA, True
        return self.executar(sessao.usuario, nome, argumentos, para_ia=True)

    def _abrir_mcp(self, vez: _Vez, agente: str) -> dict:
        """Um acesso por pessoa e por agente: abrir de novo troca só o daquele. O token só é mostrado aqui."""
        agora = int(self._relogio())
        ficam = [a for a in self._acessos if a["expira_em"] > agora and (a["usuario"], a["agente"]) != (vez.id, agente)]
        token, expira = secrets.token_urlsafe(32), agora + MCP_VALE_S
        self._guardar_acessos([*ficam, {"usuario": vez.id, "agente": agente, "expira_em": expira, "usado_em": None, "nome": vez.nome,
                                        "resumo": hashlib.sha256(token.encode()).hexdigest()}])
        return {"agente": agente, "token": token, "expira_em": expira, **({"url": self._mcp_url} if self._mcp_url else {})}

    def _guardar_acessos(self, acessos: list) -> None:
        """A memória primeiro: encerrar corta na hora mesmo com o banco sem aceitar escrita. O que ficou por gravar vai na
        próxima vez, ou o acesso encerrado voltaria a valer no reinício."""
        if acessos != self._acessos or self._por_gravar:
            self._acessos, self._por_gravar = acessos, True
            banco.guardar_acessos(self._con, acessos)
            self._por_gravar = False

    # ---- A sessão e o estado. ----

    def _chegou(self, usuario: dict) -> None:
        """O que o portão do PHP acabou de dizer da pessoa, a cada pedido da página: é o que vale até o seguinte, também para o agente
        dela. Quem deixou de corrigir perde os acessos ao `/mcp` e o rascunho na hora; se não abrir mais a página, o agente dela
        para sozinho (`pelo_cliente`). Quem deixou de enxergar um host recomeça a conversa e o rascunho: os textos, as propostas e
        os avisos foram escritos com ele à vista."""
        # ponytail: host apagado no Zabbix também recomeça a conversa de quem o enxergava, porque daqui não dá para distinguir. Se
        # pesar onde hosts nascem e morrem sozinhos, tirar só as mensagens e os itens que falam dele.
        sessao = self._sessoes.setdefault(usuario["id"], Sessao())
        antes, sessao.usuario, sessao.nome = sessao.usuario, usuario, usuario["nome"]
        if antes and usuario["hosts"] is not None and (antes["hosts"] is None or not set(antes["hosts"]) <= set(usuario["hosts"])):
            sessao.rascunho, sessao.mensagens, sessao.conversa = [], [], sessao.conversa + 1
            self._falar(sessao, "agente", _VISTA_MENOR)
        if usuario["corrige"]:
            sessao.corrige_em = self._relogio()
            return
        sessao.rascunho = []
        # Por último, porque o banco pode falhar, e só para quem tem: o que ficou por gravar derrubaria a consulta de todos os outros.
        if any(a["usuario"] == usuario["id"] for a in self._acessos):
            self._guardar_acessos([a for a in self._acessos if a["usuario"] != usuario["id"]])

    def _vez(self, usuario: dict) -> _Vez:
        agora = self._relogio()
        for sessao in self._sessoes.values():  # D-07: rascunho parado some, e a marca dele sai do mapa dos outros
            if sessao.rascunho and agora - sessao.tocada_em > PARADO_S:
                sessao.rascunho = []
                self._falar(sessao, "agente", _EXPIROU)
        vez = _Vez(usuario, self._sessoes.setdefault(usuario["id"], Sessao()), self._coletor.resultado, self._coletor.leitura)
        self._rever(vez)
        return vez

    def _falar(self, sessao: Sessao, de: str, texto: str) -> None:
        """Uma mensagem na conversa: `de` é `pessoa`, `ia` ou `agente`. Ficam as últimas 40. Como na fala da pessoa, só
        entra o que se imprime: caractere de controle e meio par substituto, que a IA devolve em emoji cortado, saem."""
        sessao.n += 1
        texto = "".join(c for c in texto if c.isprintable() or c == "\n")[:MAX_TEXTO]
        mensagem = {"n": sessao.n, "de": de, "texto": texto, "em": int(self._relogio())}
        sessao.mensagens = [*sessao.mensagens, mensagem][-MAX_MENSAGENS:]

    def esquecer_rascunhos(self) -> None:
        """RD-40: uma cópia foi restaurada, e os rascunhos falam do mapa de antes. Quem chama já tem a trava."""
        for sessao in self._sessoes.values():
            if sessao.rascunho:
                sessao.rascunho, sessao.edicao = [], sessao.edicao + 1
                self._falar(sessao, "agente", "Uma cópia de segurança foi restaurada, e o seu rascunho, que era do mapa de antes, foi descartado.")

    def _quem(self, autor: str, nome: str) -> str:
        """O nome de quem decidiu. A mesa só guarda o id: vale o nome que a conversa já viu para ele."""
        return nome or getattr(self._sessoes.get(autor), "nome", "") or f"usuário {autor}"

    def _estado(self, vez: _Vez, desde: int, assunto) -> dict:
        sessao = vez.sessao
        # RF-09: o que os outros estão editando, só onde este usuário enxerga as duas pontas. Uma marca por pessoa e
        # par de nós: a da ligação que está no mapa vale mais que a da que ainda não está.
        marcas = {}
        for dono, outra in self._sessoes.items():
            for item in outra.rascunho if dono != vez.id else ():
                if item["tipo"] == "desfazer" and not self._correcao(vez, item["correcao"]):  # D-27: nem que alguém a desfaz
                    continue
                for ident, a, b in item["pontas"]:
                    if (a in vez.visao.nomes and b in vez.visao.nomes and (ident is None or vez.visao.ligacao(ident))
                            and (ident or (dono, a, b) not in marcas)):
                        marcas[dono, a, b] = {"host": a, "nome": outra.nome} if a == b else {"ligacao": ident, "a": a, "b": b, "nome": outra.nome}
        estado = {
            "versao": banco.versao(self._con), "ia": self._situacao(vez.usuario), "pode_corrigir": vez.corrige, "pensando": sessao.pensando,
            "voz": self._motor.situacao if self._motor else "nenhuma",  # feature 014: se a página grava para o servidor transcrever
            # `desde` maior que a última mensagem é de antes de o agente reiniciar: a conversa recomeçou, e vai inteira.
            "mensagens": [m for m in sessao.mensagens if m["n"] > (desde if desde <= sessao.n else 0)],
            "edicao": sessao.edicao,
            "rascunho": [{**{campo: item[campo] for campo in ("n", "tipo", "texto", "sai", "entra", "revisar")}, **self._alvo(item)}
                         for item in sessao.rascunho],
            "marcas": list(marcas.values()),
        }
        if vez.corrige:  # os agentes que a pessoa conectou (feature 012): gerar outro acesso sem ver este derrubaria o que está em uso
            agora = self._relogio()
            estado["acessos"] = [{campo: a[campo] for campo in ("agente", "expira_em", "usado_em")}
                                 for a in self._acessos if a["usuario"] == vez.id and a["expira_em"] > agora]
            if vez.usuario["super"]:  # RF-20
                estado["acessos_de_outros"] = sorted(
                    ({"dono": a["usuario"], "nome": self._quem(a["usuario"], a["nome"]), **{campo: a[campo] for campo in ("agente", "expira_em", "usado_em")}}
                     for a in self._acessos if a["usuario"] != vez.id and a["expira_em"] > agora), key=lambda a: (a["nome"].casefold(), a["dono"], a["agente"]))
        if assunto:  # as interfaces de cada host do assunto e os tipos que ele pode ter, para o formulário; só do que o usuário enxerga
            ligacao = None
            if "ligacao" in assunto:
                ligacao = vez.visao.ligacao(assunto["ligacao"])
                nos = [ligacao["a"], ligacao["b"]] if ligacao else None
            else:
                nos = [f"host:{assunto['host']}"] if f"host:{assunto['host']}" in vez.visao.nomes else None
            if nos:
                estado["assunto"] = {"portas": {no: self._portas(vez, no[5:]) for no in nos if no.startswith("host:")}}
                if vez.corrige and tipos.servem(ligacao):
                    estado["assunto"] |= {"tipo": vez.visao.tipos.get(ligacao["id"] if ligacao else nos[0]), "tipos": tipos.servem(ligacao)}
        return estado

    @staticmethod
    def _alvo(item: dict) -> dict:
        """O que muda de tipo com o item, para o desenho marcar, e o tipo novo (nulo é voltar a não ter)."""
        # ponytail: um só, o primeiro. Mais de um só se um item mudar o tipo de outra ligação junto; a frase dele diz todos.
        return next(({"alvo": alvo, "tipo_novo": novo} for alvo, novo in item["tipos"].items()), {})

    def _correcoes(self, vez: _Vez) -> list:
        voz = _Voz(vez.visao)
        return [{"n": c["n"], "tipo": c["tipo"], "texto": self._da_correcao(c, voz), "nome": self._quem(c["autor"], c["nome"]),
                 "feita_em": c["feita_em"], "desfeita_em": c["desfeita_em"],
                 "desfeita_nome": c["desfeita_em"] and self._quem(c["desfeita_por"], c["desfeita_nome"])}
                for c in banco.correcoes(self._con, serve=lambda c: self._da_vista(vez, c))]

    def _enxerga(self, vez: _Vez, nos) -> bool:
        """A pessoa enxerga todos estes nós, e também quem responde hoje por cada equipamento no mapa (a visão principal, RD-02)?"""
        if vez.hosts is None:
            return True
        self._em_dia(vez.leitura)
        donos = {_dono(no) for no in nos} - {None}
        return all(dono in vez.hosts and self._visoes.get(dono, (dono,))[0] in vez.hosts for dono in donos)

    @staticmethod
    def _existia(vez: _Vez, escrita: dict) -> bool:
        """Para quem enxerga as pontas, a ligação desta escrita do diário estava no mapa, pela regra da `Visao`? A aceita passa a estar,
        com a prova `manual`. Correção de antes da 013 não guardou `de`: só a `ia` vem de um host que pode não ser ponta."""
        d = escrita["depois"]
        de = escrita.get("de", ["ia"] if d["fontes"] == ["ia"] else [])
        return d["veredito"] == "aceita" or not de or any(le_prova(no, d["a"], d["b"], vez.hosts) for no in de)

    def _da_vista(self, vez: _Vez, correcao: dict) -> bool:
        """D-27: a correção com uma ponta que a pessoa não enxerga, ou sobre uma ligação que para ela não existia, não existe para
        ela: não se lista, não se desfaz e não avisa. A linha estragada do diário não diz mais de quem fala, e só o Super Admin a lê."""
        escritas = correcao["decisoes"]
        return vez.hosts is None or (bool(escritas) and self._enxerga(vez, [e["depois"][ponta] for e in escritas for ponta in ("a", "b")])
                                     and all(self._existia(vez, e) for e in escritas))

    def _correcao(self, vez: _Vez, n: int | None = None, ligacao: str | None = None) -> dict | None:
        """`banco.correcao`, só entre as que esta pessoa enxerga."""
        return banco.correcao(self._con, n, ligacao, lambda c: self._da_vista(vez, c))

    @staticmethod
    def _da_correcao(correcao: dict, voz: _Voz) -> str:
        """A frase de uma correção do diário. A decisão da mesa foi guardada sem frase: é montada aqui."""
        if correcao["texto"] or not correcao["decisoes"]:  # sem decisões: linha estragada, que não se desfaz
            return correcao["texto"] or "Decisão na mesa que o diário não consegue mais ler"
        d = correcao["decisoes"][0]["depois"]
        return (f"Decisão na mesa: ligação {d['veredito']} entre {voz.ponta(d['a'], d['porta_a'])} e "
                f"{voz.ponta(d['b'], d['porta_b'])}")

    def _de_quem(self, vez: _Vez, ident: str) -> dict | None:
        """A correção que pôs a decisão que vale hoje para esta ligação, ou None: se é de antes do diário, ou se a pessoa não a
        enxerga. Uma mais velha, que ela enxerga, não serve: desfazê-la não mudaria nada."""
        correcao = self._que_pos(ident)
        return correcao if correcao and self._da_vista(vez, correcao) else None

    def _que_pos(self, ident: str) -> dict | None:
        return banco.correcao(self._con, ligacao=ident, serve=lambda c: any(e["depois"]["id"] == ident for e in c["decisoes"]))

    def _decisao(self, vez: _Vez, ident: str) -> dict | None:
        """`banco.decisao`, menos a de quando a ligação não existia para esta pessoa (D-27)."""
        escritas = (self._que_pos(ident) or {"decisoes": ()})["decisoes"]
        return banco.decisao(self._con, ident) if all(self._existia(vez, e) for e in escritas if e["depois"]["id"] == ident) else None

    # ---- O que as ações tiram da leitura. ----

    def _em_dia(self, leitura) -> None:
        """Montado uma vez por leitura: os itens por host, as visões (RD-02) e o vocabulário que pode ir para a IA
        (RD-26)."""
        # ponytail: percorre todos os itens com a trava do servidor na mão, uma vez por leitura (60 s) e só quando
        # alguém usa a conversa. Se pesar na rede real, o ciclo pode entregar o `Contexto` que já monta.
        if self._lida is not leitura:
            self._lida, self._itens, self._do_host = leitura, provas.itens_por_host(leitura), {}
            self._visoes, self._palavras = provas.visoes(leitura), investigador.vocabulario(leitura.hosts)

    def _voz(self, vez: _Vez, para_ia: bool) -> _Voz:
        """O vocabulário é o dos hosts que a pessoa enxerga: a palavra que passasse só por estar no nome de um oculto contaria isso."""
        self._em_dia(vez.leitura)
        palavras = self._palavras if vez.hosts is None else para_ia and investigador.vocabulario(
            h for h in vez.leitura.hosts if h["hostid"] in vez.hosts)
        return _Voz(vez.visao, palavras if para_ia else None)

    def _conhecidas(self, vez: _Vez, hid: str) -> dict:
        """As interfaces que o Zabbix conhece de um host: {nome: Interface}."""
        self._em_dia(vez.leitura)
        if hid not in self._do_host:
            self._do_host[hid] = {i.nome: i for i in interfaces.do_host(self._itens.get(hid, ()))}
        return self._do_host[hid]

    def _portas(self, vez: _Vez, hid: str) -> list:
        """As interfaces de um host em que o mapa desenha ligação entre dois hosts. Ficam de fora a interface VLAN (a
        ligação é desenhada na porta-mãe, RD-13), o membro de LAG (no LAG, RD-08) e a porta que dá em segmento
        (RD-18): com elas o funil levaria a correção para outro lugar, e o mapa não faria o que o rascunho prometeu."""
        conhecidas = self._conhecidas(vez, hid)
        membros = {membro for i in conhecidas.values() for membro in i.membros}
        return sorted((nome for nome, i in conhecidas.items() if not i.vlan and nome not in membros
                       and f"segmento:{hid}:{nome}" not in vez.visao.nomes), key=_natural)

    def _ligacao(self, vez: _Vez, ident: str) -> dict:
        ligacao = vez.visao.ligacao(ident) if _LIGACAO.fullmatch(ident) else None
        if ligacao is None:
            raise _Nao(_SUMIU)
        return ligacao

    def _no(self, vez: _Vez, texto: str, voz: _Voz) -> str:
        """`host:<hostid>`, o hostid sozinho ou o nome visível do host → o id do nó. Só entre os hosts que este
        usuário enxerga. Pelo nome, vale o igual; na falta, o igual sem contar o separador; na falta dos dois, o único que o
        contém. O texto pedido não volta."""
        hosts = {no: _chave(nome) for no, nome in vez.visao.nomes.items() if no.startswith("host:")}
        texto = texto.strip()
        if texto in hosts or f"host:{texto}" in hosts:
            return texto if texto in hosts else f"host:{texto}"
        if texto.startswith("host:"):  # um id que não existe não vira pedaço de nome
            raise _Nao(_HOST_SUMIU)
        alvo, igual = _chave(texto), lambda nome: investigador._sem_acento(nome).casefold().strip()
        achados = ([no for no in hosts if igual(vez.visao.nomes[no]) == igual(texto)] or [no for no, nome in hosts.items() if nome == alvo]
                   or [no for no, nome in hosts.items() if alvo and alvo in nome])
        if len(achados) == 1:
            return achados[0]
        if not achados:
            raise _Nao(_HOST_SUMIU)
        candidatos = "; ".join(voz.ponta(no, com_id=True) for no in sorted(achados, key=provas.ordem)[:5])
        raise _Nao(f"Esse nome serve a {len(achados)} hosts. Diga qual, pelo id. Candidatos: {candidatos}.")

    def _porta(self, vez: _Vez, no: str, texto: str, voz: _Voz) -> str:
        """Roadmap, 5.1: se o agente conhece as interfaces do host, a porta é uma delas, com o nome que o Zabbix tem.
        Se não conhece, é texto com forma de porta física."""
        hid, texto = no[5:], texto.strip()
        if not self._conhecidas(vez, hid):
            if interfaces.parece_porta(texto) and not interfaces.vlan(texto)[0]:
                return texto
            raise _Nao(_NAO_E_PORTA)
        portas = self._portas(vez, hid)
        achadas = [p for p in portas if p == texto] or [p for p in portas if p.casefold() == texto.casefold()]
        if len(achadas) == 1:
            return achadas[0]
        raise _Nao(f"{voz.ponta(no, com_id=True)} não tem essa porta entre as que aceitam ligação. As que aceitam: "
                   f"{', '.join(map(voz.t, portas[:MAX_PORTAS])) or 'nenhuma'}.")

    # ---- As ações (roadmap, 5.1; `definir_tipo`, RD-36; itens de tráfego, RD-38). Cada uma devolve o texto, ou levanta `_Nao` com a frase da recusa. ----

    def _explicar_ligacao(self, vez: _Vez, args: dict, voz: _Voz) -> str:
        ident, host = args.get("ligacao"), args.get("host")
        if ident and host:
            raise _Nao(_UM_DOS_DOIS)
        if not ident and not host:  # "essa ligação": o que está na tela de quem pede (feature 012)
            return self._na_tela(vez, vez.usuario.get("assunto", vez.sessao.assunto), voz)  # no turno da IA do painel, o da fala
        if host:
            no = self._no(vez, host, voz)
            ligacoes = [l for l in vez.visao.ligacoes if no in (l["a"], l["b"])]
            linhas = [f"Ligações de {voz.ponta(no, com_id=True)}: {len(ligacoes)}.", *self._linha_do_tipo(vez, no)]
            for l in ligacoes[:MAX_LINHAS]:
                eu, outra = ("a", "b") if l["a"] == no else ("b", "a")
                porta = f"porta {voz.t(l[f'porta_{eu}'])}" if l[f"porta_{eu}"] else "sem porta"
                linhas.append(f"- {l['id']}: {porta}, com {voz.ponta(l[outra], l[f'porta_{outra}'], True)}; {_resumo(l)}")
            return "\n".join(linhas + [f"E mais {len(ligacoes) - MAX_LINHAS}."] * (len(ligacoes) > MAX_LINHAS))

        ligacao = self._ligacao(vez, ident)
        linhas = [f"Ligação {ligacao['id']}: {_resumo(ligacao)}.",
                  f"Ponta a: {voz.ponta(ligacao['a'], ligacao['porta_a'], True)}.",
                  f"Ponta b: {voz.ponta(ligacao['b'], ligacao['porta_b'], True)}.", *self._linha_do_tipo(vez, ligacao["id"])]
        if voz.ia:  # o texto das provas fica de fora: é prosa com o que a rede anunciou, e a higienização a desmancharia
            linhas.append("Fontes das provas: " + ", ".join(sorted({p["fonte"] for p in ligacao["provas"]})) + ".")
        else:
            linhas += ["Provas:", *(f"- {p['fonte']}: {p['texto']}" for p in ligacao["provas"])]
        if ligacao["conflito"]:
            linhas.append("Em conflito: a mesma porta aponta para outro host.")
        decisao = self._decisao(vez, ligacao["id"])
        if decisao:  # a rejeitada só está no mapa se voltou por prova de fonte nova (RD-28)
            quem = "uma pessoa" if voz.ia else self._quem(decisao["autor"], (self._de_quem(vez, ligacao["id"]) or {"nome": ""})["nome"])
            quando = time.strftime("%d/%m/%Y %H:%M UTC", time.gmtime(decisao["decidido_em"]))
            linhas.append(f"Decisão de pessoa: {decisao['veredito']} por {quem} em {quando}.")
        # Também o item que a aceita como está (criar sobre a que já existe): ela é o alvo dele, e não sai.
        editam = [dono for dono, sessao in self._sessoes.items()
                  if any(self._mexe(item, ligacao["id"]) for item in sessao.rascunho)]
        outros = [self._sessoes[dono].nome for dono in editam if dono != vez.id]
        if outros:  # nome de pessoa não vai para a IA
            linhas.append("Em edição por outra pessoa." if voz.ia else f"Em edição por {', '.join(outros)}.")
        if vez.id in editam:
            linhas.append("Já tem item no rascunho de quem pergunta.")
        for no in dict.fromkeys((ligacao["a"], ligacao["b"])):
            if no.startswith("host:"):
                portas, quem = self._portas(vez, no[5:]), voz.ponta(no, com_id=True)
                if not self._conhecidas(vez, no[5:]):
                    linhas.append(f"Interfaces de {quem}: o agente não conhece nenhuma, e a porta vai como texto.")
                else:
                    resto = f" e mais {len(portas) - MAX_PORTAS}" if len(portas) > MAX_PORTAS else ""
                    lista = ", ".join(map(voz.t, portas[:MAX_PORTAS])) or "nenhuma"
                    linhas.append(f"Interfaces de {quem} que aceitam ligação: {lista}{resto}.")
        for lado in ("a", "b"):
            no, porta = ligacao[lado], ligacao[f"porta_{lado}"]
            definidas = self._itens_da_porta(no, porta) if porta and no.startswith("host:") else []
            # O item é de uma visão do equipamento (RD-02): quem não a enxerga fica sem a chave.
            ditas = [f"{trafego.PAPEIS[trafego.papel_de(d)]} por {voz.t(d['veredito']) if self._enxerga(vez, (d['b'],)) else 'um item que você não enxerga'}"
                     + (f" (correção {correcao['n']})" if vez.corrige and (correcao := self._de_quem(vez, d["id"])) else "") for d in definidas]
            if ditas:
                linhas.append(f"Tráfego de {voz.ponta(no, porta, True)}, associado por uma pessoa: {'; '.join(ditas)}.")
        return "\n".join(linhas)

    def _propor_correcao(self, vez: _Vez, args: dict, voz: _Voz) -> str:
        if not vez.corrige:
            raise _Nao(_SO_QUEM_CORRIGE)
        args = {campo: valor for campo, valor in args.items() if valor}  # texto vazio vale como ausente
        antiga = self._ligacao(vez, args.pop("ligacao")) if "ligacao" in args else None
        if antiga and not (antiga["a"].startswith("host:") and antiga["b"].startswith("host:")):
            raise _Nao(_SO_HOSTS)  # D-12
        if not antiga and not ("a" in args and "b" in args):
            raise _Nao(_FALTA_ALVO)
        # Na troca a camada é a da antiga. Pedida igual, não é ponta nova: sozinha com a ligação, o pedido é tirar.
        camada = antiga["camada"] if antiga else args.pop("camada", "fisica")
        if args.pop("camada", camada) != camada:
            raise _Nao(_CAMADA_FICA)
        nova = None
        if args:
            # O que não veio repete a antiga. A porta acompanha o host: ponta que mudou de host não herda porta.
            herdada = {antiga["a"]: antiga["porta_a"], antiga["b"]: antiga["porta_b"]} if antiga else {}
            pontas = []
            for lado in ("a", "b"):
                no = self._principal(vez, self._no(vez, args[lado], voz)) if lado in args else antiga[lado]
                porta = self._porta(vez, no, args[f"porta_{lado}"], voz) if f"porta_{lado}" in args else herdada.get(no)
                pontas.append((no, porta))
            if pontas[0][0] == pontas[1][0]:
                raise _Nao(_MESMO_HOST)
            (a, porta_a), (b, porta_b) = sorted(pontas, key=lambda ponta: ponta[0])  # RD-29: pontas em ordem de texto
            nova = {"id": correlacao._id(a, porta_a, b, porta_b, camada), "a": a, "porta_a": porta_a, "b": b,
                    "porta_b": porta_b, "camada": camada}
            if antiga and nova["id"] == antiga["id"]:
                raise _Nao(_NADA_A_TROCAR)
        ensaiado = self._decididas(vez, antiga, nova, voz)[1]  # o que o mapa não cumpriria é recusado antes de prometer
        tipo, tira = "trocar" if antiga and nova else "tirar" if antiga else "criar", [antiga["id"]] if antiga else []
        item = {"tipo": tipo, "frase": _frase(tipo, antiga, nova, _Voz(vez.visao)), "alvo": (antiga or nova)["id"],
                "tira": tira, "nova": nova, **self._muda(vez, ensaiado, tira, nova),
                "chaves": set(banco.chaves(*filter(None, (antiga, nova)))),
                "pontas": _pontas(vez.visao, *filter(None, (antiga, nova)))}
        return self._rascunhar(vez, item, _frase(tipo, antiga, nova, voz), voz)

    def _definir_tipo(self, vez: _Vez, args: dict, voz: _Voz) -> str:
        """RD-36: o tipo de um host ou o de uma ligação entre dois hosts."""
        if not vez.corrige:
            raise _Nao(_SO_QUEM_CORRIGE)
        ident, host, tipo = args.get("ligacao"), args.get("host"), args.get("tipo")
        if bool(ident) == bool(host):
            raise _Nao(_UM_DOS_DOIS)
        alvo = _do_host(self._principal(vez, self._no(vez, host, voz))) if host else self._ligacao(vez, ident)
        servem = tipos.servem(None if host else alvo)
        if not servem:
            raise _Nao(_SO_HOSTS)
        if tipo not in servem:
            raise _Nao(_SO_VIRTUAL if tipo == "l2vpn" and not host else
                       _FALTA_TIPO.format("equipamento" if host else "ligação", ", ".join(servem)))
        return self._rascunhar(vez, self._definicao(vez, alvo, tipo), self._frase_do_tipo(alvo, tipo, voz), voz)

    @staticmethod
    def _frase_do_tipo(alvo: dict, tipo: str, voz: _Voz) -> str:
        return f"Definir {_tipo_de(alvo, voz)} como {tipos.NOMES[tipo]}"

    def _definicao(self, vez: _Vez, alvo: dict, tipo: str) -> dict:
        """O item que define um tipo. Não há o que ensaiar no funil: a etiqueta entra depois dele, só no alvo, e vale por ser a mais nova,
        também sobre a que uma pessoa pôs quando a ligação tinha outro id. Essa fica guardada, e volta se esta for desfeita."""
        if vez.visao.tipos.get(alvo["id"]) == tipo:
            raise _Nao(_JA_E)
        guardada = {**{campo: alvo[campo] for campo in ("a", "porta_a", "b", "porta_b", "camada")},
                    "id": tipos.PREFIXO + alvo["id"], "veredito": tipo, "fontes": [], "provas": alvo.get("provas", ())}
        return {"tipo": "definir", "frase": self._frase_do_tipo(alvo, tipo, _Voz(vez.visao)), "alvo": guardada["id"], "tira": [], "nova": None,
                "sai": [], "entra": [], "ids": (set(), set()), "tipos": {alvo["id"]: tipo}, "leva": None, "guardada": guardada,
                "chaves": {alvo["id"], guardada["id"]}, "pontas": _pontas(vez.visao, alvo)}

    # ---- RD-38: os itens de tráfego de uma porta (feature 015). ----

    def _itens_do_zabbix(self, vez: _Vez, no: str, consulta: dict) -> list:
        """Os itens numéricos e ligados do equipamento, nas visões dele (RD-02) que a pessoa enxerga, lidos agora: a leitura do agente
        só guarda os que servem ao mapa."""
        # ponytail: com a trava do servidor na mão. São itens de um equipamento, por pedido de uma pessoa; se pesar, perguntar fora dela.
        self._em_dia(vez.leitura)
        hosts = [h for h in self._visoes.get(no[5:], (no[5:],)) if vez.hosts is None or h in vez.hosts]
        try:
            itens = self._coletor.api.chamar("item.get", {"output": ["itemid", "hostid", "name", "key_", "units", "value_type", "status"],
                                                          "hostids": hosts, "sortfield": "name", "limit": 1000, **consulta})
        except zabbix.ErroZabbix as e:
            log.warning("conversa: %s", e)
            raise _Nao(_SEM_ZABBIX) from None
        return [i for i in itens if str(i.get("value_type", "3")) in "03" and str(i.get("status", "0")) == "0"]

    def _procurar_itens(self, vez: _Vez, args: dict, voz: _Voz) -> str:
        if not vez.corrige:
            raise _Nao(_SO_QUEM_CORRIGE)
        if not args.get("host"):
            raise _Nao(_FALTA_PORTA)
        no, texto = self._principal(vez, self._no(vez, args["host"], voz)), f"*{args.get('texto', '').strip()}*"
        itens = self._itens_do_zabbix(vez, no, {"search": {"name": [texto], "key_": [texto]}, "searchByAny": True, "searchWildcardsEnabled": True})
        linhas = [f"Itens numéricos de {voz.ponta(no, com_id=True)} com esse texto: {len(itens)}."]
        linhas += [f"- item {i.get('itemid', '?')}: {voz.t(i['name'])}; chave {voz.t(i['key_'])}{'; ' + voz.t(i['units']) if i.get('units') else ''}"
                   for i in itens[:MAX_ACHADOS]]
        return "\n".join(linhas + [f"E mais {len(itens) - MAX_ACHADOS}. Procure com um texto mais certo."] * (len(itens) > MAX_ACHADOS))

    def _associar_item(self, vez: _Vez, args: dict, voz: _Voz) -> str:
        if not vez.corrige:
            raise _Nao(_SO_QUEM_CORRIGE)
        if not (args.get("host") and args.get("porta")):
            raise _Nao(_FALTA_PORTA)
        pedidos = {papel: args[papel].strip() for papel in trafego.PAPEIS if args.get(papel)}
        if not pedidos:
            raise _Nao(_FALTA_ITEM)
        no = self._principal(vez, self._no(vez, args["host"], voz))
        porta = self._porta_do_trafego(vez, no, args["porta"].strip(), voz)
        novos = self._itens_pedidos(vez, no, pedidos)
        # Uma chamada por papel é o jeito natural de uma IA pedir: o que já estava no rascunho para esta porta continua nele.
        velho = next((i for i in vez.sessao.rascunho if i["alvo"] == trafego.alvo(no, porta)), None)
        item = self._associacao(vez, no, porta, {**(velho["novos"] if velho else {}), **novos})
        return self._rascunhar(vez, item, self._frase_dos_itens(no, porta, item["novos"], voz), voz)

    def _porta_do_trafego(self, vez: _Vez, no: str, texto: str, voz: _Voz) -> str:
        """Qualquer interface do equipamento serve: a VLAN e o membro do LAG também têm tráfego. Sem interface conhecida, vale o texto."""
        conhecidas = [nome for h in self._visoes.get(no[5:], (no[5:],)) for nome in self._conhecidas(vez, h)]
        achadas = [p for p in conhecidas if p == texto] or list({p for p in conhecidas if p.casefold() == texto.casefold()})
        if achadas or (not conhecidas and texto and texto.isprintable()):
            return achadas[0] if achadas else texto
        raise _Nao(f"{voz.ponta(no, com_id=True)} não tem essa porta. As que tem: "
                   f"{', '.join(map(voz.t, sorted(set(conhecidas), key=_natural)[:MAX_PORTAS]))}.")

    def _itens_pedidos(self, vez: _Vez, no: str, pedidos: dict) -> dict:
        """{papel: o número do item, que é como a IA o cita (o nome dele vai higienizado para ela, RD-26), ou a chave} → {papel: (chave, o host
        que tem o item)}, se todos existem. São no máximo duas perguntas ao Zabbix, com quantos papéis forem."""
        numero = {papel: item.removeprefix("item").strip() for papel, item in pedidos.items()}
        ids, chaves = sorted({n for n in numero.values() if n.isdigit()}), sorted({pedidos[p] for p, n in numero.items() if not n.isdigit()})
        if not all(map(trafego.chave_valida, chaves)):
            raise _Nao(_NAO_E_ITEM)
        achados = {}
        if ids:
            achados |= {str(i.get("itemid")): (i["key_"], f"host:{i['hostid']}") for i in self._itens_do_zabbix(vez, no, {"itemids": ids})}
        if chaves and isinstance(self._coletor.api, zabbix.Amostra):  # a amostra só tem os itens do mapa: não há a quem perguntar
            achados |= {chave: (chave, no) for chave in chaves}
        elif chaves:
            for i in self._itens_do_zabbix(vez, no, {"filter": {"key_": chaves}}):
                achados.setdefault(i["key_"], (i["key_"], f"host:{i['hostid']}"))
        novos = {papel: achados.get(n if n.isdigit() else pedidos[papel]) for papel, n in numero.items()}
        if None in novos.values():
            raise _Nao(_NAO_E_ITEM)
        return novos

    def _itens_da_porta(self, no: str, porta: str) -> list:
        """As linhas que uma pessoa associou a esta porta, na ordem dos papéis."""
        return [d for papel in trafego.PAPEIS if (d := banco.decisao(self._con, f"{trafego.alvo(no, porta)}:{papel}"))]

    @staticmethod
    def _frase_dos_itens(no: str, porta: str, novos: dict, voz: _Voz) -> str:
        itens = "; ".join(f"{nome} por {voz.t(novos[papel][0])}" for papel, nome in trafego.PAPEIS.items() if papel in novos)
        return f"Associar o tráfego de {voz.ponta(no, porta)}: {itens}"

    def _associacao(self, vez: _Vez, no: str, porta: str, novos: dict) -> dict:
        """O item do rascunho, com `novos` {papel: (chave, dono)}. O papel que não veio, ou que já é assim, fica como está. Não muda nada no
        mapa: não há o que ensaiar no funil."""
        ja = {trafego.papel_de(d): d["veredito"] for d in self._itens_da_porta(no, porta)}
        novos = {papel: item for papel, item in novos.items() if ja.get(papel) != item[0]}
        if not novos:
            raise _Nao(_JA_ASSOCIADO)
        guardadas = [trafego.linha(no, porta, papel, chave, dono) for papel, (chave, dono) in novos.items()]
        return {"tipo": "associar", "frase": self._frase_dos_itens(no, porta, novos, _Voz(vez.visao)), "alvo": trafego.alvo(no, porta), "tira": [], "nova": None,
                "sai": [], "entra": [], "ids": (set(), set()), "tipos": {}, "leva": None, "guardadas": guardadas, "no": no, "porta": porta, "novos": novos,
                "chaves": {d["id"] for d in guardadas}, "pontas": _pontas(vez.visao, _do_host(no))}

    def _linha_do_tipo(self, vez: _Vez, ident: str) -> list:
        """Para explicar: o tipo de um host ou de uma ligação, e se foi uma pessoa que o disse. Sem tipo, nenhuma linha."""
        tipo, definida = vez.visao.tipos.get(ident), vez.resultado.definicoes.get(ident)
        if not tipo:
            return []
        correcao = self._de_quem(vez, definida["id"]) if definida and vez.corrige else None
        numero = f" (correção {correcao['n']})" if correcao else ""
        return [f"Tipo: {tipos.NOMES[tipo]}{', definido por uma pessoa' * bool(definida)}{numero}."]

    @staticmethod
    def _mexe(item: dict, ident: str) -> bool:
        """O item é sobre esta ligação, ou este host?"""
        return ident in (item["alvo"].removeprefix(tipos.PREFIXO), item.get("no"), *item["tira"])

    def _desfazer(self, vez: _Vez, args: dict, voz: _Voz) -> str:
        if not vez.corrige:
            raise _Nao(_SO_QUEM_CORRIGE)
        sessao, numero, ident, host = vez.sessao, args.get("correcao"), args.get("ligacao"), args.get("host")
        if sum(map(bool, (numero, ident, host))) > 1:
            raise _Nao(_UM_SO)
        if host:  # de um host, o que há a desfazer é o tipo
            ident = self._principal(vez, self._no(vez, host, voz))
        if not numero and not ident:
            saiu, sessao.rascunho = len(sessao.rascunho), []
            return f"Rascunho esvaziado. Itens que saíram: {saiu}." if saiu else _VAZIO
        no_rascunho = next((item for item in reversed(sessao.rascunho) if ident and self._mexe(item, ident)), None)
        if no_rascunho:
            sessao.rascunho = [item for item in sessao.rascunho if item is not no_rascunho]
            return f"Item {no_rascunho['n']} tirado do rascunho."
        if numero:
            correcao = self._correcao(vez, numero)
        else:  # a última que a tocou, ou que lhe deu o tipo: a definição pode ter nascido com outro id (RD-36)
            definida = vez.resultado.definicoes.get(ident)
            ids = [ident] * bool(host or _LIGACAO.fullmatch(ident)) + ([definida["id"]] if definida else [])
            tocaram = [self._correcao(vez, ligacao=i) for i in ids]
            correcao = max(filter(None, tocaram), key=lambda c: c["n"], default=None)
        if correcao is None or correcao["desfeita_em"] is not None or not correcao["decisoes"]:
            raise _Nao(_SEM_CORRECAO)
        ensaiado, tira = self._volta(vez, correcao)
        muda, das_ligacoes = self._muda(vez, ensaiado, tira), [e["depois"] for e in correcao["decisoes"] if not e["depois"]["id"].startswith(tipos.PREFIXO)]
        item = {"tipo": "desfazer", "frase": f"Desfazer a correção {correcao['n']}: {self._da_correcao(correcao, _Voz(vez.visao))}",
                "alvo": f"correcao:{correcao['n']}", "correcao": correcao["n"], "tira": tira, "nova": None,
                **muda, "chaves": set(correcao["chaves"]),
                "pontas": _pontas(vez.visao, *das_ligacoes, *(vez.visao.ligacao(ident) or _do_host(ident) for ident in muda["tipos"]))}
        return self._rascunhar(vez, item, f"desfazer a correção {correcao['n']}", voz)

    def _volta(self, vez: _Vez, correcao: dict) -> tuple[_Mapa, list]:
        """O que desfazer uma correção muda no mapa, quem diz é o funil: o mapa ensaiado e, do item, as ligações que
        saem entre os nós que a correção decidiu. `_muda` soma o que muda no resto do mapa."""
        pares = {(escrita["depois"]["a"], escrita["depois"]["b"]) for escrita in correcao["decisoes"]}
        ensaiado = self._ensaio(vez, banco.ao_desfazer(self._con, correcao["n"]))
        return ensaiado, sorted(l["id"] for l in vez.visao.ligacoes if (l["a"], l["b"]) in pares and l["id"] not in ensaiado.ligacoes)

    def _ensaio(self, vez: _Vez, trocas: dict) -> _Mapa:
        """O funil de verdade, sem gravar nada: as ligações e os tipos que o mapa teria com `trocas` ({id: decisão, ou None para
        tirá-la}) no lugar das decisões que há, como quem pediu os enxerga (D-25). O que muda fora da vista
        dele vale e não aparece: quem muda essa outra ligação é a regra do mapa. Quem junta, separa e leva prova de lugar (RD-13, RD-15,
        RD-18, RD-28) é só ele: a conversa pergunta, em vez de prever."""
        # ponytail: um funil inteiro por proposta aceita e por item confirmado, com a trava do servidor na mão. Se pesar
        # na rede real, ensaiar só o par do item, com as provas que o ciclo já agrupou.
        decisoes = {**{d["id"]: d for d in banco.decisoes(self._con)}, **trocas}
        estrutura = correlacao.estruturar(vez.leitura, banco.lembrar(self._con, vez.leitura.agora, apagar=False),
                                          [d for d in decisoes.values() if d], getattr(self._detetive, "propostas", ()))
        # Os nós são os do mapa de agora, com o tipo do ensaio: é só o que uma decisão muda em um host.
        papeis = {no["id"]: no.get("papel") for no in estrutura.nos}
        visao = Visao(dataclasses.replace(vez.resultado, ligacoes=estrutura.ligacoes,
                                          nos=tuple({**no, "papel": papeis.get(no["id"])} for no in vez.resultado.nos)), vez.hosts)
        return _Mapa({l["id"]: l for l in visao.ligacoes}, visao.tipos)

    @staticmethod
    def _muda(vez: _Vez, ensaiado: _Mapa, tira: list, nova: dict | None = None) -> dict:
        """O `sai` e o `entra` de um item (roadmap, 5.2): o que o ensaio muda em tudo o que a pessoa enxerga, e não só entre
        os nós do item. Quem perde a única ligação o funil liga a quem o alcança pela VLAN ou pela rede IP, ou a quem o mede
        (RD-18, RD-14, RD-21), e quem ganha uma perde essas: sem isso na camada de rascunho, a pessoa confirmaria o que
        a página não mostrou (RD-32). As ligações do próprio item (`tira` e `nova`) vêm primeiro. `ids` são os mesmos
        dois, só com os ids: é com eles que o confirmar confere se o mapa fica como foi desenhado (`_como_desenhou`). `tipos` é quem fica
        no mapa com outro tipo, e `leva`, o que uma pessoa já definiu e que a nova recebe (RD-36)."""
        # ponytail: a diferença é contra o resultado que está no ar, que é do último ciclo, e cada item é ensaiado sozinho.
        # No minuto em que o investigador troca as propostas, ou em que uma prova ou lembrança passa da idade (RD-20), ela
        # pode trazer ligação que não é do item; e dois itens que mexem no mesmo host só mostram o efeito dos dois juntos
        # quando o confirmar para no segundo e o refaz. Se pesar, ensaiar cada item sobre o que os anteriores deixam.
        antes, do_item = {l["id"] for l in vez.visao.ligacoes}, {*tira, *([nova["id"]] if nova else [])}
        saem = tira + sorted(antes - ensaiado.ligacoes.keys() - do_item)
        entram = ([nova] if nova else []) + [l for i, l in ensaiado.ligacoes.items() if i not in antes | do_item]
        de_hoje, dela = vez.visao.tipos, ensaiado.ligacoes.get(nova["id"], {}) if nova else {}
        return {"sai": saem, "entra": [{campo: l[campo] for campo in ("a", "porta_a", "b", "porta_b", "camada")} for l in entram],
                "ids": (set(saem), {l["id"] for l in entram}),
                "tipos": {i: tipo for i, tipo in ensaiado.tipos.items() if i in de_hoje and de_hoje[i] != tipo},
                "leva": dela.get("tecnologia") if dela.get("definido") and nova["id"] not in de_hoje else None}

    def _como_desenhou(self, vez: _Vez, item: dict, ensaiado: _Mapa, tira: list) -> None:
        """RD-32: só vira correção o que a página mostrou. O item foi desenhado sozinho, contra o mapa da hora da
        proposta, e é aplicado depois dos anteriores do rascunho, com a rede de agora. Só passa se o mapa ficar como ele
        desenhou: o de agora, sem as ligações que mostrou saindo, com as que mostrou entrando, e sem outra diferença.
        A que já saiu ou já entrou, por um item anterior ou pela rede, conta como feita. Se não, o item fica com o
        desenho de agora, e levanta `_Outro`."""
        antes, (saem, entram), agora = {l["id"] for l in vez.visao.ligacoes}, item["ids"], self._muda(vez, ensaiado, tira, item["nova"])
        if (ensaiado.ligacoes.keys() != (antes - saem) | entram
                or any(item[campo] != agora[campo] for campo in ("tipos", "leva"))):
            item.update(agora, tira=tira)
            item["texto"] = item["frase"] + _efeito(vez.visao, item, _Voz(vez.visao))
            raise _Outro

    def _decididas(self, vez: _Vez, antiga: dict | None, nova: dict | None, voz: _Voz) -> tuple[list, _Mapa]:
        """As decisões de pessoa (RD-28) que um item escreve e o mapa que o ensaio deu com elas, ou `_Nao` se o mapa não
        faria o que o item promete: entre os hosts do item sai a antiga, entra a nova, e mais nada muda. Conferido ao
        propor e, de novo, ao confirmar: a rede, a mesa e os outros mudam o mapa no meio."""
        decididas = {}
        if antiga:
            # RD-28: guarda as fontes que a ligação tem hoje, menos a `manual`. Decisão de pessoa não é fonte: com ela
            # guardada, a ligação nova de uma troca, que só tem a `manual`, ficaria fora do mapa sempre que casasse
            # com a antiga pelas portas (porta nula casa com qualquer uma), e a troca apagaria as duas.
            fontes = {p["fonte"] for p in antiga["provas"]}
            decididas[antiga["id"]] = {**antiga, "veredito": "rejeitada", "fontes": sorted(fontes - {"manual"})}
            # A `manual` também vem de `aceita` guardada com outro id, que o funil juntou a esta ligação (RD-15) e por
            # isso não está no mapa com o id dela. É rejeitada junto: sem isso a ligação ficaria no mapa, com 100.
            for d in banco.decisoes(self._con) if "manual" in fontes else ():
                casa = all(None in (d[porta], antiga[porta]) or d[porta] == antiga[porta] for porta in ("porta_a", "porta_b"))
                if (d["veredito"] == "aceita" and (d["a"], d["b"]) == (antiga["a"], antiga["b"]) and casa
                        and not vez.visao.ligacao(d["id"])):
                    decididas[d["id"]] = {**d, "veredito": "rejeitada", "fontes": []}
        if nova:
            # RD-15: prova sem porta se junta à ligação que o par já tem. A nova não nasceria: viraria aquela.
            ja_ha = None if nova["porta_a"] and nova["porta_b"] else next(
                (l["id"] for l in vez.visao.ligacoes if (l["a"], l["b"]) == (nova["a"], nova["b"])
                 and l["id"] not in (nova["id"], antiga and antiga["id"])), None)
            if ja_ha:
                raise _Nao(f"Esses hosts já têm ligação no mapa ({ja_ha}). Com porta não identificada, a nova se juntaria a ela: "
                           "informe a porta das duas pontas, ou corrija a que existe.")
            self._barrada(vez, nova, antiga, voz)
            decididas[nova["id"]] = {**nova, "veredito": "aceita", "fontes": []}
            definida = vez.resultado.definicoes.get(antiga["id"]) if antiga else None
            if definida:  # RD-36: a trocada é a mesma ligação, e leva o tipo que uma pessoa deu a ela
                ident = tipos.PREFIXO + nova["id"]
                decididas[ident] = {**nova, "id": ident, "veredito": definida["veredito"], "fontes": []}
        # O resto das junções só o funil sabe: a ligação que uma rejeição esconde, a que é feita de duas meias provas,
        # a porta que virou segmento. Entre os nós do item, as ligações têm de ficar exatamente as prometidas.
        pares = {(ligacao["a"], ligacao["b"]) for ligacao in (antiga, nova) if ligacao}
        prometidas = {l["id"] for l in vez.visao.ligacoes if (l["a"], l["b"]) in pares} - {antiga and antiga["id"]}
        prometidas |= {nova["id"]} if nova else set()
        ensaiado = self._ensaio(vez, {i: {**d, "autor": vez.id, "decidido_em": int(self._relogio())} for i, d in decididas.items()})
        depois = {i: l for i, l in ensaiado.ligacoes.items() if (l["a"], l["b"]) in pares}
        if depois.keys() != prometidas or (nova and all(p["fonte"] != "manual" for p in depois[nova["id"]]["provas"])):
            # A que uma pessoa tirou, e que a prova nova traria de volta no lugar da prometida: o caminho é desfazer.
            tiradas = [i for i in sorted(depois.keys() - prometidas)
                       if (self._decisao(vez, i) or {}).get("veredito") == "rejeitada"]
            if not tiradas:
                raise _Nao(_NAO_CUMPRE)
            correcao = self._de_quem(vez, tiradas[0])
            # Sem correção no diário, ela não aparece em lugar nenhum da tela: a recusa é que diz as portas.
            raise _Nao(_de_antes(depois[tiradas[0]], voz) if correcao is None else
                       "A ligação nova se juntaria a outra entre esses hosts, que uma pessoa tirou do mapa, e é essa que "
                       f"voltaria. Para tê-la de volta, desfaça a correção {correcao['n']} em Correções.")
        return list(decididas.values()), ensaiado

    def _barrada(self, vez: _Vez, nova: dict, antiga: dict | None, voz: _Voz) -> None:
        """RD-28: a ligação nova só tem a fonte `manual`. A rejeição que guarda essa fonte (a da mesa, sobre ligação que
        uma pessoa tinha criado) a deixaria fora do mapa, pela conta do próprio funil: recusa, com o caminho."""
        item = correlacao._orientar(Prova("manual", nova["a"], nova["a"], nova["porta_a"], nova["b"], nova["porta_b"], "",
                                          camada=nova["camada"]), False)[1]
        barra = next((d for d in banco.decisoes(self._con)
                      if d["veredito"] == "rejeitada" and d["id"] not in (nova["id"], antiga and antiga["id"])
                      and correlacao._rejeitada({**nova, "itens": [item]}, [d])), None)
        if barra:
            correcao = self._de_quem(vez, barra["id"])
            raise _Nao("Uma pessoa já rejeitou uma ligação entre esses hosts, e a decisão ainda vale "
                       f"(correção {correcao['n']}). Desfaça-a em Correções antes de propor esta." if correcao else _de_antes(barra, voz))

    def _principal(self, vez: _Vez, no: str) -> str:
        """RD-02: o mesmo IP em mais de um host é um equipamento só, e no mapa quem responde é a visão principal.
        Se a pessoa não enxerga a principal, a resposta é a do host que não existe (D-27): qualquer outra falaria dela."""
        self._em_dia(vez.leitura)
        if not self._enxerga(vez, (no,)):
            raise _Nao(_HOST_SUMIU)
        return "host:" + self._visoes.get(no[5:], (no[5:],))[0]

    def _rascunhar(self, vez: _Vez, item: dict, frase: str, voz: _Voz) -> str:
        """Põe o item no rascunho, no lugar do que já havia para o mesmo alvo: propor de novo é ter revisto (D-10).
        O item guarda a versão do diário que viu. Devolve o que dizer a quem pediu: `frase` é a do item, na voz dele."""
        sessao = vez.sessao
        item["texto"] = item["frase"] + _efeito(vez.visao, item, _Voz(vez.visao))
        velho = next((i for i in sessao.rascunho if i["alvo"] == item["alvo"]), None)
        if velho is None and len(sessao.rascunho) >= MAX_ITENS:
            raise _Nao(_CHEIO)
        sessao.itens += velho is None
        sessao.edicao += 1  # RF-06: `confirmar` só aplica a edição que a página mostrou
        item.update(n=velho["n"] if velho else sessao.itens, revisar=None, vista=banco.versao(self._con))
        sessao.rascunho = [item if i is velho else i for i in sessao.rascunho] if velho else [*sessao.rascunho, item]
        sessao.tocada_em = self._relogio()
        return f"No rascunho, item {item['n']}: {frase}{_efeito(vez.visao, item, voz)}. {_FALTA[voz.ia]}"

    # ---- Confirmar: o único lugar em que o rascunho vira decisão. Só o painel chega aqui. ----

    def _rever(self, vez: _Vez) -> None:
        """D-10: vale quem confirma primeiro. O item que viu o diário antes de outra pessoa escrever em uma chave
        dele (a mesma ligação ou a mesma porta) fica para revisão, e o dono é avisado na conversa. É a cada pedido dele, com o que
        ele enxerga nessa hora: a escrita com uma ponta oculta não avisa nem prende (D-27), porque diria que há alguém ali."""
        sessao, versao = vez.sessao, banco.versao(self._con)
        if versao == sessao.revista:
            return
        sessao.revista = versao  # alguém escreveu no diário, pela conversa ou pela mesa
        abertos = [item for item in sessao.rascunho if item["revisar"] is None]
        escritas = banco.escritas_desde(self._con, min(item["vista"] for item in abertos)) if abertos else ()
        for item in abertos:
            antes = next((e for e in escritas if e["versao"] > item["vista"] and e["autor"] != vez.id
                          and item["chaves"] & set(e["chaves"]) and self._da_vista(vez, e)), None)
            if antes:
                item["revisar"] = {"por": self._quem(antes["autor"], antes["nome"]), "em": antes["em"]}
                self._falar(sessao, "agente", f"{item['revisar']['por']} decidiu antes no mesmo lugar do item {item['n']} do "
                            "seu rascunho, que ficou para revisão. Veja o mapa e proponha de novo, se ainda fizer sentido.")

    def _confirmar(self, vez: _Vez, edicao: int) -> None:
        sessao, agora = vez.sessao, int(self._relogio())
        if not sessao.rascunho:
            return self._falar(sessao, "agente", _VAZIO)
        if sessao.pensando or edicao != sessao.edicao:
            # RF-06: a IA do painel ou o cliente MCP pôs ou trocou item depois do que a página mostrou, ou a IA ainda
            # pode pôr. O que a pessoa não viu não vira correção: a resposta leva o rascunho de agora, e ela confirma
            # de novo.
            return self._falar(sessao, "agente", _ESPERE if sessao.pensando else _MUDOU)
        aplicar = [item for item in sessao.rascunho if not item["revisar"]]
        for item in aplicar:
            # Cada item é conferido contra o mapa de agora: o que o anterior deixou, e com as decisões da mesa e as
            # propostas do investigador que o último ciclo ainda não tinha visto.
            self._coletor.refazer()
            vez = _Vez(vez.usuario, sessao, self._coletor.resultado, self._coletor.leitura)
            try:
                frase = self._aplicar(vez, item, agora)
            except _Outro:
                # RD-32: o que a pessoa não viu não vira correção. O que já foi aplicado fica, o item espera com o desenho
                # de agora, e os seguintes esperam com ele: o Confirmar seguinte leva a edição nova.
                sessao.edicao += 1
                seguintes = ", nem os que vêm depois dele" * (item is not aplicar[-1])
                self._falar(sessao, "agente", _OUTRO_DESENHO.format(item["n"], seguintes))
                break
            except _Nao as e:  # a rede mudou desde a proposta
                frase = f"O item {item['n']} saiu do rascunho sem ser aplicado. {e}"
            # Sai do rascunho um a um: se o banco falhar no meio, o que já virou correção não é aplicado de novo.
            sessao.rascunho = [outro for outro in sessao.rascunho if outro is not item]
            self._falar(sessao, "agente", frase)
        para_revisao = sum(bool(item["revisar"]) for item in sessao.rascunho)
        if para_revisao:
            self._falar(sessao, "agente", f"Itens que ficaram para revisão, sem ser aplicados: {para_revisao}.")

    def _aplicar(self, vez: _Vez, item: dict, agora: int) -> str:
        """Um item do rascunho → uma correção do diário (RD-31). Devolve a frase do que foi feito. Antes de gravar, o
        item é ensaiado de novo, com o mapa e as decisões de agora: se não cumpre mais o que promete, `_Nao`; se cumpre
        e o mapa não ficaria como ele desenhou, `_Outro` (`_como_desenhou`)."""
        if item["tipo"] == "desfazer":
            correcao = self._correcao(vez, item["correcao"])
            if correcao is None or correcao["desfeita_em"] is not None:
                raise _Nao(_SEM_CORRECAO)
            self._como_desenhou(vez, item, *self._volta(vez, correcao))
            ficaram = sum(self._correcao(vez, n) is not None for n in banco.herdeiras(self._con, item["correcao"]))
            banco.desfazer(self._con, item["correcao"], vez.id, vez.nome, agora)
            return f"Correção {item['correcao']} desfeita." + (
                f" Decisões dela que ficaram como estão, porque outra correção decidiu de novo depois: {ficaram}." if ficaram else "")
        if item["tipo"] == "definir":
            guardada, no = item["guardada"], item["guardada"]["a"]
            if no != guardada["b"]:
                alvo = vez.visao.ligacao(guardada["id"].removeprefix(tipos.PREFIXO))
            else:  # o host saiu do mapa, ou quem responde pelo equipamento passou a ser outro (RD-02)
                alvo = _do_host(no) if no in vez.visao.nomes and self._principal(vez, no) == no else None
            if alvo is None:
                raise _Nao(_SAIU_DO_MAPA if no != guardada["b"] else _HOST_SUMIU)
            agora_ = self._definicao(vez, alvo, guardada["veredito"])
            texto = agora_["frase"] + _efeito(vez.visao, agora_, _Voz(vez.visao))
            if texto != item["texto"]:  # RD-32: o tipo de hoje já não é o que a pessoa leu
                item.update(agora_, texto=texto)
                raise _Outro
            numero = banco.corrigir(self._con, "decisao", item["frase"], [guardada], item["chaves"], vez.id, vez.nome, agora)
            return f"Correção {numero} aplicada: {item['frase']}."
        if item["tipo"] == "associar":
            no = item["no"]
            if no not in vez.visao.nomes or self._principal(vez, no) != no:
                raise _Nao(_HOST_SUMIU)
            self._associacao(vez, no, item["porta"], item["novos"])  # recusa se outra pessoa já associou o mesmo no meio
            numero = banco.corrigir(self._con, "decisao", item["frase"], item["guardadas"], item["chaves"], vez.id, vez.nome, agora)
            return f"Correção {numero} aplicada: {item['frase']}."
        nova, antiga = item["nova"], None
        if item["tira"]:
            antiga = vez.visao.ligacao(item["tira"][0])
            if antiga is None:
                raise _Nao(_SAIU_DO_MAPA)
        if nova and not ({nova["a"], nova["b"]} <= vez.visao.nomes.keys() and self._enxerga(vez, (nova["a"], nova["b"]))):
            raise _Nao(_HOST_SAIU)
        decididas, ensaiado = self._decididas(vez, antiga, nova, _Voz(vez.visao))
        self._como_desenhou(vez, item, ensaiado, item["tira"])
        chaves = item["chaves"] | {d["id"] for d in decididas}  # com as `aceita` de outro id que saem junto
        numero = banco.corrigir(self._con, item["tipo"], item["frase"], decididas, chaves, vez.id, vez.nome, agora)
        return f"Correção {numero} aplicada: {item['frase']}."

    # ---- O laço com a IA (D-04, D-09). ----

    def _pelo_mcp(self, usuario: dict, nome, argumentos, para_ia: bool = False) -> tuple[str, bool]:
        """D-04: o botão, a IA do painel e o cliente de fora chamam as ações pelo mesmo `tools/call`, que confere a
        lista fechada e os tipos. Aqui na era nova, em que argumento torto volta como texto."""
        versao = mcp.NOVAS[-1]
        pedido = {"jsonrpc": "2.0", "id": 0, "method": "tools/call",
                  "params": {"name": nome, "arguments": argumentos, "_meta": {mcp.META_VERSAO: versao}}}
        cabecalhos = {"MCP-Protocol-Version": versao, "Mcp-Method": "tools/call", "Mcp-Name": nome}
        corpo = mcp.atender(pedido, cabecalhos, lambda n, a: self.executar(usuario, n, a, para_ia))[1]
        if "error" in corpo:
            return _FORA_DA_LISTA, True
        return corpo["result"]["content"][0]["text"], corpo["result"]["isError"]

    def _resta(self, usuario: dict) -> int:
        """Os tokens que este usuário ainda pode gastar hoje na conversa: o que resta da conta do dia e, para quem não
        é Super Admin, da parte dele (`PARTE_COMUM`). Sem a parte, um usuário comum sozinho zerava a conta, e o
        investigador parava até o dia virar."""
        # A conta do dia (UTC) é a do investigador, no banco (feature 005, RF-08). Relida a cada minuto: a consulta do
        # painel, a cada 3 s, não vai ao banco por ela.
        agora = self._relogio()
        if self._conta is None or not 0 <= agora - self._conta[0] <= 60 or int(agora) // 86400 != int(self._conta[0]) // 86400:
            self._conta = (agora, banco.tokens_desde(self._con, int(agora) // 86400 * 86400))
        resta = self._tokens_dia - self._conta[1]
        if not usuario["super"]:
            dia, gasto = self._gastos.get(usuario["id"], (0, 0))
            resta = min(resta, self._tokens_dia // PARTE_COMUM - gasto * (dia == int(agora) // 86400))
        return resta

    def _situacao(self, usuario: dict) -> str:
        """O `ia` do estado: o provedor em uso, `nenhum`, `limite` (os tokens do dia, ou a parte deste usuário,
        acabaram) ou `indisponivel` (a última pergunta falhou)."""
        # Com CLI, só o Super Admin fala: a assinatura é de uma pessoa, a que instalou. A do Claude foi conferida sem ferramenta
        # (016); a do Codex ainda não, e a fala vai crua para ela (pergunta da 005 em BANCADA.md).
        if self._provedor is None or (isinstance(self._provedor, ia.Cli) and not usuario["super"]):
            return "nenhum"
        if self._resta(usuario) <= 0:
            return "limite"
        return "indisponivel" if self._falhou else self._provedor.nome

    def _dizer(self, vez: _Vez, texto, assunto) -> None:
        """Guarda a fala e, se houver IA livre, põe a pergunta em outra linha de execução (D-09): o pedido volta na
        hora, com `pensando`, e a resposta chega pela consulta."""
        if not isinstance(texto, str) or not 0 < len(texto) <= MAX_FALA:
            raise Recusa("texto fora do tamanho")
        fala = "".join(c for c in texto if c.isprintable() or c == "\n").strip()
        if not fala:
            raise Recusa("texto vazio")
        sessao = vez.sessao
        antes = [m for m in sessao.mensagens if m["de"] != "agente"][-HISTORIA:]
        self._falar(sessao, "pessoa", fala)
        situacao = self._situacao(vez.usuario)
        ligou = any(a["usuario"] == vez.id and a["usado_em"] and a["expira_em"] > self._relogio() for a in self._acessos)
        motivo = ((_AGENTE_DA_PESSOA if ligou else _SEM_IA) if self._provedor is None else _CLI_SO_SUPER if situacao == "nenhum" else _UM_POR_VEZ if sessao.pensando
                  else _LIMITE if situacao == "limite" else _OCUPADA if self._turnos >= TURNOS else "")
        if motivo:
            return self._falar(sessao, "agente", motivo)
        # O material é montado agora, com a trava na mão: o assunto explicado, o rascunho, as últimas falas e a de
        # agora. Só o que saiu da rede vai entre os delimitadores de dado (RD-27). Resultado de botão fica de fora da
        # história: é texto da rede sem higienizar.
        dados = f"{self._na_tela(vez, assunto, self._voz(vez, True))}\n\npode_corrigir: {'sim' if vez.corrige else 'não'}"
        historia = "\n".join(f"{m['de']}: {m['texto']}" for m in antes) or "(a conversa começa agora)"
        material = f"{investigador._dados(dados)}\n\nConversa até aqui:\n{historia}\n\n{FALA}\n{fala}"
        sessao.pensando, self._turnos = True, self._turnos + 1
        # O assunto vai junto: a pessoa pode clicar em outra ligação com a IA pensando, e "essa" é a da fala.
        threading.Thread(target=self._turno, args=({**vez.usuario, "assunto": assunto}, sessao, material, sessao.conversa,
                                                   self._resta(vez.usuario)), daemon=True).start()

    def _na_tela(self, vez: _Vez, assunto, voz: _Voz) -> str:
        """O que a pessoa tem na tela: o assunto, explicado, e o rascunho. É o material da IA do painel e o que o agente de fora
        recebe quando ela diz "essa ligação". Para a própria pessoa, o rascunho é a frase de cada item."""
        explicado = "nenhum"
        if assunto:
            try:
                explicado = self._explicar_ligacao(vez, assunto if "ligacao" in assunto else {"host": f"host:{assunto['host']}"}, voz)
            except _Nao as e:
                explicado = str(e)
        if not voz.ia:
            itens = "\n".join(f"{item['n']}. {item['texto']}" for item in vez.sessao.rascunho) or _VAZIO
            return f"assunto:\n{explicado}\n\nrascunho:\n{itens}"
        rascunho = [{"n": item["n"], "tipo": item["tipo"], "para_revisar": bool(item["revisar"]), **self._alvo(item),
                     **({"correcao": item["correcao"]} if item["tipo"] == "desfazer" else {
                         "sai": item["sai"], "entra": [{**e, "a": voz.no(e["a"]), "b": voz.no(e["b"]),
                                                         **{porta: e[porta] and voz.t(e[porta]) for porta in ("porta_a", "porta_b")}}
                                                        for e in item["entra"]]})} for item in vez.sessao.rascunho]
        return f"assunto:\n{explicado}\n\nrascunho: {json.dumps(rascunho, ensure_ascii=False)}"

    def _turno(self, usuario: dict, sessao: Sessao, material: str, partida: int, orcamento: int) -> None:
        """A linha de execução de uma pergunta. A trava do servidor só é pega para executar uma ação e, no fim, para
        guardar a resposta e o gasto: nunca durante a chamada à IA, que pode levar minutos. `partida` é o número da
        conversa em que a pergunta foi feita; `orcamento`, os tokens que o turno pode gastar."""
        def executar(nome, argumentos, para_ia=True) -> tuple[str, bool]:
            with self._trava:  # com o que a página disse da pessoa por último: ela pode ter saído do grupo, ou perdido um host, no meio
                return self._pelo_mcp({**sessao.usuario, "assunto": usuario["assunto"]}, nome, argumentos, para_ia)

        falas, gasto, falhou = [("agente", _IA_FALHOU)], [0], True
        try:
            falas, falhou = self._perguntar(material, executar, gasto, orcamento), False
        except ia.ErroIA as e:  # o texto do ErroIA é escrito pelo agente, sem nada do provedor: pode ir para o log
            log.warning("conversa: a IA não respondeu (%s)", e)
            falas = [("agente", _POR_QUE.get(e.status, _IA_FALHOU))]
        except Exception as e:  # o texto do erro pode trazer nome vindo da rede (RD-26): só o tipo e o lugar
            onde = traceback.extract_tb(e.__traceback__)[-1]
            log.error("conversa falhou (%s em %s:%d)", type(e).__name__, os.path.basename(onde.filename), onde.lineno)
        with self._trava:
            for de, texto in falas if sessao.conversa == partida else ():  # depois de `nova`, a resposta é da conversa apagada
                self._falar(sessao, de, texto)
            sessao.pensando, self._turnos, self._falhou = False, self._turnos - 1, falhou
            if gasto[0] > 0:
                agora = int(self._relogio())
                dia, dele = self._gastos.get(usuario["id"], (0, 0))
                self._gastos[usuario["id"]] = (agora // 86400, gasto[0] + dele * (dia == agora // 86400))
                try:  # o gasto entra na conta do dia, a mesma do investigador: no banco, que vale depois de reiniciar
                    chave = f"conversa:{agora // 86400}"
                    ate_aqui = int((banco.cache_ler(self._con, chave) or {}).get("tokens") or 0)
                    banco.cache_gravar(self._con, chave, {"tokens": ate_aqui + gasto[0]}, agora)
                except sqlite3.Error as e:
                    log.error("banco falhou (%s): o gasto da conversa ficou fora da conta do dia", type(e).__name__)
                self._conta = None
                if self._detetive:
                    self._detetive.gastar(gasto[0])

    def _perguntar(self, material: str, executar, gasto: list, orcamento: int) -> list:
        """Uma fala → as mensagens que entram na conversa, [(de, texto)]. Com ferramentas, o laço de até 6 passos, que
        para antes se gastar `orcamento` tokens; sem elas (CLI, ou provedor que as recusou), até 3 ações pedidas na resposta. Se
        todas só leem, o que elas acharam volta para a IA, em mais uma pergunta: é assim que ela acha o item e depois o associa. `gasto[0]` soma os tokens, e vale mesmo se a IA falhar no meio."""
        provedor, sistema = self._provedor, self._prompts["conversa"]
        if provedor.com_ferramentas:
            mensagens = [{"role": "system", "content": sistema}, {"role": "user", "content": material}]
            try:
                for _ in range(PASSOS):
                    mensagem, tokens = provedor.conversar(mensagens, self._ferramentas)
                    gasto[0] += tokens
                    chamadas = mensagem.get("tool_calls")
                    if not isinstance(chamadas, list) or not chamadas:
                        resposta = mensagem.get("content")
                        return [("ia", resposta)] if isinstance(resposta, str) and resposta.strip() else [("agente", _IA_MUDA)]
                    chamadas = chamadas[:ia.CHAMADAS_POR_PASSO]
                    mensagens.append({"role": "assistant", "content": mensagem.get("content"), "tool_calls": chamadas})
                    for chamada in chamadas:
                        mensagens.append({"role": "tool", "content": ia._chamada(chamada, executar)[0],
                                          "tool_call_id": chamada.get("id") if isinstance(chamada, dict) else None})
                    if gasto[0] >= orcamento:  # como no investigador (`ia.resolver`): o que já foi proposto fica
                        return [("agente", _LIMITE)]
                return [("agente", _SEM_PASSOS)]
            except ia.SemFerramentas as e:
                provedor.com_ferramentas = False  # daqui em diante, uma pergunta só
                log.warning("%s: %s; a conversa segue sem ferramentas", provedor.nome, e)
        for falta in reversed(range(PERGUNTAS)):
            resposta, tokens = provedor.perguntar(sistema, material, self._prompts["esquema conversa"])
            gasto[0] += tokens
            fala, chamadas = resposta.get("resposta"), resposta.get("chamadas")
            chamadas = [(c.get("nome"), c.get("argumentos")) if isinstance(c, dict) else (None, None)
                        for c in (chamadas if isinstance(chamadas, list) else [])[:CHAMADAS]]
            if not (falta and chamadas and gasto[0] < orcamento and all(nome in SO_LEEM for nome, _ in chamadas)):
                break
            for nome, argumentos in chamadas:
                material += f"\n\nVocê já leu, com `{nome}`:\n{executar(nome, argumentos)[0]}"
        falas = [("ia", fala)] if isinstance(fala, str) and fala.strip() else []
        # O resultado do que ela pediu por último ela não vê: vai para a pessoa, como mensagem do agente, pela visão dela.
        falas += [("agente", executar(nome, argumentos, False)[0]) for nome, argumentos in chamadas]
        return falas or [("agente", _IA_MUDA)]
