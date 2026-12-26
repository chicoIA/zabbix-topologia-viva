# SPDX-License-Identifier: AGPL-3.0-or-later
"""Estado de nós, portas e ligações; epicentro, sombra e cego (RD-22 a RD-25). Só funções puras."""
import re
from dataclasses import dataclass, replace

from . import interfaces, provas
from .interfaces import SEM_PORTA

PIOR = ("queda", "cego", "problema", "desconhecido", "vivo")  # o estado de um mapa é o pior dos seus hosts
_VISTO = {"vivo": "vivo", "problema": "vivo", "queda": "queda", "sombra": "queda"}  # RD-24: o que o estado diz da queda
_SEGUNDOS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


@dataclass(frozen=True)
class Resultado:
    """O que o HTTP entrega. Trocado por referência a cada ciclo, como a Leitura."""
    gerado_em: int  # relógio real da leitura
    cobertura: dict
    nos: tuple
    ligacoes: tuple
    mapas: tuple
    tags: tuple  # feature 014: tag e valor do cadastro dos hosts, com quem os tem
    pendentes: tuple
    comunidades: tuple  # D-04: candidatas a recorte de mapa, para o investigador (RD-30); nenhuma rota as entrega
    definicoes: dict  # RD-36: {id do nó ou da ligação: a linha do banco que diz o tipo dele}; nenhuma rota as entrega


def da_porta(valor: str) -> str:
    """RD-25, `ifOperStatus`: 1 up; 2 e 7 down; o resto desconhecido."""
    numero = re.findall(r"\d+", valor or "")[-1:]
    return {"1": "up", "2": "down", "7": "down"}.get(numero[0] if numero else "", "desconhecido")


def _intervalo_s(delay) -> int:
    """Intervalo com macro ou ausente = 5 min."""
    m = re.fullmatch(r"(\d+)([smhdw]?)", str(delay or "").split(";")[0].strip())
    return int(m.group(1)) * _SEGUNDOS[m.group(2)] if m else 300


def _ping_com_alvo(item: dict) -> bool:
    """`icmpping`, `icmpping[,3]` e `icmpping[{HOST.CONN}]` medem o próprio host; `icmpping[192.0.2.9]` pode medir outro."""
    return bool(re.match(r'icmpping(?:retry)?\[\s*"?(?!\{HOST\.)[^,\]"\s]', item["key_"]))


def do_host(host, ping, medidor: str | None, com_problema: bool, agora: int) -> str:
    """RD-22, na ordem. `medidor` é o estado do proxy (ou do servidor) que mede o host."""
    if medidor == "queda":
        return "cego"
    valor = None
    if ping:
        if agora - int(ping.get("lastclock") or 0) > max(3 * _intervalo_s(ping.get("delay")), 300):
            return "cego"
        try:
            valor = int(float(ping.get("lastvalue")))
        except (TypeError, ValueError, OverflowError):  # vazio, texto, `nan` ou `inf`: o ping não diz nada
            pass
        if valor == 0:
            return "queda"
    if com_problema:
        return "problema"
    if valor == 1:
        return "vivo"
    if not ping:  # sem icmpping, vale a disponibilidade da interface principal
        disponivel = {str(i.get("available")) for i in host.get("interfaces") or [] if str(i.get("main")) == "1"}
        return "vivo" if "1" in disponivel else "queda" if "2" in disponivel else "desconhecido"
    return "desconhecido"


def da_ligacao(a: str, b: str, porta_caida: bool) -> str:
    """RD-23, na ordem."""
    if "cego" in (a, b):
        return "cego"
    if a == b == "queda":
        return "sombra"
    if "queda" in (a, b) or porta_caida:
        return "queda"
    if a in ("vivo", "problema") and b in ("vivo", "problema"):
        return "vivo"
    return "desconhecido"


