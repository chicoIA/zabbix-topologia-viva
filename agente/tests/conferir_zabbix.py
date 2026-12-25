#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Confere o módulo pela web no Zabbix de TESTE: página, dados, permissão, mesa, escada e configuração (feature 008).

Entra como Super Admin e como o usuário restrito do preparar_zabbix.py, que já tem de ter rodado. O mesmo roteiro vale no 7.0 e
no 8.0. Com --saida, grava as respostas com nomes no lugar dos ids: `diff` entre as duas versões mostra o que muda.

Uso: python3 agente/tests/conferir_zabbix.py [--url http://127.0.0.1:8085] [--saida ARQUIVO]
"""
import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import urlparse

import preparar_zabbix as preparo

OCULTO = "TETA"  # pedaço do nome do host que o restrito não enxerga
MODULO = "modules/network_topology/"
ARQUIVOS = {"topologia-viva.css", "nt-assign-guard.js", "cytoscape.min.js", "nt-viva.js"}  # os que a página não vive sem
# Aviso do PHP na página: o Zabbix o mostra com a pilha, `… [zabbix.php:8 → … arquivo.php:1]`; o PHP, em negrito.
AVISO = re.compile(r"\.php:\d+\]|System error occurred|<b>(?:Warning|Notice|Deprecated|Fatal error)</b>:")


class Sessao:
    """Uma sessão de navegador, sem navegador."""

    def __init__(self, base: str, usuario: str, senha: str):
        self.base = base.rstrip("/") + "/"
        self._abrir = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar())).open
        self.pedir("index.php", {"name": usuario, "password": senha, "enter": "Sign in"})

    def pedir(self, caminho: str, dados=None):
        """(status, texto). A pausa respeita o limite de pedidos por usuário do módulo."""
        time.sleep(0.4)
        corpo = urllib.parse.urlencode(dados).encode() if dados is not None else None
        try:
            with self._abrir(self.base + caminho, corpo, timeout=30) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def dados(self, **consulta):
        return json.loads(self.pedir("zabbix.php?" + urllib.parse.urlencode({"action": "topologia.viva.dados", **consulta}))[1])

    def pagina(self):
        status, texto = self.pedir("zabbix.php?action=topologia.viva.view")
        m = re.search(r'<script type="application/json" id="tv-config">(.*?)</script>', texto, re.S)
        return status, texto, json.loads(m.group(1)) if m else {}


class Placar:
    def __init__(self):
        self.falhas = 0

    def __call__(self, o_que: str, certo, detalhe=""):
        self.falhas += not certo
        print(("  ok    " if certo else "  FALHA ") + o_que + ("" if certo else f"  → {str(detalhe)[:300]}"))


def conferir_mapas(mapas: list, nos: list, abrir, sup: bool, checar) -> None:
    """RD-30: só há mapa com motivo. Na amostra, o do Zabbix e os que a tag `tv:mapa` dos hosts pede: nenhum automático. O restrito
    vê o mapa de tag só com os hosts dele. `nos` são os hosts da topologia do usuário, e `abrir(id)` devolve o recorte do mapa."""
    automaticos = [m["nome"] for m in mapas if m.get("origem") not in ("zabbix", "tag", "manual", "ia")
                   or m["nome"].startswith(("Vizinhança de", "Só gerência"))]
    checar('nenhum mapa automático ("Vizinhança de", "Só gerência")', not automaticos, automaticos)
    # O que o agente manda só para o filtro de permissão (`tag_em`, `ausentes`) não chega à página.
    a_mais = sorted({campo for m in mapas for campo in m} - {"id", "nome", "origem", "hosts", "estado"})
    checar("mapa só com os campos da página", not a_mais, a_mais)
    esperados = {}  # nome do mapa → nomes dos hosts que este usuário enxerga nele
    for h in json.loads(preparo.AMOSTRA.read_text(encoding="utf-8"))["host.get"]:
        for tag in h.get("tags") or []:
            if tag["tag"] == "tv:mapa" and (sup or h["host"] != preparo.HOST_OCULTO):
                esperados.setdefault(tag["value"], set()).add(h["name"])
    nome_de = {n["id"].partition(":")[2]: n["nome"] for n in nos}
    de_tag = {m["nome"]: m for m in mapas if m.get("origem") == "tag"}
    checar(f"mapas da tag tv:mapa: {len(esperados)}", esperados and set(de_tag) == set(esperados), sorted(de_tag))
    for nome, hosts in sorted(esperados.items()):
        mapa = de_tag.get(nome, {})
        checar(f"mapa de tag {nome}: só com os {len(hosts)} hosts dele", {nome_de.get(h) for h in mapa.get("hosts", [])} == hosts, mapa)
        recorte = abrir(mapa.get("id", "")) if mapa else {}
        checar(f"mapa de tag {nome} abre", hosts <= {n["nome"] for n in recorte.get("nos", [])}, recorte.get("erro", recorte.get("mapa")))


def conferir(sessao: Sessao, sup: bool, versao: str, checar) -> dict:
    """O roteiro de um usuário. Devolve o que as rotas responderam."""
    # No 8.0 o proxy tem permissão, e o grupo do restrito nasce sem acesso a nenhum. No 7.0 todos os usuários veem todos.
    sem_acesso = set() if sup or versao.startswith("7.") else {
        p["name"] for p in json.loads(preparo.AMOSTRA.read_text(encoding="utf-8"))["proxy.get"]}

    def limpo(valor) -> bool:
        """Nada do que o usuário não enxerga: nem o host oculto, nem o nome de proxy sem acesso."""
        texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)
        return sup or not (OCULTO in texto or any(p in texto for p in sem_acesso))

    print("\nSuper Admin" if sup else "\nrestrito")
    r = {}

    status, pagina, config = sessao.pagina()
    checar("página abre", status == 200 and 'id="tv-raiz"' in pagina, status)
    checar("página sem aviso do PHP", not AVISO.search(pagina), AVISO.findall(pagina))
    checar("item no menu", "action=topologia.viva.view" in pagina.partition('id="tv-raiz"')[0])
    checar("token da configuração só para o Super Admin", bool(config.get("csrf", {}).get("config")) == sup, config.get("csrf", {}).keys())
    pedidos = {a.partition("?")[0].rpartition("/")[2]: a for a in re.findall(r'(?:src|href)="(' + MODULO + r'[^"]+)"', pagina)}
    checar("a página pede os quatro arquivos dela", ARQUIVOS <= set(pedidos), ARQUIVOS - set(pedidos))
    for nome, arquivo in pedidos.items():
        status, _ = sessao.pedir(html.unescape(arquivo))
        checar(f"arquivo {nome}", status == 200, status)

    topo = r["topologia"] = sessao.dados(recurso="topologia")
    nos = [n for n in topo.get("nos", []) if n["tipo"] == "host"]
    checar(f"topologia: {len(nos)} hosts, {len(topo.get('ligacoes', []))} ligações", nos and topo.get("ligacoes"), topo)
    checar("topologia só com o que ele enxerga", limpo(topo), "nome que não devia aparecer")
    if sem_acesso:
        checar("proxy sem acesso aparece sem nome", "proxy sem acesso" in json.dumps(topo, ensure_ascii=False))

    r["mapas"] = sessao.dados(recurso="mapas")
    mapas = r["mapas"].get("mapas", [])
    checar(f"mapas: {len(mapas)}", mapas and limpo(r["mapas"]), r["mapas"])
    # Em lista: dois mapas podem ter o mesmo nome (um de tag e um criado na página, por exemplo).
    r["cada_mapa"] = [{"nome": m["nome"], **sessao.dados(recurso="topologia", mapa=m["id"])} for m in mapas]
    checar("cada mapa abre", all(m.get("nos") and limpo(m) for m in r["cada_mapa"]),
           [m["nome"] for m in r["cada_mapa"] if not m.get("nos") or not limpo(m)])
    conferir_mapas(mapas, nos, lambda ident: sessao.dados(recurso="topologia", mapa=ident), sup, checar)

    centro = next(n for n in nos if n["nome"].startswith("10.1-"))
    r["vizinhanca"] = sessao.dados(recurso="vizinhanca", host=centro["id"].partition(":")[2], saltos=2)
    checar("vizinhança de um host", r["vizinhanca"].get("nos") and limpo(r["vizinhanca"]), r["vizinhanca"])
    ligacao = topo["ligacoes"][0]["id"]
    r["ligacao"] = sessao.dados(recurso="ligacao", id=ligacao)
    checar("ligação avulsa", r["ligacao"].get("id") == ligacao, r["ligacao"])
    # O id que o mapa automático do primeiro host tinha (`auto:<hostid>`) não existe mais (RD-30).
    for o_que, consulta in (("mapa", {"recurso": "topologia", "mapa": "tag:000000000000"}),
                            ("mapa automático", {"recurso": "topologia", "mapa": "auto:" + centro["id"].partition(":")[2]}),
                            ("host", {"recurso": "vizinhanca", "host": "999999"}),
                            ("ligação", {"recurso": "ligacao", "id": "lig:000000000000"})):
        checar(f"{o_que} que não existe: nao_encontrado", sessao.dados(**consulta).get("erro") == "nao_encontrado")

    def mesa(pedido: dict, csrf=None):
        status, texto = sessao.pedir("zabbix.php?action=topologia.viva.mesa",
                                     {"corpo": json.dumps(pedido), "nt_csrf": config["csrf"]["mesa"] if csrf is None else csrf})
        return status, json.loads(texto)

    r["mesa"] = {}
    for superficie in ("dossie", "fila", "conflito", "escada", "mapas"):
        status, resposta = mesa({"abrir": superficie, **({"alvo": ligacao} if superficie == "dossie" else {})})
        r["mesa"][superficie] = resposta
        if sup or superficie == "dossie":
            checar(f"mesa abre {superficie}", status == 200 and isinstance(resposta, list) and limpo(resposta), (status, resposta))
        else:
            checar(f"mesa recusa {superficie}", status == 403 and resposta.get("erro") == "proibido", (status, resposta))
    checar("mesa recusa token CSRF errado", mesa({"abrir": "dossie", "alvo": ligacao}, "x")[1].get("erro") == "pedido_invalido")

    r["coleta"] = json.loads(sessao.pedir("zabbix.php?action=topologia.viva.coleta")[1])
    checar("escada" if sup else "escada: nao_encontrado", r["coleta"].get("degraus") if sup else r["coleta"].get("erro") == "nao_encontrado", r["coleta"])

    status, texto = sessao.pedir("zabbix.php?action=topologia.viva.config")
    if sup:
        r["config"] = json.loads(texto)
        checar("configuração sem devolver o token", r["config"] == {"url": preparo.AGENTE_URL, "tem_token": True}, r["config"])
        teste = json.loads(sessao.pedir("zabbix.php?action=topologia.viva.config", {
            "url": preparo.AGENTE_URL, "token": "", "testar": "1", "nt_csrf": config["csrf"]["config"]})[1])
        checar("teste de conexão com o agente", teste.get("ok") is True, teste)
    else:
        checar("configuração recusada", "tem_token" not in texto and preparo.AGENTE_URL not in texto, texto[:200])
    return r


def nomear(respostas: dict, api: preparo.Api) -> str:
    """As respostas em texto, sem o que muda de uma instalação para outra: ids, horas e a ordem que depende deles."""
    texto = json.dumps(respostas, ensure_ascii=False)
    for metodo, chave, nome, tipo in (("host.get", "hostid", "host", "host"), ("proxy.get", "proxyid", "name", "proxy")):
        for o in api.chamar(metodo, {"output": [chave, nome]}):
            texto = re.sub(rf'(?<=[":]){tipo}:{o[chave]}(?=["|])', f"{tipo}:{o[nome]}", texto)
            if tipo == "host":  # o hostid sozinho, nas listas de hosts, e no id do segmento
                texto = re.sub(rf'(?<=[":]){o[chave]}(?=[":])', o[nome], texto)

    def ordenar(v):
        if isinstance(v, dict):
            return {k: ordenar(x) for k, x in sorted(v.items()) if k not in ("gerado_em", "timestamp")}
        if isinstance(v, list):
            return sorted((ordenar(x) for x in v), key=lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True))
        return v
    return json.dumps(ordenar(json.loads(re.sub(r"lig:[0-9a-f]{12}", "lig:", texto))), ensure_ascii=False, indent=1)


def main() -> int:
    opcoes = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opcoes.add_argument("--url", default="http://127.0.0.1:8085")
    opcoes.add_argument("--saida", type=Path)
    o = opcoes.parse_args()
    if urlparse(o.url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("este script só roda contra o Zabbix de teste local (127.0.0.1)")

    checar, api = Placar(), preparo.Api(o.url)
    api.entrar()
    versao = api.chamar("apiinfo.version")
    print("Zabbix de teste:", versao)
    respostas = {"super": conferir(Sessao(o.url, preparo.ADMIN, preparo.SENHA_ADMIN), True, versao, checar),
                 "restrito": conferir(Sessao(o.url, preparo.RESTRITO, preparo.SENHA_RESTRITO), False, versao, checar)}
    if o.saida:
        o.saida.write_text(nomear(respostas, api), encoding="utf-8")
    print(f"\n{checar.falhas} falha(s)")
    return 1 if checar.falhas else 0


if __name__ == "__main__":
    sys.exit(main())
