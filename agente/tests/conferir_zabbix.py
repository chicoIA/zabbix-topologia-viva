#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Confere o módulo pela web no Zabbix de TESTE: página, dados, permissão, mesa, conversa, escada, configuração (feature 008),
quem corrige, tipos, acessos de agente e o /mcp pelo HTTPS (feature 013), a posição padrão e a cópia (feature 018).

Entra como Super Admin e como os usuários do preparar_zabbix.py, que já tem de ter rodado: o operador, em um grupo que corrige e
sem ver a rede inteira; o restrito, que vê o mesmo e está fora do grupo; e o negado, sem o módulo no papel. O mesmo roteiro vale
no 7.0 e no 8.0. Com --saida, grava as respostas com nomes no lugar dos ids: `diff` entre as duas versões mostra o que muda.

Uso: python3 agente/tests/conferir_zabbix.py [--url http://127.0.0.1:8085] [--agente http://127.0.0.1:8095]
                                             [--https https://127.0.0.1:8445] [--saida ARQUIVO]
"""
import argparse
import base64
import html
import io
import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import urlparse

import preparar_zabbix as preparo

OCULTO = "TETA"  # pedaço do nome do host que o restrito não enxerga
RADIO = {"10.7-AP-ETA", "10.8-CLI-ETA"}  # as pontas da ligação que o roteiro da conversa tira e devolve (feature 009)
MAPA_DO_ROTEIRO = "Roteiro conferir_zabbix"  # o mapa que o roteiro cria e apaga (feature 010)
MODULO = "modules/topologia_viva/"
CAMINHO_MCP = "/topologia-viva/mcp"  # o único caminho do agente que o HTTPS do Zabbix publica (D-30)
FERRAMENTAS = ["explicar_ligacao", "propor_correcao", "definir_tipo", "procurar_itens", "associar_item", "desfazer"]
ROTAS = ("view", "dados", "coleta", "config", "mesa", "conversa", "voz", "guardar")  # topologia.viva.*
NADA = "lig:000000000000"  # uma ligação que não existe
ARQUIVOS = {"topologia-viva.css", "nt-assign-guard.js", "cytoscape.min.js", "nt-viva.js"}  # os que a página não vive sem
# Aviso do PHP na página: o Zabbix o mostra com a pilha, `… [zabbix.php:8 → … arquivo.php:1]`; o PHP, em negrito.
AVISO = re.compile(r"\.php:\d+\]|System error occurred|<b>(?:Warning|Notice|Deprecated|Fatal error)</b>:")


class Sessao:
    """Uma sessão de navegador, sem navegador."""

    def __init__(self, base: str, usuario: str, senha: str):
        self.base = base.rstrip("/") + "/"
        self.config = {}  # o #tv-config da última página aberta
        self._abrir = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar())).open
        self.pedir("index.php", {"name": usuario, "password": senha, "enter": "Sign in"})

    def pedir(self, caminho: str, dados=None, limite_s: int = 30):
        """(status, texto). A pausa respeita o limite de pedidos por usuário do módulo."""
        time.sleep(0.4)
        corpo = urllib.parse.urlencode(dados).encode() if dados is not None else None
        try:
            with self._abrir(self.base + caminho, corpo, timeout=limite_s) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def dados(self, **consulta):
        return json.loads(self.pedir("zabbix.php?" + urllib.parse.urlencode({"action": "topologia.viva.dados", **consulta}))[1])

    def pagina(self):
        status, texto = self.pedir("zabbix.php?action=topologia.viva.view")
        m = re.search(r'<script type="application/json" id="tv-config">(.*?)</script>', texto, re.S)
        self.config = json.loads(m.group(1)) if m else {}
        return status, texto, self.config

    def conversa(self, pedido: dict, csrf=None):
        """Um pedido da Conversa, como a página o manda: (status, estado ou erro)."""
        status, texto = self.pedir("zabbix.php?action=topologia.viva.conversa", {
            "corpo": json.dumps(pedido), "nt_csrf": self.config.get("csrf", {}).get("conversa", "") if csrf is None else csrf})
        return status, json.loads(texto)

    def acao(self, nome: str, **argumentos):
        """Um botão do painel: (status, estado, o texto que a ação pôs na conversa)."""
        status, estado = self.conversa({"tipo": "acao", "nome": nome, "argumentos": argumentos})
        return status, estado, (estado.get("mensagens") or [{}])[-1].get("texto", "")

    def rascunho(self) -> list:
        return self.conversa({"tipo": "estado"})[1].get("rascunho") or []

    def configurar(self, **campos) -> dict:
        """O diálogo Agente: grava, ou só testa com `testar`. Sem `grupos`, a escolha de quem corrige fica como está."""
        return json.loads(self.pedir("zabbix.php?action=topologia.viva.config", {
            "url": preparo.AGENTE_URL, "token": "", "nt_csrf": self.config.get("csrf", {}).get("config", ""), **campos})[1])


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
    # O que o agente manda só para o filtro de permissão (`tag_em`, `ausentes`, `grafias`) não chega à página, e o que serve à
    # edição do mapa por tag, só ao Super Admin.
    a_mais = sorted({campo for m in mapas for campo in m} - {"id", "nome", "origem", "hosts", "estado"} - ({"tags", "fixos"} if sup else set()))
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


def conferir_mapa_por_tag(mesa, listar, versao: str, checar) -> None:
    """RD-30, feature 014: o mapa criado só com uma tag leva os hosts que a têm, guarda a regra e diz ao Super Admin quais são os fixos."""
    marcados = {h["hostid"]: next((t["value"] for t in h.get("tags") or [] if t["tag"] == "pop"), None)
                for h in json.loads((preparo.pasta(versao) / "zabbix-amostra.json").read_text(encoding="utf-8"))["host.get"]}
    for valor in ("Centro", ""):  # vazio é qualquer valor
        hosts = sorted(h for h, v in marcados.items() if v is not None and valor in ("", v))
        status, resposta = mesa(acao_da_mesa("salvar_mapa", {"nome": MAPA_DO_ROTEIRO, "hosts": [], "tags": [{"tag": "pop", "valor": valor}]}))
        mapa = next((m for m in listar() if m.get("origem") == "manual" and m.get("nome") == MAPA_DO_ROTEIRO), {})
        checar(f"mapa pela tag pop{': ' + valor if valor else ', qualquer valor'}: {len(hosts)} hosts",
               status == 200 and len(hosts) > 1 and (sorted(mapa.get("hosts", [])), mapa.get("fixos"), mapa.get("tags"))
               == (hosts, [], [{"tag": "pop", "valor": valor}]), (status, mapa or resposta))
        mesa(acao_da_mesa("apagar_mapa", {"id": mapa.get("id", "")}))
    status, resposta = mesa(acao_da_mesa("salvar_mapa", {"nome": MAPA_DO_ROTEIRO, "hosts": [], "tags": [{"tag": "pop", "valor": "não existe"}]}))
    checar("tag que ninguém tem não vira mapa", status == 200 and not [m for m in listar() if m.get("nome") == MAPA_DO_ROTEIRO], resposta)


def conferir_voz(sessao: Sessao, checar) -> None:
    """RD-37: 2 minutos de silêncio, do tamanho da maior fala, pelo nginx, pelo PHP e pelo agente. Com o motor ligado volta texto
    vazio; sem ele, a frase que diz isso."""
    guardado = io.BytesIO()
    with wave.open(guardado, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(bytes(120 * 32000))
    audio = base64.b64encode(guardado.getvalue()).decode()

    def falar(csrf: str):
        status, texto = sessao.pedir("zabbix.php?action=topologia.viva.voz", {"audio": audio, "nt_csrf": csrf}, 100)
        return status, json.loads(texto) if texto.startswith("{") else texto

    voz = sessao.conversa({"tipo": "estado"})[1].get("voz")
    status, resposta = falar(sessao.config["csrf"]["voz"])
    checar(f"fala de 2 minutos chega ao agente, voz {voz}",
           status == 200 and (resposta == {"texto": ""} if voz == "pronta" else resposta.get("erro") == f"voz_{voz}"), (status, resposta))
    checar("voz recusa token CSRF errado", falar("x")[1].get("erro") == "pedido_invalido")


def conferir_trafego(sup: Sessao, comum: Sessao, api: preparo.Api, checar) -> None:
    """Feature 015: o gráfico da porta, com os itens nomeados de três jeitos, a associação de uma pessoa e a permissão."""
    comum.pagina()   # traz o token da conversa
    preparo.gravar_trafego(api)   # de novo, para os últimos 30 minutos terem leitura
    time.sleep(3)   # o servidor grava o histórico em lotes
    agora, hosts = int(time.time()), {h["host"]: h["hostid"] for h in api.chamar("host.get", {"output": ["hostid", "host"]})}

    def trafego(sessao: Sessao, host: str, porta: str, desde: int = 1800, **mais) -> dict:
        consulta = {"action": "topologia.viva.trafego", "host": hosts.get(host, host), "porta": porta, **({} if "procurar" in mais else {"de": agora - desde, "ate": agora}), **mais}
        return json.loads(sessao.pedir("zabbix.php?" + urllib.parse.urlencode(consulta))[1])

    def medias(r: dict) -> list:
        colunas = [[p[c] for p in r.get("pontos") or [] if p[c] is not None] for c in (1, 2)]
        return [round(sum(c) / len(c)) if c else None for c in colunas]

    nomes = {n: (h, p) for n, (h, p) in zip(("chave", "nome", "contador", "estranho", "oculto"), preparo.TRAFEGO, strict=True)}
    r = trafego(sup, *nomes["chave"])
    checar("tráfego: o nome da porta na chave do item", (medias(r), r.get("velocidade"), r.get("fonte")) == ([400_000_000, 90_000_000], 10_000_000_000, "historico"), r)
    checar("tráfego: os erros do período, pela diferença do contador", 25 <= ((r.get("erros") or {}).get("entrada") or 0) <= 30 and r["erros"]["saida"] is None, r.get("erros"))
    checar("tráfego: a porta só no nome do item, e não a que começa igual", medias(trafego(sup, *nomes["nome"])) == [400_000_000, 90_000_000], trafego(sup, *nomes["nome"]))
    checar("tráfego: o contador cru, em bytes, vira bit por segundo", medias(trafego(sup, *nomes["contador"])) == [8000, 8000], trafego(sup, *nomes["contador"]))
    r = trafego(sup, *nomes["chave"], desde=7 * 86400)
    checar("tráfego: sete dias saem das tendências", (r.get("fonte"), r.get("passo")) == ("tendencias", 3600), r)
    checar("tráfego: quem não enxerga o host recebe o mesmo que de um host que não existe",
           trafego(comum, *nomes["oculto"]) == trafego(comum, "999999", nomes["oculto"][1]) == {"itens": {}}, trafego(comum, *nomes["oculto"]))
    checar("tráfego: e quem enxerga vê", medias(trafego(sup, *nomes["oculto"])) == [400_000_000, None])
    checar("tráfego: o usuário comum vê o do host que enxerga", medias(trafego(comum, *nomes["chave"])) == [400_000_000, 90_000_000])
    for torto in ({"porta": ""}, {"porta": "x" * 256}, {"ate": agora - 9000}, {"pontos": 5}, {"host": "x"}):
        r = trafego(sup, *nomes["chave"], **{k: v for k, v in torto.items() if k not in ("porta", "host")}) if not {"porta", "host"} & torto.keys() else \
            trafego(sup, torto.get("host", nomes["chave"][0]), torto.get("porta", nomes["chave"][1]))
        checar(f"tráfego: pedido torto é recusado ({', '.join(torto)})", r.get("erro") == "pedido_invalido", r)

    # O que o mapa não reconhece fica sem gráfico, até uma pessoa associar. A chave associada ensina as outras portas.
    host, porta = nomes["estranho"]
    checar("tráfego: item que nada diz não vira gráfico", trafego(sup, host, porta) == {"itens": {}}, trafego(sup, host, porta))
    achados = [a["chave"] for a in trafego(sup, host, porta, procurar="").get("achados", [])]
    checar("tráfego: a procura mostra os itens da porta", achados == ["wan.a[lag-1]", "wan.b[lag-1]"], achados)
    _, estado, texto = sup.acao("associar_item", host=hosts[host], porta=porta, entrada="wan.a[lag-1]", saida="wan.b[lag-1]")
    checar("tráfego: associar vai para o rascunho, e ainda não vale", "No rascunho" in texto and trafego(sup, host, porta) == {"itens": {}}, texto)
    sup.conversa({"tipo": "confirmar", "edicao": estado["edicao"]})
    r = trafego(sup, host, porta)
    checar("tráfego: confirmado, vale para todos, e diz que foi uma pessoa", (medias(r), r["itens"].get("entrada", {}).get("associado")) == ([8000, 8000], True)
           and medias(trafego(comum, host, porta)) == [8000, 8000], r)
    checar("tráfego: a chave associada serve à outra porta", medias(trafego(sup, host, "lag-2")) == [8000, None], trafego(sup, host, "lag-2"))
    numero = re.search(r"Correção (\d+) aplicada", sup.conversa({"tipo": "estado"})[1]["mensagens"][-1]["texto"])
    _, estado, texto = sup.acao("desfazer", correcao=int(numero[1]) if numero else 0)
    sup.conversa({"tipo": "confirmar", "edicao": estado["edicao"]})
    checar("tráfego: desfeita, tudo volta", trafego(sup, host, porta) == trafego(sup, host, "lag-2") == {"itens": {}}, texto)
    status, _, _ = comum.acao("associar_item", host=hosts[host], porta=porta, entrada="wan.a[lag-1]")
    checar("tráfego: quem não corrige não associa", status == 403, status)


def conferir_guardar(sup: Sessao, comum: Sessao, checar, mapa: str = "total") -> None:
    """Feature 018: a posição padrão (RD-39), que o comum recebe só do que enxerga, e a ida e volta da cópia (RD-40)."""
    print("\nposição padrão e cópia")
    comum.pagina()
    csrf = sup.pagina()[2]["csrf"].get("guardar", "")

    def guardar(sessao: Sessao, csrf: str = csrf, **campos) -> dict:
        texto = sessao.pedir("zabbix.php?action=topologia.viva.guardar", {**campos, "nt_csrf": csrf} if campos else None)[1]
        return json.loads(texto)

    def salvar(lugares, onde: str = mapa, **mais) -> dict:
        return guardar(sup, o_que="posicao", corpo=json.dumps({"mapa": onde, "lugares": lugares}), **mais)

    ler = lambda sessao, onde=mapa: sessao.dados(recurso="topologia", mapa=onde)
    era, nos = ler(sup), [n["id"] for n in ler(sup)["nos"]]
    checar("posição: mapa sem padrão não fala dele", "padrao" not in era, list(era))
    bairro = next(m["id"] for m in sup.dados(recurso="mapas")["mapas"] if m["origem"] == "zabbix")
    lugares = {no: [i * 100, -i, bairro] for i, no in enumerate(nos)}
    r = salvar(lugares)
    padrao = ler(sup).get("padrao") or {}
    checar("posição: salva, volta para o Super Admin com quem salvou", (padrao.get("lugares"), padrao.get("em")) == (lugares, r.get("em")) and padrao.get("nome"), (r, padrao))
    dele = ler(comum)
    veem = {n["id"] for n in dele.get("nos", [])}
    checar("posição: o comum recebe só a do que enxerga, sem bairro nem nome",
           (dele.get("padrao") or {}) == {"em": r.get("em"), "lugares": {no: lugar[:2] for no, lugar in lugares.items() if no in veem}} and 0 < len(veem) < len(nos),
           dele.get("padrao"))
    checar("posição: é um por mapa", "padrao" not in ler(sup, "livre"))
    checar("posição: mapa que não existe é recusa", salvar(lugares, "zabbix:999999").get("erro") == "nao_encontrado")
    checar("posição: lugar torto é recusa", salvar({nos[0]: "x"}).get("erro") == "pedido_invalido")
    checar("posição: sem o token da action, recusa", "CSRF" in str(guardar(sup, "x", o_que="posicao", corpo="{}").get("detalhe")))
    checar("guardar: quem não é Super Admin não baixa, não salva nem restaura",
           {guardar(comum).get("erro"), guardar(comum, o_que="posicao", corpo="{}").get("erro"), guardar(comum, o_que="copia", corpo="{}").get("erro")} == {"nao_encontrado"})

    texto = guardar(sup).get("copia") or "{}"   # como a página o baixa, sem abrir
    copia = json.loads(texto)
    checar("cópia: baixa, com os nomes do que cita", copia.get("formato") == "topologia-viva" and len(copia.get("hosts", {})) == sum(n.startswith("host:") for n in nos)
           and len(copia["tabelas"]["posicao"]) == 1, copia)
    checar("posição: removida, o mapa fica sem padrão", salvar(None) == {"em": 0} and "padrao" not in ler(sup))
    r = guardar(sup, o_que="copia", corpo=texto)
    checar("cópia: o resumo não muda nada", r.get("resumo", {}).get("de_fora") == 0 and "restaurada" not in r and "padrao" not in ler(sup), r)
    r = guardar(sup, o_que="copia", corpo=texto, confirmar="1")
    checar("cópia: restaurada, a posição volta", r.get("restaurada") is True and (ler(sup).get("padrao") or {}).get("lugares") == lugares, r)
    # A mesma cópia vinda de outro Zabbix, em que nenhum id é o daqui: cada host é achado pelo nome.
    la = re.sub(r"((?:host|segmento|porta):)(\d+)", r"\g<1>9\2", re.sub(r"zabbix:(\d+)", r"zabbix:8\1", texto))
    outra = json.loads(la)
    outra["hosts"], outra["mapas"] = {"9" + i: h for i, h in copia["hosts"].items()}, {"8" + i: nome for i, nome in copia["mapas"].items()}
    salvar(None)
    r = guardar(sup, o_que="copia", corpo=json.dumps(outra), confirmar="1")
    checar("cópia: de outro Zabbix, os lugares caem nos hosts de mesmo nome", r.get("resumo", {}).get("de_fora") == 0
           and {no: l[:2] for no, l in ((ler(sup).get("padrao") or {}).get("lugares") or {}).items() if no.startswith("host:")}
           == {no: l[:2] for no, l in lugares.items() if no.startswith("host:")}, r)
    checar("cópia: arquivo que não é dela é recusa, com a frase", "não é uma cópia" in str(guardar(sup, o_que="copia", corpo="{}", confirmar="1").get("detalhe")))
    salvar(None)
    limpa = ler(sup)
    checar("posição: um mapa do Zabbix também tem a dele", salvar(lugares, bairro).get("em") and "padrao" in ler(sup, bairro) and "padrao" not in ler(sup))
    salvar(None, bairro)
    checar("no fim, o mapa é o de antes", {l["id"] for l in limpa["ligacoes"]} == {l["id"] for l in era["ligacoes"]} and "padrao" not in limpa)


def http(verbo: str, url: str, corpo=None, cabecalhos=None, tls=None):
    """(status, corpo), direto no endereço, como um cliente de fora faz. Status 0 é sem resposta; o corpo que não é JSON vem None."""
    pedido = urllib.request.Request(url, corpo, cabecalhos or {}, method=verbo)
    try:
        with urllib.request.urlopen(pedido, timeout=10, context=tls) as r:
            status, texto = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, texto = e.code, e.read()
    except OSError as e:
        return 0, str(e)
    try:
        return status, json.loads(texto or b"null")
    except ValueError:
        return status, None


def mcp(endereco: str, token: str, metodo: str, params: dict | None = None, tls=None, **cabecalhos):
    """Um pedido MCP no endereço dado, sem o /mcp: (status, corpo)."""
    corpo = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params or {}}).encode()
    return http("POST", endereco.rstrip("/") + "/mcp", corpo, {"Content-Type": "application/json", "Authorization": f"Bearer {token}",
                                                               **cabecalhos}, tls)


def ferramentas(corpo) -> list:
    return [f.get("name") for f in ((corpo or {}).get("result") or {}).get("tools", [])]


def texto_mcp(corpo) -> str:
    return (((corpo or {}).get("result") or {}).get("content") or [{}])[0].get("text", "")


def conferir_tipo(sessao: Sessao, alvo: dict, campo: str, tipo: str, ler, checar) -> None:
    """RF-19: o tipo de um host (`{"host": nome}`) ou de uma ligação (`{"ligacao": id}`), do pedido ao Desfazer. `ler()` devolve o
    nó ou a ligação como o mapa os traz. É só uma etiqueta: nada mais muda no alvo. No fim, tudo volta ao que era."""
    o_que = "o tipo do host" if "host" in alvo else "o tipo da ligação"

    def confirmar():
        """Confirma a edição que está na tela."""
        return sessao.conversa({"tipo": "confirmar", "edicao": sessao.conversa({"tipo": "estado"})[1].get("edicao", 0)})

    sessao.conversa({"tipo": "descartar"})
    antes = ler()
    resto = {k: v for k, v in antes.items() if k not in (campo, "definido")}
    status, estado, texto = sessao.acao("definir_tipo", **alvo, tipo=tipo)
    rascunho = estado.get("rascunho") or [{}]
    checar(f"{o_que}: entra no rascunho", status == 200 and len(rascunho) == 1
           and [rascunho[0].get(k) for k in ("tipo", "alvo", "tipo_novo", "sai", "entra")] == ["definir", antes.get("id"), tipo, [], []],
           (status, texto, estado.get("detalhe"), rascunho))
    checar(f"{o_que}: o rascunho não muda o mapa", ler() == antes)
    status, estado = confirmar()
    definido = ler()
    checar(f"{o_que}: confirmado, aparece no mapa como definido por uma pessoa", status == 200 and estado.get("rascunho") == []
           and (definido.get(campo), definido.get("definido")) == (tipo, True), (status, estado.get("detalhe"), definido.get(campo)))
    checar(f"{o_que}: nada mais muda", {k: v for k, v in definido.items() if k not in (campo, "definido")} == resto, definido)
    ultima = (sessao.conversa({"tipo": "correcoes"})[1].get("correcoes") or [{}])[0]
    checar(f"{o_que}: está nas correções, com quem fez", isinstance(ultima.get("n"), int) and ultima.get("desfeita_em") is None, ultima)
    if definido == antes:  # não foi definido: a última correção é outra, e desfazê-la mudaria o ambiente
        return
    sessao.acao("desfazer", correcao=ultima.get("n"))
    status, estado = confirmar()
    checar(f"{o_que}: desfeito, volta ao que era", status == 200 and estado.get("rascunho") == [] and ler() == antes, (status, ler()))


def conferir(sessao: Sessao, sup: bool, versao: str, checar, agente: str, mcp_url: str = "", oculta: str | None = None) -> dict:
    """O roteiro de quem vê a rede inteira e de quem só vê parte dela e não corrige. Devolve o que as rotas responderam. `mcp_url` é o
    endereço que o painel tem de dar ao agente da pessoa; `oculta`, o id de uma ligação que o restrito não enxerga."""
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
    r["tags"] = sessao.dados(recurso="tags")
    checar("tags dos hosts só para o Super Admin", isinstance(r["tags"].get("tags"), list) if sup else r["tags"].get("erro") == "nao_encontrado",
           r["tags"])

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
        conferir_mapa_por_tag(mesa, lambda: sessao.dados(recurso="mapas").get("mapas", []), versao, checar)
    else:  # com um host que não existe: nem com o portão quebrado sobraria mapa no ambiente
        status, resposta = mesa(acao_da_mesa("salvar_mapa", {"nome": MAPA_DO_ROTEIRO, "hosts": ["999999"]}))
        checar("mesa recusa criar mapa", status == 403 and resposta.get("erro") == "proibido", (status, resposta))

    conferir_voz(sessao, checar)
    # Feature 009, a conversa no mapa: as ações pelos botões, sem IA, o confirmar, o desfazer e o cliente MCP.
    conversa, acao = sessao.conversa, sessao.acao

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
               and sessao_mcp.get("url") == mcp_url and isinstance(sessao_mcp.get("expira_em"), int),
               {**sessao_mcp, "token": len(token)})
        checar("o estado diz qual agente está conectado", [(a.get("agente"), a.get("usado_em")) for a in estado.get("acessos", [])] == [("claude", None)],
               estado.get("acessos"))
        status, corpo = mcp(agente, token, "initialize")
        checar("cliente MCP: initialize direto no agente", status == 200 and (corpo or {}).get("result", {}).get("serverInfo", {}).get("name")
               == "topologia-viva", (status, corpo, agente))
        status, corpo = mcp(agente, token, "tools/list")
        checar("cliente MCP: tools/list traz as ações", status == 200 and ferramentas(corpo) == FERRAMENTAS, (status, ferramentas(corpo)))
        checar("o token do agente não vale no /mcp", mcp(agente, preparo.AGENTE_TOKEN, "tools/list")[0] == 401)
        conversa({"tipo": "estado", "assunto": {"ligacao": radio}})
        status, corpo = mcp(agente, token, "tools/call", {"name": "explicar_ligacao"})
        na_tela = texto_mcp(corpo)
        checar("o agente da pessoa vê a ligação que ela selecionou", status == 200 and f"assunto:\nLigação {radio}: " in na_tela, (status, na_tela[:80]))
        status, estado = conversa({"tipo": "fechar_mcp", "agente": "claude"})
        checar("fechar_mcp encerra o acesso, e o token para de valer", status == 200 and estado.get("acessos") == []
               and mcp(agente, token, "tools/list")[0] == 401, status)
        conferir_tipo(sessao, {"ligacao": radio}, "tecnologia", "dwdm", lambda: sessao.dados(recurso="ligacao", id=radio), checar)
        checar("agente fora da lista é recusado", conversa({"tipo": "abrir_mcp", "agente": "de-fora"})[1].get("erro") == "pedido_invalido")
    if not sup:
        versao_do_diario = estado.get("versao")
        if oculta:
            status, estado, texto = acao("explicar_ligacao", ligacao=oculta)
            status_, _, texto_ = acao("explicar_ligacao", ligacao=NADA)
            checar("ligação com ponta oculta responde igual à que não existe", status == status_ == 200 and texto == texto_
                   and limpo(estado), (texto, texto_))
        for o_que, pedido in (("propor", {"tipo": "acao", "nome": "propor_correcao", "argumentos": {"ligacao": radio or NADA}}),
                              ("definir o tipo", {"tipo": "acao", "nome": "definir_tipo", "argumentos": {"ligacao": radio or NADA, "tipo": "dwdm"}}),
                              ("desfazer", {"tipo": "acao", "nome": "desfazer"}), ("confirmar", {"tipo": "confirmar"}),
                              ("correções", {"tipo": "correcoes"}), ("abrir_mcp", {"tipo": "abrir_mcp"}),
                              ("encerrar o acesso de outro", {"tipo": "fechar_mcp", "agente": "claude", "dono": "1"})):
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
        checar("configuração sem devolver o token", {k: v for k, v in r["config"].items() if k != "grupos"}
               == {"url": preparo.AGENTE_URL, "tem_token": True}, r["config"])
        teste = sessao.configurar(testar="1")
        checar("teste de conexão com o agente", teste.get("ok") is True, teste)
    else:
        checar("configuração recusada", "tem_token" not in texto and preparo.AGENTE_URL not in texto, texto[:200])
    return r


def conferir_operador(sup: Sessao, op: Sessao, checar, agente: str, oculta: str, host_oculto: str) -> dict:
    """RF-17 a RF-20: quem não é Super Admin e está em um grupo que corrige. Vê a rede sem o host oculto, como o restrito. O Super Admin
    marca o grupo pela página, e o grupo fica marcado no fim."""
    print("\noperador, em um grupo que corrige")

    def limpo(valor) -> bool:
        return OCULTO not in json.dumps(valor, ensure_ascii=False)

    def grupos() -> list:
        return json.loads(sup.pedir("zabbix.php?action=topologia.viva.config")[1]).get("grupos") or []

    def marcar(*nomes: str) -> list:
        """Grava os grupos que corrigem, como o diálogo Agente faz. Devolve os nomes que ficaram marcados."""
        time.sleep(2)  # a configuração aceita cinco pedidos a cada 10 s
        sup.configurar(grupos=",".join(str(g["id"]) for g in grupos() if g.get("nome") in nomes))
        return [g.get("nome") for g in grupos() if g.get("marcado")]

    def corrige() -> bool:
        return op.conversa({"tipo": "estado"})[1].get("pode_corrigir") is True

    sup.pagina()
    checar("o Super Admin vê os grupos do Zabbix na configuração", preparo.GRUPO_OPERADOR in [g.get("nome") for g in grupos()], grupos())
    checar("nenhum grupo marcado", marcar() == [])
    status, _, config = op.pagina()
    checar("página abre", status == 200 and config.get("urls"), status)
    checar("sem configuração e sem Criar mapa", not config.get("csrf", {}).get("config") and config.get("criar_mapa") is False, config.get("csrf"))
    checar("fora do grupo, não corrige", not corrige())
    checar("o Super Admin marca o grupo", marcar(preparo.GRUPO_OPERADOR) == [preparo.GRUPO_OPERADOR], grupos())
    checar("na consulta seguinte, corrige", corrige())

    topo = op.dados(recurso="topologia")
    nos = {n["nome"]: n for n in topo.get("nos", [])}
    nomes = {n["id"]: n["nome"] for n in topo.get("nos", [])}
    radio = next((l["id"] for l in topo.get("ligacoes", []) if {nomes.get(l["a"]), nomes.get(l["b"])} == RADIO), NADA)
    checar("o mapa dele vem sem o host oculto", nos and limpo(topo))
    status, estado = op.conversa({"tipo": "estado"})
    checar("o estado traz os acessos dele, e não os de outros", isinstance(estado.get("acessos"), list) and "acessos_de_outros" not in estado
           and limpo(estado), sorted(estado))

    alguem = sorted(RADIO)[0]
    conferir_tipo(op, {"ligacao": radio}, "tecnologia", "dwdm", lambda: op.dados(recurso="ligacao", id=radio), checar)
    conferir_tipo(op, {"host": alguem}, "papel", "firewall",
                  lambda: next((n for n in op.dados(recurso="topologia").get("nos", []) if n["nome"] == alguem), {}), checar)
    for o_que, pedido in (("sem o tipo", {"ligacao": radio}), ("tipo de host em ligação", {"ligacao": radio, "tipo": "switch"}),
                          ("tipo de ligação em host", {"host": alguem, "tipo": "gre"}), ("L2VPN em ligação física", {"ligacao": radio, "tipo": "l2vpn"}),
                          ("os dois alvos", {"ligacao": radio, "host": alguem, "tipo": "dwdm"}), ("nenhum alvo", {"tipo": "dwdm"})):
        op.acao("definir_tipo", **pedido)
        checar(f"definir tipo recusado, e nada no rascunho: {o_que}", op.rascunho() == [])

    # O que ele não enxerga responde igual ao que não existe (RF-18), nas ações.
    for acao, do_oculto, do_nada in (
            ("explicar_ligacao", {"ligacao": oculta}, {"ligacao": NADA}), ("propor_correcao", {"ligacao": oculta}, {"ligacao": NADA}),
            ("definir_tipo", {"ligacao": oculta, "tipo": "gre"}, {"ligacao": NADA, "tipo": "gre"}),
            ("desfazer", {"ligacao": oculta}, {"ligacao": NADA})):
        (_, estado, texto), (_, _, texto_) = op.acao(acao, **do_oculto), op.acao(acao, **do_nada)
        checar(f"{acao}: ligação oculta responde igual à que não existe", texto and texto.replace(oculta, NADA) == texto_ and limpo(estado),
               (texto, texto_))
    (_, estado, texto), (_, _, texto_) = (op.acao("definir_tipo", host=h, tipo="switch") for h in (host_oculto, "HOST-QUE-NAO-EXISTE"))
    checar("definir_tipo: host oculto responde igual ao que não existe",
           texto and texto.replace(host_oculto, "") == texto_.replace("HOST-QUE-NAO-EXISTE", "") and op.rascunho() == [], (texto, texto_))

    # A correção do Super Admin no que ele não enxerga não aparece, não se desfaz e não avisa (D-27).
    sup.conversa({"tipo": "descartar"})
    sup.acao("definir_tipo", ligacao=oculta, tipo="cabo")
    sup.conversa({"tipo": "confirmar", "edicao": sup.conversa({"tipo": "estado"})[1].get("edicao", 0)})
    escondida = (sup.conversa({"tipo": "correcoes"})[1].get("correcoes") or [{}])[0].get("n")
    definida = sup.dados(recurso="ligacao", id=oculta).get("definido") is True
    checar("o Super Admin define o tipo da ligação oculta", definida and isinstance(escondida, int), escondida)
    if definida:
        status, estado = op.conversa({"tipo": "correcoes"})
        lista = estado.get("correcoes")
        checar("a correção com ponta oculta não está na lista dele", isinstance(lista, list) and escondida not in [c.get("n") for c in lista]
               and limpo(estado), lista)
        (_, _, texto), (_, _, texto_) = op.acao("desfazer", correcao=escondida), op.acao("desfazer", correcao=999999)
        checar("desfazer a correção oculta responde igual à que não existe", texto and texto.replace(str(escondida), "999999") == texto_
               and op.rascunho() == [], (texto, texto_))
        sup.acao("desfazer", correcao=escondida)
        sup.conversa({"tipo": "confirmar", "edicao": sup.conversa({"tipo": "estado"})[1].get("edicao", 0)})
        checar("o Super Admin desfaz o tipo da ligação oculta", "definido" not in sup.dados(recurso="ligacao", id=oculta))

    # O agente dele, com o mesmo limite, e o Super Admin que encerra.
    token = (op.conversa({"tipo": "abrir_mcp", "agente": "opencode"})[1].get("mcp") or {}).get("token", "")
    status, corpo = mcp(agente, token, "tools/list")
    checar("o agente do operador conecta e vê as ações", status == 200 and ferramentas(corpo) == FERRAMENTAS, (status, ferramentas(corpo)))
    op.conversa({"tipo": "estado", "assunto": {"ligacao": radio}})
    respostas = [texto_mcp(mcp(agente, token, "tools/call", {"name": "explicar_ligacao", "arguments": {"ligacao": i}})[1]) for i in (oculta, NADA)]
    checar("pelo agente dele, a ligação oculta responde igual à que não existe",
           respostas[0] and respostas[0].replace(oculta, NADA) == respostas[1] and limpo(respostas), respostas)
    status, corpo = mcp(agente, token, "tools/call", {"name": "definir_tipo", "arguments": {"ligacao": radio, "tipo": "dwdm"}})
    checar("o que o agente dele propõe cai no rascunho dele", [i.get("tipo_novo") for i in op.rascunho()] == ["dwdm"], (status, texto_mcp(corpo)))
    checar("e não no do Super Admin", sup.rascunho() == [])
    op.conversa({"tipo": "descartar"})
    deles = [a for a in sup.conversa({"tipo": "estado"})[1].get("acessos_de_outros") or [] if a.get("agente") == "opencode"]
    checar("o Super Admin vê o acesso dele, com o último uso", len(deles) == 1 and deles[0].get("dono") and deles[0].get("usado_em"), deles)
    status, resposta = op.conversa({"tipo": "fechar_mcp", "agente": "opencode", "dono": "1"})
    checar("o operador não encerra o de outra pessoa", status == 403 and resposta.get("erro") == "proibido", (status, resposta))
    if deles:
        sup.conversa({"tipo": "fechar_mcp", "agente": "opencode", "dono": deles[0]["dono"]})
        checar("o Super Admin encerra, e o token dele para de valer", mcp(agente, token, "tools/list")[0] == 401)

    # Sair do grupo corta na consulta seguinte da página, e o agente dele deixa de agir.
    token = (op.conversa({"tipo": "abrir_mcp", "agente": "opencode"})[1].get("mcp") or {}).get("token", "")
    checar("o Super Admin tira o grupo", marcar() == [])
    checar("fora do grupo de novo, não corrige", not corrige())
    recusas = [op.conversa(p)[0] for p in ({"tipo": "abrir_mcp", "agente": "claude"}, {"tipo": "correcoes"},
                                           {"tipo": "acao", "nome": "definir_tipo", "argumentos": {"ligacao": radio, "tipo": "dwdm"}})]
    checar("e o portão recusa o que é de quem corrige", recusas == [403] * 3, recusas)
    status, corpo = mcp(agente, token, "tools/call", {"name": "explicar_ligacao", "arguments": {"ligacao": radio}})
    checar("o agente dele não age mais", token and (status == 401 or ((corpo or {}).get("result") or {}).get("isError") is True), (status, texto_mcp(corpo)))
    checar("o grupo volta a ficar marcado", marcar(preparo.GRUPO_OPERADOR) == [preparo.GRUPO_OPERADOR])
    if corrige():
        op.conversa({"tipo": "fechar_mcp", "agente": "opencode"})
    return {"topologia": topo}


def conferir_negado(api: preparo.Api, sessao: Sessao, checar) -> None:
    """D-32: com o módulo negado no papel, a página não existe; liberado, abre na mesma sessão. O papel volta a ficar negado."""
    print("\nnegado, sem o módulo no papel")

    def respostas() -> dict:
        return {f"{verbo} {rota}": sessao.pedir(f"zabbix.php?action=topologia.viva.{rota}", {"corpo": "{}"} if verbo == "POST" else None)[1]
                for rota in ROTAS for verbo in (("GET", "POST") if rota in ("config", "mesa", "conversa", "voz", "guardar") else ("GET",))}

    checar("menu sem a página", "topologia.viva" not in sessao.pedir("zabbix.php?action=problem.view")[1])
    abertas = [rota for rota, texto in respostas().items() if "Page not found" not in texto]
    checar("nenhuma das oito rotas existe", not abertas, abertas)
    papel = api.chamar("role.get", {"output": ["roleid"], "filter": {"name": preparo.PAPEL_NEGADO}})[0]["roleid"]
    modulo = api.chamar("module.get", {"output": ["moduleid"], "filter": {"id": preparo.MODULO}})[0]["moduleid"]
    try:
        preparo.negar(api, papel, modulo, 1)
        checar("liberado no papel, a página abre na mesma sessão", 'id="tv-raiz"' in sessao.pagina()[1])
    finally:
        preparo.negar(api, papel, modulo)
    checar("negado de novo, some", 'id="tv-raiz"' not in sessao.pagina()[1])


def conferir_https(sup: Sessao, https: str, ca: Path, url: str, checar) -> None:
    """RF-22: pelo HTTPS do Zabbix só passa o /mcp, e só da rede liberada. O bloco é o do guia (https_de_teste.py)."""
    print("\n/mcp pelo HTTPS do Zabbix")
    if not ca.exists():
        return checar("a CA de teste existe", False, f"{ca}: suba o docker-compose.teste.yml desta versão")
    base, tls = https.rstrip("/") + "/topologia-viva", ssl.create_default_context(cafile=str(ca))
    fora = {"X-Teste-De": "203.0.113.9"}
    sup.pagina()
    token = (sup.conversa({"tipo": "abrir_mcp", "agente": "outro"})[1].get("mcp") or {}).get("token", "")

    status, corpo = mcp(base, token, "tools/list", tls=tls)
    checar("POST com o token da pessoa: as ações", status == 200 and ferramentas(corpo) == FERRAMENTAS, (status, ferramentas(corpo) or corpo))
    checar("GET: 405", http("GET", base + "/mcp", tls=tls)[0] == 405)
    checar("sem token: 401", http("POST", base + "/mcp", b"{}", tls=tls)[0] == 401)
    checar("o token do agente do mapa: 401", mcp(base, preparo.AGENTE_TOKEN, "tools/list", tls=tls)[0] == 401)
    checar("de navegador, com Origin: 403", mcp(base, token, "tools/list", tls=tls, Origin="https://x.exemplo")[0] == 403)
    checar("de fora da rede liberada: 403, com token e tudo", [mcp(base, token, "tools/list", tls=tls, **fora)[0],
                                                                http("GET", base + "/mcp", None, fora, tls)[0]] == [403, 403])
    dono = {"Authorization": f"Bearer {preparo.AGENTE_TOKEN}"}  # nem com o token que abre essas rotas na porta do agente
    outras = {c: http("GET", base + c, None, dono, tls)[0] for c in (
        "/saude", "/api/v1/mapas", "/api/v1/topologia", "/mcp/", "/mcp/../saude", "/mcp/%2e%2e/api/v1/mapas", "/mcp%2f..%2fsaude", "/mcpx")}
    checar("as outras rotas do agente: 404", set(outras.values()) == {404}, outras)
    checar("sem HTTPS: 404", http("GET", url.rstrip("/") + CAMINHO_MCP)[0] == 404)
    status, motivo = http("GET", base + "/mcp", tls=ssl.create_default_context())
    checar("sem a CA interna, o cliente recusa o certificado", status == 0 and "CERTIFICATE_VERIFY_FAILED" in str(motivo), (status, motivo))
    sup.conversa({"tipo": "fechar_mcp", "agente": "outro"})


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
    opcoes.add_argument("--https", help="o HTTPS do Zabbix; padrão: a porta do Zabbix mais 360, como no compose")
    opcoes.add_argument("--saida", type=Path)
    o = opcoes.parse_args()
    porta = urlparse(o.url).port or 8085
    agente, https = o.agente or f"http://127.0.0.1:{porta + 10}", o.https or f"https://127.0.0.1:{porta + 360}"
    if any(urlparse(endereco).hostname not in ("127.0.0.1", "localhost", "::1") for endereco in (o.url, agente, https)):
        raise SystemExit("este script só roda contra o Zabbix de teste local (127.0.0.1)")

    checar, api = Placar(), preparo.Api(o.url)
    api.entrar()
    versao = api.chamar("apiinfo.version")
    print("Zabbix de teste:", versao)
    sup = Sessao(o.url, preparo.ADMIN, preparo.SENHA_ADMIN)
    respostas = {"super": conferir(sup, True, versao, checar, agente, https.rstrip("/") + CAMINHO_MCP)}
    topo = respostas["super"]["topologia"]
    ocultos = {n["id"] for n in topo.get("nos", []) if OCULTO in n["nome"]}
    oculta = next((l["id"] for l in topo.get("ligacoes", []) if {l["a"], l["b"]} & ocultos), NADA)
    respostas["operador"] = conferir_operador(sup, Sessao(o.url, preparo.OPERADOR, preparo.SENHA_RESTRITO), checar, agente, oculta,
                                              preparo.HOST_OCULTO)
    # Depois do operador: com um grupo marcado, quem está fora dele continua sem corrigir.
    respostas["restrito"] = conferir(Sessao(o.url, preparo.RESTRITO, preparo.SENHA_RESTRITO), False, versao, checar, agente, oculta=oculta)
    conferir_trafego(sup, Sessao(o.url, preparo.RESTRITO, preparo.SENHA_RESTRITO), api, checar)
    conferir_guardar(sup, Sessao(o.url, preparo.RESTRITO, preparo.SENHA_RESTRITO), checar)
    conferir_negado(api, Sessao(o.url, preparo.NEGADO, preparo.SENHA_RESTRITO), checar)
    conferir_https(sup, https, preparo.pasta(versao) / "https" / "ca.crt", o.url, checar)
    if o.saida:
        o.saida.write_text(nomear(respostas, api), encoding="utf-8")
    print(f"\n{checar.falhas} falha(s)")
    return 1 if checar.falhas else 0


if __name__ == "__main__":
    sys.exit(main())
