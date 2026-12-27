# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cliente somente leitura da API do Zabbix (7.0 e 8.0), modo amostra e os dois ritmos de leitura."""
import json
import logging
import os
import re
import ssl
import threading
import time
import traceback
import urllib.request
from dataclasses import dataclass, replace

from . import provas

log = logging.getLogger("agente.zabbix")

TEMPO_LIMITE_S = 30
LOTE_HOSTS = 200
CHAVES_PING = ("icmpping", "icmpping[*", "icmppingretry*")  # o último nasceu no Zabbix 8.0
# RD-14 e RD-11: itens que carregam vizinhança.
CHAVES_VIZINHANCA = (
    "tv.lldp.*", "lldpRem*", "nt.lldp.locports*", "cdpCache*", "ssh.run[tv.ssh.*", "sinal[*",
    "nt.bgp.peer.state*", "nt.ospf.nbr.state*", "hwBgpPeerState.ipv4[*", "nt.vlan.walk*",
    "ospf.neighbor.state[*", "ospf.interface.state[*", "tv.ip.walk", "tv.if.walk",
)
_CAMPOS_ITEM = ["itemid", "hostid", "key_", "name", "lastvalue", "lastclock", "delay", "state", "error", "interfaceid"]
_SEM_OID = re.compile(r"No Such (?:Object|Instance)")
_SO_LEITURA = re.compile(r"^[a-z]+\.get$")


class ErroZabbix(Exception):
    pass


def _conferir(metodo: str) -> None:
    """RF-03: o agente só lê. A recusa acontece antes de qualquer rede."""
    if metodo != "apiinfo.version" and not _SO_LEITURA.match(metodo):
        raise ErroZabbix(f"método recusado, o agente só lê: {metodo}")


class Zabbix:
    def __init__(self, url: str, token: str, ca: str = ""):
        self._url, self._token = url, token
        self._tls = ssl.create_default_context(cafile=ca or None)  # a verificação nunca é desligada

    def agora(self) -> int:
        return int(time.time())

    def chamar(self, metodo: str, params=None):
        _conferir(metodo)
        cabecalhos = {"Content-Type": "application/json-rpc"}
        if metodo != "apiinfo.version":  # o Zabbix recusa esse método com cabeçalho de autorização
            cabecalhos["Authorization"] = f"Bearer {self._token}"
        corpo = json.dumps({"jsonrpc": "2.0", "method": metodo, "params": params or {}, "id": 1}).encode()
        pedido = urllib.request.Request(self._url, data=corpo, headers=cabecalhos)
        try:
            with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE_S, context=self._tls) as resposta:
                dados = json.load(resposta)
        except (OSError, ValueError) as e:
            raise ErroZabbix(f"{metodo}: sem resposta válida ({e})") from None
        if "error" in dados:
            erro = dados["error"]
            raise ErroZabbix(f"{metodo}: {erro.get('message', '')} {erro.get('data', '')}".strip())
        return dados["result"]


class Amostra:
    """O JSON fictício no lugar da API, com o mesmo filtro de `item.get` (hostids e search com curinga)."""

    def __init__(self, caminho: str):
        with open(caminho, encoding="utf-8") as f:
            self._dados = json.load(f)

    def agora(self) -> int:
        return int(self._dados["agora"])

    def chamar(self, metodo: str, params=None):
        _conferir(metodo)
        params = params or {}
        linhas = self._dados.get(metodo, [])
        if metodo == "item.get":
            hostids = set(params.get("hostids") or [])
            padroes = (params.get("search") or {}).get("key_") or []
            padroes = [padroes] if isinstance(padroes, str) else padroes
            regexes = [re.compile(re.escape(p).replace(r"\*", ".*"), re.I) for p in padroes]
            linhas = [
                i for i in linhas
                if (not hostids or i["hostid"] in hostids)
                and (not regexes or any(r.fullmatch(i["key_"]) for r in regexes))
            ]
        return linhas


@dataclass(frozen=True)
class Leitura:
    hosts: list
    itens: list
    mapas: list
    proxies: list
    problemas: list
    agora: int  # relógio dos dados, para a idade dos itens (RD-22); na amostra, o campo "agora"
    lido_em: float  # relógio real da última leitura boa, para o idade_s do /saude


