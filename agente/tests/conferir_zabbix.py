#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Confere o módulo pela web no Zabbix de TESTE: página, dados, permissão, mesa, conversa, escada e configuração (feature 008).

Entra como Super Admin e como o usuário restrito do preparar_zabbix.py, que já tem de ter rodado. O mesmo roteiro vale no 7.0 e
no 8.0. Com --saida, grava as respostas com nomes no lugar dos ids: `diff` entre as duas versões mostra o que muda.

Uso: python3 agente/tests/conferir_zabbix.py [--url http://127.0.0.1:8085] [--agente http://127.0.0.1:8095] [--saida ARQUIVO]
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
RADIO = {"10.7-AP-ETA", "10.8-CLI-ETA"}  # as pontas da ligação que o roteiro da conversa tira e devolve (feature 009)
MAPA_DO_ROTEIRO = "Roteiro conferir_zabbix"  # o mapa que o roteiro cria e apaga (feature 010)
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
    # O que o agente manda só para o filtro de permissão (`tag_em`, `ausentes`, `grafias`) não chega à página.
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


def acao_da_mesa(nome: str, contexto: dict) -> dict:
    """O pedido de uma ação da mesa, como a página o manda: o envelope `action` do A2UI 1.0 (catálogo, seção 6)."""
    return {"mensagem": {"version": "1.0", "action": {
        "name": nome, "surfaceId": "mesa", "sourceComponentId": "criar_mapa",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()), "context": contexto}}}


def conferir_mapa_criado(mesa, listar, abrir, hosts: list, checar) -> None:
    """RD-30, o mapa criado na página: `salvar_mapa` e `apagar_mapa` pelo portão de verdade, como o diálogo Criar mapa os
    manda. `mesa(pedido)` devolve (status, resposta); `listar()`, os mapas deste usuário; `abrir(id)`, o recorte. O mapa é
    apagado mesmo que uma conferência do meio quebre, e o que sobrou de uma execução interrompida sai antes: o roteiro
    não deixa nada no ambiente. Quem ele apaga é o id que o `salvar_mapa` devolveu: a lista é uma das coisas conferidas,
    e pode ser ela a quebrada."""
    def modelo(resposta) -> dict:
        telas = [e["createSurface"] for e in resposta if isinstance(e, dict) and "createSurface" in e] if isinstance(resposta, list) else []
        return (telas[0].get("dataModel") or {}) if telas else {}

    def do_roteiro() -> list:
        return [m for m in listar() if m.get("origem") == "manual" and m.get("nome") == MAPA_DO_ROTEIRO]

    def apagar(ident: str = "") -> list:
        """As respostas do `apagar_mapa`: primeiro para o id que o roteiro tem em mãos, que não depende da lista, e depois
        para o que ela ainda trouxer com o nome dele."""
        feitos = [mesa(acao_da_mesa("apagar_mapa", {"id": ident}))] if ident else []
        return feitos + [mesa(acao_da_mesa("apagar_mapa", {"id": m["id"]})) for m in do_roteiro()]

    apagar()
    salvo = ""
    try:
        status, resposta = mesa(acao_da_mesa("salvar_mapa", {"nome": MAPA_DO_ROTEIRO, "hosts": hosts}))
        salvo = modelo(resposta).get("salvo") or ""
        checar("mesa cria um mapa com dois hosts", status == 200 and re.fullmatch(r"manual:[0-9a-f]{12}", salvo), (status, resposta))
        criado = next((m for m in listar() if m.get("id") == salvo), {})
        checar("o mapa criado vem na lista, como manual e com os hosts dele",
               (criado.get("origem"), criado.get("nome"), sorted(criado.get("hosts", []))) == ("manual", MAPA_DO_ROTEIRO, sorted(hosts)), criado)
        recorte = abrir(salvo) if salvo else {}
        checar("o mapa criado abre", {f"host:{h}" for h in hosts} <= {n["id"] for n in recorte.get("nos", [])},
               recorte.get("erro", recorte.get("mapa")))
    finally:
        apagados = apagar(salvo)
    apagou = [status for status, _ in apagados] == [200] and modelo(apagados[0][1]).get("aviso", "").startswith("Mapa apagado")
    checar("mesa apaga o mapa criado", apagou, apagados)
    # Só com o `apagar_mapa` respondido: a lista que não traz o mapa e o recorte que não abre não provam que ele saiu.
    checar("o mapa apagado sai da lista e não abre mais",
           apagou and bool(salvo) and not do_roteiro() and abrir(salvo).get("erro") == "nao_encontrado", salvo)


