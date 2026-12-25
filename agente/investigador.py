# SPDX-License-Identifier: AGPL-3.0-or-later
"""Investigador de IA (feature 005). Monta os casos que as regras não fecharam, higieniza tudo o que vai para o
prompt (RD-26, RD-27), oferece as ferramentas de leitura, valida cada proposta (RF-05) e guarda as respostas pelo
hash do material (RF-07). A IA propõe, a regra confere, a pessoa decide: o que sai daqui são provas `ia`, que
entram no funil por `correlacao.estruturar`."""
import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
import traceback
import unicodedata
from pathlib import Path

from . import banco, coleta, correlacao, estado, ia, interfaces, provas
from .provas import Prova, ordem

log = logging.getLogger("agente.investigador")

PROMPTS = Path(__file__).parent / "prompts" / "investigador.md"
TETO = provas.BASE["ia"]  # RD-15
CAMADAS = ("fisica", "virtual", "internet")
MAX_CANDIDATOS = 10  # por caso; texto que serve a mais hosts do que isso não distingue ninguém
MAX_INDICIOS = 12
MAX_PORTAS = 40  # por host mostrado
MAX_LIGACOES = 40  # por resposta de ferramenta
MAX_TEXTO = 200  # caracteres de um texto da rede
MAX_LINHAS = 200  # de uma saída SSH
MAX_NOME = 40  # letras do nome de um recorte de mapa, como o prompt pede
OCULTO = "[…]"
FABRICANTES = ("huawei", "mikrotik", "datacom", "ubiquiti")  # os do contrato; qualquer outro vai como `outro`
_SECOES = ("investigador", "esquema propostas", "mapas", "esquema mapas", "ssh", "esquema ssh")

# RD-26: o vocabulário de rede. Palavra que não está nele nem no nome de algum host vira `[…]`.
_REDE = frozenset((
    "PTP OSPF BGP IN OUT LINK TRANSP BACKUP CIR VL VLAN LAG UPLINK DOWNLINK TRUNK ACCESS SWT SW SWITCH RB CRS CCR "
    "RTR OLT ONU PON AP CLI CPE POP RADIO FIBRA CORE BORDA ANEL MPLS VPN GRE TUNEL LLDP CDP SEGMENTO").split()
) | provas._PAPEIS | {palavra.upper() for palavra in interfaces._PALAVRAS_DE_PORTA}
_FORA = re.compile(r"[^\w\s.,:;/()+#=\[\]…-]")  # aspas, `<`, `>`, chaves: nada que feche o delimitador (RD-27)
_LETRAS = re.compile(r"[^\W\d_]+")
# RD-26: um número é contado inteiro, mesmo escrito em pedaços. Dentro de uma palavra, dígitos unidos por pontuação
# (`123.456.789-09`, um IP), por uma letra (`12345A67890`) ou por palavra fora do vocabulário, que a essa altura já
# virou `[…]` (`12AB3456CD78`); fora dela, números soltos em fila (`(11) 99999-8888`, `123 456 789`).
_NUMERO = re.compile(r"\d+(?:(?:[.:/()-]+|[^\W\d_]|\[…\])\d+)*")
# MAC e IPv6 somem pela forma: letra de hexadecimal pode ser palavra de nome de host (`POP-A`) e cortaria a conta
# dos dígitos. São `00:1b:…` e `00-1b-…`, `001b.…` e `001b-…`, os 12 colados, e o IPv6 inteiro ou com `::`.
_H = "[0-9A-Fa-f]"
_ENDERECO = re.compile(
    rf"(?<![^\W_])(?:{_H}{{2}}(?:[:-]{_H}{{2}}){{5}}|{_H}{{4}}(?:[.-]{_H}{{4}}){{2}}|{_H}{{12}}"
    rf"|(?:{_H}{{1,4}}:){{7}}{_H}{{1,4}}"
    rf"|(?:{_H}{{1,4}}(?::{_H}{{1,4}})*)?::(?:{_H}{{1,4}}(?::{_H}{{1,4}})*)?(?:(?:\.\d{{1,3}}){{3}})?)(?![^\W_])")
_SOLTOS = re.compile(r"(?<!\S)[\d().-]+(?:\s[\d().-]+)+(?!\S)")
_INDICE = re.compile(r"\d{1,3}(?:/\d{1,3})+")  # índice de porta (`100/0/25`): não é telefone nem documento
_REPETIDO = re.compile(r"\[…\](?:[\s.,:;/()+#=_-]*\[…\])+")
# ponytail: papel pelo nome (RD-01) e, na falta, pelo template. Vocabulário curto; `outro` quando não souber.
_PAPEL = {"SWT": "switch", "SW": "switch", "SWITCH": "switch", "CRS": "switch", "RB": "roteador", "CCR": "roteador",
          "RTR": "roteador", "ROUTER": "roteador", "MIKROTIK": "roteador", "BRAS": "roteador", "OLT": "olt",
          "AP": "radio", "PTP": "radio", "CLI": "radio", "RADIO": "radio", "UBIQUITI": "radio",
          "SRV": "servidor", "SERVER": "servidor", "SITE": "servidor", "WEBSITE": "servidor"}


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def vocabulario(hosts) -> frozenset:
    """RD-26: as palavras que podem ir para a IA, as dos nomes dos hosts e as de rede."""
    nomes = _sem_acento(" ".join(f"{h.get('host') or ''} {h.get('name') or ''}" for h in hosts))
    # Os números dos nomes entram como estão escritos: o prefixo `10.1.250-` de um host não é documento. O mesmo
    # para o host que tem um MAC no nome.
    return _REDE | {achado.group().upper() for forma in (_LETRAS, _NUMERO, _ENDERECO)
                    for achado in forma.finditer(nomes)}


