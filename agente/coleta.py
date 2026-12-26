# SPDX-License-Identifier: AGPL-3.0-or-later
"""Escada de coleta (feature 004): os leitores da saída SSH e o degrau de cada host sem vizinhança medida.
O agente não abre SSH: lê o texto que o Zabbix coletou (D-01). Esse texto é dado, nunca instrução (RD-27), e
daqui não sai para log nem para a resposta (RD-26). Só funções puras."""
import re
from typing import NamedTuple

# A chave chega com as macros sem expandir (`ssh.run[tv.ssh.vizinhos,,{$TV.SSH.PORTA},…]`): vale o começo.
CHAVE_VIZINHOS = "ssh.run[tv.ssh.vizinhos,"
CHAVE_VLANS = "ssh.run[tv.ssh.vlans,"
TEMPLATE_SNMP, TEMPLATE_SSH = "TV Vizinhança por SNMP", "TV Vizinhança por SSH"
# Quem tem o próprio: nenhum pedido pode sair da MIB do equipamento, porque passar do fim dela derruba o item em SNMPv1.
_SNMP_DE = {"mikrotik": "TV Vizinhança por SNMP MikroTik", "datacom": "TV Vizinhança por SNMP Datacom"}
TAG_SEM_MIB = "tv:sem-lldp-snmp"  # tag sem valor: é assim que a pessoa diz que a MIB LLDP não será liberada
# Host com ligação provada por uma destas fontes sai da escada (as exceções estão em `_degrau`). São as mesmas de
# `provas.MEMORAVEIS`.
MEDIDAS = ("lldp", "cdp", "ssh", "radio")
LIMITE_TEXT = 65535  # o Zabbix corta nesse tamanho o valor de um item TEXT, como os de SSH e os de walk

# D-04: fabricante pelo nome do template vinculado. A ordem decide quando o host tem template de dois.
_FABRICANTES = (("mikrotik", re.compile(r"mikrotik|routeros", re.I)), ("huawei", re.compile(r"huawei", re.I)),
                ("datacom", re.compile(r"datacom|dmos", re.I)),
                ("ubiquiti", re.compile(r"ubiquiti|ubnt|airmax|airos|unifi", re.I)))
_DE_LONGE = re.compile(r"\bmtr\b", re.I)  # mede o caminho até o host, e não o host
# Rádio airOS: o agente SNMP dele não publica LLDP. O resto da Ubiquiti segue a escada normal.
_AIROS = re.compile(r"\bair(?:os|max|fiber)?\b", re.I)
_COM_SSH = ("huawei", "mikrotik", "datacom")  # os que o template `TV Vizinhança por SSH` atende (RF-03)
_ITENS_SNMP = ("tv.lldp.rem.walk", "lldpRem", "cdpCache")  # itens que trazem a tabela de vizinhos por SNMP

_NUMERADA = re.compile(r"\s*\d+\s")
_PAR = re.compile(r"\s([a-z][a-z0-9-]*)=")
_COLUNAS_VRP = {"porta": r"Local\s+Int", "nome": r"Neighbor\s+Dev", "remota": r"Neighbor\s+Int", "expira": r"Exptime"}
# RD-07: `GE0/0/9` e `XGE0/0/2` vêm abreviadas; `10GE`, `100GE` e `Eth-Trunk` já são o nome completo.
_ABREVIADA = re.compile(r"^(X?GE)(?=\d)")
_POR_EXTENSO = {"GE": "GigabitEthernet", "XGE": "XGigabitEthernet"}
_ID_VLAN = re.compile(r"[0-9]{1,4}")  # 1 a 4094; `str.isdigit` aceita `²`, e `int` não lê número de 5.000 dígitos
# Medido em 2026-12-23: o `display lldp neighbor brief` corta o valor que não cabe na coluna e põe isto no fim.
# Sobram 21 caracteres do nome do vizinho e 22 da porta remota.
CORTE = "..."
# Quantos caracteres a parte visível precisa ter para casar por prefixo (`provas.Indice`, RD-02 e RD-05). Com menos
# que isso o valor não foi cortado pela tabela medida: é nome que termina em reticências, ou formato que ninguém
# mediu, e aí não se adivinha. Fica abaixo dos 21 medidos porque a outra linha do VRP (cabeçalho trocado, a
# conferir) tem colunas de outra largura. Com 16 a parte visível já passou do prefixo numérico e do tipo
# (`10.4.250-SWT-` tem 13) e entrou no nome do lugar, que é o que separa um host do outro.
VISIVEL_MIN = 16


