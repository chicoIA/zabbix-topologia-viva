# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cada fonte da RD-14 vira lista de provas. Identidade (RD-01 a RD-03) e alvo de descrição (RD-16).
Só funções puras."""
import hashlib
import re
import unicodedata
from dataclasses import dataclass

from . import coleta, interfaces

# RD-14: base de cada fonte. A da `ia` é o teto (RD-15).
BASE = {"manual": 100, "tag": 95, "lldp": 90, "cdp": 90, "ssh": 90, "radio": 85, "roteamento": 85,
        "mapa": 75, "par_ptp": 70, "descricao": 65, "ia": 60, "gerencia": 10}
MEMORAVEIS = ("lldp", "cdp", "ssh", "radio")  # RD-20

_PREFIXO = re.compile(r"^\d+(?:[.-]\d+)*-")
_GENERICOS = {"ROUTEROS", "MIKROTIK", "UBUNTU"}
_MAC = re.compile(r"^(?:[0-9A-Fa-f]{2}[:. -]?){5}[0-9A-Fa-f]{2}$")
_LINHA_WALK = re.compile(r"^\.?([\d.]+)\s*=\s*(?:([A-Za-z][A-Za-z0-9-]*):\s?)?(.*)$")
_LIMITE_TEXT = coleta.LIMITE_TEXT  # o Zabbix corta nesse tamanho o valor de um item TEXT, como os de walk
_SEPARADORES = re.compile(r"[-_\s]+")
_IFINDEX = re.compile(r"\[(?:ifOperStatus\.)?(\d+)\]$")
_LAG_NO_FIM = re.compile(r"(?:^|[-_\s])((?:lag-?|eth-trunk|ae|bond)\d+)$", re.I)
_VL = re.compile(r"VL(?:AN)?(\d+)", re.I)
_PAPEIS = {"PTP", "OSPF", "IN", "OUT", "LINK", "TRANSP", "BACKUP"}
_CIR = re.compile(r"CIR\d+", re.I)
_TUNEL = re.compile(r"^(gre|ipip|eoip|l2tp|pptp|sstp|ovpn|wg|wireguard|tun|vti|ipsec|ppp)", re.I)

# LLDP-MIB: lldpRemTable (.5 chassi, .7 porta, .8 descrição da porta, .9 nome)
# e lldpLocPortTable (.3 id, .4 descrição).
_REM = "1.0.8802.1.1.2.1.4.1.1."
_LOC = "1.0.8802.1.1.2.1.3.7.1."
_COLUNAS_REM = {"5": "chassi", "7": "porta", "8": "porta_desc", "9": "nome"}
_ITENS_REM = {"lldpRemChassisId": "chassi", "lldpRemPortId": "porta", "lldpRemPortDesc": "porta_desc",
              "lldpRemSysName": "nome"}
# Roteamento: chave do item → (prefixo do OID, valor que vale, rótulo). BGP 6 = established, OSPF 8 = full.
_ROTEAMENTO = {"nt.bgp.peer.state": ("1.3.6.1.2.1.15.3.1.2.", "6", "BGP"),
               "nt.ospf.nbr.state": ("1.3.6.1.2.1.14.10.1.6.", "8", "OSPF")}
_HW_BGP = "hwBgpPeerState.ipv4["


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
    # memória reconhece a mesma porta quando o nome muda (RD-20).
    local: str | None = None
    peso: int = 0  # só na `ia`: a confiança da proposta, até o teto da fonte (RD-15); 0 = a base da fonte

    @property
    def chave(self) -> str:
        return "|".join((self.fonte, self.de, self.a, self.porta_a or "", self.b, self.porta_b or ""))


def ordem(ident: str):
    """Ids do Zabbix chegam como texto; assim '9' vem antes de '10'."""
    return len(ident), ident


def nucleo(nome: str) -> str:
    """RD-01: sem o prefixo numérico, em maiúsculas, sem acento, separadores unificados em `-`."""
    sem_prefixo = _PREFIXO.sub("", nome.strip())
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", sem_prefixo) if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]+", "-", sem_acento.upper()).strip("-")


class Cortado(str):
    """Nome que o equipamento mostrou cortado, com `coleta.CORTE` no fim: só o começo dele é conhecido. Quem marca
    é o extrator SSH, pelo campo do leitor. Texto de outra fonte que termina em `...` continua sendo nome inteiro."""


class Indice:
    """D-01: nomes, núcleos, sufixos e IPs dos hosts, montados uma vez por ciclo."""

    def __init__(self, hosts):
        self.exato, self.nucleo, self.sufixo, self.ip = {}, {}, {}, {}
        self._ordenados = {}  # (tabela, chave, quem fica de fora) → candidatos em ordem
        for h in hosts:
            hid = h["hostid"]
            for nome in {h.get("host") or "", h.get("name") or ""} - {""}:
                self.exato.setdefault(nome, set()).add(hid)
                partes = nucleo(nome).split("-")
                self.nucleo.setdefault("-".join(partes), set()).add(hid)
                for i in range(1, len(partes)):  # sufixo só em limite de `-`
                    self.sufixo.setdefault("-".join(partes[i:]), set()).add(hid)
            for interface in h.get("interfaces") or []:
                if interface.get("ip"):
                    self.ip.setdefault(interface["ip"], set()).add(hid)

    def casar(self, texto: str, proprio: str | None = None) -> tuple[str | None, tuple]:
        """RD-02 e RD-03: (hostid, ()) se casou com um só; (None, candidatos) se ambíguo; (None, ()) se nada."""
        if isinstance(texto, Cortado):
            return self._cortado(texto[:-len(coleta.CORTE)], proprio)
        texto = texto.strip()
        n = nucleo(texto)
        if not texto or n in _GENERICOS or _MAC.match(texto):
            return None, ()
        # Alvo com menos de 4 letras só casa por nome exato ou IP.
        por_nome = n if sum(c.isalpha() for c in n) >= 4 else None
        tabelas = ((self.exato, texto), (self.nucleo, por_nome), (self.ip, texto), (self.sufixo, por_nome))
        for numero, (tabela, chave) in enumerate(tabelas):
            achados = tabela.get(chave)
            if not achados:
                continue
            # Um sufixo comum a centenas de hosts é perguntado milhares de vezes: ordena uma vez e reaproveita.
            guardado = (numero, chave, proprio if proprio in achados else None)
            if guardado not in self._ordenados:
                self._ordenados[guardado] = tuple(sorted(achados - {proprio}, key=ordem))
            candidatos = self._ordenados[guardado]
            if len(candidatos) == 1:
                return candidatos[0], ()
            if candidatos:
                return None, candidatos
        return None, ()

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


def itens_por_host(itens) -> dict:
    por_host = {}
    for item in sorted(itens, key=lambda i: ordem(i["itemid"])):
        por_host.setdefault(item["hostid"], []).append(item)
    return por_host


class Contexto:
    """O que todas as fontes consultam, montado uma vez por ciclo."""

    def __init__(self, leitura):
        self.hosts = {h["hostid"]: h for h in leitura.hosts}
        self.indice = Indice(leitura.hosts)
        self.itens = {hid: itens for hid, itens in itens_por_host(leitura.itens).items() if hid in self.hosts}
        self.interfaces = {hid: {i.nome: i for i in interfaces.do_host(itens)} for hid, itens in self.itens.items()}
        self.indices = {}  # hostid → {ifIndex: nome}, quando a chave do item de status traz o índice
        for hid, itens in self.itens.items():
            for item in itens:
                m = _IFINDEX.search(item["key_"])
                par = m and interfaces.interface_do_item(item.get("name", ""), item["key_"])
                if par:
                    self.indices.setdefault(hid, {})[m.group(1)] = par[0]
        self._parecidas = {}  # hostid → {nome sem separadores, em minúsculas: nome real}

    def porta_parecida(self, hid: str, nome: str) -> str | None:
        """RD-16: `lag1` = `lag-1`. Devolve o nome real da interface do host, se houver."""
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
    `No Such Instance`) e a última de um texto que bateu no limite do Zabbix."""
    linhas = texto.splitlines()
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
        yield oid, valor.strip('"')