def higienizar(texto, palavras) -> str:
    """RD-26 e RD-27 em um lugar só: todo texto da rede (nome, porta, descrição, linha de SSH) passa por aqui antes
    de entrar em qualquer prompt. Ficam as palavras de `palavras` (ver `vocabulario`) e os números curtos; o resto
    vira `[…]`, inclusive número de 6 dígitos ou mais, que pode ser telefone, documento, circuito, IP ou MAC, com
    os dígitos contados através de pontuação, de espaço e de letra, e o que tem forma de MAC ou de IPv6. Texto que
    já se refere a hosts (o ambíguo, RD-02) passa inteiro por consequência: é feito de palavras de nomes de host.
    Sinais que poderiam fechar o delimitador de dados ou imitar JSON saem."""
    def numero(m):
        pedaco = m.group()
        curto = sum(c.isdigit() for c in pedaco) < 6
        return pedaco if curto or pedaco.upper() in palavras or _INDICE.fullmatch(pedaco) else OCULTO

    def palavra(m):
        return m.group() if m.group().upper() in palavras else OCULTO

    limpo = _FORA.sub(" ", _sem_acento(str(texto)[:4 * MAX_TEXTO]))
    # Os endereços antes de tudo, e as palavras antes dos números: a que não é do vocabulário não corta a conta.
    limpo = _NUMERO.sub(numero, _LETRAS.sub(palavra, _SOLTOS.sub(numero, _ENDERECO.sub(palavra, limpo))))
    return " ".join(_REPETIDO.sub(OCULTO, limpo).split())[:MAX_TEXTO]


def _distintas(texto: str) -> set:
    """As palavras de um texto que podem apontar para um host: três letras ou mais, fora do vocabulário de rede."""
    return {p for p in _LETRAS.findall(_sem_acento(texto).upper()) if len(p) >= 3 and p not in _REDE}


def _papel(host) -> str:
    textos = [host.get("name") or host.get("host") or ""] + [t.get("name") or "" for t in host.get("parentTemplates") or []]
    return next((_PAPEL[p] for texto in textos for p in provas.nucleo(texto).split("-") if p in _PAPEL), "outro")


def _so_gerencia(ligacao: dict) -> bool:
    return all(p["fonte"] == "gerencia" for p in ligacao["provas"])


def _id(valor) -> str:
    return str(valor).strip().removeprefix("host:")


def _lista(resposta, chave: str) -> list:
    valor = resposta.get(chave) if isinstance(resposta, dict) else None
    return valor if isinstance(valor, list) else []


def _dados(material) -> str:
    """RD-27: o que veio da rede vai delimitado como dado. `higienizar` já tirou `<` e `>` de cada texto."""
    corpo = material if isinstance(material, str) else json.dumps(material, ensure_ascii=False)
    return f"<dados>\n{corpo}\n</dados>"


def carregar_prompts(caminho=PROMPTS, pedidas=_SECOES) -> dict:
    """D-06: as seções `## nome` do arquivo. Seção `esquema ...` vira o JSON do bloco; as outras, texto. `pedidas`
    são as que o arquivo tem de trazer."""
    secoes = {}
    for bloco in re.split(r"^## ", Path(caminho).read_text(encoding="utf-8"), flags=re.M)[1:]:
        titulo, _, corpo = bloco.partition("\n")
        if titulo.startswith("esquema"):
            m = re.search(r"```json\n(.*?)```", corpo, re.S)
            corpo = json.loads(m.group(1)) if m else None
        secoes[titulo.strip()] = corpo.strip() if isinstance(corpo, str) else corpo
    faltam = [s for s in pedidas if not secoes.get(s)]
    if faltam:
        raise ValueError(f"{Path(caminho).name}: falta a seção " + ", ".join(faltam))
    return secoes


def ferramentas(esquema_propostas: dict) -> list:
    """As cinco ferramentas do roadmap, no formato de `chat/completions`. As três primeiras só leem; as duas últimas
    só registram. `propor_ligacao` recebe o mesmo objeto que o dossiê fechado devolve em `propostas`."""
    def funcao(nome, descricao, propriedades, obrigatorias):
        return {"type": "function", "function": {"name": nome, "description": descricao, "parameters": {
            "type": "object", "properties": propriedades, "required": obrigatorias}}}

    texto, ident = {"type": "string"}, {"type": "string", "description": "id do host"}
    return [
        funcao("buscar_hosts", "Procura hosts pelo nome. Devolve até 10, com id, nome e papel.",
               {"texto": texto}, ["texto"]),
        funcao("ver_host", "Portas com descrição e ligações atuais de um host.", {"id": ident}, ["id"]),
        funcao("ver_vizinhanca", "Hosts e ligações ao redor de um host, a 1 ou 2 saltos.",
               {"id": ident, "saltos": {"type": "integer", "enum": [1, 2]}}, ["id"]),
        {"type": "function", "function": {
            "name": "propor_ligacao", "description": "Registra uma proposta. Devolve `aceita` ou o motivo da recusa.",
            "parameters": esquema_propostas["properties"]["propostas"]["items"]}},
        funcao("encerrar", "Termina o caso. Chame sempre no fim, com ou sem proposta.", {"motivo": texto}, ["motivo"]),
    ]


