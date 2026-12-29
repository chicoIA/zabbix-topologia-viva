# SPDX-License-Identifier: AGPL-3.0-or-later
"""O que as pessoas definiram, para além do diário: a posição padrão de cada mapa (RD-39) e a cópia que serve em outro Zabbix (RD-40).
A cópia leva o nome de cada host, mapa e proxy citado, porque os ids mudam de um Zabbix para outro. O banco fica em `banco.py`."""
import contextlib
import json
import logging
import os
import re
import time
from collections import Counter

from . import banco, correlacao, provas, tipos, trafego, zabbix

log = logging.getLogger("agente.guardados")
FORMATO, VERSAO = "topologia-viva", 1
DIAS = 30  # quantas cópias ficam na pasta
NINGUEM = "0"  # em um mapa guardado, o host que não existe neste Zabbix
ESTRAGADA = "Este arquivo está incompleto ou estragado. Nada foi mudado."
DA_REDE_INTEIRA = ("todos", "total", "livre")
MAX_LUGARES, MAX_ID, LONGE = 20_000, 400, 10_000_000
_NO = re.compile(r"servidor|(?:host|proxy):[0-9]+|segmento:[0-9]+:.*", re.S)
_MAPA = re.compile(r"[A-Za-z0-9:_.-]{1,64}")
_GUARDADO = re.compile(r"(?:manual|ia):[0-9a-f]{12}")
_DE_LIGACAO = re.compile(r"(?:tipo:)?lig:[0-9a-f]{12}")
_DE_TIPO = re.compile(r"tipo:(?:lig:[0-9a-f]{12}|host:[0-9]{1,20})")
_DE_ITEM = re.compile(rf"tipo:porta:[0-9]{{1,20}}:[0-9a-f]{{12}}:(?:{'|'.join(trafego.PAPEIS)})")
# Um id do Zabbix dentro de outro: `host:101`, `segmento:101:ether1`, `host:101|ether1`, `ilha:host:101`, `tipo:porta:101:…`, `zabbix:3`.
_COM_ID = re.compile(r"((?:ilha:|tipo:)?(host|segmento|porta|proxy|zabbix):)([0-9]+)(?=$|[:|])")
_DE_QUE = {"host": "hosts", "segmento": "hosts", "porta": "hosts", "proxy": "proxies", "zabbix": "mapas"}


class Recusa(Exception):
    """O arquivo não serve. O texto é frase fixa, para a página: o que veio nele não volta na resposta (RD-27)."""


class _SemPar(Exception):
    """Cita algo que não existe neste Zabbix."""


# ---- Posição padrão ----

def lugares_validos(lugares) -> bool:
    """{id do nó: [x, y] ou [x, y, bairro]}, como a página os guarda (`posicoes`, em grafo.js)."""
    def um(no, lugar) -> bool:
        return (isinstance(no, str) and len(no) <= MAX_ID and bool(_NO.fullmatch(no)) and isinstance(lugar, list) and len(lugar) in (2, 3)
                and all(type(v) in (int, float) and abs(v) <= LONGE for v in lugar[:2])
                and all(isinstance(v, str) and len(v) <= MAX_ID for v in lugar[2:]))
    return isinstance(lugares, dict) and len(lugares) <= MAX_LUGARES and all(um(no, lugar) for no, lugar in lugares.items())


# ---- A cópia ----

