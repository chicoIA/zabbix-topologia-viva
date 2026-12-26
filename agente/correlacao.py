# SPDX-License-Identifier: AGPL-3.0-or-later
"""Provas → ligações: junção e confiança (RD-15), conflito (RD-17), LAG (RD-08), VLAN aninhada (RD-11 a RD-13),
memória (RD-20), decisões (RD-28), órfão zero (RD-21), identificador (RD-29) e mapas (RD-30). No fim do arquivo,
as respostas do contrato. Só funções puras: o SQLite fica em quem chama."""
import hashlib
import re
from collections import Counter, deque
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from . import coleta, interfaces, papel, provas, tipos
from .interfaces import SEM_PORTA
from .provas import BASE, Prova, onde, ordem

# RD-15: contam como uma prova, sem o +10. A `ia` também: duas propostas, uma de cada ponta, não passam do teto.
UM_LADO = ("par_ptp", "mapa", "gerencia", "ia")
MAX_MAPA = 60  # D-04
TAG_DO_MAPA = "tv:mapa"  # RD-30: tag do HOST, posta na aba Tags do cadastro dele, com o nome do mapa no valor
MAX_NOME_DA_TAG = 64  # nome de mapa mais longo do que isso, na tag, é ignorado
# Feature 014: as tags que já dizem outra coisa ao agente, e por isso não servem para escolher os hosts de um mapa criado.
COM_FUNCAO = (TAG_DO_MAPA, coleta.TAG_SEM_MIB, "nt:uplink", "nt:parent")
_FORCA = {"fisica": 0, "virtual": 1, "internet": 2}
# RD-11, regra 3: Q-BRIDGE em `nt.vlan.walk`. Máscara estática e atual por VLAN, porta da ponte → ifIndex,
# ifIndex → nome.
_QBRIDGE = {"1.3.6.1.2.1.17.7.1.4.3.1.2.": "estatica", "1.3.6.1.2.1.17.7.1.4.2.1.4.": "atual",
            "1.3.6.1.2.1.17.1.4.1.2.": "ponte", "1.3.6.1.2.1.31.1.1.1.1.": "nome"}
# ponytail: bridge pelo nome (`bridge1`, `br-lan`). Bridge de nome livre passa por porta, como antes; a saída de
# `/interface bridge print terse` diria quais são, se a rede real mostrar o caso.
_BRIDGE = re.compile(r"bridge|br(?![a-z])", re.I)


@dataclass(frozen=True)
class Estrutura:
    """O que o ciclo de estrutura produz. O estado entra depois, em `estado.calcular`."""
    nos: tuple  # nós do contrato, ainda sem `estado`; só as portas com ligação ou VLAN
    ligacoes: tuple  # ligações do contrato, ainda sem `estado` nem `epicentro`
    cobertura: dict
    mapas: tuple  # ainda sem `estado`
    tags: tuple  # feature 014: as linhas de `GET /api/v1/tags`
    comunidades: tuple  # D-04: grupos de hostids fora dos mapas; não são mapas, só candidatos a recorte (RD-30)
    pendentes: tuple  # casos ambíguos, para o investigador (feature 005)
    sessoes_caidas: frozenset  # ids das ligações com sessão de roteamento fora do ar e nada que as mostre de pé (RD-14)
    memoraveis: tuple  # provas a guardar com `visto_em` (RD-20)
    esquecer: tuple  # chaves das lembranças que a rede de hoje desmentiu
    definicoes: dict  # RD-36: {id do nó ou da ligação: a definição de uma pessoa que vale para ele}
    # O que as regras fizeram, para conferir proposta da `ia` (feature 005).
    regras: "Regras | None" = field(default=None, compare=False, repr=False)


class _Item(NamedTuple):
    """Uma prova já orientada pelo par (a < b)."""
    porta_a: str | None
    porta_b: str | None
    de_a: bool  # a prova fala a partir da ponta `a`?
    apartada: bool  # túnel ou VLAN de passagem: não empresta a porta a prova física
    p: Prova
    sessao: str | None = None  # a porta em que está a interface da sessão de roteamento, se a leitura a diz (RD-14)
    do_par: bool = False  # sessão de um par com vários cabos: não se sabe por qual ela passa, e ela não soma confiança em nenhum


class Regras(NamedTuple):
    """O que as regras fizeram, sem a `ia`. É contra isto que cada proposta é conferida, no funil e no validador
    do investigador (`conferir`): regra antes de IA."""
    ctx: object
    ninho: dict
    lag_de: dict
    segmentos: frozenset
    vizinhos: dict  # (nó, porta) → vizinhos físicos
    cabos: dict  # (a, b) → cabos das regras do par
    alvos: dict  # (nó, porta) → hosts a que as regras ligaram a porta, na camada física (RD-17)
    rejeitados: frozenset  # pares que uma pessoa rejeitou (RD-28)


def estruturar(leitura, lembradas=(), decisoes=(), propostas=(), mapas_guardados=()) -> Estrutura:
    """Leitura + lembranças + decisões + propostas do investigador (provas `ia`, feature 005) → nós, ligações,
    cobertura e mapas, tudo ordenado. `mapas_guardados` são os mapas que uma pessoa criou na página (`manual`,
    RD-30) e os recortes da IA que ela aceitou na mesa (`ia`; feature 006, RF-05): entram no fim da lista de mapas,
    só com os hosts que ainda existem."""
    ctx = provas.Contexto(leitura)
    # RD-02: o que foi guardado com o hostid de outra visão, ou da principal de outro dia, fala do equipamento de hoje.
    lembradas = [_na_principal(ctx, p) for p in lembradas]
    decisoes = [_decisao_na_principal(ctx, d) for d in decisoes]
    atuais, pendentes, anuncios = provas.extrair(ctx, leitura, lembradas)
    todas, memoraveis, esquecer = _com_memoria(ctx, atuais, lembradas, anuncios)
    # A `aceita` nasce na mesa e, desde a feature 009, de correção feita na conversa: o texto vale para as duas.
    todas += [Prova("manual", d["a"], d["a"], d["porta_a"], d["b"], d["porta_b"], f"aceita por uma pessoa (usuário {d['autor']})",
                    camada=d["camada"])
              for d in decisoes if d["veredito"] == "aceita" and _existe(ctx, d["a"]) and _existe(ctx, d["b"])]
    rejeitadas = [d for d in decisoes if d["veredito"] == "rejeitada"]
    todas += provas.cabo_da_sessao(ctx, todas, pendentes, anuncios, {
        frozenset((d["a"], d["b"])) for d in rejeitadas if d["camada"] == "virtual" and "roteamento" in d["fontes"]})
    todas += provas.rede(ctx, todas, {frozenset((d["a"], d["b"])) for d in rejeitadas})
    ninho = _ninhos(ctx, todas)
    # As propostas entram depois das regras e não mexem no que elas fizeram: `_conferir` diz onde cada uma cabe.
    ligacoes, caidas, regras = _ligar(ctx, todas, ninho, rejeitadas,
                                      [p for p in propostas if p.fonte == "ia"])

    # RD-21, órfão zero: depois de memória, VLAN e decisões, quem ficou sem vizinhança ganha a gerência.
    com_ligacao = {no[5:] for ligacao in ligacoes for no in (ligacao["a"], ligacao["b"]) if no.startswith("host:")}
    orfaos = sorted(ctx.hosts.keys() - com_ligacao, key=ordem)
    for hid in orfaos:
        p = provas.gerencia(ctx.hosts[hid])
        ligacoes.append(_montar(p.a, p.b, None, None, [_Item(None, None, True, False, p)], False))
    ligacoes.sort(key=lambda l: (l["a"], l["porta_a"] or "", l["b"], l["porta_b"] or "", l["camada"]))

    nao_monitorados = {}
    for p in todas:
        if p.nao_monitorados:
            nao_monitorados[p.b] = max(p.nao_monitorados, nao_monitorados.get(p.b, 0))
    tags = _tags(ctx)
    mapas, comunidades = _mapas(ctx, leitura, ligacoes, orfaos, mapas_guardados, tags)
    nos = _nos(ctx, leitura, ligacoes, ninho, nao_monitorados)
    definicoes = tipos.etiquetar(nos, ligacoes, decisoes)  # RD-36: por último, por cima do que o agente inferiu
    return Estrutura(
        nos=nos,
        ligacoes=tuple(ligacoes),
        cobertura={"hosts": len(ctx.hosts), "com_vizinhanca": len(ctx.hosts) - len(orfaos), "so_gerencia": len(orfaos)},
        mapas=mapas,
        tags=tags,
        comunidades=comunidades,
        pendentes=tuple(sorted(pendentes, key=lambda c: (ordem(c["host"]), c["porta"] or "", c["fonte"], c["texto"]))),
        sessoes_caidas=frozenset(caidas),
        memoraveis=tuple(memoraveis),
        esquecer=tuple(esquecer),
        definicoes=definicoes,
        regras=regras,
    )