class Mundo:
    """O que o investigador enxerga em um ciclo: a leitura e o resultado das regras SEM as propostas da IA. Assim o
    material de um caso não muda por causa de outra proposta, e o cache vale (RF-07)."""

    def __init__(self, leitura, lembradas=(), decisoes=()):
        # ponytail: o funil roda de novo aqui, na linha do investigador. Se pesar, o ciclo pode entregar a
        # estrutura que montou quando não havia proposta.
        self.ctx = provas.Contexto(leitura)
        estrutura = correlacao.estruturar(leitura, lembradas, decisoes)
        self.regras = estrutura.regras  # contra o que cada proposta é conferida (RD-17, RD-28)
        self.resultado = estado.calcular(estrutura, leitura)
        self.vocabulario = vocabulario(leitura.hosts)
        self.nomes = {hid: h.get("name") or h.get("host") or hid for hid, h in self.ctx.hosts.items()}
        self.nucleos = {hid: provas.nucleo(nome) for hid, nome in self.nomes.items()}
        self.orfaos = []  # hosts que só têm a ligação de gerência (RD-21)
        self.do_host = {}  # hostid → ligações de vizinhança
        self.alvos = {}  # (hostid, porta) → hosts a que as regras já ligaram a porta, na camada física: os conflitos
        for ligacao in self.resultado.ligacoes:
            if _so_gerencia(ligacao):
                if self.ctx.indice.principal(ligacao["a"][5:]) == ligacao["a"][5:]:  # RD-02: outra visão não é órfã
                    self.orfaos.append(ligacao["a"][5:])
                continue
            for no, porta, outro in ((ligacao["a"], ligacao["porta_a"], ligacao["b"]),
                                     (ligacao["b"], ligacao["porta_b"], ligacao["a"])):
                if no.startswith("host:"):
                    self.do_host.setdefault(no[5:], []).append(ligacao)
                    if porta and ligacao["camada"] == "fisica" and outro.startswith("host:"):
                        self.alvos.setdefault((no[5:], porta), set()).add(outro[5:])
        por_palavra = {}
        for hid, nome in self.nomes.items():
            for palavra in _distintas(nome):
                por_palavra.setdefault(palavra, set()).add(self.ctx.indice.principal(hid))
        self.palavras = frozenset(por_palavra)  # as palavras de nome de host que não são de rede
        self.por_palavra = {p: hids for p, hids in por_palavra.items() if len(hids) <= MAX_CANDIDATOS}
        self.citam = {}  # palavra → portas cuja descrição a cita
        for hid, do_host in self.ctx.interfaces.items():
            for i in do_host.values():
                for palavra in _distintas(i.descricao) & self.por_palavra.keys():
                    self.citam.setdefault(palavra, []).append((hid, i.nome))

    def host(self, hid: str) -> dict:
        return {"id": hid, "nome": higienizar(self.nomes[hid], self.vocabulario), "papel": _papel(self.ctx.hosts[hid])}


def casos(mundo, com_ferramentas: bool) -> list:
    """RF-04, a fila por valor: ambíguos, conflitos, órfãos com indício e, só para quem tem ferramentas para
    procurar, órfãos sem indício. Órfão sem nenhum texto útil não entra: não gasta chamada.
    Caso: {"tipo", "host", "indicios": [(dono, porta, texto cru)], "candidatos": [hostid]}.
    No fim da fila vão as saídas SSH que nenhum leitor entende (RF-10; feature 004, RF-05), uma por host:
    {"tipo": "ssh", "host", "saida": texto cru}. A saída é a do item de menor itemid, a mesma que o funil lê."""
    ambiguos = {}
    for p in mundo.resultado.pendentes:  # o mesmo host e os mesmos candidatos são uma pergunta só
        if len(p["candidatos"]) <= MAX_CANDIDATOS:
            ambiguos.setdefault((p["host"], tuple(p["candidatos"])), []).append((p["host"], p["porta"], p["texto"]))
    fila = [{"tipo": "ambiguo", "host": hid, "indicios": list(dict.fromkeys(indicios))[:MAX_INDICIOS],
             "candidatos": list(candidatos)} for (hid, candidatos), indicios in ambiguos.items()]
    for (hid, porta), alvos in sorted(mundo.alvos.items(), key=lambda par: (ordem(par[0][0]), par[0][1])):
        if 1 < len(alvos) <= MAX_CANDIDATOS:
            conhecida = mundo.ctx.interfaces.get(hid, {}).get(porta)
            fila.append({"tipo": "conflito", "host": hid, "candidatos": sorted(alvos, key=ordem),
                         "indicios": [(hid, porta, conhecida.descricao if conhecida else "")]})
    com_indicio, sem_indicio = [], []
    for hid in sorted(mundo.orfaos, key=ordem):
        proprias = sorted(mundo.ctx.interfaces.get(hid, {}).values(), key=lambda i: i.nome)
        achados = {}  # candidato → indícios: porta do órfão que o cita, ou porta dele que cita o órfão
        for i in proprias:
            for palavra in sorted(_distintas(i.descricao)):
                for candidato in mundo.por_palavra.get(palavra, ()):
                    if candidato != hid:
                        achados.setdefault(candidato, []).append((hid, i.nome, i.descricao))
        for palavra in sorted(_distintas(mundo.nomes[hid])):
            for dono, porta in mundo.citam.get(palavra, ()):
                if dono != hid:
                    achados.setdefault(dono, []).append((dono, porta, mundo.ctx.interfaces[dono][porta].descricao))
        uteis = [(hid, i.nome, i.descricao) for i in proprias if _distintas(i.descricao) & mundo.palavras]
        if achados:
            candidatos = sorted(achados, key=lambda c: (-len(achados[c]), ordem(c)))[:MAX_CANDIDATOS]
            indicios = list(dict.fromkeys(i for c in sorted(candidatos, key=ordem) for i in sorted(achados[c])))
            com_indicio.append({"tipo": "orfao", "host": hid, "indicios": indicios[:MAX_INDICIOS],
                                "candidatos": sorted(candidatos, key=ordem)})
        elif com_ferramentas and uteis:
            sem_indicio.append({"tipo": "orfao", "host": hid, "indicios": uteis[:MAX_INDICIOS], "candidatos": []})
    por_ssh = []
    for hid in sorted(mundo.ctx.itens, key=ordem):
        saida = next((i.get("lastvalue") or "" for i in mundo.ctx.itens[hid]
                      if i["key_"].startswith(coleta.CHAVE_VIZINHOS)), "")
        if saida.strip() and coleta.ler_vizinhos(saida) is None:
            por_ssh.append({"tipo": "ssh", "host": hid, "saida": saida})
    return fila + com_indicio + sem_indicio + por_ssh