class _Troca:
    """Os ids de uma cópia postos nos deste Zabbix. `pares`: {"hosts": {id de lá: id daqui}, "mapas": …, "proxies": …}; o que não está neles
    não existe aqui. `principal`: hostid → a visão que responde pelo equipamento (RD-02), que também pode ser outra em outro Zabbix.
    `secundarias`: os hostids de lá que não respondiam pelo deles."""

    def __init__(self, pares: dict, principal: dict | None = None, secundarias=frozenset()):
        self._pares, self._principal, self._secundarias, self._ligacoes = pares, principal or {}, secundarias, {}

    def texto(self, texto: str, exato: bool = False) -> str:
        """O id do Zabbix que há no começo de um id do mapa. O que não tem nenhum (`servidor`, `tag:…`, `manual:…`) fica como está. Com
        `exato`, o host é ele mesmo, e não a visão principal."""
        achado = _COM_ID.match(texto)
        if not achado:
            return texto
        novo = self._pares[_DE_QUE[achado[2]]].get(achado[3])
        if not novo:
            raise _SemPar
        return achado[1] + (novo if exato or _DE_QUE[achado[2]] != "hosts" else self._principal.get(novo, novo)) + texto[achado.end():]

    def _ou_nada(self, fazer, *args):
        try:
            return fazer(*args)
        except _SemPar:
            return None

    def decisao(self, d: dict) -> dict:
        item = d["id"].startswith(tipos.DE_PORTA)  # em `b`, o host de quem é o item, que pode ser outra visão (trafego.linha)
        novo = {**d, "id": self.texto(d["id"]), "a": self.texto(d["a"]), "b": self.texto(d["b"], exato=item)}
        if not _DE_LIGACAO.fullmatch(d["id"]):  # tipo de um host, ou item de uma porta: o id já saiu pronto
            return novo
        inicio, era = d["id"][:-16], d["id"][-16:]
        if novo["a"] == novo["b"]:  # lá eram dois equipamentos, e aqui são duas visões do mesmo
            raise _SemPar
        if novo["b"] < novo["a"]:  # RD-29: as pontas vão em ordem de texto, e a porta vai junto
            novo |= {"a": novo["b"], "porta_a": novo["porta_b"], "b": novo["a"], "porta_b": novo["porta_a"]}
        pontas = ("a", "porta_a", "b", "porta_b", "camada")
        # A definição que seguiu a ligação para outra camada (RD-36) tem id que não sai das pontas: fica, e vale pelo par.
        if correlacao._id(*(d[c] for c in pontas)) == era:
            self._ligacoes[era] = correlacao._id(*(novo[c] for c in pontas))
        return {**novo, "id": inicio + self._ligacoes.get(era, era)}

    def _chave(self, chave: str) -> str:
        if _DE_LIGACAO.fullmatch(chave):
            return chave[:-16] + self._ligacoes.get(chave[-16:], chave[-16:])
        return self.texto(chave)

    def _diario(self, correcoes: list) -> tuple[list, dict, set, int]:
        """(as correções com os ids daqui, {id: a decisão que vale, ou None} dos que mudaram de história, os ids de lá que caíram, quantas
        caíram). A correção que decidiu sobre o que não existe aqui cai inteira: decisão sem linha no diário ninguém desfaz. Quem ficou
        guarda, em cada id, o que havia antes dele sem ela, como em `banco.desfazer`. É também a conta de quando dois equipamentos de lá
        são visões de um só aqui, e duas histórias viram uma."""
        lidas, origens, mexidos = [], {}, set()
        for c in sorted(correcoes, key=lambda c: c["n"]):
            escritas, cai = {}, False
            for e in c["decisoes"]:
                depois, antes = self._ou_nada(self.decisao, e["depois"]), e["antes"] and self._ou_nada(self.decisao, e["antes"])
                if depois is None:
                    cai = True
                    continue
                ident, de = depois["id"], [self._ou_nada(self.texto, no, True) or f"host:{NINGUEM}" for no in e.get("de", ())]
                origens.setdefault(ident, set()).add(e["depois"]["id"])
                if len(origens[ident]) > 1 or (e["antes"] and not antes):
                    mexidos.add(ident)
                ja = escritas.get(ident)  # a troca de uma visão pela outra: aqui é uma ligação só, e vale o que a correção disse por último
                escritas[ident] = {**e, "depois": depois, "antes": ja["antes"] if ja else antes,
                                   **({"de": sorted({*(ja or {}).get("de", ()), *de})} if "de" in e else {})}
            if cai and c["desfeita_em"] is None:
                mexidos |= escritas.keys()
            lidas.append((c, escritas, cai))
        corrente, ficam, cairam = {}, [], set()
        for c, escritas, cai in lidas:
            for ident, e in escritas.items():
                if c["desfeita_em"] is None and ident in mexidos:
                    e["antes"] = corrente.setdefault(ident, e["antes"])
                    if not cai:
                        corrente[ident] = e["depois"]
            if cai:
                cairam |= {e["depois"]["id"] for e in c["decisoes"]}
                continue
            # O id de usuário também muda: sem o nome, quem tem esse número aqui passaria por autor.
            nomes = {campo: c[campo] or f"usuário {c[quem]}" for campo, quem in (("nome", "autor"), ("desfeita_nome", "desfeita_por")) if c[quem]}
            chaves = {self._ou_nada(self._chave, chave) for chave in c["chaves"]} - {None}
            ficam.append({**c, **nomes, "decisoes": list(escritas.values()), "chaves": sorted(chaves)})
        return ficam, corrente, cairam, len(lidas) - len(ficam)

    def mapa_aceito(self, m: dict) -> dict:
        """O mapa que perdeu host leva `NINGUEM` no lugar dele: conta como host que falta, e o módulo só o mostra ao Super Admin (RD-30).
        Quem respondia pelo equipamento lá dá lugar a quem responde aqui, que é o nó com as ligações."""
        novos = [(h, self._pares["hosts"].get(h)) for h in m["hosts"]]
        ficam = list(dict.fromkeys(n if h in self._secundarias else self._principal.get(n, n) for h, n in novos if n))
        if m["hosts"] and not ficam and not m["tags"]:
            raise _SemPar
        return {**m, "hosts": ficam + [NINGUEM] * any(not n for _, n in novos)}

    def posicao(self, p: dict) -> dict:
        """Cada visão de um equipamento é um nó, com o lugar dela. A porta de segmento é da principal."""
        mapa, lugares = self.texto(p["mapa"]), {}
        for no, lugar in p["lugares"].items():
            aqui = self._ou_nada(self.texto, no, not no.startswith("segmento:"))
            if aqui:
                bairro = [self._ou_nada(self.texto, b, True) for b in lugar[2:]]
                lugares.setdefault(aqui, lugar[:2] if None in bairro else lugar[:2] + bairro)  # o bairro sumiu, e o equipamento não
        if p["lugares"] and not lugares:
            raise _SemPar
        return {**p, "mapa": mapa, "lugares": lugares}

    def tudo(self, tabelas: dict) -> tuple[dict, int]:
        """(as tabelas com os ids daqui, quantas correções, definições, mapas e posições ficaram de fora)."""
        ficam, corrente, cairam, fora = self._diario(tabelas["correcao"])
        saida = {"correcao": ficam}
        for tabela, fazer in (("decisao", self.decisao), ("definicao", self.decisao), ("mapa_aceito", self.mapa_aceito), ("posicao", self.posicao)):
            linhas = [(linha, self._ou_nada(fazer, linha)) for linha in tabelas[tabela]]
            fora += sum(nova is None and linha.get("id") not in cairam for linha, nova in linhas)
            saida[tabela] = [nova for _, nova in linhas if nova]
        for tabela in ("decisao", "definicao"):
            # As de antes do diário podem se juntar também: vale a mais nova.
            valem = {d["id"]: d for d in sorted(saida[tabela], key=lambda d: d["decidido_em"]) if d["id"] not in corrente}
            valem |= {i: d for i, d in corrente.items() if d and i.startswith(tipos.PREFIXO) == (tabela == "definicao")}
            saida[tabela] = list(valem.values())
        return saida, fora