class Vizinho(NamedTuple):
    porta: str  # porta local, pelo nome completo
    remota: str | None  # como o vizinho anuncia; a RD-05 é de quem usa
    nome: str | None  # identidade anunciada
    mac: str | None
    # O equipamento cortou o valor (`CORTE`): o campo traz só o começo dele, sem as reticências. Quem usa decide.
    nome_cortado: bool = False
    remota_cortada: bool = False
    por_ponte: bool = False  # MikroTik, visto só por CDP ou MNDP: diz de quem é o MAC, não quem é vizinho (RD-14)


class Vlan(NamedTuple):
    id: int | None
    nome: str
    mae: str | None  # RD-11, regra 1


def _linhas(texto: str) -> list:
    """As linhas de uma saída SSH. Quebra só em `\\n` (o `\\r` de `\\r\\n` sobra na ponta e cai como espaço):
    `str.splitlines` também corta em U+2028, U+0085, FF e VT, que cabem dentro de um nome anunciado, e o vizinho
    escolheria a porta em que aparece (RD-27). A última linha de um texto que bateu no limite do Zabbix pode estar
    pela metade, e nome cortado casa com outro host (RD-02): fica de fora, como em `provas.ler_walk`."""
    linhas = texto.split("\n")
    if len(texto) >= LIMITE_TEXT:
        del linhas[-1:]
    return linhas


def _terse(texto: str, ultima: bool = False):
    """`print terse` do RouterOS → um dicionário por linha numerada (`0 R chave=valor …`). O valor pode ter espaço
    e não vem entre aspas: termina onde começa o próximo ` chave=`, ou no fim da linha. A ordem das chaves é
    livre. Chave repetida só pode vir de dentro de um texto livre, e o que vale é a do equipamento (RD-27): nos
    vizinhos a primeira, porque `interface` sai antes do que o vizinho anuncia; nas VLANs a última (`ultima`),
    porque lá o texto livre é o `comment`, que sai antes de tudo."""
    for linha in _linhas(texto):
        m = _NUMERADA.match(linha)
        if m:
            achados = list(_PAR.finditer(linha, m.end() - 1))
            pares = [(a.group(1), linha[a.end():b.start() if b else len(linha)].strip())
                     for a, b in zip(achados, [*achados[1:], None])]
            yield dict(pares if ultima else reversed(pares))


def _vrp(texto: str, conhecidas=()) -> list | None:
    """`display lldp neighbor brief` do Huawei → vizinhos, ou None se o cabeçalho não aparece. A ordem das colunas
    muda com a linha do produto: lê pelo cabeçalho; o que vem antes dele, como o eco do comando com o prompt
    (`<nome>display …`), não é vizinho. As colunas são separadas por espaços, não por posição. Linha sem
    exatamente quatro campos (em branco, de traços) não é vizinho. Nome ou porta remota que não coube na coluna
    chega cortado, com `CORTE` no fim: sai só a parte visível, marcada como cortada. Com a porta local cortada não
    se sabe de que porta a linha fala: ela fica de fora. A porta abreviada só vai por extenso se o host não
    tiver, entre as `conhecidas`, uma porta com o nome curto: `GE1/0/1` também é nome (RD-07)."""
    colunas, vizinhos = None, []
    for linha in _linhas(texto):
        if colunas is None:
            lugares = {campo: re.search(padrao, linha, re.I) for campo, padrao in _COLUNAS_VRP.items()}
            if all(lugares.values()):
                colunas = sorted(lugares, key=lambda campo: lugares[campo].start())
            continue
        campos = linha.split()
        v = dict(zip(colunas, campos)) if len(campos) == len(colunas) else {}
        if v.get("expira", "").isdigit() and not v["porta"].endswith(CORTE):
            porta, nome, remota = v["porta"], v["nome"], v["remota"]
            if porta not in conhecidas:
                porta = _ABREVIADA.sub(lambda m: _POR_EXTENSO[m.group(1)], porta)
            vizinhos.append(Vizinho(porta, remota.removesuffix(CORTE), nome.removesuffix(CORTE), None,
                                    nome.endswith(CORTE), remota.endswith(CORTE)))
    return None if colunas is None else vizinhos