class Sessao:
    """Um caso em andamento. Tudo o que vai para a IA sai por aqui, higienizado, e fica anotado: hosts, portas e
    textos mostrados, no caso ou em resposta de ferramenta. É contra esse conjunto que a proposta é validada (RF-05)."""

    def __init__(self, mundo: Mundo, caso: dict):
        self.mundo, self.caso = mundo, caso
        # portas: (hostid, nome mostrado) → nome real. textos: hostid → as portas e descrições dele que foram
        # mostradas; o nome de quem está em `hosts` também foi.
        self.hosts, self.portas, self.textos = set(), {}, {}
        # `aceitas` são as propostas de `propostas` como a IA as mandou: é o que vai para o cache, e passa de novo
        # pelo validador a cada ciclo (`rever`).
        self.propostas, self.aceitas, self.descartadas = [], [], 0

    def _texto(self, texto, hid: str | None = None) -> str:
        limpo = higienizar(texto, self.mundo.vocabulario)
        if limpo and hid:
            self.textos.setdefault(hid, set()).add(limpo)
        return limpo

    def _host(self, hid: str) -> dict:
        self.hosts.add(hid)
        return self.mundo.host(hid)

    def _porta(self, hid: str, nome) -> str | None:
        if not nome:
            return None
        mostrada = self._texto(nome, hid)
        # Duas portas que ficam iguais depois da higienização não dão para distinguir: nenhuma pode ser proposta.
        self.portas[(hid, mostrada)] = nome if self.portas.get((hid, mostrada), nome) == nome else None
        return mostrada

    def _no(self, no: str, porta) -> tuple[str, str | None]:
        if no.startswith("host:"):
            return self._host(no[5:])["id"], self._porta(no[5:], porta)
        return self._texto(no), None  # segmento: não é host, não pode ser ponta de proposta

    def _recorte(self, ligacoes) -> dict:
        """Ligações em poucas chaves, e os hosts que elas tocam. O texto das provas fica de fora."""
        resumo = []
        for ligacao in ligacoes[:MAX_LIGACOES]:
            a, porta_a = self._no(ligacao["a"], ligacao["porta_a"])
            b, porta_b = self._no(ligacao["b"], ligacao["porta_b"])
            resumo.append({"a": a, "porta_a": porta_a, "b": b, "porta_b": porta_b, "camada": ligacao["camada"],
                           "fontes": sorted({p["fonte"] for p in ligacao["provas"]}), "confianca": ligacao["confianca"]})
        tocados = sorted({r[ponta] for r in resumo for ponta in ("a", "b") if r[ponta] in self.mundo.ctx.hosts}, key=ordem)
        return {"hosts": [self._host(hid) for hid in tocados], "ligacoes": resumo}

    def abertura(self) -> dict:
        """O material do caso, igual nos dois modos: o caso do roadmap e, em `vistos`, o host e cada candidato como
        `ver_host` os mostra. É dele o hash do cache (RF-07)."""
        caso, indicios = self.caso, []
        for n, (dono, porta, texto) in enumerate(caso["indicios"], 1):
            indicio = {"n": n, "porta": self._porta(dono, porta), "texto": self._texto(texto, dono)}
            indicios.append(indicio if dono == caso["host"] else {**indicio, "host": dono})
        return {"tipo": caso["tipo"], "host": self._host(caso["host"]), "indicios": indicios,
                "candidatos": [self._host(c) for c in caso["candidatos"]],
                "vistos": [self.ver_host(hid) for hid in (caso["host"], *caso["candidatos"])]}

    def buscar_hosts(self, texto) -> list:
        alvo, cru = provas.nucleo(str(texto)), str(texto).strip().upper()
        nucleos, nomes = self.mundo.nucleos, self.mundo.nomes
        achados = [hid for hid in nucleos if cru and ((alvo and alvo in nucleos[hid]) or cru in nomes[hid].upper())]
        return [self._host(hid) for hid in sorted(achados, key=lambda hid: (len(nucleos[hid]), ordem(hid)))[:10]]

    def ver_host(self, hid: str) -> dict:
        if hid not in self.mundo.ctx.hosts:
            return {"erro": "host desconhecido"}
        ligacoes = self.mundo.do_host.get(hid, [])
        ligadas = {porta for l in ligacoes for no, porta in ((l["a"], l["porta_a"]), (l["b"], l["porta_b"]))
                   if no == f"host:{hid}"}
        portas = [i for i in sorted(self.mundo.ctx.interfaces.get(hid, {}).values(), key=lambda i: i.nome)
                  if i.descricao or i.nome in ligadas]  # porta sem descrição e sem ligação não diz nada
        visto = {**self._host(hid), "portas": [
            {"nome": self._porta(hid, i.nome), **({"descricao": self._texto(i.descricao, hid)} if i.descricao else {})}
            for i in portas[:MAX_PORTAS]]}
        if len(portas) > MAX_PORTAS:
            visto["portas_omitidas"] = len(portas) - MAX_PORTAS
        recorte = self._recorte(ligacoes)
        return {**visto, "hosts": [h for h in recorte["hosts"] if h["id"] != hid], "ligacoes": recorte["ligacoes"]}

    def ver_vizinhanca(self, hid: str, saltos=1) -> dict:
        recorte = correlacao.vizinhanca(self.mundo.resultado, hid, 2 if saltos == 2 else 1)
        if recorte is None:
            return {"erro": "host desconhecido"}
        return self._recorte([ligacao for ligacao in recorte["ligacoes"] if not _so_gerencia(ligacao)])

    def executar(self, nome, argumentos: dict) -> tuple[str, bool]:
        """Uma chamada de ferramenta → (texto para a IA, acabou?). Nunca levanta: o erro volta como texto."""
        try:
            if nome == "buscar_hosts":
                saida = self.buscar_hosts(argumentos["texto"])
            elif nome == "ver_host":
                saida = self.ver_host(_id(argumentos["id"]))
            elif nome == "ver_vizinhanca":
                saida = self.ver_vizinhanca(_id(argumentos["id"]), argumentos.get("saltos"))
            elif nome == "propor_ligacao":
                return self.propor(argumentos), False
            elif nome == "encerrar":
                return "caso encerrado", True
            else:
                return ("ferramenta desconhecida. Use buscar_hosts, ver_host, ver_vizinhanca, propor_ligacao "
                        "ou encerrar"), False
        except (KeyError, TypeError, ValueError, AttributeError):
            return "argumentos inválidos", False
        return _dados(saida), False

    def propor(self, proposta) -> str:
        """RF-05. Devolve `aceita` ou o motivo da recusa; a recusada conta em `descartadas`."""
        try:
            motivo = self._validar(proposta)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            motivo = "proposta fora do formato"
        if motivo:
            self.descartadas += 1
            return "recusada: " + motivo
        return "aceita"

    def _validar(self, p: dict) -> str | None:
        a, b, hosts = _id(p["a"]), _id(p["b"]), self.mundo.ctx.hosts
        if a == b or a not in hosts or b not in hosts:
            return "host desconhecido"
        if not {a, b} <= self.hosts:
            return "host que não foi mostrado neste caso"
        if self.caso["host"] not in (a, b):
            return "uma das pontas precisa ser o host do caso"
        if p["camada"] not in CAMADAS:
            return "camada inválida"
        portas, mostradas = [], []
        for hid, mostrada in ((a, p.get("porta_a")), (b, p.get("porta_b"))):
            real = None
            if mostrada:
                real = self.portas.get((hid, mostrada)) if isinstance(mostrada, str) else None
                if not real:
                    return "porta que não foi mostrada neste caso"
            portas.append(real)
            mostradas.append(mostrada or None)
        confianca = p["confianca"]
        if isinstance(confianca, bool) or not isinstance(confianca, (int, float)) or not confianca >= 1:
            return "confiança inválida"
        citadas = p["provas"]
        if not isinstance(citadas, list) or not citadas:
            return "falta a prova"
        citadas = citadas[:4]  # só as que ficam guardadas sustentam a proposta
        # A prova precisa estar, letra por letra, no que foi mostrado de um dos dois hosts, e ao menos uma tem de
        # ser porta ou descrição de um deles que traz o nome do outro: o nome do próprio host (mesmo parecido com
        # o do outro), palavra de rede ou texto de terceiro não ligam ninguém. `[…]` não é prova.
        # ponytail: host cujo nome só tem palavra de rede (`_distintas` vazio) não recebe proposta; se aparecer um
        # assim, comparar pelo núcleo inteiro (RD-01).
        amarra = False
        for citada in citadas:
            if not isinstance(citada, str) or OCULTO in citada or sum(c.isalnum() for c in citada) < 3:
                return "prova que não existe literalmente no material"
            trecho = citada.strip()
            donos = [hid for hid in (a, b) if any(trecho in texto for texto in self.textos.get(hid, ()))]
            if not donos and not any(trecho in self.mundo.host(hid)["nome"] for hid in (a, b)):
                return "prova que não existe literalmente no material dos dois hosts"
            amarra = amarra or any(_distintas(trecho) & _distintas(self.mundo.nomes[b if hid == a else a])
                                   for hid in donos)
        if not amarra:
            return "nenhuma prova liga os dois hosts: cite a porta ou a descrição de um que traz o nome do outro"
        nova = {"de": self.caso["host"], "a": a, "b": b, "porta_a": portas[0], "porta_b": portas[1],
                "camada": p["camada"], "confianca": min(TETO, int(confianca)),  # RD-15: o teto da fonte
                "provas": [citada.strip() for citada in citadas],
                "motivo": " ".join(str(p.get("motivo") or "").split())[:300]}
        # Regra antes de IA (RD-17, RD-28): a mesma conferência que o funil faz, com a porta já levada para onde a
        # ligação é desenhada (LAG, porta-mãe da VLAN).
        recusa = correlacao.conferir(self.mundo.regras, _prova(nova))
        if recusa:
            return recusa
        crua = {**nova, "porta_a": mostradas[0], "porta_b": mostradas[1]}
        del crua["de"]
        mesma = ("a", "b", "porta_a", "porta_b", "camada")
        ficam = [n for n, x in enumerate(self.propostas) if any(x[c] != nova[c] for c in mesma)]
        self.propostas = [self.propostas[n] for n in ficam] + [nova]
        self.aceitas = [self.aceitas[n] for n in ficam] + [crua]
        return None

    def rever(self, cruas) -> None:
        """RF-07: resposta guardada só vale enquanto a rede de hoje a sustenta. Cada proposta passa de novo pelo
        validador, com os dois hosts mostrados como `ver_host` os mostra: se a prova citada, a porta ou a regra
        mudou, ela cai, mesmo que a IA a tenha visto por ferramenta e o hash do caso continue igual."""
        for crua in cruas:
            if isinstance(crua, dict):
                for ponta in ("a", "b"):
                    self.ver_host(_id(crua.get(ponta)))
            self.propor(crua)


