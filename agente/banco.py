# SPDX-License-Identifier: AGPL-3.0-or-later
"""SQLite do agente: memória de provas (RD-20), decisões humanas (RD-28) e cache da IA (feature 005)."""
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
"""


def abrir(caminho: str = ":memory:") -> sqlite3.Connection:
    """Abre (e cria, se preciso) o banco. Nos testes, `:memory:`."""
    try:
        if caminho != ":memory:":
            os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
        # O laço de leitura roda em outra thread; só ele usa a conexão.
        con = sqlite3.connect(caminho, check_same_thread=False)
        con.executescript(_ESQUEMA)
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
