# SPDX-License-Identifier: AGPL-3.0-or-later
"""O bloco do /mcp no guia de instalação (feature 013, D-30): o ambiente de teste o tira de lá, e os três do guia dizem a mesma coisa."""
import re
import unittest
from pathlib import Path

from agente.tests.https_de_teste import bloco_do_guia

GUIA = (Path(__file__).parents[2] / "docs" / "INSTALACAO.md").read_text(encoding="utf-8")


class BlocoDoGuia(unittest.TestCase):
    def test_so_o_caminho_exato_e_so_das_redes_escritas(self):
        blocos = [b for b in re.findall(r"^```nginx\n(.*?)^```", GUIA, re.S | re.M) if "location" in b]
        self.assertEqual(len(blocos), 2)  # pacote e container
        self.assertIn(bloco_do_guia(GUIA), blocos)
        for bloco in blocos:
            self.assertEqual(re.findall(r"location (.*) \{", bloco), ["= /topologia-viva/mcp"])
            self.assertLess(bloco.index("allow "), bloco.index("deny  all;"))
        apache = re.search(r"^```apache\n(.*?)^```", GUIA, re.S | re.M)[1]
        self.assertIn('ProxyPassMatch "^/topologia-viva/(mcp)$"', apache)
        self.assertIn("Require ip 192.0.2.0/24", apache)


if __name__ == "__main__":
    unittest.main()