def _prova(proposta: dict) -> Prova | None:
    """Proposta validada → prova `ia` para o funil. Linha de cache fora do formato vale como proposta nenhuma."""
    try:
        a, b = f"host:{proposta['a']}", f"host:{proposta['b']}"
        citadas = "; ".join(f'"{citada}"' for citada in proposta["provas"])
        texto = f"proposta da IA: {proposta['motivo'] or 'sem motivo'} (cita {citadas})"
        return Prova("ia", f"host:{proposta.get('de') or proposta['a']}", a, proposta["porta_a"], b, proposta["porta_b"],
                     texto, camada=str(proposta["camada"]), peso=max(1, min(TETO, int(proposta["confianca"]))))
    except (KeyError, TypeError, ValueError):
        return None


def _linha_de_vizinhos(linha: str, palavras_de_host) -> bool:
    """RD-26: da saída SSH crua só passa linha de tabela de vizinhos, a que traz uma porta ou o nome de um host."""
    def porta(pedaco: str) -> bool:
        return (interfaces.parece_porta(pedaco) and any(c.isdigit() for c in pedaco)
                and ("/" in pedaco or any(c.isalpha() for c in pedaco)))

    return any(porta(pedaco) for pedaco in linha.split()) or bool(_distintas(linha) & palavras_de_host)