def ler_vizinhos(texto: str, conhecidas=()) -> list | None:
    """RF-04: saída do item de vizinhos → vizinhos, na ordem em que vieram. A saída não diz o fabricante: cada
    leitor reconhece o próprio formato. None quando nenhum reconhece (RF-05); lista vazia quando o formato é
    conhecido e não há vizinho. No MikroTik a porta de bridge vem como `sfp-sfpplus1,bridge1`: vale o primeiro. RouterOS que
    não diz `discovered-by` (o 6) vale como LLDP.
    `conhecidas` são as interfaces que o Zabbix conhece no host, para o nome abreviado do Huawei."""
    mikrotik = [Vizinho(par["interface"].split(",")[0], par.get("interface-name") or None,
                        par.get("identity") or None, par.get("mac-address") or None,
                        por_ponte="lldp" not in par.get("discovered-by", "lldp"))
                for par in _terse(texto) if par.get("interface")]
    return mikrotik or _vrp(texto, conhecidas)


def ler_vlans(texto: str) -> list:
    """RF-06: `/interface vlan print terse` do MikroTik → VLANs. O id é o `vlan-id`, nunca o número do nome; a
    marca (`R`, `X`, `D`) não muda nada: VLAN desativada continua tendo mãe. Id que não é número de VLAN fica nulo:
    a saída é dado (RD-27), e um valor estragado em um host não pode derrubar o ciclo de todos."""
    return [Vlan(int(par["vlan-id"]) if _ID_VLAN.fullmatch(par["vlan-id"]) else None, par["name"],
                 par.get("interface") or None)
            for par in _terse(texto, ultima=True) if par.get("name") and "vlan-id" in par]


def templates(host) -> list:
    """RD-34: os nomes de template que dizem o que o host é, em ordem. Os da Topologia Viva não contam: o do MikroTik vinculado por
    engano em um Datacom esconderia o engano. Nem o de MTR, que só mede o host de longe e cita o fabricante de quem mede."""
    nomes = sorted(t.get("name") or "" for t in host.get("parentTemplates") or [])
    return [nome for nome in nomes if not nome.startswith("TV Vizinhan") and not _DE_LONGE.search(nome)]


def fabricante(host) -> str:
    """D-04. O `sysDescr` não está na leitura; quando estiver, entra aqui."""
    nomes = " ".join(templates(host))
    return next((marca for marca, padrao in _FABRICANTES if padrao.search(nomes)), "outro")


def _traz_vizinho(item) -> bool:
    """O item LLDP ou CDP trouxe alguma linha de tabela? No walk vale a linha lida, não o texto cru: aviso do SNMP
    (`No Such Object…`) e valor vazio (`= ""`) são o mesmo "não sei" do texto em branco (RD-19). A tabela de vizinhos do
    RouterOS, que vem no mesmo item, não conta: ela não diz quem é vizinho (RD-14)."""
    from . import provas  # aqui dentro: `provas` importa este módulo, pelos leitores SSH

    valor = item.get("lastvalue") or ""
    if item["key_"] == "tv.lldp.rem.walk":
        return any(lido and oid.startswith(tuple(provas._REM)) for oid, lido in provas.ler_walk(valor))
    return bool(valor.strip())


def contar_vazias(leitura, antes=None) -> dict:
    """RD-19: {hostid: (`lastclock` da última coleta LLDP vazia, quantas seguidas)}, a partir da contagem anterior.
    Só conta coleta nova: a mesma coleta lida em dois ciclos do agente tem o mesmo `lastclock`. No Zabbix 8.0 a coleta
    vazia não tem hora (`zabbix._walk_vazio`): conta outra quando passa uma hora, o intervalo do template, com o SNMP do
    host respondendo. Item que trouxe vizinho, sumiu ou deixou de ser suportado sai da conta. Quem guarda a contagem
    entre um ciclo e outro, e entre um reinício e outro, é o `servidor.Ciclo`, no SQLite (`banco.vazias`)."""
    antes, agora = antes or {}, {}
    for item in leitura.itens:
        if item["key_"] == "tv.lldp.rem.walk" and str(item.get("state") or "0") == "0" and not _traz_vizinho(item):
            relogio, sem_hora = str(item.get("lastclock") or "0"), "desmentido" in item
            ultimo, vezes = antes.get(item["hostid"], ("0", 0))
            nova = int(relogio) - int(ultimo) >= 3600 if sem_hora else relogio != ultimo
            if relogio != "0" or (sem_hora and vezes):
                agora[item["hostid"]] = (relogio if nova else ultimo, vezes + nova)
    return agora


def _com_snmp(host) -> bool:
    return any((str(i.get("type")), str(i.get("available"))) == ("2", "1") for i in host.get("interfaces") or [])


