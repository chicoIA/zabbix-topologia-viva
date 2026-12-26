#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""O HTTPS do Zabbix de TESTE (feature 013): uma CA interna de mentira, o certificado da tela e o bloco do /mcp.

Roda no serviço `https` do docker-compose.teste.yml, antes da tela, e grava em /https. O bloco é o do próprio docs/INSTALACAO.md:
o roteiro prova o que o guia manda colar. Só troca a rede de exemplo pelo endereço de quem chega da máquina, o da ponte do Docker.
"""
import re
import socket
import struct
import subprocess
from pathlib import Path

PASTA, GUIA = Path("/https"), Path("/guia.md")


def bloco_do_guia(texto: str) -> str:
    """O bloco nginx do caso B, o único com `resolver`."""
    achados = [b for b in re.findall(r"^```nginx\n(.*?)^```", texto, re.S | re.M) if "resolver" in b]
    if len(achados) != 1 or "allow 192.0.2.0/24;" not in achados[0]:
        raise SystemExit("docs/INSTALACAO.md: não achei o bloco nginx do caso B (12.4)")
    return achados[0]


def ponte() -> str:
    """O gateway da rede deste container: é com ele que chega quem usa a porta publicada em 127.0.0.1."""
    for linha in Path("/proc/net/route").read_text().splitlines()[1:]:
        campos = linha.split()
        if campos[1] == "00000000":
            return socket.inet_ntoa(struct.pack("<L", int(campos[2], 16)))
    raise SystemExit("sem gateway nesta rede do Docker")


def openssl(*argumentos: str) -> None:
    subprocess.run(["openssl", *argumentos], cwd=PASTA, check=True, stderr=subprocess.DEVNULL)


def main() -> None:
    if not (PASTA / "ssl.crt").exists():  # a CA fica entre uma subida e outra: quem já confia nela não confia de novo
        openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365", "-subj", "/CN=CA de teste da Topologia Viva",
                "-addext", "keyUsage=critical,keyCertSign", "-keyout", "ca.key", "-out", "ca.crt")
        openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost", "-keyout", "ssl.key", "-out", "ssl.csr")
        (PASTA / "san").write_text("subjectAltName=DNS:localhost,DNS:zabbix-web,IP:127.0.0.1\n")
        openssl("x509", "-req", "-in", "ssl.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial", "-days", "365",
                "-extfile", "san", "-out", "ssl.crt")
        openssl("dhparam", "-dsaparam", "-out", "dhparam.pem", "2048")
    bloco = bloco_do_guia(GUIA.read_text(encoding="utf-8")).replace("192.0.2.0/24", ponte() + "/32")
    (PASTA / "topologia-viva-mcp.conf").write_text(bloco, encoding="utf-8")
    for arquivo in PASTA.iterdir():  # quem lê é o usuário do nginx, e a chave só vale neste ambiente
        arquivo.chmod(0o644)


if __name__ == "__main__":
    main()
