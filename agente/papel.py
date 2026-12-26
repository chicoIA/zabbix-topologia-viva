# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-34: o tipo do equipamento, pela palavra do nome do host e, na falta, pelo nome do template. Serve ao mapa e à IA. O que uma
pessoa definiu entra depois, por cima (`tipos.etiquetar`). Só funções puras."""
import re

from . import coleta, provas

# ponytail: vocabulário medido em uma rede só. Palavra nova de outra rede entra aqui; até lá, uma pessoa define o tipo.
_PALAVRAS = {palavra: tipo for tipo, palavras in {
    "switch": "SW SWT SWITCH CRS CSS", "olt": "OLT", "radio": "PAINEL", "firewall": "FW FIREWALL", "servidor": "SRV SERVER SERVIDOR",
    "roteador": "RB RT RTR ROUTER ROTEADOR CCR BGP BRAS BNG BORDA", "proxy": "PROXY PROXIES"}.items() for palavra in palavras.split()}
# No meio do nome estas são sigla de lugar ou nome de cliente.
_NO_COMECO = {"AP": "radio", "ST": "radio", "RADIO": "radio", "PE": "roteador", "NUVEM": "nuvem"}
_NAO_E_COMECO = re.compile(r"(?:MGMT|CIR)?\d*")  # número, gerência e circuito vêm antes do nome
# A ordem decide: o servidor do proxy também tem template de Linux, e o rádio e a OLT, o de switch ou de roteador.
_TEMPLATES = tuple((tipo, re.compile(padrao, re.I)) for tipo, padrao in (
    ("proxy", r"zabbix proxy"), ("servidor", r"\b(?:linux|windows|docker|vmware)\b"),
    ("firewall", r"firewall|hillstone|fortigate|pfsense"), ("radio", r"radio|\bair\b|air(?:os|max|fiber)|\bwlan\b"),
    ("olt", r"\bolt\b|[gx]e?pon"), ("roteador", r"router|\bne\d|\bbras\b|\brb\d|\bccr\d"), ("switch", r"switch|\bc[rs]s\d")))


def _pelo_nome(palavras: list) -> str | None:
    """A primeira palavra conhecida, sem o número do fim: em `SWT-OLT-ALFA`, a OLT é o lugar."""
    for n, palavra in enumerate(palavras):
        sem_numero = palavra.rstrip("0123456789")
        tipo = _PALAVRAS.get(sem_numero) or (_NO_COMECO.get(sem_numero) if n == 0 else None)
        if tipo:
            return tipo
    return None


def do_host(host) -> str | None:
    """Uma das chaves de `tipos.PAPEIS`, ou None: sem prova não há palpite."""
    palavras = [p for p in provas.nucleo(host.get("name") or host.get("host") or "").split("-") if not _NAO_E_COMECO.fullmatch(p)]
    tipo = _pelo_nome(palavras)
    if tipo:
        return tipo
    templates = coleta.templates(host)
    achados = [tipo for tipo, padrao in _TEMPLATES if any(padrao.search(t) for t in templates)]
    # Com os dois não se sabe: switch de núcleo tem template de BGP de roteador, e roteador tem o de switch.
    return achados[0] if achados and achados[:2] != ["roteador", "switch"] else None
