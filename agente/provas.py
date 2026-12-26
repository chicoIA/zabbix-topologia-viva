# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cada fonte da RD-14 vira lista de provas. Identidade (RD-01 a RD-03) e alvo de descrição (RD-16).
Só funções puras."""
import bisect
import hashlib
import ipaddress
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, replace
from typing import NamedTuple

from . import coleta, interfaces

# RD-14: base de cada fonte. A da `ia` é o teto (RD-15).
BASE = {"manual": 100, "tag": 95, "lldp": 90, "cdp": 90, "ssh": 90, "radio": 85, "roteamento": 85,
        "mapa": 75, "par_ptp": 70, "rede": 70, "descricao": 65, "ia": 60, "gerencia": 10}
MEMORAVEIS = ("lldp", "cdp", "ssh", "radio")  # RD-20

_PREFIXO = re.compile(r"^\d+(?:[.-]\d+)*-")
_GENERICOS = {"ROUTEROS", "MIKROTIK", "UBUNTU"}
_SEM_IP = ("0.", "127.")  # o que o cadastro e a tabela de vizinhos trazem no lugar do IP que não há
# RD-01: siglas de UF. Ficam de fora as que no fim de um nome são também papel de equipamento: AC e AP
# (concentrador e ponto de acesso), CE, PE e RR (papéis de roteador).
_UFS = frozenset("AL AM BA DF ES GO MA MT MS MG PA PB PR PI RJ RN RS RO SC SP SE TO".split())
_MAC = re.compile(r"^(?:[0-9A-Fa-f]{2}[:. -]?){5}[0-9A-Fa-f]{2}$")
_DICA_1X = re.compile(r"^[0-9a-f]{1,2}(?::[0-9a-f]{1,2})+$")
_LINHA_WALK = re.compile(r"^\.?([\d.]+)\s*=\s*(?:([A-Za-z][A-Za-z0-9-]*):\s?)?(.*)$")
_LIMITE_TEXT = coleta.LIMITE_TEXT  # o Zabbix corta nesse tamanho o valor de um item TEXT, como os de walk
_CONTINUA_HEX = re.compile(r" ?\n(?=[0-9A-F]{1,2}(?: [0-9A-F]{1,2})* ?(?:\n|$))")
_SEPARADORES = re.compile(r"[-_\s]+")
_IFINDEX = re.compile(r"\[(?:ifOperStatus\.)?(\d+)\]$")
_LAG_NO_FIM = re.compile(r"(?:^|[-_\s])((?:lag-?|eth-trunk|ae|bond)\d+)$", re.I)
_VL = re.compile(r"VL(?:AN)?(\d+)", re.I)
_VL_SOLTO = re.compile(r"(?<![A-Za-z])(VL(?:AN)?)[-_\s]+(?=\d+(?:$|[-_\s]))", re.I)  # `VL-2710` é `VL2710`
_CITA_NO_NOME = re.compile(r"[^-_\s].*?[-_\s]VL(?:AN)?[-_\s]*\d+(?:[-_\s]|$)", re.I)  # RD-16: `<vizinho>-VL<n>...`
_PAPEIS = {"PTP", "OSPF", "IN", "OUT", "LINK", "TRANSP", "BACKUP"}
_CIR = re.compile(r"CIR\d+", re.I)
# As siglas curtas não podem ser começo de outra palavra: `GREMIO-VL10` não é túnel.
_TUNEL = re.compile(r"^(ipip|eoip|l2tp|pptp|sstp|ovpn|wireguard|ipsec|ppp|(?:gre|wg|vti|tun)(?=tun|n?el|l?\d|[^a-z]|$))", re.I)
_TECNOLOGIA = {"ovpn": "openvpn", "wg": "wireguard", "vti": "ipsec", "tun": "tunel", "ppp": "tunel"}  # os outros têm o nome da sigla
_DWDM = re.compile(r"(?<![a-z])dwdm(?![a-z])", re.I)
_GERENCIA = re.compile(r"mgm|mgnt|geren", re.I)

# A tabela de vizinhos e a de portas locais, nas duas MIBs do padrão: a LLDP-MIB (802.1AB-2005) e a LLDP-V2-MIB
# (802.1AB-2009), a única de LLDP no pacote de MIBs do Datacom DmOS. Prefixo da tabela de vizinhos → (colunas,
# posição da porta local no índice, contada do fim). Na V2 a porta local é o ifIndex e o índice ganha o destino:
# <TimeMark>.<ifIndex>.<destino>.<vizinho>, contra <TimeMark>.<porta>.<vizinho>.
_REM = {"1.0.8802.1.1.2.1.4.1.1.": ({"5": "chassi", "7": "porta", "8": "porta_desc", "9": "nome"}, 2),
        "1.3.111.2.802.1.1.13.1.4.1.1.": ({"6": "chassi", "8": "porta", "9": "porta_desc", "10": "nome"}, 3)}
_LOC = ("1.0.8802.1.1.2.1.3.7.1.", "1.3.111.2.802.1.1.13.1.3.7.1.")  # nas duas: .3 id, .4 descrição
_ITENS_REM = {"lldpRemChassisId": "chassi", "lldpRemPortId": "porta", "lldpRemPortDesc": "porta_desc",
              "lldpRemSysName": "nome"}
# RD-14: a tabela de vizinhos do RouterOS (mtxrNeighborTable), no mesmo walk: `.<coluna>.<índice>`, 2 = IP, 3 = MAC, 6 = nome.
# Traz quem se anuncia por CDP e MNDP também, e esses atravessam ponte: ela diz de quem é o MAC, nunca quem é vizinho.
_VIZINHO_ROS = "1.3.6.1.4.1.14988.1.1.11.1.1."
# Roteamento: chave do item → (prefixo do OID, valor que vale, rótulo). BGP 6 = established, OSPF 8 = full.
_ROTEAMENTO = {"nt.bgp.peer.state": ("1.3.6.1.2.1.15.3.1.2.", "6", "BGP"),
               "nt.ospf.nbr.state": ("1.3.6.1.2.1.14.10.1.6.", "8", "OSPF")}
# Templates do provedor: o IP do par vai na chave, um item por sessão. O do vizinho OSPF é o IP dele no enlace, e
# quem tem esse IP é o host com `ospf.interface.state[<ip>]`.
_OSPF_VIZINHO = "ospf.neighbor.state["
_PAR_NA_CHAVE = {"hwBgpPeerState.ipv4[": ("BGP", "6"), _OSPF_VIZINHO: ("OSPF", "8")}
_OSPF_IF = "ospf.interface.state["
SESSAO = {True: "de pé", False: "fora do ar", None: "sem leitura"}
_VIAS_DO_IP = ("ospf", "tabela", "ospf que saiu")  # RD-14: de quem é o IP do par, na ordem; por último, o cadastro
# `tv.ip.walk`: os IPs que o equipamento declara como dele, com a interface e a máscara (`.<coluna>.<ip>`). `tv.if.walk`: o
# nome das interfaces (`.<ifIndex>`), à parte porque em concentrador ele passa do limite do Zabbix e cortaria os IPs. É
# MIB-II: responde até onde a visão SNMP esconde o LLDP.
_IP = {"1.3.6.1.2.1.4.20.1.2.": "numero", "1.3.6.1.2.1.4.20.1.3.": "mascara", "1.3.6.1.2.1.31.1.1.1.1.": "nome"}
_BRIDGE = re.compile(r"bridge|br(?![a-z])", re.I)  # ponytail: bridge pelo nome, como em `correlacao._BRIDGE`
DESENHO = "desenho"  # RD-18: `segmento:<hostid>:desenho`, o ponto desenhado em mapa do Zabbix


@dataclass(frozen=True)
class Prova:
    fonte: str
    de: str  # nó que forneceu a prova
    a: str  # ponta de onde a prova fala; só difere de `de` quando é um segmento (RD-18)
    porta_a: str | None
    b: str
    porta_b: str | None
    texto: str
    camada: str = "fisica"
    transporte: tuple = ()
    vlans: tuple = ()
    nao_monitorados: int = 0  # só na prova host → segmento
    queda: bool = False  # sessão de roteamento que não está de pé (RD-14)
    # Número da porta em quem anunciou (porta local do LLDP, ifIndex do CDP). Fica fora da chave: é por ele que a
    # memória reconhece a mesma porta quando o nome muda (RD-20). No roteamento é a sessão: `OSPF <ip do par>`.
    local: str | None = None
    peso: int = 0  # só na `ia`: a confiança da proposta, até o teto da fonte (RD-15); 0 = a base da fonte
    # Só na `descricao`: texto ambíguo nas duas pontas, que só a citação mútua desfez (RD-02). Não soma os pontos
    # das duas pontas nem os da VLAN (RD-15).
    mutua: bool = False
    # RD-18: vista em interface VLAN com vários vizinhos. Diz quem está na mesma rede, não quem é vizinho, e por isso a memória a
    # guarda à parte da que fala do cabo.
    compartilhada: bool = False
    # Só no `roteamento`: a interface local da sessão, com o nome cru, que diz o tipo e só aparece se a RD-26 deixar. Nunca em `porta_a`:
    # lá, o par que já tem cabo viraria duas ligações (RD-14).
    interface: str | None = None

    @property
    def chave(self) -> str:
        na_vlan = ("vlan", self.local or "") if self.compartilhada else ()  # pelo número: o nome pode não poder aparecer (RD-26)
        return "|".join((self.fonte, self.de, self.a, self.porta_a or "", self.b, self.porta_b or "", *na_vlan))


def onde(p: Prova) -> tuple:
    """A porta que anunciou, como a memória a reconhece (RD-20)."""
    return p.de, p.fonte, p.local


def vlans_com_varios(provas) -> set:
    """RD-18: as interfaces VLAN com vários vizinhos (`onde`). A lembrança conta: um caído não faz do outro um vizinho."""
    return {onde(p) for p in provas if p.compartilhada}


def tecnologia(interface: str | None) -> str | None:
    """RD-35: a VPN que o nome da interface diz. O `Tunnel<n>` do Huawei é túnel MPLS, transporte da L2VPN, e não VPN."""
    m = _TUNEL.match(interface or "")
    return _TECNOLOGIA.get(m.group(1).lower(), m.group(1).lower()) if m and not re.match(r"Tunnel\d", interface) else None


def e_dwdm(descricao: str) -> bool:
    """RD-35: a porta passa por um transporte DWDM? A que só leva à gerência do equipamento DWDM não passa."""
    return bool(_DWDM.search(descricao)) and not _GERENCIA.search(descricao)


def ordem(ident: str):
    """Ids do Zabbix chegam como texto; assim '9' vem antes de '10'."""
    return len(ident), ident


def nucleo(nome: str) -> str:
    """RD-01: sem o prefixo numérico, em maiúsculas, sem acento, separadores unificados em `-`."""
    sem_prefixo = _PREFIXO.sub("", nome.strip())
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", sem_prefixo) if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]+", "-", sem_acento.upper()).strip("-")


def _prefixo(nome: str) -> str:
    """RD-02, degrau do prefixo: o prefixo numérico do nome, com os separadores unificados em `.`. Para este
    degrau, um número só não vale."""
    m = _PREFIXO.match(nome.strip())
    numeros = re.findall(r"\d+", m.group(0)) if m else ()
    return ".".join(numeros) if len(numeros) >= 2 else ""


class Cortado(str):
    """Nome que o equipamento mostrou cortado, com `coleta.CORTE` no fim: só o começo dele é conhecido. Quem marca
    é o extrator SSH, pelo campo do leitor. Texto de outra fonte que termina em `...` continua sendo nome inteiro."""


def visoes(leitura) -> dict:
    """RD-02: hosts com o mesmo IP são visões do mesmo equipamento, medido de origens diferentes. hostid → as visões dele, com a
    principal na frente: a que lê as portas; entre iguais, a que a equipe pôs em um mapa; depois, a de menor hostid. Dois no
    mesmo mapa são dois equipamentos para quem o desenhou: o IP igual é erro de cadastro, e o grupo não se junta. Só entra
    quem divide o IP. É aqui e em `itens_por_host` que elas viram um equipamento; o resto do funil só conhece a principal."""
    por_ip, grupos = {}, {}
    for h in leitura.hosts:
        for i in h.get("interfaces") or []:
            if i.get("ip") and not i["ip"].startswith(_SEM_IP):
                por_ip.setdefault(i["ip"], set()).add(h["hostid"])
    for hids in por_ip.values():
        if len(hids) > 1:
            juntos = hids.union(*(grupos.get(hid, ()) for hid in hids))
            grupos |= dict.fromkeys(juntos, juntos)
    com_portas = {i["hostid"] for i in leitura.itens
                  if i["hostid"] in grupos and interfaces.interface_do_item(i.get("name", ""), i["key_"])}
    mapas = [{e.get("hostid") for s in m.get("selements") or [] for e in s.get("elements") or []} for m in leitura.mapas]
    return {hid: tuple(sorted(juntos, key=lambda h: (h not in com_portas, not any(h in m for m in mapas), ordem(h))))
            for hid, juntos in grupos.items() if all(len(juntos & m) < 2 for m in mapas)}


class Indice:
    """D-01: nomes, núcleos, sufixos, trechos, IPs e prefixos numéricos dos hosts, montados uma vez por ciclo."""

    def __init__(self, hosts, visoes=None):
        self.visoes = visoes or {}
        self.exato, self.nucleo, self.sufixo, self.trecho, self.ip = {}, {}, {}, {}, {}
        self.sem_uf = {}  # RD-01: o nome sem a UF do fim, inteiro e em sufixos; só para alvo de descrição
        self.prefixo = {}  # RD-02, degrau do prefixo: prefixo numérico → hosts
        self._ordenados = {}  # (degrau, com o meio?, chave, quem fica de fora) → candidatos em ordem
        for h in hosts:
            hid = self.principal(h["hostid"])  # RD-02: o nome e o IP de qualquer visão são do equipamento
            for nome in {h.get("host") or "", h.get("name") or ""} - {""}:
                self.exato.setdefault(nome, set()).add(hid)
                if _prefixo(nome):
                    self.prefixo.setdefault(_prefixo(nome), set()).add(hid)
                partes = nucleo(nome).split("-")
                self.nucleo.setdefault("-".join(partes), set()).add(hid)
                for i in range(len(partes)):  # só em limite de `-`; o nome inteiro é o núcleo e fica de fora
                    for j in range(i + 1, len(partes) + (i > 0)):  # todo trecho: começo, meio e sufixo
                        self.trecho.setdefault("-".join(partes[i:j]), set()).add(hid)
                    if i:
                        self.sufixo.setdefault("-".join(partes[i:]), set()).add(hid)
                    if partes[-1] in _UFS and i < len(partes) - 1:
                        self.sem_uf.setdefault("-".join(partes[i:-1]), set()).add(hid)
            for interface in h.get("interfaces") or []:
                if interface.get("ip") and not interface["ip"].startswith(_SEM_IP):
                    self.ip.setdefault(interface["ip"], set()).add(hid)

    def principal(self, hid: str) -> str:
        """RD-02: a visão que responde pelo equipamento."""
        return self.visoes.get(hid, (hid,))[0]

    def casar(self, texto: str, proprio: str | None = None, meio: bool = False) -> tuple[str | None, tuple]:
        """RD-02 e RD-03: (hostid, ()) se casou com um só; (None, candidatos) se ambíguo; (None, ()) se nada.
        Com `meio`, o do alvo de descrição (RD-16), o degrau do sufixo olha todo trecho do nome e não só o fim:
        quem tem o alvo no começo ou no meio do nome disputa com quem o tem no fim, mas sozinho não casa por
        ele. O fim do nome pode ser a UF (RD-01): `ALFA` em `SWT-ALFA-RS` vale como sufixo. Por último vem o
        degrau do prefixo numérico, igual para os dois."""
        proprio = self.principal(proprio)
        if isinstance(texto, Cortado):
            return self._cortado(texto[:-len(coleta.CORTE)], proprio)
        texto = texto.strip()
        n = nucleo(texto)
        if not texto or n in _GENERICOS or _MAC.match(texto):
            return None, ()
        # Alvo com menos de 4 letras só casa por nome exato ou IP.
        por_nome = n if sum(c.isalpha() for c in n) >= 4 else None
        ultima = self.trecho if meio else self.sufixo
        tabelas = ((self.exato, texto), (self.nucleo, por_nome), (self.ip, texto), (ultima, por_nome))
        eu = False  # o texto serve ao próprio host em algum degrau
        for numero, (tabela, chave) in enumerate(tabelas):
            achados = tabela.get(chave)
            if not achados:
                continue
            eu = eu or proprio in achados
            # Um sufixo comum a centenas de hosts é perguntado milhares de vezes: ordena uma vez e reaproveita.
            guardado = (numero, meio, chave, proprio if proprio in achados else None)
            if guardado not in self._ordenados:
                self._ordenados[guardado] = tuple(sorted(achados - {proprio}, key=ordem))
            candidatos = self._ordenados[guardado]
            if len(candidatos) == 1:
                no_fim = candidatos[0] in self.sufixo.get(chave, ()) or candidatos[0] in self.sem_uf.get(chave, ())
                if no_fim or tabela is not self.trecho:
                    return candidatos[0], ()
                break  # sozinho, o de meio não casa: resta o prefixo
            if candidatos:
                return None, candidatos
        # RD-02, degrau do prefixo: o texto traz o prefixo numérico de um host com outras palavras em volta
        # (`10.7.31-RB-POP-GAMA-CIMA` para `10.7.31-CRS-POP-GAMA-DE-CIMA`). Quem identifica o host é o número; as
        # palavras só conferem: todas as de 4 letras ou mais do texto têm de estar no nome dele.
        # ponytail: limiares escolhidos, não medidos (4 letras, 2 números). Teto conhecido: prefixo repetido ou
        # reaproveitado por outro equipamento do mesmo lugar. Rever quando houver mais nomes reais.
        palavras = {p for p in n.split("-") if sum(c.isalpha() for c in p) >= 4}
        for numeros in ("", "0123456789"):  # `GAMA01` vale como `GAMA` se ninguém tem a palavra inteira
            candidatos = tuple(sorted((hid for hid in self.prefixo.get(_prefixo(texto), ())
                                       if palavras and all(self.no_nome(p.rstrip(numeros), hid) for p in palavras)), key=ordem))
            if candidatos:
                break
        if eu or proprio in candidatos:  # o texto é o próprio host: o degrau mais fraco não o entrega a outro
            return None, ()
        return (candidatos[0], ()) if len(candidatos) == 1 else (None, candidatos)

    def _cortado(self, visivel: str, proprio: str | None) -> tuple[str | None, tuple]:
        """RD-02, valor que o equipamento cortou: casa com o único host cujo nome começa pela parte visível e
        continua depois dela; na falta, com o único cujo núcleo (RD-01) começa pelo núcleo dela. Não é casamento
        aproximado: é o prefixo exato do que o equipamento mostrou. Mais de um candidato é ambíguo, como em
        `casar`. Parte visível com menos de `coleta.VISIVEL_MIN` caracteres não casa."""
        if len(visivel) < coleta.VISIVEL_MIN:
            return None, ()
        # Corte logo depois de um separador (`…-DELTA-`): o `-` fica, para não casar com `…-DELTA2`.
        n = nucleo(visivel) + "-" * (not visivel[-1].isalnum())
        por_nucleo = n if sum(c.isalpha() for c in n) >= 4 else None  # RD-02: menos de 4 letras não casa por núcleo
        for tabela, comeco in ((self.exato, visivel), (self.nucleo, por_nucleo)):
            # ponytail: varre todos os nomes a cada vizinho cortado; índice por prefixo se o ciclo pesar.
            achados = {hid for chave, hids in tabela.items()
                       if comeco and chave != comeco and chave.startswith(comeco) for hid in hids}
            candidatos = tuple(sorted(achados - {proprio}, key=ordem))
            if len(candidatos) == 1:
                return candidatos[0], ()
            if candidatos:
                return None, candidatos
        return None, ()

    def no_nome(self, texto: str, hid: str) -> bool:
        """O texto é o núcleo do host ou um trecho dele, em limite de `-`? É o host falando do próprio lugar."""
        n = nucleo(texto)
        return hid in self.nucleo.get(n, ()) or hid in self.trecho.get(n, ())


def itens_por_host(leitura) -> dict:
    """hostid → itens, em ordem de itemid. RD-02: o que qualquer visão lê é do equipamento e vai para a principal, menos o ping, que
    é de cada origem. Da mesma chave em duas, vale a da principal, se ela tem leitura."""
    por_host = {}
    for item in sorted(leitura.itens, key=lambda i: ordem(i["itemid"])):
        por_host.setdefault(item["hostid"], []).append(item)
    for grupo in dict.fromkeys(visoes(leitura).values()):
        do_equipamento = {}
        for hid in grupo:
            for item in por_host.get(hid, ()):
                ja = do_equipamento.get(item["key_"])
                if not item["key_"].startswith("icmpping") and (not ja or (_lido(item) and not _lido(ja))):
                    do_equipamento[item["key_"]] = item
            por_host[hid] = [i for i in por_host.get(hid, ()) if i["key_"].startswith("icmpping")]
        por_host[grupo[0]] += do_equipamento.values()
    return por_host


class Citacao(NamedTuple):
    """RD-16: o que o texto de uma interface cita."""
    alvo: str
    vlans: tuple  # as que o texto traz
    host: str | None  # casou por RD-02
    candidatos: tuple  # ambíguo: dois ou mais, em ordem; é a tupla do índice, a mesma para todos os casos iguais
    # As do texto e a da própria interface: é nelas que a citação mútua é procurada. Vazio no alvo que não casou com ninguém e no
    # ambíguo de porta com vizinho medido: lá quem diz o vizinho é a medida, e a citação não desfaz nem ajuda a desfazer nada.
    na_vlan: frozenset
    proprio: bool  # o alvo é trecho do nome de quem cita: o host fala do lugar onde ele mesmo está

    def cita(self, hid: str) -> bool:
        """`hid` é o alvo ou um dos candidatos. Busca binária: `hid in candidatos`, com um trecho comum a
        centenas de hosts citado milhares de vezes, custa o quadrado deles."""
        if self.host:
            return self.host == hid
        i = bisect.bisect_left(self.candidatos, ordem(hid), key=ordem)
        return i < len(self.candidatos) and self.candidatos[i] == hid


class Contexto:
    """O que todas as fontes consultam, montado uma vez por ciclo."""

    def __init__(self, leitura):
        self.hosts = {h["hostid"]: h for h in leitura.hosts}
        self.indice = Indice(leitura.hosts, visoes(leitura))
        self.itens = {hid: itens for hid, itens in itens_por_host(leitura).items() if hid in self.hosts}
        self.interfaces = {hid: {i.nome: i for i in interfaces.do_host(itens)} for hid, itens in self.itens.items()}
        self.com_tunel = {}  # RD-35: tipo de túnel → hosts com interface dele; o `tunel` genérico não aproxima ninguém
        for hid, do_host in self.interfaces.items():
            for tipo in {tecnologia(nome) for nome in do_host} - {None, "tunel"}:
                self.com_tunel.setdefault(tipo, set()).add(hid)
        self.indices = {}  # hostid → {ifIndex: nome}, quando a chave do item de status traz o índice
        # RD-14: (IP, via) → hosts que o declaram como deles; as vias estão em `_VIAS_DO_IP`. É o próprio host dizendo: para
        # achar o par de roteamento, vence o cadastro (o mesmo IP pode estar também em um host só de ping).
        self.ip_proprio = {}
        self.redes = {}  # RD-14, `rede`: rede ligada a uma interface → {IP: {(host, interface)}}
        self.redes_do = {}  # o mesmo por host: hostid → [(rede, IP dele, interface)]
        self.roteiam = set()  # hosts com IP em duas redes ou mais; o switch que só tem o IP de gerência não é roteador
        self.do_mac = {}  # RD-14: MAC → host, pela tabela de vizinhos de qualquer MikroTik; None se elas discordam
        # RD-14, para a memória: as sessões que têm item na leitura de hoje, (nó, `OSPF <ip>`) → chave de `SESSAO`, e
        # de que protocolos cada host entregou a tabela, (nó, `OSPF`).
        self.sessoes, self.tabelas = {}, set()
        self.ospf = {}  # RD-26: hostid → as sessões OSPF dele com os donos do IP, como o contrato as pede em `sessoes`
        # RD-35, LAN-to-LAN: quem lê os vizinhos (RD-19); em que portas viu algum que não é host ou é ambíguo, e quais hosts viu em cada
        # uma, hostid → {porta: nós}. None é a porta sem nome
        self.leem, self.estranhas, self.vistos = set(), {}, {}
        for hid, itens in self.itens.items():
            for item in itens:
                if item["key_"].startswith(_OSPF_IF):
                    via = "ospf" if _suportado(item) else "ospf que saiu"
                    self.ip_proprio.setdefault((_na_chave(item["key_"], _OSPF_IF), via), set()).add(hid)
                elif item["key_"] == "tv.lldp.rem.walk":
                    self._ler_macs(item.get("lastvalue") or "")
                elif item["key_"].startswith(coleta.CHAVE_VIZINHOS):
                    for v in coleta.ler_vizinhos(item.get("lastvalue") or "") or ():
                        self._dono_do_mac(v.mac, v.nome)
                m = _IFINDEX.search(item["key_"])
                par = m and interfaces.interface_do_item(item.get("name", ""), item["key_"])
                if par:
                    self.indices.setdefault(hid, {})[m.group(1)] = par[0]
            self._ler_ips(hid, itens)
        self._parecidas = {}  # hostid → {nome sem separadores, em minúsculas: nome real}
        self._citacoes = None
        self.medidas = {}  # hostid → portas com vizinho medido (LLDP, CDP, SSH), de hoje ou lembrado; ver `extrair`

    def _ler_macs(self, walk: str) -> None:
        linhas = {}
        for oid, v in ler_walk(walk):
            if oid.startswith(_VIZINHO_ROS):
                coluna, _, indice = oid[len(_VIZINHO_ROS):].partition(".")
                linhas.setdefault(indice, {})[coluna] = v
        for linha in linhas.values():
            self._dono_do_mac(linha.get("3"), interfaces.decodificar_hex(linha.get("6", "")), linha.get("2"))

    def _dono_do_mac(self, mac: str | None, nome: str | None, ip: str | None = None) -> None:
        mac, dono = interfaces.mac(mac or ""), self.indice.casar(nome or "")[0] or self.indice.casar(ip or "")[0]
        if mac and dono:
            self.do_mac[mac] = dono if self.do_mac.get(mac, dono) == dono else None

    def pelo_mac(self, texto: str | None) -> str | None:
        """RD-14: o host que se anuncia com esse MAC a algum MikroTik. O rádio airOS tem dois: diz o nome com o da antena e
        fala LLDP com o da porta de rede, que é o da antena com 1 a mais no quarto byte."""
        mac = interfaces.mac(texto or "")
        return self.do_mac.get(mac) or self.do_mac.get(mac - 0x10000) if mac else None

    def _ler_ips(self, hid: str, itens) -> None:
        colunas = {campo: {} for campo in _IP.values()}
        for item in itens:
            if item["key_"] in ("tv.ip.walk", "tv.if.walk"):
                for oid, v in ler_walk(item.get("lastvalue") or ""):
                    for prefixo, campo in _IP.items():
                        if oid.startswith(prefixo):
                            colunas[campo][oid[len(prefixo):]] = v
        dele = set()
        for ip, mascara in colunas["mascara"].items():
            try:
                rede = ipaddress.ip_network(f"{ip}/{mascara}", strict=False)
            except ValueError:  # a tabela é texto do equipamento (RD-27)
                continue
            self.ip_proprio.setdefault((ip, "tabela"), set()).add(hid)
            nome = interfaces.decodificar_hex(colunas["nome"].get(colunas["numero"].get(ip), ""))
            if rede.prefixlen < 32 and not interfaces.ignorar(nome):
                dele.add(rede)
            if rede.prefixlen >= 24 and not interfaces.ignorar(nome):  # em rede maior, estar junto não aproxima ninguém
                porta = nome if nome in self.interfaces.get(hid, {}) else _anunciada(nome)
                self.redes.setdefault(rede, {}).setdefault(ip, set()).add((hid, porta))
                self.redes_do.setdefault(hid, []).append((rede, ip, nome))
        if len(dele) > 1:
            self.roteiam.add(hid)

    def citacoes(self) -> tuple[dict, dict, dict]:
        """RD-16, uma vez por ciclo: {hostid: {interface: Citacao}}; para a citação mútua (RD-02), {(VLAN, o alvo é do próprio
        nome?): {hostid: citações dele nessa VLAN}}, uma por alvo; e, para o texto da prova (`_cita_de_volta`), {(hostid, VLAN):
        citações}, com as que a mútua deixa de fora. Os candidatos não são copiados."""
        if self._citacoes is None:
            por_host, por_vlan, por_texto, casar = {}, {}, {}, self.indice.casar
            for hid, portas in self.interfaces.items():
                medidas = self.medidas.get(hid, set())
                for nome, interface in portas.items():
                    trechos, vlans, _ = _trechos(texto_da_interface(interface))
                    if not trechos:
                        continue
                    alvo = trechos[0]
                    # RD-16: depois da marca de VLAN vem a porta. Se o que vem depois é nome de host (RD-02, sem
                    # o degrau do meio), o texto traz dois nomes e é lido inteiro.
                    if len(trechos) > 1 and any(casar("-".join(trechos[1:]), hid)):
                        alvo = "-".join(trechos)
                    host, candidatos = casar(alvo, hid, meio=True)
                    # A VLAN da citação é a que o texto traz e a da própria interface (`Vlanif2710`). A unidade lógica `.0`
                    # não é VLAN.
                    do_texto = (frozenset(vlans) | {interface.vlan_id}) - {None, 0}
                    # RD-02: a citação mútua é palpite e não abre conflito (RD-17) contra o que foi medido na porta, nela ou em
                    # membro dela (RD-08). A que não casou com ninguém só cita um vizinho OSPF (`_cita_o_vizinho`).
                    na_vlan = do_texto if host or (candidatos and nome not in medidas and medidas.isdisjoint(interface.membros)) else frozenset()
                    citacao = Citacao(alvo, vlans, host, candidatos, na_vlan, self.indice.no_nome(alvo, hid))
                    por_host.setdefault(hid, {})[nome] = citacao
                    for vlan in na_vlan:
                        por_vlan.setdefault((vlan, citacao.proprio), {}).setdefault(hid, {})[alvo, na_vlan] = citacao
                    for vlan in do_texto:
                        por_texto.setdefault((hid, vlan), []).append(citacao)
            self._citacoes = por_host, por_vlan, por_texto
        return self._citacoes

    def porta_parecida(self, hid: str, nome: str) -> str | None:
        """RD-11: `lag1` = `lag-1`. Devolve o nome real da interface do host, se houver."""
        if hid not in self._parecidas:  # uma vez por host: varrer as interfaces a cada pergunta custa o quadrado delas
            # de trás para a frente, para que entre dois nomes parecidos fique o primeiro em ordem de texto
            self._parecidas[hid] = {_SEPARADORES.sub("", n).lower(): n
                                    for n in sorted(self.interfaces.get(hid, {}), reverse=True)}
        return self._parecidas[hid].get(_SEPARADORES.sub("", nome).lower())

    def porta_citada(self, hid: str, descricao: str, serve) -> str | None:
        """RD-11, regra 5: a porta do host que a descrição cita (`...-Eth-Trunk1`, `CLIENTE-ether1`), entre as que
        `serve` aceita. O nome tem de estar inteiro, entre separadores, e ter letra: um número solto não é citação.
        O trecho mais longo vence; no empate, o mais perto do fim."""
        partes = [parte for parte in _SEPARADORES.split(descricao) if parte]
        for tamanho in range(min(len(partes), 5), 0, -1):  # nome de porta não passa de cinco pedaços
            for inicio in range(len(partes) - tamanho, -1, -1):
                trecho = "".join(partes[inicio:inicio + tamanho])
                nome = self.porta_parecida(hid, trecho) if any(c.isalpha() for c in trecho) else None
                if nome and serve(nome):
                    return nome
        return None

    def e_vlan(self, hid: str, porta: str | None) -> bool:
        """RD-10, pela interface conhecida; para porta que o Zabbix não conhece, pelo nome."""
        conhecida = self.interfaces.get(hid, {}).get(porta)
        return bool(porta) and (conhecida.vlan if conhecida else interfaces.vlan(porta)[0])


def ler_walk(texto: str):
    """Item de walk SNMP, linhas `.<oid> = TIPO: "valor"` → (oid, valor). Linha pela metade não é valor: fica de
    fora a que abre aspas e não fecha, a sem tipo que começa por letra (tipo cortado, ou aviso do SNMP como
    `No Such Instance`) e a última de um texto que bateu no limite do Zabbix. O Hex-STRING vem quebrado a cada 16
    bytes: a linha só de bytes continua a de cima."""
    linhas = _CONTINUA_HEX.sub(" ", texto).splitlines()
    if len(texto) >= _LIMITE_TEXT:
        del linhas[-1:]
    for linha in linhas:
        m = _LINHA_WALK.match(linha.strip())
        if not m:
            continue
        oid, tipo, valor = m.group(1), m.group(2), m.group(3).strip()
        com_aspas = valor.startswith('"')
        if com_aspas and (len(valor) < 2 or not valor.endswith('"')):
            continue
        if not tipo and not com_aspas and valor[:1].isalpha():
            continue
        yield oid, re.sub(r'\\(["\\])', r"\1", valor[1:-1]) if com_aspas else valor  # aspas e barra vêm escapadas


def _trechos(descricao: str) -> tuple[list, tuple, str | None]:
    """RD-16: descrição → (trechos que a marca de VLAN separa, já sem os papéis; VLANs citadas; nome de LAG do
    fim). Em `<vizinho>-VL<n>-<porta>` o primeiro trecho é o vizinho e o segundo, a porta."""
    texto, lag = _VL_SOLTO.sub(r"\1", descricao.strip()), None
    m = _LAG_NO_FIM.search(texto)
    if m:
        lag, texto = m.group(1), texto[:m.start()]
    vlans, trechos = [], [[]]
    for parte in re.split(r"[-_\s]+", texto):
        vl = _VL.fullmatch(parte)
        if vl:
            vlans.append(int(vl.group(1)))
            trechos.append([])
        elif parte:
            trechos[-1].append(parte)
    for resto in trechos:
        while resto:
            if resto[0].upper() in _PAPEIS or _CIR.fullmatch(resto[0]):
                del resto[0]
            elif resto[0].upper() == "CIR" and len(resto) > 1 and resto[1].isdigit():
                del resto[:2]
            else:
                break
    return ["-".join(resto) for resto in trechos if resto], tuple(vlans), lag


def alvo_da_descricao(descricao: str) -> tuple[str, tuple, str | None]:
    """RD-16: descrição → (alvo, VLANs citadas, nome de LAG do fim). O alvo casa por RD-02 e é o primeiro trecho:
    o que vem depois da marca de VLAN (`ten-2`, `giga-5`) fica de fora. O texto que cita host dos dois lados da
    marca é lido inteiro, e isso só `Contexto.citacoes` sabe."""
    trechos, vlans, lag = _trechos(descricao)
    return (trechos[0] if trechos else ""), vlans, lag


def no_gerencia(host) -> str:
    """RD-22: quem mede o host. Em grupo de proxies vale `assigned_proxyid`; 0 é o próprio servidor."""
    proxy = host.get("assigned_proxyid") if str(host.get("monitored_by")) == "2" else host.get("proxyid")
    return f"proxy:{proxy}" if proxy and str(proxy) != "0" else "servidor"


def nome_do_medidor(no: str, proxies) -> str:
    """O nome de quem mede (`no_gerencia`). Proxy que a leitura não trouxe fica `proxy <id>`."""
    if no == "servidor":
        return "Zabbix server"
    return next((p["name"] for p in proxies if f"proxy:{p['proxyid']}" == no and p.get("name")), no.replace(":", " "))


def gerencia(host) -> Prova:
    """RD-21: a ligação do órfão. SNMP na interface principal → udp; agente, JMX, IPMI ou item web → tcp."""
    lista = host.get("interfaces") or []
    principal = next((i for i in lista if str(i.get("main")) == "1"), lista[0] if lista else {})
    no, medidor = f"host:{host['hostid']}", no_gerencia(host)
    return Prova("gerencia", medidor, no, None, medidor, None, "sem vizinhança conhecida: só quem o mede",
                 camada="internet", transporte=("udp" if str(principal.get("type")) == "2" else "tcp",))


def _casar(ctx, hid, fonte, porta, texto, pendentes, mac=None) -> str | None:
    alvo, candidatos = ctx.indice.casar(texto, hid)
    alvo = alvo or ctx.pelo_mac(mac)
    if candidatos and not alvo:  # RD-02: ambíguo não casa; fica para o investigador (o texto já se refere a hosts, RD-26)
        # A tupla é a do índice, a mesma para todos os casos iguais: uma cópia por caso, com um sufixo comum a
        # centenas de hosts citado milhares de vezes, são dezenas de milhões de itens na memória.
        pendentes.append({"tipo": "ambiguo", "host": hid, "porta": porta, "fonte": fonte, "texto": texto.strip(),
                          "candidatos": candidatos})
    return alvo


def _id_lldp(valor: str) -> str:
    """RD-04: com a MIB de LLDP carregada no Zabbix, o id de porta e o de chassi saem pela dica de exibição dela, a
    `1x:`, e `ether2` vem como `65:74:68:65:72:32`. O que não vira texto legível fica como veio: MAC, ou porta que se
    chama mesmo `1:24`."""
    if not _DICA_1X.match(valor):
        return interfaces.decodificar_hex(valor)
    octetos = " ".join(o.zfill(2) for o in valor.split(":"))
    lido = interfaces.decodificar_hex(octetos)
    return valor if lido == octetos else lido


def _tabelas_lldp(itens) -> tuple[dict, dict]:
    """RF-02: walk (`tv.lldp.*`) e itens do template herdado (`lldpRem*` + `nt.lldp.locports`) viram a mesma tabela.
    vizinhos: {(porta local, índice): {campo: valor}}; locais: {porta local: {"3": id, "4": descrição}}.
    O walk pode trazer as duas MIBs do padrão (template do Datacom). Quem responde pelas duas repete os mesmos vizinhos com outro número de
    porta: vale uma só, a LLDP-MIB se ela trouxe vizinho, senão a LLDP-V2-MIB, cada uma com a sua tabela local."""
    por_mib = [({}, {}) for _ in _LOC]  # (vizinhos, locais) de cada MIB, na ordem de `_REM` e de `_LOC`
    # RD-04: o texto pode chegar em hexadecimal; o id (porta, chassi e a coluna 3 da tabela local), em dois formatos.
    ler = lambda campo, v: (_id_lldp if campo in ("porta", "chassi", "3") else interfaces.decodificar_hex)(v)
    for item in itens:
        chave, valor = item["key_"], item.get("lastvalue") or ""
        if chave == "tv.lldp.rem.walk":
            for oid, v in ler_walk(valor):
                for mib, (prefixo, (colunas, porta)) in enumerate(_REM.items()):
                    coluna, *indice = oid[len(prefixo):].split(".") if oid.startswith(prefixo) else [""]
                    if coluna in colunas and len(indice) >= porta:
                        vizinho = (indice[-porta], ".".join(indice[1 - porta:]))
                        por_mib[mib][0].setdefault(vizinho, {})[colunas[coluna]] = ler(colunas[coluna], v)
        elif chave in ("tv.lldp.loc.walk", "nt.lldp.locports"):
            for oid, v in ler_walk(valor):
                mib = next((n for n, prefixo in enumerate(_LOC) if oid.startswith(prefixo)), None)
                coluna, _, porta = oid[len(_LOC[mib]):].partition(".") if mib is not None else ("", "", "")
                if coluna in ("3", "4"):
                    por_mib[mib][1].setdefault(porta.split(".")[0], {})[coluna] = ler(coluna, v)
        else:
            nome, _, indice = chave.partition("[")
            partes = indice.rstrip("]").split(".")
            if nome in _ITENS_REM and len(partes) >= 2:
                campo = _ITENS_REM[nome]
                por_mib[0][0].setdefault((partes[-2], partes[-1]), {})[campo] = ler(campo, valor.strip())
    return next((tabelas for tabelas in por_mib if any(any(v.values()) for v in tabelas[0].values())), por_mib[0])


def _anunciada(texto: str) -> str | None:
    """RD-26: nome de porta que veio da rede e que o Zabbix não conhece só passa com forma de nome de interface."""
    return texto if not _MAC.match(texto) and interfaces.parece_porta(texto) else None


def _porta_local(ctx, hid, numero, local) -> str | None:
    """RD-14: o número é a porta local; o nome vem da tabela local, ou do ifName. A descrição local (coluna 4) é
    texto livre: vale se for nome de interface do host ou, na falta de tudo, se tiver forma de porta: há RouterOS em que
    o id é o MAC e o nome só vem nela. Id que é só um número não é nome: vale o ifName."""
    conhecidas = ctx.interfaces.get(hid, {})
    ident, descricao = (interfaces.limpar_porta_remota(local.get(coluna) or "") for coluna in ("3", "4"))
    return (next((c for c in (ident, descricao) if c in conhecidas), None)
            or (None if ident.isdigit() else _anunciada(ident))
            or ctx.indices.get(hid, {}).get(numero) or _anunciada(descricao))


def _porta_remota(ctx, hid, porta_id, porta_desc) -> str | None:
    """RD-05. A descrição anunciada só vale se for nome de interface do vizinho: ela é texto livre."""
    conhecidas = ctx.interfaces.get(hid, {})
    candidatos = [interfaces.limpar_porta_remota(v) for v in (porta_id, porta_desc) if v]
    achada = next((c for c in candidatos if c in conhecidas), None)
    return achada or (_anunciada(candidatos[0]) if porta_id else None)


def _da_porta(ctx, hid, fonte, numero, porta, e_vlan, vistos, pendentes, anuncios):
    """Os vizinhos que uma porta anuncia, por LLDP ou por SSH, viram provas. `vistos` é a lista de (índice, campos)
    já em ordem; `numero` é como a memória reconhece a porta (RD-20) e como o segmento se chama quando a porta não
    tem nome que possa aparecer; `e_vlan` diz se ela é interface VLAN (RD-10)."""
    eu, sigla = f"host:{hid}", fonte.upper()
    identidades, fora, reconhecidos = set(), set(), {}  # vizinhos; os que não são hosts; alvo → (porta, nome)
    for indice, v in vistos:
        nome = v.get("nome") or ""
        alvo = _casar(ctx, hid, fonte, porta, nome, pendentes, v.get("chassi"))
        if alvo == hid:  # RD-02: quem se vê na própria porta (laço, ponte) não é vizinho de si mesmo
            continue
        if alvo:  # o mesmo vizinho anunciado duas vezes é um vizinho só; fica a primeira porta remota conhecida
            identidades.add(alvo)
            remota = _porta_remota(ctx, alvo, v.get("porta") or "", v.get("porta_desc") or "")
            if alvo not in reconhecidos or (remota and not reconhecidos[alvo][0]):
                reconhecidos[alvo] = (remota, nome)
            continue
        eu_mesmo, candidatos = ctx.indice.casar(nome)
        if eu_mesmo == hid:
            continue
        # o mesmo vizinho com vários MACs conta uma vez; nome genérico só se distingue pelo MAC
        n = nucleo(nome)
        com_nome = n and n not in _GENERICOS and not _MAC.match(nome.strip())
        identidade = "nome:" + n if com_nome else "mac:" + (v.get("chassi") or indice)
        identidades.add(identidade)
        if not candidatos:  # nome ambíguo é de host monitorado, só não se sabe qual: não é "não monitorado"
            fora.add(identidade)
    if not identidades:
        return
    ctx.vistos.setdefault(hid, {}).setdefault(porta, set()).update(f"host:{alvo}" for alvo in reconhecidos)
    if len(identidades) > len(reconhecidos):
        ctx.estranhas.setdefault(hid, set()).add(porta)
    # RD-20: quem hoje só mandou o MAC pode ser o vizinho de ontem com o nome em falta, e não desmente a lembrança.
    if any(not i.startswith("mac:") for i in identidades):
        anuncios[(eu, fonte, numero)] = porta
    origem, porta_origem, rotulo = eu, porta, porta or f"porta {numero}"
    # RD-18: vários vizinhos na mesma porta são um segmento, não vários cabos. Interface VLAN não: ela vê todos os que
    # estão na mesma rede, e a prova sai marcada, para a junção (`correlacao._da_vlan`).
    if len(identidades) > 1 and not e_vlan:
        # ponytail: um segmento por porta que o vê. Se dois hosts do mesmo trecho coletam LLDP, saem dois
        # segmentos; fundi-los (união dos que se enxergam) fica para quando a rede real mostrar o caso.
        origem, porta_origem = f"segmento:{hid}:{porta or numero}", None
        yield Prova(fonte, eu, eu, porta or numero, origem, None,
                    f"{rotulo}: {len(identidades)} vizinhos {sigla} na mesma porta",
                    nao_monitorados=len(fora), local=numero)
    na_vlan = e_vlan and len(identidades) > 1
    for alvo in sorted(reconhecidos, key=ordem):
        remota, nome = reconhecidos[alvo]
        yield Prova(fonte, eu, origem, porta_origem, f"host:{alvo}", remota,
                    f"{rotulo}: " + ("na mesma VLAN, " if na_vlan else f"vizinho {sigla} ")
                    + (f'"{nome}"' if ctx.indice.casar(nome, hid)[0] else "reconhecido pelo MAC")  # RD-26
                    + (f" na porta {remota}" if remota else ""), camada="virtual" if e_vlan else "fisica", local=numero, compartilhada=na_vlan)


def _lldp(ctx, hid, itens, pendentes, anuncios):
    vizinhos, locais = _tabelas_lldp(itens)
    if any(any(v.values()) for v in (*vizinhos.values(), *locais.values())):  # RD-19: trouxe vizinho, ou a tabela local prova que lê
        ctx.leem.add(hid)
    por_porta = {}
    for (numero, indice), v in vizinhos.items():
        if any(v.values()):  # RD-19: linha vazia é "não sei", não é vizinho
            por_porta.setdefault(numero, []).append((indice, v))
    for numero in sorted(por_porta, key=ordem):
        local = locais.get(numero, {})
        porta = _porta_local(ctx, hid, numero, local)
        # RD-10: o nome que não pode aparecer (RD-26) ainda diz se é VLAN. Ele é o id ou, se o id é o MAC, a descrição.
        ident = local.get("3") or ""
        e_vlan = ctx.e_vlan(hid, porta) if porta else interfaces.vlan((local.get("4") or "") if _MAC.match(ident) else ident)[0]
        vistos = sorted(por_porta[numero], key=lambda par: ordem(par[0]))
        yield from _da_porta(ctx, hid, "lldp", numero, porta, e_vlan, vistos, pendentes, anuncios)


def _ssh(ctx, hid, itens, pendentes, anuncios):
    """Feature 004: a tabela de vizinhos colhida por SSH vale como a do LLDP, segmento incluído (RD-18). A porta
    local é texto do equipamento, e no MikroTik o nome é livre: só aparece a que o Zabbix conhece ou a que tem
    forma de porta (RD-26). A saída não traz número de porta: o `numero` da memória e do segmento é o próprio
    nome, ou um resumo dele (`ssh-` + 8 dígitos do SHA-256, com o hostid junto para o mesmo nome em dois hosts
    não dar o mesmo resumo) quando o nome não pode aparecer. De dois itens de vizinhos no mesmo host vale o de
    menor itemid. Valor que o equipamento cortou (`coleta.CORTE`) não passa por inteiro: o nome vai marcado como
    `Cortado`, para o índice casar pelo começo (RD-02), e a porta remota só vale se uma única interface conhecida
    do vizinho começa pela parte visível e continua depois dela; senão fica nula (RD-05)."""
    saida = next((i.get("lastvalue") or "" for i in itens if i["key_"].startswith(coleta.CHAVE_VIZINHOS)), "")
    conhecidas, por_porta, completadas = ctx.interfaces.get(hid, {}), {}, {}
    for n, v in enumerate(coleta.ler_vizinhos(saida, conhecidas) or ()):
        if v.por_ponte:
            continue
        ctx.leem.add(hid)
        visto = {"nome": Cortado(v.nome + coleta.CORTE) if v.nome_cortado else v.nome, "chassi": v.mac,
                 "porta": v.remota}
        if v.remota_cortada:
            alvo = ctx.indice.casar(visto["nome"] or "", hid)[0]
            visivel = interfaces.limpar_porta_remota(v.remota) if len(v.remota) >= coleta.VISIVEL_MIN else None
            cabem = [p for p in ctx.interfaces.get(alvo, {}) if visivel and p != visivel and p.startswith(visivel)]
            visto["porta"] = cabem[0] if len(cabem) == 1 else None
            completadas.setdefault((alvo, visto["porta"]), []).append((v.porta, visto))
        por_porta.setdefault(v.porta, []).append((str(n), visto))
    # Uma porta não recebe dois cabos. A mesma porta completada a partir de duas portas locais não era a única do
    # vizinho, era a única que o Zabbix conhece: nenhuma das duas fica com ela.
    # ponytail: com uma porta local só, a única conhecida ainda vale, mesmo que a real seja outra que o Zabbix não
    # conhece. Conferir contra a outra ponta quando a rede real mostrar o caso.
    for citam in completadas.values():
        if len({local for local, _ in citam}) > 1:
            for _, visto in citam:
                visto["porta"] = None
    for crua in sorted(por_porta):
        porta = crua if crua in conhecidas else _anunciada(crua)
        numero = porta or "ssh-" + hashlib.sha256(f"{hid}\n{crua}".encode(errors="surrogatepass")).hexdigest()[:8]
        yield from _da_porta(ctx, hid, "ssh", numero, porta, ctx.e_vlan(hid, crua), por_porta[crua], pendentes,
                             anuncios)


def _cdp(ctx, hid, itens, pendentes, anuncios):
    vistos = {}
    for item in itens:
        nome, _, indice = item["key_"].partition("[")
        if nome in ("cdpCacheDeviceId", "cdpCacheDevicePort"):
            valor = interfaces.decodificar_hex((item.get("lastvalue") or "").strip())
            vistos.setdefault(indice.rstrip("]"), {})[nome] = valor
    eu = f"host:{hid}"
    for indice in sorted(vistos):
        nome = vistos[indice].get("cdpCacheDeviceId", "")
        ifindex = indice.split(".")[0]  # o índice do CDP começa pelo ifIndex
        porta = ctx.indices.get(hid, {}).get(ifindex)
        if nome:
            anuncios[(eu, "cdp", ifindex)] = porta
            ctx.leem.add(hid)
        alvo = _casar(ctx, hid, "cdp", porta, nome, pendentes)
        if nome and not alvo:
            ctx.estranhas.setdefault(hid, set()).add(porta)
        if alvo:
            ctx.vistos.setdefault(hid, {}).setdefault(porta, set()).add(f"host:{alvo}")
            remota = _porta_remota(ctx, alvo, vistos[indice].get("cdpCacheDevicePort", ""), "")
            texto = f'{porta or "porta desconhecida"}: vizinho CDP "{nome}"' + (f" na porta {remota}" if remota else "")
            yield Prova("cdp", eu, eu, porta, f"host:{alvo}", remota, texto, local=ifindex)


def _lido(item) -> bool:
    """O item tem leitura do último dia: antes disso o Zabbix responde sem valor e com o relógio zerado."""
    return _suportado(item) and str(item.get("lastclock") or "0") != "0"


def _radio(ctx, hid, itens):
    """A estação que saiu deixa o item sem leitura, e o Zabbix pode guardá-lo por meses. Só vale como saída se a antena ainda é
    lida: a partir daí quem responde é a memória (RD-20). Antena que ninguém lê é "não sei" (RD-19), e a ligação fica."""
    eu, antena_lida = f"host:{hid}", any(_lido(i) for i in itens if not i["key_"].startswith("icmpping"))
    for item in itens:
        nome = item.get("name", "")
        if item["key_"].startswith("sinal[") and nome.endswith(" (Sinal)") and (_lido(item) or not antena_lida):
            estacao = interfaces.decodificar_hex(nome[:-len(" (Sinal)")])
            alvo, _ = ctx.indice.casar(estacao, hid)  # RD-26: estação que não casa não vai a lugar nenhum
            if alvo:
                yield Prova("radio", eu, eu, None, f"host:{alvo}", None, f'estação de rádio "{estacao}" com sinal',
                            transporte=("radio",))


def texto_da_interface(interface) -> str:
    """RD-16: o texto que cita o vizinho. É a descrição; se ela vier vazia, o nome da interface, só na forma
    medida, `<vizinho>-VL<n>-<porta>` (marca de VLAN com texto antes dela), e desde que não seja nome de porta:
    `ALFA-VL2710-lag-2` cita; `vlan10-GERENCIA`, `ALFA`, `bridge-vlan10`, `Vlanif2710` e `lag-2` não citam."""
    nome = interface.nome
    return interface.descricao or (nome if _CITA_NO_NOME.match(nome) and not interfaces.parece_porta(nome) else "")


def _na_vlan(por_vlan, c):
    """RD-02: os {host: citações} de cada VLAN de `c` que valem como citação de volta. Dois hosts que falam cada um
    do próprio lugar não se citam: são equipamentos do mesmo lugar descrevendo a subida."""
    for vlan in c.na_vlan:
        yield por_vlan.get((vlan, False), {})
        if not c.proprio:
            yield por_vlan.get((vlan, True), {})


def _de_volta(por_vlan, de, c) -> set:
    """RD-02: dos hosts que a citação `c`, feita por `de`, pode ser, os que citam `de` na mesma VLAN. Para no
    segundo, que dois já é ambíguo, e percorre o lado menor: os candidatos, ou quem cita na VLAN."""
    achados, possiveis = set(), c.candidatos or (c.host,)
    for citam in _na_vlan(por_vlan, c):
        for x in possiveis if len(possiveis) < len(citam) else [y for y in citam if c.cita(y)]:
            if x in citam and any(q.cita(de) for q in citam[x].values()):
                achados.add(x)
                if len(achados) > 1:
                    return achados
    return achados


def _mutuo(por_vlan, hid, c) -> tuple[str | None, bool]:
    """RD-02, citação mútua → (o par, a ligação só existe por ela?). O par é, entre os candidatos de um alvo
    ambíguo, o único que cita este host de volta na mesma VLAN, desde que do lado dele este host também seja o
    único. Dois que citam de volta continuam sendo dois. Se o par casou sozinho com este host, a citação dele já
    diz quem é o vizinho; se os dois textos são ambíguos, só a citação mútua diz."""
    pares = _de_volta(por_vlan, hid, c)
    if len(pares) != 1:
        return None, False
    (par,) = pares
    voltam = [q for citam in _na_vlan(por_vlan, c) for q in citam.get(par, {}).values() if q.cita(hid)]
    if any(q.host for q in voltam):
        return par, False
    return (par, True) if any(_de_volta(por_vlan, par, q) == {hid} for q in voltam) else (None, False)


def _pelo_tunel(ctx, hid, nome, c) -> str | None:
    """RD-35: o outro lado de um túnel tem túnel do mesmo tipo, e só quem o tem é candidato. Entre tão poucos, se o texto não casou com
    ninguém, vale o único que tem no nome mais da metade das palavras dele, de 4 letras ou mais: com a metade justa, `ABRIGO-GAMA`
    ligaria ao `ABRIGO-DELTA`."""
    # ponytail: limiar escolhido com quatro túneis medidos, todos certos. Rever quando houver mais.
    com_tunel = ctx.com_tunel.get(tecnologia(nome), set()) - {hid}
    if c.candidatos:
        achados = com_tunel.intersection(c.candidatos)
    else:
        palavras = {p for p in nucleo(c.alvo).split("-") if sum(x.isalpha() for x in p) >= 4} - _PAPEIS
        achados = {x for x in com_tunel if palavras and 2 * len(
            palavras & set(nucleo(ctx.hosts[x].get("name") or ctx.hosts[x].get("host") or "").split("-"))) > len(palavras)}
    return achados.pop() if len(achados) == 1 else None


def _descricao(ctx, hid, pendentes):
    citacoes, por_vlan, _ = ctx.citacoes()
    mutuos = {}  # o mesmo alvo na mesma VLAN, em outra porta do host, dá o mesmo par: conta feita uma vez
    for nome, c in sorted(citacoes.get(hid, {}).items()):
        alvo, so_mutua = c.host or _pelo_tunel(ctx, hid, nome, c), False
        if not alvo and not c.candidatos:
            continue
        if not alvo:
            if (c.alvo, c.na_vlan) not in mutuos:
                mutuos[c.alvo, c.na_vlan] = _mutuo(por_vlan, hid, c)
            alvo, so_mutua = mutuos[c.alvo, c.na_vlan]
            if not alvo:  # ambíguo não casa; fica para o investigador (o texto já se refere a hosts, RD-26)
                pendentes.append({"tipo": "ambiguo", "host": hid, "porta": nome, "fonte": "descricao",
                                  "texto": c.alvo, "candidatos": c.candidatos})
                continue
        yield _da_descricao(ctx, hid, nome, c, alvo, so_mutua)


def _no_nome_dele(ctx, c, v) -> bool:
    """O alvo da citação está no nome de `v`, ainda que só no meio, e tem letras que bastem para não ser acaso (RD-02)."""
    return sum(x.isalpha() for x in nucleo(c.alvo)) >= 4 and ctx.indice.no_nome(c.alvo, v)


def _cita_de_volta(ctx, hid, nome, c, alvo) -> bool:
    """RD-26: algum texto do host `alvo` cita este na mesma VLAN? É dito sempre que existe, e não só quando desfez uma dúvida: o alvo no
    meio do nome só vira candidato se há outro host com ele, e a frase contaria que há. Por isso vale também sem ter casado."""
    vlans = set(c.vlans) | {ctx.interfaces[hid][nome].vlan_id}
    return any((q.cita(hid) or not q.host and _no_nome_dele(ctx, q, hid)) and not (c.proprio and q.proprio)  # RD-02, como em `_na_vlan`
               for vlan in vlans for q in ctx.citacoes()[2].get((alvo, vlan), ()))


def _da_descricao(ctx, hid, nome, c, alvo, so_mutua=False) -> Prova:
    """A prova de que o texto da interface `nome` cita o host `alvo`."""
    eu, descricao, tunel = f"host:{hid}", ctx.interfaces[hid][nome].descricao, bool(_TUNEL.match(nome))
    # RD-26: o texto só fala das duas pontas. O nome de LAG do fim (RD-16) é porta do próprio host, e não a do vizinho.
    return Prova("descricao", eu, eu, nome, f"host:{alvo}", None,
                 f"{nome}: " + (f'descrição "{descricao}"' if descricao else "o nome cita o vizinho")
                 + (", e o vizinho cita este host na mesma VLAN" if _cita_de_volta(ctx, hid, nome, c, alvo) else ""),
                 camada="virtual" if tunel else "fisica", transporte=("vpn",) if tecnologia(nome) else (), vlans=c.vlans,
                 mutua=so_mutua)


def _cita_o_vizinho(ctx, hid, c, v) -> bool:
    """RD-35: o texto que não casou com um host só pode ser `v`, vizinho OSPF deste host? Entre tão poucos vale também o alvo que só
    está no meio do nome. Não vale o próprio lugar: se os dois nomes têm o mesmo lugar e o texto cita só um pedaço dele, fala de um terceiro
    (em `SWT-NORTE-GAMA`, `GAMA` não é `PTP-NORTE-GAMA`)."""
    if c.host or (c.candidatos and not c.cita(v)):
        return False
    alvo = nucleo(c.alvo)
    if not c.candidatos and not _no_nome_dele(ctx, c, v):
        return False
    n = alvo.count("-") + 1
    for nome in {ctx.hosts[hid].get("host") or "", ctx.hosts[hid].get("name") or ""}:
        meu = nucleo(nome).split("-")
        for i in range(len(meu) - n + 1):
            if "-".join(meu[i:i + n]) == alvo and (
                    n == len(meu) or i and ctx.indice.no_nome("-".join(meu[i - 1:i + n]), v)
                    or i + n < len(meu) and ctx.indice.no_nome("-".join(meu[i:i + n + 1]), v)):
                return False
    return True


def cabo_da_sessao(ctx, todas, pendentes, anuncios, sem_sessao=frozenset()) -> list:
    """RD-35, o cabo que a porta conta: a porta cuja descrição cita um só dos vizinhos OSPF do host é de um cabo com ele, mesmo que
    o texto sirva a outros hosts da rede. `todas` são as provas do dia com a memória: a sessão que caiu depois de estar de pé conta, senão a
    ligação trocaria de id bem na queda. O caso resolvido sai de `pendentes`. `sem_sessao` são os pares cuja sessão uma pessoa tirou do
    mapa (RD-28): a descrição não basta para trazê-la de volta como cabo."""
    lag_de = {(hid, membro): i.nome for hid in ctx.interfaces for i in ctx.interfaces[hid].values() for membro in i.membros}
    # host → vizinhos OSPF; (host, porta ou LAG) → nós a que outra prova física liga a porta, ou nenhum: o vizinho medido não é host
    vizinhos, de_pessoa, alvos = {}, {}, {(no[5:], lag_de.get((no[5:], porta), porta)): set() for (no, _, _), porta in anuncios.items() if porta}
    for p in todas:
        for no, porta, outro in ((p.a, p.porta_a, p.b), (p.b, p.porta_b, p.a)):
            if p.fonte == "roteamento" and p.local.startswith("OSPF "):
                vizinhos.setdefault(no[5:], set()).add(outro[5:])
            elif p.camada == "fisica" and porta:
                # A decisão de uma pessoa conta como cabo do par, mas não toma a porta: na troca de vizinho, o cabo rejeitado tem de
                # continuar nascendo, para levar a sessão com ele.
                (de_pessoa if p.fonte == "manual" else alvos).setdefault((no[5:], lag_de.get((no[5:], porta), porta)), set()).add(outro)
    # (host, vizinho) → portas do host com cabo até ele
    do_par = Counter((hid, no) for hid, _, no in {(*onde, no) for tabela in (alvos, de_pessoa) for onde, nos in tabela.items() for no in nos})
    saida, resolvidos = [], set()
    for hid in sorted(vizinhos, key=ordem):
        citam = {}  # vizinho → {porta ou LAG: as interfaces que o citam}
        for nome, c in sorted(ctx.citacoes()[0].get(hid, {}).items()):
            quem = [v for v in vizinhos[hid] if _cita_o_vizinho(ctx, hid, c, v)]
            porta = lag_de.get((hid, nome), nome)
            if len(quem) == 1 and (hid, porta) not in alvos and not ctx.interfaces[hid][nome].vlan and not _TUNEL.match(nome):
                citam.setdefault(quem[0], {}).setdefault(porta, []).append((nome, c))
        for v, portas in sorted(citam.items(), key=lambda par: ordem(par[0])):
            # Um cabo por par: não se sabe de qual dos dois a porta é.
            if do_par[hid, f"host:{v}"] or do_par[v, f"host:{hid}"] > 1 or frozenset((f"host:{hid}", f"host:{v}")) in sem_sessao:
                continue
            lags = [porta for porta in portas if ctx.interfaces[hid][porta].lag]
            unica = next(iter(portas)) if len(portas) == 1 else lags[0] if len(lags) == 1 else None
            if unica:  # RD-26: o texto de cada membro do LAG, como em `_descricao`: um terceiro host com o nome não muda as provas
                saida += [_da_descricao(ctx, hid, nome, c, v) for nome, c in portas[unica]]
            else:
                citadas = [_da_descricao(ctx, hid, *portas[porta][0], v) for porta in sorted(portas)]
                saida.append(replace(citadas[0], porta_a=None, texto="; ".join(p.texto for p in citadas)))
            resolvidos |= {(hid, nome) for iguais in portas.values() for nome, _ in iguais}
    pendentes[:] = [x for x in pendentes if x["fonte"] != "descricao" or (x["host"], x["porta"]) not in resolvidos]
    return saida


def _tag(ctx, visao, pendentes):
    hid = ctx.indice.principal(visao)
    eu = f"host:{hid}"
    for tag in ctx.hosts[visao].get("tags") or []:
        nome, valor = tag.get("tag"), (tag.get("value") or "").strip()
        if nome == "nt:uplink":  # nt:uplink=<host>:<porta>
            alvo_txt, dois_pontos, porta = valor.rpartition(":")
            if not dois_pontos:
                alvo_txt, porta = valor, ""
        elif nome == "nt:parent":  # nt:parent=<host>: quem carrega este host (VM → hipervisor)
            alvo_txt, porta = valor, ""
        else:
            continue
        alvo = _casar(ctx, hid, "tag", None, alvo_txt, pendentes)
        if alvo:
            yield Prova("tag", eu, eu, None, f"host:{alvo}", porta.strip() or None, f"tag {nome}={valor}",
                        camada="fisica" if nome == "nt:uplink" else "virtual")


def _na_chave(chave: str, prefixo: str) -> str:
    return chave[len(prefixo):].rstrip("]").strip('"')


def _suportado(item) -> bool:
    return str(item.get("state") or "0") == "0"


def _ponta_local(ctx, hid, ip, meus) -> tuple[str | None, str | None]:
    """RD-14: (o IP deste host na rede do vizinho OSPF, a interface dela). A tabela de IPs diz os dois. Sem ela, `meus` são os IPs das interfaces
    OSPF do host: a sessão só existe entre dois da mesma rede, e o da rede do vizinho é o que mais se parece com o dele."""
    try:
        vizinho = ipaddress.IPv4Address(ip)
        dele = [(-rede.prefixlen, meu, nome) for rede, meu, nome in ctx.redes_do.get(hid, ()) if vizinho in rede and meu != ip]
        if dele:
            _, meu, nome = min(dele)
            return meu, nome or None
        distancia, meu = min(((int(ipaddress.IPv4Address(meu)) ^ int(vizinho), meu) for meu in meus), default=(4, None))
        return (meu if distancia < 4 else None), None  # só no mesmo /30 ou /31: mais longe, o IP é de outro enlace, e falta a leitura do certo
    except ValueError:  # a chave é texto do Zabbix, e pode não ser um IP
        return None, None


def _roteamento(ctx, hid, itens):
    eu, sessoes = f"host:{hid}", {}  # (protocolo, ip do par) → está de pé? None: há item para ela, sem leitura
    sairam = set()  # as OSPF cujo item não é mais suportado: vão para o painel, e não viram prova
    paradas = set()  # as do walk com erro: o Zabbix guarda o último valor, que não diz como elas estão hoje (RD-19)
    meus = [_na_chave(i["key_"], _OSPF_IF) for i in itens if i["key_"].startswith(_OSPF_IF) and _suportado(i)]
    for item in itens:
        chave, valor = item["key_"], item.get("lastvalue") or ""
        if chave in _ROTEAMENTO:
            prefixo, bom, protocolo = _ROTEAMENTO[chave]
            for oid, v in ler_walk(valor):
                if oid.startswith(prefixo):  # o IP do par são os quatro primeiros números do índice
                    ip = ".".join(oid[len(prefixo):].split(".")[:4])
                    if _suportado(item):
                        sessoes[(protocolo, ip)] = re.findall(r"\d+", v)[-1:] == [bom]
                    else:
                        paradas.add((protocolo, ip))
        if not _suportado(item):  # o par saiu da tabela, e o Zabbix guarda o último valor dele: decide a memória
            if chave.startswith(_OSPF_VIZINHO):
                sairam.add(("OSPF", _na_chave(chave, _OSPF_VIZINHO)))
            continue
        com_valor = str(item.get("lastclock") or "0") != "0"  # sem: recém-criado, ou há mais de um dia sem coleta
        if chave.startswith(_OSPF_IF) and com_valor:
            ctx.tabelas.add((eu, "OSPF"))
        for prefixo, (protocolo, bom) in _PAR_NA_CHAVE.items():
            if chave.startswith(prefixo):
                sessoes[(protocolo, _na_chave(chave, prefixo))] = (
                    re.findall(r"\d+", valor)[-1:] == [bom] if com_valor else None)
    sessoes = dict.fromkeys(paradas - sairam) | sessoes
    ctx.sessoes |= {(eu, f"{protocolo} {ip}"): de_pe for (protocolo, ip), de_pe in sessoes.items()}
    ctx.tabelas |= {(eu, protocolo) for (protocolo, _), de_pe in sessoes.items() if de_pe is not None}
    sairam -= sessoes.keys()
    # RD-14: se o host ainda entrega a tabela OSPF, o vizinho que saiu dela caiu; se não, não se sabe.
    todas = sessoes | dict.fromkeys(sairam, False if (eu, "OSPF") in ctx.tabelas else None)
    for (protocolo, ip), de_pe in sorted(todas.items(), key=lambda par: (par[0][0], [int(n) for n in re.findall(r"\d+", par[0][1])], par[0])):
        # Vale a primeira via que conhece o IP: faixa privada se repete, e a tabela de um terceiro não apaga o par do OSPF.
        donos = next((ctx.ip_proprio[ip, via] for via in _VIAS_DO_IP if (ip, via) in ctx.ip_proprio), ctx.indice.ip.get(ip, set())) - {hid}
        meu, interface = _ponta_local(ctx, hid, ip, meus) if protocolo == "OSPF" else (None, None)
        visivel = interface if interface in ctx.interfaces.get(hid, {}) else _anunciada(interface or "")  # RD-26
        if protocolo == "OSPF":
            ctx.ospf.setdefault(hid, []).append({
                "ip": ip, **({"interface": visivel} if visivel else {}), "estado": {True: "vivo", False: "queda", None: "desconhecido"}[de_pe],
                "donos": [list(ctx.indice.visoes.get(dono, (dono,))) for dono in sorted(donos, key=ordem)]})
        if de_pe is not None and len(donos) == 1 and (protocolo, ip) not in sairam:
            yield Prova("roteamento", eu, eu, None, f"host:{next(iter(donos))}", None,
                        f"sessão {protocolo} " + (f"de {meu} " if meu else "") + (f"em {visivel} " if visivel else "") + f"com {ip} {SESSAO[de_pe]}",
                        camada="virtual", transporte=("tcp",) if protocolo == "BGP" else ("vpn",) if tecnologia(interface) else (),
                        queda=not de_pe, local=f"{protocolo} {ip}", interface=interface)


def rede(ctx, todas, rejeitados=frozenset()):
    """RD-14: quem está em uma rede ligada direto à interface de um roteador. Vale para quem não se anuncia, como o rádio.
    Quem tem vizinhos na rede: na /30 e na /31, em que só cabem dois, qualquer um que a declare; na /29, quem roteia (tem IP
    em outra rede também); na maior, que pode ser a gerência inteira, só o gateway: quem roteia e tem o primeiro ou o último
    IP. Dois assim em um enlace, de /29 para baixo, são vizinhos entre si. Com um só, os vizinhos são os outros IPs da rede: o
    único entra sempre; se são vários, só quem não tem ligação com outro. Se o vizinho está em um ponto desenhado no mapa, a
    rede chega ao ponto. `todas` são as provas que vão para o mapa, com a memória e as decisões; `rejeitados`, os pares que
    uma pessoa rejeitou (RD-28), que não contam como ligação."""
    ligados, pontos = {}, {}  # nó → vizinhos; host → pontos desenhados em que ele está
    for p in todas:
        # O enlace de rádio não conta: ele não diz em que equipamento a antena está ligada por cabo. Nem a VLAN com vários.
        if p.transporte != ("radio",) and not p.compartilhada and frozenset((p.a, p.b)) not in rejeitados:
            ligados.setdefault(p.a, set()).add(p.b)
            ligados.setdefault(p.b, set()).add(p.a)
        if p.fonte == "mapa" and p.b.startswith("segmento:"):
            pontos.setdefault(p.a[5:], set()).add(p.b)
    # Em dois pontos (o enlace entre duas torres), não se sabe a qual a rede chega.
    no_desenho = {hid: next(iter(nele)) for hid, nele in pontos.items() if len(nele) == 1}
    cadastro = {}  # rede → [(host, IP, o IP é só dele?)], os IPs que nenhum equipamento declara como dele
    for ip, hosts in ctx.indice.ip.items():
        for prefixo in range(31, 23, -1):  # a rede mais justa que contém o IP
            try:
                rede = ipaddress.ip_network(f"{ip}/{prefixo}", strict=False)
            except ValueError:  # nome DNS no lugar do IP
                break
            if rede in ctx.redes:
                if ip not in ctx.redes[rede]:
                    cadastro.setdefault(rede, []).extend((x, ip, len(hosts) == 1) for x in hosts)
                break
    for rede, donos in sorted(ctx.redes.items()):
        # ponytail: IP repetido em dois equipamentos (faixa reaproveitada, VRRP), enlace com três roteadores e rede com dois
        # gateways ficam de fora. No enlace com dois roteadores e outros hosts, não se sabe em qual dos dois está cada um.
        if any(len({hid for hid, _ in d}) > 1 for d in donos.values()):
            continue
        tem = {hid: (ip, nome) for ip in sorted(donos, reverse=True) for hid, nome in donos[ip]}
        centro = sorted(hid for hid in tem if rede.prefixlen > 29 or hid in ctx.roteiam)
        if rede.prefixlen < 29:
            nas_pontas = {hid for ip in {str(rede[1]), str(rede[-2])} & donos.keys() for hid, _ in donos[ip]}
            centro = [hid for hid in centro if hid in nas_pontas]
        vizinhos = [v for v in cadastro.get(rede, ()) if v[0] not in tem]
        vizinhos += [(x, ip, True) for x, (ip, _) in tem.items() if x not in centro]
        if len(centro) == 2 and rede.prefixlen >= 29:
            pares = [(a, b, tem[b][0]) for a, b in (centro, centro[::-1])]
        elif len(centro) == 1:
            unico, eu = len({x for x, _, _ in vizinhos}) == 1, {f"host:{centro[0]}"}
            pares = [(*centro, x, ip) for x, ip, so_dele in sorted(vizinhos)
                     if so_dele and (unico or x in no_desenho or not ligados.get(f"host:{x}", eu) - eu)]
        else:
            continue
        porta = {h: None if _BRIDGE.match(nome or "") else nome for h, (_, nome) in tem.items()}
        for a, b, ip in pares:
            nome, ponto = tem[a][1], no_desenho.get(b) if len(centro) == 1 else None
            # No ponto desenhado a prova é do host que está na rede: quem não o enxerga não a lê (RF-08), nem o IP dele.
            yield Prova("rede", f"host:{b if ponto else a}", f"host:{a}", porta[a], ponto or f"host:{b}", None if ponto else porta.get(b),
                        (f"{nome}: " if nome else "") + f"{ip} na rede {rede}", camada="virtual")


def _mapa(ctx, mapas):
    desenhos = []  # (hosts, nome do mapa) de cada imagem ligada a vários hosts
    for mapa in sorted(mapas, key=lambda m: ordem(m["sysmapid"])):
        if "DESATIVADO" in (mapa.get("name") or "").upper():
            continue
        host_de = {s["selementid"]: ctx.indice.principal(s["elements"][0].get("hostid")) for s in mapa.get("selements") or []
                   if str(s.get("elementtype")) == "0" and s.get("elements")}
        por_imagem = {s["selementid"]: set() for s in mapa.get("selements") or [] if str(s.get("elementtype")) == "4"}
        for link in mapa.get("links") or []:
            for imagem, outro in ((link["selementid1"], link["selementid2"]), (link["selementid2"], link["selementid1"])):
                if imagem in por_imagem and host_de.get(outro) in ctx.hosts:
                    por_imagem[imagem].add(host_de[outro])
        desenhos += [(hosts, mapa.get("name") or "")
                     for _, hosts in sorted(por_imagem.items(), key=lambda par: ordem(par[0])) if len(hosts) > 1]
        for link in sorted(mapa.get("links") or [], key=lambda ligacao: ordem(ligacao["linkid"])):
            a, b = host_de.get(link["selementid1"]), host_de.get(link["selementid2"])
            if a == b or a not in ctx.hosts or b not in ctx.hosts:
                continue
            # RD-07: o rótulo é dica de porta. Com seta, traz as duas pontas; sem seta, vale para a ponta onde casar.
            rotulo = (link.get("label") or "").strip()
            rotulo_a, rotulo_b = interfaces.lados_do_rotulo(rotulo)
            porta_a = interfaces.porta_do_rotulo(rotulo_a, ctx.interfaces.get(a, {}))
            porta_b = interfaces.porta_do_rotulo(rotulo_a if rotulo_b is None else rotulo_b, ctx.interfaces.get(b, {}))
            if rotulo_b is None and porta_a and porta_b:
                porta_a = porta_b = None  # casa nas duas pontas: não dá para saber de qual lado é
            texto = 'mapa do Zabbix "' + (mapa.get("name") or "") + '"'
            # RD-26: do rótulo só entra o lado que virou porta; o outro lado é texto livre e fica de fora.
            viraram = [lado for lado, virou in ((rotulo_a, porta_a), (rotulo_b or rotulo_a, porta_b)) if virou]
            if viraram:
                texto += ', rótulo "' + " -> ".join(dict.fromkeys(viraram)) + '"'
            yield Prova("mapa", f"host:{a}", f"host:{a}", porta_a, f"host:{b}", porta_b, texto)
    # RD-18: a imagem ligada a vários hosts é o switch sem gerência da torre. O nome do mapa fica só na prova, que o filtro
    # de permissão troca por frase fixa: o mapa tem permissão própria no Zabbix (RF-08).
    # O mesmo ponto em dois mapas é o desenho contido no outro. Só ter hosts em comum não basta: rádios de um enlace aparecem
    # no desenho das duas torres (medido: 7 repetições contidas, e a única sobreposição parcial eram duas torres).
    pontos, donos = [], []  # [(hosts, segmento)], do maior desenho para o menor
    for hosts, do_mapa in sorted(desenhos, key=lambda d: -len(d[0])):
        segmento = next((s for juntos, s in pontos if hosts <= juntos), None)
        if not segmento:
            donos.append(min(hosts, key=ordem))
            n = donos.count(donos[-1])
            segmento = f"segmento:{donos[-1]}:{DESENHO}" + (f" {n}" if n > 1 else "")
            pontos.append((hosts, segmento))
        for hid in sorted(hosts, key=ordem):
            yield Prova("mapa", f"host:{hid}", f"host:{hid}", None, segmento, None,
                        f'mapa do Zabbix "{do_mapa}": ligado ao mesmo ponto do desenho')


_DE_CLIENTE = {"PAINEL", "OMNI", "OMINI", "SETORIAL"}  # antena de muitos assinantes: não é ponta de enlace


def _par_ptp(ctx):
    for visao in sorted(ctx.hosts, key=ordem):
        hid = ctx.indice.principal(visao)
        for nome in sorted({ctx.hosts[visao].get("host") or "", ctx.hosts[visao].get("name") or ""}):
            n = nucleo(nome)
            if not n.startswith("PTP-"):
                continue
            partes, pares = n[4:].split("-"), set()
            for i in range(1, len(partes)):  # X e Y podem ter hífen: tenta cada corte
                pares |= ctx.indice.nucleo.get("PTP-" + "-".join(partes[i:] + partes[:i]), set()) - {hid}
            par = next(iter(pares)) if len(pares) == 1 else None
            if par and ordem(hid) < ordem(par):
                outro = ctx.hosts[par]
                yield Prova("par_ptp", f"host:{hid}", f"host:{hid}", None, f"host:{par}", None,
                            f"nomes espelhados: {nome} e {outro.get('name') or outro.get('host')}")
                break


def _par_ap_st(ctx, medidas):
    """RD-14: as duas pontas de um enlace de rádio pelo cadastro: AP e ST no nome, IPs de gerência seguidos e palavra em
    comum. `medidas` são as provas de rádio: antena que já lista outra estação não entra em par por nome."""
    por_ip, palavras = {}, {}
    for hid, h in ctx.hosts.items():
        partes = set(nucleo(h.get("name") or h.get("host") or "").split("-"))
        papel = partes & {"AP", "ST"}
        if len(papel) != 1 or partes & _DE_CLIENTE:
            continue
        hid = ctx.indice.principal(hid)
        # Vale pelo começo, porque o cadastro abrevia: `CHAR` e `CHARLIE` são o mesmo lugar.
        palavras.setdefault(hid, {}).update({p[:4]: p for p in sorted(partes - {"TORRE"}) if len(p) >= 4 and not p.isdigit()})
        for i in h.get("interfaces") or []:
            if re.fullmatch(r"\d+(?:\.\d+){3}", i.get("ip") or ""):
                a, b, c, d = map(int, i["ip"].split("."))
                por_ip.setdefault((a, b, c, d), set()).add((hid, *papel))
    melhor = {}  # host → (nota, hosts com essa nota); nota = palavras em comum, quantas inteiras, e o AP antes da ST
    for ip, aqui in por_ip.items():
        for x, papel in aqui:
            for y, outro in por_ip.get((*ip[:3], ip[3] + 1), ()):
                comuns = palavras[x].keys() & palavras[y].keys()
                if papel != outro and comuns:
                    nota = (len(comuns), sum(palavras[x][p] == palavras[y][p] for p in comuns), papel == "AP")
                    for eu, par in ((x, y), (y, x)):
                        if nota > melhor.get(eu, ((),))[0]:
                            melhor[eu] = (nota, {par})
                        elif nota == melhor[eu][0]:
                            melhor[eu][1].add(par)
    vistos = {}  # host → com quem ele tem rádio medido
    for p in medidas:
        vistos.setdefault(p.a[5:], set()).add(p.b[5:])
        vistos.setdefault(p.b[5:], set()).add(p.a[5:])
    for x in sorted(melhor, key=ordem):
        y = next(iter(melhor[x][1])) if len(melhor[x][1]) == 1 else None
        if (y and ordem(x) < ordem(y) and melhor[y][1] == {x}
                and all(vistos.get(eu, {par}) >= {par} for eu, par in ((x, y), (y, x)))):
            yield Prova("par_ptp", f"host:{x}", f"host:{x}", None, f"host:{y}", None,
                        "par AP e ST: IPs seguidos e " + ", ".join(sorted(
                            a if a == palavras[y][p] else f"{a}/{palavras[y][p]}" for p, a in palavras[x].items() if p in palavras[y]))
                        + " nos dois nomes",
                        transporte=("radio",))


def extrair(ctx, leitura, lembradas=()) -> tuple[list, list, dict]:
    """RF-01: leitura → (provas de todas as fontes presentes, casos ambíguos para o investigador, anúncios).
    Os anúncios são as portas que hoje anunciam algum vizinho, seja ele host ou não (o que não é host não vira
    prova, RD-26): {(nó, fonte, número da porta): nome da porta ou None}. Quem usa é a memória (RD-20). As
    `lembradas` só dizem em que portas já se mediu vizinho (RD-02); quem as devolve ao funil é a junção."""
    provas, pendentes, anuncios, medidas = [], [], {}, {}
    hosts = sorted(ctx.hosts, key=ordem)
    for hid in hosts:  # as medidas de todos antes da primeira descrição: a citação mútua olha as duas pontas
        itens = ctx.itens.get(hid, [])
        medidas[hid] = [*_lldp(ctx, hid, itens, pendentes, anuncios), *_cdp(ctx, hid, itens, pendentes, anuncios),
                        *_ssh(ctx, hid, itens, pendentes, anuncios)]
    todas = [*(p for p in lembradas if p.fonte in MEMORAVEIS), *(p for lista in medidas.values() for p in lista)]
    com_varios = vlans_com_varios(todas)
    for p in todas:
        for no, porta in ((p.a, p.porta_a), (p.b, p.porta_b)):
            if porta and no.startswith("host:") and not (p.camada == "virtual" and onde(p) in com_varios):
                ctx.medidas.setdefault(no[5:], set()).add(porta)
    for hid in hosts:
        itens = ctx.itens.get(hid, [])
        provas += medidas[hid]
        provas += _radio(ctx, hid, itens)
        provas += _descricao(ctx, hid, pendentes)
        provas += _tag(ctx, hid, pendentes)
        provas += _roteamento(ctx, hid, itens)
    provas += _mapa(ctx, leitura.mapas)
    provas += _par_ptp(ctx)
    provas += list(_par_ap_st(ctx, [p for p in (*provas, *lembradas) if p.fonte == "radio"]))
    return provas, pendentes, anuncios