class _Citados(dict):
    """Serve de `pares` para anotar os ids que as tabelas citam: responde cada um com ele mesmo."""
    def get(self, ident, padrao=None):
        return None if ident == NINGUEM else self.setdefault(ident, ident)


def _citados(tabelas: dict) -> dict:
    citados = {de_que: _Citados() for de_que in ("hosts", "mapas", "proxies")}
    _Troca(citados).tudo(tabelas)
    return citados


def _hosts(leitura, api, **procura) -> dict:
    """{hostid: {"host": nome técnico, "nome": visível}} da leitura e, com `procura` (`hostids` ou `filter`), também os que ela não traz: o
    host desligado no Zabbix não aparece no mapa, e o que se disse dele não pode se perder por isso."""
    achados = list(leitura.hosts)
    if procura:
        try:
            achados += api.chamar("host.get", {"output": ["hostid", "host", "name"], **procura})
        except zabbix.ErroZabbix:
            raise Recusa("O Zabbix não respondeu ao agente agora. Tente de novo em um minuto.") from None
    return {str(h["hostid"]): {"host": h.get("host") or "", "nome": h.get("name") or ""} for h in achados}


def exportar(tabelas: dict, leitura, api) -> dict:
    """A cópia do que está em `tabelas` (`banco.das_pessoas`), com o nome de cada host, mapa e proxy citado."""
    citados = _citados(tabelas)
    faltam = sorted(citados["hosts"].keys() - {str(h["hostid"]) for h in leitura.hosts})
    secundarias = {hid for grupo in provas.visoes(leitura).values() for hid in grupo[1:]}
    nomes = {"hosts": {i: {**h, "principal": i not in secundarias} for i, h in _hosts(leitura, api, **({"hostids": faltam} if faltam else {})).items()},
             "mapas": {str(m["sysmapid"]): m.get("name") or "" for m in leitura.mapas},
             "proxies": {str(p["proxyid"]): p.get("name") or "" for p in leitura.proxies}}
    return {"formato": FORMATO, "versao": VERSAO, "criada_em": int(time.time()),
            **{de_que: {i: nome for i, nome in lista.items() if i in citados[de_que]} for de_que, lista in nomes.items()},
            "tabelas": tabelas}