def alvo_da_descricao(descricao: str) -> tuple[str, tuple, str | None]:
    """RD-16: descrição → (alvo, VLANs citadas, nome de LAG do fim). O alvo casa por RD-02."""
    texto, lag = descricao.strip(), None
    m = _LAG_NO_FIM.search(texto)
    if m:
        lag, texto = m.group(1), texto[:m.start()]
    vlans, resto = [], []
    for parte in re.split(r"[-_\s]+", texto):
        vl = _VL.fullmatch(parte)
        if vl:
            vlans.append(int(vl.group(1)))
        elif parte:
            resto.append(parte)
    while resto:
        if resto[0].upper() in _PAPEIS or _CIR.fullmatch(resto[0]):
            del resto[0]
        elif resto[0].upper() == "CIR" and len(resto) > 1 and resto[1].isdigit():
            del resto[:2]
        else:
            break
    return "-".join(resto), tuple(vlans), lag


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


def _casar(ctx, hid, fonte, porta, texto, pendentes) -> str | None:
    alvo, candidatos = ctx.indice.casar(texto, hid)
    if candidatos:  # RD-02: ambíguo não casa; fica para o investigador (o texto já se refere a hosts, RD-26)
        # A tupla é a do índice, a mesma para todos os casos iguais: uma cópia por caso, com um sufixo comum a
        # centenas de hosts citado milhares de vezes, são dezenas de milhões de itens na memória.
        pendentes.append({"tipo": "ambiguo", "host": hid, "porta": porta, "fonte": fonte, "texto": texto.strip(),
                          "candidatos": candidatos})
    return alvo