def mcp(agente: str, token: str, metodo: str, params: dict | None = None):
    """Um pedido MCP direto ao agente, como o cliente de fora faz: (status, corpo). Status 0 é agente fora de alcance."""
    corpo = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params or {}}).encode()
    pedido = urllib.request.Request(agente.rstrip("/") + "/mcp", corpo, {"Content-Type": "application/json",
                                                                         "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(pedido, timeout=10) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")
    except OSError:
        return 0, None


def conferir(sessao: Sessao, sup: bool, versao: str, checar, agente: str, oculta: str | None = None) -> dict:
    """O roteiro de um usuário. Devolve o que as rotas responderam. `oculta` é o id de uma ligação que o restrito não enxerga."""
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
    checar("botão Criar mapa só para o Super Admin", config.get("criar_mapa") is sup, config.get("criar_mapa"))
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
    # Feature 010, o mapa criado na página: criar, ver na lista, abrir e apagar, pelo PHP de verdade.
    if sup:
        conferir_mapa_criado(mesa, lambda: sessao.dados(recurso="mapas").get("mapas", []),
                             lambda ident: sessao.dados(recurso="topologia", mapa=ident),
                             [n["id"].partition(":")[2] for n in nos[:2]], checar)
    else:  # com um host que não existe: nem com o portão quebrado sobraria mapa no ambiente
        status, resposta = mesa(acao_da_mesa("salvar_mapa", {"nome": MAPA_DO_ROTEIRO, "hosts": ["999999"]}))
        checar("mesa recusa criar mapa", status == 403 and resposta.get("erro") == "proibido", (status, resposta))

    # Feature 009, a conversa no mapa: as três ações pelos botões, sem IA, o confirmar, o desfazer e o cliente MCP.
    def conversa(pedido: dict, csrf=None):
        status, texto = sessao.pedir("zabbix.php?action=topologia.viva.conversa", {
            "corpo": json.dumps(pedido), "nt_csrf": config.get("csrf", {}).get("conversa", "") if csrf is None else csrf})
        return status, json.loads(texto)

    def acao(nome: str, **argumentos):
        """Um botão do painel: (status, estado, o texto que a ação pôs na conversa)."""
        status, estado = conversa({"tipo": "acao", "nome": nome, "argumentos": argumentos})
        return status, estado, (estado.get("mensagens") or [{}])[-1].get("texto", "")

    def no_mapa(ident: str) -> bool:
        return sessao.dados(recurso="ligacao", id=ident).get("id") == ident

    nomes = {n["id"]: n["nome"] for n in topo.get("nos", [])}
    radio = next((l["id"] for l in topo.get("ligacoes", []) if {nomes.get(l["a"]), nomes.get(l["b"])} == RADIO), None)
    checar("página entrega o endereço e o token da conversa",
           config.get("urls", {}).get("conversa") == "zabbix.php?action=topologia.viva.conversa" and config.get("csrf", {}).get("conversa"))
    checar("a ligação do rádio da amostra está no mapa", radio,
           "se uma execução anterior parou no meio, desfaça a correção pendente no painel (Correções) e rode de novo")
    status, estado = conversa({"tipo": "estado", "assunto": {"ligacao": radio}} if radio else {"tipo": "estado"})
    checar("conversa: estado", status == 200 and estado.get("pode_corrigir") is sup and isinstance(estado.get("versao"), int)
           and {"ia", "pensando", "mensagens", "edicao", "rascunho", "marcas"} <= set(estado) and limpo(estado), (status, estado))
    checar("conversa recusa token CSRF errado", conversa({"tipo": "estado"}, "x")[1].get("erro") == "pedido_invalido")
    r["conversa"] = {}
    if radio:
        status, estado, texto = acao("explicar_ligacao", ligacao=radio)
        checar("conversa explica a ligação", status == 200 and texto.startswith(f"Ligação {radio}: ") and limpo(estado), (status, texto))
    if sup and radio:
        versao_do_diario = estado.get("versao", 0)
        conversa({"tipo": "descartar"})  # rascunho que tenha ficado de outra execução
        status, estado, texto = acao("propor_correcao", ligacao=radio)
        checar("conversa propõe tirar a ligação", status == 200 and texto.startswith("No rascunho, item "), (status, texto))
        status, estado = conversa({"tipo": "estado"})
        rascunho = estado.get("rascunho") or [{}]
        r["conversa"]["rascunho"] = [item.get("texto") for item in rascunho]
        checar("o rascunho aparece no estado", len(rascunho) == 1 and rascunho[0].get("tipo") == "tirar" and rascunho[0].get("sai") == [radio],
               rascunho)
        checar("o rascunho não muda o mapa", no_mapa(radio) and estado.get("versao") == versao_do_diario, estado.get("versao"))
        vista = estado.get("edicao")  # confirmar leva a edição do rascunho que a página mostrou (RF-06)
        status, estado = conversa({"tipo": "confirmar", "edicao": vista - 1})
        checar("conversa não confirma a edição que a página não mostrou", status == 200 and len(estado.get("rascunho", [])) == 1
               and estado.get("versao") == versao_do_diario and no_mapa(radio), (status, estado))
        status, estado = conversa({"tipo": "confirmar", "edicao": vista})
        checar("conversa confirma", status == 200 and estado.get("rascunho") == [] and estado.get("versao") == versao_do_diario + 1,
               (status, estado))
        checar("a ligação some do mapa", not no_mapa(radio))
        status, estado = conversa({"tipo": "correcoes"})
        ultima = (estado.get("correcoes") or [{}])[0]
        r["conversa"]["correcao"] = ultima.get("texto")
        checar("correções lista a que acabou de ser feita", status == 200 and ultima.get("tipo") == "tirar" and ultima.get("desfeita_em") is None
               and isinstance(ultima.get("n"), int), ultima)
        status, estado, texto = acao("desfazer", correcao=ultima.get("n"))
        checar("conversa põe o desfazer no rascunho", status == 200 and [i.get("tipo") for i in estado.get("rascunho", [])] == ["desfazer"]
               and not no_mapa(radio), (status, texto))
        status, estado = conversa({"tipo": "confirmar", "edicao": estado.get("edicao")})
        checar("conversa confirma o desfazer", status == 200 and estado.get("rascunho") == [] and estado.get("versao") == versao_do_diario + 2,
               (status, estado))
        checar("a ligação volta ao mapa", no_mapa(radio))
        status, estado = conversa({"tipo": "abrir_mcp", "agente": "claude"})
        sessao_mcp = estado.get("mcp") or {}
        token = sessao_mcp.get("token", "")
        # Só a forma do token é conferida: ele não é impresso nem gravado.
        checar("abrir_mcp devolve o token e o endereço do agente", status == 200 and len(token) >= 43
               and sessao_mcp.get("url") == preparo.AGENTE_URL + "/mcp" and isinstance(sessao_mcp.get("expira_em"), int),
               {**sessao_mcp, "token": len(token)})
        checar("o estado diz qual agente está conectado", [(a.get("agente"), a.get("usado_em")) for a in estado.get("acessos", [])] == [("claude", None)],
               estado.get("acessos"))
        status, corpo = mcp(agente, token, "initialize")
        checar("cliente MCP: initialize direto no agente", status == 200 and (corpo or {}).get("result", {}).get("serverInfo", {}).get("name")
               == "topologia-viva", (status, corpo, agente))
        status, corpo = mcp(agente, token, "tools/list")
        checar("cliente MCP: tools/list traz as três ações", status == 200 and [f.get("name") for f in (corpo or {}).get("result", {}).get("tools", [])]
               == ["explicar_ligacao", "propor_correcao", "desfazer"], (status, corpo))
        checar("o token do agente não vale no /mcp", mcp(agente, preparo.AGENTE_TOKEN, "tools/list")[0] == 401)
        conversa({"tipo": "estado", "assunto": {"ligacao": radio}})
        status, corpo = mcp(agente, token, "tools/call", {"name": "explicar_ligacao"})
        na_tela = ((corpo or {}).get("result", {}).get("content") or [{}])[0].get("text", "")
        checar("o agente da pessoa vê a ligação que ela selecionou", status == 200 and f"assunto:\nLigação {radio}: " in na_tela, (status, na_tela[:80]))
        status, estado = conversa({"tipo": "fechar_mcp", "agente": "claude"})
        checar("fechar_mcp encerra o acesso, e o token para de valer", status == 200 and estado.get("acessos") == []
               and mcp(agente, token, "tools/list")[0] == 401, status)
        checar("agente fora da lista é recusado", conversa({"tipo": "abrir_mcp", "agente": "de-fora"})[1].get("erro") == "pedido_invalido")
    if not sup:
        versao_do_diario = estado.get("versao")
        if oculta:
            status, estado, texto = acao("explicar_ligacao", ligacao=oculta)
            status_, _, texto_ = acao("explicar_ligacao", ligacao="lig:000000000000")
            checar("ligação com ponta oculta responde igual à que não existe", status == status_ == 200 and texto == texto_
                   and limpo(estado), (texto, texto_))
        for o_que, pedido in (("propor", {"tipo": "acao", "nome": "propor_correcao", "argumentos": {"ligacao": radio or "lig:000000000000"}}),
                              ("desfazer", {"tipo": "acao", "nome": "desfazer"}), ("confirmar", {"tipo": "confirmar"}),
                              ("correções", {"tipo": "correcoes"}), ("abrir_mcp", {"tipo": "abrir_mcp"})):
            status, resposta = conversa(pedido)
            checar(f"conversa recusa {o_que}", status == 403 and resposta.get("erro") == "proibido", (status, resposta))
        status, estado = conversa({"tipo": "estado"})
        checar("nada foi para o rascunho nem para o diário", status == 200 and estado.get("rascunho") == []
               and isinstance(versao_do_diario, int) and estado.get("versao") == versao_do_diario and limpo(estado), (status, estado))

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
    opcoes.add_argument("--agente", help="o agente visto daqui, para o cliente MCP; padrão: a porta do Zabbix mais 10, como no compose")
    opcoes.add_argument("--saida", type=Path)
    o = opcoes.parse_args()
    agente = o.agente or f"http://127.0.0.1:{(urlparse(o.url).port or 8085) + 10}"
    if any(urlparse(endereco).hostname not in ("127.0.0.1", "localhost", "::1") for endereco in (o.url, agente)):
        raise SystemExit("este script só roda contra o Zabbix de teste local (127.0.0.1)")

    checar, api = Placar(), preparo.Api(o.url)
    api.entrar()
    versao = api.chamar("apiinfo.version")
    print("Zabbix de teste:", versao)
    respostas = {"super": conferir(Sessao(o.url, preparo.ADMIN, preparo.SENHA_ADMIN), True, versao, checar, agente)}
    topo = respostas["super"]["topologia"]
    ocultos = {n["id"] for n in topo.get("nos", []) if OCULTO in n["nome"]}
    oculta = next((l["id"] for l in topo.get("ligacoes", []) if {l["a"], l["b"]} & ocultos), None)
    respostas["restrito"] = conferir(Sessao(o.url, preparo.RESTRITO, preparo.SENHA_RESTRITO), False, versao, checar, agente, oculta)
    if o.saida:
        o.saida.write_text(nomear(respostas, api), encoding="utf-8")
    print(f"\n{checar.falhas} falha(s)")
    return 1 if checar.falhas else 0


if __name__ == "__main__":
    sys.exit(main())
