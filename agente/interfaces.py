# SPDX-License-Identifier: AGPL-3.0-or-later
"""Normalização de porta, descrição, LAG e VLAN (RD-04 a RD-10). Só funções puras."""
import re
from dataclasses import dataclass, field
from fnmatch import fnmatchcase

_HEX = re.compile(r"^[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2})+$")
_IF_COMPLETA = re.compile(r"^(ether|sfp|wlan|vlan|combo|qsfp).", re.I)
_SUFIXO = re.compile(r"\s*(?:\(status\)|:\s*Operational status)\s*$", re.I)
_NA_CHAVE = re.compile(r"\[(.*)\]$")
_ROTULO = re.compile(r"^(\S*[A-Za-z])[\s-]*(\d+)$")
_LAG = re.compile(r"^(eth-trunk|lag-|bond|ae|port-channel)\d", re.I)
_IGNORAR = re.compile(r"^(lo\d*$|loopback|inloopback|null|console|meth|gre0$|teql0$|airview)", re.I)
_VLAN = re.compile(r"vlan(?:if)?[-_ ]?(\d+)?|(?<![A-Za-z])vl[-_ ]?(\d+)", re.I)
_SUBINTERFACE = re.compile(r"^.+\.(\d+)$")

# RD-07: classe do rótulo de mapa → padrões de nome de interface (com caixa, como o fabricante escreve).
_CLASSES = {
    "GE": ("gigabit-ethernet*", "GigabitEthernet*", "GE*"),
    "XGE": ("ten-gigabit-ethernet*", "XGigabitEthernet*"),
    "100GE": ("100GE*", "hundred-gigabit-ethernet*"),
    "ETH": ("ether*", "eth*"),
    "SFP": ("sfp*",),
}
_SINONIMOS = {"GIGA": "GE", "TEN": "XGE", "10G": "XGE", "EHT": "ETH", "ETHER": "ETH"}
SEM_PORTA = "sem porta"  # RD-12: a porta especial das VLANs sem porta-mãe
# RD-26: as palavras que um nome de porta pode ter, além de números. Ver `parece_porta`.
_PALAVRAS_DE_PORTA = frozenset((
    "eth ether ethernet fastethernet gigabitethernet xgigabitethernet tengigabitethernet tengige fortygige hundredgige "
    "fa gi te fo hu et ge xge xe fast gigabit ten forty hundred twenty five g "
    "sfp sfpplus qsfp qsfpplus combo wlan wifi ath vlan vlanif vl bridge br bond bonding lag ae trunk port channel po "
    "lan wan mgmt meth pon gpon epon").split())
_LETRAS_DE_PORTA = re.compile(r"[A-Za-z0-9/._+ -]+")


def decodificar_hex(texto: str) -> str:
    """RD-04: '41 6E 74 C3 B4' → 'Antô'. Só troca se o resultado for texto legível (um MAC não é)."""
    limpo = texto.strip()
    if not _HEX.match(limpo):
        return texto
    try:
        decodificado = bytes.fromhex(limpo).rstrip(b"\x00").decode("utf-8")
    except ValueError:
        return texto
    return decodificado if decodificado and decodificado.isprintable() else texto


def mac(texto: str) -> int | None:
    """MAC em qualquer grafia do walk → número: `02 00 00 A1 00 28`, `2:0:0:a1:0:28` ou, quando os seis bytes formam
    texto legível, o próprio texto (medido no RouterOS: `STRING: "BRAVO1"`)."""
    partes = re.split(r"[ :-]", texto.strip())
    if len(partes) == 6 and all(re.fullmatch(r"[0-9A-Fa-f]{1,2}", p) for p in partes):
        return int("".join(p.zfill(2) for p in partes), 16)
    cru = texto.encode(errors="replace")
    return int.from_bytes(cru) if len(cru) == 6 else None


def limpar_porta_remota(texto: str) -> str:
    """RD-05: 'bridge1/sfp-sfpplus1' → 'sfp-sfpplus1'; 'ten-gigabit-ethernet-1/1/1' fica intacto."""
    limpo = texto.strip()
    _, barra, depois = limpo.partition("/")
    if barra and "/" not in depois and _IF_COMPLETA.match(depois):
        return depois
    return limpo