def _tabelas_lldp(itens) -> tuple[dict, dict]:
    """RF-02: walk (`tv.lldp.*`) e itens do template herdado (`lldpRem*` + `nt.lldp.locports`) viram a mesma tabela.
    vizinhos: {(porta local, índice): {campo: valor}}; locais: {porta local: {"3": id, "4": descrição}}."""
    vizinhos, locais, texto = {}, {}, interfaces.decodificar_hex  # RD-04: o nome pode chegar em hexadecimal
    for item in itens:
        chave, valor = item["key_"], item.get("lastvalue") or ""
        if chave == "tv.lldp.rem.walk":
            for oid, v in ler_walk(valor):
                coluna, *indice = oid[len(_REM):].split(".") if oid.startswith(_REM) else [""]
                if coluna in _COLUNAS_REM and len(indice) >= 2:
                    vizinhos.setdefault((indice[-2], indice[-1]), {})[_COLUNAS_REM[coluna]] = texto(v)
        elif chave in ("tv.lldp.loc.walk", "nt.lldp.locports"):
            for oid, v in ler_walk(valor):
                coluna, _, porta = oid[len(_LOC):].partition(".") if oid.startswith(_LOC) else ("", "", "")
                if coluna in ("3", "4"):
                    locais.setdefault(porta.split(".")[0], {})[coluna] = texto(v)
        else:
            nome, _, indice = chave.partition("[")
            partes = indice.rstrip("]").split(".")
            if nome in _ITENS_REM and len(partes) >= 2:
                vizinhos.setdefault((partes[-2], partes[-1]), {})[_ITENS_REM[nome]] = texto(valor.strip())
    return vizinhos, locais


def _anunciada(texto: str) -> str | None:
    """RD-26: nome de porta que veio da rede e que o Zabbix não conhece só passa com forma de nome de interface."""
    return texto if not _MAC.match(texto) and interfaces.parece_porta(texto) else None