def _degrau(host, marca: str, medido: bool, radio: bool, declarado: bool, cego: bool, ssh: str | None,
            tabela: bool | None, vezes: int, com_ia: bool = False, portas: bool = False, na_rede: bool = False,
            ligado: bool = False):
    """(degrau, motivo) de um host, ou None se ele não entra na escada. `medido`: o host tem ligação provada por
    LLDP, CDP ou SSH, vista de qualquer ponta ou lembrada (RD-20); `radio`: tem ligação por `sinal[...]`;
    `declarado`: ele já diz o vizinho por tag; `cego`: o proxy dele está fora. `ssh` é a saída do item de vizinhos
    e `tabela` diz se o item LLDP ou CDP trouxe vizinho; None nos dois quer dizer que o host não tem o item.
    `com_ia`: há investigador para tentar ler a saída que nenhum leitor entende (RF-05). `portas`: o host entregou as
    portas locais do LLDP, então a MIB está visível e tabela vazia quer dizer que ninguém anuncia. `na_rede`: a
    tabela de IPs de um roteador ou a VLAN em que ele aparece (RD-18) diz onde o host está. `ligado`: o host tem alguma ligação além da de gerência, que é o que
    se espera de um rádio airOS: nele não há o que medir. Com o template já
    vinculado e a coleta ainda sem nada, o degrau é `aguardar_coleta`: `aplicar_snmp` e `ssh` mandam vincular, e a
    tela escreve uma frase só por degrau."""
    saida = (ssh or "").strip()
    # RD-19: o item LLDP do próprio host vazio em duas coletas seguidas é "não sei". A ligação que a outra ponta
    # mede, ou que a memória ainda guarda, não conserta a coleta dele: o host continua na escada. O rádio ligado
    # por sinal fica de fora de qualquer jeito: a ligação dele é medida por outro caminho.
    nao_sei = vezes >= 2 and not (saida or tabela or portas)
    resolvido = radio or (medido and not nao_sei)
    if cego and not resolvido:
        return "cego", "O proxy que mede este host está fora: resolva o proxy antes de tudo."
    if saida and ler_vizinhos(saida) is None:  # RF-05; vale também para quem já tem vizinhança medida
        # A leitura da IA é proposta, não medição (RD-14): o host só sai deste degrau com um leitor para o formato.
        return "formato_desconhecido", ("O SSH coletou e o agente não reconhece o formato da saída: " + (
            "o investigador de IA tenta ler e propõe as ligações na mesa. Para virar prova medida, " if com_ia else "")
            + "confira o comando da macro ou informe o formato.")
    if resolvido:
        return None
    if marca == "ubiquiti" and any(_AIROS.search(t.get("name") or "") for t in host.get("parentTemplates") or []):
        return None if ligado else ("roteador", (
            "O rádio não publica vizinhança por SNMP: quem diz onde ele está é o equipamento da torre."))

    def declarar(motivo: str):
        """`tag` é o último degrau: acaba quando o vizinho já é conhecido, medido de fora ou declarado pelo host."""
        if medido or declarado or na_rede:
            return None
        return "tag", motivo + ": declare o vizinho com a tag nt:uplink=<host>:<porta>."

    if saida or tabela:  # RD-19 ao contrário: a tabela veio, só não tem nela um host do Zabbix
        return declarar("A coleta de vizinhança funciona e não mostra vizinho direto que seja host do Zabbix")
    sem_mib = any(tag.get("tag") == TAG_SEM_MIB for tag in host.get("tags") or [])
    com_snmp = _com_snmp(host)
    if marca in _COM_SSH and (sem_mib or not com_snmp):
        if ssh is not None:
            return "aguardar_coleta", ("O template SSH já está vinculado e ainda não trouxe saída: confira as "
                                       "macros e o erro do item.")
        return "ssh", (f"A tag {TAG_SEM_MIB} diz que a MIB LLDP não será liberada." if sem_mib
                       else "Fabricante com coleta por SSH, e o SNMP não está disponível.")
    if sem_mib:
        return declarar(f"A tag {TAG_SEM_MIB} está no host e o fabricante não tem coleta por SSH")
    if tabela is not None and vezes >= 2 and portas:
        return "outra_ponta", ("O equipamento entrega as portas com LLDP e não ouve vizinho em nenhuma: falta o LLDP "
                               "ligado na outra ponta do enlace ou nas outras portas deste host, ou há no meio um switch "
                               "de terceiro, que não repassa LLDP.")
    if tabela is not None and vezes >= 2:
        return "liberar_mib", ("O item LLDP veio vazio em duas coletas seguidas: o LLDP está desligado no equipamento "
                               "ou a MIB LLDP está fora da visão SNMP.")
    if tabela is not None:
        return "aguardar_coleta", ("O template já está vinculado e o item LLDP ainda não trouxe vizinho: aguarde a "
                                   "segunda coleta, ou veja se o item está como não suportado.")
    if com_snmp:
        return "aplicar_snmp", "O host responde por SNMP e não tem item LLDP."
    return declarar("Só ping ou web, sem fabricante com coleta por SSH")


