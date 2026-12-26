# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mesa de investigação (feature 006): as cinco superfícies em A2UI 1.0 e as ações de quem decide. O contrato com o
navegador é `_reversa_forward/006-mesa-a2ui/catalogo.md`. Quem monta a interface é este código, nunca a IA: texto
da rede e da IA entra só como valor do `dataModel`, lido por `@path` (RD-27). As decisões vão para o SQLite por
`banco`, com o id do usuário e a hora, e o ciclo seguinte as relê."""
import re
import secrets
import time

from . import banco, coleta, correlacao, estado, investigador
from .provas import BASE, DESENHO, ordem

SUPERFICIE = "mesa"
PADRAO = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
PROPRIO = "urn:topologia-viva:catalogo:v1"
SUPERFICIES = ("dossie", "fila", "conflito", "escada", "mapas")
# action.name → só Super Admin? A mesma tabela do portão (topology/PortaoMesa.php).
ACOES = {"aceitar_ligacao": True, "rejeitar_ligacao": True, "pular_ligacao": True, "resolver_conflito": True,
         "aceitar_mapa": True, "salvar_mapa": True, "apagar_mapa": True, "abrir_dossie": False}
MAX_NOMES = 6  # hosts citados pelo nome em cada mapa da superfície `mapas`
MAX_HOSTS = 500  # de um mapa criado na página, escolhidos a dedo
MAX_TAGS, MAX_TEXTO_DA_TAG = 20, 255  # feature 014: as tags de um mapa criado, e o tamanho do nome e do valor no Zabbix
_LIGACAO = re.compile(r"lig:[0-9a-f]{12}")
# RD-30: o mapa criado na página, e os que a mesa guarda e deixa apagar (o criado e o recorte da IA aceito).
_MAPA_MANUAL = re.compile(r"manual:[0-9a-f]{12}")
_MAPA_GUARDADO = re.compile(r"(?:manual|ia):[0-9a-f]{12}")
_HOSTID = re.compile(r"[0-9]{1,20}")

# A mesma frase para a ligação que não existe e para a que este usuário não enxerga (RF-08).
_SUMIU = "Esta ligação não está mais no mapa: ela pode ter sido rejeitada, ou a rede mudou desde a última leitura."
_JA_DECIDIDA = "A ligação já tinha sido decidida em outra tela."
_JA_RESOLVIDO = "Este conflito já tinha sido resolvido em outra tela."
_SO_QUEM_DECIDE = "proposta do investigador de IA; o motivo só aparece para o Super Admin"
_SEM_O_NOME_DO_MAPA = "mapa do Zabbix"
# O texto destas fontes é livre, e o usuário comum lê a frase fixa no lugar dele (RF-08). As frases são as mesmas do
# dossiê da 003 (`FONTES`, em `topology/FiltroPermissao.php`).
_RESERVADO = {"ia": _SO_QUEM_DECIDE, "mapa": _SEM_O_NOME_DO_MAPA}
# Feature 004, tabela dos degraus: o que a tela diz em cada um.
_PASSO = {
    "aplicar_snmp": "Vincular o template {template}.",
    "aguardar_coleta": "Aguardar a próxima coleta e conferir o item no Zabbix.",
    "liberar_mib": "Ligar o LLDP no equipamento ou liberar a MIB LLDP na visão SNMP.",
    "outra_ponta": "Ligar o LLDP na outra ponta do enlace, ou ver se há um switch de terceiro no meio.",
    "roteador": "Vincular o template de SNMP do fabricante no equipamento da torre, não no rádio.",
    "ssh": "Vincular o template {template} e preencher as macros.",
    "formato_desconhecido": "Aguardar o investigador ou informar o formato da saída.",
    "tag": "Declarar o vizinho com a tag nt:uplink=<host>:<porta>.",
    "cego": "Resolver o proxy antes de tudo.",
}


# O fabricante como a pessoa o lê: as chaves de `coleta.fabricante`.
_MARCA = {"huawei": "Huawei", "mikrotik": "MikroTik", "datacom": "Datacom", "ubiquiti": "Ubiquiti", "outro": "Outro fabricante"}


class Recusa(Exception):
    """Pedido fora do contrato, ou que este perfil não pode: vira `400 pedido_invalido`. O portão do PHP já barra
    os dois; esta é a segunda conferência (RF-08)."""


def _dono(no: str) -> str | None:
    """O hostid que precisa ser visível para o nó aparecer: o próprio host, ou o dono do segmento."""
    return no.split(":", 2)[1] if no.startswith(("host:", "segmento:")) else None


def le_prova(de: str, a: str, b: str, hosts) -> bool:
    """RF-08: quem enxerga as duas pontas e só estes hosts (None é todos) lê uma prova que `de` forneceu?"""
    return hosts is None or de in (a, b, "servidor") or _dono(de) in hosts


def _outra(ligacao: dict, no: str) -> str:
    return ligacao["b"] if ligacao["a"] == no else ligacao["a"]


def _disputas(ligacoes) -> dict:
    """RD-17: (nó, porta física) → as ligações que saem dela, quando apontam para hosts diferentes. Só host conta
    como alvo, como em `correlacao._ligar`."""
    da_porta = {}
    for ligacao in ligacoes:
        if ligacao["camada"] == "fisica" and ligacao["a"].startswith("host:") and ligacao["b"].startswith("host:"):
            for no, porta in ((ligacao["a"], ligacao["porta_a"]), (ligacao["b"], ligacao["porta_b"])):
                if porta:
                    da_porta.setdefault((no, porta), []).append(ligacao)
    return {ponta: lista for ponta, lista in da_porta.items() if len({_outra(l, ponta[0]) for l in lista}) > 1}


class Visao:
    """O resultado como este usuário o enxerga (RF-08), pelas regras de `topology/FiltroPermissao.php`: ligação com
    ponta oculta some; prova fornecida por nó oculto sai, e a ligação que ficar sem prova sai junto; a marca de
    conflito, com os 20 pontos dela (RD-15), só fica se a outra versão da porta também ficou. O motivo da IA é
    texto livre e pode citar um terceiro host, e o nome do sysmap é de um objeto com permissão própria, que o
    agente não conhece: só o Super Admin os lê. A vizinhança que só um segmento oculto explica é, para este usuário, não
    identificada, e a LAN-to-LAN com um host oculto em uma das portas que a guarda conferiu, também (RD-35). `hosts` None é o Super Admin, que vê tudo."""

    def __init__(self, resultado, hosts=None):
        def passa(no: str) -> bool:
            return hosts is None or _dono(no) is None or _dono(no) in hosts

        self.nomes = {no["id"]: no["nome"] for no in resultado.nos if passa(no["id"])}
        self._papeis = {no["id"]: no.get("papel") for no in resultado.nos if passa(no["id"])}
        self.ligacoes = list(resultado.ligacoes)
        if hosts is None:
            return
        # No Zabbix 8.0 o proxy tem permissão, que o agente não conhece: para quem não é Super Admin, ele vai sem nome.
        self.nomes |= {no: "Proxy" for no in self.nomes if no.startswith("proxy:")}
        # O estado do ponto desenhado junta o de todos os ligados nele (RD-22). Para quem não enxerga todos ele é
        # desconhecido, e a ligação só diz o que o host à vista diz.
        estados = {no["id"]: no["estado"] for no in resultado.nos}
        parciais = {l["b"] for l in resultado.ligacoes if f":{DESENHO}" in l["b"] and not passa(l["a"])}
        visiveis = []
        for ligacao in resultado.ligacoes:
            pontas = (ligacao["a"], ligacao["b"])
            provas = [{**p, "texto": _RESERVADO.get(p["fonte"], p["texto"])} for p in ligacao["provas"]
                      if le_prova(p["de"], *pontas, hosts)]
            provas = [p for n, p in enumerate(provas) if p not in provas[:n]]  # a frase fixa repetida contaria os mapas
            if all(map(passa, pontas)) and any(no.startswith("host:") for no in pontas) and provas:
                if ligacao["b"] in parciais:
                    agora = estado.da_ligacao(estados[ligacao["a"]], "desconhecido", False)
                    ligacao = {**ligacao, "estado": agora, "epicentro": agora == "queda"}
                # RD-35: sem enxergar todos os vistos nas portas, não é LAN-to-LAN; sem enxergar nenhum dos segmentos, não é identificada.
                sem_guarda = "definido" not in ligacao and not all(map(passa, ligacao.get("vistos", ())))
                if (sem_guarda or ("tecnologia" not in ligacao and ligacao.get("segmentos"))) and not any(map(passa, ligacao.get("segmentos", ()))):
                    ligacao = {**ligacao, "tecnologia": "nao_identificada"}
                elif sem_guarda:
                    ligacao = {campo: v for campo, v in ligacao.items() if campo != "tecnologia"}
                visiveis.append({**{campo: v for campo, v in ligacao.items() if campo not in ("segmentos", "vistos")}, "provas": provas})
        disputadas = _disputas(visiveis)
        self.ligacoes = [
            ligacao if not ligacao["conflito"] or any(
                ponta in disputadas for ponta in ((ligacao["a"], ligacao["porta_a"]), (ligacao["b"], ligacao["porta_b"])))
            else _sem_conflito(ligacao) for ligacao in visiveis]

    @property
    def tipos(self) -> dict:
        """RD-34 e RD-35: {id do nó ou da ligação: o tipo dele, ou None se não se sabe}."""
        return {**self._papeis, **{ligacao["id"]: ligacao.get("tecnologia") for ligacao in self.ligacoes}}

    def nome(self, no: str) -> str:
        return self.nomes.get(no, "?")

    def ligacao(self, ident: str) -> dict | None:
        return next((ligacao for ligacao in self.ligacoes if ligacao["id"] == ident), None)


def _sem_conflito(ligacao: dict) -> dict:
    """A ligação sem a marca de conflito e com os 20 pontos de volta; `manual` é sempre 100 e não perdeu nenhum."""
    confianca = ligacao["confianca"] if ligacao["confianca"] >= 100 else min(99, ligacao["confianca"] + 20)
    veredito = "confirmada" if confianca >= 80 else "provavel" if confianca >= 50 else "presumida"
    return {**ligacao, "conflito": False, "confianca": confianca, "veredito": veredito}


# ---- Peças do A2UI. Literal só para rótulo fixo, escrito aqui; o resto vai por `_de` (regra 5 do catálogo). ----

def _de(caminho: str) -> dict:
    return {"@path": caminho}


def _texto(ident: str, texto, **mais) -> dict:
    return {"id": ident, "component": "Text", "text": texto, **mais}


def _proprio(ident: str, componente: str, **propriedades) -> dict:
    """Componente do catálogo próprio: toda propriedade é um caminho do `dataModel`."""
    return {"id": ident, "component": componente, "@catalogId": PROPRIO,
            **{nome: _de(caminho) for nome, caminho in propriedades.items()}}


def _botao(ident: str, rotulo, acao: str, contexto: dict, **mais) -> list:
    """Um `Button` e o `Text` dele. O contexto nunca é vazio: o portão recusaria (regra 7)."""
    return [{"id": ident, "component": "Button", "child": ident + "_texto",
             "action": {"event": {"name": acao, "context": contexto}}, **mais},
            _texto(ident + "_texto", rotulo)]


def _tela(filhos: list, componentes: list, dados: dict, aviso: str = "") -> list:
    """Regra 1 do catálogo: sempre a tela inteira, apagando a anterior. `filhos` são os ids que ficam na raiz, um
    embaixo do outro; o `aviso`, se houver, vai no começo. Só com o aviso, é a tela que explica (fila vazia,
    ligação já decidida)."""
    if aviso:
        filhos, componentes = ["aviso", *filhos], [_texto("aviso", _de("/aviso")), *componentes]
        dados = {"aviso": aviso, **dados}
    raiz = {"id": "root", "component": "Column", "children": filhos}
    return [{"version": "1.0", "deleteSurface": {"surfaceId": SUPERFICIE}},
            {"version": "1.0", "createSurface": {"surfaceId": SUPERFICIE, "catalogId": PADRAO,
                                                  "components": [raiz, *componentes], "dataModel": dados}}]


# ---- Os objetos dos três componentes próprios (seção 3 do catálogo). ----

def _cartao(visao: Visao, ligacao: dict) -> dict:
    return {"id": ligacao["id"], "nome_a": visao.nome(ligacao["a"]), "porta_a": ligacao["porta_a"],
            "nome_b": visao.nome(ligacao["b"]), "porta_b": ligacao["porta_b"], "camada": ligacao["camada"],
            "transporte": list(ligacao["transporte"]), **({"tecnologia": ligacao["tecnologia"]} if "tecnologia" in ligacao else {}),
            "estado": ligacao["estado"], "epicentro": ligacao["epicentro"],
            "confianca": ligacao["confianca"], "veredito": ligacao["veredito"], "conflito": ligacao["conflito"]}


def _pesadas(ligacao: dict, provas=None) -> list:
    """As provas com o peso de cada uma: a base da fonte (RD-14). A da `ia` é só o teto: na ligação que só ela
    sustenta, o peso é a confiança que a proposta trouxe, sem o desconto do conflito (RD-15)."""
    so_ia = all(p["fonte"] == "ia" for p in ligacao["provas"])
    da_ia = min(BASE["ia"], ligacao["confianca"] + 20 * ligacao["conflito"]) if so_ia else BASE["ia"]
    return [{"fonte": p["fonte"], "peso": da_ia if p["fonte"] == "ia" else BASE[p["fonte"]], "texto": p["texto"]}
            for p in (ligacao["provas"] if provas is None else provas)]


def _pratos(visao: Visao, ligacao: dict) -> tuple[dict, dict]:
    """Cada prato é uma ponta: as provas que ela forneceu (`prova.de`). A do dono de um segmento pesa no lado do
    segmento; qualquer outra fica no prato da ponta `a`."""
    a, b = ligacao["a"], ligacao["b"]
    de_b = [p for p in ligacao["provas"]
            if p["de"] == b or (p["de"] != a and b.startswith("segmento:") and _dono(b) == _dono(p["de"]))]
    de_a = [p for p in ligacao["provas"] if p not in de_b]
    return ({"titulo": visao.nome(a), "provas": _pesadas(ligacao, de_a)},
            {"titulo": visao.nome(b), "provas": _pesadas(ligacao, de_b)})


def _vizinhanca(visao: Visao, ligacao: dict, marca: str) -> dict:
    """Um salto ao redor da ligação, só com o que a visão do usuário tem (RF-08). `marca` é `foco`, para a ligação
    que já existe, ou `proposta`. Um traço por par de nós, e as pontas em foco vêm primeiro. Proxy e servidor não
    dão passagem, como em `correlacao._ao_redor`: senão o dossiê de um órfão traria todos os órfãos do proxy."""
    pontas, pares = (ligacao["a"], ligacao["b"]), {}
    centro = [no for no in pontas if not no.startswith(("proxy:", "servidor"))]
    for outra in visao.ligacoes:
        if outra["a"] in centro or outra["b"] in centro:
            par = (outra["a"], outra["b"])
            pares[par] = pares.get(par, False) or outra["id"] == ligacao["id"]
    ao_redor = sorted({no for par in pares for no in par} - set(pontas), key=ordem)
    return {"nos": [{"id": no, "nome": visao.nome(no)} for no in (*pontas, *ao_redor)],
            "ligacoes": [{"a": a, "b": b, **({marca: True} if em_foco else {})}
                         for (a, b), em_foco in sorted(pares.items(), key=lambda par: (not par[1], par[0]))]}


# ---- As superfícies. ----

def _dossie(visao: Visao, ident: str) -> list:
    """RF-01: a ligação explicada."""
    ligacao = visao.ligacao(ident)
    if ligacao is None:
        return _tela([], [], {}, _SUMIU)
    prato_a, prato_b = _pratos(visao, ligacao)
    return _tela(
        ["titulo", "cartao", "rotulo_provas", "balanca", "rotulo_vizinhanca", "vizinhanca"],
        [_texto("titulo", "Dossiê da ligação"),
         _proprio("cartao", "CartaoLigacao", ligacao="/ligacao"),
         _texto("rotulo_provas", "Provas de cada ponta", variant="caption"),
         _proprio("balanca", "BalancaDeProvas", prato_a="/prato_a", prato_b="/prato_b"),
         _texto("rotulo_vizinhanca", "Vizinhança de um salto", variant="caption"),
         _proprio("vizinhanca", "MiniVizinhanca", nos="/vizinhanca/nos", ligacoes="/vizinhanca/ligacoes")],
        {"ligacao": _cartao(visao, ligacao), "prato_a": prato_a, "prato_b": prato_b,
         "vizinhanca": _vizinhanca(visao, ligacao, "foco")})


def _fila(visao: Visao, decididas, depois: str | None = None, aviso: str = "") -> list:
    """RF-02: uma proposta da IA por vez. A ordem é a de `investigador.fila_de_decisao`; `depois` é a ligação que
    acabou de ser decidida ou pulada, e a tela traz a seguinte. O resultado só muda no ciclo seguinte: até lá,
    quem tira da fila a ligação decidida é `decididas`, as decisões que ele ainda não viu."""
    todas = investigador.fila_de_decisao(visao)
    ids = [ligacao["id"] for ligacao in todas]
    pendentes = [ligacao for ligacao in todas if ligacao["id"] not in decididas]
    seguintes = [ligacao for ligacao in todas[ids.index(depois) + 1 if depois in ids else 0:]
                 if ligacao["id"] not in decididas]
    if not seguintes:
        fim = (f"Fim da fila. Propostas que ficaram sem decisão: {len(pendentes)}. Abra a fila de novo para revê-las."
               if pendentes else "Não há propostas esperando decisão.")
        return _tela([], [], {}, f"{aviso} {fim}".strip())
    ligacao = seguintes[0]
    contexto, (prato_a, prato_b) = {"id": ligacao["id"]}, _pratos(visao, ligacao)
    return _tela(
        ["posicao", "cartao", "rotulo_motivo", "motivo", "acoes", "balanca", "vizinhanca", "ver_dossie"],
        [_texto("posicao", _de("/posicao"), variant="caption"),
         _proprio("cartao", "CartaoLigacao", ligacao="/ligacao"),
         _texto("rotulo_motivo", "Motivo do investigador", variant="caption"),
         _texto("motivo", _de("/motivo")),
         {"id": "acoes", "component": "Row", "children": ["aceitar", "rejeitar", "pular"]},
         *_botao("aceitar", "Aceitar", "aceitar_ligacao", contexto, variant="primary"),
         *_botao("rejeitar", "Rejeitar", "rejeitar_ligacao", contexto),
         *_botao("pular", "Pular", "pular_ligacao", contexto),
         _proprio("balanca", "BalancaDeProvas", prato_a="/prato_a", prato_b="/prato_b"),
         _proprio("vizinhanca", "MiniVizinhanca", nos="/vizinhanca/nos", ligacoes="/vizinhanca/ligacoes"),
         *_botao("ver_dossie", "Ver o dossiê completo", "abrir_dossie", contexto, variant="borderless")],
        {"posicao": f"Proposta {pendentes.index(ligacao) + 1} de {len(pendentes)}",
         "ligacao": _cartao(visao, ligacao),
         "motivo": " ".join(p["texto"] for p in ligacao["provas"] if p["fonte"] == "ia"),
         "prato_a": prato_a, "prato_b": prato_b, "vizinhanca": _vizinhanca(visao, ligacao, "proposta")},
        aviso)


def _conflitos(visao: Visao, rejeitadas) -> list:
    """RD-17: [(nó, porta, versão a, versão b)], uma entrada por porta disputada, em ordem de host e porta. As
    versões são as duas ligações mais confiáveis da porta que apontam para hosts diferentes. A que acabou de ser
    rejeitada na mesa não conta, mesmo antes de o ciclo seguinte tirá-la do resultado."""
    abertas = [ligacao for ligacao in visao.ligacoes if ligacao["id"] not in rejeitadas]
    saida = []
    for (no, porta), lista in sorted(_disputas(abertas).items(), key=lambda par: (ordem(par[0][0]), par[0][1])):
        a, *resto = sorted(lista, key=lambda l: (-l["confianca"], l["id"]))
        saida.append((no, porta, a, next(l for l in resto if _outra(l, no) != _outra(a, no))))
    return saida


def _conflito(visao: Visao, rejeitadas, aviso: str = "") -> list:
    """RF-03: as duas versões da mesma porta. Ficar com uma rejeita a outra."""
    # ponytail: sempre o primeiro conflito em aberto. O contrato não tem ação para pular um conflito; se alguém
    # travar em um deles, a saída é uma ação nova no catálogo e no portão.
    conflitos = _conflitos(visao, rejeitadas)
    if not conflitos:
        return _tela([], [], {}, f"{aviso} Nenhuma porta em conflito.".strip())
    no, porta, a, b = conflitos[0]
    nome_a, nome_b = visao.nome(_outra(a, no)), visao.nome(_outra(b, no))

    def ficar(lado: str, vencedora: dict, perdedora: dict) -> list:
        return _botao(f"ficar_{lado}", _de(f"/ficar_{lado}"), "resolver_conflito",
                      {"vencedora": vencedora["id"], "perdedora": perdedora["id"]})

    return _tela(
        ["explica", "cartao_a", "ficar_a", "cartao_b", "ficar_b", "rotulo_provas", "balanca"],
        [_texto("explica", _de("/explica")),
         _proprio("cartao_a", "CartaoLigacao", ligacao="/versao_a"), *ficar("a", a, b),
         _proprio("cartao_b", "CartaoLigacao", ligacao="/versao_b"), *ficar("b", b, a),
         _texto("rotulo_provas", "Provas de cada versão", variant="caption"),
         _proprio("balanca", "BalancaDeProvas", prato_a="/prato_a", prato_b="/prato_b")],
        {"explica": f"A porta {porta} de {visao.nome(no)} aponta para dois hosts. Ficar com uma versão rejeita a "
                    f"outra. Conflitos em aberto: {len(conflitos)}.",
         "versao_a": _cartao(visao, a), "versao_b": _cartao(visao, b),
         "ficar_a": f"Ficar com {nome_a}", "ficar_b": f"Ficar com {nome_b}",
         "prato_a": {"titulo": nome_a, "provas": _pesadas(a)}, "prato_b": {"titulo": nome_b, "provas": _pesadas(b)}},
        aviso)


def _escada(degraus: list) -> list:
    """RF-04: os degraus de `coleta.resposta` (feature 004), um cartão por host."""
    return _tela(
        ["resumo", "degraus"],
        [_texto("resumo", _de("/resumo")),
         {"id": "degraus", "component": "List", "children": {"componentId": "degrau", "path": "/degraus"}},
         {"id": "degrau", "component": "Card", "child": "degrau_corpo"},
         {"id": "degrau_corpo", "component": "Column", "children": ["degrau_host", "degrau_acao", "degrau_motivo"]},
         _texto("degrau_host", _de("nome")), _texto("degrau_acao", _de("acao")),
         _texto("degrau_motivo", _de("motivo"), variant="caption")],
        {"resumo": (f"Hosts na escada de coleta: {len(degraus)}. O próximo passo de cada um:" if degraus
                    else "Nenhum host na escada de coleta: todos têm vizinhança medida."),
         "degraus": [{"nome": d["nome"], "acao": _PASSO[d["degrau"]].format(**d), "motivo": f"{_MARCA[d['fabricante']]} · {d['motivo']}"}
                     for d in degraus]})


def _nome_de_mapa(texto) -> str:
    """O nome que a pessoa deixou no campo: sem caractere de controle, em uma linha, no tamanho dos da IA."""
    return correlacao.nome_limpo(texto)[:investigador.MAX_NOME].rstrip()


def _sao_tags(tags) -> bool:
    """A lista de `tags` do `salvar_mapa`. O texto não é limpo nem cortado: tem de ser igual ao do cadastro do host."""
    return (isinstance(tags, list) and len(tags) <= MAX_TAGS
            and all(isinstance(t, dict) and isinstance(t.get("tag"), str) and isinstance(t.get("valor"), str)
                    and 1 <= len(t["tag"]) <= MAX_TEXTO_DA_TAG and len(t["valor"]) <= MAX_TEXTO_DA_TAG for t in tags)
            and len({(t["tag"], t["valor"]) for t in tags}) == len(tags))


def _mapas(visao: Visao, sugeridos, guardados, aviso: str = "", salvo: str = "") -> list:
    """RF-05 e RD-30: em cima, os recortes que o investigador sugeriu e ninguém aceitou ainda. O campo escreve em
    `nome` do item, e a ação lê o mesmo `nome`: a pessoa pode renomear antes de aceitar. Embaixo, os mapas que já
    estão guardados, criados na página ou aceitos, cada um com o botão que o apaga. `aviso` diz o que a ação fez, e
    `salvo` é o id do mapa que o `salvar_mapa` gravou: é por ele que o diálogo da página sabe que deu certo."""
    def hosts(mapa: dict) -> str:
        nomes = [visao.nomes[no] for no in (f"host:{hid}" for hid in mapa["hosts"]) if no in visao.nomes]
        resto = f" e mais {len(nomes) - MAX_NOMES}" if len(nomes) > MAX_NOMES else ""
        return f"Hosts ({len(nomes)}): " + ", ".join(nomes[:MAX_NOMES]) + resto if nomes else "Nenhum host agora"

    def de_onde(mapa: dict) -> str:
        """Quem o guardou e, no que é feito por tag, quais: sem elas ninguém saberia por que ele ficou sem host."""
        tags = ", ".join(f"{t['tag']}: {t['valor'] or 'qualquer valor'}" for t in mapa.get("tags", ()))
        return origem[mapa["origem"]] + (f" · Tags: {tags}" if tags else "")

    ja = {mapa["id"] for mapa in guardados}
    abertos = [mapa for mapa in sugeridos if mapa["id"] not in ja]
    resumo = (f"Recortes sugeridos pelo investigador: {len(abertos)}. Ajuste o nome, se quiser, e aceite." if abertos
              else "Nenhum recorte sugerido pelo investigador.")
    origem = {"manual": "Criado na página", "ia": "Sugerido pela IA e aceito"}
    return _tela(
        ["resumo", "sugestoes", "resumo_guardados", "guardados"],
        [_texto("resumo", _de("/resumo")),
         {"id": "sugestoes", "component": "List", "children": {"componentId": "sugestao", "path": "/mapas"}},
         {"id": "sugestao", "component": "Card", "child": "sugestao_corpo"},
         {"id": "sugestao_corpo", "component": "Column",
          "children": ["sugestao_nome", "sugestao_hosts", "sugestao_aceitar"]},
         {"id": "sugestao_nome", "component": "TextField", "label": "Nome do mapa", "value": _de("nome")},
         _texto("sugestao_hosts", _de("hosts"), variant="caption"),
         *_botao("sugestao_aceitar", "Aceitar este mapa", "aceitar_mapa", {"id": _de("id"), "nome": _de("nome")}),
         _texto("resumo_guardados", _de("/resumo_guardados")),
         {"id": "guardados", "component": "List", "children": {"componentId": "guardado", "path": "/guardados"}},
         {"id": "guardado", "component": "Card", "child": "guardado_corpo"},
         {"id": "guardado_corpo", "component": "Column",
          "children": ["guardado_nome", "guardado_hosts", "guardado_apagar"]},
         _texto("guardado_nome", _de("nome")),
         _texto("guardado_hosts", _de("hosts"), variant="caption"),
         *_botao("guardado_apagar", "Apagar", "apagar_mapa", {"id": _de("id")})],
        {"resumo": resumo,
         "mapas": [{"id": mapa["id"], "nome": mapa["nome"], "hosts": hosts(mapa)} for mapa in abertos],
         "resumo_guardados": (f"Mapas criados na página ou aceitos: {len(guardados)}. Apagar tira o mapa do seletor; "
                              "os hosts continuam no mapa total." if guardados
                              else "Nenhum mapa criado na página nem recorte aceito."),
         "guardados": [{"id": mapa["id"], "nome": mapa["nome"], "hosts": f"{de_onde(mapa)} · {hosts(mapa)}"}
                       for mapa in sorted(guardados, key=correlacao.ordem_dos_guardados)],
         **({"salvo": salvo} if salvo else {})},
        aviso)


# ---- A rota. ----

def atender(pedido, resultado, leitura, con, vazias=None, detetive=None, relogio=time.time) -> list:
    """`POST /api/v1/a2ui` (http-agente.md): o pedido que o portão do PHP repassou → o array de envelopes A2UI.
    Levanta `Recusa` para o que foge do contrato e para a decisão de quem não é Super Admin (RF-08). Ligação já
    decidida e fila vazia não são erro: são uma tela que explica. `detetive` é o investigador, ou None sem IA."""
    usuario = pedido.get("usuario") if isinstance(pedido, dict) else None
    autor, e_super, hosts = (usuario.get(campo) for campo in ("id", "super", "hosts")) if isinstance(usuario, dict) \
        else (None, None, None)
    # `hosts` é null só com `super`, e só o Super Admin vê tudo: assim toda decisão é tomada sobre a rede inteira.
    if (not isinstance(autor, str) or not autor or not isinstance(e_super, bool) or (hosts is None) != e_super
            or not (hosts is None or (isinstance(hosts, list) and all(isinstance(h, str) for h in hosts)))
            or ("abrir" in pedido) == ("mensagem" in pedido)):
        raise Recusa("pedido fora do contrato")
    visao = Visao(resultado, None if hosts is None else frozenset(hosts))
    sugeridos = detetive.mapas if detetive else ()

    def guardados() -> list:
        """Os mapas do banco, com os hosts que as tags de cada um trazem hoje. O que ficou sem nenhum também vem: é aqui que
        ele se apaga."""
        return [{**mapa, "hosts": correlacao.hosts_do_mapa(mapa, resultado.tags)} for mapa in banco.mapas_guardados(con)]

    def recentes() -> dict:
        """As decisões que o resultado ainda não viu: as tomadas depois da leitura dele. É por elas que a mesa
        tira da tela, antes do ciclo seguinte, o que acabou de ser decidido. As mais antigas o funil já aplicou;
        se a ligação voltou por fonte nova (RD-28), ela pode ser decidida de novo."""
        return {d["id"]: d["veredito"] for d in banco.decisoes(con) if d["decidido_em"] >= resultado.gerado_em}

    def rejeitadas() -> set:
        return {ident for ident, veredito in recentes().items() if veredito == "rejeitada"}

    if "abrir" in pedido:
        superficie, alvo = pedido["abrir"], pedido.get("alvo")
        if superficie not in SUPERFICIES or (superficie != "dossie" and not e_super):
            raise Recusa("superfície desconhecida ou que este perfil não abre")
        if superficie == "dossie":
            if not (isinstance(alvo, str) and _LIGACAO.fullmatch(alvo)):
                raise Recusa("dossiê sem ligação")
            return _dossie(visao, alvo)
        if superficie == "fila":
            return _fila(visao, recentes())
        if superficie == "conflito":
            return _conflito(visao, rejeitadas())
        if superficie == "escada":
            return _escada(coleta.resposta(resultado, leitura, vazias, bool(detetive))["degraus"])
        return _mapas(visao, sugeridos, guardados())

    acao = pedido["mensagem"].get("action") if isinstance(pedido["mensagem"], dict) else None
    nome, contexto = (acao.get("name"), acao.get("context")) if isinstance(acao, dict) else (None, None)
    if not isinstance(nome, str) or nome not in ACOES or not isinstance(contexto, dict) or not contexto:
        raise Recusa("ação desconhecida ou sem contexto")
    if ACOES[nome] and not e_super:
        raise Recusa("só Super Admin decide")

    def ligacao(chave: str) -> str:
        ident = contexto.get(chave)
        if not (isinstance(ident, str) and _LIGACAO.fullmatch(ident)):
            raise Recusa("contexto sem o id da ligação")
        return ident

    agora = int(relogio())
    if nome == "abrir_dossie":
        return _dossie(visao, ligacao("id"))
    if nome in ("aceitar_mapa", "salvar_mapa", "apagar_mapa"):
        ident, novo = contexto.get("id"), _nome_de_mapa(contexto.get("nome"))
        ja = {mapa["id"]: mapa for mapa in banco.mapas_guardados(con)}

        def mapas(aviso: str, salvo: str = "") -> list:
            return _mapas(visao, sugeridos, guardados(), aviso, salvo)

        if nome == "aceitar_mapa":
            mapa = next((m for m in sugeridos if m["id"] == ident and ident not in ja), None)
            if mapa is None:
                return mapas("Este recorte já tinha sido aceito, ou não é mais sugerido.")
            banco.guardar_mapa(con, {**mapa, "nome": novo or mapa["nome"]}, autor, agora)  # nome vazio: fica o sugerido
            return mapas("Mapa aceito: aparece no seletor na próxima leitura.")
        if nome == "apagar_mapa":
            if not (isinstance(ident, str) and _MAPA_GUARDADO.fullmatch(ident)):
                raise Recusa("contexto sem o id de um mapa guardado")
            if ident not in ja:
                return mapas("Este mapa já tinha sido apagado.")
            banco.apagar_mapa(con, ident)
            return mapas(f"Mapa apagado: {ja[ident]['nome']}. Os hosts dele continuam no mapa total.")
        # RD-30, `salvar_mapa`: sem `id` cria; com o `id` de um mapa criado na página, troca nome, hosts e tags. Só com tag
        # a lista de hosts pode vir vazia.
        hosts, tags = contexto.get("hosts"), contexto.get("tags")
        tags = [] if tags is None else tags
        if (not novo or not _sao_tags(tags) or not isinstance(hosts, list) or not (0 if tags else 1) <= len(hosts) <= MAX_HOSTS
                or not all(isinstance(h, str) and _HOSTID.fullmatch(h) for h in hosts) or len(set(hosts)) != len(hosts)
                or not (ident is None or (isinstance(ident, str) and _MAPA_MANUAL.fullmatch(ident)))):
            raise Recusa("mapa fora do contrato")
        if ident is not None and ident not in ja:
            return mapas("Este mapa não existe mais: pode ter sido apagado em outra tela. Nada foi salvo.")
        na_leitura = {h["hostid"] for h in leitura.hosts}
        ficam = sorted((h for h in hosts if h in na_leitura), key=ordem)
        mapa = {"id": ident, "nome": novo, "origem": "manual", "hosts": ficam,
                "tags": [{"tag": t["tag"], "valor": t["valor"]} for t in tags]}
        if not correlacao.hosts_do_mapa(mapa, resultado.tags):  # o que fica vazio depois de salvo continua guardado
            return mapas("Nenhum host tem as tags escolhidas na leitura do Zabbix: o mapa não foi salvo." if tags
                         else "Nenhum dos hosts escolhidos está na leitura do Zabbix: o mapa não foi salvo.")
        aviso = "Mapa atualizado." if ident else "Mapa criado."
        if len(ficam) < len(hosts):  # host que saiu do Zabbix entre a tela e o pedido: o mapa fica com os outros
            aviso += f" Hosts que não estão na leitura do Zabbix e ficaram de fora: {len(hosts) - len(ficam)}."
        salvo = ident or "manual:" + secrets.token_hex(6)  # o id nasce aqui e não muda quando o mapa muda de nome
        banco.guardar_mapa(con, {**mapa, "id": salvo}, autor, agora)
        return mapas(aviso, salvo)

    if nome == "resolver_conflito":
        vencedora, perdedora, fora = ligacao("vencedora"), ligacao("perdedora"), rejeitadas()
        abertas = [l for l in visao.ligacoes if l["id"] not in fora]
        # Só vale para duas versões da mesma porta que ainda disputam: escolher uma rejeita a outra (RF-03).
        perdeu = next((l for (no, _), lista in _disputas(abertas).items() for l in lista if l["id"] == perdedora
                       and any(v["id"] == vencedora and _outra(v, no) != _outra(l, no) for v in lista)), None)
        if perdeu is None:
            return _conflito(visao, fora, _JA_RESOLVIDO)
        banco.decidir(con, perdeu, "rejeitada", autor, agora)
        return _conflito(visao, fora | {perdedora})

    ident, aviso, decididas = ligacao("id"), "", recentes()
    if nome != "pular_ligacao":
        # Só se decide o que está na fila e ainda espera: o resto já foi decidido em outra tela, ou saiu do mapa.
        pendente = next((l for l in investigador.fila_de_decisao(visao) if l["id"] == ident), None)
        if pendente is None or ident in decididas:
            aviso = _JA_DECIDIDA
        else:
            banco.decidir(con, pendente, "aceita" if nome == "aceitar_ligacao" else "rejeitada", autor, agora)
            decididas[ident] = nome
    return _fila(visao, decididas, ident, aviso)
