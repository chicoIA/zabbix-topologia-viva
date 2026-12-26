# SPDX-License-Identifier: AGPL-3.0-or-later
"""O copiar.sh do guia de instalação (passo 15): copia o banco com ele aberto, e banco ruim não passa por cópia boa."""
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

GUIA = (Path(__file__).parents[2] / "docs" / "INSTALACAO.md").read_text(encoding="utf-8")
ROTEIRO = re.search(r"^```bash\n(#!/bin/sh\n.*?)^```", GUIA, re.S | re.M)[1]


class CopiaDoGuia(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        self.dados, self.copias, bin_ = (self.raiz / n for n in ("dados", "copias", "bin"))
        for p in (self.dados, self.copias, bin_):
            p.mkdir()
        # No lugar do Docker: roda aqui mesmo o que viria depois de `docker compose exec -T agente`.
        (bin_ / "docker").write_text('#!/bin/sh\n[ "$1 $2 $3 $4" = "compose exec -T agente" ] || exit 9\nshift 4\nexec "$@"\n')
        (bin_ / "docker").chmod(0o755)
        (bin_ / "python").symlink_to(sys.executable)
        (self.raiz / "copiar.sh").write_text(ROTEIRO.replace("/dados", str(self.dados)), encoding="utf-8")
        self.ambiente = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"}
        self.velha = self.copias / "agente-2020-01-01-0000.sqlite"
        self.velha.touch()
        os.utime(self.velha, (time.time() - 40 * 86400,) * 2)

    def copiar(self):
        return subprocess.run(["sh", str(self.raiz / "copiar.sh")], env=self.ambiente, capture_output=True, text=True)

    def novas(self):
        return [p for p in self.copias.iterdir() if p != self.velha]

    def test_copia_o_banco_aberto_e_a_de_hoje_e_a_que_fica(self):
        con = sqlite3.connect(self.dados / "agente.sqlite")
        self.addCleanup(con.close)
        con.execute("pragma journal_mode=wal")
        con.execute("create table t (n)")
        for n in (1, 2):  # a segunda cópia passa por cima da primeira, no mesmo arquivo do volume
            con.execute("insert into t values (?)", (n,))
            con.commit()
            r = self.copiar()
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "ok\n", ""))
            nova = max(self.novas())
            self.assertEqual(nova.stat().st_mode & 0o777, 0o600)
            copia = sqlite3.connect(nova)
            self.assertEqual(copia.execute("select max(n) from t").fetchone(), (n,))
            copia.close()
        self.assertFalse(self.velha.exists())

    def test_banco_ruim_falha_diz_por_que_e_nao_apaga_as_copias_antigas(self):
        banco = self.dados / "agente.sqlite"
        con = sqlite3.connect(banco)
        con.execute("create table t (n unique)")
        con.executemany("insert into t values (?)", ((f"{n:050}",) for n in range(2000)))
        con.commit()
        con.close()
        # Uma linha que não bate mais com o índice: o SQLite copia sem reclamar, e só o integrity_check vê.
        banco.write_bytes(banco.read_bytes().replace(f"{1500:050}".encode(), b"x" * 50, 1))
        r = self.copiar()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cópia com defeito", r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(self.novas(), [])
        self.assertTrue(self.velha.exists())


if __name__ == "__main__":
    unittest.main()