def resposta(resultado, leitura, vazias=None, com_ia: bool = False) -> dict:
    """`GET /api/v1/coleta` (http-agente.md): o degrau de cada host sem vizinhança medida (RF-01) e de cada host
    cuja própria coleta não responde (RD-19, RF-05), em ordem de hostid. `vazias` é a contagem de `contar_vazias`;
    sem ela nenhum host chega a `liberar_mib`. `com_ia` diz se há investigador ligado: só muda a frase do degrau
    `formato_desconhecido`. Da rede só sai o nome do host: o motivo é frase fixa (RD-26). De um equipamento cadastrado em
    várias visões (RD-02) aparece uma, porque uma coleta basta: a que já tem o item; senão, a de proxy no ar e com SNMP."""
    from . import provas  # aqui dentro: `provas` importa este módulo, pelos leitores SSH

    # `cego` é o host de proxy fora (RD-22: `state` 1 é offline). `icmpping` parado com o proxy no ar também deixa
    # o nó cego no mapa, mas não é o proxy que resolve: esse host fica no degrau que é o dele.
    fora = {f"proxy:{p['proxyid']}" for p in leitura.proxies if str(p.get("state")) == "1"}
    # Nós com ligação medida, de qualquer ponta: por LLDP, CDP ou SSH, e por rádio. E os que declaram por tag.
    medidos, radios, declarados, na_rede, ligados = set(), set(), set(), set(), set()
    for ligacao in resultado.ligacoes:
        for p in ligacao["provas"]:
            if p["fonte"] in MEDIDAS:
                (radios if p["fonte"] == "radio" else medidos).update((ligacao["a"], ligacao["b"]))
            elif p["fonte"] == "tag":
                declarados.add(p["de"])
            elif p["fonte"] == "rede":
                na_rede.update((ligacao["a"], ligacao["b"], p["de"]))  # `de`: quem está na rede por trás de um ponto desenhado
            if p["fonte"] != "gerencia":
                ligados.update((ligacao["a"], ligacao["b"]))
    ssh, tabela = {}, {}  # hostid → saída do item de vizinhos; hostid → algum item LLDP ou CDP trouxe vizinho?
    portas = {i["hostid"] for i in leitura.itens if i["key_"] in ("tv.lldp.loc.walk", "nt.lldp.locports")
              and any(oid.startswith(provas._LOC) and lido for oid, lido in provas.ler_walk(i.get("lastvalue") or ""))}
    # Em ordem de itemid: de dois itens de vizinhos no mesmo host vale o primeiro, o mesmo que o funil lê
    # (`provas._ssh`), venha a leitura na ordem que vier.
    for item in sorted(leitura.itens, key=lambda i: provas.ordem(i["itemid"])):
        chave, hid = item["key_"], item["hostid"]
        if chave.startswith(CHAVE_VIZINHOS):
            ssh.setdefault(hid, item.get("lastvalue") or "")
        elif chave.startswith(_ITENS_SNMP):
            tabela[hid] = tabela.get(hid, False) or _traz_vizinho(item)
    degraus, visoes, hosts = [], provas.visoes(leitura), {h["hostid"]: h for h in leitura.hosts}
    for hid in sorted(hosts, key=provas.ordem):
        host, marca, grupo = hosts[hid], fabricante(hosts[hid]), visoes.get(hid, (hid,))
        if hid != min(grupo, key=lambda h: (h not in ssh and h not in tabela, provas.no_gerencia(hosts[h]) in fora, not _com_snmp(hosts[h]))):
            continue
        no = f"host:{grupo[0]}"  # as ligações são da principal
        achado = _degrau(host, marca, no in medidos, no in radios, no in declarados,
                         provas.no_gerencia(host) in fora, ssh.get(hid), tabela.get(hid),
                         (vazias or {}).get(hid, ("", 0))[1], com_ia, hid in portas, no in na_rede, no in ligados)
        if achado:
            degraus.append({"host": hid, "nome": host.get("name") or host.get("host") or hid, "fabricante": marca,
                            "degrau": achado[0], "motivo": achado[1],
                            "template": {"aplicar_snmp": _SNMP_DE.get(marca, TEMPLATE_SNMP), "ssh": TEMPLATE_SSH}.get(achado[0])})
    return {"degraus": degraus}