# As colunas de cada tabela: `t` texto, `i` inteiro, `l` lista de textos, `?` aceita nulo. O resto confere `_conferir`.
_COLUNAS = {
    "decisao": {"id": "t", "a": "t", "porta_a": "t?", "b": "t", "porta_b": "t?", "camada": "t", "veredito": "t", "fontes": "l", "autor": "t",
                "decidido_em": "i"},
    "correcao": {"n": "i", "tipo": "t", "texto": "t", "decisoes": "*", "chaves": "l", "autor": "t", "nome": "t", "feita_em": "i", "versao": "i",
                 "desfeita_por": "t?", "desfeita_nome": "t?", "desfeita_em": "i?", "desfeita_versao": "i?"},
    "mapa_aceito": {"id": "t", "nome": "t", "hosts": "l", "autor": "t", "aceito_em": "i", "origem": "t", "tags": "*"},
    "posicao": {"mapa": "t", "lugares": "*", "autor": "t", "nome": "t", "salvo_em": "i"},
}
_COLUNAS["definicao"] = _COLUNAS["decisao"]
_E = {"t": lambda v: isinstance(v, str), "i": lambda v: type(v) is int and 0 <= v < 2 ** 53,
      "l": lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v), "*": lambda v: True}


def _linha_certa(tabela: str, linha) -> bool:
    colunas = _COLUNAS[tabela]
    return isinstance(linha, dict) and linha.keys() == colunas.keys() and all(
        (linha[c] is None and tipo.endswith("?")) or _E[tipo[0]](linha[c]) for c, tipo in colunas.items())


def _decisao_certa(d) -> bool:
    if not _linha_certa("decisao", d) or not all(_NO.fullmatch(d[ponta]) for ponta in ("a", "b")):
        return False
    if _DE_ITEM.fullmatch(d["id"]):
        return bool(d["porta_a"])  # a chave é a do Zabbix, como ela veio: o agente a guarda sem escolher
    if _DE_TIPO.fullmatch(d["id"]):
        return d["veredito"] in tipos.NOMES
    return bool(_DE_LIGACAO.fullmatch(d["id"])) and d["veredito"] in ("aceita", "rejeitada") and d["camada"] in correlacao._FORCA


