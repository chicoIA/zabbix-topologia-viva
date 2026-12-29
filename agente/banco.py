# SPDX-License-Identifier: AGPL-3.0-or-later
"""SQLite do agente: memória de provas (RD-20), decisões humanas (RD-28), o diário das correções (RD-31, feature 009),
cache da IA (feature 005), contagem de coletas LLDP vazias (feature 004), mapas guardados na mesa: os criados na página
(RD-30) e os recortes da IA que alguém aceitou (feature 006), os acessos dos agentes de fora (feature 012), os tipos que uma
pessoa definiu (RD-36) e a hora em que cada estado começou (RD-24), da feature 013, e a posição padrão de cada mapa (RD-39)."""
import itertools
import json
import os
import sqlite3
from dataclasses import asdict

from . import tipos
from .provas import Prova

DIAS_MEMORIA = 7
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS ligacao_vista (
    chave TEXT PRIMARY KEY,
    prova TEXT NOT NULL,
    visto_em INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS decisao (
    id TEXT PRIMARY KEY,
    a TEXT NOT NULL,
    porta_a TEXT,
    b TEXT NOT NULL,
    porta_b TEXT,
    camada TEXT NOT NULL,
    veredito TEXT NOT NULL CHECK (veredito IN ('aceita', 'rejeitada')),
    fontes TEXT NOT NULL,
    autor TEXT NOT NULL,
    decidido_em INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS definicao (
    id TEXT PRIMARY KEY,
    a TEXT NOT NULL,
    porta_a TEXT,
    b TEXT NOT NULL,
    porta_b TEXT,
    camada TEXT NOT NULL,
    veredito TEXT NOT NULL,
    fontes TEXT NOT NULL,
    autor TEXT NOT NULL,
    decidido_em INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS mudanca (
    id TEXT PRIMARY KEY,
    estado TEXT NOT NULL,
    desde INTEGER
);
CREATE TABLE IF NOT EXISTS cache_ia (
    chave TEXT PRIMARY KEY,
    resposta TEXT NOT NULL,
    criado_em INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS coleta_vazia (
    host TEXT PRIMARY KEY,
    relogio TEXT NOT NULL,
    vezes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS mapa_aceito (
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    hosts TEXT NOT NULL,
    autor TEXT NOT NULL,
    aceito_em INTEGER NOT NULL,
    origem TEXT NOT NULL DEFAULT 'ia',
    tags TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS correcao (
    n INTEGER PRIMARY KEY,
    tipo TEXT NOT NULL CHECK (tipo IN ('tirar', 'trocar', 'criar', 'decisao')),
    texto TEXT NOT NULL,
    decisoes TEXT NOT NULL,
    chaves TEXT NOT NULL,
    autor TEXT NOT NULL,
    nome TEXT NOT NULL,
    feita_em INTEGER NOT NULL,
    versao INTEGER NOT NULL,
    desfeita_por TEXT,
    desfeita_nome TEXT,
    desfeita_em INTEGER,
    desfeita_versao INTEGER
);
CREATE TABLE IF NOT EXISTS acesso_mcp (
    usuario TEXT NOT NULL,
    agente TEXT NOT NULL,
    resumo TEXT NOT NULL,
    expira_em INTEGER NOT NULL,
    usado_em INTEGER,
    nome TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (usuario, agente)
);
CREATE TABLE IF NOT EXISTS posicao (
    mapa TEXT PRIMARY KEY,
    lugares TEXT NOT NULL,
    autor TEXT NOT NULL,
    nome TEXT NOT NULL,
    salvo_em INTEGER NOT NULL
);
"""
# RD-40: o que as pessoas definiram, com as colunas que guardam JSON. O resto do banco o agente refaz, ou é credencial.
DAS_PESSOAS = {"decisao": ("fontes",), "definicao": ("fontes",), "correcao": ("decisoes", "chaves"), "mapa_aceito": ("hosts", "tags"),
               "posicao": ("lugares",)}
_ACESSO = ("usuario", "agente", "resumo", "expira_em", "usado_em", "nome")
_DECISAO = ("id", "a", "porta_a", "b", "porta_b", "camada", "veredito", "fontes", "autor", "decidido_em")


def abrir(caminho: str = ":memory:") -> sqlite3.Connection:
    """Abre (e cria, se preciso) o banco. Nos testes, `:memory:`."""
    try:
        if caminho != ":memory:":
            os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
        # O laço de leitura roda em outra thread; só ele usa a conexão.
        con = sqlite3.connect(caminho, check_same_thread=False)
        con.executescript(_ESQUEMA)
        # Banco de antes da RD-30: `mapa_aceito` só tinha recorte da IA, e por isso não guardava a origem.
        if "origem" not in {coluna[1] for coluna in con.execute("PRAGMA table_info(mapa_aceito)")}:
            con.execute("ALTER TABLE mapa_aceito ADD COLUMN origem TEXT NOT NULL DEFAULT 'ia'")
        # Banco de antes da 014: o mapa criado só tinha hosts escolhidos um a um.
        if "tags" not in {coluna[1] for coluna in con.execute("PRAGMA table_info(mapa_aceito)")}:
            con.execute("ALTER TABLE mapa_aceito ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'")
        # Banco de antes da 013: o acesso não dizia o nome da pessoa.
        if "nome" not in {coluna[1] for coluna in con.execute("PRAGMA table_info(acesso_mcp)")}:
            con.execute("ALTER TABLE acesso_mcp ADD COLUMN nome TEXT NOT NULL DEFAULT ''")
        # Com as tabelas já criadas o esquema não escreve nada: é esta escrita que acusa banco só de leitura.
        con.execute("PRAGMA user_version = 1")
    except (OSError, sqlite3.Error) as e:
        raise OSError(f"não consegui abrir o banco em {caminho}: {e}") from None
    return con


def guardar_provas(con, provas, agora: int) -> None:
    """RD-20: o que se guarda é a prova, com a hora em que foi vista."""
    with con:
        con.executemany(
            "INSERT INTO ligacao_vista (chave, prova, visto_em) VALUES (?, ?, ?) "
            "ON CONFLICT (chave) DO UPDATE SET prova = excluded.prova, visto_em = excluded.visto_em",
            [(p.chave, json.dumps(asdict(p), ensure_ascii=False), agora) for p in provas])


def lembrar(con, agora: int, apagar: bool = True) -> list[Prova]:
    """Provas vistas nos últimos 7 dias. As mais velhas são apagadas aqui, menos no ensaio da conversa (feature 009),
    que lê sem escrever."""
    desde = agora - DIAS_MEMORIA * 86400
    if apagar:
        with con:
            con.execute("DELETE FROM ligacao_vista WHERE visto_em < ?", (desde,))
    provas = []
    for (texto,) in con.execute("SELECT prova FROM ligacao_vista WHERE visto_em >= ? ORDER BY chave", (desde,)):
        try:
            d = json.loads(texto)
            provas.append(Prova(**{**d, "transporte": tuple(d["transporte"]), "vlans": tuple(d["vlans"])}))
        except (KeyError, TypeError, ValueError):  # linha estragada ou de outra versão do agente: vale como esquecida
            continue
    return provas


def esquecer(con, chaves) -> None:
    with con:
        con.executemany("DELETE FROM ligacao_vista WHERE chave = ?", [(c,) for c in chaves])


def decidir(con, ligacao: dict, veredito: str, autor: str, agora: int) -> None:
    """RD-28: guarda a decisão por id e por par + portas + camada, com as fontes que a ligação tinha na hora. Toda
    decisão de pessoa entra no diário (feature 009, D-06): a da mesa, como correção de tipo `decisao`, sem frase e
    sem nome, que a mesa não tem. Quem lista as correções monta os dois."""
    fontes = sorted({p["fonte"] for p in ligacao["provas"]})
    corrigir(con, "decisao", "", [{**ligacao, "veredito": veredito, "fontes": fontes}], chaves(ligacao), autor, "", agora)


def _tabela(ident: str) -> str:
    """RD-36: o tipo que uma pessoa definiu tem id `tipo:…` e tabela própria, com as colunas de `decisao`; em `veredito` vai o tipo."""
    return "definicao" if ident.startswith(tipos.PREFIXO) else "decisao"


def decisoes(con) -> list[dict]:
    """As decisões de pessoa sobre ligações (RD-28) e os tipos que ela definiu (RD-36), que têm id `tipo:…`."""
    linhas = [dict(zip(_DECISAO, linha)) for linha in con.execute("SELECT * FROM decisao UNION ALL SELECT * FROM definicao ORDER BY id")]
    for d in linhas:
        d["fontes"] = json.loads(d["fontes"])
    return linhas


def decisao(con, ident: str) -> dict | None:
    """A decisão de pessoa que vale hoje para o id de uma ligação, ou a definição, para o id `tipo:…` dela, ou None."""
    linha = con.execute(f"SELECT * FROM {_tabela(ident)} WHERE id = ?", (ident,)).fetchone()
    return linha and {**dict(zip(_DECISAO, linha)), "fontes": json.loads(linha[7])}


def _por(con, d: dict | None, ident: str) -> None:
    """Põe a linha `d` na tabela do id dela, ou apaga a de `ident` se `d` for None. A transação é de quem chama."""
    if d is None:
        con.execute(f"DELETE FROM {_tabela(ident)} WHERE id = ?", (ident,))
    else:
        con.execute(f"INSERT OR REPLACE INTO {_tabela(ident)} VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    tuple(json.dumps(d[c]) if c == "fontes" else d[c] for c in _DECISAO))


# ---- O diário das correções (feature 009, RD-31). Só a conexão do HTTP escreve nele, uma ação por vez. ----

def chaves(*ligacoes) -> list:
    """D-10: o que uma correção toca, para saber se duas mexeram no mesmo lugar: o id de cada ligação e cada par
    nó + porta, das pontas que têm porta."""
    return sorted({chave for l in ligacoes for chave in (
        l["id"], *(f"{l[no]}|{l[porta]}" for no, porta in (("a", "porta_a"), ("b", "porta_b")) if l[porta]))})


def versao(con) -> int:
    """O número da última escrita do diário, correção nova ou desfazer. Só sobe. É por ele que a página sabe que o
    mapa mudou, e um rascunho, que outra pessoa confirmou antes dele (D-10)."""
    return con.execute(
        "SELECT max(coalesce(max(versao), 0), coalesce(max(desfeita_versao), 0)) FROM correcao").fetchone()[0]


def corrigir(con, tipo: str, texto: str, decididas, toca, autor: str, nome: str, agora: int) -> int:
    """RD-31: uma correção, em uma transação: as decisões de pessoa (RD-28) e a linha do diário, que guarda o que
    havia antes em cada id e, em `de`, quem fornecia as provas da ligação: é o que diz para quem ela existia (D-27).
    `decididas` são ligações com `veredito` e `fontes`; `toca`, as chaves (`chaves`).
    Devolve o número da correção."""
    with con:
        escritas = []
        for d in decididas:
            depois = {**{c: d[c] for c in _DECISAO[:8]}, "autor": autor, "decidido_em": agora}
            escritas.append({"depois": depois, "antes": decisao(con, d["id"]), "de": sorted({p["de"] for p in d.get("provas", ())})})
            _por(con, depois, d["id"])
        return con.execute(
            "INSERT INTO correcao (tipo, texto, decisoes, chaves, autor, nome, feita_em, versao) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tipo, texto, json.dumps(escritas, ensure_ascii=False), json.dumps(sorted(toca)), autor, nome, agora,
             versao(con) + 1)).lastrowid


def _lista(texto: str) -> list:
    """Uma coluna do diário, que é lista em JSON. Linha estragada vale como vazia, como nas outras tabelas."""
    try:
        valor = json.loads(texto)
    except ValueError:
        return []
    return valor if isinstance(valor, list) else []


def _devolucao(con, n: int) -> list | None:
    """O que desfazer a correção `n` faz com cada decisão que ela escreveu: [(escrita, herdeira)]. A conta é pelo
    diário, por quem escreveu, e não pelo valor da decisão. `herdeira` é (número, escritas) da primeira correção mais
    nova, ainda valendo, que escreveu o mesmo id: a decisão é dela e fica, e ela passa a guardar o `antes` desta, para
    devolver, quando for desfeita, o que havia antes das duas. Sem herdeira, volta o `antes`. None se a correção não
    existe ou já foi desfeita."""
    linha = con.execute("SELECT decisoes FROM correcao WHERE n = ? AND desfeita_em IS NULL", (n,)).fetchone()
    if linha is None:
        return None
    # ponytail: lê todas as correções mais novas que ainda valem. Indexar por id se o diário passar de milhares.
    novas = [(m, _lista(escritas)) for m, escritas in con.execute(
        "SELECT n, decisoes FROM correcao WHERE n > ? AND desfeita_em IS NULL ORDER BY n", (n,))]
    return [(escrita, next(((m, escritas) for m, escritas in novas
                            if any(e["depois"]["id"] == escrita["depois"]["id"] for e in escritas)), None))
            for escrita in _lista(linha[0])]


def ao_desfazer(con, n: int) -> dict:
    """As decisões que mudam se a correção `n` for desfeita, sem mexer em nada: {id: a decisão que volta, ou None
    se o id fica sem decisão}. É o que a conversa ensaia no funil antes de pôr o desfazer no rascunho."""
    return {escrita["depois"]["id"]: escrita["antes"] for escrita, herdeira in _devolucao(con, n) or () if herdeira is None}


def herdeiras(con, n: int) -> list[int]:
    """As correções mais novas que ficam com uma decisão se a `n` for desfeita, uma vez por decisão."""
    return [herdeira[0] for _, herdeira in _devolucao(con, n) or () if herdeira]


def desfazer(con, n: int, autor: str, nome: str, agora: int) -> tuple[int, int] | None:
    """RD-31: devolve o que havia antes de uma correção, em uma transação, e anota quem desfez e quando. Só mexe
    onde nenhuma correção mais nova, que ainda vale, decidiu de novo o mesmo id (`_devolucao`).
    Devolve (decisões devolvidas, decisões que ficaram), ou None se a correção não existe ou já foi desfeita."""
    with con:
        plano = _devolucao(con, n)
        if plano is None:
            return None
        herdeiras = {}
        for escrita, herdeira in plano:
            if herdeira is None:
                _por(con, escrita["antes"], escrita["depois"]["id"])
                continue
            herdeiras[herdeira[0]] = herdeira[1]
            for dela in herdeira[1]:
                if dela["depois"]["id"] == escrita["depois"]["id"]:
                    dela["antes"] = escrita["antes"]
        for m, escritas in herdeiras.items():
            con.execute("UPDATE correcao SET decisoes = ? WHERE n = ?", (json.dumps(escritas, ensure_ascii=False), m))
        con.execute("UPDATE correcao SET desfeita_por = ?, desfeita_nome = ?, desfeita_em = ?, desfeita_versao = ? "
                    "WHERE n = ?", (autor, nome, agora, versao(con) + 1, n))
    return sum(herdeira is None for _, herdeira in plano), sum(herdeira is not None for _, herdeira in plano)


def _correcao(linha) -> dict:
    campos = ("n", "tipo", "texto", "decisoes", "chaves", "autor", "nome", "feita_em", "versao", "desfeita_por",
              "desfeita_nome", "desfeita_em", "desfeita_versao")
    c = dict(zip(campos, linha))
    return {**c, "decisoes": _lista(c["decisoes"]), "chaves": _lista(c["chaves"])}


def correcoes(con, limite: int = 50, serve=None) -> list[dict]:
    """As últimas correções do diário, da mais nova para a mais velha. Com `serve`, só as que ela aceita, e o limite conta só essas."""
    return list(itertools.islice(filter(serve, map(_correcao, con.execute("SELECT * FROM correcao ORDER BY n DESC"))), limite))


def correcao(con, n: int | None = None, ligacao: str | None = None, serve=None) -> dict | None:
    """A correção de número `n`, ou a última que ainda vale entre as que tocaram a `ligacao`. None se não há. Com `serve`, a que ela
    não aceita não conta."""
    if n is not None:
        linhas = con.execute("SELECT * FROM correcao WHERE n = ?", (n,))
    else:  # o id vem entre aspas no JSON das chaves, e não tem curinga: é `lig:` e 12 hexadecimais
        linhas = con.execute("SELECT * FROM correcao WHERE desfeita_em IS NULL AND instr(chaves, ?) > 0 ORDER BY n DESC", (json.dumps(ligacao),))
    return next(filter(serve, map(_correcao, linhas)), None)


def escritas_desde(con, desde: int) -> list[dict]:
    """D-10: as escritas do diário mais novas que a versão `desde`, correção ou desfazer, da mais nova para a mais
    velha: [{"versao", "autor", "nome", "em", "chaves", "decisoes"}]."""
    saida = []
    for c in map(_correcao, con.execute("SELECT * FROM correcao WHERE versao > ? OR desfeita_versao > ?", (desde, desde))):
        if c["versao"] > desde:
            saida.append({"versao": c["versao"], "autor": c["autor"], "nome": c["nome"], "em": c["feita_em"],
                          "chaves": c["chaves"], "decisoes": c["decisoes"]})
        if (c["desfeita_versao"] or 0) > desde:
            saida.append({"versao": c["desfeita_versao"], "autor": c["desfeita_por"], "nome": c["desfeita_nome"],
                          "em": c["desfeita_em"], "chaves": c["chaves"], "decisoes": c["decisoes"]})
    return sorted(saida, key=lambda e: -e["versao"])


def _resposta(texto: str) -> dict | None:
    try:
        resposta = json.loads(texto)
    except ValueError:  # linha estragada vale como pergunta ainda não feita
        return None
    return resposta if isinstance(resposta, dict) else None


def cache_ler(con, chave: str) -> dict | None:
    """Feature 005, RF-07: a resposta guardada para o hash do material de um caso, ou None."""
    linha = con.execute("SELECT resposta FROM cache_ia WHERE chave = ?", (chave,)).fetchone()
    return _resposta(linha[0]) if linha else None


def cache_gravar(con, chave: str, resposta: dict, agora: int) -> None:
    # ponytail: sem limpeza. Fica uma linha por material já perguntado; apagar por idade se o arquivo crescer.
    with con:
        con.execute("INSERT OR REPLACE INTO cache_ia VALUES (?, ?, ?)",
                    (chave, json.dumps(resposta, ensure_ascii=False), agora))


def tokens_desde(con, inicio: int) -> int:
    """Feature 005, RF-08: tokens gastos desde `inicio`. Cada resposta guarda o que custou, e assim o limite do
    dia vale mesmo depois de o agente reiniciar."""
    linhas = con.execute("SELECT resposta FROM cache_ia WHERE criado_em >= ?", (inicio,))
    return sum(int((_resposta(texto) or {}).get("tokens") or 0) for (texto,) in linhas)


def vazias(con) -> dict:
    """Feature 004, RD-19: a contagem de `coleta.contar_vazias`, {hostid: (`lastclock`, quantas seguidas)}. Fica
    aqui para a escada não recomeçar a conta quando o agente reinicia."""
    return {host: (relogio, vezes) for host, relogio, vezes in con.execute("SELECT host, relogio, vezes FROM coleta_vazia")}


def guardar_vazias(con, contagem: dict) -> None:
    """Troca a contagem inteira: host que saiu dela (trouxe vizinho, perdeu o item) sai da tabela."""
    with con:
        con.execute("DELETE FROM coleta_vazia")
        con.executemany("INSERT INTO coleta_vazia VALUES (?, ?, ?)",
                        [(host, relogio, vezes) for host, (relogio, vezes) in contagem.items()])


def mudancas(con) -> dict:
    """RD-24: {id do nó ou da ligação: (estado, quando o agente o viu começar, ou None se não sabe)}. Fica aqui para um reinício não
    fazer tudo parecer recente."""
    return {ident: (estado, desde) for ident, estado, desde in con.execute("SELECT id, estado, desde FROM mudanca")}


def guardar_mudancas(con, agora: dict) -> None:
    """Troca tudo pelo que `estado.com_desde` devolveu."""
    with con:
        con.execute("DELETE FROM mudanca")
        con.executemany("INSERT INTO mudanca VALUES (?, ?, ?)", [(ident, estado, desde) for ident, (estado, desde) in agora.items()])


def acessos(con) -> list[dict]:
    """Feature 012: os acessos dos agentes de fora ao `/mcp`. De quem, para qual agente, o resumo do token (o token não é
    guardado), até quando vale, o último uso e o nome da pessoa, para o Super Admin saber de quem é (013)."""
    return [dict(zip(_ACESSO, linha)) for linha in con.execute(f"SELECT {', '.join(_ACESSO)} FROM acesso_mcp ORDER BY usuario, agente")]


def guardar_acessos(con, lista: list) -> None:
    """A lista inteira no lugar da que havia: são poucas linhas, até seis por pessoa que corrige."""
    with con:
        con.execute("DELETE FROM acesso_mcp")
        con.executemany(f"INSERT INTO acesso_mcp ({', '.join(_ACESSO)}) VALUES (?, ?, ?, ?, ?, ?)", [[a[campo] for campo in _ACESSO] for a in lista])


def guardar_mapa(con, mapa: dict, autor: str, agora: int) -> None:
    """O mapa que uma pessoa criou na página (`manual`, RD-30) ou o recorte da IA que ela aceitou (`ia`; feature
    006, RF-05), com o nome que ela deixou. O criado pode ter `tags`, e os hosts delas não ficam aqui: quem os acha é
    a correlação, a cada ciclo (feature 014). Guardar de novo com o mesmo id troca nome, hosts e tags."""
    with con:
        con.execute("INSERT OR REPLACE INTO mapa_aceito (id, nome, hosts, autor, aceito_em, origem, tags) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (mapa["id"], mapa["nome"], json.dumps(mapa["hosts"]), autor, agora, mapa["origem"], json.dumps(mapa.get("tags", []))))


def apagar_mapa(con, ident: str) -> None:
    """RD-30: o mapa criado na página, ou o recorte da IA aceito por engano, deixa de existir, e a posição padrão dele também (RD-39)."""
    with con:
        con.execute("DELETE FROM mapa_aceito WHERE id = ?", (ident,))
        con.execute("DELETE FROM posicao WHERE mapa = ?", (ident,))


def mapas_guardados(con) -> list[dict]:
    """Os mapas criados e os aceitos, no formato da lista de mapas do contrato, ainda sem `estado`. Em `hosts` só vão os
    escolhidos a dedo; `tags` só vem no mapa que as tem, e `correlacao` soma os hosts delas."""
    mapas = []
    for ident, nome, hosts, origem, tags in con.execute("SELECT id, nome, hosts, origem, tags FROM mapa_aceito ORDER BY id"):
        try:
            tags = [{"tag": str(t["tag"]), "valor": str(t["valor"])} for t in json.loads(tags)]
            if origem in ("manual", "ia"):  # outra origem é linha estragada, como a de baixo
                mapas.append({"id": ident, "nome": nome, "origem": origem, "hosts": [str(h) for h in json.loads(hosts)],
                              **({"tags": tags} if tags else {})})
        except (KeyError, TypeError, ValueError):  # linha estragada vale como mapa que ninguém guardou
            continue
    return mapas


def posicao(con, mapa: str) -> dict:
    """RD-39: a posição padrão de um mapa. `em` é 0 se ele não tem: é por ele que a página sabe que há um padrão novo."""
    linha = con.execute("SELECT salvo_em, nome, lugares FROM posicao WHERE mapa = ?", (mapa,)).fetchone()
    try:
        return {"em": linha[0], "nome": linha[1], "lugares": dict(json.loads(linha[2]))}
    except (TypeError, ValueError):  # não há, ou a linha está estragada
        return {"em": 0, "nome": "", "lugares": {}}


def posicoes(con) -> dict:
    """{mapa: a posição padrão dele}, de todos."""
    return {mapa: posicao(con, mapa) for (mapa,) in con.execute("SELECT mapa FROM posicao").fetchall()}


def guardar_posicao(con, mapa: str, lugares: dict | None, autor: str, nome: str, agora: int) -> int:
    """Troca a posição padrão, ou a apaga se `lugares` for None. Devolve o `em` que ficou: sempre maior que o de antes, para que dois
    no mesmo segundo sejam dois."""
    em = 0 if lugares is None else max(agora, posicao(con, mapa)["em"] + 1)
    with con:
        con.execute("DELETE FROM posicao WHERE mapa = ?", (mapa,))
        if em:
            con.execute("INSERT INTO posicao VALUES (?, ?, ?, ?, ?)", (mapa, json.dumps(lugares, ensure_ascii=False), autor, nome, em))
    return em


def das_pessoas(con) -> dict:
    """RD-40: {tabela: as linhas dela, por coluna, com o JSON já aberto}. Linha com JSON estragado fica de fora, como na leitura de sempre."""
    saida = {}
    con.execute("BEGIN")  # as tabelas todas do mesmo instante: a cópia do dia lê enquanto o HTTP pode estar escrevendo
    try:
        for tabela, abrir_ in DAS_PESSOAS.items():
            cursor = con.execute(f"SELECT * FROM {tabela} ORDER BY 1")
            colunas, saida[tabela] = [c[0] for c in cursor.description], []
            for linha in cursor:
                try:
                    saida[tabela].append({c: json.loads(v) if c in abrir_ else v for c, v in zip(colunas, linha)})
                except ValueError:
                    continue
    finally:
        con.rollback()
    return saida


def trocar_das_pessoas(con, tabelas: dict, agora: int) -> None:
    """RD-40: põe as linhas de `tabelas` no lugar das que há, em uma transação. O número das correções e a versão do diário são recontados,
    na ordem que tinham: a versão só sobe (D-10 da 009), e somar a de antes à da cópia a dobraria a cada volta. A posição padrão ganha
    hora nova, que é o que faz cada navegador trocar a dele (RD-39)."""
    base, correcoes = versao(con), sorted(tabelas["correcao"], key=lambda c: c["n"])
    versoes = {v: base + i for i, v in enumerate(sorted({c[campo] for c in correcoes for campo in ("versao", "desfeita_versao")} - {None}), 1)}
    horas = {p["mapa"]: max(agora, posicao(con, p["mapa"])["em"] + 1) for p in tabelas["posicao"]}
    tabelas = {**tabelas, "posicao": [{**p, "salvo_em": horas[p["mapa"]]} for p in tabelas["posicao"]], "correcao": [
        {**c, "n": n, "versao": versoes[c["versao"]], "desfeita_versao": versoes.get(c["desfeita_versao"])} for n, c in enumerate(correcoes, 1)]}
    with con:
        for tabela, abrir_ in DAS_PESSOAS.items():
            con.execute(f"DELETE FROM {tabela}")
            colunas = [c[1] for c in con.execute(f"PRAGMA table_info({tabela})")]  # os nomes vêm do banco, nunca do arquivo
            con.executemany(f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({', '.join('?' * len(colunas))})", [
                [json.dumps(linha[c], ensure_ascii=False) if c in abrir_ else linha[c] for c in colunas] for linha in tabelas[tabela]])