def _itens(api, hostids, padroes, campos) -> list:
    itens = []
    for i in range(0, len(hostids), LOTE_HOSTS):
        itens += api.chamar("item.get", {
            "output": campos,
            "hostids": hostids[i:i + LOTE_HOSTS],
            "search": {"key_": list(padroes)},
            "searchWildcardsEnabled": True,
            "searchByAny": True,
            "monitored": True,
        })
    return itens


def _walk_vazio(item: dict, vivo: bool, agora: int, desmentido: str | None) -> dict:
    """RD-19: o walk sem resultado grava texto vazio no Zabbix 7.0 e, do 7.4 em diante, deixa o item não suportado, com o último valor
    bom no lugar (ZBX-25984). Volta à forma do 7.0. Vale pelo erro, e não pela versão do servidor: quem coleta pode ser um proxy de
    outra. A API não diz a hora dessa coleta: se a interface SNMP do item responde (`vivo`), o erro é de agora; senão fica a hora do
    último valor, porque ninguém está lendo o equipamento. `desmentido` é a hora do valor que um walk vazio já desmentiu: outro erro
    depois dele não traz o valor de volta. Chave com `[` não é walk."""
    # ponytail: o `desmentido` vive só na memória; se o agente reinicia bem entre o vazio e o outro erro, o valor antigo vale por até um
    # dia. Se incomodar, vai para o SQLite, ao lado das coletas vazias.
    velho = str(item.get("lastclock") or "0")
    if str(item.get("state")) != "1" or "[" in item["key_"]:
        return item
    if _SEM_OID.match(item.get("error") or ""):
        return {**item, "state": "0", "lastvalue": "", "lastclock": str(agora) if vivo else velho, "desmentido": velho}
    return {**item, "lastvalue": "", "desmentido": velho} if desmentido == velho else item


def _problemas_e_proxies(api) -> tuple[list, list]:
    problemas = api.chamar("trigger.get", {
        "output": ["triggerid", "description", "priority", "value", "lastchange"],  # o último, para a hora da queda (RD-24)
        "only_true": True, "monitored": True, "skipDependent": True, "min_severity": 3,
        "selectHosts": ["hostid"],
    })
    proxies = api.chamar("proxy.get", {"output": ["proxyid", "name", "state"]})
    return problemas, proxies


def ler_estrutura(api, cfg, anterior: Leitura | None = None) -> Leitura:
    """Ciclo de 15 min: hosts, mapas e todos os itens. Já traz o estado junto. A leitura anterior só serve ao `_walk_vazio`."""
    hosts = api.chamar("host.get", {
        "output": ["hostid", "host", "name", "status", "proxyid", "proxy_groupid", "assigned_proxyid", "monitored_by"],
        "filter": {"status": 0},
        "selectInterfaces": ["interfaceid", "type", "ip", "available", "main"],
        "selectParentTemplates": ["name"],
        "selectTags": ["tag", "value"],
    })
    mapas = api.chamar("map.get", {
        "output": ["sysmapid", "name"],
        "selectSelements": ["selementid", "elementtype", "elements"],
        "selectLinks": ["linkid", "selementid1", "selementid2", "label"],
    })
    vivos = {(h["hostid"], i.get("interfaceid")) for h in hosts for i in h.get("interfaces") or []
             if (str(i.get("type")), str(i.get("available"))) == ("2", "1")}
    desmentidos = {i["itemid"]: i["desmentido"] for i in (anterior.itens if anterior else ()) if "desmentido" in i}
    itens = [_walk_vazio(i, (i["hostid"], i.get("interfaceid")) in vivos, api.agora(), desmentidos.get(i["itemid"]))
             for i in _itens(api, [h["hostid"] for h in hosts], (*CHAVES_PING, *cfg.chaves_status, *CHAVES_VIZINHANCA), _CAMPOS_ITEM)]
    problemas, proxies = _problemas_e_proxies(api)
    # No Zabbix 8.0 o usuário só recebe os proxies liberados ao grupo dele, sem erro: sem este aviso ninguém saberia por que faltam.
    faltam = {provas.no_gerencia(h) for h in hosts} - {"servidor", *(f"proxy:{p['proxyid']}" for p in proxies)}
    if faltam:
        log.warning("proxies que medem hosts e não vieram em proxy.get: %d. Confira a lista de acesso a proxies do grupo do usuário do token",
                    len(faltam))
    # Template também tem permissão, no 7.0 e no 8.0: sem ela a escada não sabe o fabricante de ninguém.
    if hosts and not any(h.get("parentTemplates") for h in hosts):
        log.warning("nenhum host mostra o template dele. O grupo do usuário do token precisa de leitura também nos grupos de templates")
    return Leitura(hosts, itens, mapas, proxies, problemas, api.agora(), time.time())