def calcular(estrutura, leitura) -> Resultado:
    """Estrutura + o que a leitura diz agora → resultado completo. Roda a cada ciclo, de estrutura ou de estado."""
    pings, portas = {}, {}  # hostid → item icmpping; hostid → {interface: Interface}
    for hid, itens in provas.itens_por_host(leitura).items():
        # RD-22: havendo mais de um ping, vale o do próprio host; entre iguais, o de menor itemid (a ordem de `itens`).
        pings[hid] = min((i for i in itens if i["key_"].partition("[")[0] in ("icmpping", "icmppingretry")),
                         key=_ping_com_alvo, default=None)
        portas[hid] = {i.nome: i for i in interfaces.do_host(itens)}
    severidade = {}
    for problema in leitura.problemas:
        gravidade = int(problema.get("priority") or 0)
        for host in (problema.get("hosts") or []) if gravidade >= 3 else []:
            severidade[host["hostid"]] = max(gravidade, severidade.get(host["hostid"], 0))

    estados = {"servidor": "vivo"}  # se a API respondeu, o servidor está vivo
    for proxy in leitura.proxies:  # Zabbix 7.0: state 2 é online, 1 é offline
        estados[f"proxy:{proxy['proxyid']}"] = {"2": "vivo", "1": "queda"}.get(str(proxy.get("state")), "desconhecido")
    quem_mede = {host["hostid"]: provas.no_gerencia(host) for host in leitura.hosts}
    for host in leitura.hosts:
        hid = host["hostid"]
        estados[f"host:{hid}"] = do_host(host, pings.get(hid), estados.get(quem_mede[hid]), hid in severidade, leitura.agora)
    # Só o órfão tem ligação com quem o mede (RD-21). Os outros dizem no próprio nó, para a faixa poder escrever
    # "Sem visão de N hosts: proxy X fora" sem depender de o nó do proxy estar na resposta.
    medidores = {m: {"id": m, "nome": provas.nome_do_medidor(m, leitura.proxies), "estado": estados.get(m, "desconhecido")}
                 for m in set(quem_mede.values())}

    def porta(no: str, nome: str | None) -> str:
        conhecida = portas.get(no[5:], {}).get(nome) if no.startswith("host:") else None
        return da_porta(conhecida.valor) if conhecida else "desconhecido"

    nos = []
    for no in estrutura.nos:
        if no["tipo"] == "segmento":  # repete o host dono, ou `queda` se a porta dona estiver down
            _, hid, nome = no["id"].split(":", 2)
            dono = estados.get(f"host:{hid}", "desconhecido")
            if nome.startswith(provas.DESENHO):  # o do desenho não tem dono: está de pé se algum dos ligados nele estiver
                # Não conta quem perdeu a porta que leva ao ponto. Cego não diz nada, e só decide se todos forem.
                nele = {estados.get(l["a"], "desconhecido") for l in estrutura.ligacoes if l["b"] == no["id"]
                        and any(p["fonte"] == "mapa" for p in l["provas"]) and porta(l["a"], l["porta_a"]) != "down"}
                nele = nele - {"cego"} or nele
                dono = "vivo" if nele & {"vivo", "problema"} else nele.pop() if len(nele) == 1 else "desconhecido"
            estados[no["id"]] = "queda" if porta(f"host:{hid}", nome) == "down" else dono
        novo = {**no, "estado": estados.get(no["id"], "desconhecido")}
        if no["tipo"] == "host":
            hid = no["id"][5:]
            if hid in severidade:
                novo["severidade"] = severidade[hid]
            if hid in quem_mede:
                novo["medido_por"] = dict(medidores[quem_mede[hid]])
            novo["portas"] = _portas(no, portas.get(hid, {}))
        nos.append(novo)

    ligacoes = []
    for ligacao in estrutura.ligacoes:
        caida = (ligacao["id"] in estrutura.sessoes_caidas
                 or "down" in (porta(ligacao["a"], ligacao["porta_a"]), porta(ligacao["b"], ligacao["porta_b"])))
        estado = da_ligacao(estados.get(ligacao["a"], "desconhecido"), estados.get(ligacao["b"], "desconhecido"), caida)
        # RD-24: epicentro é ligação de vizinhança em queda; a de gerência nunca é.
        epicentro = estado == "queda" and any(p["fonte"] != "gerencia" for p in ligacao["provas"])
        ligacoes.append({**ligacao, "estado": estado, "epicentro": epicentro})

    mapas = tuple({**mapa, "estado": min((estados.get(f"host:{hid}", "desconhecido") for hid in mapa["hosts"]),
                                         key=PIOR.index)} for mapa in estrutura.mapas)
    return Resultado(int(leitura.lido_em), estrutura.cobertura, tuple(nos), tuple(ligacoes), mapas, estrutura.tags, estrutura.pendentes,
                     estrutura.comunidades, estrutura.definicoes)