def _certa(tabela: str, linha) -> bool:
    if tabela in ("decisao", "definicao"):
        return _decisao_certa(linha) and linha["id"].startswith(tipos.PREFIXO) == (tabela == "definicao")
    if not _linha_certa(tabela, linha):
        return False
    if tabela == "correcao":
        return linha["tipo"] in ("tirar", "trocar", "criar", "decisao") and isinstance(linha["decisoes"], list) and all(
            isinstance(e, dict) and {"depois", "antes"} <= e.keys() <= {"depois", "antes", "de"} and _decisao_certa(e["depois"])
            and (e["antes"] is None or _decisao_certa(e["antes"])) and _E["l"](e.get("de", [])) for e in linha["decisoes"])
    if tabela == "mapa_aceito":
        return bool(_GUARDADO.fullmatch(linha["id"])) and linha["origem"] in ("manual", "ia") and isinstance(linha["tags"], list) and all(
            isinstance(t, dict) and t.keys() == {"tag", "valor"} and all(isinstance(v, str) for v in t.values()) for t in linha["tags"])
    return bool(_MAPA.fullmatch(linha["mapa"])) and lugares_validos(linha["lugares"])


def _conferir(copia) -> dict:
    """As tabelas de uma cópia, conferidas inteiras: o arquivo vem da máquina de alguém, e o mapa de todos passa a sair dele."""
    if not isinstance(copia, dict) or copia.get("formato") != FORMATO:
        raise Recusa("Este arquivo não é uma cópia da Topologia Viva.")
    if type(copia.get("versao")) is not int or copia["versao"] > VERSAO:
        raise Recusa("Esta cópia é de uma versão mais nova da Topologia Viva: atualize esta instalação antes.")
    tabelas, nomes = copia.get("tabelas"), [copia.get(de_que) for de_que in ("hosts", "mapas", "proxies")]
    if (not isinstance(tabelas, dict) or tabelas.keys() != banco.DAS_PESSOAS.keys() or not _E["i"](copia.get("criada_em"))
            or not all(isinstance(linhas, list) and all(_certa(tabela, linha) for linha in linhas) for tabela, linhas in tabelas.items())
            or not all(isinstance(n, dict) for n in nomes)
            or not all(isinstance(h, dict) and {c: type(v) for c, v in h.items()} == {"host": str, "nome": str, "principal": bool} for h in nomes[0].values())
            or not all(isinstance(n, str) for n in (*nomes[1].values(), *nomes[2].values()))):
        raise Recusa(ESTRAGADA)
    return tabelas


def _pares(copia: dict, leitura, api) -> dict:
    """{"hosts": {id de lá: id daqui}, "mapas": …, "proxies": …}, só pelo nome: o mesmo número em outro Zabbix é de outro equipamento."""
    tecnicos, visiveis = {h["host"] for h in copia["hosts"].values()}, {h["nome"] for h in copia["hosts"].values()}
    daqui = _hosts(leitura, api)
    if tecnicos - {h["host"] for h in daqui.values()}:
        for campo, nomes in (("host", tecnicos), ("name", visiveis)):
            daqui |= _hosts(leitura, api, filter={campo: sorted(nomes - {""})})
    por_tecnico = {h["host"]: i for i, h in daqui.items() if h["host"]}
    com_nome = Counter(h["nome"] for h in daqui.values())
    hosts = {i: por_tecnico[h["host"]] for i, h in copia["hosts"].items() if h["host"] in por_tecnico}
    livres = {h["nome"]: i for i, h in daqui.items() if h["nome"] and com_nome[h["nome"]] == 1 and i not in set(hosts.values())}
    for i, h in copia["hosts"].items():  # só depois de todos os técnicos: o nome visível é o palpite de quem sobrou
        if i not in hosts and h["nome"] in livres:
            hosts[i] = livres.pop(h["nome"])
    mapas = {m.get("name"): str(m["sysmapid"]) for m in leitura.mapas if m.get("name")}
    proxies = {p.get("name"): str(p["proxyid"]) for p in leitura.proxies if p.get("name")}
    return {"hosts": hosts, "mapas": {i: mapas[n] for i, n in copia["mapas"].items() if n in mapas},
            "proxies": {i: proxies[n] for i, n in copia["proxies"].items() if n in proxies}}


