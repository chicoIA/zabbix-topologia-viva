#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Confere a coleta no Zabbix de TESTE (feature 008): importa os templates do repositório, faz o Zabbix coletar de equipamentos SNMP de
mentira (snmp_de_mentira.py) e lê o resultado com o código do agente, pela API, com o usuário que o agente/README.md manda criar.

O mesmo roteiro e a mesma escada valem no 7.0 e no 8.0. Leva uns dois minutos. Pode rodar várias vezes.

Uso: python3 agente/tests/conferir_coleta.py [--url http://127.0.0.1:8085]
"""
import argparse
import logging
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

RAIZ = Path(__file__).parents[2]
sys.path[:0] = [str(RAIZ), str(Path(__file__).parent)]
import preparar_zabbix as preparo  # noqa: E402
from agente import banco, coleta, config, servidor, zabbix  # noqa: E402
from conferir_zabbix import Placar  # noqa: E402

METODOS = ["host.get", "item.get", "map.get", "proxy.get", "trigger.get"]  # os cinco do agente/README.md
LEITOR, SENHA_LEITOR = "tv-agente", "Topologia-Viva-teste-2"  # só no Zabbix descartável
SNMP = "TV Vizinhanca por SNMP"
# host → (template, fabricante, comunidade, versão do SNMP, comunidade na segunda coleta, degrau no fim; None = tem vizinho, medido
# agora ou lembrado)
HOSTS = {
    "COL-MIKROTIK": (SNMP + " MikroTik", "MikroTik", "mikrotik", 2, None, None),
    "COL-HUAWEI": (SNMP, "Huawei", "huawei", 2, None, None),
    "COL-DATACOM": (SNMP + " Datacom", "Datacom", "datacom", 2, None, None),
    "COL-SEM-MIB": (SNMP, "Huawei", "sem-mib", 2, None, "liberar_mib"),
    "COL-SOZINHO": (SNMP, "Huawei", "sozinho", 2, None, "outra_ponta"),
    "COL-HUAWEI-V1": (SNMP, "Huawei", "huawei", 1, None, None),
    "COL-SEM-MIB-V1": (SNMP, "Huawei", "sem-mib", 1, None, "liberar_mib"),
    "COL-ESVAZIA": (SNMP, "Huawei", "huawei", 2, "sozinho", None),  # tinha vizinho, e a tabela esvaziou
    "COL-MUDO": (SNMP, "Huawei", "mudo", 2, None, "ssh"),  # não responde: a escada manda para o SSH
}
VEEM = ("COL-MIKROTIK", "COL-HUAWEI", "COL-DATACOM", "COL-HUAWEI-V1")  # a própria coleta deles tem de trazer o vizinho


def importar(api, checar):
    regra = {"createMissing": True, "updateExisting": True}
    for arquivo in sorted((RAIZ / "templates").glob("*.yaml")):
        try:
            certo = api.chamar("configuration.import", {
                "format": "yaml", "source": arquivo.read_text(encoding="utf-8"),
                "rules": {"template_groups": regra, "templates": regra, "items": regra, "valueMaps": regra, "triggers": regra,
                          "discoveryRules": regra, "graphs": regra, "templateDashboards": regra, "templateLinkage": {"createMissing": True}}})
        except RuntimeError as e:
            certo = str(e)
        checar(f"importa {arquivo.name}", certo is True, certo)


def preparar_hosts(api) -> dict:
    grupo = preparo.um(api, "hostgroup.get", {"name": "TV Coleta"}, "hostgroup.create", {"name": "TV Coleta"}, "groupid")
    grupo_t = preparo.um(api, "templategroup.get", {"name": "TV Coleta"}, "templategroup.create", {"name": "TV Coleta"}, "groupid")
    ids = {}
    for host, (template, fabricante, comunidade, versao, _, _) in HOSTS.items():
        # A escada lê o fabricante no nome de um template: um vazio, com o nome dele.
        marca = preparo.um(api, "template.get", {"host": "Teste " + fabricante}, "template.create",
                           {"host": "Teste " + fabricante, "groups": [{"groupid": grupo_t}]}, "templateid")
        nosso = api.chamar("template.get", {"output": ["templateid"], "filter": {"host": template}})[0]["templateid"]
        velho = api.chamar("host.get", {"output": ["hostid"], "filter": {"host": host}})
        if velho:  # começa do zero: valor antigo faria a prova mentir
            api.chamar("host.delete", [velho[0]["hostid"]])
        ids[host] = api.chamar("host.create", {
            "host": host, "groups": [{"groupid": grupo}], "templates": [{"templateid": marca}, {"templateid": nosso}],
            "interfaces": [{"type": 2, "main": 1, "useip": 0, "ip": "", "dns": "snmp", "port": "1161",
                            "details": {"version": versao, "bulk": 1, "community": comunidade}}]})["hostids"][0]
    return ids


def itens(api, ids) -> list:
    return api.chamar("item.get", {"output": ["itemid", "hostid", "key_", "state", "error", "lastvalue", "lastclock"],
                                   "hostids": list(ids.values()), "search": {"key_": "tv."}, "startSearch": True})


def coletar(api, ids, feito, limite_s=100):
    """Manda o Zabbix coletar agora e espera `feito(itens)`."""
    api.chamar("task.create", [{"type": 6, "request": {"itemid": i["itemid"]}} for i in itens(api, ids)])
    fim = time.time() + limite_s
    while not feito(itens(api, ids)):
        if time.time() > fim:
            return False
        time.sleep(2)
    return True


def trocar(api, hostid: str, versao: int, comunidade: str):
    """O host passa a falar com outro equipamento de mentira."""
    interface = api.chamar("hostinterface.get", {"output": "extend", "hostids": hostid})[0]
    api.chamar("host.update", {"hostid": hostid, "interfaces": [  # o hostinterface.update não existe mais no 8.0
        {**{k: interface[k] for k in ("interfaceid", "type", "main", "useip", "ip", "dns", "port")},
         "details": {"version": versao, "bulk": 1, "community": comunidade}}]})


def criar_leitor(api, versao: str) -> str:
    """O usuário do agente, como o agente/README.md manda. Devolve o token."""
    grupos = [preparo.um(api, "hostgroup.get", {"name": n}, "", {}, "groupid") for n in ("TV Coleta", "TV Teste")]
    papel = preparo.um(api, "role.get", {"name": "TV Agente"}, "role.create", {
        "name": "TV Agente", "type": 1, "rules": {"api.access": 1, "api.mode": 1, "api": METODOS}}, "roleid")
    grupo = preparo.um(api, "usergroup.get", {"name": "TV Agente"}, "usergroup.create",
                       {"name": "TV Agente", "hostgroup_rights": [{"id": g, "permission": 2} for g in grupos]}, "usrgrpid")
    api.chamar("usergroup.update", {"usrgrpid": grupo, "templategroup_rights": [
        {"id": g["groupid"], "permission": 2} for g in api.chamar("templategroup.get", {"output": ["groupid"]})]})
    if not versao.startswith("7."):  # Proxy access list → Deny list, sem nada selecionado
        api.chamar("usergroup.update", {"usrgrpid": grupo, "proxy_mode": 0, "proxies": [], "proxy_group_mode": 0, "proxy_groups": []})
    usuario = preparo.um(api, "user.get", {"username": LEITOR}, "user.create", {
        "username": LEITOR, "passwd": SENHA_LEITOR, "roleid": papel, "usrgrps": [{"usrgrpid": grupo}]}, "userid")
    token = preparo.um(api, "token.get", {"name": "TV Agente"}, "token.create", {"name": "TV Agente", "userid": usuario}, "tokenid")
    return api.chamar("token.generate", [token])[0]["token"]


def main() -> int:
    opcoes = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opcoes.add_argument("--url", default="http://127.0.0.1:8085")
    url = opcoes.parse_args().url
    if urlparse(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("este script só roda contra o Zabbix de teste local (127.0.0.1)")
    logging.basicConfig(level=logging.WARNING, format="  log do agente: %(message)s")
    checar, api = Placar(), preparo.Api(url)
    versao = api.esperar()
    print("Zabbix de teste:", versao, "\n\nTemplates")
    api.entrar()
    importar(api, checar)

    print("\nColeta")
    ids = preparar_hosts(api)
    vivos = {h for n, h in ids.items() if n != "COL-MUDO"}
    respondeu = lambda i: i["state"] == "1" or i["lastclock"] != "0"  # noqa: E731
    checar("primeira coleta", coletar(api, ids, lambda li: li and all(respondeu(i) for i in li if i["hostid"] in vivos)))

    # O agente só conta a coleta vazia do 8.0 como coleta de agora se a interface SNMP do host responde (`zabbix._walk_vazio`), e o
    # Zabbix marca a interface um pouco depois da primeira resposta. Com a máquina carregada a leitura chegava antes, e a escada
    # ficava em `aguardar_coleta`.
    def interfaces_no_ar() -> bool:
        hosts = api.chamar("host.get", {"hostids": sorted(vivos), "output": ["hostid"], "selectInterfaces": ["type", "available"]})
        return all(str(i["available"]) == "1" for h in hosts for i in h["interfaces"] if str(i["type"]) == "2")
    fim = time.time() + 100
    while not interfaces_no_ar() and time.time() < fim:
        time.sleep(2)
    checar("interfaces SNMP no ar", interfaces_no_ar())

    token = criar_leitor(api, versao)
    cfg = config.carregar({"ZABBIX_URL": url, "ZABBIX_TOKEN": token, "AGENTE_TOKEN": "x" * 24, "IA_PROVEDOR": "nenhum"})
    leitor, ciclo = zabbix.Zabbix(cfg.zabbix_url, token), servidor.Ciclo(banco.abrir(":memory:"))
    leitura1 = zabbix.ler_estrutura(leitor, cfg)
    ciclo(leitura1, True)

    for host, (_, _, _, v, depois, _) in HOSTS.items():
        if depois:
            trocar(api, ids[host], v, depois)
    time.sleep(15)  # o servidor relê a configuração a cada 10 s
    antes, inicio = {i["itemid"]: i for i in itens(api, ids)}, time.time()
    # O item que não traz nada no 8.0 não muda na API: não há como ver que a segunda coleta dele terminou. Espera pelos outros.
    novo = lambda i: i["lastclock"] != antes[i["itemid"]]["lastclock"] or i["state"] == "1"  # noqa: E731
    checar("segunda coleta", coletar(api, ids, lambda li: time.time() > inicio + 15 and all(novo(i) for i in li if i["hostid"] in vivos)))

    nome = {h: n for n, h in ids.items()}
    lidos = {(nome[i["hostid"]], i["key_"]): i for i in itens(api, ids)}
    for (host, chave), i in sorted(lidos.items()):
        print(f"    {host:14} {chave:17} state {i['state']}  {len(i['lastvalue']):4} letras  "
              f"{'com' if i['lastclock'] != '0' else 'sem'} hora  {i['error'].partition(chr(10))[0][:100]}")
    # Em SNMPv1, o walk que chega ao fim da MIB do equipamento falha: é o tv.if.walk, o último ramo destes (tv_vizinhanca_snmp.yaml).
    ruins = [k for k, i in lidos.items() if k[1] in ("tv.ip.walk", "tv.if.walk") and k[0] != "COL-MUDO"
             and not (k[1] == "tv.if.walk" and HOSTS[k[0]][3] == 1) and (i["state"] == "1" or not i["lastvalue"])]
    checar("IPs e nomes de interface coletados", not ruins, ruins)

    print("\nO agente lendo pela API")
    leitor.agora = lambda: int(time.time()) + 3600  # a segunda coleta de verdade viria uma hora depois
    leitura = zabbix.ler_estrutura(leitor, cfg)
    resultado = ciclo(leitura, True)
    checar(f"proxies: {len(leitura.proxies)}", len(leitura.proxies) == 2, leitura.proxies)
    tabela = lambda x: [i["lastvalue"] for i in x.itens if i["hostid"] == ids["COL-ESVAZIA"] and i["key_"] == "tv.lldp.rem.walk"]  # noqa: E731
    checar("COL-ESVAZIA: a tabela antiga não conta", tabela(leitura) == [""], tabela(leitura))
    degraus = {d["nome"]: d["degrau"] for d in coleta.resposta(resultado, leitura, ciclo.vazias)["degraus"]}
    for host, (*_, esperado) in HOSTS.items():
        checar(f"{host}: {degraus.get(host) or 'vizinho medido'}", degraus.get(host) == esperado, f"esperado {esperado}")
    veem = {p["de"].partition(":")[2] for l in resultado.ligacoes for p in l["provas"] if p["fonte"] == "lldp"}
    checar("quem tem vizinho o viu na própria coleta", all(ids[h] in veem for h in VEEM), [h for h in VEEM if ids[h] not in veem])
    pares = sorted(tuple(sorted(nome.get(l[p].partition(":")[2], l[p]) for p in "ab")) + (l["porta_a"], l["porta_b"])
                   for l in resultado.ligacoes if any(p["fonte"] == "lldp" for p in l["provas"]) and l["a"].partition(":")[2] in nome)
    print("    ligações por LLDP:", *pares, sep="\n      ")

    # A tabela esvaziou, e a coleta seguinte falha no meio: no 8.0 o item continua com a tabela antiga.
    trocar(api, ids["COL-ESVAZIA"], 2, "parcial")
    time.sleep(12)
    so_ele = {"COL-ESVAZIA": ids["COL-ESVAZIA"]}
    checar("coleta que falha no meio", coletar(api, so_ele, lambda li: any("partial data" in i["error"] for i in li)))
    depois = tabela(zabbix.ler_estrutura(leitor, cfg, leitura))
    checar("COL-ESVAZIA: a falha não traz a tabela antiga de volta", depois == [""], depois)
    print(f"\n{checar.falhas} falha(s)")
    return 1 if checar.falhas else 0


if __name__ == "__main__":
    sys.exit(main())