def parece_porta(texto: str) -> bool:
    """RD-26: nome de porta anunciado pela rede (LLDP, CDP) pode ser a descrição da interface, que é texto livre.
    Só passa o que tem forma de nome de interface: curto, e feito de números e de palavras de porta
    (`sfp-sfpplus1`, `GigabitEthernet0/0/1`, `1/1/5`). MAC e frase não passam."""
    # ponytail: vocabulário curto. Porta de fabricante fora da lista fica sem nome e a ligação continua, só sem a
    # porta remota. Trocar pelo subtipo do id (lldpRemPortIdSubtype) quando o template o coletar.
    if not 0 < len(texto) <= 64 or texto != texto.strip() or "  " in texto or not _LETRAS_DE_PORTA.fullmatch(texto):
        return False
    return all(palavra.lower() in _PALAVRAS_DE_PORTA for palavra in re.findall(r"[A-Za-z]+", texto))


def interface_do_item(nome_item: str, chave: str = "") -> tuple[str, str] | None:
    """RD-06: nome do item de status → (interface, descrição). Na dúvida, a chave vence."""
    # Sessão de roteamento traz IP na chave, não porta: não vira interface, nem com nome "Interface ...".
    if not nome_item.startswith("Interface ") or chave.startswith(("ospf.", "hwBgpPeerState.")):
        return None
    resto = _SUFIXO.sub("", nome_item[len("Interface "):]).strip()
    m = _NA_CHAVE.search(chave)
    na_chave = m.group(1).strip().strip('"') if m else ""
    if na_chave and resto.startswith(na_chave) and resto[len(na_chave):].lstrip()[:1] in ("", "("):
        nome, sobra = na_chave, resto[len(na_chave):].strip()
    else:
        nome, parentese, sobra = resto.partition("(")
        nome, sobra = nome.strip(), parentese + sobra
    if sobra.startswith("(") and sobra.endswith(")"):
        sobra = sobra[1:-1]
    return (nome, decodificar_hex(sobra.strip())) if nome else None


def lados_do_rotulo(rotulo: str) -> tuple[str, str | None]:
    """RD-07: 'ETH 1 -> GE1' traz as duas pontas; sem seta, só a primeira."""
    a, seta, b = rotulo.partition("->")
    return a.strip(), (b.strip() if seta else None)


def porta_do_rotulo(rotulo: str, interfaces) -> str | None:
    """RD-07: 'GE 5' → a interface da classe cujo último número é 5, se for uma só."""
    m = _ROTULO.match(rotulo.strip())
    if not m:
        return None
    classe = m.group(1).upper()
    padroes = _CLASSES.get(_SINONIMOS.get(classe, classe))
    if not padroes:
        return None
    numero = int(m.group(2))
    achadas = []
    for nome in interfaces:
        numeros = re.findall(r"\d+", nome)
        if numeros and int(numeros[-1]) == numero and any(fnmatchcase(nome, p) for p in padroes):
            achadas.append(nome)
    return achadas[0] if len(achadas) == 1 else None


def e_lag(nome: str) -> bool:
    """RD-08."""
    return bool(_LAG.match(nome))


def ignorar(nome: str) -> bool:
    """RD-09."""
    return bool(_IGNORAR.match(nome))


def vlan(nome: str) -> tuple[bool, int | None]:
    """RD-10: (é VLAN?, id). 'ath0.928' → (True, 928); 'vlan-gerencia' → (True, None)."""
    m = _SUBINTERFACE.match(nome)
    if m:
        return True, int(m.group(1))
    m = _VLAN.search(nome)
    if m:
        numero = m.group(1) or m.group(2)
        return True, int(numero) if numero else None
    return False, None


@dataclass
class Interface:
    nome: str
    descricao: str = ""
    valor: str = ""  # ifOperStatus cru; virar up/down é do estado (RD-25)
    lag: bool = False
    vlan: bool = False
    vlan_id: int | None = None
    membros: list = field(default_factory=list)  # portas físicas, só em LAG


def do_host(itens) -> list[Interface]:
    """Itens de um host → interfaces limpas: sem as de RD-09, com VLAN marcada e LAG com membros (RD-08)."""
    por_nome: dict[str, Interface] = {}
    for item in itens:
        par = interface_do_item(item.get("name", ""), item.get("key_", ""))
        if not par or ignorar(par[0]):
            continue
        nome, descricao = par
        if nome in por_nome:  # a mesma porta em dois templates: fica a primeira, completa a descrição
            por_nome[nome].descricao = por_nome[nome].descricao or descricao
            continue
        e_vlan, vlan_id = vlan(nome)
        por_nome[nome] = Interface(nome, descricao, item.get("lastvalue", ""),
                                   lag=not e_vlan and e_lag(nome), vlan=e_vlan, vlan_id=vlan_id)
    todas = list(por_nome.values())
    for lag in todas:
        if lag.lag and lag.descricao:
            lag.membros = [i.nome for i in todas if not i.lag and not i.vlan and i.descricao == lag.descricao]
    return todas