def _literal(valor, texto: str) -> bool:
    """O valor está no texto, inteiro: não vale um pedaço de outra palavra, de outra porta (`1/1` de `1/1/1`) nem
    de um MAC."""
    return (isinstance(valor, str) and bool(valor.strip())
            and re.search(r"(?<![\w.:/-])" + re.escape(valor.strip()) + r"(?![\w-]|[.:/][\w\[])", texto) is not None)


def _do_ssh(mundo, hid: str, vizinhos) -> list:
    """RF-10: os vizinhos que a IA leu na saída SSH de um host → provas `ia`. A IA só leu a tabela: quem casa o nome
    com um host é a RD-02, aqui, e nome ambíguo, pela metade ou que não é host não vira nada (RD-26). É proposta,
    com o teto da fonte (RD-15), e não prova `ssh`: saída que nenhum leitor entende não mede (RD-14). Porta só a
    que o Zabbix conhece no host; as outras o funil recusaria."""
    # ponytail: porta com mais de um vizinho é segmento (RD-18), e proposta não cria segmento: as ligações dela
    # saem sem a porta local, para não virarem conflito entre si (RD-17). Segmento por proposta, se a rede pedir.
    conhecidas, eu, por_porta, casados = mundo.ctx.interfaces, f"host:{hid}", {}, []
    for vizinho in vizinhos:
        vizinho = vizinho if isinstance(vizinho, dict) else {}
        nome, local, remota = (vizinho.get(campo) for campo in ("vizinho", "porta_local", "porta_remota"))
        if not isinstance(nome, str):  # linha de cache de outra versão
            continue
        local = local if isinstance(local, str) and local in conhecidas.get(hid, {}) else None
        por_porta.setdefault(local, set()).add(nome)
        alvo, _ = mundo.ctx.indice.casar(nome, hid)
        # Só o nome inteiro, exato ou pelo núcleo (RD-01): a higienização pode ter escondido um pedaço do que o
        # vizinho anuncia (`[…] POP-ALFA`), e o sufixo que sobrou casaria com um host que não é ele.
        nomes = {mundo.ctx.hosts[alvo].get(campo) for campo in ("host", "name")} - {None, ""} if alvo else ()
        if provas.nucleo(nome) in map(provas.nucleo, nomes):
            remota = interfaces.limpar_porta_remota(remota) if isinstance(remota, str) else None  # RD-05
            casados.append((alvo, local, remota if remota in conhecidas.get(alvo, {}) else None, nome))
    saida = []
    for alvo, local, remota, nome in casados:
        local = local if len(por_porta[local]) == 1 else None
        citadas = "; ".join(f'"{citada}"' for citada in (local, nome, remota) if citada)
        saida.append(Prova("ia", eu, eu, local, f"host:{alvo}", remota,
                           f"proposta da IA: vizinho lido na saída SSH de formato desconhecido (cita {citadas})"))
    return saida


def fila_de_decisao(resultado) -> list:
    """RF-06, a fila da mesa (feature 006): ligações com prova `ia` que ninguém aceitou ainda, da mais confiável
    para a menos. São as que só a `ia` sustenta e as das regras que estão em conflito e a `ia` reforçou: proposta
    igual a ligação das regras sem conflito nem entra no funil. A rejeitada também não chega ao resultado (RD-28)."""
    def fontes(ligacao):
        return {p["fonte"] for p in ligacao["provas"]}

    return sorted((l for l in resultado.ligacoes if "ia" in fontes(l) and "manual" not in fontes(l)),
                  key=lambda l: (-l["confianca"], l["id"]))


