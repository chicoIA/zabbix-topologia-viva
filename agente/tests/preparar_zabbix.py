#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Prepara o Zabbix de TESTE (containers de docker-compose.teste.yml) para a Topologia Viva.

Cria os 14 hosts fictícios, gera a amostra com os hostids reais deste Zabbix, habilita o módulo,
aponta o módulo para o agente e cria os usuários dos cenários de permissão: o restrito, que só vê parte da rede; o operador, que vê
a mesma parte e está no grupo que vai corrigir; e o negado, com o módulo negado no papel. O módulo segue a ordem do guia
(docs/INSTALACAO.md): registrar desligado, negar no papel e só então ligar.
Pode rodar várias vezes. Recusa qualquer endereço que não seja local: nunca vai à produção.

Uso: python3 agente/tests/preparar_zabbix.py [--url http://127.0.0.1:8085], ou :8088 no Zabbix 8.0 (zabbix8.env)
"""
import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

AQUI = Path(__file__).parent
AMOSTRA = AQUI / "fixtures" / "zabbix-amostra.json"

# Valores de teste, válidos só nos containers descartáveis.
ADMIN, SENHA_ADMIN = "Admin", "zabbix"  # padrão da imagem do Zabbix
RESTRITO, SENHA_RESTRITO = "tv-restrito", "Topologia-Viva-teste-1"
OPERADOR, NEGADO = "tv-operador", "tv-negado"  # a mesma senha do restrito
GRUPO_OPERADOR, PAPEL_NEGADO = "TV Teste Operadores", "TV Teste Sem módulo"
HOST_OCULTO = "10.11-SWT-TETA"  # o restrito e o operador não enxergam este
POR_TAG = {"10.1-CRS-POP-ALFA": "Centro", "10.2-RB-POP-BETA": "Centro", "10.4-SWT-DELTA": "Norte", HOST_OCULTO: "Norte"}  # a tag `pop` de cada um
AGENTE_URL, AGENTE_TOKEN = "http://agente:8090", "token-de-teste-somente-local-0000"
MODULO = "topologia_viva"


# Feature 015: as portas com tráfego, cada uma com os itens nomeados de um jeito. (host, porta) → [(chave, nome, unidade, papel)]. O
# valor de cada papel, a cada segundo do relógio, é `VALORES`; `contador` e `erros` só sobem, como no equipamento: a página acha a taxa.
TRAFEGO = {
    ("10.1-CRS-POP-ALFA", "sfp-sfpplus2"): [  # o nome da porta na chave, e a descrição da interface que diz "IN"
        ("snmp.net.in.if[sfp-sfpplus2]", "Interface sfp-sfpplus2 (IN-BETA) (entrada)", "bps", "entrada"),
        ("snmp.net.out.if[sfp-sfpplus2]", "Interface sfp-sfpplus2 (IN-BETA) (saída)", "bps", "saida"),
        ("snmp.net.in.erros.if[sfp-sfpplus2]", "Interface sfp-sfpplus2 (IN-BETA) (erros entrada)", "", "erros"),
        ("net.if.speed[sfp-sfpplus2]", "Interface sfp-sfpplus2 (IN-BETA) (Speed)", "bps", "velocidade")],
    ("10.2-RB-POP-BETA", "sfp-sfpplus1"): [  # como os modelos oficiais: a porta só aparece no nome do item
        ("net.if.in[ifHCInOctets.2]", "Interface sfp-sfpplus1(ALFA): Bits received", "bps", "entrada"),
        ("net.if.out[ifHCOutOctets.2]", "Interface sfp-sfpplus1(ALFA): Bits sent", "bps", "saida"),
        ("net.if.in[ifHCInOctets.3]", "Interface sfp-sfpplus10(OUTRA): Bits received", "bps", "contador")],
    ("10.3-SWT-GAMA", "Eth-Trunk1"): [  # o contador cru, em bytes
        ("port.octets.receive[\"Eth-Trunk1\"]", "Eth-Trunk1 octets", "", "contador"),
        ("port.octets.transmit[\"Eth-Trunk1\"]", "Eth-Trunk1 octets", "", "contador")],
    ("10.4-SWT-DELTA", "lag-1"): [  # nada diz o que é: só uma pessoa sabe
        ("wan.a[lag-1]", "WAN A lag-1", "", "contador"), ("wan.b[lag-1]", "WAN B lag-1", "", "contador"), ("wan.a[lag-2]", "WAN A lag-2", "", "contador")],
    (HOST_OCULTO, "ether1"): [("net.if.in[ether1]", "Interface ether1: Bits received", "bps", "entrada")],
}
VALORES = {"entrada": lambda t: 400_000_000, "saida": lambda t: 90_000_000, "contador": lambda t: t * 1000, "erros": lambda t: t // 60,
           "velocidade": lambda t: 10_000_000_000}
LEITURAS = 60  # uma por minuto, a última agora


class Api:
    def __init__(self, url: str):
        self._url, self._token = url.rstrip("/") + "/api_jsonrpc.php", None

    def chamar(self, metodo: str, params=None):
        cabecalhos = {"Content-Type": "application/json-rpc"}
        if self._token and metodo != "apiinfo.version":
            cabecalhos["Authorization"] = f"Bearer {self._token}"
        corpo = json.dumps({"jsonrpc": "2.0", "method": metodo, "params": params or {}, "id": 1}).encode()
        with urllib.request.urlopen(urllib.request.Request(self._url, corpo, cabecalhos), timeout=30) as r:
            dados = json.load(r)
        if "error" in dados:
            raise RuntimeError(f"{metodo}: {dados['error'].get('data', dados['error'])}")
        return dados["result"]

    def esperar(self, limite_s=300):
        fim = time.time() + limite_s
        while True:
            try:
                return self.chamar("apiinfo.version")
            except Exception as e:  # o frontend demora a subir na primeira vez
                if time.time() > fim:
                    raise SystemExit(f"o Zabbix de teste não respondeu em {limite_s} s: {e}")
                time.sleep(5)

    def entrar(self):
        self._token = self.chamar("user.login", {"username": ADMIN, "password": SENHA_ADMIN})


def pasta(versao: str) -> Path:
    """A pasta do ambiente, com o sufixo do compose: os hostids e a CA não são os mesmos. Fora do 7.0 e do 8.0, `7.4` vira `-74`."""
    numero = ".".join(versao.split(".")[:2])
    sufixo = os.environ.get("TV_SUFIXO", {"7.0": "", "8.0": "-8"}.get(numero, "-" + numero.replace(".", "")))
    return AQUI / f".amostra-teste{sufixo}"


def um(api, metodo_get, filtro, metodo_create, novo, chave):
    """Devolve o id do objeto, criando se não existir."""
    achado = api.chamar(metodo_get, {"output": [chave], "filter": filtro})
    if achado:
        return achado[0][chave]
    return api.chamar(metodo_create, novo)[chave + "s"][0]


def negar(api, papel: str, modulo: str, liberado: int = 0) -> None:
    """Nega o módulo a um papel de usuário, ou o libera: o que se faz em Users → User roles, em Access to modules."""
    api.chamar("role.update", {"roleid": papel, "rules": {"modules": [{"moduleid": modulo, "status": liberado}]}})


def interface(original: dict) -> dict:
    base = {"type": int(original["type"]), "main": 1, "useip": 1, "ip": original["ip"], "dns": ""}
    if base["type"] == 2:  # SNMP
        return {**base, "port": "161", "details": {"version": 2, "bulk": 1, "community": "public"}}
    return {**base, "port": "10050"}


def gravar_trafego(api, limite_s=120) -> None:
    """Uma hora de leituras, até agora, em cada item de `TRAFEGO`. O servidor só as aceita depois de conhecer o item novo."""
    agora, fim = int(time.time()) // 60 * 60, time.time() + limite_s
    dados = [{"host": nome, "key": chave, "clock": t, "ns": 0, "value": str(VALORES[papel](t))}
             for (nome, _), itens in TRAFEGO.items() for chave, _, _, papel in itens for t in range(agora - 60 * (LEITURAS - 1), agora + 1, 60)]
    while True:
        faltou = [d for d, r in zip(dados, api.chamar("history.push", dados)["data"], strict=True) if "error" in r]
        if not faltou:
            return
        if time.time() > fim:
            raise SystemExit(f"o Zabbix de teste não aceitou {len(faltou)} leituras de tráfego")
        dados = faltou
        time.sleep(5)


def main() -> int:
    opcoes = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opcoes.add_argument("--url", default="http://127.0.0.1:8085")
    url = opcoes.parse_args().url
    if urlparse(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("este script só roda contra o Zabbix de teste local (127.0.0.1)")

    api = Api(url)
    versao = api.esperar()
    print("Zabbix de teste:", versao)
    saida = pasta(versao) / "zabbix-amostra.json"
    api.entrar()
    amostra = json.loads(AMOSTRA.read_text(encoding="utf-8"))

    todos = um(api, "hostgroup.get", {"name": "TV Teste"}, "hostgroup.create", {"name": "TV Teste"}, "groupid")
    visiveis = um(api, "hostgroup.get", {"name": "TV Teste Visíveis"}, "hostgroup.create",
                  {"name": "TV Teste Visíveis"}, "groupid")

    proxies = {}
    for p in amostra["proxy.get"]:
        proxies[p["proxyid"]] = um(api, "proxy.get", {"name": p["name"]}, "proxy.create",
                                   {"name": p["name"], "operating_mode": 0}, "proxyid")

    hosts = {}
    for h in amostra["host.get"]:
        grupos = [{"groupid": todos}] + ([] if h["host"] == HOST_OCULTO else [{"groupid": visiveis}])
        hosts[h["hostid"]] = um(api, "host.get", {"host": h["host"]}, "host.create", {
            "host": h["host"], "name": h["name"], "groups": grupos,
            "interfaces": [interface(i) for i in h["interfaces"]],
            "monitored_by": 1, "proxyid": proxies[h["proxyid"]],
        }, "hostid")
    print(f"hosts: {len(hosts)}, proxies: {len(proxies)}")

    por_nome = {h["host"]: hosts[h["hostid"]] for h in amostra["host.get"]}
    for (nome, _), itens in TRAFEGO.items():
        ja = {i["key_"] for i in api.chamar("item.get", {"output": ["key_"], "hostids": [por_nome[nome]]})}
        for chave, titulo, unidade, _ in itens:
            if chave not in ja:
                api.chamar("item.create", {"hostid": por_nome[nome], "name": titulo, "key_": chave, "units": unidade, "type": 2, "value_type": 3,
                                           "trapper_hosts": "0.0.0.0/0,::/0"})
    print("itens de tráfego:", sum(map(len, TRAFEGO.values())))

    # A amostra com os ids reais: é o que o agente lê e o que o filtro de permissão do PHP confere.
    for h in amostra["host.get"]:
        if h["host"] in POR_TAG:  # feature 014: uma tag comum do cadastro, para o mapa criado por tag
            h["tags"] = [*h.get("tags", []), {"tag": "pop", "value": POR_TAG[h["host"]]}]
        h["hostid"], h["proxyid"] = hosts[h["hostid"]], proxies[h["proxyid"]]
    for i in amostra["item.get"]:
        i["hostid"] = hosts[i["hostid"]]
    for m in amostra["map.get"]:
        for elemento in m["selements"]:
            for e in elemento["elements"]:
                e["hostid"] = hosts[e["hostid"]]
    for p in amostra["proxy.get"]:
        p["proxyid"] = proxies[p["proxyid"]]
    for t in amostra["trigger.get"]:
        for h in t["hosts"]:
            h["hostid"] = hosts[h["hostid"]]
    saida.parent.mkdir(exist_ok=True)
    saida.write_text(json.dumps(amostra, ensure_ascii=False, indent=1), encoding="utf-8")
    print("amostra gerada em", saida.relative_to(AQUI.parent.parent))
    print("  o agente lê a amostra ao subir: se ele já estava no ar, reinicie-o (docker compose … restart agente)")

    # A ordem do guia: registrado e ainda desligado, negado no papel, e só então ligado.
    achado = api.chamar("module.get", {"output": ["moduleid", "config"], "filter": {"id": MODULO}})
    modulo = achado[0]["moduleid"] if achado else api.chamar(
        "module.create", {"id": MODULO, "relative_path": f"modules/{MODULO}", "status": 0})["moduleids"][0]
    negado = um(api, "role.get", {"name": PAPEL_NEGADO}, "role.create", {"name": PAPEL_NEGADO, "type": 1}, "roleid")
    negar(api, negado, modulo)
    # Mesma chave que topology/ClienteAgente.php lê (CHAVE = 'topologia_viva'). Os grupos que corrigem moram nela: ficam como estão.
    atual = (achado[0].get("config") if achado else None) or {}
    nossa = atual.get("topologia_viva") if isinstance(atual, dict) else None
    api.chamar("module.update", {"moduleid": modulo, "status": 1, "config": {
        **(atual if isinstance(atual, dict) else {}),
        "topologia_viva": {**(nossa if isinstance(nossa, dict) else {}), "url": AGENTE_URL, "token": AGENTE_TOKEN}}})
    print("módulo negado no papel", PAPEL_NEGADO, "e só então habilitado, apontado para", AGENTE_URL)

    # `Guest role` e `User role` nascem com o módulo liberado: aqui ficam assim, para o restrito e o operador abrirem a página.
    for usuario, nome_do_grupo, papel in ((RESTRITO, "TV Teste Restritos", "1"), (OPERADOR, GRUPO_OPERADOR, "1"),
                                          (NEGADO, "TV Teste Restritos", negado)):
        grupo = um(api, "usergroup.get", {"name": nome_do_grupo}, "usergroup.create",
                   {"name": nome_do_grupo, "hostgroup_rights": [{"id": visiveis, "permission": 2}]}, "usrgrpid")
        um(api, "user.get", {"username": usuario}, "user.create",
           {"username": usuario, "passwd": SENHA_RESTRITO, "roleid": papel, "usrgrps": [{"usrgrpid": grupo}]}, "userid")
    print(f"usuários: {RESTRITO} e {OPERADOR} (não enxergam {HOST_OCULTO}) e {NEGADO} (sem o módulo); a senha está no topo deste script")
    gravar_trafego(api)
    print(f"tráfego: {LEITURAS} leituras de cada item, até agora")
    print("quem escolhe o grupo que corrige é o conferir_zabbix.py, pela página, como um Super Admin faria")
    return 0


if __name__ == "__main__":
    sys.exit(main())