def _porta_local(ctx, hid, numero, local) -> str | None:
    """RD-14: o número é a porta local; o nome vem da tabela local, ou do ifName. A descrição local (coluna 4) é
    texto livre: só vale se for nome de interface do host. Id que é só um número não é nome: vale o ifName."""
    conhecidas = ctx.interfaces.get(hid, {})
    ident, descricao = (interfaces.limpar_porta_remota(local.get(coluna) or "") for coluna in ("3", "4"))
    return (next((c for c in (ident, descricao) if c in conhecidas), None)
            or (None if ident.isdigit() else _anunciada(ident))
            or ctx.indices.get(hid, {}).get(numero))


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
        alvo = _casar(ctx, hid, fonte, porta, nome, pendentes)
        if alvo:  # o mesmo vizinho anunciado duas vezes é um vizinho só; fica a primeira porta remota conhecida
            identidades.add(alvo)
            remota = _porta_remota(ctx, alvo, v.get("porta") or "", v.get("porta_desc") or "")
            if alvo not in reconhecidos or (remota and not reconhecidos[alvo][0]):
                reconhecidos[alvo] = (remota, nome)
            continue
        eu_mesmo, candidatos = ctx.indice.casar(nome)
        if eu_mesmo == hid:  # RD-02: quem se vê na própria porta (laço, ponte) não é vizinho de si mesmo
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
    anuncios[(eu, fonte, numero)] = porta
    origem, porta_origem, rotulo = eu, porta, porta or f"porta {numero}"
    # RD-18: vários vizinhos na mesma porta são um segmento, não vários cabos. Interface VLAN não: ela vê o
    # que passa pela porta-mãe, e cada vizinho segue como prova da VLAN, que a junção aninha ou separa (RD-13).
    if len(identidades) > 1 and not e_vlan:
        # ponytail: um segmento por porta que o vê. Se dois hosts do mesmo trecho coletam LLDP, saem dois
        # segmentos; fundi-los (união dos que se enxergam) fica para quando a rede real mostrar o caso.
        origem, porta_origem = f"segmento:{hid}:{porta or numero}", None
        yield Prova(fonte, eu, eu, porta or numero, origem, None,
                    f"{rotulo}: {len(identidades)} vizinhos {sigla} na mesma porta",
                    nao_monitorados=len(fora), local=numero)
    for alvo in sorted(reconhecidos, key=ordem):
        remota, nome = reconhecidos[alvo]
        yield Prova(fonte, eu, origem, porta_origem, f"host:{alvo}", remota,
                    f'{rotulo}: vizinho {sigla} "{nome}"' + (f" na porta {remota}" if remota else ""), local=numero)


def _lldp(ctx, hid, itens, pendentes, anuncios):
    vizinhos, locais = _tabelas_lldp(itens)
    por_porta = {}
    for (numero, indice), v in vizinhos.items():
        if any(v.values()):  # RD-19: linha vazia é "não sei", não é vizinho
            por_porta.setdefault(numero, []).append((indice, v))
    for numero in sorted(por_porta, key=ordem):
        porta = _porta_local(ctx, hid, numero, locais.get(numero, {}))
        vistos = sorted(por_porta[numero], key=lambda par: ordem(par[0]))
        yield from _da_porta(ctx, hid, "lldp", numero, porta, ctx.e_vlan(hid, porta), vistos, pendentes, anuncios)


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
        alvo = _casar(ctx, hid, "cdp", porta, nome, pendentes)
        if alvo:
            remota = _porta_remota(ctx, alvo, vistos[indice].get("cdpCacheDevicePort", ""), "")
            texto = f'{porta or "porta desconhecida"}: vizinho CDP "{nome}"' + (f" na porta {remota}" if remota else "")
            yield Prova("cdp", eu, eu, porta, f"host:{alvo}", remota, texto, local=ifindex)


def _radio(ctx, hid, itens):
    eu = f"host:{hid}"
    for item in itens:
        nome = item.get("name", "")
        if item["key_"].startswith("sinal[") and nome.endswith(" (Sinal)"):
            estacao = interfaces.decodificar_hex(nome[:-len(" (Sinal)")])
            alvo, _ = ctx.indice.casar(estacao, hid)  # RD-26: estação que não casa não vai a lugar nenhum
            if alvo:
                yield Prova("radio", eu, eu, None, f"host:{alvo}", None, f'estação de rádio "{estacao}" com sinal',
                            transporte=("radio",))