def ler_estado(api, cfg, anterior: Leitura) -> Leitura:
    """Ciclo de 60 s (RF-05): só icmpping, status de porta, problemas e proxies."""
    novos = {i["itemid"]: i for i in _itens(api, [h["hostid"] for h in anterior.hosts],
                                            (*CHAVES_PING, *cfg.chaves_status),
                                            ["itemid", "lastvalue", "lastclock", "state"])}
    itens = [{**i, **novos[i["itemid"]]} if i["itemid"] in novos else i for i in anterior.itens]
    problemas, proxies = _problemas_e_proxies(api)
    return replace(anterior, itens=itens, problemas=problemas, proxies=proxies,
                   agora=api.agora(), lido_em=time.time())


class Coletor:
    """Guarda a última leitura boa (RF-06) e escolhe o ritmo: estrutura quando vence, senão estado."""

    def __init__(self, api, cfg, relogio=time.monotonic, ciclo=None):
        self.leitura: Leitura | None = None
        self.resultado = None  # o que o funil (correlação e estado) tirou da última leitura boa
        self._api, self._cfg, self._relogio = api, cfg, relogio
        self.api = api  # a conversa procura item por ele (feature 015)
        self._ciclo = ciclo  # ciclo(leitura, refazer) → resultado; refazer = a estrutura acabou de ser lida
        self._proxima_estrutura = 0.0
        self._trava = threading.Lock()  # o funil roda em uma linha de execução por vez: a do laço ou a do HTTP

    def passo(self) -> bool:
        inicio = self._relogio()
        refazer = self.leitura is None or inicio >= self._proxima_estrutura
        try:
            if refazer:
                nova = ler_estrutura(self._api, self._cfg, self.leitura)
                self._proxima_estrutura = inicio + self._cfg.ciclo_estrutura_s
                log.info("estrutura lida em %.1f s: %d hosts, %d itens, %d mapas, %d proxies",
                         self._relogio() - inicio, len(nova.hosts), len(nova.itens), len(nova.mapas), len(nova.proxies))
            else:
                nova = ler_estado(self._api, self._cfg, self.leitura)
        except Exception as e:  # qualquer falha mantém a leitura anterior; o processo não morre
            log.warning("leitura falhou, a anterior continua valendo: %s", e)
            return False
        with self._trava:
            return self._funil(nova, refazer)

    def refazer(self) -> bool:
        """Feature 006: a mesa acabou de gravar uma decisão, ou de guardar ou apagar um mapa. O funil roda de novo já,
        com a leitura que há e sem ir ao Zabbix: o mapa busca os dados assim que a mesa responde, e não pode receber
        o resultado de antes da decisão. Se falhar, vale o ciclo seguinte, como sempre."""
        with self._trava:  # a leitura é a de dentro da trava: a do laço pode ter acabado de trocar
            return self.leitura is not None and self._funil(self.leitura, False)

    def _funil(self, leitura, refazer: bool) -> bool:
        resultado = self.resultado
        if self._ciclo:
            try:
                resultado = self._ciclo(leitura, refazer)
            except Exception as e:  # o texto do erro pode trazer nome vindo da rede (RD-26): só o tipo e o lugar
                onde = traceback.extract_tb(e.__traceback__)[-1]
                log.error("correlação falhou (%s em %s:%d), o resultado anterior continua valendo",
                          type(e).__name__, os.path.basename(onde.filename), onde.lineno)
                return False
        # troca de referência: o HTTP nunca vê leitura nem resultado pela metade
        self.leitura, self.resultado = leitura, resultado
        return True