def preparar(copia, leitura, api) -> tuple[dict, dict]:
    """(as tabelas prontas para este Zabbix, o resumo para a pessoa decidir), sem escrever nada. `Recusa` se o arquivo não serve."""
    tabelas = _conferir(copia)
    citados, pares = _citados(tabelas), _pares(copia, leitura, api)
    achados = citados["hosts"].keys() & pares["hosts"].keys()
    if citados["hosts"] and not achados:
        raise Recusa("Nenhum equipamento desta cópia existe neste Zabbix. Nada foi mudado.")
    prontas, fora = _Troca(pares, {hid: grupo[0] for hid, grupo in provas.visoes(leitura).items()},
                           {i for i, h in copia["hosts"].items() if not h["principal"]}).tudo(tabelas)
    _ensaiar(prontas, leitura)
    return prontas, {
        "criada_em": copia["criada_em"], "equipamentos": len(citados["hosts"]), "achados": len(achados), "de_fora": fora,
        "correcoes": sum(c["desfeita_em"] is None for c in prontas["correcao"]), "definicoes": len(prontas["definicao"]),
        "mapas": len(prontas["mapa_aceito"]), "posicoes": len(prontas["posicao"])}


def _ensaiar(prontas: dict, leitura) -> None:
    """O funil com o que a cópia traz, em um banco à parte. A linha que ele não engole pararia o mapa de todos, e sem uma leitura boa o
    agente nem restauraria outra cópia por cima."""
    # ponytail: o funil compara cada ligação com cada rejeição. Um arquivo feito à mão com milhares delas o prende por minutos; só o Super
    # Admin restaura. Se acontecer com cópia de verdade, indexar as rejeições por par em `correlacao`.
    con = banco.abrir()
    try:
        banco.trocar_das_pessoas(con, prontas, 0)
        correlacao.estruturar(leitura, (), banco.decisoes(con), (), banco.mapas_guardados(con))
    except Exception as e:  # o texto do erro pode trazer nome da rede (RD-26)
        log.warning("cópia recusada no ensaio (%s)", type(e).__name__)
        raise Recusa(ESTRAGADA) from None
    finally:
        con.close()


# ---- As cópias que o agente guarda sozinho ----

def guardar(copia: dict, pasta: str, nome: str) -> None:
    """Escreve a cópia em `pasta`, inteira ou nada, e deixa só as `DIAS` últimas do mesmo tipo, contando com ela. O OSError é de quem chama."""
    os.makedirs(pasta, mode=0o700, exist_ok=True)
    caminho = os.path.join(pasta, f"{nome}.json")
    try:
        with open(os.open(caminho + ".novo", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(copia, f, ensure_ascii=False)
        os.replace(caminho + ".novo", caminho)
    except OSError:  # disco cheio: o pedaço que ficou tiraria do banco o espaço que resta
        with contextlib.suppress(OSError):
            os.remove(caminho + ".novo")
        raise
    tipo = re.compile(re.escape(re.sub(r"[0-9-]+$", "", nome)) + r"[0-9-]+\.json")
    for velha in sorted(n for n in os.listdir(pasta) if tipo.fullmatch(n) and n != f"{nome}.json")[:-(DIAS - 1)]:
        os.remove(os.path.join(pasta, velha))


class CopiaDoDia:
    """RD-40: um arquivo por dia, refeito quando alguém define algo: o de hoje está sempre em dia, e o de ontem fica como o dia acabou."""

    def __init__(self, con, api, pasta: str):
        self._con, self._api, self._pasta, self._ultima = con, api, pasta, None

    def __call__(self, leitura) -> None:
        try:
            nome, tabelas = time.strftime("copia-%Y-%m-%d"), banco.das_pessoas(self._con)
            # Sem nada definido não há o que guardar, a não ser que o arquivo de hoje já diga outra coisa.
            if (nome, tabelas) == self._ultima or not (any(tabelas.values()) or os.path.exists(os.path.join(self._pasta, nome + ".json"))):
                return
            copia = exportar(tabelas, leitura, self._api)
            guardar(copia, self._pasta, nome)
            self._ultima = nome, tabelas
            _conferir(copia)
            log.info("cópia do dia guardada")
        except Recusa as e:  # o Zabbix não respondeu, ou o próprio agente não aceitaria a cópia de volta: melhor saber hoje
            log.error("a cópia do dia não serve: %s", e)
        except Exception as e:  # o mapa não para por causa da cópia; o texto do erro pode trazer nome da rede (RD-26)
            log.error("a cópia do dia falhou (%s)", type(e).__name__)