def _descricao(ctx, hid, pendentes):
    eu = f"host:{hid}"
    for nome in sorted(ctx.interfaces.get(hid, {})):
        interface = ctx.interfaces[hid][nome]
        texto, vlans, lag = alvo_da_descricao(interface.descricao)
        alvo = texto and _casar(ctx, hid, "descricao", nome, texto, pendentes)
        if alvo:
            tunel = bool(_TUNEL.match(nome))
            yield Prova("descricao", eu, eu, nome, f"host:{alvo}", lag and ctx.porta_parecida(alvo, lag),
                        f'{nome}: descrição "{interface.descricao}"', camada="virtual" if tunel else "fisica",
                        transporte=("vpn",) if tunel else (), vlans=vlans)


def _tag(ctx, hid, pendentes):
    eu = f"host:{hid}"
    for tag in ctx.hosts[hid].get("tags") or []:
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


def _roteamento(ctx, hid, itens):
    sessoes = {}  # (protocolo, ip do par) → está de pé?
    for item in itens:
        chave, valor = item["key_"], item.get("lastvalue") or ""
        if chave in _ROTEAMENTO:
            prefixo, bom, protocolo = _ROTEAMENTO[chave]
            for oid, v in ler_walk(valor):
                if oid.startswith(prefixo):  # o IP do par são os quatro primeiros números do índice
                    ip = ".".join(oid[len(prefixo):].split(".")[:4])
                    sessoes[(protocolo, ip)] = re.findall(r"\d+", v)[-1:] == [bom]
        elif chave.startswith(_HW_BGP):
            sessoes[("BGP", chave[len(_HW_BGP):].rstrip("]").strip('"'))] = re.findall(r"\d+", valor)[-1:] == ["6"]
    eu = f"host:{hid}"
    for (protocolo, ip), de_pe in sorted(sessoes.items()):
        donos = ctx.indice.ip.get(ip, set()) - {hid}
        if len(donos) == 1:
            yield Prova("roteamento", eu, eu, None, f"host:{next(iter(donos))}", None,
                        f"sessão {protocolo} com {ip} " + ("de pé" if de_pe else "fora do ar"),
                        camada="virtual", queda=not de_pe)


def _mapa(ctx, mapas):
    for mapa in sorted(mapas, key=lambda m: ordem(m["sysmapid"])):
        if "DESATIVADO" in (mapa.get("name") or "").upper():
            continue
        host_de = {s["selementid"]: s["elements"][0].get("hostid") for s in mapa.get("selements") or []
                   if str(s.get("elementtype")) == "0" and s.get("elements")}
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


def _par_ptp(ctx):
    for hid in sorted(ctx.hosts, key=ordem):
        for nome in sorted({ctx.hosts[hid].get("host") or "", ctx.hosts[hid].get("name") or ""}):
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


def extrair(ctx, leitura) -> tuple[list, list, dict]:
    """RF-01: leitura → (provas de todas as fontes presentes, casos ambíguos para o investigador, anúncios).
    Os anúncios são as portas que hoje anunciam algum vizinho, seja ele host ou não (o que não é host não vira
    prova, RD-26): {(nó, fonte, número da porta): nome da porta ou None}. Quem usa é a memória (RD-20)."""
    provas, pendentes, anuncios = [], [], {}
    for hid in sorted(ctx.hosts, key=ordem):
        itens = ctx.itens.get(hid, [])
        provas += _lldp(ctx, hid, itens, pendentes, anuncios)
        provas += _cdp(ctx, hid, itens, pendentes, anuncios)
        provas += _ssh(ctx, hid, itens, pendentes, anuncios)
        provas += _radio(ctx, hid, itens)
        provas += _descricao(ctx, hid, pendentes)
        provas += _tag(ctx, hid, pendentes)
        provas += _roteamento(ctx, hid, itens)
    provas += _mapa(ctx, leitura.mapas)
    provas += _par_ptp(ctx)
    return provas, pendentes, anuncios