def _no_da_principal(ctx, no: str) -> str:
    """`host:<hostid>` e `segmento:<hostid>:<porta>` com o hostid da visão principal (RD-02)."""
    tipo, _, resto = no.partition(":")
    hid, dois_pontos, porta = resto.partition(":")
    return f"{tipo}:{ctx.indice.principal(hid)}{dois_pontos}{porta}" if tipo in ("host", "segmento") else no


def _na_principal(ctx, p: Prova) -> Prova:
    return replace(p, de=_no_da_principal(ctx, p.de), a=_no_da_principal(ctx, p.a), b=_no_da_principal(ctx, p.b))


def _decisao_na_principal(ctx, d: dict) -> dict:
    a, b = _no_da_principal(ctx, d["a"]), _no_da_principal(ctx, d["b"])
    if a <= b:
        return {**d, "a": a, "b": b}
    return {**d, "a": b, "b": a, "porta_a": d["porta_b"], "porta_b": d["porta_a"]}  # RD-29: pontas em ordem de texto


def _existe(ctx, no: str) -> bool:
    if no.startswith(("host:", "segmento:")):
        return no.split(":", 2)[1] in ctx.hosts
    return True


def _porta_que_anuncia(p: Prova) -> str | None:
    return p.a.split(":", 2)[2] if p.a.startswith("segmento:") else p.porta_a


def _com_o_nome_de_hoje(p: Prova, nome: str) -> Prova:
    """A porta que anunciou, com o nome que ela tem hoje: na ponta do host e no id do segmento dela."""
    def segmento(no: str) -> str:
        return f"segmento:{p.de[5:]}:{nome}" if no.startswith("segmento:") else no

    return replace(p, a=segmento(p.a), porta_a=nome if p.a == p.de else p.porta_a, b=segmento(p.b))


def _com_memoria(ctx, atuais, lembradas, anuncios) -> tuple[list, list, list]:
    """RD-20: a prova lembrada volta ao funil, antes da junção, com a mesma base. Porta que hoje anuncia outro
    vizinho descarta a lembrança antiga, seja o vizinho novo host ou não, e venha o anúncio pela fonte que vier;
    em segmento e em VLAN com vários não, porque lá vários vizinhos na mesma porta são o normal. A porta é reconhecida pelo número
    (`Prova.local`), e não só pelo texto daquele dia: a lembrança da mesma porta com outro nome passa a usar o
    nome de hoje, e some se o anúncio de hoje já a cobre."""
    de_hoje = {p.chave for p in atuais}
    # RD-14: sessão de roteamento fora do ar só prova ligação (em queda) se já esteve de pé.
    ja_de_pe = {p.chave: p for p in lembradas if p.fonte == "roteamento"}
    todas = [p for p in atuais if not p.queda or p.chave in ja_de_pe]
    # Também está fora do ar a que saiu da leitura (o Zabbix desliga na hora o item do par que sumiu), se o host ainda
    # entrega a tabela do protocolo. A que tem item sem leitura não se sabe (RD-19): fica como estava.
    for chave, p in ja_de_pe.items():
        if p.local and chave not in de_hoje and _existe(ctx, p.b):
            estado = ctx.sessoes.get((p.de, p.local), False)
            saiu = (p.de, p.local) not in ctx.sessoes and (p.de, p.local.split()[0]) in ctx.tabelas
            if saiu or estado is None:
                todas.append(replace(p, queda=saiu, texto=p.texto.removesuffix(provas.SESSAO[True]) + provas.SESSAO[estado]))
    antigas, esquecer = [], []  # (chave no banco, lembrança com o nome de hoje); chaves a apagar
    hoje = {onde(p): p.camada for p in atuais if p.fonte in provas.MEMORAVEIS}
    for p in lembradas:
        if p.fonte in provas.MEMORAVEIS and p.chave not in de_hoje:
            if hoje.get(onde(p), p.camada) != p.camada:  # o número era de VLAN e hoje é de porta física, ou o contrário
                esquecer.append(p.chave)
                continue
            nome = anuncios.get(onde(p))
            antigas.append((p.chave, _com_o_nome_de_hoje(p, nome) if nome else p))
    com_varios = provas.vlans_com_varios((*atuais, *(p for _, p in antigas)))
    segmentos = {p.b for p in (*atuais, *(p for _, p in antigas)) if p.b.startswith("segmento:")}
    por_nome = {(no, nome) for (no, _, _), nome in anuncios.items() if nome}
    for chave, p in antigas:
        porta = _porta_que_anuncia(p)
        anuncia_hoje = onde(p) in anuncios or (p.de, porta) in por_nome
        outro_vizinho = anuncia_hoje and onde(p) not in com_varios and f"segmento:{p.de[5:]}:{porta}" not in segmentos
        if p.chave in de_hoje or outro_vizinho or not (_existe(ctx, p.a) and _existe(ctx, p.b)):
            esquecer.append(chave)
        else:
            todas.append(p)
    memoraveis = [p for p in atuais if p.fonte in provas.MEMORAVEIS or (p.fonte == "roteamento" and not p.queda)]
    # RD-18: quem hoje está sozinho na VLAN de vários ainda é um deles. Só nesta conta: no banco fica o que se viu.
    todas = [replace(p, compartilhada=True) if p.camada == "virtual" and onde(p) in com_varios else p for p in todas]
    return todas, memoraveis, esquecer