class Investigador:
    """A fila (RF-04), os limites (RF-08), o cache (RF-07) e o que sai para o funil. `rodar` faz um ciclo inteiro;
    `laco` é a linha de execução própria, acordada por `avisar` depois de cada ciclo de estrutura (T011)."""

    def __init__(self, provedor, con, cfg, relogio=time.time, prompts=PROMPTS):
        self._provedor, self._con, self._relogio = provedor, con, relogio
        self._casos_ciclo, self._tokens_dia = cfg.ia_casos_ciclo, cfg.ia_tokens_dia
        self._prompts = carregar_prompts(prompts)
        self._ferramentas = ferramentas(self._prompts["esquema propostas"])
        self.propostas = ()  # provas `ia` em vigor; trocadas por referência, e só quando mudam
        self.mapas = ()  # RF-09: recortes sugeridos, para a mesa aceitar ou renomear
        self.contadores = {"casos": 0, "propostas": 0, "descartadas": 0, "tokens": 0}  # T014
        self._falhou = False
        self._mundo, self._perguntas, self._parou = None, 0, ""
        self._dia, self._gasto = None, 0
        self._trava = threading.Lock()  # uma pergunta por vez, venha de `rodar` ou de `interpretar_ssh`
        self._pedido, self._evento = None, threading.Event()

    @property
    def situacao(self) -> str:
        """O `ia` do `/saude`: o provedor em uso, ou `indisponivel` desde a última pergunta que falhou."""
        return "indisponivel" if self._falhou else self._provedor.nome

    def gastar(self, tokens: int) -> None:
        """Feature 009: o que a conversa do mapa gastou entra na mesma conta do dia (RF-08). Sem trava, que aqui fica
        presa durante a pergunta inteira: a conta é teto de gasto, e uma soma perdida na corrida não a derruba."""
        self._gasto += tokens

    def _banco(self, funcao, *args, falta=None):
        try:
            return funcao(self._con, *args)
        except sqlite3.Error as e:  # sem cache o investigador ainda funciona; o limite do dia segura o gasto
            log.error("banco falhou (%s): o investigador segue sem cache", type(e).__name__)
            return falta

    def _limite(self) -> str:
        """RF-08: o motivo para não perguntar agora, ou vazio."""
        dia = int(self._relogio()) // 86400
        if dia != self._dia:  # dia novo (UTC) ou agente recém-ligado: o que já foi gasto hoje está no cache
            self._dia, self._gasto = dia, self._banco(banco.tokens_desde, dia * 86400, falta=0)
        if self._perguntas >= self._casos_ciclo:
            return "limite de casos por ciclo"
        if self._gasto >= self._tokens_dia:
            return "limite de tokens do dia"
        return ""

    def _com_cache(self, secao: str, material: dict, perguntar) -> dict | None:
        """RF-07 e RF-08: a resposta guardada para este material ou, se nada impedir, a de `perguntar(sistema)` →
        (resposta, tokens), que fica guardada. None quando um limite ou a IA fora do ar impediu a pergunta: o mapa
        segue, e as respostas já guardadas continuam valendo. O prompt entra no hash: editá-lo refaz as perguntas."""
        sistema = self._prompts[secao]

        def chave() -> str:
            # O modo entra no hash dos casos: resposta dada em dossiê fechado não vale para quando houver ferramentas.
            modo = self._provedor.com_ferramentas if secao == "investigador" else None
            texto = json.dumps([sistema, material, modo], sort_keys=True, ensure_ascii=False)
            return hashlib.sha256(texto.encode()).hexdigest()

        with self._trava:
            resposta = self._banco(banco.cache_ler, chave())
            if resposta is not None or self._parou:
                return resposta
            self._parou = self._limite()
            if self._parou:
                return None
            self._perguntas += 1
            try:
                resposta, tokens = perguntar(sistema)
            except ia.ErroIA as e:  # o texto do ErroIA é do próprio agente: pode ir para o log
                self._parou, self._falhou = f"IA fora do ar ({e})", True
                if e.tokens:  # RF-08: o que o caso gastou antes de falhar também entra na conta do dia
                    self._gasto += e.tokens
                    perdidos = f"sem-resposta:{self._dia}"
                    antes = int((self._banco(banco.cache_ler, perdidos) or {}).get("tokens") or 0)
                    self._banco(banco.cache_gravar, perdidos, {"tokens": antes + e.tokens}, int(self._relogio()))
                return None
            self._falhou = False
            self._gasto += tokens
            resposta["tokens"] = tokens
            self._banco(banco.cache_gravar, chave(), resposta, int(self._relogio()))  # o modo de agora, se mudou
            return resposta

    def _investigar(self, mundo: Mundo, caso: dict, numero: int) -> dict | None:
        sessao = Sessao(mundo, caso)
        material = sessao.abertura()

        def perguntar(sistema):
            # O número do caso (`c1`, como no roadmap) vai na pergunta e fica fora do hash: a posição na fila muda
            # sem o material mudar. O que resta dos tokens do dia é o teto do caso (RF-08).
            resposta, tokens = ia.resolver(self._provedor, sistema, _dados({"caso": f"c{numero}", **material}),
                                           self._ferramentas, sessao.executar, self._prompts["esquema propostas"],
                                           orcamento=self._tokens_dia - self._gasto)
            for proposta in _lista(resposta, "propostas"):  # dossiê fechado: as propostas vêm na resposta
                sessao.propor(proposta)
            return {"propostas": sessao.aceitas, "descartadas": sessao.descartadas}, tokens

        return self._com_cache("investigador", material, perguntar)

    def _nomear(self, mundo: Mundo, hosts) -> dict | None:
        """RF-09: a IA só escolhe nome e agrupa ids que recebeu. `hosts` é uma comunidade (D-04)."""
        ids = set(hosts)
        pares = {tuple(sorted((l["a"][5:], l["b"][5:]), key=ordem))
                 for hid in hosts for l in mundo.do_host.get(hid, ())
                 if l["a"].startswith("host:") and l["b"].startswith("host:") and {l["a"][5:], l["b"][5:]} <= ids}
        material = {"hosts": [mundo.host(hid) for hid in hosts],
                    "ligados": [list(par) for par in sorted(pares, key=lambda par: (ordem(par[0]), ordem(par[1])))]}

        def perguntar(sistema):
            resposta, tokens = self._provedor.perguntar(sistema, _dados(material), self._prompts["esquema mapas"])
            validos, descartadas = [], 0
            for sugestao in _lista(resposta, "mapas"):
                nome = " ".join(str(sugestao.get("nome") or "").split())[:MAX_NOME] if isinstance(sugestao, dict) else ""
                hosts = _lista(sugestao, "hosts")
                grupo = sorted({_id(h) for h in hosts if isinstance(h, str)}, key=ordem)
                repetido = any(grupo == valido["hosts"] for valido in validos)  # o id do recorte sai dos hosts
                if nome and hosts and all(isinstance(h, str) and _id(h) in ids for h in hosts) and not repetido:
                    validos.append({"nome": nome, "hosts": grupo})
                else:  # sem nome, vazia, com id que não foi enviado, ou os mesmos hosts de outra sugestão
                    descartadas += 1
            return {"mapas": validos, "descartadas": descartadas}, tokens

        return self._com_cache("mapas", material, perguntar)

    def rodar(self, leitura, lembradas=(), decisoes=()) -> None:
        """Um ciclo: monta a fila, responde cada caso pelo cache ou pela IA, e troca `propostas` e `mapas`."""
        inicio = time.monotonic()
        mundo = Mundo(leitura, lembradas, decisoes)
        with self._trava:
            self._mundo, self._perguntas, self._parou = mundo, 0, ""
            self._parou = self._limite()  # também põe em dia a conta dos tokens de hoje
        propostas, mapas, respondidos, descartadas = set(), [], 0, 0
        for numero, caso in enumerate(casos(mundo, self._provedor.com_ferramentas), 1):
            if caso["tipo"] == "ssh":  # RF-10: a IA lê a tabela, a RD-02 casa os nomes e as regras conferem
                host = mundo.ctx.hosts[caso["host"]]
                resposta = self._ler_ssh(caso["saida"], coleta.fabricante(host))
                if resposta is not None:
                    respondidos += 1
                    lidas = _do_ssh(mundo, caso["host"], _lista(resposta, "vizinhos"))
                    recusadas = [p for p in lidas if correlacao.conferir(mundo.regras, p)]
                    descartadas += int(resposta.get("descartadas") or 0) + len(recusadas)
                    propostas.update(p for p in lidas if p not in recusadas)
                continue
            if not caso["candidatos"] and not self._provedor.com_ferramentas:
                continue  # as ferramentas foram recusadas neste ciclo: órfão sem indício não tem o que propor sem elas
            resposta = self._investigar(mundo, caso, numero)
            if resposta is not None:
                respondidos += 1
                # Da IA ou do cache, a resposta passa pelo validador com a rede de agora, em sessão limpa.
                revisao = Sessao(mundo, caso)
                revisao.abertura()
                revisao.rever(_lista(resposta, "propostas"))
                descartadas += int(resposta.get("descartadas") or 0) + revisao.descartadas
                propostas.update(filter(None, map(_prova, revisao.propostas)))
        # RD-30: a comunidade não é mapa. É só de onde sai a sugestão, que vira mapa se uma pessoa aceitar na mesa.
        for comunidade in mundo.resultado.comunidades:
            resposta = self._nomear(mundo, comunidade)
            descartadas += int((resposta or {}).get("descartadas") or 0)
            for sugestao in _lista(resposta, "mapas"):
                ident = "ia:" + hashlib.sha256("|".join(sugestao["hosts"]).encode()).hexdigest()[:12]
                mapas.append({"id": ident, "nome": sugestao["nome"], "origem": "ia", "hosts": sugestao["hosts"]})
        novas = tuple(sorted(propostas, key=lambda p: (p.chave, p.camada, p.texto)))
        if novas != self.propostas:  # o ciclo refaz as ligações quando esta referência muda
            self.propostas = novas
        self.mapas = tuple(mapas)
        self.contadores = {"casos": respondidos, "propostas": len(novas), "descartadas": descartadas, "tokens": self._gasto}
        # Só contagens e texto do próprio agente: nome nenhum vai para o log (RD-26).
        log.info("investigador (%s): %d casos respondidos, %d perguntas novas, %d propostas, %d descartadas, "
                 "%d recortes de mapa, %d tokens hoje%s, %.1f s", self.situacao, respondidos, self._perguntas,
                 len(novas), descartadas, len(mapas), self._gasto, f"; parou por {self._parou}" if self._parou else "",
                 time.monotonic() - inicio)

    def interpretar_ssh(self, saida: str, fabricante: str) -> list:
        """RF-10: saída SSH de formato desconhecido (feature 004) → [{"porta_local", "vizinho", "porta_remota"}].
        Da saída só vão as linhas de tabela de vizinhos, higienizadas (RD-26), e cada campo devolvido precisa
        existir literalmente nelas. Casar `vizinho` com host fica com quem chama (`_do_ssh`, no ciclo). Sem cache,
        espera a IA: chame da linha do investigador, não da leitura. Antes do primeiro ciclo, ou com a IA parada,
        devolve vazio."""
        return _lista(self._ler_ssh(saida, fabricante), "vizinhos")

    def _ler_ssh(self, saida: str, fabricante: str) -> dict | None:
        """A resposta de `interpretar_ssh` como fica no cache, com `descartadas`; None se não houve o que
        perguntar ou se a pergunta não pôde ser feita. As linhas são as de `coleta._linhas`, como nos leitores:
        quebra só em `\\n`, para um nome anunciado não abrir linha nova na tabela (RD-27)."""
        mundo = self._mundo
        if mundo is None:
            return None
        linhas = [higienizar(linha, mundo.vocabulario) for linha in coleta._linhas(str(saida))
                  if _linha_de_vizinhos(linha, mundo.palavras)][:MAX_LINHAS]
        texto = "\n".join(linhas)
        if not texto:
            return None
        fabricante = str(fabricante).strip().lower()  # só a lista fechada do contrato: não é texto livre (RD-26)
        material = {"fabricante": fabricante if fabricante in FABRICANTES else "outro", "saida": texto}

        def perguntar(sistema):
            pergunta = _dados(f"fabricante: {material['fabricante']}\n{texto}")
            resposta, tokens = self._provedor.perguntar(sistema, pergunta, self._prompts["esquema ssh"])
            validos, descartadas = [], 0
            for vizinho in _lista(resposta, "vizinhos"):
                vizinho = vizinho if isinstance(vizinho, dict) else {}
                campos = {c: vizinho.get(c) for c in ("porta_local", "vizinho", "porta_remota")}
                nome = campos["vizinho"]
                if (_literal(nome, texto) and OCULTO not in nome and sum(c.isalnum() for c in nome) >= 3
                        and all(v is None or _literal(v, texto) for v in campos.values())):
                    validos.append({c: v.strip() if v else None for c, v in campos.items()})
                else:
                    descartadas += 1
            return {"vizinhos": validos, "descartadas": descartadas}, tokens

        return self._com_cache("ssh", material, perguntar)

    def avisar(self, leitura, lembradas=(), decisoes=()) -> None:
        """Chamado pelo ciclo de estrutura: deixa o pedido e volta na hora. Se outro chegar antes, vale o mais novo."""
        self._pedido = (leitura, tuple(lembradas), tuple(decisoes))
        self._evento.set()

    def laco(self) -> None:
        while True:
            self._evento.wait()
            self._evento.clear()
            try:
                self.rodar(*self._pedido)
            except Exception as e:  # o texto do erro pode trazer nome vindo da rede (RD-26): só o tipo e o lugar
                onde = traceback.extract_tb(e.__traceback__)[-1]
                log.error("investigador falhou (%s em %s:%d); o mapa segue sem ele",
                          type(e).__name__, os.path.basename(onde.filename), onde.lineno)
