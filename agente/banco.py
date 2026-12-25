# SPDX-License-Identifier: AGPL-3.0-or-later
"""SQLite do agente: memória de provas (RD-20), decisões humanas (RD-28), cache da IA (feature 005), contagem de
coletas LLDP vazias (feature 004) e mapas guardados na mesa: os criados na página (RD-30) e os recortes da IA que
alguém aceitou (feature 006)."""
import json
import os
import sqlite3
from dataclasses import asdict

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
    origem TEXT NOT NULL DEFAULT 'ia'
);
"""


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


def lembrar(con, agora: int) -> list[Prova]:
    """Provas vistas nos últimos 7 dias. As mais velhas são apagadas aqui."""
    with con:
        con.execute("DELETE FROM ligacao_vista WHERE visto_em < ?", (agora - DIAS_MEMORIA * 86400,))
    provas = []
    for (texto,) in con.execute("SELECT prova FROM ligacao_vista ORDER BY chave"):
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
    """RD-28: guarda a decisão por id e por par + portas + camada, com as fontes que a ligação tinha na hora."""
    fontes = sorted({p["fonte"] for p in ligacao["provas"]})
    with con:
        con.execute(
            "INSERT OR REPLACE INTO decisao VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ligacao["id"], ligacao["a"], ligacao["porta_a"], ligacao["b"], ligacao["porta_b"], ligacao["camada"],
             veredito, json.dumps(fontes), autor, agora))


def decisoes(con) -> list[dict]:
    colunas = ("id", "a", "porta_a", "b", "porta_b", "camada", "veredito", "fontes", "autor", "decidido_em")
    linhas = [dict(zip(colunas, linha)) for linha in con.execute("SELECT * FROM decisao ORDER BY id")]
    for d in linhas:
        d["fontes"] = json.loads(d["fontes"])
    return linhas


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


def guardar_mapa(con, mapa: dict, autor: str, agora: int) -> None:
    """O mapa que uma pessoa criou na página (`manual`, RD-30) ou o recorte da IA que ela aceitou (`ia`; feature
    006, RF-05), com o nome que ela deixou. Guardar de novo com o mesmo id troca nome e hosts."""
    with con:
        con.execute("INSERT OR REPLACE INTO mapa_aceito (id, nome, hosts, autor, aceito_em, origem) VALUES (?, ?, ?, ?, ?, ?)",
                    (mapa["id"], mapa["nome"], json.dumps(mapa["hosts"]), autor, agora, mapa["origem"]))


def apagar_mapa(con, ident: str) -> None:
    """RD-30: o mapa criado na página, ou o recorte da IA aceito por engano, deixa de existir."""
    with con:
        con.execute("DELETE FROM mapa_aceito WHERE id = ?", (ident,))


def mapas_guardados(con) -> list[dict]:
    """Os mapas criados e os aceitos, no formato da lista de mapas do contrato, ainda sem `estado`."""
    mapas = []
    for ident, nome, hosts, origem in con.execute("SELECT id, nome, hosts, origem FROM mapa_aceito ORDER BY id"):
        try:
            if origem in ("manual", "ia"):  # outra origem é linha estragada, como a de baixo
                mapas.append({"id": ident, "nome": nome, "origem": origem, "hosts": [str(h) for h in json.loads(hosts)]})
        except (TypeError, ValueError):  # linha estragada vale como mapa que ninguém guardou
            continue
    return mapas