def _qbridge(itens) -> dict:
    """`nt.vlan.walk` → {id da VLAN: nomes das portas}. Na máscara, o bit mais alto do primeiro octeto é a porta 1
    da ponte; a máscara estática vence a atual."""
    tabela = {coluna: {} for coluna in _QBRIDGE.values()}
    for item in itens:
        if item["key_"] == "nt.vlan.walk":
            for oid, valor in provas.ler_walk(item.get("lastvalue") or ""):
                indice = oid.rpartition(".")[2]
                for prefixo, coluna in _QBRIDGE.items():
                    if oid.startswith(prefixo) and indice.isdigit():  # OID cortado no ponto não tem índice
                        tabela[coluna][indice] = valor
    saida = {}
    for vid, mascara in {**tabela["atual"], **{v: m for v, m in tabela["estatica"].items() if m.strip()}}.items():
        digitos = re.sub(r"[^0-9A-Fa-f]", "", mascara)
        octetos = bytes.fromhex(digitos[:len(digitos) // 2 * 2])
        da_ponte = [str(i * 8 + bit + 1) for i, octeto in enumerate(octetos) for bit in range(8)
                    if octeto & (0x80 >> bit)]
        saida[int(vid)] = [nome for nome in (tabela["nome"].get(tabela["ponte"].get(p, "")) for p in da_ponte) if nome]
    return saida


def _fisicas_por_vizinho(por_porta: dict, e_fisica, lag_de: dict) -> dict:
    """Nó vizinho → portas físicas do host que apontam para ele. LAG vence membro. Montado uma vez por host:
    com milhares de VLANs, varrer as portas a cada VLAN custa o quadrado delas."""
    saida = {}
    for porta, nos in por_porta.items():
        if e_fisica(porta):
            for no in nos:
                saida.setdefault(no, set()).add(lag_de.get(porta, porta))
    return saida


def _unica(fisicas: dict, alvos) -> str | None:
    """A única porta física que aponta para algum dos vizinhos da VLAN."""
    portas = set().union(*(fisicas.get(no, ()) for no in alvos))
    return next(iter(portas)) if len(portas) == 1 else None


def _ninhos(ctx, todas) -> dict:
    """RD-11: (hostid, interface VLAN) → (porta-mãe, 'medido' | 'inferido'). Quem fica de fora vai para `sem porta`
    (RD-12)."""
    vistos, citados = {}, {}  # hostid → {porta: nós vizinhos}, por anúncio (LLDP, CDP, SSH) e por descrição
    for p in todas:
        tabela = vistos if p.fonte in ("lldp", "cdp", "ssh") else citados if p.fonte == "descricao" else None
        if tabela is None or p.b.startswith("segmento:"):
            continue
        hid, porta = p.a.split(":", 2)[1:] if p.a.startswith("segmento:") else (p.a[5:], p.porta_a)
        if porta:
            tabela.setdefault(hid, {}).setdefault(porta, set()).add(p.b)
    ninho = {}
    for hid, do_host in ctx.interfaces.items():
        vlans = sorted((i for i in do_host.values() if i.vlan), key=lambda i: i.nome)
        if not vlans:
            continue
        lag_de = {membro: i.nome for i in do_host.values() if i.lag for membro in i.membros}
        qbridge = _qbridge(ctx.itens.get(hid, ()))
        saida = next((i.get("lastvalue") or "" for i in ctx.itens.get(hid, ())
                      if i["key_"].startswith(coleta.CHAVE_VLANS)), "")
        por_ssh = {v.nome: v.mae for v in coleta.ler_vlans(saida)}

        def e_fisica(porta, do_host=do_host):
            return not (do_host[porta].vlan if porta in do_host else interfaces.vlan(porta)[0])

        vistas = _fisicas_por_vizinho(vistos.get(hid, {}), e_fisica, lag_de)
        citadas = _fisicas_por_vizinho(citados.get(hid, {}), e_fisica, lag_de)
        for v in vlans:
            ssh = por_ssh.get(v.nome)  # 1. coleta SSH (`interface=...`)
            ponto = re.fullmatch(r"(.+?)(?:\.\d+)+", v.nome)  # 2. nome com ponto: ath0.928 → ath0; ether1.10.20 → ether1
            na_ponte = {lag_de.get(p, p) for p in qbridge.get(v.vlan_id, ())}  # 3. tabela Q-BRIDGE
            # RD-26: a mãe é texto do equipamento; só entra a que o Zabbix conhece ou a que tem forma de porta.
            # E tem de ser porta onde entra cabo: VLAN criada sobre bridge ou sobre outra VLAN não diz por qual
            # porta sai, e aninhada nelas viraria segunda ligação entre os mesmos hosts (RD-13). Valem as regras
            # seguintes.
            if (ssh and (ssh in do_host or interfaces.parece_porta(ssh)) and e_fisica(ssh)
                    and not _BRIDGE.match(ssh)):
                mae, modo = ssh, "medido"
            elif ponto:
                mae, modo = ponto.group(1), "medido"
            elif len(na_ponte) == 1:  # ponytail: VLAN que sai por várias portas não tem porta-mãe pela tabela
                mae, modo = next(iter(na_ponte)), "medido"
            elif mae := _unica(vistas, vistos.get(hid, {}).get(v.nome, ())):  # 4. o mesmo vizinho na porta e na VLAN
                modo = "medido"
            else:  # 5. a VLAN cita o nome de uma porta, ou tem o mesmo alvo de uma única porta
                mae = (ctx.porta_citada(hid, provas.texto_da_interface(v), e_fisica)
                       or _unica(citadas, citados.get(hid, {}).get(v.nome, ())))
                modo = "inferido"
            if mae:
                ninho[(hid, v.nome)] = (lag_de.get(mae, mae), modo)
    return ninho


def _reescrever(p: Prova, ctx, ninho, lag_de, segmentos) -> tuple[Prova, bool]:
    """Leva cada ponta para onde a ligação é desenhada: VLAN → porta-mãe (RD-13), membro → LAG (RD-08),
    porta de segmento → segmento (RD-18). Devolve também se a prova fala a partir de uma VLAN, mesmo a de nome que não
    pode aparecer (RD-26), que vem sem porta."""
    pontas, vlans, de_vlan = [], set(p.vlans), p.camada == "virtual" and p.fonte in provas.MEMORAVEIS
    for lado, (no, porta) in enumerate(((p.a, p.porta_a), (p.b, p.porta_b))):
        segmento = None
        if porta and no.startswith("host:"):
            hid = no[5:]
            conhecida = ctx.interfaces.get(hid, {}).get(porta)
            e_vlan, vid = (conhecida.vlan, conhecida.vlan_id) if conhecida else interfaces.vlan(porta)
            if e_vlan:
                if vid is not None and (lado == 0 or p.fonte != "rede"):  # na `rede`, cada ponta diz a própria VLAN
                    vlans.add(vid)
                porta = ninho.get((hid, porta), (None, ""))[0]
                de_vlan = de_vlan or lado == 0
            if porta:
                porta = lag_de.get((hid, porta), porta)
                segmento = f"segmento:{hid}:{porta}" if f"segmento:{hid}:{porta}" in segmentos else None
        pontas.append((no, porta, segmento))
    # Dois segmentos frente a frente não têm host em ponta nenhuma, e o filtro de permissão os descarta: se as duas pontas são
    # portas de segmento, só a de menor id vira segmento, fale quem falar.
    (a, _, seg_a), (b, _, seg_b) = pontas
    if seg_a and not b.startswith("segmento:") and not (seg_b and b < a):
        pontas[0] = (seg_a, None, None)
    elif seg_b and not a.startswith("segmento:"):
        pontas[1] = (seg_b, None, None)
    camada = "virtual" if de_vlan and p.camada == "fisica" else p.camada
    return replace(p, a=pontas[0][0], porta_a=pontas[0][1], b=pontas[1][0], porta_b=pontas[1][1],
                   vlans=tuple(sorted(vlans)), camada=camada), de_vlan


def _apartada(p: Prova, de_vlan: bool, vizinhos: dict) -> bool:
    """RD-13: prova virtual com porta fica em ligação própria, a não ser que seja VLAN aninhada que chega ao
    mesmo vizinho físico da porta-mãe (ou a uma porta-mãe de vizinho ainda desconhecido). A `rede` não abre ligação
    paralela: ela se junta ao que o par já tem (`_ligar`)."""
    if p.camada == "fisica" or p.fonte == "rede" or not (p.porta_a or p.porta_b):
        return False
    if not de_vlan:
        return True  # túnel, ou decisão humana em camada virtual
    fisicos = vizinhos.get((p.a, p.porta_a), ())
    return bool(fisicos) and p.b not in fisicos


def _por_porta(itens) -> dict:
    """RD-15: provas com alguma porta → cabos. Porta nula casa com qualquer porta do mesmo par."""
    cabos, meias = {}, []
    for item in itens:
        if item.porta_a and item.porta_b:
            cabos.setdefault((item.porta_a, item.porta_b), []).append(item)
        else:
            meias.append(item)
    completos, soltas = sorted(cabos), {}
    for item in meias:  # meia prova entra no cabo que tem a mesma porta, se for um só
        lado = 0 if item.porta_a else 1
        cabem = [chave for chave in completos if chave[lado] == item[lado]]
        (cabos[cabem[0]] if len(cabem) == 1 else soltas.setdefault((item.porta_a, item.porta_b), [])).append(item)
    de_a, de_b = sorted(c for c in soltas if c[0]), sorted(c for c in soltas if c[1])
    if len(de_a) == 1 and len(de_b) == 1:  # uma meia de cada lado: o mesmo cabo, visto das duas pontas
        soltas = {(de_a[0][0], de_b[0][1]): soltas[de_a[0]] + soltas[de_b[0]]}
    for chave, lista in soltas.items():
        cabos.setdefault(chave, []).extend(lista)
    return cabos


def _agrupar(itens) -> list:
    """RD-15: provas de um par → lista de [porta_a, porta_b, apartado?, itens], um por ligação."""
    # As provas virtuais da mesma porta andam juntas: se uma é de passagem, as outras também são.
    de_passagem = {(lado, item[lado]) for item in itens if item.apartada for lado in (0, 1) if item[lado]}
    itens = [item._replace(apartada=True) if item.p.camada != "fisica" and de_passagem & {(0, item.porta_a), (1, item.porta_b)}
             else item for item in itens]
    cabos = []
    for apartada in (False, True):
        com_porta = [i for i in itens if i.apartada == apartada and (i.porta_a or i.porta_b)]
        cabos += [[porta_a, porta_b, apartada, lista] for (porta_a, porta_b), lista in _por_porta(com_porta).items()]
    for virtual in (False, True):
        if virtual and cabos:
            itens = _sessoes_nos_cabos(cabos, itens)
        # Prova sem porta se junta ao cabo do par se houver exatamente um; com dois ou mais, vira ligação própria.
        # A física só olha os cabos que não são túnel nem VLAN de passagem.
        nulas = [i for i in itens if not (i.porta_a or i.porta_b) and (i.p.camada != "fisica") == virtual]
        cabem = [c for c in cabos if virtual or not c[2]]
        if nulas and len(cabem) == 1:
            cabem[0][3].extend(nulas)
            continue
        # A `rede` e a VLAN que não dizem de qual cabo falam não acrescentam nada a um par que já tem ligação.
        nulas = [i for i in nulas if not (virtual and i.p.fonte in ("rede", "lldp", "ssh")) or not cabos]
        if nulas:
            cabos.append([None, None, virtual, nulas])
    return cabos


def _sessoes_nos_cabos(cabos, itens) -> list:
    """RD-35: a sessão de roteamento é prova do cabo que o par já tem, e não ligação à parte. É o da interface dela, se a leitura a diz; o
    único; ou, entre vários, todos os físicos, sem somar confiança: não se sabe por qual ela passa. Devolve os itens que sobram."""
    fisicos = [c for c in cabos if any(i.p.camada == "fisica" for i in c[3])]
    sobram, soltas, achados = [], [], []
    for item in sorted(itens, key=lambda i: not i.p.interface):  # a que diz a interface vem antes: a outra ponta segue com ela
        if item.p.fonte != "roteamento":
            sobram.append(item)
            continue
        lado = 0 if item.de_a else 1
        dela = [c for c in cabos if item.sessao and c[lado] == item.sessao]
        if len(dela) == 1:
            achados += [c for c in dela if c not in achados]
        else:  # sem a porta, o cabo cabe se nada o desmente: VLAN de porta-mãe desconhecida não está em túnel
            cabem = [c for c in cabos if c[lado] is None or (not item.sessao and not provas._TUNEL.match(c[lado]))] if item.p.interface else (
                achados if len(achados) == 1 else cabos)
            dela = cabem if len(cabem) == 1 else fisicos
        for cabo in dela:
            cabo[3].append(item._replace(do_par=len(dela) > 1))
        if not dela:
            soltas.append(item)
    if soltas:
        cabos.append([None, None, True, soltas])
    return sobram


def _id(a, porta_a, b, porta_b, camada) -> str:
    """RD-29."""
    texto = "|".join((a, porta_a or "", b, porta_b or "", camada))
    return "lig:" + hashlib.sha256(texto.encode()).hexdigest()[:12]


def _confianca(itens, conflito: bool) -> int:
    """RD-15."""
    itens = [i for i in itens if not i.do_par] or itens
    lados, vlans = {}, {True: set(), False: set()}
    for item in itens:
        pontas = lados.setdefault(item.p.fonte, set())
        # Dois textos ambíguos: a citação das duas pontas na mesma VLAN já foi gasta para casar. E estar na mesma VLAN que outros
        # (RD-18) não confirma cabo nenhum.
        if item.p.mutua or item.p.compartilhada:
            continue
        pontas.add(item.de_a)
        if item.p.fonte != "ia":  # a `ia` não soma ponto nenhum, nem o da VLAN
            vlans[item.de_a].update(item.p.vlans)
    if "manual" in lados:
        return 100
    valor = max(item.p.peso or BASE[item.p.fonte] for item in itens)  # a `ia` traz o próprio peso, até 60
    if any(len(pontas) == 2 for fonte, pontas in lados.items() if fonte not in UM_LADO):
        valor += 10  # a mesma fonte vinda das duas pontas
    valor += 5 * max(0, len(lados.keys() - {"ia"}) - 1)  # fonte adicional diferente; a `ia` não soma
    if vlans[True] & vlans[False]:
        valor += 5  # as duas pontas citam a mesma VLAN
    if conflito:
        valor -= 20
    return max(1, min(99, valor))


def _montar(a, b, porta_a, porta_b, itens, conflito: bool, reforco=()) -> dict:
    """Um cabo → ligação do contrato, ainda sem estado. `reforco` são as propostas da `ia` que falam de um cabo
    das regras: entram só como texto de prova, sem mudar porta, camada, VLAN nem confiança."""
    camada = min((item.p.camada for item in itens), key=_FORCA.get)
    confianca = _confianca(itens, conflito)
    textos = sorted({(-BASE[i.p.fonte], i.p.fonte, i.p.de, i.p.texto) for i in (*itens, *reforco)})
    return {
        "id": _id(a, porta_a, b, porta_b, camada), "a": a, "b": b, "porta_a": porta_a, "porta_b": porta_b,
        "camada": camada,
        # A sessão que está em um túnel e virou prova do cabo do par não faz dele uma VPN.
        "transporte": sorted({t for i in itens for t in i.p.transporte if (t, camada) != ("vpn", "fisica")}),
        "vlans": sorted({v for i in itens for v in i.p.vlans}),
        "confianca": confianca,
        "veredito": "confirmada" if confianca >= 80 else "provavel" if confianca >= 50 else "presumida",
        "conflito": conflito,
        "provas": [{"fonte": fonte, "de": de, "texto": texto} for _, fonte, de, texto in textos],
    }


def _rejeitada(cabo: dict, rejeitadas) -> bool:
    """RD-28: par rejeitado (por id, ou por par + portas + camada) só volta com fonte nova de base ≥ 85."""
    fontes = {i.p.fonte for i in cabo["itens"] if not i.do_par}
    for d in rejeitadas:  # ponytail: varredura linear; indexar por par se as decisões passarem de centenas
        if tipos.mesma(d, cabo) and not any(BASE[fonte] >= 85 for fonte in fontes - set(d["fontes"])):
            return True
    return False


def _orientar(p: Prova, apartada: bool) -> tuple[tuple, _Item]:
    """RD-29: pontas em ordem de texto, levando a porta junto → (par, item)."""
    if p.a < p.b:
        return (p.a, p.b), _Item(p.porta_a, p.porta_b, True, apartada, p)
    return (p.b, p.a), _Item(p.porta_b, p.porta_a, False, apartada, p)


def _conferir(regras: Regras, p: Prova) -> tuple[str, tuple, _Item | None, dict | None]:
    """Regra antes de IA: onde uma prova `ia` entra sem mexer no que as regras fizeram → (motivo da recusa, par,
    item, cabo das regras que ela reforça). Sem motivo e sem cabo, a proposta forma ligação própria."""
    def disputado(cabo) -> bool:  # RD-17, só pelas regras
        return cabo["camada"] == "fisica" and any(
            len(regras.alvos.get(ponta, ())) > 1 for ponta in ((cabo["a"], cabo["porta_a"]), (cabo["b"], cabo["porta_b"])))

    ctx = regras.ctx
    p = _na_principal(ctx, p)  # RD-02: proposta sobre outra visão é sobre o equipamento
    if not (_existe(ctx, p.a) and _existe(ctx, p.b)):
        return "host que saiu do Zabbix", (), None, None
    for no, porta in ((p.a, p.porta_a), (p.b, p.porta_b)):  # porta que saiu do Zabbix não volta ao mapa por proposta
        if porta and porta not in ctx.interfaces.get(no[5:], {}) and (no, porta) not in regras.vizinhos:
            return "porta que o Zabbix não conhece", (), None, None
    r, de_vlan = _reescrever(p, ctx, regras.ninho, regras.lag_de, regras.segmentos)
    if r.a == r.b:
        return "as duas pontas dão no mesmo nó", (), None, None
    # RD-28: a base da `ia` é 60. Par que uma pessoa rejeitou não volta por proposta, com a porta ou a camada que for.
    if {frozenset((p.a, p.b)), frozenset((r.a, r.b))} & regras.rejeitados:
        return "uma pessoa já rejeitou a ligação entre esses hosts", (), None, None
    par, item = _orientar(r, _apartada(r, de_vlan, regras.vizinhos))
    com_porta = item.porta_a or item.porta_b
    # O mesmo critério da junção (RD-15), com uma diferença: a proposta não empresta porta a cabo das regras.
    cabem = [c for c in regras.cabos.get(par, ())
             if all(porta in (None, c[lado]) for porta, lado in ((item.porta_a, "porta_a"), (item.porta_b, "porta_b")))
             and (c["apartado"] == item.apartada if com_porta else r.camada != "fisica" or not c["apartado"])]
    if cabem:
        # A proposta fala de um cabo que as regras já fizeram. Só fica, como texto de prova nele, onde há o que
        # decidir: cabo em conflito (a IA diz qual tem mais base), ou que uma pessoa aceitou e guarda o motivo.
        if len(cabem) == 1 and (disputado(cabem[0]) or any(i.p.fonte == "manual" for i in cabem[0]["itens"])):
            return "", par, item, cabem[0]
        return "as regras já fizeram essa ligação", (), None, None
    if r.camada == "fisica":  # RD-17: porta física que as regras já ligaram a um host não recebe outro cabo
        for no, porta, outro in ((r.a, r.porta_a, r.b), (r.b, r.porta_b, r.a)):
            ocupada = regras.alvos.get((no, porta)) if porta else None
            if ocupada:
                return "as regras já ligaram essa porta" + ("" if outro in ocupada else " a outro host"), (), None, None
    return "", par, item, None


def conferir(regras: Regras, p: Prova) -> str:
    """Para o validador do investigador: o motivo pelo qual o funil deixaria a proposta de fora, ou vazio."""
    return _conferir(regras, p)[0]


def _da_vlan(reescritas, rejeitadas) -> list:
    """O que o LLDP e o SSH veem em interface VLAN. No par que já tem cabo medido, ela só soma o id da VLAN ao cabo (RD-13). Fora
    disso, um vizinho sozinho nela é ligação própria. Vários só estão na mesma rede (RD-18): viram ligação, de fonte `rede`, onde o
    mapa ainda não tem caminho entre os dois, a começar pela VLAN com menos hosts, contando os lembrados, e pelo menor id. Uma para
    cada par faria de toda VLAN de gerência uma malha."""
    def rejeitada(p) -> bool:  # RD-28: a mesma ligação, e não qualquer uma do par
        (a, b), item = _orientar(p, False)
        return _rejeitada({"id": "", "a": a, "b": b, "camada": p.camada, "porta_a": item.porta_a, "porta_b": item.porta_b, "itens": [item]},
                          rejeitadas)

    pedaco = {}  # nó → os nós que o mapa já alcança a partir dele

    def juntar(p) -> bool:  # falso se já havia caminho
        a, b = pedaco.get(p.a, {p.a}), pedaco.get(p.b, {p.b})
        if a is not b:
            maior, menor = (a, b) if len(a) >= len(b) else (b, a)
            maior |= menor
            pedaco.update(dict.fromkeys((*menor, p.a, p.b), maior))
        return a is not b

    saida, vlans, cabos = [], [], {}  # (nó, vizinho) → portas do nó em que há cabo medido até ele
    for p, de_vlan in reescritas:
        if de_vlan and p.fonte in ("lldp", "ssh"):
            vlans.append(p)
            continue
        saida.append((p, de_vlan))
        if p.fonte in ("lldp", "cdp", "ssh"):
            cabos.setdefault((p.a, p.b), set()).add(p.porta_a)
            cabos.setdefault((p.b, p.a), set()).add(p.porta_b)
        if not rejeitada(p):
            juntar(p)
    gente = Counter(porta for porta, _ in {(onde(p), p.b) for p in vlans if p.compartilhada})  # quem está sozinho na VLAN vem antes
    for p in sorted(vlans, key=lambda p: (gente[onde(p)], ordem(p.a), ordem(p.b), p.chave)):
        portas = cabos.get((p.a, p.b), set()) - {None}
        if (p.a, p.b) in cabos and (not p.porta_a or p.porta_a in portas):
            saida.append((replace(p, porta_a=p.porta_a or (min(portas) if len(portas) == 1 else None), porta_b=None), True))
        elif not p.compartilhada:
            juntar(p)
            saida.append((p, True))
        elif not rejeitada(na_rede := replace(p, fonte="rede", porta_a=None, porta_b=None)) and juntar(p):
            saida.append((na_rede, True))
    return saida


def _ligar(ctx, todas, ninho, rejeitadas, propostas=()) -> tuple[list, set, Regras]:
    """Provas → ligações de vizinhança (sem a gerência), os ids das que caíram com a sessão de roteamento e o que
    as regras fizeram. As propostas da `ia` entram depois, uma a uma, por `_conferir`."""
    lag_de = {(hid, membro): i.nome for hid, do_host in ctx.interfaces.items()
              for i in do_host.values() if i.lag for membro in i.membros}
    segmentos = frozenset(p.b for p in todas if p.b.startswith("segmento:"))
    reescritas = _da_vlan([par for par in (_reescrever(p, ctx, ninho, lag_de, segmentos) for p in todas) if par[0].a != par[0].b], rejeitadas)
    vizinhos, por_rede = {}, {}  # (nó, porta) → vizinhos físicos; (nó, porta) → a quem as redes IP dela chegam
    for p, _ in reescritas:
        tabela = vizinhos if p.camada == "fisica" else por_rede if p.fonte == "rede" else None
        if tabela is not None:
            for no, porta, outro in ((p.a, p.porta_a, p.b), (p.b, p.porta_b, p.a)):
                if porta:
                    tabela.setdefault((no, porta), set()).add(outro)
    com_cabo = {frozenset((p.a, p.b)) for p, _ in reescritas if p.camada == "fisica"}
    com_porta = {(no, outro) for (no, _), outros in vizinhos.items() for outro in outros}

    def do_cabo(no, porta, outro) -> str | None:
        """RD-14, `rede`: a porta da rede IP só é a do cabo do par se o vizinho físico dela é esse. Sem vizinho físico conhecido,
        se o par ainda não tem porta deste lado (o IP pode estar no LAG de um membro que o Zabbix não reconhece) e as redes dela
        não chegam a mais ninguém: em tronco ou em porta com vários na mesma rede não se sabe."""
        dele = (outro in vizinhos[no, porta] if (no, porta) in vizinhos
                else (no, outro) not in com_porta and len(por_rede.get((no, porta), ())) < 2)
        return porta if porta and dele and not provas._TUNEL.match(porta) else None

    def onde_mora(no, interface) -> str | None:
        """A porta em que a interface está: a porta-mãe da VLAN (RD-11), o LAG do membro (RD-08), ou ela mesma."""
        porta = ninho.get((no[5:], interface), (None,))[0] if ctx.e_vlan(no[5:], interface) else interface
        return lag_de.get((no[5:], porta), porta)

    por_par = {}
    for p, de_vlan in reescritas:
        if p.fonte == "rede" and frozenset((p.a, p.b)) in com_cabo:
            p = replace(p, porta_a=do_cabo(p.a, p.porta_a, p.b), porta_b=do_cabo(p.b, p.porta_b, p.a))
        par, item = _orientar(p, _apartada(p, de_vlan, vizinhos))
        por_par.setdefault(par, []).append(item._replace(sessao=onde_mora(p.de, p.interface)) if p.interface else item)

    cabos = {}

    def encabar(a, b, grupos, junta="itens") -> None:
        orfas, ficou = {}, False  # a sessão que estava em todos os cabos do par, se uma pessoa rejeitou todos: ela não some com eles
        for porta_a, porta_b, apartado, itens in grupos:
            camada = min((item.p.camada for item in itens), key=_FORCA.get)
            cabo = {"id": _id(a, porta_a, b, porta_b, camada), "a": a, "b": b, "porta_a": porta_a, "porta_b": porta_b,
                    "camada": camada, "apartado": apartado, "itens": itens, "reforco": []}
            if cabo["id"] in cabos:
                cabos[cabo["id"]][junta] += itens
            elif not _rejeitada(cabo, rejeitadas):
                cabos[cabo["id"]] = cabo
            else:
                orfas |= {i.p.chave: i._replace(do_par=False) for i in itens if i.do_par}
                continue
            ficou = True
        if orfas and not ficou:
            encabar(a, b, [(None, None, True, list(orfas.values()))])

    def alvos_de(lista) -> dict:
        """RD-17: (nó, porta física) → hosts a que ela aponta. Só host conta como alvo: porta que toca um segmento
        e mais um host, ou dois segmentos do mesmo trecho, não aponta para hosts diferentes."""
        alvos = {}
        for cabo in lista:
            if cabo["camada"] == "fisica":
                for no, porta, outro in ((cabo["a"], cabo["porta_a"], cabo["b"]), (cabo["b"], cabo["porta_b"], cabo["a"])):
                    if porta and no.startswith("host:") and outro.startswith("host:"):
                        alvos.setdefault((no, porta), set()).add(outro)
        return alvos

    for a, b in sorted(por_par):
        encabar(a, b, _agrupar(por_par[(a, b)]))
    do_par = {}
    for cabo in cabos.values():
        do_par.setdefault((cabo["a"], cabo["b"]), []).append(cabo)
    regras = Regras(ctx, ninho, lag_de, segmentos, vizinhos, do_par, alvos_de(cabos.values()),
                    frozenset(frozenset((d["a"], d["b"])) for d in rejeitadas))

    # Feature 005: as propostas, depois das regras. A que fala de um cabo das regras vira só texto de prova nele; a
    # que as regras desmentem, ou que uma pessoa já rejeitou, fica de fora; as outras formam ligação própria.
    soltas = {}
    for p in propostas:
        motivo, par, item, cabo = _conferir(regras, p)
        if cabo:
            cabo["reforco"].append(item)
        elif not motivo:
            soltas.setdefault(par, []).append(item)
    for a, b in sorted(soltas):  # se der no id de um cabo que já existe, também é só reforço
        encabar(a, b, _agrupar(soltas[(a, b)]), "reforco")

    # RD-17: a mesma porta física, que não seja segmento, aponta para hosts diferentes. As duas ficam, marcadas.
    # Proposta não chega a porta que as regras ligaram: aqui só aparece conflito das regras, ou de proposta com
    # proposta.
    alvos = alvos_de(cabos.values())
    ligacoes, caidas = [], set()
    for cabo in cabos.values():
        conflito = cabo["camada"] == "fisica" and any(
            len(alvos.get(ponta, ())) > 1 for ponta in ((cabo["a"], cabo["porta_a"]), (cabo["b"], cabo["porta_b"])))
        ligacoes.append(_montar(cabo["a"], cabo["b"], cabo["porta_a"], cabo["porta_b"], cabo["itens"], conflito,
                                cabo["reforco"]))
        # RD-14: descrição, mapa, tag, rede IP e decisão de pessoa dizem que a ligação existe, e não caem com a sessão. De pé, só a
        # prova medida ou outra sessão diz que ela está.
        if any(i.p.queda for i in cabo["itens"]) and not any(
                i.p.fonte in provas.MEMORAVEIS or (i.p.fonte == "roteamento" and not i.p.queda) for i in cabo["itens"]):
            caidas.add(cabo["id"])

    segmentos_de = {}  # host → os segmentos a que ele está ligado no mapa
    for ligacao in ligacoes:
        for no, outro in ((ligacao["a"], ligacao["b"]), (ligacao["b"], ligacao["a"])):
            if outro.startswith("segmento:"):
                segmentos_de.setdefault(no, set()).add(outro)
    com_cabo = {(ligacao["a"], ligacao["b"]) for ligacao in ligacoes if ligacao["camada"] == "fisica"}
    se_veem = {frozenset((p.de, p.b)) for p in todas if p.fonte in provas.MEMORAVEIS}  # `de`: também por trás de um segmento
    for ligacao, cabo in zip(ligacoes, cabos.values()):
        a, b, itens = ligacao["a"], ligacao["b"], cabo["itens"]
        feita = _dwdm(ctx, ligacao) if ligacao["camada"] == "fisica" else _vpn(itens)
        ospf = [i for i in itens if i.p.fonte == "roteamento" and i.p.local.startswith("OSPF ")]
        # RD-35: a vizinhança OSPF que nada explica. Prova medida, tag ou decisão de pessoa em ligação virtual já é explicação.
        if not feita and ospf and (a, b) not in com_cabo and all(i.p.fonte in ("roteamento", "rede", "descricao") for i in itens):
            comuns = segmentos_de.get(a, set()) & segmentos_de.get(b, set())
            vistos = None if frozenset((a, b)) in se_veem else _lan_to_lan(ctx, a, b, ospf, onde_mora)
            if vistos is not None:
                feita = "lan_to_lan"
                if vistos:  # RD-26: para quem não enxerga um deles, o vizinho daquela porta é de fora do Zabbix, e a guarda não passa
                    ligacao["vistos"] = sorted(vistos)
            elif not comuns:
                feita = "nao_identificada"
            if comuns and vistos != set():
                ligacao["segmentos"] = sorted(comuns)
        if feita:
            ligacao["tecnologia"] = feita
    return ligacoes, caidas, regras


def _dwdm(ctx, ligacao: dict) -> str | None:
    """RD-35: a palavra na descrição de uma das portas."""
    descricoes = (ctx.interfaces.get(no[5:], {}).get(porta) for no, porta in ((ligacao["a"], ligacao["porta_a"]), (ligacao["b"], ligacao["porta_b"])))
    return "dwdm" if any(i and provas.e_dwdm(i.descricao) for i in descricoes) else None


def _vpn(itens) -> str | None:
    """RD-35: o tipo do túnel, pela interface da descrição ou da sessão. Pontas que dizem tipos diferentes só provam que há um túnel."""
    achadas = {provas.tecnologia(i.p.interface if i.p.fonte == "roteamento" else i.porta_a if i.de_a else i.porta_b)
               for i in itens if i.p.fonte in ("roteamento", "descricao")} - {None}
    achadas = achadas - {"tunel"} or achadas
    return (achadas.pop() if len(achadas) == 1 else "tunel") if achadas else None


def _lan_to_lan(ctx, a: str, b: str, ospf, onde_mora) -> set | None:
    """RD-35: a sessão está em porta física ou VLAN, as duas pontas leem os vizinhos e nenhuma vê a outra (isto, quem chama confere). A porta
    dela não pode mostrar vizinho ambíguo ou de fora do Zabbix, que talvez seja a outra ponta; sem saber a porta, nenhuma pode. Devolve os hosts vistos
    nas portas conferidas, ou None se não é LAN-to-LAN."""
    interfaces_de = {no: {i.p.interface for i in ospf if i.p.de == no} - {None} for no in (a, b)}
    if not any(interfaces_de.values()) or any(
            provas._TUNEL.match(i) or _BRIDGE.match(i) or not (ctx.e_vlan(no[5:], i) or interfaces.parece_porta(i))  # nome livre não diz o que é
            for no, dele in interfaces_de.items() for i in dele):
        return None
    vistos = set()
    for no, dele in interfaces_de.items():
        portas = {onde_mora(no, i) for i in dele}

        def confere(porta, no=no, dele=dele, portas=portas) -> bool:
            return not dele or None in portas or porta in (None, *dele) or onde_mora(no, porta) in portas

        if no[5:] not in ctx.leem or any(map(confere, ctx.estranhas.get(no[5:], ()))):
            return None
        vistos.update(*(nos for porta, nos in ctx.vistos.get(no[5:], {}).items() if confere(porta)))
    return vistos


def _nos(ctx, leitura, ligacoes, ninho, nao_monitorados) -> tuple:
    """Hosts, segmentos e quem mede os órfãos, com as portas que têm ligação ou VLAN (RD-12)."""
    com_ligacao, outros = {}, set()
    for ligacao in ligacoes:
        for no, porta in ((ligacao["a"], ligacao["porta_a"]), (ligacao["b"], ligacao["porta_b"])):
            if not no.startswith("host:"):
                outros.add(no)
            elif porta:
                com_ligacao.setdefault(no[5:], set()).add(porta)
    nos = []
    for hid in sorted(ctx.hosts, key=ordem):
        host, do_host = ctx.hosts[hid], ctx.interfaces.get(hid, {})
        portas = {nome: [] for nome in com_ligacao.get(hid, ())}
        for v in sorted((i for i in do_host.values() if i.vlan), key=lambda i: (i.vlan_id or 0, i.nome)):
            mae, modo = ninho.get((hid, v.nome), (SEM_PORTA, "inferido"))
            vlan = {"id": v.vlan_id, "interface": v.nome}
            if v.descricao:
                vlan["descricao"] = v.descricao
            portas.setdefault(mae, []).append({**vlan, "aninhamento": modo})
        lista = []
        for nome in sorted(portas, key=lambda n: (n == SEM_PORTA, n)):
            porta, conhecida = {"nome": nome}, do_host.get(nome)
            if conhecida and conhecida.descricao:
                porta["descricao"] = conhecida.descricao
            if conhecida and conhecida.membros:
                porta["membros"] = list(conhecida.membros)
            lista.append({**porta, "vlans": portas[nome]})
        no = {"id": f"host:{hid}", "tipo": "host", "nome": host.get("name") or host.get("host") or hid}
        enderecos = host.get("interfaces") or []
        ip = next((i.get("ip") for i in enderecos if str(i.get("main")) == "1" and i.get("ip")), "")
        if ip:
            no["ip"] = ip
        marca = coleta.fabricante(host)  # RD-34: sem resposta, sem campo
        no |= {campo: valor for campo, valor in (("papel", papel.do_host(host)), ("fabricante", marca)) if valor not in (None, "outro")}
        if hid in ctx.ospf:
            no["sessoes"] = ctx.ospf[hid]
        nos.append({**no, "portas": lista})
    segmentos = (n for n in outros if n.startswith("segmento:"))
    for segmento in sorted(segmentos, key=lambda n: (ordem(n.split(":", 2)[1]), n)):
        onde = segmento.split(":", 2)[2]
        no = {"id": segmento, "tipo": "segmento",
              "nome": "Ponto sem gerência" if onde.startswith(provas.DESENHO) else "Segmento em " + onde}
        if nao_monitorados.get(segmento):
            no["nao_monitorados"] = nao_monitorados[segmento]
        nos.append({**no, "portas": []})
    for proxy in sorted((n for n in outros if n.startswith("proxy:")), key=lambda n: ordem(n[6:])):
        nos.append({"id": proxy, "tipo": "proxy", "nome": provas.nome_do_medidor(proxy, leitura.proxies), "portas": []})
    if "servidor" in outros:
        nome = provas.nome_do_medidor("servidor", leitura.proxies)
        nos.append({"id": "servidor", "tipo": "servidor", "nome": nome, "portas": []})
    return tuple(nos)


def _comunidades(vizinhos: dict) -> list:
    """D-04: propagação de rótulos em ordem fixa. Comunidade com mais de 60 hosts é cortada por salto."""
    rotulo = {no: no for no in vizinhos}
    for _ in range(20):
        mudou = False
        for no in sorted(vizinhos):
            if vizinhos[no]:
                votos = Counter(rotulo[v] for v in vizinhos[no])
                novo = min(votos, key=lambda r: (-votos[r], r))
                mudou, rotulo[no] = mudou or novo != rotulo[no], novo
        if not mudou:
            break
    grupos = {}
    for no in sorted(vizinhos):
        grupos.setdefault(rotulo[no], []).append(no)
    saida = []
    for membros in grupos.values():
        if sum(no.startswith("host:") for no in membros) <= MAX_MAPA:
            saida.append(membros)
            continue
        dentro, vistos, pedaco, hosts = set(membros), set(), [], 0
        for inicio in membros:  # em largura, a partir do menor id; fecha um mapa a cada 60 hosts
            if inicio in vistos:
                continue
            vistos.add(inicio)
            fila = deque([inicio])
            while fila:
                no = fila.popleft()
                pedaco.append(no)
                hosts += no.startswith("host:")
                if hosts == MAX_MAPA:
                    saida.append(pedaco)
                    pedaco, hosts = [], 0
                novos = sorted((vizinhos[no] & dentro) - vistos)
                vistos.update(novos)
                fila.extend(novos)
        if pedaco:
            saida.append(pedaco)
    return saida


def nome_limpo(texto) -> str:
    """RD-27: o nome que uma pessoa escreveu para um mapa, na tag do host ou na mesa, em uma linha: caractere de
    controle vira espaço, espaços seguidos viram um, e os das pontas saem. O que não é texto vale como vazio."""
    return " ".join("".join(c if c.isprintable() else " " for c in texto).split()) if isinstance(texto, str) else ""


def ordem_dos_guardados(mapa: dict) -> tuple:
    """Os mapas guardados na mesa, na ordem em que aparecem: os criados na página, por nome, e depois os recortes
    da IA que alguém aceitou, por id."""
    manual = mapa["origem"] == "manual"
    return not manual, mapa["nome"].casefold() if manual else "", mapa["id"]


def _tags(ctx) -> tuple:
    """Feature 014: uma linha por tag e valor do cadastro dos hosts, com quem os tem pela visão principal (RD-02), em ordem.
    Como na `tv:mapa`, só conta a tag posta no próprio host."""
    da_tag = {}
    for hid, host in ctx.hosts.items():
        for tag in host.get("tags") or []:
            if tag.get("tag") and tag["tag"] not in COM_FUNCAO:
                da_tag.setdefault((tag["tag"], tag.get("value") or ""), set()).add(ctx.indice.principal(hid))
    return tuple({"tag": tag, "valor": valor, "hosts": sorted(da_tag[tag, valor], key=ordem)} for tag, valor in sorted(da_tag))


def hosts_do_mapa(mapa: dict, linhas) -> list:
    """Os hosts de um mapa guardado: os escolhidos a dedo e, com `tags`, os que as têm hoje, pelas `linhas` de `_tags`.
    Várias tags somam, e valor vazio quer dizer qualquer valor."""
    if not mapa.get("tags"):
        return mapa["hosts"]
    das_tags = {hid for linha in linhas for t in mapa["tags"]
                if t["tag"] == linha["tag"] and t["valor"] in ("", linha["valor"]) for hid in linha["hosts"]}
    return sorted(das_tags.union(mapa["hosts"]), key=ordem)


def _mapas(ctx, leitura, ligacoes, orfaos, guardados, tags) -> tuple[tuple, tuple]:
    """RD-30, mapa só com motivo: os do Zabbix, os que a tag `tv:mapa` de um host pede e os que uma pessoa criou ou
    aceitou na mesa (`guardados`), nessa ordem. Nada é criado sozinho: host fora de todos fica só no mapa total.
    Devolve também as comunidades (D-04) entre os hosts com vizinhança que a leitura não pôs em mapa: não são
    mapas, só candidatas a recorte para o investigador (feature 005, RF-09)."""
    mapas, em_mapa = [], set()
    for mapa in sorted(leitura.mapas, key=lambda m: ordem(m["sysmapid"])):
        hosts = {ctx.indice.principal(e.get("hostid")) for s in mapa.get("selements") or [] if str(s.get("elementtype")) == "0"
                 for e in s.get("elements") or []} & ctx.hosts.keys()
        if hosts and "DESATIVADO" not in (mapa.get("name") or "").upper():
            mapas.append({"id": f"zabbix:{mapa['sysmapid']}", "nome": mapa.get("name") or "", "origem": "zabbix",
                          "hosts": sorted(hosts, key=ordem)})
            em_mapa |= hosts

    # A tag é a do cadastro do host: o `selectTags` de `host.get` não traz tag de item, de trigger nem a herdada de
    # template. Nomes que só diferem na caixa são um mapa só, com a grafia do host de menor hostid.
    da_tag = {}  # nome em casefold → ({host do mapa: os hosts que têm a tag}, {host que tem a tag: a grafia dele})
    for hid in sorted(ctx.hosts, key=ordem):
        nomes = {nome_limpo(tag.get("value")) for tag in ctx.hosts[hid].get("tags") or [] if tag.get("tag") == TAG_DO_MAPA}
        for nome in sorted(nome for nome in nomes if nome and len(nome) <= MAX_NOME_DA_TAG):
            hosts, grafias = da_tag.setdefault(nome.casefold(), ({}, {}))
            hosts.setdefault(ctx.indice.principal(hid), []).append(hid)  # RD-02
            grafias.setdefault(hid, nome)
    for chave in sorted(da_tag):
        hosts, grafias = da_tag[chave]
        mapa = {"id": "tag:" + hashlib.sha256(chave.encode()).hexdigest()[:12], "nome": next(iter(grafias.values())),
                "origem": "tag", "hosts": sorted(hosts, key=ordem)}
        # RD-02: o host que entrou só pela tag de outra visão dele. O nome do mapa é o valor da tag, e quem não enxerga
        # nenhuma visão que a tem não pode lê-lo: é com isto que o filtro de permissão do módulo confere.
        de_outra_visao = {hid: com_a_tag for hid, com_a_tag in hosts.items() if hid not in com_a_tag}
        if de_outra_visao:
            mapa["tag_em"] = de_outra_visao
        # Grafias diferentes: a do menor hostid pode ser a de um host que o usuário não enxerga, e lê-la diria a ele que
        # esse host existe e como a tag está escrita lá. O filtro escolhe, entre as que vão aqui, a do menor que ele vê.
        if len(set(grafias.values())) > 1:
            mapa["grafias"] = grafias
        mapas.append(mapa)
        em_mapa.update(hosts)

    for mapa in sorted(guardados, key=ordem_dos_guardados):
        hosts = [hid for hid in hosts_do_mapa(mapa, tags) if hid in ctx.hosts]
        # O host que saiu da leitura (apagado, desativado ou fora do alcance do agente) sai do desenho, mas o mapa foi
        # guardado com ele: o filtro de permissão precisa saber, para o mapa não aparecer a quem não via o conjunto. Quem
        # estava só pela tag não conta: sem a tag, ele não é mais do mapa.
        ausentes = [hid for hid in mapa["hosts"] if hid not in ctx.hosts]
        if hosts:
            # `fixos` são os escolhidos a dedo, sem os da tag: é o que a tela de edição marca e manda de volta.
            fixos = {"fixos": [hid for hid in mapa["hosts"] if hid in ctx.hosts]} if mapa.get("tags") else {}
            mapas.append({**mapa, "hosts": hosts, **fixos, **({"ausentes": ausentes} if ausentes else {})})

    soltos = {f"host:{hid}" for hid in ctx.hosts.keys() - em_mapa - set(orfaos)}
    vizinhos = {no: set() for no in soltos}
    for ligacao in ligacoes:
        a, b = ligacao["a"], ligacao["b"]
        if all(no in soltos or no.startswith("segmento:") for no in (a, b)):
            vizinhos.setdefault(a, set()).add(b)
            vizinhos.setdefault(b, set()).add(a)
    comunidades = [hosts for membros in _comunidades(vizinhos)
                   if len(hosts := sorted((no[5:] for no in membros if no.startswith("host:")), key=ordem)) > 1]
    return tuple(mapas), tuple(sorted(comunidades, key=lambda hosts: ordem(hosts[0])))


# ---- Respostas do contrato (_reversa_sdd/contratos/). Puras sobre o resultado do ciclo; as rotas HTTP só chamam. ----

def _so_gerencia(ligacao: dict) -> bool:
    return all(p["fonte"] == "gerencia" for p in ligacao["provas"])


def _ao_redor(resultado, nos: set, saltos: int) -> set:
    """Os nós a até `saltos` ligações de distância. Segmento não conta salto; proxy e servidor não dão passagem,
    senão todo órfão seria vizinho de todo órfão."""
    vizinhos = {}
    for ligacao in resultado.ligacoes:
        vizinhos.setdefault(ligacao["a"], set()).add(ligacao["b"])
        vizinhos.setdefault(ligacao["b"], set()).add(ligacao["a"])
    vistos, fronteira = set(nos), set(nos)
    for _ in range(saltos):
        alcance = set()
        for no in fronteira:
            if not no.startswith(("proxy:", "servidor")):
                alcance |= vizinhos.get(no, set())
        for segmento in [no for no in alcance if no.startswith("segmento:")]:
            alcance |= vizinhos.get(segmento, set())
        fronteira = alcance - vistos
        vistos |= fronteira
    return vistos


def _recorte(resultado, mapa: str, ids: set) -> dict:
    nos = [no for no in resultado.nos if no["id"] in ids]
    hosts = {no["id"] for no in nos if no["tipo"] == "host"}
    orfaos = {ligacao["a"] for ligacao in resultado.ligacoes if _so_gerencia(ligacao)} & hosts
    return {
        "versao": 1, "gerado_em": resultado.gerado_em, "mapa": mapa,
        "cobertura": {"hosts": len(hosts), "com_vizinhanca": len(hosts) - len(orfaos), "so_gerencia": len(orfaos)},
        "nos": nos,
        "ligacoes": [ligacao for ligacao in resultado.ligacoes if ligacao["a"] in ids and ligacao["b"] in ids],
    }


def topologia(resultado, mapa: str = "todos") -> dict | None:
    """`GET /api/v1/topologia`: tudo, ou os hosts de um mapa e os vizinhos diretos. None se o mapa não existe."""
    if mapa == "todos":
        return _recorte(resultado, mapa, {no["id"] for no in resultado.nos})
    escolhido = next((m for m in resultado.mapas if m["id"] == mapa), None)
    if escolhido is None:
        return None
    return _recorte(resultado, mapa, _ao_redor(resultado, {f"host:{hid}" for hid in escolhido["hosts"]}, 1))


def vizinhanca(resultado, hostid: str, saltos: int = 1) -> dict | None:
    """`GET /api/v1/vizinhanca`: o recorte ao redor de um host, de 1 a 4 saltos. None se o host não existe."""
    inicio = f"host:{hostid}"
    if not any(no["id"] == inicio for no in resultado.nos):
        return None
    return _recorte(resultado, f"vizinhanca:{hostid}", _ao_redor(resultado, {inicio}, max(1, min(4, saltos))))


def lista_de_mapas(resultado) -> dict:
    """`GET /api/v1/mapas`."""
    return {"mapas": list(resultado.mapas)}


def lista_de_tags(resultado) -> dict:
    """`GET /api/v1/tags`: as tags que o Criar mapa oferece."""
    return {"tags": list(resultado.tags)}


def ligacao(resultado, ident: str) -> dict | None:
    """`GET /api/v1/ligacao/<id>`."""
    return next((item for item in resultado.ligacoes if item["id"] == ident), None)