def com_desde(resultado: Resultado, leitura, antes: dict) -> tuple[Resultado, dict]:
    """RD-24, a hora da queda: → (o resultado com `desde` nos hosts e nas ligações em queda, o que guardar para o ciclo seguinte).
    `antes` e o que se guarda têm a mesma forma: {id do nó ou da ligação: (estado, quando o agente o viu começar, ou None)}. Quem
    guarda é o `servidor.Ciclo`, no SQLite, e só quando muda (`banco.mudancas`).
    A queda acaba só quando o agente vê o host ou a ligação de pé: `cego` e `desconhecido` são "não sei", e a `sombra` é a ligação
    ainda caída. Quem some da leitura é esquecido, e a volta dele é um primeiro encontro."""
    alertas = {}  # id do host → a mudança mais recente entre os alertas dele
    for problema in leitura.problemas:
        for host in problema.get("hosts") or []:
            ident = f"host:{host['hostid']}"
            alertas[ident] = max(alertas.get(ident, 0), int(problema.get("lastchange") or 0))
    guardar = {}

    def com_hora(alvo: dict) -> dict:
        ident, agora = alvo["id"], _VISTO.get(alvo["estado"])
        visto = antes.get(ident)
        if agora and not visto:  # primeiro encontro: só o host já caído tem de onde tirar a hora
            visto = (agora, alertas.get(ident) or None if agora == "queda" else None)
        elif agora and visto[0] != agora:
            visto = (agora, leitura.agora)
        if visto:
            guardar[ident] = visto
        return {**alvo, "desde": visto[1]} if alvo["estado"] == "queda" and visto[1] else alvo

    nos = tuple(com_hora(no) if no["tipo"] == "host" else no for no in resultado.nos)
    return replace(resultado, nos=nos, ligacoes=tuple(map(com_hora, resultado.ligacoes))), guardar


def _portas(no: dict, do_host_: dict) -> list:
    """Portas do nó com estado. RD-12: além das que têm ligação ou VLAN, entra a porta em queda."""
    def de(nome: str) -> str:  # a porta `sem porta` não é interface: fica desconhecido
        return da_porta(do_host_[nome].valor) if nome in do_host_ and nome != SEM_PORTA else "desconhecido"

    saida, vistas = [], {SEM_PORTA}
    for porta in no["portas"]:
        vistas.add(porta["nome"])
        vistas.update(v["interface"] for v in porta["vlans"])
        vlans = [{**v, "estado": de(v["interface"])} for v in porta["vlans"]]
        saida.append({**porta, "estado": de(porta["nome"]), "vlans": vlans})
    for nome in sorted(do_host_.keys() - vistas):
        if da_porta(do_host_[nome].valor) == "down":
            caida = {"nome": nome}
            if do_host_[nome].descricao:
                caida["descricao"] = do_host_[nome].descricao
            if do_host_[nome].membros:  # sem eles, o LAG caído com ligação seria diferente do que não tem (RD-26)
                caida["membros"] = list(do_host_[nome].membros)
            saida.append({**caida, "estado": "down", "vlans": []})
    return sorted(saida, key=lambda p: (p["nome"] == SEM_PORTA, p["nome"]))
