# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cenários fora do gabarito: identidade, cada fonte, memória, decisões, estados, mapas, recortes e o laço.
Tudo a partir da amostra, com pequenas alterações."""
import contextlib
import hashlib
import io
import itertools
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from agente import banco, coleta, correlacao, estado, provas, relatorio, servidor, zabbix
from agente.interfaces import SEM_PORTA
from agente.tests.test_gabarito import AMOSTRA, CFG, ESPERADAS, ESQUEMA, Dados, amostra, correr, jsonschema, ler, resumidas

_itemid = itertools.count(9000)
DIA = 86400


def item(hostid: str, chave: str, nome: str = "", valor: str = "", relogio: int = 1799999970) -> dict:
    return {"itemid": str(next(_itemid)), "hostid": hostid, "key_": chave, "name": nome, "lastvalue": valor,
            "lastclock": str(relogio), "delay": "1m", "state": "0"}


def porta(hostid: str, nome: str, descricao: str = "", valor: str = "1") -> dict:
    return item(hostid, f"snmp.net.status.if[{nome}]", f"Interface {nome} ({descricao}) (status)", valor)


def host(hostid: str, nome: str, ip: str) -> dict:
    return {"hostid": hostid, "host": nome, "name": nome, "status": "0", "proxyid": "1", "proxy_groupid": "0",
            "assigned_proxyid": "0", "monitored_by": "1", "tags": [], "parentTemplates": [],
            "interfaces": [{"type": "2", "ip": ip, "available": "1", "main": "1"}]}


def do_host(dados: dict, hostid: str) -> dict:
    return next(h for h in dados["host.get"] if h["hostid"] == hostid)


def do_item(dados: dict, hostid: str, chave: str) -> dict:
    return next(i for i in dados["item.get"] if i["hostid"] == hostid and i["key_"] == chave)


def avancar(dados: dict, segundos: int) -> dict:
    """O relógio anda e os itens continuam sendo coletados: só a memória envelhece."""
    dados["agora"] += segundos
    for i in dados["item.get"]:
        i["lastclock"] = str(int(i["lastclock"]) + segundos)
    return dados


def entre(resultado, a: str, b: str) -> list:
    return [l for l in resultado.ligacoes if {l["a"], l["b"]} == {f"host:{a}", f"host:{b}"}]


def fontes(ligacao: dict) -> list:
    return sorted({p["fonte"] for p in ligacao["provas"]})


def no(resultado, ident: str) -> dict:
    return next(n for n in resultado.nos if n["id"] == ident)


REM, LOC = ".1.0.8802.1.1.2.1.4.1.1.", ".1.0.8802.1.1.2.1.3.7.1."


def walk_rem(*vizinhos) -> str:
    """Linhas de `tv.lldp.rem.walk`: (porta local, índice, nome anunciado, porta anunciada) por vizinho."""
    return "\n".join(f'{REM}{coluna}.0.{numero}.{indice} = STRING: "{valor}"'
                     for numero, indice, nome, remota in vizinhos for coluna, valor in ((7, remota), (9, nome)) if valor)


def walk_loc(portas: dict) -> str:
    """Linhas de `tv.lldp.loc.walk`: {porta local: identificador}."""
    return "\n".join(f'{LOC}3.{numero} = STRING: "{nome}"' for numero, nome in portas.items())


def rede(*nomes, itens=()) -> dict:
    """Rede pequena no formato da amostra: hosts "1", "2", ... com os nomes dados, todos vivos."""
    hosts = [host(str(n), nome, f"192.0.2.{n}") for n, nome in enumerate(nomes, 1)]
    return {"agora": 1800000000, "host.get": hosts, "map.get": [], "trigger.get": [],
            "proxy.get": [{"proxyid": "1", "name": "proxy-um", "state": "2"}],
            "item.get": [item(h["hostid"], "icmpping", "ICMP ping", "1") for h in hosts] + list(itens)}


TORRE = ("10.1-CRS-ALFA", "10.2-RTR-BRAVO", "10.3-AP-CHARLIE", "10.4-ST-DELTA", "10.5-OMNI-ECHO")


def torre(*itens, vlan=TORRE) -> dict:
    """Medido em uma torre real em 2026-12-24: a LLDP-MIB do RouterOS é a tabela `/ip neighbor` inteira. Na porta física está o
    vizinho; na VLAN 10, todos os que se anunciam nela, inclusive quem está do outro lado do rádio (o 4 e o 5)."""
    for hid, eu, portas in (("1", TORRE[0], {1: ("ether1", TORRE[1]), 3: ("ether3", TORRE[2])}), ("2", TORRE[1], {5: ("ether5", TORRE[0])})):
        na_vlan = [(10, 20 + n, nome, "br0") for n, nome in enumerate(vlan) if nome != eu]
        itens += (item(hid, "tv.lldp.rem.walk", valor=walk_rem(*((n, n, nome, "") for n, (_, nome) in portas.items()), *na_vlan)),
                  item(hid, "tv.lldp.loc.walk", valor=walk_loc({10: "vlan10", **{n: minha for n, (minha, _) in portas.items()}})),
                  porta(hid, "vlan10"), *(porta(hid, minha) for minha, _ in portas.values()))
    dados = rede(*TORRE, itens=itens)
    dados["map.get"] = [{"sysmapid": "7", "name": "ENLACE", "links": [{"linkid": "1", "selementid1": "3", "selementid2": "4", "label": ""}],
                         "selements": [{"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in "34"]}]
    return dados


def conflitos(resultado) -> int:
    return sum(l["conflito"] for l in resultado.ligacoes)


def id_da_tag(nome: str) -> str:
    """RD-30: o id do mapa que a tag `tv:mapa` com esse nome cria."""
    return "tag:" + hashlib.sha256(nome.casefold().encode()).hexdigest()[:12]


class Identidade(unittest.TestCase):
    def setUp(self):
        self.indice = provas.Indice(amostra()["host.get"])

    def test_rd01_nucleo(self):
        self.assertEqual(provas.nucleo("10.1.250-crs pop_antônio"), "CRS-POP-ANTONIO")
        self.assertEqual(provas.nucleo("100GE-CORE"), "100GE-CORE")

    def test_rd02_casa_na_ordem_exato_nucleo_ip_sufixo(self):
        self.assertEqual(self.indice.casar("10.2-RB-POP-BETA"), ("102", ()))
        self.assertEqual(self.indice.casar("9.2-rb pop beta"), ("102", ()))  # prefixo antigo, medido
        self.assertEqual(self.indice.casar("192.0.2.3"), ("103", ()))
        self.assertEqual(self.indice.casar("POP-ALFA"), ("101", ()))
        self.assertEqual(self.indice.casar("OP-ALFA"), (None, ()))  # sufixo só em limite de hífen
        self.assertEqual(self.indice.casar("POP-ALFA", "101"), (None, ()))  # o próprio host nunca é candidato

    def test_rd02_mesmo_prefixo_numerico_com_outras_palavras(self):
        """O degrau do prefixo: o número identifica o host, e as palavras de 4 letras ou mais do texto só conferem."""
        hosts = [host("1", "10.7.31-CRS-POP-GAMA-DE-CIMA", "192.0.2.1"), host("2", "10.7.40-SWT-GAMA-DE-CIMA", "192.0.2.2"),
                 host("3", "10.7.50-ROUTER-POP-GAMA", "192.0.2.3")]
        indice = provas.Indice(hosts)
        # medido no piloto: o vizinho anuncia o prefixo do host com o tipo trocado e uma palavra curta a menos
        self.assertEqual(indice.casar("10.7.31-RB-POP-GAMA-CIMA"), ("1", ()))
        self.assertEqual(indice.casar("10-7-31-RB-POP-GAMA-CIMA"), ("1", ()))  # o separador do prefixo não importa
        self.assertEqual(indice.casar("10.7.31-RB-POP-GAMA-CIMA", meio=True), ("1", ()))  # vale para alvo de descrição
        self.assertEqual(indice.casar("10.7.31-RB-POP-GAMA"), ("1", ()))  # palavra de 4 letras já conta
        self.assertEqual(indice.casar("10.7.31-AP-CLIENTE-QUALQUER"), (None, ()))  # mesmo prefixo, nenhuma palavra
        self.assertEqual(indice.casar("10.7.31-GAMA-ACME"), (None, ()))  # uma palavra de fora basta para não casar
        self.assertEqual(indice.casar("10.7.31-AP-ROUTER"), (None, ()))  # palavra do nome de outro host não conta
        self.assertEqual(indice.casar("10.7.31-RB-POP"), (None, ()))  # sem palavra de 4 letras não há o que conferir
        self.assertEqual(indice.casar("10.7.31-RB-POP-GAMA01"), ("1", ()))  # medido: o anunciado leva um número a mais no fim
        self.assertEqual(indice.casar("10.7.31-RB-POP-01GAMA"), (None, ()))
        com_numero = provas.Indice(hosts + [host("4", "10.7.31-OLT-GAMA01", "192.0.2.4")])
        self.assertEqual(com_numero.casar("10.7.31-RB-POP-GAMA01"), ("4", ()))  # a palavra inteira vence
        self.assertEqual(indice.casar("10.7.32-RB-POP-GAMA-CIMA"), (None, ()))  # outro prefixo: palavra não basta
        self.assertEqual(indice.casar("10.7.50-SWT-GAMA-DE-CIMA"), ("2", ()))  # núcleo igual vence o prefixo de outro
        # alvo de descrição: sozinho, o host que tem o alvo no meio do nome não casa; com o número dele, casa
        self.assertEqual(indice.casar("SWT-GAMA", meio=True), (None, ()))
        self.assertEqual(indice.casar("10.7.40-SWT-GAMA", meio=True), ("2", ()))
        # prefixo de dois números vale; de um só, não
        self.assertEqual(provas.Indice([host("5", "10.7-CRS-POP-GAMA-CIMA", "192.0.2.5")]).casar("10.7-RB-POP-GAMA"), ("5", ()))
        self.assertEqual(provas.Indice([host("5", "7-CRS-POP-GAMA", "192.0.2.5")]).casar("7-RB-OLT-GAMA"), (None, ()))
        # o prefixo pode estar só no nome visível do host
        visivel = dict(host("6", "crs-delta", "192.0.2.6"), name="10.7.60-CRS-POP-DELTA")
        self.assertEqual(provas.Indice([visivel]).casar("10.7.60-RB-POP-DELTA"), ("6", ()))
        # dois hosts no mesmo prefixo: casa com o único que tem as palavras; com os dois, é ambíguo
        um_so = provas.Indice(hosts + [host("4", "10.7.31-OLT-ALFA", "192.0.2.4")])
        self.assertEqual(um_so.casar("10.7.31-RB-POP-GAMA-CIMA"), ("1", ()))
        dois = provas.Indice(hosts + [host("4", "10.7.31-OLT-GAMA-CIMA", "192.0.2.4")])
        self.assertEqual(dois.casar("10.7.31-RB-POP-GAMA-CIMA"), (None, ("1", "4")))
        # o texto que serve ao próprio host não sobra para outro: nem para o irmão de prefixo...
        self.assertEqual(indice.casar("10.7.31-RB-POP-GAMA-CIMA", "1"), (None, ()))
        self.assertEqual(dois.casar("10.7.31-RB-POP-GAMA-CIMA", "1"), (None, ()))
        self.assertEqual(dois.casar("10.7.31-CRS-POP-GAMA-DE-CIMA", "1"), (None, ()))
        # ...nem para o dono do prefixo que o próprio host anuncia junto com o nome dele (prefixo antigo, RD-01)
        antigo = provas.Indice([host("1", "10.7.31-CRS-POP-GAMA", "192.0.2.1"), host("3", "10.7.50-ROUTER-POP-GAMA", "192.0.2.3")])
        self.assertEqual(antigo.casar("10.7.50-CRS-POP-GAMA", "1"), (None, ()))
        self.assertEqual(antigo.casar("10.7.50-CRS-POP-GAMA"), ("1", ()))

    def test_rd02_rd18_degrau_do_prefixo_no_funil(self):
        """O vizinho anuncia o prefixo do host com outras palavras: a ligação sai medida, com as duas portas. Quem
        vê esse nome na própria porta está se vendo (RD-18), e ele não vira ligação com o irmão de prefixo."""
        nomes = ("10.3-SWT-POP-BETA", "10.7.31-CRS-POP-GAMA-DE-CIMA", "10.7.31-OLT-GAMA-CIMA")
        anunciado = "10.7.31-RB-POP-GAMA-CIMA"
        dados = rede(*nomes[:2], itens=[
            item("1", "tv.lldp.rem.walk", valor=walk_rem((5, 1, anunciado, "bridge1/sfp-sfpplus1"))),
            item("1", "tv.lldp.loc.walk", valor=walk_loc({5: "sfp-sfpplus2"})),
            porta("2", "sfp-sfpplus1")])
        (cabo,) = entre(correr(dados), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], fontes(cabo), cabo["veredito"]),
                         ("sfp-sfpplus2", "sfp-sfpplus1", ["lldp"], "confirmada"))
        # o host 2 vê na mesma porta o próprio nome anunciado e o host 1: um vizinho só, sem segmento
        se_ve = correr(rede(*nomes[:2], itens=[
            item("2", "tv.lldp.rem.walk", valor=walk_rem((7, 1, anunciado, "sfp-sfpplus1"), (7, 2, nomes[0], "ether1"))),
            item("2", "tv.lldp.loc.walk", valor=walk_loc({7: "ether9"}))]))
        (cabo,) = entre(se_ve, "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"]), ("ether1", "ether9"))
        self.assertFalse([n for n in se_ve.nos if n["id"].startswith("segmento:")])
        # com um irmão de prefixo (o host 3), o nome que serve ao próprio host não liga os dois
        irmao = correr(rede(*nomes, itens=[
            item("2", "tv.lldp.rem.walk", valor=walk_rem((7, 1, anunciado, "sfp-sfpplus1"))),
            item("2", "tv.lldp.loc.walk", valor=walk_loc({7: "ether9"}))]))
        self.assertFalse(entre(irmao, "2", "3") or irmao.pendentes)

    def test_rd02_ambiguo_nao_casa_e_alvo_curto_tambem_nao(self):
        hosts = amostra()["host.get"] + [host("120", "10.20-CRS-POP-UNIAO", "192.0.2.20"),
                                         host("121", "10.21-RB-POP-UNIAO", "192.0.2.21")]
        self.assertEqual(provas.Indice(hosts).casar("POP-UNIAO"), (None, ("120", "121")))
        self.assertEqual(self.indice.casar("ETA"), (None, ()))  # menos de 4 letras

    def test_rd02_alvo_curto_so_casa_por_nome_exato_ou_ip(self):
        """O limite de 4 letras vale para núcleo e sufixo; nome idêntico ao do host e IP não são palpite."""
        indice = provas.Indice(amostra()["host.get"] + [host("131", "SW1", "192.0.2.31"), host("132", "10.30-OLT-1", "192.0.2.32")])
        self.assertEqual(indice.casar("SW1"), ("131", ()))
        self.assertEqual(indice.casar("192.0.2.31"), ("131", ()))
        for curto in ("OLT-1", "9.30-OLT-1", "9.1-SW1"):  # núcleo igual, mas com menos de 4 letras
            self.assertEqual(indice.casar(curto), (None, ()), curto)

    def test_rd03_nome_generico_nunca_casa(self):
        generico = host("130", "RouterOS", "192.0.2.30")
        indice = provas.Indice(amostra()["host.get"] + [generico])
        for nome in ("RouterOS", "MikroTik", "ubuntu", "", "02:00:00:00:00:A1"):
            self.assertEqual(indice.casar(nome), (None, ()), nome)

    def test_rd16_alvo_de_uma_descricao(self):
        self.assertEqual(provas.alvo_da_descricao("PTP-OSPF-BETA"), ("BETA", (), None))
        self.assertEqual(provas.alvo_da_descricao("10.2.255-SWT-BETA"), ("10.2.255-SWT-BETA", (), None))
        self.assertEqual(provas.alvo_da_descricao("SWT-GAMA-VL807-lag1"), ("SWT-GAMA", (807,), "lag1"))
        self.assertEqual(provas.alvo_da_descricao("CIR 123 BACKUP LINK-DELTA-ae2"), ("DELTA", (), "ae2"))

    def test_rd16_depois_da_marca_de_vlan_vem_a_porta_e_nao_o_alvo(self):
        """Medido: `<vizinho>-VL<n>-<porta>`, com a porta abreviada de vários jeitos e `VL-2710` no lugar de `VL2710`."""
        self.assertEqual(provas.alvo_da_descricao("SWT-GAMA-VL2710-ten-2"), ("SWT-GAMA", (2710,), None))
        self.assertEqual(provas.alvo_da_descricao("GAMA-VL-2710-giga5"), ("GAMA", (2710,), None))
        self.assertEqual(provas.alvo_da_descricao("OUT-GAMA-VLAN 2710-lag-3"), ("GAMA", (2710,), "lag-3"))
        # sem nada antes da marca, o alvo é o que vem depois
        self.assertEqual(provas.alvo_da_descricao("VLAN803-PTP-BETA"), ("BETA", (803,), None))
        self.assertEqual(provas.alvo_da_descricao("PTP-VL2710-BETA"), ("BETA", (2710,), None))

    def test_rd02_alvo_de_descricao_no_meio_do_nome_disputa_mas_sozinho_nao_casa(self):
        indice = provas.Indice([host("1", "10.1-SWT-ALFA", "192.0.2.1"), host("2", "10.2-OLT-GAMA", "192.0.2.2"),
                                host("3", "10.3-SWT-GAMA-NORTE", "192.0.2.3")])
        self.assertEqual(indice.casar("GAMA", meio=True), (None, ("2", "3")))  # sufixo de um, meio do nome do outro
        self.assertEqual(indice.casar("GAMA-NORTE", meio=True), ("3", ()))  # sufixo de um só: casa
        self.assertEqual(indice.casar("SWT-GAMA", meio=True), (None, ()))  # só no começo de um nome: não casa
        self.assertEqual(indice.casar("GAMA"), ("2", ()))  # nome anunciado (LLDP, CDP, SSH, rádio): só o sufixo

    def test_rd01_uf_no_fim_do_nome_e_opcional_para_alvo_de_descricao(self):
        """Medido: o host se chama `<papel>-<lugar>-<UF>` e a descrição cita só o lugar."""
        indice = provas.Indice([host("1", "10.1-SWT-ALFA", "192.0.2.1"), host("2", "10.2-SWT-BETA-RS", "192.0.2.2"),
                                host("3", "10.3-SWT-GAMA-NORTE", "192.0.2.3"), host("4", "10.4-OLT-DELTA-SC", "192.0.2.4"),
                                host("5", "10.5-SWT-DELTA", "192.0.2.5"), host("6", "10.6-TORRE-EPSILON-AP", "192.0.2.6"),
                                host("7", "10.7-SWT-ZETA-ZZ", "192.0.2.7")])
        self.assertEqual(indice.casar("BETA", meio=True), ("2", ()))
        self.assertEqual(indice.casar("SWT-BETA", meio=True), ("2", ()))
        self.assertEqual(indice.casar("GAMA", meio=True), (None, ()))  # `NORTE` não é UF
        self.assertEqual(indice.casar("ZETA", meio=True), (None, ()))  # nem todo fim de duas letras
        self.assertEqual(indice.casar("EPSILON", meio=True), (None, ()))  # `AP` no fim é papel: ponto de acesso
        self.assertEqual(indice.casar("DELTA", meio=True), (None, ("4", "5")))  # com e sem UF: dois lugares
        self.assertEqual(indice.casar("BETA"), (None, ()))  # nome anunciado traz o nome inteiro
        dados = rede("10.1-SWT-ALFA", "10.2-SWT-BETA-RS", itens=[porta("1", "lag-1", "BETA-VL2710-lag-1")])
        (cabo,) = entre(correr(dados), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["vlans"], fontes(cabo)), ("lag-1", [2710], ["descricao"]))


class Descricao(unittest.TestCase):
    """RD-02 e RD-16 de ponta a ponta, nos padrões medidos na rede real (nomes inventados)."""
    maxDiff = None

    def test_rd16_porta_abreviada_depois_da_vlan_nao_esconde_o_vizinho(self):
        for descricao in ("SWT-BETA-VL2710-ten-2", "BETA-VL-2710-giga-2", "OUT-BETA-VLAN2710-hun2"):
            dados = rede("10.1-SWT-ALFA", "10.2-SWT-BETA", itens=[porta("1", "ten-gigabit-ethernet-1/1/2", descricao)])
            (cabo,) = entre(correr(dados), "1", "2")
            self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["vlans"], fontes(cabo)),
                             ("ten-gigabit-ethernet-1/1/2", None, [2710], ["descricao"]), descricao)

    def test_rd16_rd11_nome_livre_da_interface_cita_o_vizinho_quando_a_descricao_e_vazia(self):
        """Medido: a interface L3 se chama `<vizinho>-VL<n>-<porta do próprio host>` e não tem descrição. Nome de
        porta (`Vlanif2711`, `lag-2`) não é texto."""
        dados = rede("10.1-SWT-ALFA", "10.2-SWT-BETA", itens=[
            porta("1", "lag-2"), porta("1", "SWT-BETA-VL2710-lag-2"), porta("1", "Vlanif2711"),
            porta("2", "lag-1"), porta("2", "ALFA-VL2710-lag1")])
        resultado = correr(dados)
        (cabo,) = entre(resultado, "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["vlans"], cabo["confianca"]), ("lag-2", "lag-1", [2710], 80))
        self.assertEqual([p["texto"] for p in cabo["provas"]], ["SWT-BETA-VL2710-lag-2: o nome cita o vizinho, e o vizinho cita este host na mesma VLAN",
                                                                "ALFA-VL2710-lag1: o nome cita o vizinho, e o vizinho cita este host na mesma VLAN"])
        portas = {p["nome"]: [(v["interface"], v["aninhamento"]) for v in p["vlans"]] for p in no(resultado, "host:1")["portas"]}
        self.assertEqual(portas, {"lag-2": [("SWT-BETA-VL2710-lag-2", "inferido")], SEM_PORTA: [("Vlanif2711", "inferido")]})

    def test_rd16_nome_livre_so_cita_na_forma_medida_e_nome_de_porta_nunca_cita(self):
        """`<vizinho>-VL<n>-<porta>` foi medido em um fabricante. Nome de serviço, de lugar ou de cliente não cita
        vizinho, e o que tem forma de porta (RD-26) também não, ainda que exista host com esse nome."""
        casos = {"vlan10-GERENCIA": "10.2-SW-GERENCIA", "ALFA": "10.2-OLT-ALFA", "LINK-ACME": "10.2-PTP-TORRE-ACME",
                 "bridge-vlan10": "10.2-RB-BRIDGE"}
        for nome, vizinho in casos.items():
            resultado = correr(rede("10.1-RB-ALFA", vizinho, itens=[porta("1", nome)]))
            self.assertEqual((entre(resultado, "1", "2"), list(resultado.pendentes)), ([], []), nome)

    def test_rd16_nome_de_host_depois_da_marca_de_vlan_faz_ler_o_texto_inteiro(self):
        """Depois da marca vem a porta. Se o que vem depois é nome de host, o texto traz dois nomes: a palavra de
        antes não vira o alvo sozinha, e `OLT-VL2710-BETA` continua sendo `OLT-BETA`."""
        nomes = ("10.1-SWT-ALFA", "10.2-SWT-BETA", "10.3-RB-GERENCIA", "10.4-OLT-BETA")
        resultado = correr(rede(*nomes, itens=[porta("1", "ge-1", "GERENCIA-VL100-SWT-BETA")]))
        self.assertEqual(([l for l in resultado.ligacoes if "descricao" in fontes(l)], list(resultado.pendentes)), ([], []))
        resultado = correr(rede(*nomes, itens=[porta("1", "ge-1", "OLT-VL2710-BETA")]))
        (cabo,) = [l for l in resultado.ligacoes if "descricao" in fontes(l)]
        self.assertEqual((cabo["a"], cabo["porta_a"], cabo["b"], cabo["vlans"]), ("host:1", "ge-1", "host:4", [2710]))

    def test_rd16_lag_do_fim_e_porta_do_proprio_host_e_nao_do_vizinho(self):
        """Medido: `lag-1 (SWT-BETA-VL2710-lag-1)` fala da própria porta. O vizinho também ter um `lag-1` é
        coincidência, e tomá-lo por porta remota dava porta errada e segundo cabo entre os mesmos hosts."""
        dados = rede("10.1-SWT-ALFA", "10.2-SWT-BETA", itens=[
            porta("1", "lag-1", "SWT-BETA-VL2710-lag-1"), porta("2", "lag-1"), porta("2", "lag-4", "SWT-ALFA-VL2710-lag-4")])
        resultado = correr(dados)
        (cabo,) = entre(resultado, "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["confianca"]), ("lag-1", "lag-4", 80))
        self.assertEqual(conflitos(resultado), 0)

    def test_rd02_sufixo_unico_com_outro_host_que_tem_o_alvo_no_meio_do_nome_fica_pendente(self):
        """Medido: a descrição cita só o lugar, e o vizinho era o host com o lugar no meio do nome."""
        dados = rede("10.1-SWT-ALFA", "10.2-OLT-GAMA", "10.3-SWT-GAMA-NORTE", itens=[porta("1", "lag-1", "GAMA-VL2710-lag-1")])
        resultado = correr(dados)
        self.assertEqual(entre(resultado, "1", "2") + entre(resultado, "1", "3"), [])
        self.assertEqual(list(resultado.pendentes), [{"tipo": "ambiguo", "host": "1", "porta": "lag-1", "fonte": "descricao",
                                                      "texto": "GAMA", "candidatos": ("2", "3")}])

    def test_rd02_rd15_citacao_mutua_na_mesma_vlan_desfaz_a_ambiguidade_e_nao_soma_de_novo(self):
        """Dois textos ambíguos: a citação das duas pontas na mesma VLAN já foi gasta para dizer quem é o vizinho.
        A ligação fica com a base da fonte, `provavel`; quando um dos lados casa sozinho, soma (último teste)."""
        nomes = ("10.1-SWT-ALFA", "10.2-SWT-BETA", "10.3-OLT-BETA", "10.4-OLT-ALFA")
        resultado = correr(rede(*nomes, itens=[porta("1", "lag-1", "BETA-VL2710-lag-1"), porta("2", "lag-3", "ALFA-VL2710-lag-3")]))
        (cabo,) = entre(resultado, "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["vlans"], cabo["confianca"], cabo["veredito"]),
                         ("lag-1", "lag-3", [2710], 65, "provavel"))
        self.assertIn('lag-1: descrição "BETA-VL2710-lag-1", e o vizinho cita este host na mesma VLAN',
                      [p["texto"] for p in cabo["provas"]])
        self.assertEqual(list(resultado.pendentes), [])
        self.assertEqual([l for l in resultado.ligacoes if "descricao" in fontes(l)], [cabo])
        # RD-26: quem não enxerga os outros dois lê a mesma prova que leria se eles não existissem.
        sozinhos = correr(rede(*nomes[:2], itens=[porta("1", "lag-1", "BETA-VL2710-lag-1"), porta("2", "lag-3", "ALFA-VL2710-lag-3")]))
        self.assertEqual(entre(sozinhos, "1", "2")[0]["provas"], cabo["provas"])

    def test_rd02_citacao_mutua_exige_a_mesma_vlan_e_um_so_par_de_cada_lado(self):
        nomes = ("10.1-SWT-ALFA", "10.2-SWT-BETA", "10.3-OLT-BETA", "10.4-OLT-ALFA")
        casos = {
            "outra VLAN": [porta("1", "lag-1", "BETA-VL2710-lag-1"), porta("2", "lag-3", "ALFA-VL2711-lag-3")],
            "sem VLAN": [porta("1", "lag-1", "PTP-BETA"), porta("2", "lag-3", "PTP-ALFA")],
            "a unidade .0 não é VLAN": [porta("1", "ae1.0", "PTP-BETA"), porta("2", "ge-0/0/1.0", "PTP-ALFA")],
            "dois citam de volta": [porta("1", "lag-1", "BETA-VL2710-lag-1"), porta("2", "lag-3", "ALFA-VL2710-lag-3"),
                                    porta("3", "lag-5", "ALFA-VL2710-lag-5")],
        }
        for caso, itens in casos.items():
            resultado = correr(rede(*nomes, itens=itens))
            self.assertEqual([l for l in resultado.ligacoes if "descricao" in fontes(l)], [], caso)
            self.assertEqual(len(resultado.pendentes), len(itens), caso)  # todos seguem para o investigador

    def test_rd02_citacao_mutua_vale_com_a_vlan_da_propria_interface_e_com_alvo_que_ja_casou(self):
        """`Vlanif2710 (PTP-BETA)` cita na VLAN 2710; e o lado que casou sozinho também é citação de volta."""
        nomes = ("10.1-SWT-ALFA", "10.2-SWT-BETA", "10.3-OLT-BETA")
        resultado = correr(rede(*nomes, itens=[porta("1", "Vlanif2710", "PTP-BETA"), porta("2", "lag-3", "SWT-ALFA-VL2710-lag-3")]))
        (cabo,) = entre(resultado, "1", "2")
        self.assertEqual((fontes(cabo), cabo["vlans"], cabo["confianca"]), (["descricao"], [2710], 80))
        self.assertEqual(list(resultado.pendentes), [])

    def test_rd02_dois_hosts_que_citam_o_proprio_lugar_nao_se_citam(self):
        """Dois equipamentos do mesmo lugar descrevem a subida com o nome do lugar: nenhum dos dois falou do outro.
        Quando só um lado fala do próprio lugar e o outro cita o nome dele, é citação mútua."""
        itens = [porta("2", "ge-1", "GAMA-VL50"), porta("3", "ether2", "GAMA-VL50")]
        resultado = correr(rede("10.1-SWT-GAMA", "10.2-OLT-GAMA", "10.3-RB-GAMA", itens=itens))
        self.assertEqual([l for l in resultado.ligacoes if "descricao" in fontes(l)], [])
        self.assertEqual([(p["host"], p["candidatos"]) for p in resultado.pendentes], [("2", ("1", "3")), ("3", ("1", "2"))])
        nomes = ("10.1-SWT-GAMA-NORTE", "10.2-OLT-GAMA", "10.3-RB-GAMA", "10.4-SWT-DELTA-NORTE")
        resultado = correr(rede(*nomes, itens=[porta("1", "ge-1", "GAMA-VL50"), porta("2", "ge-3", "NORTE-VL50")]))
        (cabo,) = [l for l in resultado.ligacoes if "descricao" in fontes(l)]
        self.assertEqual((cabo["a"], cabo["porta_a"], cabo["b"], cabo["porta_b"]), ("host:1", "ge-1", "host:2", "ge-3"))

    def test_rd02_rd17_citacao_mutua_nao_contesta_vizinho_medido_na_porta(self):
        """A citação mútua é palpite: em porta com vizinho medido, nela ou em membro dela, hoje ou lembrado (RD-20),
        o texto ambíguo continua ambíguo, dos dois lados, e a ligação medida não entra em conflito."""
        nomes = ("10.1-SWT-ALFA", "10.2-SWT-BETA", "10.3-OLT-BETA", "10.4-OLT-ALFA")
        itens = [porta("1", "lag-1", "BETA-VL2710-lag-1"), porta("1", "ten-1", "BETA-VL2710-lag-1"),
                 porta("2", "lag-3", "ALFA-VL2710-lag-3"), porta("3", "ge-2")]
        hoje = [item("1", "tv.lldp.rem.walk", valor=walk_rem(("7", "1", "10.3-OLT-BETA", "ge-2"))),
                item("1", "tv.lldp.loc.walk", valor=walk_loc({"7": "ten-1"}))]
        lembrada = provas.Prova("lldp", "host:1", "host:1", "ten-1", "host:3", "ge-2",
                                'ten-1: vizinho LLDP "10.3-OLT-BETA" na porta ge-2', local="7")
        for caso, resultado in (("hoje", correr(rede(*nomes, itens=itens + hoje))),
                                ("lembrado", correr(rede(*nomes, itens=itens), lembradas=(lembrada,)))):
            (cabo,) = [l for l in resultado.ligacoes if l["a"].startswith("host:") and l["b"].startswith("host:")]
            self.assertEqual((cabo["porta_a"], cabo["b"], cabo["porta_b"], fontes(cabo), cabo["confianca"], cabo["conflito"]),
                             ("lag-1", "host:3", "ge-2", ["lldp"], 90, False), caso)
            self.assertEqual([(p["host"], p["porta"]) for p in resultado.pendentes],
                             [("1", "lag-1"), ("1", "ten-1"), ("2", "lag-3")], caso)

    def test_rnf_desempenho_trecho_comum_a_todos_os_hosts_cabe_no_limite(self):
        """Requisito da 002: 1.400 hosts e 30 mil portas em até 10 s. O pior caso da citação mútua é o trecho que
        todo host tem no nome, citado em toda porta: os candidatos de uma citação não podem ser copiados nem
        varridos a cada porta."""
        nomes = [f"10.{n}-SWT-B{n}-CIDADE" for n in range(1, 1401)]
        itens = [porta(str(k % 1400 + 1), f"ge-0/0/{k // 1400}", f"CIDADE-VL{k % 4000 + 2}") for k in range(30000)]
        inicio = time.monotonic()
        resultado = correr(rede(*nomes, itens=itens))
        self.assertLess(time.monotonic() - inicio, 10)
        self.assertEqual(len(resultado.pendentes), 30000)  # cada um fala do próprio lugar: ninguém citou ninguém


class Fontes(unittest.TestCase):
    maxDiff = None

    def test_rf02_itens_do_template_herdado_dao_a_mesma_ligacao_do_walk(self):
        dados = amostra()
        locais = do_item(dados, "101", "tv.lldp.loc.walk")["lastvalue"]
        dados["item.get"] = [i for i in dados["item.get"] if not i["key_"].startswith("tv.lldp.") or i["hostid"] != "101"]
        vizinhos = {"26.1": ("RouterOS", "bridge/sfp-sfpplus2", "02:00:00:00:00:A1"),
                    "26.2": ("aldeia-ficticia", "bridge1/ether1", "02:00:00:00:00:A2"),
                    "26.3": ("10.14-RB-LAMBDA", "bridge1/sfp1", "02:00:00:00:00:A3"),
                    "27.4": ("39 2E 32 2D 52 42 2D 50 4F 50 2D 42 45 54 41", "bridge1/sfp-sfpplus1", "02:00:00:00:00:B1"),  # RD-04
                    "31.5": ("9.2-RB-POP-BETA", "vlan803", "02:00:00:00:00:B1")}
        for indice, (nome, remota, chassi) in vizinhos.items():
            dados["item.get"] += [item("101", f"lldpRemSysName[582295907.{indice}]", valor=nome),
                                  item("101", f"lldpRemPortId[582295907.{indice}]", valor=remota),
                                  item("101", f"lldpRemChassisId[582295907.{indice}]", valor=chassi)]
        dados["item.get"].append(item("101", "nt.lldp.locports", valor=locais))
        resultado = correr(dados)
        self.assertEqual(resumidas(resultado), ESPERADAS)
        self.assertEqual(no(resultado, "segmento:101:sfp-sfpplus1")["nao_monitorados"], 2)

    def test_rd05_rd26_porta_remota_anunciada_como_mac_ou_texto_livre(self):
        """O id da porta veio como MAC: a descrição anunciada só vale se for nome de interface do vizinho."""
        for anunciada, esperada in (("bridge1/sfp-sfpplus1", "sfp-sfpplus1"), ("cliente-ficticio-02", None)):
            dados = amostra()
            dados["item.get"] += [item("113", "lldpRemSysName[0.3.1]", valor="10.2-RB-POP-BETA"),
                                  item("113", "lldpRemPortId[0.3.1]", valor="02:00:00:00:00:04"),
                                  item("113", "lldpRemPortDesc[0.3.1]", valor=anunciada)]
            resultado = correr(dados)
            (ligacao,) = entre(resultado, "102", "113")
            self.assertEqual((ligacao["porta_a"], ligacao["porta_b"], fontes(ligacao)), (esperada, None, ["lldp"]))
            self.assertNotIn("cliente-ficticio-02", str(resultado))
            self.assertNotIn("02:00:00:00:00:04", str(resultado))

    def test_rd26_rd27_porta_remota_que_o_zabbix_nao_conhece_so_passa_com_forma_de_porta(self):
        """Id de porta no subtipo interfaceAlias é a descrição da interface: texto livre, e do tamanho que vier."""
        for anunciada, esperada in (("bridge1/sfp9", "sfp9"), ("cliente-ficticio-02", None), ("ether1 " + "x" * 65000, None)):
            dados = amostra()
            dados["item.get"] += [item("113", "lldpRemSysName[0.3.1]", valor="10.2-RB-POP-BETA"),
                                  item("113", "lldpRemPortId[0.3.1]", valor=anunciada)]
            resultado = correr(dados)
            (ligacao,) = entre(resultado, "102", "113")
            self.assertEqual((ligacao["porta_a"], fontes(ligacao)), (esperada, ["lldp"]))
            if esperada is None:
                self.assertNotIn(anunciada[:19], str(resultado))

    def test_rd26_descricao_local_do_lldp_nao_vira_nome_de_porta_nem_de_segmento(self):
        """lldpLocPortDesc é texto livre: fica fora da porta, do id do segmento, do texto da prova e da memória."""
        dados = amostra()
        dados["item.get"] += [
            item("113", "tv.lldp.rem.walk", valor=walk_rem((7, 1, "10.2-RB-POP-BETA", ""), (7, 2, "10.1-CRS-POP-ALFA", ""))),
            item("113", "tv.lldp.loc.walk", valor=f'{LOC}3.7 = STRING: "02:00:00:00:00:66"\n{LOC}4.7 = STRING: "cliente-ficticio-02"')]
        con = banco.abrir()
        with self.assertLogs("agente.servidor"):
            resultado = servidor.Ciclo(con)(ler(dados), True)
        self.assertEqual(no(resultado, "segmento:113:7")["nome"], "Segmento em 7")
        self.assertNotIn("cliente-ficticio-02", str(resultado) + "\n".join(con.iterdump()))

    def test_rd14_lldp_v2_mib_e_a_mesma_tabela_em_outro_endereco(self):
        """A LLDP-V2-MIB (802.1AB-2009), a do pacote de MIBs do Datacom DmOS: a porta local é o ifIndex, o índice ganha o
        endereço de destino e as colunas mudam de número. A ligação sai igual à da LLDP-MIB."""
        rem, loc = ".1.3.111.2.802.1.1.13.1.4.1.1.", ".1.3.111.2.802.1.1.13.1.3.7.1."
        vizinhos = "\n".join((f"{rem}6.0.9.1.1 = Hex-STRING: 02 00 00 00 00 21",
                              f'{rem}8.0.9.1.1 = STRING: "ether2"',
                              f'{rem}10.0.9.1.1 = STRING: "10.2-RTR-BRAVO"'))
        locais = f'{loc}3.9 = STRING: "ten-gigabit-ethernet-1/1/1"\n{loc}4.9 = STRING: "texto livre"'
        nomes = ("10.1-SWT-ALFA", "10.2-RTR-BRAVO", "10.3-RTR-CHARLIE")
        dados = rede(*nomes, itens=[item("1", "tv.lldp.rem.walk", valor=vizinhos),
                                    item("1", "tv.lldp.loc.walk", valor=locais),
                                    porta("1", "ten-gigabit-ethernet-1/1/1"), porta("1", "gigabit-ethernet-1/1/4")])
        (cabo,) = entre(correr(dados), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], fontes(cabo), cabo["veredito"]),
                         ("ten-gigabit-ethernet-1/1/1", "ether2", ["lldp"], "confirmada"))
        # Dois vizinhos no mesmo ifIndex são um segmento (RD-18), também quando só muda o endereço de destino.
        do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] = vizinhos + f'\n{rem}10.0.9.2.1 = STRING: "10.3-RTR-CHARLIE"'
        resultado = correr(dados)
        self.assertEqual(no(resultado, "segmento:1:ten-gigabit-ethernet-1/1/1")["nome"],
                         "Segmento em ten-gigabit-ethernet-1/1/1")
        self.assertFalse(entre(resultado, "1", "2") + entre(resultado, "1", "3"))
        # O chassi é a coluna 6: duas linhas sem nome com o mesmo chassi são um não monitorado só.
        do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] += "".join(
            f"\n{rem}6.0.9.{destino}.2 = Hex-STRING: 02 00 00 00 00 99" for destino in (1, 2))
        self.assertEqual(no(correr(dados), "segmento:1:ten-gigabit-ethernet-1/1/1")["nao_monitorados"], 1)
        # Quem responde pelas duas MIBs repete o vizinho com outro número de porta (aqui 4 e 9): vale uma só.
        do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] = vizinhos + "\n" + walk_rem((4, 1, "10.2-RTR-BRAVO", "ether2"))
        do_item(dados, "1", "tv.lldp.loc.walk")["lastvalue"] = locais + "\n" + walk_loc({4: "ten-gigabit-ethernet-1/1/1"})
        (cabo,) = entre(correr(dados), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], len(cabo["provas"])), ("ten-gigabit-ethernet-1/1/1", "ether2", 1))
        # Vale a LLDP-MIB, com a tabela local dela: o 9 é uma porta em cada MIB, e o CHARLIE só veio pela LLDP-MIB.
        do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] += "\n" + walk_rem((9, 1, "10.3-RTR-CHARLIE", "ether1"))
        do_item(dados, "1", "tv.lldp.loc.walk")["lastvalue"] = walk_loc(
            {4: "ten-gigabit-ethernet-1/1/1", 9: "gigabit-ethernet-1/1/4"}) + "\n" + locais
        (outro,) = entre(correr(dados), "1", "3")
        self.assertEqual((outro["porta_a"], outro["porta_b"]), ("gigabit-ethernet-1/1/4", "ether1"))
        # A LLDP-MIB só com linha vazia (RD-19) não esconde o que a V2 trouxe.
        do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] = vizinhos + f'\n{REM}9.0.4.1 = ""'
        (cabo,) = entre(correr(dados), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"]), ("ten-gigabit-ethernet-1/1/1", "ether2"))
        # Sem o TimeMark (<ifIndex>.<destino>.<índice>) a linha ainda vale, como na LLDP-MIB.
        do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] = f'{rem}10.9.1.1 = STRING: "10.2-RTR-BRAVO"'
        self.assertEqual(entre(correr(dados), "1", "2")[0]["porta_a"], "ten-gigabit-ethernet-1/1/1")
        # Linha da V2 com índice curto demais não é vizinho.
        do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] = f'{rem}10.9.1 = STRING: "10.2-RTR-BRAVO"'
        self.assertFalse(entre(correr(dados), "1", "2"))
        # A descrição da porta é a coluna 9: vale quando é interface conhecida do vizinho (RD-05).
        dados["item.get"].append(porta("2", "sfp1"))
        do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] = vizinhos + f'\n{rem}9.0.9.1.1 = STRING: "sfp1"'
        self.assertEqual(entre(correr(dados), "1", "2")[0]["porta_b"], "sfp1")

    def test_rd14_o_template_pede_as_colunas_que_o_agente_le(self):
        """Os OIDs de `templates/tv_vizinhanca_snmp.yaml` são copiados à mão das tabelas de `provas`: têm de bater,
        em cada fabricante. Da tabela de vizinhos o template não pede a descrição da porta. Nenhum pedido sai da MIB do
        equipamento: a V2 só vai ao Datacom, e a tabela do RouterOS, ao MikroTik."""
        texto = (Path(__file__).parents[2] / "templates/tv_vizinhanca_snmp.yaml").read_text(encoding="utf-8")
        walks = [l.split("walk[")[1].split("]")[0].split(",") for l in texto.splitlines() if "snmp_oid:" in l]
        self.assertEqual(len(walks), 12)
        self.assertEqual([l.split("'")[1] for l in texto.splitlines() if l.startswith("      name: 'TV ")],
                         [coleta.TEMPLATE_SNMP, coleta._SNMP_DE["mikrotik"], coleta._SNMP_DE["datacom"]])  # a ordem do laço abaixo
        (mib, v2), (loc_mib, loc_v2) = provas._REM.items(), provas._LOC
        vizinhos = lambda tabela: [tabela[0] + c for c, campo in tabela[1][0].items() if campo != "porta_desc"]
        portas = lambda p: [p[:-4] + "3", p + "3", p + "4"]  # `…3.7.1.` é a tabela de portas; `…3.3`, o nome do equipamento
        for n, (rem_a_mais, loc_a_mais) in enumerate((([], []), ([provas._VIZINHO_ROS + c for c in "236"], []), (vizinhos(v2), portas(loc_v2)))):
            rem, loc, ips, nomes = walks[4 * n:4 * n + 4]
            self.assertEqual([oid + "." for oid in ips + nomes], list(provas._IP))
            self.assertEqual((rem, loc), (vizinhos(mib) + rem_a_mais, portas(loc_mib) + loc_a_mais))

    def test_rd14_radio_que_manda_so_o_mac_no_lldp_e_reconhecido_pela_tabela_do_mikrotik(self):
        """Medido em uma torre real em 2026-12-24: o airOS manda pelo LLDP só o MAC da porta de rede. O nome e o IP vão por CDP,
        com o MAC da antena, que é um a menos no quarto byte, e só a tabela de vizinhos do RouterOS mostra."""
        def ros(i, mac, nome="", ip="0.0.0.0"):
            t = "." + provas._VIZINHO_ROS
            return f"{t}2.{i} = IpAddress: {ip}\n{t}3.{i} = {mac}\n{t}6.{i} = " + (f'STRING: "{nome}"' if nome else '""')
        def lldp(numero, mac):
            return f'{REM}5.0.{numero}.1 = STRING: "{mac}"\n{REM}7.0.{numero}.1 = STRING: "eth0"\n{REM}9.0.{numero}.1 = ""'
        def montar(do_1, do_4=""):
            itens = [i for h, walk in (("1", do_1), ("4", do_4)) if walk for i in (
                item(h, "tv.lldp.rem.walk", valor=walk), item(h, "tv.lldp.loc.walk", valor=walk_loc({5: "ether5", 6: "ether6"})))]
            return rede("10.1-CRS-ALFA", "10.2-PAINEL-BRAVO", "10.3-ST-CHARLIE", "10.4-SWT-DELTA", itens=itens)
        antena, cabo_dele = "Hex-STRING: 02 00 00 A1 00 28 ", "02:00:00:A2:00:28"
        radio = ros(40, antena, "10.2-PAINEL-BRAVO", "192.0.2.2")

        (cabo,) = entre(correr(montar(lldp(5, cabo_dele) + "\n" + radio)), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["veredito"], cabo["camada"]), ("ether5", "eth0", "confirmada", "fisica"))
        self.assertEqual([p["texto"] for p in cabo["provas"]], ["ether5: vizinho LLDP reconhecido pelo MAC na porta eth0"])
        for nome, walk, achados in (
                ("o mesmo MAC nos dois", lldp(5, "02:00:00:A1:00:28") + "\n" + radio, 1),
                ("MAC pela dica `1x:` da MIB", lldp(5, "2:0:0:a2:0:28") + "\n" + radio, 1),
                ("o nome vence o IP", lldp(5, cabo_dele) + "\n" + ros(1, antena, "10.2-PAINEL-BRAVO", "192.0.2.3"), 1),
                ("MAC com aspas, que vêm escapadas", lldp(5, "42:52:41:56:4F:22") + "\n" + ros(1, r'STRING: "BRAVO\""', "10.2-PAINEL-BRAVO"), 1),
                ("o nome que veio no LLDP não é de host", lldp(5, cabo_dele).replace('9.0.5.1 = ""', '9.0.5.1 = STRING: "torre velha"') + "\n" + radio, 1),
                ("MAC que o Zabbix escreve como texto", lldp(5, "42:52:41:56:4F:31") + "\n" + ros(1, 'STRING: "BRAVO1"', "10.2-PAINEL-BRAVO"), 1),
                ("o nome não é de host e o IP é", lldp(5, cabo_dele) + "\n" + ros(1, antena, "torre velha", "192.0.2.2"), 1),
                ("nem nome nem IP", lldp(5, cabo_dele) + "\n" + ros(1, antena, "torre velha", "203.0.113.9"), 0),
                ("o MAC é de outro", lldp(5, "02:00:00:A4:00:28") + "\n" + radio, 0),
                ("só na tabela: CDP atravessa ponte, e pode ser o rádio do outro lado", radio, 0)):
            with self.subTest(nome):
                resultado = correr(montar(walk))
                self.assertEqual(len(entre(resultado, "1", "2")), achados)
                self.assertNotIn("torre velha", str((resultado.ligacoes, resultado.nos)))  # RD-26
        # Nome ambíguo que o MAC resolve não vai para o investigador.
        ambiguo = montar(lldp(5, cabo_dele).replace('9.0.5.1 = ""', '9.0.5.1 = STRING: "BRAVO"') + "\n" + radio)
        do_host(ambiguo, "3").update(host="10.3-ST-BRAVO", name="10.3-ST-BRAVO")
        self.assertEqual((len(entre(correr(ambiguo), "1", "2")), correr(ambiguo).pendentes), (1, ()))
        # A tabela de um MikroTik dá o nome ao que qualquer switch da rede vê sem nome.
        self.assertEqual(entre(correr(montar(radio, lldp(5, cabo_dele))), "2", "4")[0]["porta_b"], "ether5")
        # Duas tabelas que discordam sobre o dono do MAC: não se sabe.
        self.assertFalse([l for l in correr(montar(radio, lldp(5, cabo_dele) + "\n" + ros(1, antena, "10.3-ST-CHARLIE"))).ligacoes if "lldp" in fontes(l)])
        # Dois rádios atrás da mesma porta são um segmento (RD-18), agora com os dois hosts.
        dois = "\n".join((lldp(5, cabo_dele), lldp(5, "02:00:00:B2:00:29").replace(".5.1 =", ".5.2 ="), radio,
                          ros(41, "Hex-STRING: 02 00 00 B1 00 29 ", "10.3-ST-CHARLIE")))
        self.assertEqual(sorted(l["b"] if l["a"].startswith("segmento") else l["a"] for l in correr(montar(dois)).ligacoes
                                if "segmento:1:ether5" in (l["a"], l["b"])), ["host:1", "host:2", "host:3"])
        # Quem se vê na própria porta, por um laço, não é vizinho nem segmento.
        laco = (lldp(5, cabo_dele) + "\n" + lldp(5, "02:00:00:00:00:01").replace(".5.1 =", ".5.2 =") + "\n" + radio + "\n"
                + ros(1, "Hex-STRING: 02 00 00 00 00 01 ", "10.1-CRS-ALFA"))
        self.assertEqual([no["id"] for no in correr(montar(laco)).nos if no["tipo"] == "segmento"], [])
        # `0.0.0.0` é a falta de IP, dos dois lados: não casa com o host cadastrado assim.
        sem_ip = montar(lldp(5, cabo_dele) + "\n" + ros(1, antena, "torre velha"))
        do_host(sem_ip, "3")["interfaces"][0]["ip"] = "0.0.0.0"
        self.assertFalse(entre(correr(sem_ip), "1", "3"))
        # IP de dois equipamentos, os dois no mesmo mapa, não diz de quem é o MAC.
        dois_donos = montar(lldp(5, cabo_dele) + "\n" + ros(1, antena, "torre velha", "192.0.2.2"))
        do_host(dois_donos, "3")["interfaces"][0]["ip"] = "192.0.2.2"
        dois_donos["map.get"] = [{"sysmapid": "7", "name": "TORRE", "links": [], "selements": [
            {"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in "23"]}]
        self.assertFalse([l for l in correr(dois_donos).ligacoes if "lldp" in fontes(l)])

    def test_rd02_o_mesmo_ip_em_dois_hosts_sao_visoes_do_mesmo_equipamento(self):
        """Informado pelo mantenedor em 2026-12-24: o mesmo IP em mais de um host é o mesmo equipamento, medido de origens
        diferentes. O nome, o IP e o que qualquer visão lê são da principal; as outras ficam só com quem as mede."""
        def montar(*itens, mapa=()):
            dados = rede("10.1-RTR-ALFA", "10.2-SWT-BRAVO--VISTA-NORTE", "10.2-SWT-BRAVO", "10.4-SWT-CHARLIE",
                         itens=[porta("3", "ether1"), *itens])
            do_host(dados, "3")["interfaces"][0]["ip"] = "192.0.2.2"
            dados["map.get"] = [{"sysmapid": "7", "name": "ANEL", "links": [], "selements": [
                {"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in mapa]}]
            return dados
        ligados = lambda dados: sorted((l["a"][5:], l["b"][5:]) for l in correr(dados).ligacoes if fontes(l) != ["gerencia"])
        lldp = lambda nome: [item("1", "tv.lldp.rem.walk", valor=walk_rem((5, 1, nome, "ether1"))),
                             item("1", "tv.lldp.loc.walk", valor=walk_loc({5: "ether5"}))]
        for nome, itens in (("a descrição serve às duas", [porta("1", "ether5", "BRAVO")]),
                            ("e pelo prefixo numérico também", [porta("1", "ether5", "10.2-CRS-BRAVO-100")]),
                            ("o IP é o das duas", lldp("192.0.2.2"))):
            with self.subTest(nome):
                resultado = correr(montar(*itens))
                self.assertEqual([p for p in resultado.pendentes if p["host"] == "1"], [])
                self.assertEqual(ligados(montar(*itens)), [("1", "3")])  # a que lê as portas, e não a de menor id
        # O nome de qualquer uma vale para a principal: senão o mesmo cabo sairia duas vezes. E uma visão não é vizinha da outra.
        self.assertEqual(ligados(montar(*lldp("10.2-SWT-BRAVO--VISTA-NORTE"), porta("1", "ether5", "BRAVO"))), [("1", "3")])
        self.assertEqual(ligados(montar(porta("3", "ether9", "SWT-BRAVO--VISTA-NORTE"), porta("3", "ether8", "192.0.2.2"))), [])
        # Mais alguém com o nome: aí é ambíguo de verdade, e as visões contam como um candidato.
        dados = montar(porta("1", "ether5", "BRAVO"))
        do_host(dados, "4").update(host="10.4-OLT-BRAVO", name="10.4-OLT-BRAVO")
        (caso,) = correr(dados).pendentes
        self.assertEqual(caso["candidatos"], ("3", "4"))
        # Entre as que leem portas, a que a equipe pôs no mapa; sem mapa, a de menor id.
        for mapa, principal in (("3", "3"), ("", "2")):
            self.assertEqual(ligados(montar(porta("2", "ether1"), *lldp("192.0.2.2"), mapa=mapa)), [("1", principal)])
        # As duas no mesmo mapa são dois equipamentos para quem o desenhou (medido: as duas pontas de um enlace de rádio com o
        # mesmo IP no cadastro). O IP não tem dono, e uma continua podendo ser vizinha da outra.
        sinal = item("3", "sinal[2.0.0.0.0.2]", "10.2-SWT-BRAVO--VISTA-NORTE (Sinal)", "-60")
        self.assertEqual(ligados(montar(porta("2", "ether1"), sinal, *lldp("192.0.2.2"), mapa="23")), [("2", "3")])
        self.assertEqual(ligados(montar(porta("2", "ether1"), sinal, mapa="3")), [])
        ip_repetido = montar(porta("2", "ether1"), item("1", "tv.ip.walk", valor=".1.3.6.1.2.1.4.20.1.3.192.0.2.1 = IpAddress: 255.255.255.252"), mapa="23")
        self.assertEqual(ligados(ip_repetido), [])  # na rede do roteador também: na /30 não cabem três
        self.assertEqual(ligados(montar(*lldp("192.0.2.2"), mapa="2")), [("1", "3")])  # ler as portas vence estar no mapa
        # O que qualquer visão lê é do equipamento: com o template nas duas, sai uma ligação só, sem conflito e com os pontos das duas
        # pontas. A porta que só a outra visão lê também diz o estado, e a sessão OSPF dela é da principal.
        volta = [i for h in "23" for i in (item(h, "tv.lldp.rem.walk", valor=walk_rem((7, 1, "10.1-RTR-ALFA", "ether5"))),
                                           item(h, "tv.lldp.loc.walk", valor=walk_loc({7: "ether1"})))]
        (cabo,) = entre(correr(montar(porta("1", "ether5"), *lldp("10.2-SWT-BRAVO"), *volta)), "1", "3")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["confianca"], cabo["conflito"]), ("ether5", "ether1", 99, False))
        so_na_outra = montar(porta("1", "ether5", "BRAVO"), porta("2", "ether9", "10.1-RTR-ALFA", valor="2"), mapa="3")
        self.assertEqual([(l["porta_b"], l["estado"]) for l in entre(correr(so_na_outra), "1", "3")], [("ether9", "queda")])
        ospf = [item("2", "ospf.interface.state[198.51.100.2]", valor="4"), item("1", "ospf.neighbor.state[198.51.100.2]", valor="8"),
                item("2", "ospf.neighbor.state[198.51.100.1]", valor="8"), item("1", "ospf.interface.state[198.51.100.1]", valor="4")]
        self.assertEqual([l["confianca"] for l in entre(correr(montar(*ospf)), "1", "3")], [95])
        # Sem leitura na principal, vale a da outra visão.
        parado = {**porta("3", "ether9", "10.1-RTR-ALFA", valor=""), "lastclock": "0"}
        self.assertEqual(entre(correr(montar(parado, porta("2", "ether9", "10.1-RTR-ALFA", valor="2"), mapa="3")), "1", "3")[0]["estado"], "queda")
        # O papel de AP ou ST pode estar no nome de uma só.
        enlace = rede("10.1-ALFA-BRAVO", "10.1-AP-ALFA-BRAVO", "10.2-ST-BRAVO-ALFA", itens=[porta("1", "ether1")])
        for h, ip in zip(enlace["host.get"], ("192.0.2.1", "192.0.2.1", "192.0.2.2")):
            h["interfaces"][0]["ip"] = ip
        self.assertEqual(ligados(enlace), [("1", "3")])
        # Nome espelhado e tag, também.
        espelho = rede("10.1-SWT-ALFA", "PTP-ALFA-BRAVO", "PTP-BRAVO-ALFA", itens=[porta("1", "ether1")])
        espelho["host.get"][1]["interfaces"][0]["ip"] = "192.0.2.1"
        self.assertEqual(ligados(espelho), [("1", "3")])
        com_tag = montar()
        do_host(com_tag, "2")["tags"] = [{"tag": "nt:uplink", "value": "10.4-SWT-CHARLIE:ether7"}]
        self.assertEqual(ligados(com_tag), [("3", "4")])
        # Desenhada no mapa a outra visão, o mapa mostra a principal, com a linha dela.
        no_mapa = montar(mapa="12")
        no_mapa["map.get"][0]["links"] = [{"linkid": "1", "selementid1": "1", "selementid2": "2", "label": ""}]
        self.assertEqual([m["hosts"] for m in correr(no_mapa).mapas if m["id"] == "zabbix:7"], [["1", "3"]])
        self.assertEqual(ligados(no_mapa), [("1", "3")])
        # O ping é de cada origem: a que não alcança o equipamento cai sozinha, mesmo que a principal não tenha ping.
        do_item(no_mapa, "2", "icmpping")["lastvalue"] = "0"
        for _ in range(2):
            self.assertEqual([no(correr(no_mapa), f"host:{h}")["estado"] for h in "23"], ["queda", "vivo"])
            no_mapa["item.get"] = [i for i in no_mapa["item.get"] if (i["hostid"], i["key_"]) != ("3", "icmpping")]
        # Quem divide IP com quem divide IP é o mesmo equipamento. O IP de quem não tem IP não junta ninguém.
        tres = ler(rede("A", "B", "C", "D", "E"))
        for h, ips in zip(tres.hosts, (["192.0.2.1"], ["192.0.2.1", "192.0.2.9"], ["192.0.2.9"], ["127.0.0.1"], ["127.0.0.1"])):
            h["interfaces"] = [{"type": "2", "ip": ip, "available": "1", "main": "1"} for ip in ips]
        self.assertEqual(provas.visoes(tres), dict.fromkeys("123", ("1", "2", "3")))

    def test_rd14_nome_da_porta_local_vem_da_tabela_local_antes_do_ifindex(self):
        """O número do LLDP é a porta local, não o ifIndex: aqui o 13 do LLDP é a Eth3/1 e o ifIndex 13 é uma VLAN."""
        dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[
            item("1", "tv.lldp.rem.walk", valor=walk_rem((13, 1, "10.2-RTR-BRAVO", "ether2"))),
            item("1", "tv.lldp.loc.walk", valor=walk_loc({13: "Eth3/1"})),
            item("1", "ifOperStatus[13]", "Interface Vlan13(): Operational status", "1"),
            item("1", "ifOperStatus[3001]", "Interface Ethernet3/1(): Operational status", "1")])
        (cabo,) = entre(correr(dados), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["camada"], cabo["vlans"]), ("Eth3/1", "ether2", "fisica", []))
        # Sem nome na tabela local (o id é só um número, ou um MAC), vale o ifName.
        for sem_nome in ("3001", "02:00:00:00:00:66"):
            do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] = walk_rem((3001, 1, "10.2-RTR-BRAVO", "ether2"))
            do_item(dados, "1", "tv.lldp.loc.walk")["lastvalue"] = walk_loc({3001: sem_nome})
            self.assertEqual(entre(correr(dados), "1", "2")[0]["porta_a"], "Ethernet3/1", sem_nome)

    def test_rd04_hexadecimal_quebrado_em_linhas_e_um_valor_so(self):
        """O Zabbix quebra o Hex-STRING do walk a cada 16 bytes. Nome de porta do DmOS passa disso, e cortado ele não é
        porta de ninguém."""
        def em_hex(texto: str) -> str:
            octetos = [f"{o:02X} " for o in texto.encode()]
            return "Hex-STRING: " + "\n".join("".join(octetos[i:i + 16]) for i in range(0, len(octetos), 16))

        rem, loc = ".1.3.111.2.802.1.1.13.1.4.1.1.", ".1.3.111.2.802.1.1.13.1.3.7.1."
        aqui, la = "ten-gigabit-ethernet-1/1/1", "ten-gigabit-ethernet-1/1/24"
        dados = rede("10.1-SWT-ALFA", "10.2-RTR-BRAVO-DO-NORTE", itens=[
            item("1", "tv.lldp.rem.walk", valor="\n".join((f"{rem}8.0.9.1.1 = {em_hex(la)}",
                                                            f"{rem}10.0.9.1.1 = {em_hex('10.2-RTR-BRAVO-DO-NORTE')}"))),
            item("1", "tv.lldp.loc.walk", valor=f"{loc}3.9 = {em_hex(aqui)}\n{loc}4.9 = STRING: \"texto livre\""),
            porta("1", aqui), porta("2", la)])
        (cabo,) = entre(correr(dados), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["veredito"]), (aqui, la, "confirmada"))
        # No limite do Zabbix o corte pode cair no meio da continuação: o valor inteiro fica de fora, não a metade.
        cortado = f".{loc[1:]}3.9 = {em_hex(aqui)}"[:-3]
        for corte in (cortado, cortado[:-1], cortado[:-2]):  # no fim do byte, no meio dele e antes dele
            enchimento = "x" * (65535 - len('.1.2 = STRING: ""\n') - len(corte))
            cheio = f'.1.2 = STRING: "{enchimento}"\n{corte}'
            self.assertEqual([valor for _, valor in provas.ler_walk(cheio)], [enchimento])

    def test_rd04_id_de_porta_com_a_mib_carregada_no_zabbix(self):
        """Com o pacote de MIBs do fabricante na pasta do Zabbix, o id da porta sai pela dica `1x:` da MIB: medido no
        Zabbix 7.0 de teste, com equipamento simulado."""
        def dica(texto: str) -> str:
            return "STRING: \"" + ":".join(f"{o:x}" for o in texto.encode()) + "\""

        rem, loc = ".1.3.111.2.802.1.1.13.1.4.1.1.", ".1.3.111.2.802.1.1.13.1.3.7.1."
        aqui = "ten-gigabit-ethernet-1/1/1"
        for anunciada, esperada in ((dica("ether2"), "ether2"),            # seis letras: tem a forma de um MAC
                                    (dica("ether2\0"), "ether2"),          # o NUL do fim sai como `0`, sem o par
                                    ('STRING: "2:0:0:0:0:2"', None),       # MAC pela mesma dica: não é porta
                                    ('STRING: "1:24"', "1:24")):           # porta que se chama assim mesmo
            with self.subTest(anunciada):
                dados = rede("10.1-SWT-ALFA", "10.2-RTR-BRAVO", itens=[
                    item("1", "tv.lldp.rem.walk", valor="\n".join((
                        f'{rem}6.0.9.1.1 = STRING: "2:0:0:0:0:2"', f"{rem}8.0.9.1.1 = {anunciada}",
                        f'{rem}10.0.9.1.1 = STRING: "10.2-RTR-BRAVO"'))),
                    item("1", "tv.lldp.loc.walk", valor=f"{loc}3.9 = {dica(aqui)}\n{loc}4.9 = STRING: \"texto livre\""),
                    porta("1", aqui), porta("2", "ether2"), porta("2", "1:24")])
                (cabo,) = entre(correr(dados), "1", "2")
                self.assertEqual((cabo["porta_a"], cabo["porta_b"]), (aqui, esperada))

    def test_walk_com_linha_pela_metade_nao_vira_valor(self):
        oid = "1.0.8802.1.1.2.1.3.7.1.3.27"
        inteiro = f'.{oid} = STRING: "sfp-sfpplus2"\n.{oid} = INTEGER: 6\n.{oid} = ""\n.{oid} = Hex-STRING: 00 01 '
        self.assertEqual([valor for _, valor in provas.ler_walk(inteiro)], ["sfp-sfpplus2", "6", "", "00 01"])
        for cortada in (f'.{oid} = STRING: "sfp-sfppl', f".{oid} = STRI", f".{oid}",
                        f".{oid} = No Such Instance currently exists at this OID"):
            self.assertEqual(list(provas.ler_walk(cortada)), [], cortada)
        # No limite do Zabbix (65.535 caracteres) a última linha é suspeita mesmo quando parece inteira.
        cortada = f".{oid}.2 = INTEGER: 12"  # no equipamento era 123456
        enchimento = "x" * (65535 - len(f'.{oid}.1 = STRING: ""\n') - len(cortada))
        cheio = f'.{oid}.1 = STRING: "{enchimento}"\n{cortada}'
        self.assertEqual(len(cheio), 65535)
        self.assertEqual([valor for _, valor in provas.ler_walk(cheio)], [enchimento])
        self.assertEqual([valor for _, valor in provas.ler_walk(cheio[1:])], [enchimento, "12"])  # abaixo do limite, vale

        # O walk local da amostra cortado no meio do nome da porta 27: nada de porta `sfp-sfppl`, e as ligações
        # continuam as do gabarito (a porta sai da descrição, e o vizinho, do walk remoto).
        dados = amostra()
        walk = do_item(dados, "101", "tv.lldp.loc.walk")
        walk["lastvalue"] = walk["lastvalue"][:walk["lastvalue"].index('sfp-sfpplus2"') + len("sfp-sfppl")]
        self.assertTrue(walk["lastvalue"].endswith('"sfp-sfppl'))
        resultado = correr(dados)
        self.assertEqual(resumidas(resultado), ESPERADAS)
        self.assertNotIn("sfp-sfppl'", str(resultado.nos))

    def test_rf01_cdp_com_porta_pelo_ifindex(self):
        dados = amostra()
        dados["item.get"] += [
            item("113", "ifOperStatus[5]", "Interface gigabit-ethernet-1/1/9(): Operational status", "1"),
            item("113", "cdpCacheDeviceId[5.1]", valor="10.4-SWT-DELTA"),
            item("113", "cdpCacheDevicePort[5.1]", valor="gigabit-ethernet-1/1/5"),
        ]
        (ligacao,) = entre(correr(dados), "104", "113")
        self.assertEqual((ligacao["porta_a"], ligacao["porta_b"]), ("gigabit-ethernet-1/1/5", "gigabit-ethernet-1/1/9"))
        self.assertEqual(fontes(ligacao), ["cdp", "descricao"])
        self.assertEqual((ligacao["confianca"], ligacao["conflito"]), (90 + 5 - 20, True))  # a porta ainda disputa com o mapa

    def test_rf01_bgp_de_um_lado_e_dos_dois(self):
        dados = amostra()
        dados["item.get"].append(item("103", "nt.bgp.peer.state", valor=(
            ".1.3.6.1.2.1.15.3.1.2.198.51.100.9 = INTEGER: 6\n.1.3.6.1.2.1.15.3.1.2.203.0.113.7 = INTEGER: 6")))
        resultado = correr(dados)
        (ligacao,) = entre(resultado, "103", "109")
        self.assertEqual((ligacao["camada"], ligacao["porta_a"], ligacao["porta_b"]), ("virtual", None, None))
        self.assertEqual((fontes(ligacao), ligacao["confianca"], ligacao["veredito"]), (["roteamento"], 85, "confirmada"))
        self.assertEqual(resultado.cobertura["so_gerencia"], 1)  # o 109 deixou de ser órfão
        self.assertNotIn("203.0.113.7", str(resultado.ligacoes))  # par que não é host não vira nada

        dados["item.get"].append(item("109", "hwBgpPeerState.ipv4[192.0.2.3]", valor="6"))
        self.assertEqual(entre(correr(dados), "103", "109")[0]["confianca"], 95)  # a mesma fonte das duas pontas

    def test_rd14_vizinho_ospf_na_chave_casa_pelo_ip_da_interface_ospf_do_outro(self):
        """O template do provedor põe o IP do vizinho na chave, e esse IP é o do enlace, não o de gerência: o
        dono é o host que tem a interface OSPF com ele."""
        dados = amostra()
        dados["item.get"] += [item("103", "ospf.neighbor.state[203.0.113.9]", valor="8"),
                              item("109", "ospf.interface.state[203.0.113.9]", valor="4")]
        resultado = correr(dados)
        (ligacao,) = entre(resultado, "103", "109")
        self.assertEqual((ligacao["camada"], ligacao["porta_a"], ligacao["porta_b"]), ("virtual", None, None))
        self.assertEqual((fontes(ligacao), ligacao["confianca"], ligacao["veredito"]), (["roteamento"], 85, "confirmada"))
        self.assertEqual(ligacao["provas"][0]["texto"], "sessão OSPF com 203.0.113.9 UP")
        self.assertEqual(resultado.cobertura["so_gerencia"], 1)  # o 109 deixou de ser órfão

        dos_dois = amostra()  # cada ponta vê a outra: a mesma fonte das duas pontas
        dos_dois["item.get"] += dados["item.get"][-2:] + [item("109", "ospf.neighbor.state[203.0.113.10]", valor="8"),
                                                          item("103", "ospf.interface.state[203.0.113.10]", valor="4")]
        self.assertEqual(entre(correr(dos_dois), "103", "109")[0]["confianca"], 95)

        # O mesmo IP no cadastro de outro host (o host só de ping do enlace): vence quem tem a interface OSPF.
        ping = amostra()
        ping["item.get"] += [item("103", "ospf.neighbor.state[192.0.2.14]", valor="8"),   # 192.0.2.14 é o cadastro do 114
                             item("109", "ospf.interface.state[192.0.2.14]", valor="4")]
        resultado = correr(ping)
        self.assertEqual(fontes(entre(resultado, "103", "109")[0]), ["roteamento"])
        self.assertFalse(any("roteamento" in fontes(l) for l in entre(resultado, "103", "114")))
        vizinho, do_109 = dados["item.get"][-2:]
        do_110 = {**item("110", "ospf.interface.state[203.0.113.9]", valor="4"), "state": "1"}
        mudou = amostra()  # o IP foi do 110 para o 109: o item que o 110 guarda, já não suportado, não disputa
        mudou["item.get"] += [vizinho, do_109, do_110]
        self.assertEqual(fontes(entre(correr(mudou), "103", "109")[0]), ["roteamento"])
        sumiu = amostra()  # a interface deixou de ser lida no dono: ele ainda vence o cadastro de outro host (o 114)
        sumiu["item.get"] += [item("103", "ospf.neighbor.state[192.0.2.14]", valor="8"),
                              {**item("109", "ospf.interface.state[192.0.2.14]", valor="4"), "state": "1"}]
        self.assertEqual(fontes(entre(correr(sumiu), "103", "109")[0]), ["roteamento"])
        sem_ospf = amostra()  # sem interface OSPF com o IP, vale o cadastro
        sem_ospf["item.get"].append(item("103", "ospf.neighbor.state[198.51.100.9]", valor="8"))
        self.assertEqual(fontes(entre(correr(sem_ospf), "103", "109")[0]), ["roteamento"])

        # RD-06: item de sessão de roteamento não vira porta do host, nem se o template o chamar de "Interface ...".
        for chave in ("ospf.interface.state[203.0.113.9]", "ospf.neighbor.state[203.0.113.9]", "hwBgpPeerState.ipv4[203.0.113.9]"):
            self.assertIsNone(provas.interfaces.interface_do_item("Interface 203.0.113.9: estado", chave), chave)

        bgp = amostra()  # o IP da interface OSPF é IP do host para qualquer fonte: o par de BGP também o acha
        bgp["item.get"] += [item("103", 'hwBgpPeerState.ipv4["203.0.113.9"]', valor="6"), do_109]  # a chave pode vir com aspas
        self.assertEqual(entre(correr(bgp), "103", "109")[0]["provas"][0]["texto"], "sessão BGP com 203.0.113.9 UP")

        for nome, extra in (
                ("sem interface OSPF com esse IP em host nenhum", [item("103", "ospf.neighbor.state[203.0.113.9]", valor="8")]),
                ("o IP em dois hosts não tem dono", dados["item.get"][-2:] + [item("110", "ospf.interface.state[203.0.113.9]", valor="4")]),
                ("o IP é do próprio host", [item("103", "ospf.neighbor.state[203.0.113.9]", valor="8"),
                                            item("103", "ospf.interface.state[203.0.113.9]", valor="4")]),
                ("vizinho que não chegou a `full`, sem memória", [item("103", "ospf.neighbor.state[203.0.113.9]", valor="4"),
                                                                 item("109", "ospf.interface.state[203.0.113.9]", valor="4")]),
                ("item não suportado guarda o último valor: o par que saiu da tabela não está de pé",
                 [{**item("103", "ospf.neighbor.state[203.0.113.9]", valor="8"), "state": "1"},
                  {**item("103", "hwBgpPeerState.ipv4[203.0.113.9]", valor="6"), "state": "1"},
                  item("109", "ospf.interface.state[203.0.113.9]", valor="4")]),
                ("a interface OSPF sozinha não é vizinho", [item("109", "ospf.interface.state[203.0.113.9]", valor="4")]),
                ("quem só vê o vizinho não é dono do IP dele", [item("103", "ospf.neighbor.state[203.0.113.9]", valor="8"),
                                                                item("104", "ospf.neighbor.state[203.0.113.9]", valor="8")])):
            with self.subTest(nome):
                outros = amostra()
                outros["item.get"] += extra
                self.assertEqual([l["id"] for l in correr(outros).ligacoes if "roteamento" in fontes(l)], [])

    def test_rd15_ospf_sem_porta_se_junta_ao_unico_cabo_do_par(self):
        dados = amostra()
        dados["item.get"].append(item("101", "nt.ospf.nbr.state", valor=".1.3.6.1.2.1.14.10.1.6.192.0.2.2.0 = INTEGER: 8"))
        (ligacao,) = entre(correr(dados), "101", "102")
        self.assertEqual((ligacao["id"], ligacao["camada"]), ("lig:8899601a18b3", "fisica"))
        self.assertEqual((fontes(ligacao), ligacao["confianca"]), (["descricao", "lldp", "roteamento"], 99))  # 100, limitada a 99
        # Zabbix 8.0: a tabela que esvaziou deixa o item não suportado, ainda com a sessão antiga no último valor. Não é prova de hoje.
        dados["item.get"][-1].update(state="1", error="No Such Instance currently exists at this OID")
        self.assertEqual(fontes(entre(correr(dados), "101", "102")[0]), ["descricao", "lldp"])

    def test_rd15_prova_sem_porta_com_dois_cabos_vira_ligacao_propria(self):
        dados = amostra()
        dados["item.get"] += [
            item("113", "ifOperStatus[5]", "Interface gigabit-ethernet-1/1/9(): Operational status", "1"),
            item("113", "ifOperStatus[6]", "Interface gigabit-ethernet-1/1/10(): Operational status", "1"),
            item("113", "cdpCacheDeviceId[5.1]", valor="10.4-SWT-DELTA"),
            item("113", "cdpCacheDevicePort[5.1]", valor="gigabit-ethernet-1/1/5"),
        ]
        dados["map.get"][0]["selements"].append({"selementid": "5", "elementtype": "0", "elements": [{"hostid": "113"}]})
        dados["map.get"][0]["links"].append({"linkid": "9", "selementid1": "1", "selementid2": "5", "label": ""})
        (um_cabo,) = entre(correr(dados), "104", "113")  # um cabo só: o mapa, sem porta, se junta a ele
        self.assertEqual(fontes(um_cabo), ["cdp", "descricao", "mapa"])

        dados["item.get"] += [item("113", "cdpCacheDeviceId[6.1]", valor="10.4-SWT-DELTA"),
                              item("113", "cdpCacheDevicePort[6.1]", valor="gigabit-ethernet-1/1/6")]
        cabos = {(l["porta_a"], l["porta_b"]): fontes(l) for l in entre(correr(dados), "104", "113")}
        self.assertEqual(cabos, {("gigabit-ethernet-1/1/5", "gigabit-ethernet-1/1/9"): ["cdp", "descricao"],
                                 ("gigabit-ethernet-1/1/6", "gigabit-ethernet-1/1/10"): ["cdp"],
                                 (None, None): ["mapa"]})

    def test_rd14_descricao_em_tunel_e_virtual_e_o_roteamento_sobre_ele_e_vpn(self):
        dados = amostra()
        dados["item.get"].append(porta("103", "gre-tunel1", "LINK-SWT-IOTA"))
        (tunel,) = entre(correr(dados), "103", "113")
        self.assertEqual((tunel["porta_a"], tunel["camada"], tunel["transporte"], tunel["confianca"]),
                         ("gre-tunel1", "virtual", ["vpn"], 65))
        dados["item.get"].append(item("103", "nt.bgp.peer.state", valor=".1.3.6.1.2.1.15.3.1.2.192.0.2.13 = INTEGER: 6"))
        (tunel,) = entre(correr(dados), "103", "113")
        self.assertEqual((fontes(tunel), tunel["transporte"], tunel["confianca"]), (["descricao", "roteamento"], ["tcp", "vpn"], 90))

    def test_rd15_ia_nao_soma_fonte_adicional_e_mapa_nao_ganha_o_mais_10(self):
        def itens(*pares):
            return [correlacao._Item(None, None, de_a, False, provas.Prova(fonte, "host:1", "host:1", None, "host:2", None, ""))
                    for fonte, de_a in pares]

        self.assertEqual(correlacao._confianca(itens(("ia", True)), False), 60)
        self.assertEqual(correlacao._confianca(itens(("ia", True), ("descricao", True)), False), 65)
        self.assertEqual(correlacao._confianca(itens(("mapa", True), ("mapa", False)), False), 75)
        self.assertEqual(correlacao._confianca(itens(("gerencia", True)), True), 1)  # limitada a 1–99
        self.assertEqual(correlacao._confianca(itens(("manual", True), ("mapa", True)), True), 100)

    def test_rd14_sessao_caida_so_prova_ligacao_se_ja_esteve_de_pe(self):
        de_pe, caida = amostra(), amostra()
        de_pe["item.get"].append(item("103", "nt.bgp.peer.state", valor=".1.3.6.1.2.1.15.3.1.2.198.51.100.9 = INTEGER: 6"))
        caida["item.get"].append(item("103", "nt.bgp.peer.state", valor=".1.3.6.1.2.1.15.3.1.2.198.51.100.9 = INTEGER: 1"))
        self.assertEqual(entre(correr(caida), "103", "109"), [])  # nunca esteve de pé: não é ligação

        ciclo = servidor.Ciclo(banco.abrir())
        with self.assertLogs("agente.servidor"):
            ciclo(ler(de_pe), True)
            (ligacao,) = entre(ciclo(ler(caida), True), "103", "109")
        self.assertEqual((ligacao["estado"], ligacao["epicentro"], fontes(ligacao)), ("queda", True, ["roteamento"]))
        with self.assertLogs("agente.servidor"):  # RD-20: só lldp, cdp, ssh e rádio voltam ao funil sem serem vistos
            self.assertEqual(entre(ciclo(ler(), True), "103", "109"), [])

    def test_rd14_sessao_que_saiu_da_tabela_esta_fora_do_ar(self):
        """Medido em produção: quando o vizinho OSPF some, a descoberta do Zabbix desliga o item dele na hora, e o agente
        só lê item ligado. A ligação tem de ficar em queda, e não sumir do mapa."""
        vizinho = item("103", "ospf.neighbor.state[203.0.113.9]", valor="8")
        dono = item("109", "ospf.interface.state[203.0.113.9]", valor="4")
        do_103 = item("103", "ospf.interface.state[203.0.113.10]", valor="4")  # o 103 ainda entrega a tabela OSPF
        parado = {**vizinho, "state": "1"}
        sem_valor = {**vizinho, "lastvalue": "0", "lastclock": "0"}  # recriado, ou há mais de um dia sem coleta
        fora = ("queda", True, ["sessão OSPF de 203.0.113.10 com 203.0.113.9 fora do ar"])
        bgp = "nt.bgp.peer.state"
        linha = ".1.3.6.1.2.1.15.3.1.2.%s = INTEGER: 6"
        for nome, antes, depois, esperado in (
                ("o item sumiu", [vizinho, dono, do_103], [dono, do_103], fora),
                ("o item ficou não suportado", [vizinho, dono, do_103], [parado, dono, do_103], fora),
                ("a linha sumiu do walk", [item("103", bgp, valor=linha % "198.51.100.9" + "\n" + linha % "192.0.2.14")],
                 [item("103", bgp, valor=linha % "192.0.2.14")], ("queda", True, ["sessão BGP com 198.51.100.9 fora do ar"])),
                ("BGP não suportado, com o 6 guardado",
                 [item("103", "hwBgpPeerState.ipv4[198.51.100.9]", valor="6"), item("103", "hwBgpPeerState.ipv4[203.0.113.77]", valor="6")],
                 [{**item("103", "hwBgpPeerState.ipv4[198.51.100.9]", valor="6"), "state": "1"},
                  item("103", "hwBgpPeerState.ipv4[203.0.113.77]", valor="6")],
                 ("queda", True, ["sessão BGP com 198.51.100.9 fora do ar"])),
                ("o item está sem leitura: não se sabe, e a ligação fica como estava", [vizinho, dono, do_103],
                 [sem_valor, dono, do_103], ("vivo", False, ["sessão OSPF de 203.0.113.10 com 203.0.113.9 sem leitura"])),
                ("o walk deu erro, com o 6 guardado: não se sabe, e a ligação fica como estava", [item("103", bgp, valor=linha % "198.51.100.9")],
                 [{**item("103", bgp, valor=linha % "198.51.100.9"), "state": "1", "error": "Timeout while connecting"}],
                 ("vivo", False, ["sessão BGP com 198.51.100.9 sem leitura"])),
                ("o host parou de entregar a tabela toda: não se sabe", [vizinho, dono, do_103],
                 [parado, dono, {**do_103, "state": "1"}], None),
                ("o walk veio vazio: não se sabe", [item("103", bgp, valor=linha % "198.51.100.9")], [item("103", bgp)], None),
                ("a outra ponta ainda vê a sessão de pé", [vizinho, dono, do_103],
                 [dono, do_103, item("109", "ospf.neighbor.state[203.0.113.10]", valor="8")],
                 ("vivo", False, ["sessão OSPF de 203.0.113.10 com 203.0.113.9 fora do ar", "sessão OSPF de 203.0.113.9 com 203.0.113.10 UP"])),
                ("a tabela foi recriada e ainda não tem leitura: não se sabe", [vizinho, dono, do_103],
                 [dono, {**sem_valor, "key_": "ospf.neighbor.state[203.0.113.77]"}, {**do_103, "lastclock": "0"}], None),
                ("caiu um de dois enlaces do par", [vizinho, dono, do_103],
                 [item("103", "ospf.neighbor.state[203.0.113.13]", valor="8"),
                  item("109", "ospf.interface.state[203.0.113.13]", valor="4")],
                 ("vivo", False, ["sessão OSPF com 203.0.113.13 UP"])),
                ("o IP passou para outro host", [vizinho, dono, do_103],
                 [vizinho, do_103, item("110", "ospf.interface.state[203.0.113.9]", valor="4")], None)):
            with self.subTest(nome), self.assertLogs("agente.servidor"):
                primeiro, segundo = amostra(), amostra()
                primeiro["item.get"] += antes
                segundo["item.get"] += depois
                ciclo = servidor.Ciclo(banco.abrir())
                self.assertEqual(entre(ciclo(ler(primeiro), True), "103", "109")[0]["estado"], "vivo")
                ligacoes = entre(ciclo(ler(segundo), True), "103", "109")
                self.assertEqual([(l["estado"], l["epicentro"], [p["texto"] for p in l["provas"]]) for l in ligacoes],
                                 [esperado] if esperado else [])
        primeiro, segundo = amostra(), amostra()  # o 109 saiu do Zabbix: a sessão lembrada não aponta para ninguém
        primeiro["item.get"] += [vizinho, dono, do_103]
        segundo["item.get"] = [i for i in segundo["item.get"] if i["hostid"] != "109"] + [do_103]
        segundo["host.get"] = [h for h in segundo["host.get"] if h["hostid"] != "109"]
        ciclo = servidor.Ciclo(banco.abrir())
        with self.assertLogs("agente.servidor"):
            ciclo(ler(primeiro), True)
            resultado = ciclo(ler(segundo), True)
        self.assertNotIn("host:109", str(resultado.ligacoes))

    def test_rd14_par_ap_e_st_com_ips_seguidos(self):
        """As duas pontas de um enlace de rádio: papéis opostos no nome, IPs de gerência seguidos e palavra em comum.
        Medido na rede real: 57 de 59 pares que dava para conferir por outra prova se confirmaram."""
        casos = (
            ("o par", ["10.1-AP-ALFA-BRAVO", "10.2-ST-BRAVO-ALFA"], [], [("1", "2")]),
            ("a ordem dos IPs não importa", ["10.1-ST-BRAVO-ALFA", "10.2-AP-ALFA-BRAVO"], [], [("1", "2")]),
            ("em fila, vale quem tem mais palavras em comum",
             ["10.1-AP-ALFA-BRAVO", "10.2-ST-BRAVO-ALFA", "10.3-AP-ALFA-CHARLIE", "10.4-ST-CHARLIE-ALFA"], [], [("1", "2"), ("3", "4")]),
            ("empate de palavras: o AP vem antes da ST", ["10.1-AP-ALFA", "10.2-ST-ALFA", "10.3-AP-ALFA", "10.4-ST-ALFA"], [],
             [("1", "2"), ("3", "4")]),
            ("palavra abreviada vale pelo começo", ["10.1-AP-CHAR-ALFA", "10.2-ST-CHARLIE"], [], [("1", "2")]),
            ("a palavra inteira desempata da abreviada",
             ["10.1-AP-CHARLIE-BRAVO", "10.2-ST-BRAVO-CHARLIE", "10.3-AP-CHARLES-BRAVO"], [], [("1", "2")]),
            ("e vence o AP que vem antes", ["10.1-AP-CHARLES-BRAVO", "10.2-ST-BRAVO-CHARLIE", "10.3-AP-CHARLIE-BRAVO"], [], [("2", "3")]),
            ("sem palavra em comum", ["10.1-AP-ALFA", "10.2-ST-BRAVO"], [], []),
            ("dois AP", ["10.1-AP-ALFA", "10.2-AP-ALFA-DOIS"], [], []),
            ("IPs que não são seguidos", ["10.1-AP-ALFA", "10.9-SWT-DELTA", "10.3-ST-ALFA"], [], []),
            ("painel atende cliente", ["10.1-AP-PAINEL-ALFA", "10.2-ST-ALFA"], [], []),
            ("a antena já lista outra estação", ["10.1-AP-ALFA", "10.2-ST-ALFA", "10.7-ST-CHARLIE"],
             [item("1", "sinal[2.0.0.0.0.7]", nome="10.7-ST-CHARLIE (Sinal)")], []))
        for nome, nomes, itens, pares in casos:
            with self.subTest(nome):
                resultado = correr(rede(*nomes, itens=itens))
                achados = [l for l in resultado.ligacoes if "par_ptp" in fontes(l)]
                self.assertEqual([(l["a"][5:], l["b"][5:]) for l in achados], pares)
                for l in achados:
                    self.assertEqual((l["confianca"], l["veredito"], l["camada"], l["transporte"]), (70, "provavel", "fisica", ["radio"]))
        (par,) = entre(correr(rede("10.1-AP-CHAR-ALFA", "10.2-ST-ALFA-CHARLIE")), "1", "2")
        self.assertEqual([p["texto"] for p in par["provas"]], ["par AP e ST: IPs seguidos e ALFA, CHAR/CHARLIE nos dois nomes"])
        dois_no_ip = rede("10.1-AP-ALFA", "10.2-ST-ALFA", "10.3-ST-ALFA")  # o mesmo IP em dois hosts é um equipamento só (RD-02)
        dois_no_ip["host.get"][2]["interfaces"][0]["ip"] = "192.0.2.2"
        self.assertEqual([(l["a"], l["b"]) for l in correr(dois_no_ip).ligacoes if "par_ptp" in fontes(l)], [("host:1", "host:2")])
        com_sinal = correr(rede("10.1-AP-ALFA", "10.2-ST-ALFA", itens=[item("1", "sinal[2.0.0.0.0.2]", nome="10.2-ST-ALFA (Sinal)")]))
        (enlace,) = entre(com_sinal, "1", "2")  # a estação medida confirma o par
        self.assertEqual((fontes(enlace), enlace["confianca"], enlace["veredito"]), (["par_ptp", "radio"], 90, "confirmada"))

    def test_rd14_rede_ligada_ao_roteador_diz_onde_esta_quem_nao_se_anuncia(self):
        """O rádio não publica vizinho. O roteador da torre publica os próprios IPs com a máscara, e o IP do rádio cai em
        uma dessas redes: é a interface em que ele está. Vale para qualquer host e fabricante."""
        def tabela(hid, *enderecos):
            linhas = []
            for ip, mascara, numero, nome in enderecos:
                linhas += [f".1.3.6.1.2.1.4.20.1.2.{ip} = INTEGER: {numero}", f".1.3.6.1.2.1.4.20.1.3.{ip} = IpAddress: {mascara}",
                           f'.1.3.6.1.2.1.31.1.1.1.1.{numero} = STRING: "{nome}"']
            return item(hid, "tv.ip.walk", valor="\n".join(linhas))
        def montar(ips, *itens):
            dados = rede(*(f"10.{n}-HOST-{nome}" for n, nome in enumerate(("ALFA", "BRAVO", "CHARLIE", "DELTA")[:len(ips)], 1)), itens=itens)
            for h, ip in zip(dados["host.get"], ips):
                h["interfaces"][0]["ip"] = ip
            return dados
        def da_rede(resultado):
            return sorted((l["a"][5:], l["b"][5:]) for l in resultado.ligacoes if "rede" in fontes(l))
        p30, p27, p24 = "255.255.255.252", "255.255.255.224", "255.255.255.0"

        # A rede /30 do painel fica na ether5 do roteador.
        rb = tabela("1", ("198.51.100.1", p30, 7, "ether5"))
        (cabo,) = entre(correr(montar(["192.0.2.1", "198.51.100.2"], rb)), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["camada"], cabo["confianca"], cabo["veredito"]), ("ether5", "virtual", 70, "provavel"))
        self.assertEqual([p["texto"] for p in cabo["provas"]], ["ether5: 198.51.100.2 na rede 198.51.100.0/30"])
        # Interface VLAN segue a RD-12: a VLAN vai na ligação. Bridge e nome livre não são porta, e o livre não aparece (RD-26).
        for nome, porta_a, vlans, texto in (("vlan801", None, [801], "vlan801: 198.51.100.2 na rede 198.51.100.0/30"),
                                            ("bridge1", None, [], "bridge1: 198.51.100.2 na rede 198.51.100.0/30"),
                                            ("cliente fulano", None, [], "198.51.100.2 na rede 198.51.100.0/30")):
            with self.subTest(nome):
                (l,) = entre(correr(montar(["192.0.2.1", "198.51.100.2"], tabela("1", ("198.51.100.1", p30, 7, nome)))), "1", "2")
                self.assertEqual((l["porta_a"] if l["porta_a"] != SEM_PORTA else None, l["vlans"], [p["texto"] for p in l["provas"]]),
                                 (porta_a, vlans, [texto]))

        # O nome das interfaces vem em item próprio: em concentrador ele passa do limite do Zabbix, e sem o nome a ligação fica.
        so_ips = item("1", "tv.ip.walk", valor=".1.3.6.1.2.1.4.20.1.2.198.51.100.1 = INTEGER: 7\n"
                      ".1.3.6.1.2.1.4.20.1.3.198.51.100.1 = IpAddress: 255.255.255.252")
        nomes = item("1", "tv.if.walk", valor='.1.3.6.1.2.1.31.1.1.1.1.7 = STRING: "ether5"')
        for itens, porta_a in (([so_ips, nomes], "ether5"), ([nomes, so_ips], "ether5"), ([so_ips], None)):
            (l,) = entre(correr(montar(["192.0.2.1", "198.51.100.2"], *itens)), "1", "2")
            self.assertEqual(l["porta_a"], porta_a)
        # Dois roteadores na mesma rede: cada um diz a própria interface, e as duas pontas confirmam.
        outro = tabela("2", ("198.51.100.2", p30, 3, "sfp1"))
        (cabo,) = entre(correr(montar(["192.0.2.1", "192.0.2.2"], rb, outro)), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["confianca"], cabo["veredito"]), ("ether5", "sfp1", 80, "confirmada"))

        # Os 5 pontos da mesma VLAN (RD-15) só quando as duas pontas dizem a mesma.
        for do_2, confianca in (("vlan10", 85), ("vlan20", 80)):
            itens = [tabela("1", ("198.51.100.1", p30, 7, "vlan10")), tabela("2", ("198.51.100.2", p30, 3, do_2))]
            (l,) = entre(correr(montar(["192.0.2.1", "192.0.2.2"], *itens)), "1", "2")
            self.assertEqual(l["confianca"], confianca)
        # Rede maior: só entra quem não tem outra ligação, para a gerência não virar um novelo.
        wan = ("203.0.113.1", p30, 1, "sfp1")  # roteador tem mais de uma rede; quem só tem uma é switch com IP de gerência
        torre, ips = tabela("1", ("198.51.100.1", p27, 7, "bridge1"), wan), ["192.0.2.1", "198.51.100.2", "198.51.100.3", "198.51.100.4"]
        cabo_do_4 = [porta("4", "ether1", "10.3-HOST-CHARLIE")]
        self.assertEqual(da_rede(correr(montar(ips, torre))), [("1", "2"), ("1", "3"), ("1", "4")])
        self.assertEqual(da_rede(correr(montar(ips, torre, *cabo_do_4))), [("1", "2")])
        for nome, dados in {
                "rede maior que /24": montar(ips, *(tabela(h, (f"198.51.100.{h}", "255.255.254.0", 7, "ether5"), (f"203.0.113.{h}7", p30, 1, "sfp1"))
                                                    for h in "12")),
                "sem vizinho possível": montar(["192.0.2.1", "198.51.100.1"], tabela("1", ("198.51.100.1", "255.255.255.255", 7, "ether5"))),
                "máscara estragada": montar(ips, tabela("1", ("198.51.100.1", "255.0.255.0", 7, "ether5"))),
                "o IP é o do próprio roteador": montar(["192.0.2.1", "198.51.100.1"], rb),
                "o mesmo IP em dois roteadores": montar(["192.0.2.1", "192.0.2.2", "198.51.100.2"], rb, tabela("2", ("198.51.100.1", p30, 1, "ether1")))}.items():
            with self.subTest(nome):
                self.assertEqual(da_rede(correr(dados)), [])
        # O mesmo IP em dois hosts é um equipamento só (RD-02): a rede chega à visão principal.
        self.assertEqual(da_rede(correr(montar(["192.0.2.1", "198.51.100.2", "198.51.100.2"], rb))), [("1", "2")])
        # E o roteador cadastrado em duas visões, as duas com o item, é um roteador só.
        self.assertEqual(da_rede(correr(montar(["192.0.2.1", "198.51.100.2", "192.0.2.1"], rb, {**rb, "itemid": "8999", "hostid": "3"}))), [("1", "2")])
        # Dois roteadores e mais gente no enlace: os dois são vizinhos, e dos outros não se sabe em qual estão. Três: nada.
        p29 = "255.255.255.248"
        def no_enlace(*hosts, roteiam="1234"):
            return da_rede(correr(montar(ips, *(tabela(
                h, (f"198.51.100.{h}", p29, 1, "ether1"), *[(f"203.0.113.{16 * int(h) + 1}", p30, 2, "sfp1")] * (h in roteiam)) for h in hosts))))
        self.assertEqual(no_enlace("1", "2"), [("1", "2")])
        self.assertEqual(no_enlace("1", "2", "3"), [])
        # Quem só tem o IP de gerência é host da rede, tenha ou não o item: os rádios continuam no roteador.
        self.assertEqual(no_enlace("1", "2", roteiam="1"), [("1", "2"), ("1", "3"), ("1", "4")])
        self.assertEqual(no_enlace("2", roteiam=""), [])
        # Rede maior que a de enlace pode ser a gerência inteira. Dois switches nela não são vizinhos, e só o gateway, com o
        # primeiro ou o último IP, recebe os outros, tenham eles o item ou não: a implantação pela metade não muda o mapa.
        for nome, donos, achados in (
                ("sem gateway", {"1": 9, "2": 2}, []),
                ("o primeiro IP", {"1": 1}, [("1", "2"), ("1", "3"), ("1", "4")]),
                ("o último IP", {"1": 30}, [("1", "2"), ("1", "3"), ("1", "4")]),
                ("o gateway e dois switches com o item", {"1": 1, "2": 2, "3": 3}, [("1", "2"), ("1", "3"), ("1", "4")]),
                ("dois candidatos a gateway", {"1": 1, "2": 30}, [])):
            with self.subTest(nome):
                itens = [tabela(h, (f"198.51.100.{n}", p27, 7, "bridge1"), (f"203.0.113.{16 * int(h) + 1}", p30, 1, "sfp1"))
                         for h, n in donos.items()]
                self.assertEqual(da_rede(correr(montar(ips, *itens))), achados)
        # Com uma rede só é switch, mesmo com o primeiro IP: loopback e interface que a RD-09 ignora não contam como outra.
        for outra in (("203.0.113.9", "255.255.255.255", 9, "ether9"), ("203.0.113.1", p30, 9, "MEth0/0/0")):
            self.assertEqual(da_rede(correr(montar(ips, tabela("1", ("198.51.100.1", p27, 7, "bridge1"), outra)))), [])
        # Sessão que nunca esteve de pé não vai para o mapa, e por isso não conta como "outra ligação" do rádio.
        parada = [item("2", "ospf.neighbor.state[203.0.113.200]", valor="1"), item("4", "ospf.interface.state[203.0.113.200]", valor="4")]
        self.assertEqual(da_rede(correr(montar(ips, torre, *parada))), [("1", "2"), ("1", "3"), ("1", "4")])
        # O IP de gerência do próprio roteador, na mesma rede, não conta como mais um: o painel continua sendo o único.
        self.assertEqual(da_rede(correr(montar(["198.51.100.9", "198.51.100.2", "192.0.2.3"], torre, porta("2", "eth0", "10.3-HOST-CHARLIE")))), [("1", "2")])
        # Enlace de rádio não diz em que equipamento a antena está ligada por cabo: as duas pontas ainda entram.
        sinal = item("2", "sinal[2.0.0.0.0.3]", "10.3-HOST-CHARLIE (Sinal)", "-60")
        self.assertEqual(da_rede(correr(montar(ips[:3], torre, sinal))), [("1", "2"), ("1", "3")])
        # Vale a rede mais justa: o /30 do roteador 1 dentro do /24 do roteador 2.
        larga = tabela("2", ("198.51.100.254", p24, 1, "vlan10"))
        self.assertEqual(da_rede(correr(montar(["192.0.2.1", "192.0.2.2", "198.51.100.2"], rb, larga))), [("1", "3")])

        # A mesma porta com outra prova do mesmo vizinho é uma ligação só, física. Com outro vizinho no meio (um rádio em
        # ponte), são duas, sem conflito: o da rede está além dele.
        ips = ["192.0.2.1", "198.51.100.2", "192.0.2.3"]
        (cabo,) = entre(correr(montar(ips, rb, porta("1", "ether5", "10.2-HOST-BRAVO"))), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["camada"], cabo["confianca"], fontes(cabo)), ("ether5", "fisica", 75, ["descricao", "rede"]))
        resultado = correr(montar(ips, rb, porta("1", "ether5", "10.3-HOST-CHARLIE")))
        self.assertEqual([(fontes(l), l["camada"]) for b in "23" for l in entre(resultado, "1", b)], [(["rede"], "virtual"), (["descricao"], "fisica")])
        self.assertEqual(conflitos(resultado), 0)
        # Com o mapa ligando os dois, a rede soma na ligação dele, sem emprestar a porta que leva a outro.
        mapa = [{"sysmapid": "7", "name": "ANEL", "links": [{"linkid": "1", "selementid1": "1", "selementid2": "2", "label": ""}],
                 "selements": [{"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in "12"]}]
        for nome, itens, portas in (("a porta leva a outro", [rb, porta("1", "ether5", "10.3-HOST-CHARLIE")], (None, None)),
                                    ("a da outra ponta leva a outro", [rb, outro, porta("2", "sfp1", "10.3-HOST-CHARLIE")], ("ether5", None)),
                                    ("a porta é livre", [rb], ("ether5", None)),
                                    ("é túnel", [tabela("1", ("198.51.100.1", p30, 7, "gre1"))], (None, None))):
            with self.subTest(nome):
                resultado = correr({**montar(ips, *itens), "map.get": mapa})
                self.assertEqual([(fontes(l), l["camada"], l["porta_a"], l["porta_b"]) for l in entre(resultado, "1", "2")],
                                 [(["mapa", "rede"], "fisica", *portas)])
                self.assertEqual(conflitos(resultado), 0)
        # Tronco com uma VLAN e uma /30 por vizinho: a mesma porta chega a dois, e não vira conflito (RD-17).
        tronco = tabela("1", ("198.51.100.1", p30, 7, "ether5.101"), ("198.51.100.5", p30, 8, "ether5.102"))
        dois = [{**mapa[0], "links": mapa[0]["links"] + [{"linkid": "2", "selementid1": "1", "selementid2": "3", "label": ""}],
                 "selements": mapa[0]["selements"] + [{"selementid": "3", "elementtype": "0", "elements": [{"hostid": "3"}]}]}]
        subs = [porta("1", nome) for nome in ("ether5", "ether5.101", "ether5.102")]
        resultado = correr({**montar(["192.0.2.1", "198.51.100.2", "198.51.100.6"], tronco, *subs), "map.get": dois})
        self.assertEqual([(fontes(l), l["porta_a"], l["vlans"]) for b in "23" for l in entre(resultado, "1", b)],
                         [(["mapa", "rede"], None, [101]), (["mapa", "rede"], None, [102])])
        self.assertEqual(conflitos(resultado), 0)
        # O mapa que liga o rádio ao próprio roteador não conta como "outra ligação": a rede ainda soma.
        com_mais_um = montar(["192.0.2.1", "198.51.100.2", "198.51.100.3"], tabela("1", ("198.51.100.1", p29, 7, "ether5"), wan))
        self.assertEqual(da_rede(correr({**com_mais_um, "map.get": mapa})), [("1", "2"), ("1", "3")])
        # O único vizinho com dois IPs no cadastro continua único; com outro host de IP repetido na rede, já não é.
        for repetido, achados in ((False, [("1", "2")]), (True, [])):
            dados = montar(["192.0.2.1", "198.51.100.2", "192.0.2.3", "192.0.2.4"], tabela("1", ("198.51.100.1", p29, 7, "ether5"), wan),
                           porta("2", "eth0", "10.3-HOST-CHARLIE"))
            extra = [{"type": "2", "ip": "198.51.100.3", "available": "1", "main": "0"}]
            for h in (("3", "4") if repetido else ("2",)):
                do_host(dados, h)["interfaces"] += extra
            self.assertEqual([par for par in da_rede(correr(dados)) if par == ("1", "2")], achados)
        # Túnel com descrição, sessão e rede é uma ligação só.
        tunel = [tabela("1", ("198.51.100.1", p30, 7, "gre1")), tabela("2", ("198.51.100.2", p30, 9, "gre9")),
                 porta("1", "gre1", "PTP-10.2-HOST-BRAVO"), porta("2", "gre9"), item("1", "ospf.neighbor.state[198.51.100.2]", valor="8")]
        (l,) = entre(correr(montar(["192.0.2.1", "192.0.2.2"], *tunel)), "1", "2")
        self.assertEqual((fontes(l), l["porta_a"], l["porta_b"], l["camada"]), (["descricao", "rede", "roteamento"], "gre1", "gre9", "virtual"))
        # Par que já tem duas ligações: a rede do túnel não diz de qual delas fala, e não abre a terceira.
        com_mapa = {**montar(["192.0.2.1", "198.51.100.2"], tunel[0], porta("1", "gre1", "PTP-10.2-HOST-BRAVO")), "map.get": mapa}
        self.assertEqual(sorted(fontes(l) for l in entre(correr(com_mapa), "1", "2")), [["descricao"], ["mapa"]])
        # As duas portas ouvem vizinhos sem nome e são segmentos: a ligação fica em um dos hosts, senão o filtro a descarta.
        mudos = [i for h, nome in (("1", "ether5"), ("2", "sfp1")) for i in (
            item(h, "tv.lldp.rem.walk", valor=walk_rem((7, 1, None, "eth0"), (7, 2, None, "eth1"))), item(h, "tv.lldp.loc.walk", valor=walk_loc({7: nome})))]
        juntas = [l for l in correr(montar(["192.0.2.1", "192.0.2.2"], rb, outro, *mudos)).ligacoes if "rede" in fontes(l)]
        # E é uma só, das duas pontas: fica sempre o mesmo lado como host, fale quem falar.
        self.assertEqual([(l["a"], l["b"], l["porta_a"], l["confianca"]) for l in juntas], [("host:2", "segmento:1:ether5", "sfp1", 80)])
        # O IP mora no LAG, e o Zabbix não sabe que a porta do cabo é membro dele: a rede soma no cabo, não abre outro.
        ge, trunk = "GigabitEthernet0/0/1", "Eth-Trunk1"
        lag = [i for h, outro_, nome in (("1", "2", "BRAVO"), ("2", "1", "ALFA")) for i in (
            porta(h, ge), porta(h, trunk), item(h, "tv.lldp.loc.walk", valor=walk_loc({7: ge})),
            item(h, "tv.lldp.rem.walk", valor=walk_rem((7, 1, f"10.{outro_}-HOST-{nome}", ge))), tabela(h, (f"198.51.100.{h}", p30, 9, trunk)))]
        (l,) = entre(correr({**montar(["192.0.2.1", "192.0.2.2"], *lag), "map.get": mapa}), "1", "2")
        self.assertEqual((fontes(l), l["porta_a"], l["porta_b"], l["confianca"]), (["lldp", "mapa", "rede"], ge, ge, 99))
        # Interface que a RD-09 ignora não liga ninguém.
        meth = [tabela(h, (f"198.51.100.{h}", p30, 1, "MEth0/0/0")) for h in "12"]
        self.assertEqual(da_rede(correr(montar(["192.0.2.1", "192.0.2.2"], *meth))), [])

    def test_rd14_a_rede_ip_nao_esconde_a_queda_da_sessao(self):
        """A rede é configuração: continua lá com o vizinho fora do ar. Quem diz o estado é a sessão."""
        def dia(estado_ospf):
            tabelas = [item(h, "tv.ip.walk", valor=f".1.3.6.1.2.1.4.20.1.3.203.0.113.{h} = IpAddress: 255.255.255.252") for h in "12"]
            return rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[item("1", "ospf.neighbor.state[203.0.113.2]", valor=estado_ospf), *tabelas])
        ciclo = servidor.Ciclo(banco.abrir())
        with self.assertLogs("agente.servidor"):
            (de_pe,) = entre(ciclo(ler(dia("8")), True), "1", "2")
            (caida,) = entre(ciclo(ler(dia("1")), True), "1", "2")
        self.assertEqual((fontes(de_pe), de_pe["estado"]), (["rede", "roteamento"], "vivo"))
        self.assertEqual((fontes(caida), caida["estado"], caida["epicentro"]), (["rede", "roteamento"], "queda", True))
        # Sem sessão nenhuma, a rede sozinha não é queda.
        self.assertEqual(entre(correr(dia("")), "1", "2")[0]["estado"], "vivo")

    def test_rd14_so_prova_medida_diz_que_a_ligacao_esta_de_pe(self):
        """D-15 da 013: descrição, tag, mapa e decisão de pessoa dizem que a ligação existe, e não caem com a sessão OSPF."""
        ether1 = porta("1", "ether1", "10.2-RTR-BRAVO")
        aceita = {"id": "lig:x", "a": "host:1", "porta_a": None, "b": "host:2", "porta_b": None, "camada": "fisica", "veredito": "aceita",
                  "fontes": [], "autor": "7", "decidido_em": 1}
        mapa = [{"sysmapid": "7", "name": "ANEL", "links": [{"linkid": "1", "selementid1": "1", "selementid2": "2", "label": ""}],
                 "selements": [{"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in "12"]}]
        medida = item("1", "tv.lldp.rem.walk", valor=walk_rem((1, 1, "10.2-RTR-BRAVO", "ether9")))
        bgp = item("1", "nt.bgp.peer.state", valor=".1.3.6.1.2.1.15.3.1.2.192.0.2.2 = INTEGER: 6")
        for nome, itens, tag, mapas, decisoes, esperado in (
                ("descrição", [ether1], [], [], [], "queda"), ("tag", [], [{"tag": "nt:uplink", "value": "10.2-RTR-BRAVO:ether9"}], [], [], "queda"),
                ("mapa", [], [], mapa, [], "queda"), ("pessoa", [], [], [], [aceita], "queda"),
                ("vizinho medido", [ether1, medida], [], [], [], "vivo"), ("outra sessão de pé", [ether1, bgp], [], [], [], "vivo")):
            def dia(ospf, itens=itens, tag=tag, mapas=mapas):
                dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[item("1", "ospf.neighbor.state[192.0.2.2]", valor=ospf), *itens])
                do_host(dados, "1")["tags"] = tag
                return ler({**dados, "map.get": mapas})

            with self.subTest(nome):
                lembradas = correlacao.estruturar(dia("8"), (), decisoes).memoraveis
                antes, depois = (estado.calcular(correlacao.estruturar(dia(ospf), lembradas, decisoes), dia(ospf)) for ospf in "81")
                (de_pe,), (caida,) = entre(antes, "1", "2"), entre(depois, "1", "2")
                self.assertEqual((de_pe["estado"], caida["estado"], caida["epicentro"]), ("vivo", esperado, esperado == "queda"))
                self.assertEqual((caida["id"], caida["confianca"]), (de_pe["id"], de_pe["confianca"]))  # só o estado muda

    def test_rd35_a_porta_que_cita_o_vizinho_ospf_e_de_um_cabo_com_ele(self):
        """D-07 da 013: `GAMA` serve a três hosts da rede, mas só um deles é vizinho OSPF de quem escreveu."""
        nomes = ("10.1-SWT-ALFA", "10.2-SWT-GAMA", "10.3-OLT-GAMA", "10.4-RB-GAMA-NORTE", "10.5-SWT-DELTA-SUL")
        ospf = [i for a, b in (("1", "2"), ("2", "1"), ("1", "5")) for i in (item(a, f"ospf.neighbor.state[203.0.113.{b}]", valor="8"),
                                                                             item(b, f"ospf.interface.state[203.0.113.{b}]", valor="4"))]
        outro_ospf = [item("1", "ospf.neighbor.state[203.0.113.3]", valor="8"), item("3", "ospf.interface.state[203.0.113.3]", valor="4")]
        medida = [item("1", "tv.lldp.rem.walk", valor=walk_rem((1, 1, "ACME", "eth0"))), item("1", "tv.lldp.loc.walk", valor=walk_loc({1: "ether1"}))]
        so_sessao, ether1 = [(None, None, "virtual", ["roteamento"])], porta("1", "ether1", "GAMA-VL20-lag-1")
        for nome, itens, com, esperado in (
                ("a única porta", [ether1], "2", [("ether1", None, "fisica", ["descricao", "roteamento"])]),
                ("uma porta de cada lado é o mesmo cabo", [ether1, porta("2", "ether7", "ALFA")], "2",
                 [("ether1", "ether7", "fisica", ["descricao", "roteamento"])]),
                ("o vizinho já tem dois cabos até aqui: a porta não abre o terceiro", [ether1, porta("2", "ether7", "ALFA"), porta("2", "ether8", "ALFA-VL3")],
                 "2", [(None, "ether7", "fisica", ["descricao", "roteamento"]), (None, "ether8", "fisica", ["descricao", "roteamento"])]),
                ("de várias, o único LAG", [ether1, porta("1", "ether2", "GAMA"), porta("1", "lag-1", "PTP-GAMA")], "2",
                 [("lag-1", None, "fisica", ["descricao", "roteamento"])]),
                ("os membros são do LAG", [ether1, porta("1", "lag-1", "GAMA-VL20-lag-1")], "2", [("lag-1", None, "fisica", ["descricao", "roteamento"])]),
                ("várias sem LAG: não se sabe a porta", [ether1, porta("1", "ether2", "GAMA")], "2", [(None, None, "fisica", ["descricao", "roteamento"])]),
                ("o alvo só no meio do nome", [porta("1", "ether3", "DELTA")], "5", [("ether3", None, "fisica", ["descricao", "roteamento"])]),
                ("dois vizinhos OSPF citados", [ether1, *outro_ospf], "2", so_sessao), ("porta com vizinho medido", [ether1, *medida], "2", so_sessao),
                ("VLAN", [porta("1", "vlan20", "GAMA")], "2", so_sessao), ("túnel", [porta("1", "gre-1", "GAMA")], "2", so_sessao),
                ("a porta é de outro cabo", [ether1, item("2", "tv.lldp.rem.walk", valor=walk_rem((1, 1, "ACME", "ether1"))),
                                             item("5", "tv.lldp.rem.walk", valor=walk_rem((1, 1, "10.1-SWT-ALFA", "ether1")))], "2", so_sessao)):
            with self.subTest(nome):
                resultado = correr(rede(*nomes, itens=[*ospf, *itens]))
                self.assertEqual(sorted(((l["porta_a"], l["porta_b"], l["camada"], fontes(l)) for l in entre(resultado, "1", com)), key=str), sorted(esperado, key=str))
                self.assertEqual(conflitos(resultado), 0)
        # O caso resolvido não vai para o investigador, e o texto não fala dos outros candidatos (RD-26).
        sem, com = (correlacao.estruturar(ler(rede(*nomes, itens=[ether1, *itens]))) for itens in ((), ospf))
        self.assertEqual(([p["porta"] for p in sem.pendentes], com.pendentes), (["ether1"], ()))
        (l,) = [l for l in com.ligacoes if (l["a"], l["b"]) == ("host:1", "host:2")]
        self.assertEqual([p["texto"] for p in l["provas"] if p["fonte"] == "descricao"], ['ether1: descrição "GAMA-VL20-lag-1"'])
        # A sessão cai: a ligação é a mesma, em queda, e não troca de id (RD-29).
        caiu = [{**i, "lastvalue": "1"} if i["key_"].startswith("ospf.neighbor") else i for i in ospf]
        leitura = ler(rede(*nomes, itens=[ether1, *caiu]))
        (caida,) = entre(estado.calcular(correlacao.estruturar(leitura, com.memoraveis), leitura), "1", "2")
        self.assertEqual((caida["id"], caida["estado"]), (l["id"], "queda"))

    def test_rd28_a_sessao_que_uma_pessoa_tirou_nao_volta_como_cabo_pela_descricao(self):
        """A descrição que chega depois tem base 65. LLDP é fonte nova e forte, e traz a ligação de volta."""
        ospf = [item(a, f"ospf.neighbor.state[192.0.2.{b}]", valor="8") for a, b in ("12", "21")]
        cita, lldp = porta("1", "ether1", "BRAVO"), item("1", "tv.lldp.rem.walk", valor=walk_rem((1, 1, "10.2-RTR-BRAVO", "ether9")))

        def rodar(itens, decisoes=()):
            return entre(correr(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.4-SWT-BRAVO", itens=[*ospf, *itens]), decisoes=decisoes), "1", "2")

        (virtual,), (cabo,) = rodar([]), rodar([cita])
        self.assertEqual((virtual["camada"], cabo["camada"], cabo["porta_a"]), ("virtual", "fisica", "ether1"))
        tirada = {**virtual, "veredito": "rejeitada", "fontes": ["roteamento"], "autor": "7", "decidido_em": 1}
        self.assertEqual([rodar(itens, [tirada]) for itens in ([], [cita])], [[], []])
        self.assertEqual([fontes(l) for l in rodar([cita, lldp], [tirada])], [["lldp", "roteamento"]])
        # A rejeição de um túnel que a sessão não provava não fala dela.
        self.assertEqual([l["id"] for l in rodar([cita], [{**tirada, "id": "lig:x", "porta_a": "gre1", "fontes": ["descricao"]}])], [cabo["id"]])

    def test_rd35_a_decisao_de_uma_pessoa_na_porta_nao_muda_o_cabo_da_sessao(self):
        """Como a descrição que casa sozinha: o cabo rejeitado leva a sessão com ele, também com outro aceito na mesma porta."""
        ospf = [item(a, f"ospf.neighbor.state[192.0.2.{b}]", valor="8") for a, b in ("12", "21")]
        dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.3-SWT-CHARLIE", "10.4-SWT-BRAVO", itens=[*ospf, porta("1", "ether1", "BRAVO")])
        (cabo,) = entre(correr(dados), "1", "2")
        tirada = {**cabo, "veredito": "rejeitada", "fontes": ["descricao", "roteamento"], "autor": "7", "decidido_em": 1}
        aceita = {"id": "lig:x", "a": "host:1", "porta_a": "ether1", "b": "host:3", "porta_b": "ether5", "camada": "fisica", "veredito": "aceita",
                  "fontes": [], "autor": "7", "decidido_em": 1}
        resultado = correr(dados, decisoes=[tirada, aceita])
        self.assertEqual((entre(resultado, "1", "2"), [l["porta_a"] for l in entre(resultado, "1", "3")], conflitos(resultado)), ([], ["ether1"], 0))
        self.assertEqual(conflitos(correr(dados, decisoes=[aceita])), 2)  # sem rejeitar o outro, as duas versões da porta ficam (RD-17)
        # A pessoa criou o cabo do próprio par: a regra não abre o segundo.
        do_par = {**aceita, "b": "host:2", "porta_a": "ether2"}
        self.assertEqual([l["porta_a"] for l in entre(correr(dados, decisoes=[do_par]), "1", "2")], ["ether2"])

    def test_rd26_a_citacao_de_volta_e_dita_com_ou_sem_outro_host_com_o_nome(self):
        """O alvo no meio do nome só vira candidato se um terceiro também o tem: a frase não pode contar que ele existe."""
        nomes = ("10.1-SWT-ALFA", "10.2-SWT-BETA-POP", "10.3-SWT-ECHO")
        ospf = [i for a, b in ("12", "21") for i in (item(a, f"ospf.neighbor.state[203.0.113.{b}]", valor="8"),
                                                     item(b, f"ospf.interface.state[203.0.113.{b}]", valor="4"))]
        medida = [item("1", "tv.lldp.rem.walk", valor=walk_rem((1, 1, "10.3-SWT-ECHO", "eth0"))), item("1", "tv.lldp.loc.walk", valor=walk_loc({1: "lag-2"}))]
        volta = ", e o vizinho cita este host na mesma VLAN"
        daqui, de_la = 'lag-2: descrição "BETA-VL908-lag-2"', 'lag-2: descrição "%s-lag-2"'
        for nome, do_2, itens, terceiro, textos in (
                ("os dois se citam", "ALFA-VL908", [], "10.4-RTR-BETA-ANEXO", [daqui + volta, de_la % "ALFA-VL908" + volta]),
                ("outra VLAN", "ALFA-VL909", [], "10.4-RTR-BETA-ANEXO", [daqui, de_la % "ALFA-VL909"]),
                ("quem volta está em porta com vizinho medido", "ALFA-VL908", medida, "10.4-RTR-BETA-ANEXO", [de_la % "ALFA-VL908" + volta]),
                ("quem volta é ambíguo", "ALFA-VL908", [], "10.4-RTR-ALFA", [daqui + volta, de_la % "ALFA-VL908" + volta])):
            for hosts in (nomes, (*nomes, terceiro)):
                with self.subTest(nome, hosts=len(hosts)):
                    dados = rede(*hosts, itens=[porta("1", "lag-2", "BETA-VL908-lag-2"), porta("2", "lag-2", do_2 + "-lag-2"), *ospf, *itens])
                    self.assertEqual([p["texto"] for l in entre(correr(dados), "1", "2") for p in l["provas"] if p["fonte"] == "descricao"], textos)

    def test_rd26_as_provas_do_lag_sao_as_mesmas_com_ou_sem_um_terceiro_com_o_nome(self):
        """Com o terceiro, quem acha o par é a citação mútua; sem ele, a sessão OSPF. As duas dizem o texto de cada membro."""
        ospf = [i for a, b in ("12", "21") for i in (item(a, f"ospf.neighbor.state[203.0.113.{b}]", valor="8"),
                                                     item(b, f"ospf.interface.state[203.0.113.{b}]", valor="4"))]
        portas = [porta("1", nome, "BETA-VL908-lag-2") for nome in ("lag-2", "ether1", "ether2")] + [porta("2", "lag-2", "ALFA-VL908-lag-2")]
        sem, com = (entre(correr(rede("10.1-SWT-ALFA", "10.2-SWT-BETA-POP", *terceiro, itens=[*portas, *ospf])), "1", "2")
                    for terceiro in ((), ("10.4-RTR-BETA-ANEXO",)))
        self.assertEqual(sem, com)
        self.assertEqual([p["texto"].split(":")[0] for p in sem[0]["provas"] if p["fonte"] == "descricao"], ["ether1", "ether2", "lag-2", "lag-2"])

    def test_rd35_o_texto_que_cita_um_pedaco_do_proprio_lugar_fala_de_outro(self):
        """Medido: em um host `...-NORTE-GAMA`, a porta `GAMA` leva a um terceiro, e não ao vizinho que também é de `NORTE-GAMA`."""
        for eu, vizinho, achou in (("10.1-SWT-NORTE-GAMA", "PTP-DELTA--NORTE-GAMA", False), ("10.1-SWT2-GAMA", "10.2-SWT-GAMA", True)):
            dados = rede(eu, vizinho, "10.3-OLT-GAMA", itens=[porta("1", "ether1", "GAMA"), item("1", "ospf.neighbor.state[192.0.2.2]", valor="8")])
            self.assertEqual([fontes(l) for l in entre(correr(dados), "1", "2")], [["descricao", "roteamento"] if achou else ["roteamento"]], eu)

    def test_rd35_a_sessao_e_prova_do_cabo_que_o_par_tem_e_nao_segunda_ligacao(self):
        """D-09 e D-10 da 013. Saber a interface da sessão não muda porta nem id (RD-29)."""
        ospf = [item(a, f"ospf.neighbor.state[203.0.113.{b}]", valor="8") for a, b in (("1", "2"), ("2", "1"))]
        donos = [item(h, f"ospf.interface.state[203.0.113.{h}]", valor="4") for h in "12"]
        e1, e2, gre, eoip = (porta("1", nome, "10.2-RTR-BRAVO") for nome in ("ether1", "ether2", "gre1", "eoip1"))
        com_vlan = porta("1", "ether1.20")

        def tabela(nome):  # o IP do host 1 no enlace mora nesta interface
            return item("1", "tv.ip.walk", valor=".1.3.6.1.2.1.4.20.1.2.203.0.113.1 = INTEGER: 7\n.1.3.6.1.2.1.4.20.1.3.203.0.113.1 = "
                                                 f'IpAddress: 255.255.255.252\n.1.3.6.1.2.1.31.1.1.1.1.7 = STRING: "{nome}"')

        def rodar(itens, decisoes=()):
            return [(l["porta_a"], l["camada"], l["transporte"], l["confianca"], l.get("tecnologia"), any("OSPF" in p["texto"] for p in l["provas"]), l["id"])
                    for l in entre(correr(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[*ospf, *donos, *itens]), decisoes=decisoes), "1", "2")]

        for nome, itens, tem_sessao in (
                ("um cabo", [e1], [True]), ("dois cabos: não se sabe em qual", [e1, e2], [True, True]),
                ("dois cabos, e a leitura diz a porta", [e1, e2, tabela("ether2")], [False, True]),
                ("dois cabos, e a sessão está na VLAN de um", [e1, e2, com_vlan, tabela("ether1.20")], [True, False]),
                ("um cabo, e a sessão em um túnel", [e1, tabela("wg1")], [True]),
                ("dois túneis, e a leitura diz qual", [gre, eoip, tabela("gre1")], [False, True])):
            with self.subTest(nome):
                ligacoes, sem = rodar(itens), {l[-1] for l in rodar([i for i in itens if i["key_"] != "tv.ip.walk"])}
                self.assertEqual([l[5] for l in ligacoes], tem_sessao)
                self.assertEqual({l[2] == ["vpn"] for l in ligacoes}, {ligacoes[0][1] == "virtual"})  # sessão em túnel não faz do cabo uma VPN
                if nome != "dois túneis, e a leitura diz qual":
                    self.assertEqual({l[-1] for l in ligacoes}, sem)
        # Entre dois cabos ela não soma confiança em nenhum, nem traz de volta o que uma pessoa rejeitou por ter só descrição (RD-28).
        dois = rodar([e1, e2])
        self.assertEqual([l[3] for l in dois], [65, 65])
        nao = {"id": dois[0][-1], "a": "host:1", "b": "host:2", "porta_a": "ether1", "porta_b": None, "camada": "fisica", "fontes": ["descricao"],
               "veredito": "rejeitada", "autor": "1", "decidido_em": 1}
        self.assertEqual([l[0] for l in rodar([e1, e2], [nao])], ["ether2"])
        os_dois = [nao, {**nao, "id": dois[1][-1], "porta_a": "ether2"}]  # rejeitados os dois, a vizinhança continua
        self.assertEqual([(l[0], l[1], l[3], l[4]) for l in rodar([e1, e2], os_dois)], [(None, "virtual", 95, "nao_identificada")])
        # Dois túneis e nenhuma leitura da interface: não se sabe qual, e a sessão fica à parte.
        self.assertEqual([(l[0], l[4]) for l in rodar([gre, eoip])], [(None, "nao_identificada"), ("eoip1", "eoip"), ("gre1", "gre")])

    def test_rd35_lan_to_lan_so_com_a_guarda(self):
        """D-08 da 013: interface física ou VLAN, as duas pontas lendo os vizinhos, nenhuma vendo a outra, e nenhum estranho na porta."""
        def ip(h, nome="vlan30"):
            return item(h, "tv.ip.walk", valor=f".1.3.6.1.2.1.4.20.1.2.203.0.113.{h} = INTEGER: 7\n.1.3.6.1.2.1.4.20.1.3.203.0.113.{h} = "
                                               f'IpAddress: 255.255.255.252\n.1.3.6.1.2.1.31.1.1.1.1.7 = STRING: "{nome}"')

        def loc(h):
            return item(h, "tv.lldp.loc.walk", valor=walk_loc({1: "ether1", 2: "ether2"}))

        def rem(h, *vizinhos):
            return item(h, "tv.lldp.rem.walk", valor=walk_rem(*vizinhos))

        base = [item("1", "ospf.neighbor.state[203.0.113.2]", valor="8"), item("2", "ospf.interface.state[203.0.113.2]", valor="4")]
        leem = [loc("1"), loc("2")]
        nas_portas = [porta("1", "ether1.30"), ip("1", "ether1.30")]
        delta = (1, 1, "10.3-SWT-DELTA", "ether9")
        for nome, itens, esperado in (
                ("tabela vazia com as portas locais, nas duas", [ip("1"), *leem], "lan_to_lan"),
                ("a interface sabida só na outra ponta", [ip("2", "Vlanif30"), item("2", "ospf.neighbor.state[203.0.113.1]", valor="8"),
                                                         item("1", "ospf.interface.state[203.0.113.1]", valor="4"), *leem], "lan_to_lan"),
                ("trouxe um vizinho do Zabbix", [ip("1"), rem("1", delta), loc("1"), loc("2")], "lan_to_lan"),
                ("porta física", [ip("1", "ether2"), *leem], "lan_to_lan"),
                ("sem saber a interface", leem, "nao_identificada"), ("uma ponta não lê", [ip("1"), loc("1")], "nao_identificada"),
                ("bridge não diz a porta", [ip("1", "bridge1"), *leem], "nao_identificada"),
                ("nome livre não diz o que é", [ip("1", "ACME"), *leem], "nao_identificada"),
                ("vizinho de fora do Zabbix, sem saber a porta da VLAN", [ip("1"), rem("1", (1, 1, "ACME", "eth0")), *leem], "nao_identificada"),
                ("vizinho de fora na porta da sessão", [*nas_portas, rem("1", (1, 1, "ACME", "eth0")), *leem], "nao_identificada"),
                ("vizinho de fora em outra porta", [*nas_portas, rem("1", (2, 1, "ACME", "eth0")), *leem], "lan_to_lan"),
                ("a outra ponta mostra um estranho, e não se sabe a porta dela", [ip("1"), rem("2", (1, 1, "ACME", "eth0")), *leem], "nao_identificada"),
                ("túnel", [ip("1", "wg0"), *leem], "wireguard"), ("túnel MPLS não é VPN", [ip("1", "Tunnel7"), *leem], "nao_identificada")):
            with self.subTest(nome):
                (l,) = entre(correr(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.3-SWT-DELTA", itens=[*base, *itens])), "1", "2")
                self.assertEqual((l["camada"], l.get("tecnologia"), l["transporte"]), ("virtual", esperado, ["vpn"] if esperado == "wireguard" else []))
        # RD-26: os hosts que a guarda viu nas portas vão para o filtro, só os das portas que ela conferiu.
        delta_na_2 = (2, 1, "10.3-SWT-DELTA", "ether9")
        tres = [item("3", "tv.lldp.rem.walk", valor=walk_rem((1, 1, "10.1-RTR-ALFA", ""), (1, 2, "10.2-RTR-BRAVO", ""))), loc("3")]
        for nome, itens, vistos, segmentos in (
                ("ninguém nas portas", [ip("1"), *leem], None, None), ("sem saber a porta, todas", [ip("1"), rem("1", delta), *leem], ["host:3"], None),
                ("na porta da sessão", [*nas_portas, rem("1", delta), *leem], ["host:3"], None),
                ("em outra porta", [*nas_portas, rem("1", delta_na_2), *leem], None, None),
                ("na outra ponta", [*nas_portas, rem("2", delta), *leem], ["host:3"], None),
                ("com segmento em comum", [ip("1"), rem("1", delta), *leem, *tres], ["host:3"], ["segmento:3:ether1"])):
            with self.subTest(nome):
                (l,) = entre(correr(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.3-SWT-DELTA", itens=[*base, *itens])), "1", "2")
                self.assertEqual((l["tecnologia"], l.get("vistos"), l.get("segmentos")), ("lan_to_lan", vistos, segmentos))
        # RD-26: o nome livre que o Zabbix não conhece decide o tipo, mas não aparece.
        cliente = correr(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[*base, ip("1", "wg-ACME")]))
        self.assertEqual(entre(cliente, "1", "2")[0]["tecnologia"], "wireguard")
        self.assertNotIn("ACME", str((cliente.nos, cliente.ligacoes)))
        # RD-20: a lembrança de que uma ponta via a outra vale. A ligação some da tabela de hoje, e não vira LAN-to-LAN.
        via = [*base, ip("1"), loc("1"), loc("2")]
        lembradas = correlacao.estruturar(ler(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[*via, rem("1", (1, 1, "10.2-RTR-BRAVO", "ether1"))]))).memoraveis
        self.assertEqual([l["camada"] for l in entre(correr(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=via), lembradas), "1", "2")], ["fisica"])

    def test_rd35_a_vizinhanca_com_segmento_em_comum_diz_quais_so_para_o_filtro(self):
        ospf = [item("1", "ospf.neighbor.state[203.0.113.2]", valor="8"), item("2", "ospf.interface.state[203.0.113.2]", valor="4")]
        tres = [item("3", "tv.lldp.rem.walk", valor=walk_rem((1, 1, "10.1-RTR-ALFA", ""), (1, 2, "10.2-RTR-BRAVO", ""))),
                item("3", "tv.lldp.loc.walk", valor=walk_loc({1: "ether1"}))]
        bgp = item("1", "hwBgpPeerState.ipv4[192.0.2.2]", valor="6")
        for nome, itens, tecnologia, segmentos in (("nada em comum", ospf, "nao_identificada", None), ("segmento", ospf + tres, None, ["segmento:3:ether1"]),
                                                  ("só BGP", [bgp], None, None), ("só BGP, com segmento", [bgp, *tres], None, None)):
            with self.subTest(nome):
                (l,) = entre(correr(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.3-SWT-DELTA", itens=itens)), "1", "2")
                self.assertEqual((l.get("tecnologia"), l.get("segmentos"), l["transporte"]), (tecnologia, segmentos, ["tcp"] if "BGP" in nome else []))

    def test_rd35_o_tunel_que_cita_varios_e_do_que_tem_tunel_igual(self):
        """D-12 da 013. O texto é o mesmo com um candidato só: o que desfez a dúvida não aparece (RD-26)."""
        gre, do_2 = porta("1", "gre-tunnel1", "GAMA"), porta("2", "gre7")
        (sozinho,) = entre(correr(rede("10.1-RB-ALFA", "10.2-RB-GAMA", itens=[gre, do_2])), "1", "2")
        for nome, extra, achou in (("um só tem GRE", [], True), ("o outro tem túnel de outro tipo", [porta("3", "eoip1")], True),
                                   ("os dois têm GRE", [porta("3", "gre1")], False)):
            with self.subTest(nome):
                estrutura = correlacao.estruturar(ler(rede("10.1-RB-ALFA", "10.2-RB-GAMA", "10.3-SWT-GAMA", itens=[gre, do_2, *extra])))
                achadas = [(l["provas"], l["tecnologia"], l["porta_a"]) for l in estrutura.ligacoes if l["camada"] != "internet"]
                self.assertEqual(achadas, [(sozinho["provas"], "gre", "gre-tunnel1")] if achou else [])
                self.assertEqual(len(estrutura.pendentes), 0 if achou else 1)
        # Texto que não casa com ninguém: entre os que têm o mesmo túnel, vale o único com mais da metade das palavras.
        nomes = ("10.1-RB-ALFA", "10.2-RB-ABRIGO-SAO-GAMA", "10.3-RB-MGMT-DELTA", "10.4-SWT-SAO-GAMA")
        for texto, com in (("LINK-ABRIGO-VELHA-SAO-GAMA", ["2"]), ("LINK-SAO-GAMA-ABRIGO", ["2"]), ("ABRIGO-ECHO", []), ("LINK-MGMT-VILA", []),
                           ("ACME-NORTE-GAMA", [])):
            dados = rede(*nomes, itens=[porta("1", "eoip1", texto), porta("2", "eoip1"), porta("3", "eoip2")])
            self.assertEqual([h for h in "234" if entre(correr(dados), "1", h)], com, texto)

    def test_rd35_tecnologia_pelo_nome_da_interface_e_a_marca_dwdm(self):
        for nome, tipo in (("wg0", "wireguard"), ("WireGuard-1", "wireguard"), ("ovpn-out1", "openvpn"), ("vti6", "ipsec"), ("tun0", "tunel"),
                           ("ppp-out1", "tunel"), ("gretunnel1", "gre"), ("gre", "gre"), ("Tunnel0/0/1", None), ("GREMIO-VL10", None),
                           ("TUNTUM", None), ("ether1", None), (None, None)):
            self.assertEqual(provas.tecnologia(nome), tipo, nome)
        for texto, passa in (("DWDM-SWT-BRAVO", True), ("BRAVO dwdm canal 3", True), ("MGMT-DWDM-BRAVO", False), ("SWT-BRAVO", False), ("XDWDMX", False)):
            self.assertEqual(provas.e_dwdm(texto), passa, texto)

    def test_rd26_as_sessoes_do_host_vao_todas_com_os_donos(self):
        ospf = lambda ip, valor="8", **mais: {**item("1", f"ospf.neighbor.state[{ip}]", valor=valor), **mais}
        dono = lambda h, ip: item(h, f"ospf.interface.state[{ip}]", valor="4")
        dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.3-SWT-DELTA", "PING-BRAVO", itens=[
            ospf("203.0.113.10"), ospf("203.0.113.2"), ospf("203.0.113.30", "1"), ospf("203.0.113.40", "0", lastclock="0"), ospf("203.0.113.50", state="1"),
            dono("2", "203.0.113.2"), dono("2", "203.0.113.10"), dono("3", "203.0.113.10"), item("1", "hwBgpPeerState.ipv4[192.0.2.3]", valor="6")])
        do_host(dados, "4")["interfaces"][0]["ip"] = "192.0.2.2"  # o 4 é outra visão do 2 (RD-02)
        resultado = correr(dados)
        self.assertEqual(no(resultado, "host:1")["sessoes"], [
            {"ip": "203.0.113.2", "estado": "vivo", "donos": [["2", "4"]]}, {"ip": "203.0.113.10", "estado": "vivo", "donos": [["2", "4"], ["3"]]},
            {"ip": "203.0.113.30", "estado": "queda", "donos": []}, {"ip": "203.0.113.40", "estado": "desconhecido", "donos": []},
            {"ip": "203.0.113.50", "estado": "queda", "donos": []}])
        self.assertNotIn("sessoes", no(resultado, "host:2"))

    def test_rd14_o_vizinho_que_saiu_da_tabela_aparece_em_queda_e_nao_vira_ligacao(self):
        """Medido: a sessão que cai quase nunca chega com outro valor. O vizinho sai da tabela, e o item dele fica não suportado."""
        saiu, dono = ({**item(h, chave, valor=v), "state": e} for h, chave, v, e in (
            ("1", "ospf.neighbor.state[203.0.113.2]", "8", "1"), ("2", "ospf.interface.state[203.0.113.2]", "4", "0")))
        walk = item("1", "nt.ospf.nbr.state", valor=".1.3.6.1.2.1.14.10.1.6.203.0.113.2.0 = INTEGER: 8")
        for nome, itens, estado_dela in (("o host ainda entrega a tabela", [item("1", "ospf.interface.state[203.0.113.9]", valor="4")], "queda"),
                                         ("não entrega nada dela: não se sabe", [], "desconhecido"),
                                         ("a tabela lida no walk vence o item parado", [walk], "vivo"),
                                         ("o walk com erro guarda o último valor, e não diz que ela está de pé", [{**walk, "state": "1"}], "desconhecido"),
                                         ("o walk com erro não esconde a que saiu da tabela", [{**walk, "state": "1"}, item("1", "ospf.interface.state[203.0.113.9]", valor="4")], "queda")):
            with self.subTest(nome):
                resultado = correr(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[saiu, dono, *itens]))
                self.assertEqual(no(resultado, "host:1")["sessoes"], [{"ip": "203.0.113.2", "estado": estado_dela, "donos": [["2"]]}])
                self.assertEqual(len(entre(resultado, "1", "2")), estado_dela == "vivo")  # sem memória de pé, a queda não é ligação

    def test_rd14_o_ip_deste_lado_e_so_o_do_mesmo_enlace(self):
        """A interface certa ficou sem leitura: o IP do /30 ao lado não serve no lugar dela."""
        for meu, texto in (("203.0.113.1", "de 203.0.113.1 com"), ("203.0.113.3", "de 203.0.113.3 com"), ("203.0.113.5", "com")):
            dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[
                item("1", "ospf.neighbor.state[203.0.113.2]", valor="8"), item("2", "ospf.interface.state[203.0.113.2]", valor="4"),
                item("1", f"ospf.interface.state[{meu}]", valor="4")])
            (l,) = entre(correr(dados), "1", "2")
            self.assertEqual([p["texto"] for p in l["provas"]], [f"sessão OSPF {texto} 203.0.113.2 UP"])

    def test_rd28_a_rede_ip_nao_desfaz_o_que_a_pessoa_rejeitou(self):
        def montar(*nomes, extra=()):
            dados = rede("10.1-RB-ALFA", *nomes, itens=[
                item("1", "tv.ip.walk", valor="\n".join((".1.3.6.1.2.1.4.20.1.2.192.0.2.6 = INTEGER: 7", ".1.3.6.1.2.1.4.20.1.3.192.0.2.6 = IpAddress: 255.255.255.248",
                     ".1.3.6.1.2.1.4.20.1.3.203.0.113.1 = IpAddress: 255.255.255.252", '.1.3.6.1.2.1.31.1.1.1.1.7 = STRING: "ether5"'))), *extra])
            dados["map.get"] = [{"sysmapid": "7", "name": "ANEL", "links": [{"linkid": "1", "selementid1": "1", "selementid2": "2", "label": ""}],
                                 "selements": [{"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in "12"]}]
            return dados
        (l,) = entre(correr(montar("10.2-RB-BRAVO")), "1", "2")
        self.assertEqual((l["porta_a"], fontes(l)), ("ether5", ["mapa", "rede"]))
        nao = [{**{k: l[k] for k in ("id", "a", "b", "porta_a", "porta_b", "camada")}, "fontes": fontes(l), "veredito": "rejeitada", "autor": "1"}]
        self.assertEqual(entre(correr(montar("10.2-RB-BRAVO"), decisoes=nao), "1", "2"), [])
        # Um host novo na mesma rede tira a porta da ligação: a rejeitada não volta por isso (a porta nula casa com a dela).
        dois = montar("10.2-RB-BRAVO", "10.3-RB-CHARLIE")
        self.assertIsNone(entre(correr(dois), "1", "2")[0]["porta_a"])
        self.assertEqual(entre(correr(dois, decisoes=nao), "1", "2"), [])
        # Quem só tinha a ligação que a pessoa rejeitou não tem "outra ligação": a rede do roteador ainda diz onde ele está.
        com_cabo = montar("10.2-RB-BRAVO", "10.3-RB-CHARLIE", "10.4-SWT-DELTA", extra=[porta("4", "ether1", "10.3-RB-CHARLIE")])
        com_cabo["host.get"][3]["interfaces"][0]["ip"] = "203.0.113.200"
        self.assertEqual(entre(correr(com_cabo), "1", "3"), [])
        (cabo,) = entre(correr(com_cabo), "3", "4")
        nao = [{**{k: cabo[k] for k in ("id", "a", "b", "porta_a", "porta_b", "camada")}, "fontes": fontes(cabo), "veredito": "rejeitada", "autor": "1"}]
        self.assertEqual(fontes(entre(correr(com_cabo, decisoes=nao), "1", "3")[0]), ["rede"])

    def test_rd14_faixa_privada_repetida_nao_apaga_o_par_do_ospf(self):
        """O IP do par é de quem o tem em interface OSPF, mesmo que a tabela de IPs de um terceiro traga o mesmo. A tabela
        vence o item OSPF que deixou de ser suportado."""
        def montar(estado_do_item):
            return rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.7-RTR-GOLF", itens=[
                item("1", "ospf.neighbor.state[203.0.113.2]", valor="8"),
                {**item("2", "ospf.interface.state[203.0.113.2]", valor="4"), "state": estado_do_item},
                item("3", "tv.ip.walk", valor=".1.3.6.1.2.1.4.20.1.3.203.0.113.2 = IpAddress: 255.255.255.0")])
        for estado_do_item, dono, outro in (("0", "2", "3"), ("1", "3", "2")):
            resultado = correr(montar(estado_do_item))
            self.assertEqual(fontes(entre(resultado, "1", dono)[0]), ["roteamento"])
            self.assertEqual(entre(resultado, "1", outro), [])

    def test_rd14_o_dono_do_ip_do_par_bgp_sai_da_tabela_de_ips(self):
        """O par BGP usa o loopback, que quase nunca é o IP de gerência do cadastro (medido: 263 de 264 não casavam). O dono é
        quem tem o loopback, uma /32, na tabela de IPs."""
        sessao = item("1", "hwBgpPeerState.ipv4[203.0.113.77]", valor="6")
        def loopback(hid):
            return item(hid, "tv.ip.walk", valor=".1.3.6.1.2.1.4.20.1.2.203.0.113.77 = INTEGER: 9\n"
                        ".1.3.6.1.2.1.4.20.1.3.203.0.113.77 = IpAddress: 255.255.255.255")
        for nome, itens, achados in (("sem a tabela", [], []), ("com a tabela", [loopback("2")], [["roteamento"]]),
                                     ("dois hosts com o mesmo loopback", [loopback("2"), loopback("3")], [])):
            with self.subTest(nome):
                resultado = correr(rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.3-RTR-CHARLIE", itens=[sessao, *itens]))
                self.assertEqual([fontes(l) for l in entre(resultado, "1", "2")], achados)

    def test_rd20_estacao_que_saiu_so_vale_pela_memoria(self):
        """Medido na rede: 14 dos 36 enlaces de rádio só tinham item vencido, o mais antigo de 198 dias. Em 4 a antena seguia
        lida, e a estação tinha saído; nos outros a antena inteira estava sem leitura, e isso é "não sei" (RD-19)."""
        def estacao(antena_lida=True, **mudar):
            itens = [{**item("1", "sinal[2.0.0.0.0.2]", "10.2-ST-BRAVO (Sinal)", "-60"), **mudar}]
            return rede("10.1-AP-ALFA", "10.2-ST-BRAVO", itens=itens + [porta("1", "ath0")] * antena_lida)
        self.assertEqual(fontes(entre(correr(estacao()), "1", "2")[0]), ["radio"])
        for nome, mudar in (("não suportado", {"state": "1"}), ("sem leitura no último dia", {"lastclock": "0", "lastvalue": "0"})):
            with self.subTest(nome):
                self.assertEqual(entre(correr(estacao(**mudar)), "1", "2"), [])
                self.assertEqual(fontes(entre(correr(estacao(antena_lida=False, **mudar)), "1", "2")[0]), ["radio"])

    def test_rf01_tag_nt_uplink_e_nt_parent(self):
        dados = amostra()
        do_host(dados, "109")["tags"] = [{"tag": "nt:uplink", "value": "10.4-SWT-DELTA:gigabit-ethernet-1/1/9"}]
        do_host(dados, "110")["tags"] = [{"tag": "nt:parent", "value": "10.3-SWT-GAMA"}, {"tag": "nt:icon", "value": "olt"}]
        resultado = correr(dados)
        (uplink,) = entre(resultado, "104", "109")
        self.assertEqual((uplink["porta_a"], uplink["porta_b"], uplink["camada"]), ("gigabit-ethernet-1/1/9", None, "fisica"))
        self.assertEqual((fontes(uplink), uplink["confianca"], uplink["veredito"]), (["tag"], 95, "confirmada"))
        (parent,) = entre(resultado, "103", "110")
        self.assertEqual((parent["camada"], fontes(parent), parent["confianca"]), ("virtual", ["tag"], 95))
        self.assertEqual(resultado.cobertura, {"hosts": 14, "com_vizinhanca": 14, "so_gerencia": 0})

    def test_rd07_rotulo_com_seta_traz_as_duas_pontas(self):
        dados = amostra()
        dados["item.get"].append(porta("112", "ether2"))
        dados["map.get"][0]["links"].append({"linkid": "9", "selementid1": "1", "selementid2": "3", "label": "GE 5 -> ETH 2"})
        (ligacao,) = entre(correr(dados), "104", "112")
        self.assertEqual((ligacao["porta_a"], ligacao["porta_b"], fontes(ligacao)), ("gigabit-ethernet-1/1/5", "ether2", ["mapa"]))

        dados["item.get"].append(porta("112", "GE5"))
        dados["map.get"][0]["links"][-1]["label"] = "GE 5"  # sem seta, e casa nas duas pontas: não dá para saber de quem é
        (ligacao,) = entre(correr(dados), "104", "112")
        self.assertEqual((ligacao["porta_a"], ligacao["porta_b"]), (None, None))

    def test_rd26_do_rotulo_de_mapa_so_vai_para_a_prova_o_lado_que_virou_porta(self):
        dados = amostra()
        dados["map.get"][0]["links"][0]["label"] = "GE 5 -> cliente-ficticio-02"
        resultado = correr(dados)
        ligacao = correlacao.ligacao(resultado, "lig:0f26af6fa189")
        self.assertEqual([p["texto"] for p in ligacao["provas"]], ['mapa do Zabbix "POP-TETA", rótulo "GE 5"'])
        self.assertNotIn("cliente-ficticio-02", str(resultado))
        dados["item.get"].append(porta("111", "ether2"))
        dados["map.get"][0]["links"][0]["label"] = "GE 5 -> ETH 2"  # os dois lados viraram porta: os dois entram
        (ligacao,) = entre(correr(dados), "104", "111")
        self.assertEqual([p["texto"] for p in ligacao["provas"]], ['mapa do Zabbix "POP-TETA", rótulo "GE 5 -> ETH 2"'])

    def test_rd18_imagem_do_mapa_ligada_a_varios_hosts_e_o_switch_mudo_da_torre(self):
        """Medido na rede: o operador desenha o switch sem gerência como imagem, com uma linha para cada rádio. Era a única
        pista de 132 hosts isolados. Vira um segmento. O nome do mapa tem permissão própria e só aparece na prova (RF-08)."""
        def mapa(sysmapid, nome, *imagens):
            hosts = sorted({h for ligados in imagens for h in ligados})
            return {"sysmapid": sysmapid, "name": nome,
                    "selements": [{"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in hosts]
                    + [{"selementid": f"9{n}", "elementtype": "4", "elements": []} for n in range(len(imagens))],
                    "links": [{"linkid": f"{n}{h}", "selementid1": h, "selementid2": f"9{n}", "label": ""}
                              for n, ligados in enumerate(imagens) for h in ligados]}
        def montar(*mapas, itens=(), caidos=()):
            dados = rede("10.1-RB-ALFA", "10.2-PAINEL-BRAVO", "10.3-PAINEL-CHARLIE", "10.4-PAINEL-DELTA", "10.5-PAINEL-ECHO", itens=itens)
            dados["map.get"] = list(mapas)
            for i in dados["item.get"]:
                if i["key_"] == "icmpping" and i["hostid"] in caidos:
                    i["lastvalue"] = "0"
            return dados
        def segmentos(resultado):
            return {n["id"]: sorted(l["a"][5:] for l in resultado.ligacoes if l["b"] == n["id"]) for n in resultado.nos if n["tipo"] == "segmento"}
        torre = mapa("7", "TORRE-UM", "234")
        resultado = correr(montar(torre))
        self.assertEqual(segmentos(resultado), {"segmento:2:desenho": ["2", "3", "4"]})
        self.assertEqual((no(resultado, "segmento:2:desenho")["nome"], resultado.cobertura["com_vizinhanca"]), ("Ponto sem gerência", 3))
        ligacao = next(l for l in resultado.ligacoes if l["a"] == "host:3")
        self.assertEqual((fontes(ligacao), ligacao["confianca"], ligacao["camada"], [p["texto"] for p in ligacao["provas"]]),
                         (["mapa"], 75, "fisica", ['mapa do Zabbix "TORRE-UM": ligado ao mesmo ponto do desenho']))

        # O mesmo ponto em dois mapas é o desenho contido no outro, venha o mapa na ordem que vier. Hosts em comum não bastam:
        # o enlace entre duas torres aparece no desenho das duas.
        for menor in ("6", "8"):
            with self.subTest(menor=menor):
                self.assertEqual(segmentos(correr(montar(torre, mapa(menor, "REGIAO", "34")))), {"segmento:2:desenho": ["2", "3", "4"]})
        self.assertEqual(segmentos(correr(montar(torre, mapa("8", "TORRE-DOIS", "345")))),
                         {"segmento:2:desenho": ["2", "3", "4"], "segmento:3:desenho": ["3", "4", "5"]})
        self.assertEqual(segmentos(correr(montar(mapa("7", "TORRE-UM", "23", "25")))), {
            "segmento:2:desenho": ["2", "3"], "segmento:2:desenho 2": ["2", "5"]})
        for nome, m in (("um host só", mapa("7", "TORRE-UM", "2")), ("mapa desativado", mapa("7", "TORRE-UM (desativado)", "234"))):
            with self.subTest(nome):
                self.assertEqual(segmentos(correr(montar(m))), {})

        # Ninguém mede o switch mudo: ele está de pé enquanto algum host ligado nele estiver, e não segue o de menor id.
        for caidos, do_segmento, das_ligacoes in (("2", "vivo", ["queda", "vivo", "vivo"]), ("234", "queda", ["sombra"] * 3)):  # cegos: logo abaixo
            with self.subTest(caidos=caidos):
                resultado = correr(montar(torre, caidos=caidos))
                self.assertEqual(no(resultado, "segmento:2:desenho")["estado"], do_segmento)
                self.assertEqual([l["estado"] for l in resultado.ligacoes if l["b"].startswith("segmento:")], das_ligacoes)

        # Cego não diz nada: com os outros caídos, o ponto está em queda. Mistura que ninguém sabe fica desconhecida.
        for do_4, do_segmento in (({"lastclock": "0"}, "queda"), ({"lastvalue": "nan"}, "desconhecido")):
            dados = montar(torre, caidos="23")
            next(i for i in dados["item.get"] if i["hostid"] == "4" and i["key_"] == "icmpping").update(do_4)
            self.assertEqual(no(correr(dados), "segmento:2:desenho")["estado"], do_segmento)

        # RD-14, `rede`: a rede do roteador que tem os rádios do desenho chega ao desenho, em uma ligação só. Cada prova é do
        # rádio que está na rede: quem não o enxerga não a lê (RF-08), porque ela traz o IP dele.
        rb = item("1", "tv.ip.walk", valor=".1.3.6.1.2.1.4.20.1.2.192.0.2.30 = INTEGER: 7\n"
                  ".1.3.6.1.2.1.4.20.1.3.192.0.2.30 = IpAddress: 255.255.255.224\n.1.3.6.1.2.1.31.1.1.1.1.7 = STRING: \"ether5\"\n"
                  ".1.3.6.1.2.1.4.20.1.3.203.0.113.1 = IpAddress: 255.255.255.252")
        subida = [l for l in correr(montar(torre, itens=[rb])).ligacoes if "rede" in fontes(l)]
        # Com todos os do desenho caídos, o roteador de pé do outro lado não diz que o ponto está de pé.
        caidos = correr(montar(torre, itens=[rb], caidos="234"))
        self.assertEqual(no(caidos, "segmento:2:desenho")["estado"], "queda")
        self.assertEqual([(l["a"], l["porta_a"], l["b"], [p["texto"] for p in l["provas"]]) for l in subida], [
            ("host:1", "ether5", "host:5", ["ether5: 192.0.2.5 na rede 192.0.2.0/27"]),
            ("host:1", "ether5", "segmento:2:desenho", [f"ether5: 192.0.2.{n} na rede 192.0.2.0/27" for n in "234"])])
        self.assertEqual([p["de"] for p in subida[1]["provas"]], ["host:2", "host:3", "host:4"])
        # Dois roteadores na mesma /30 são vizinhos entre si, estejam ou não no mesmo ponto.
        enlace = [item(h, "tv.ip.walk", valor=f".1.3.6.1.2.1.4.20.1.3.198.51.100.{h} = IpAddress: 255.255.255.252") for h in "23"]
        enlace[1]["lastvalue"] = enlace[1]["lastvalue"].replace("100.3", "100.1")
        self.assertEqual([(l["a"], l["b"]) for l in correr(montar(torre, itens=enlace)).ligacoes if "rede" in fontes(l)], [("host:2", "host:3")])
        # Quem está nos pontos de duas torres não diz a qual delas a rede chega.
        duas = correr(montar(torre, mapa("8", "TORRE-DOIS", "345"), itens=[rb]))
        self.assertEqual({(l["b"], p["de"]) for l in duas.ligacoes for p in l["provas"] if p["fonte"] == "rede"},
                         {("segmento:2:desenho", "host:2"), ("segmento:3:desenho", "host:5")})
        # O roteador desenhado no ponto, de pé, com a porta que leva a ele caída: não é ele que diz que o ponto está de pé.
        com_ele = montar(mapa("7", "TORRE-UM", "12345"), itens=[rb, porta("1", "ether5", valor="2")], caidos="2345")
        self.assertEqual(no(correr(com_ele), "segmento:1:desenho")["estado"], "queda")
        # A mesma porta ouve por LLDP rádios que não dizem quem são, e vira segmento: a ligação com o ponto continua saindo do
        # roteador, porque segmento com segmento não tem host em ponta nenhuma e o filtro de permissão a descarta.
        mudos = item("1", "tv.lldp.rem.walk", valor=walk_rem((7, 1, None, "eth0"), (7, 2, None, "eth1")))
        com_lldp = correr(montar(torre, itens=[rb, mudos, item("1", "tv.lldp.loc.walk", valor=walk_loc({7: "ether5"}))]))
        self.assertIn(("host:1", "ether5"), [(l["a"], l["porta_a"]) for l in com_lldp.ligacoes if l["b"] == "segmento:2:desenho"])

    def test_rd18_dois_segmentos_frente_a_frente_ficam_com_um_host_na_ponta(self):
        """Cada lado vê o outro e mais alguém na mesma porta. Ligação de segmento com segmento não tem host em ponta nenhuma, e
        o filtro de permissão a descarta."""
        dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.3-RTR-CHARLIE", "10.4-RTR-DELTA", itens=[
            item("1", "tv.lldp.rem.walk", valor=walk_rem((7, 1, "10.2-RTR-BRAVO", "ether2"), (7, 2, "10.3-RTR-CHARLIE", "ether9"))),
            item("1", "tv.lldp.loc.walk", valor=walk_loc({7: "ether1"})),
            item("2", "tv.lldp.rem.walk", valor=walk_rem((7, 1, "10.1-RTR-ALFA", "ether1"), (7, 2, "10.4-RTR-DELTA", "ether9"))),
            item("2", "tv.lldp.loc.walk", valor=walk_loc({7: "ether2"}))])
        ligacoes = {(l["a"], l["b"]) for l in correr(dados).ligacoes if "lldp" in fontes(l)}
        self.assertTrue(all(a.startswith("host:") for a, _ in ligacoes), ligacoes)
        self.assertLessEqual({("host:2", "segmento:1:ether1"), ("host:1", "segmento:2:ether2")}, ligacoes)

    def test_mapa_desativado_nao_e_prova(self):
        dados = amostra()
        dados["map.get"][0]["name"] = "POP-TETA (desativado)"
        resultado = correr(dados)
        self.assertNotIn("mapa", {f for l in resultado.ligacoes for f in fontes(l)})
        self.assertEqual(resultado.cobertura["so_gerencia"], 4)  # 111 e 112 ficaram só com a gerência
        self.assertNotIn("zabbix", {m["origem"] for m in resultado.mapas})

    def test_rd18_descricao_em_porta_de_segmento_desce_do_segmento(self):
        dados = amostra()
        do_item(dados, "101", "snmp.net.status.if[sfp-sfpplus1]")["name"] = "Interface sfp-sfpplus1 (OUT-OLT-KSI) (status)"
        resultado = correr(dados)
        (ligacao,) = [l for l in resultado.ligacoes if l["a"] == "host:110"]
        self.assertEqual((ligacao["b"], ligacao["porta_b"], fontes(ligacao)), ("segmento:101:sfp-sfpplus1", None, ["descricao"]))
        self.assertEqual(entre(resultado, "101", "110"), [])
        self.assertFalse(any(l["conflito"] for l in resultado.ligacoes if "segmento:101:sfp-sfpplus1" in (l["a"], l["b"])))

    def test_rd18_o_mesmo_vizinho_com_varios_macs_conta_uma_vez(self):
        dados = amostra()
        walk = do_item(dados, "101", "tv.lldp.rem.walk")
        walk["lastvalue"] += ('\n.1.0.8802.1.1.2.1.4.1.1.5.0.26.6 = STRING: "02:00:00:00:00:C9"'
                              '\n.1.0.8802.1.1.2.1.4.1.1.9.0.26.6 = STRING: "aldeia-ficticia"')
        self.assertEqual(no(correr(dados), "segmento:101:sfp-sfpplus1")["nao_monitorados"], 2)

    def test_rd18_o_mesmo_vizinho_anunciado_duas_vezes_e_um_cabo_so(self):
        """Uma porta não tem vários cabos: com duas portas remotas para o mesmo vizinho, fica a primeira."""
        dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", itens=[
            item("1", "tv.lldp.rem.walk", valor=walk_rem((5, 1, "10.2-RTR-BRAVO", "ether2"), (5, 2, "10.2-RTR-BRAVO", "ether3"))),
            item("1", "tv.lldp.loc.walk", valor=walk_loc({5: "ether1"}))])
        resultado = correr(dados)
        (cabo,) = entre(resultado, "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], cabo["confianca"]), ("ether1", "ether2", 90))
        self.assertNotIn("segmento", {n["tipo"] for n in resultado.nos})

    def test_rd18_rd02_o_proprio_host_e_o_nome_ambiguo_nao_sao_vizinhos_nao_monitorados(self):
        dados = amostra()  # o 101 anuncia "POP-ALFA" e se vê na própria porta: o cabo não vira segmento
        do_item(dados, "101", "tv.lldp.rem.walk")["lastvalue"] += "\n" + walk_rem((27, 9, "POP-ALFA", "bridge1/sfp-sfpplus2"))
        resultado = correr(dados)
        self.assertEqual(resumidas(resultado), ESPERADAS)
        self.assertEqual([n["id"] for n in resultado.nos if n["tipo"] == "segmento"], ["segmento:101:sfp-sfpplus1"])

        # Nome com dois candidatos é de host monitorado, só não se sabe qual: conta como vizinho, não como "não monitorado".
        dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.20-CRS-POP-UNIAO", "10.21-RB-POP-UNIAO", itens=[
            item("1", "tv.lldp.rem.walk", valor=walk_rem((5, 1, "10.2-RTR-BRAVO", "ether2"), (5, 2, "POP-UNIAO", "ether9"))),
            item("1", "tv.lldp.loc.walk", valor=walk_loc({5: "ether1"}))])
        resultado = correr(dados)
        self.assertNotIn("nao_monitorados", no(resultado, "segmento:1:ether1"))
        self.assertEqual([(c["texto"], c["candidatos"]) for c in resultado.pendentes], [("POP-UNIAO", ("3", "4"))])

    def test_rd17_porta_que_toca_um_segmento_e_mais_alguma_coisa_nao_esta_em_conflito(self):
        """Segmento não é host: a porta do 114 aponta para o 101 e para o segmento do próprio 101."""
        dados = amostra()
        dados["item.get"].append(porta("114", "sfp1", "OUT-POP-ALFA"))
        resultado = correr(dados)
        self.assertEqual(resumidas(resultado)["lig:54d7450f2abe"], ESPERADAS["lig:54d7450f2abe"])
        (subida,) = entre(resultado, "101", "114")
        self.assertEqual((fontes(subida), subida["confianca"], subida["conflito"]), (["descricao"], 65, False))
        self.assertEqual(conflitos(resultado), 2)  # só os dois do gabarito

        # Dois hosts do mesmo trecho coletando LLDP: a porta do 113 toca os dois segmentos, e nenhum deles é host.
        dados = amostra()
        walk = do_item(dados, "101", "tv.lldp.rem.walk")
        walk["lastvalue"] = walk["lastvalue"].replace("aldeia-ficticia", "10.13-SWT-IOTA")
        dados["item.get"] += [
            item("114", "tv.lldp.rem.walk", valor=walk_rem((3, 1, "10.1-CRS-POP-ALFA", "bridge1/sfp-sfpplus1"),
                                                          (3, 2, "10.13-SWT-IOTA", "bridge1/ether1"))),
            item("114", "tv.lldp.loc.walk", valor=walk_loc({3: "sfp1"}))]
        resultado = correr(dados)
        do_113 = [(l["porta_a"], l["b"], l["confianca"], l["conflito"]) for l in resultado.ligacoes
                  if l["a"] == "host:113" and l["b"].startswith("segmento:")]
        self.assertEqual(do_113, [("ether1", "segmento:101:sfp-sfpplus1", 90, False), ("ether1", "segmento:114:sfp1", 90, False)])
        self.assertEqual(conflitos(resultado), 2)

    def test_cenario_nome_ambiguo_nao_cria_ligacao_e_fica_pendente(self):
        dados = amostra()
        dados["host.get"] += [host("120", "10.20-CRS-POP-UNIAO", "192.0.2.20"), host("121", "10.21-RB-POP-UNIAO", "192.0.2.21")]
        dados["item.get"].append(porta("104", "gigabit-ethernet-1/1/7", "OUT-POP-UNIAO"))
        resultado = correr(dados)
        self.assertEqual(entre(resultado, "104", "120") + entre(resultado, "104", "121"), [])
        self.assertEqual(list(resultado.pendentes), [{"tipo": "ambiguo", "host": "104", "porta": "gigabit-ethernet-1/1/7",
                                                      "fonte": "descricao", "texto": "POP-UNIAO", "candidatos": ("120", "121")}])
        self.assertEqual(resultado.cobertura["so_gerencia"], 4)  # os dois continuam órfãos, com a gerência


class Vlan(unittest.TestCase):
    def test_rd13_vlan_que_chega_a_outro_host_e_ligacao_propria_virtual(self):
        dados = amostra()
        dados["item.get"].append(porta("101", "sfp-sfpplus2.900", "PTP-GAMA"))
        resultado = correr(dados)
        (virtual,) = entre(resultado, "101", "103")
        self.assertEqual((virtual["porta_a"], virtual["porta_b"], virtual["camada"], virtual["vlans"]),
                         ("sfp-sfpplus2", None, "virtual", [900]))
        self.assertEqual((fontes(virtual), virtual["confianca"], virtual["conflito"]), (["descricao"], 65, False))
        self.assertEqual(resumidas(resultado)["lig:8899601a18b3"], ESPERADAS["lig:8899601a18b3"])  # o cabo não muda
        # RD-11.2: nome com ponto dá a porta-mãe, medido
        vlans = next(p["vlans"] for p in no(resultado, "host:101")["portas"] if p["nome"] == "sfp-sfpplus2")
        self.assertIn({"id": 900, "interface": "sfp-sfpplus2.900", "descricao": "PTP-GAMA", "aninhamento": "medido", "estado": "up"}, vlans)

        # Um mapa que desenha 101–103 não transforma a VLAN de passagem em cabo na porta do 102 (seria conflito falso).
        dados["map.get"][0]["selements"] += [{"selementid": "5", "elementtype": "0", "elements": [{"hostid": "101"}]},
                                             {"selementid": "6", "elementtype": "0", "elements": [{"hostid": "103"}]}]
        dados["map.get"][0]["links"].append({"linkid": "9", "selementid1": "5", "selementid2": "6", "label": ""})
        resultado = correr(dados)
        self.assertEqual({(l["porta_a"], l["camada"]): fontes(l) for l in entre(resultado, "101", "103")},
                         {("sfp-sfpplus2", "virtual"): ["descricao"], (None, "fisica"): ["mapa"]})
        self.assertFalse(entre(resultado, "101", "102")[0]["conflito"])

    def test_rd11_tabela_q_bridge_da_a_porta_mae(self):
        dados = amostra()
        dados["item.get"] += [porta("104", "vlan55"), item("104", "nt.vlan.walk", valor=(
            ".1.3.6.1.2.1.17.7.1.4.3.1.2.55 = Hex-STRING: 00 00 01 \n"
            ".1.3.6.1.2.1.17.1.4.1.2.24 = INTEGER: 124\n"
            '.1.3.6.1.2.1.31.1.1.1.1.124 = STRING: "gigabit-ethernet-1/1/5"'))]
        portas = {p["nome"]: p["vlans"] for p in no(correr(dados), "host:104")["portas"]}
        self.assertEqual(portas["gigabit-ethernet-1/1/5"], [{"id": 55, "interface": "vlan55", "aninhamento": "medido", "estado": "up"}])
        self.assertNotIn(SEM_PORTA, portas)

    def test_rd11_vlan_que_cita_o_nome_de_uma_porta_mora_nela_como_inferido(self):
        """Regra 5: vale para porta comum, não só para LAG. O nome tem de estar inteiro (`ether1` não é `ether10`)."""
        dados = rede("10.1-RTR-ALFA", itens=[porta("1", "ether1"), porta("1", "ether10"), porta("1", "vlan55", "CLIENTE-ether1"),
                                             porta("1", "vlan56", "ether10 reserva"), porta("1", "vlan57", "SALA-10")])
        portas = {p["nome"]: [(v["interface"], v["aninhamento"]) for v in p["vlans"]] for p in no(correr(dados), "host:1")["portas"]}
        self.assertEqual(portas, {"ether1": [("vlan55", "inferido")], "ether10": [("vlan56", "inferido")],
                                  SEM_PORTA: [("vlan57", "inferido")]})

    def test_rd13_rd18_interface_vlan_com_varios_vizinhos_nao_vira_outro_segmento(self):
        """A VLAN vê o que passa pela porta-mãe: o id entra em `vlans` da ligação que já existe (RD-13)."""
        dados = amostra()
        do_item(dados, "101", "tv.lldp.rem.walk")["lastvalue"] += "\n" + walk_rem((40, 7, "10.14-RB-LAMBDA", "bridge1/sfp1"),
                                                                                  (40, 8, "aldeia-ficticia", ""))
        do_item(dados, "101", "tv.lldp.loc.walk")["lastvalue"] += "\n" + walk_loc({40: "vlan50"})
        dados["item.get"].append(porta("101", "vlan50"))
        resultado = correr(dados)
        self.assertEqual(resumidas(resultado), {**ESPERADAS, "lig:54d7450f2abe": {**ESPERADAS["lig:54d7450f2abe"], "vlans": [50]}})
        self.assertEqual([(n["id"], n["nao_monitorados"]) for n in resultado.nos if n["tipo"] == "segmento"],
                         [("segmento:101:sfp-sfpplus1", 2)])
        vlans = next(p["vlans"] for p in no(resultado, "host:101")["portas"] if p["nome"] == "sfp-sfpplus1")
        self.assertEqual([(v["id"], v["aninhamento"]) for v in vlans], [(50, "medido")])

        # A porta vê só o host 2 e a VLAN vê o 2 e o 3: nada de segundo cabo para o 2. O 3, que não tem outra ligação, fica na rede.
        dados = rede("10.1-RTR-ALFA", "10.2-RTR-BRAVO", "10.3-RTR-CHARLIE", itens=[
            porta("1", "ether1"), porta("1", "vlan10"),
            item("1", "tv.lldp.rem.walk", valor=walk_rem((5, 1, "10.2-RTR-BRAVO", "ether2"), (9, 2, "10.2-RTR-BRAVO", "ether2"),
                                                        (9, 3, "10.3-RTR-CHARLIE", "ether3"))),
            item("1", "tv.lldp.loc.walk", valor=walk_loc({5: "ether1", 9: "vlan10"}))])
        resultado = correr(dados)
        self.assertEqual([(l["porta_a"], l["b"], l["porta_b"], l["camada"], l["vlans"], l["conflito"]) for l in resultado.ligacoes],
                         [(None, "host:3", None, "virtual", [10], False), ("ether1", "host:2", "ether2", "fisica", [10], False)])
        self.assertNotIn("segmento", {n["tipo"] for n in resultado.nos})

    def test_rd18_vlan_com_varios_diz_quem_esta_na_rede_e_nao_quem_e_vizinho(self):
        resumo = lambda dados: {(l["a"][5:], l["porta_a"], l["b"][5:], l["porta_b"], l["camada"], *l["vlans"], *fontes(l), l["confianca"])
                                for l in correr(dados).ligacoes}
        sempre = {("1", "ether1", "2", "ether5", "fisica", 10, "lldp", 99), ("1", "ether3", "3", None, "fisica", 10, "lldp", 90),
                  ("3", None, "4", None, "fisica", "mapa", 75)}
        # O 5 só aparece na VLAN: fica com uma ligação, a do equipamento de menor id. O 4 já chega à torre pelo rádio dele.
        self.assertEqual(resumo(torre()), sempre | {("1", None, "5", None, "virtual", 10, "rede", 70)})
        # Sem o cabo do 3, ele e o 4 são um pedaço solto do mapa: uma ligação basta para prendê-lo.
        solto = torre()
        walk = do_item(solto, "1", "tv.lldp.rem.walk")
        walk["lastvalue"] = "\n".join(linha for linha in walk["lastvalue"].splitlines() if ".0.3.3 = " not in linha)
        self.assertEqual({(l["a"], l["b"]) for l in correr(solto).ligacoes if fontes(l) == ["rede"]}, {("host:1", "host:3"), ("host:1", "host:5")})
        # RouterOS que põe o MAC no id da porta e o nome na descrição, com VLAN que o Zabbix ainda não descobriu e de nome livre,
        # que não pode aparecer (RD-26): sai o mesmo mapa, só sem o id da VLAN. A porta física aparece pela descrição.
        nova = torre()
        nova["item.get"] = [i for i in nova["item.get"] if i["hostid"] != "1" or not i["key_"].startswith("snmp.net")]
        do_item(nova, "1", "tv.lldp.loc.walk")["lastvalue"] = "\n".join(
            f'{LOC}3.{n} = STRING: "02:00:00:00:00:{n:02d}"\n{LOC}4.{n} = STRING: "{nome}"' for n, nome in ((1, "ether1"), (3, "ether3"), (10, "VLAN-clientes-ficticios")))
        self.assertEqual({(l["a"], l["porta_a"], l["b"], l["camada"]) for l in correr(nova).ligacoes},
                         {("host:1", "ether1", "host:2", "fisica"), ("host:1", "ether3", "host:3", "fisica"),
                          ("host:3", None, "host:4", "fisica"), ("host:1", None, "host:5", "virtual")})
        self.assertNotIn("clientes-ficticios", str(correr(nova)))
        # Quem a tabela de IPs do roteador já situa não precisa da VLAN: ela não conta como ligação para a rede IP.
        ips = item("2", "tv.ip.walk", valor="\n".join(f".1.3.6.1.2.1.4.20.1.3.{ip} = IpAddress: {m}" for ip, m in (
            ("192.0.2.14", "255.255.255.240"), ("198.51.100.1", "255.255.255.252"))))
        self.assertEqual(resumo(torre(ips)), sempre | {("2", None, "5", None, "virtual", "rede", 70)})
        # Par que uma pessoa rejeitou não volta pela VLAN: o 5 fica com o outro que o vê.
        (ligacao,) = entre(correr(torre()), "1", "5")
        rejeitada = {**{c: ligacao[c] for c in ("id", "a", "porta_a", "b", "porta_b", "camada")}, "veredito": "rejeitada", "fontes": ["rede"], "autor": "ana"}
        resultado = correr(torre(), decisoes=(rejeitada,))
        self.assertEqual([len(entre(resultado, x, "5")) for x in "12"], [0, 1])
        # A rejeição é daquela ligação, e não do par: a proposta física que a pessoa recusou não tira o 5 da rede.
        self.assertEqual(len(entre(correr(torre(), decisoes=({**rejeitada, "id": "lig:outra", "porta_a": "ether9", "camada": "fisica"},)), "1", "5")), 1)
        # Dois cabos até o 2, e a VLAN mora em um deles: o id entra só nesse, e estar na VLAN com outros não soma confiança (RD-15).
        dois = rede(*TORRE, itens=[porta("1", p) for p in ("ether1", "ether2", "ether1.10")] + [
            item("1", "tv.lldp.rem.walk", valor=walk_rem((1, 1, TORRE[1], "ether5"), (2, 2, TORRE[1], "ether6"), (10, 3, TORRE[1], "br0"), (10, 4, TORRE[4], ""))),
            item("1", "tv.lldp.loc.walk", valor=walk_loc({1: "ether1", 2: "ether2", 10: "ether1.10"}))])
        self.assertEqual([(l["porta_a"], l["vlans"], l["confianca"]) for l in entre(correr(dois), "1", "2")], [("ether1", [10], 90), ("ether2", [], 90)])
        # A VLAN com vários não é vizinho medido: a descrição dela continua podendo ser desfeita pela citação mútua (RD-02).
        textos = [porta("4", "vlan77", "ALFA-VL77"), item("1", "tv.lldp.rem.walk", valor=walk_rem((9, 1, TORRE[1], ""), (9, 2, TORRE[2], ""))),
                  item("1", "tv.lldp.loc.walk", valor=walk_loc({9: "vlan77"})), porta("1", "vlan77", "DELTA-VL77")]
        (citada,) = entre(correr(rede(*TORRE[:4], "10.5-OLT-DELTA", itens=textos)), "1", "4")
        self.assertEqual({(p["fonte"], p["de"]) for p in citada["provas"]}, {("descricao", "host:1"), ("descricao", "host:4")})


class Memoria(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.con = banco.abrir()
        self.ciclo = servidor.Ciclo(self.con)
        ativar = self.assertLogs("agente.servidor")  # o ciclo registra uma linha; aqui ela não interessa
        ativar.__enter__()
        self.addCleanup(ativar.__exit__, None, None, None)
        self.ciclo(ler(), True)

    def sem_lldp(self, dias: int) -> dict:
        dados = avancar(amostra(), dias * DIA)
        for chave in ("tv.lldp.rem.walk", "tv.lldp.loc.walk"):
            do_item(dados, "101", chave)["lastvalue"] = ""  # RD-19: vazio com sucesso é "não sei"
        return dados

    def test_rf09_cenario_lldp_vazio_a_ligacao_continua_igual(self):
        """RD-19 e RD-20: confiança, porta, id, segmento e aninhamento não mudam quando o anúncio some."""
        resultado = self.ciclo(ler(self.sem_lldp(1)), True)
        self.assertEqual(resumidas(resultado), ESPERADAS)
        self.assertEqual(no(resultado, "segmento:101:sfp-sfpplus1")["nao_monitorados"], 2)
        vlans = [v for p in no(resultado, "host:101")["portas"] for v in p["vlans"]]
        self.assertEqual([(v["id"], v["aninhamento"]) for v in vlans], [(803, "medido")])

    def test_rf09_depois_de_7_dias_a_lembranca_some(self):
        resultado = self.ciclo(ler(self.sem_lldp(8)), True)
        self.assertNotIn("lldp", {f for l in resultado.ligacoes for f in fontes(l)})
        self.assertNotIn("segmento", {n["tipo"] for n in resultado.nos})
        (ligacao,) = entre(resultado, "101", "102")
        self.assertEqual((fontes(ligacao), ligacao["confianca"], ligacao["porta_b"]), (["descricao"], 65, None))
        self.assertEqual(resultado.cobertura["so_gerencia"], 3)  # o 114 só era visto por LLDP
        # no banco só fica o que continua sendo visto: o rádio
        self.assertEqual({p.fonte for p in banco.lembrar(self.con, self.sem_lldp(8)["agora"])}, {"radio"})

    def test_rd20_porta_que_hoje_anuncia_outro_vizinho_descarta_a_lembranca(self):
        dados = avancar(amostra(), DIA)
        walk = do_item(dados, "101", "tv.lldp.rem.walk")
        walk["lastvalue"] = walk["lastvalue"].replace("9.2-RB-POP-BETA", "10.14-RB-LAMBDA")
        resultado = self.ciclo(ler(dados), True)
        (antiga,) = entre(resultado, "101", "102")
        self.assertEqual(fontes(antiga), ["descricao"])
        self.assertIn("lldp", fontes(entre(resultado, "101", "114")[0]))
        self.assertNotIn("host:102", {p.b for p in banco.lembrar(self.con, dados["agora"])})

    def test_rd20_vizinho_novo_que_nao_e_host_tambem_descarta_a_lembranca(self):
        """O vizinho novo não vira prova (RD-26), mas a porta anuncia outro equipamento: a lembrança sai."""
        dados = avancar(amostra(), DIA)
        walk = do_item(dados, "101", "tv.lldp.rem.walk")
        walk["lastvalue"] = walk["lastvalue"].replace("9.2-RB-POP-BETA", "equipamento-novo-ficticio")
        resultado = self.ciclo(ler(dados), True)
        (antiga,) = entre(resultado, "101", "102")
        self.assertEqual((fontes(antiga), antiga["confianca"], antiga["porta_b"]), (["descricao"], 65, None))
        self.assertNotIn("host:102", {p.b for p in banco.lembrar(self.con, dados["agora"])})

    def test_rd20_vizinho_que_so_manda_o_mac_nao_desmente_a_lembranca(self):
        """O rádio airOS continua falando LLDP na porta, só com o MAC, e a tabela do MikroTik ficou uma leitura sem o nome dele: a
        ligação não pisca. Um vizinho com nome na mesma porta desmente."""
        radio = f'{REM}5.0.5.1 = STRING: "02:00:00:A1:00:28"\n{REM}9.0.5.1 = ""'
        t = "." + provas._VIZINHO_ROS
        tabela = f'\n{t}3.7 = Hex-STRING: 02 00 00 A1 00 28 \n{t}6.7 = STRING: "10.2-PAINEL-BRAVO"'
        def dia(walk):
            return ler(rede("10.1-CRS-ALFA", "10.2-PAINEL-BRAVO", itens=[
                item("1", "tv.lldp.rem.walk", valor=walk), item("1", "tv.lldp.loc.walk", valor=walk_loc({5: "ether5"}))]))
        ciclo = servidor.Ciclo(banco.abrir())
        with self.assertLogs("agente.servidor"):
            dias = [len(entre(ciclo(dia(walk), True), "1", "2")) for walk in (
                radio + tabela, radio, "", walk_rem((5, 1, "aldeia-ficticia", "ether1")))]
        self.assertEqual(dias, [1, 1, 1, 0])

    def test_rd20_quem_some_da_vlan_com_varios_continua_lembrado(self):
        """Na VLAN, como no segmento, os outros continuam se anunciando quando um cai. E quem sobra sozinho nela não vira vizinho,
        tenha caído um host do Zabbix ou não: o mapa é o mesmo em todos os dias."""
        delta, echo, fora = TORRE[3], TORRE[4], "equipamento-ficticio"
        for caso, dias in (("um cai", [(delta, echo), (delta,)]), ("volta, e cai o outro", [(delta, echo), (delta,), (echo,), (delta, echo)]),
                           ("cai quem não é host", [(delta, fora), (delta,), (delta, fora)])):
            ciclo = servidor.Ciclo(banco.abrir())
            with self.subTest(caso), self.assertLogs("agente.servidor"):
                mapas = [resumidas(ciclo(ler(torre(vlan=vlan)), True)) for vlan in dias]
                self.assertEqual(mapas, mapas[:1] * len(dias))
        # Ontem só o 5 estava nela. Hoje chegaram outros e o 5 caiu: ele continua no mapa.
        ciclo = servidor.Ciclo(banco.abrir())
        with self.assertLogs("agente.servidor"):
            dias = [entre(ciclo(ler(torre(vlan=vlan)), True), "1", "5") for vlan in ((echo,), TORRE[:4])]
        self.assertEqual([[(l["camada"], *fontes(l)) for l in dia] for dia in dias], [[("virtual", "lldp")], [("virtual", "rede")]])

    def test_rd20_numero_que_era_de_vlan_e_hoje_e_de_porta_fisica(self):
        """Trocaram o equipamento: o número 10 deixou de ser a VLAN com vários. A lembrança dela não esconde o cabo medido hoje."""
        def dia(nome, *vizinhos):
            return ler(rede(*TORRE, itens=[item("1", "tv.lldp.rem.walk", valor=walk_rem(*((10, n, v, "") for n, v in enumerate(vizinhos)))),
                                           item("1", "tv.lldp.loc.walk", valor=walk_loc({10: nome}))]))
        ciclo = servidor.Ciclo(banco.abrir())
        with self.assertLogs("agente.servidor"):
            ciclo(dia("vlan10", TORRE[3], TORRE[4]), True)
            (cabo,) = entre(ciclo(dia("ether10", TORRE[1]), True), "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["camada"], fontes(cabo), cabo["confianca"]), ("ether10", "fisica", ["lldp"], 90))

    def test_rd20_anuncio_novo_por_outra_fonte_descarta_a_lembranca_da_porta(self):
        """A porta que o LLDP lembrava ligada ao 102 hoje anuncia o 113 por CDP."""
        dados = self.sem_lldp(1)
        dados["item.get"] += [item("101", "ifOperStatus[27]", "Interface sfp-sfpplus2(OUT-BETA): Operational status", "1"),
                              item("101", "cdpCacheDeviceId[27.1]", valor="10.13-SWT-IOTA"),
                              item("101", "cdpCacheDevicePort[27.1]", valor="gigabit-ethernet-1/1/2")]
        resultado = self.ciclo(ler(dados), True)
        lembradas = {p.chave for p in banco.lembrar(self.con, dados["agora"])}
        self.assertNotIn("lldp|host:101|host:101|sfp-sfpplus2|host:102|sfp-sfpplus1", lembradas)
        # a interface VLAN é outra porta e não anunciou nada hoje: a lembrança dela fica
        self.assertIn("lldp|host:101|host:101|VLAN803-PTP-BETA|host:102|vlan803", lembradas)
        (antiga,) = entre(resultado, "101", "102")
        self.assertIsNone(antiga["porta_b"])  # a porta remota vinha da lembrança descartada
        (nova,) = entre(resultado, "101", "113")
        self.assertEqual((nova["porta_a"], fontes(nova)), ("sfp-sfpplus2", ["cdp"]))

    def test_rd20_a_mesma_porta_com_outro_nome_nao_vira_outra_porta(self):
        """A memória reconhece a porta pelo número, não pelo texto do dia. O walk local chega um ciclo depois do
        remoto: no primeiro ciclo a porta só tem número; no segundo o resultado é o do gabarito, sem sobras."""
        con = banco.abrir()
        ciclo = servidor.Ciclo(con)
        sem_nomes = amostra()
        sem_nomes["item.get"].remove(do_item(sem_nomes, "101", "tv.lldp.loc.walk"))
        self.assertIn("segmento:101:26", {n["id"] for n in ciclo(ler(sem_nomes), True).nos})
        dados = avancar(amostra(), 900)
        resultado = ciclo(ler(dados), True)
        self.assertEqual(resumidas(resultado), ESPERADAS)
        self.assertEqual([n["id"] for n in resultado.nos if n["tipo"] == "segmento"], ["segmento:101:sfp-sfpplus1"])
        lembradas = banco.lembrar(con, dados["agora"])
        self.assertEqual({p.b for p in lembradas if p.b.startswith("segmento:")}, {"segmento:101:sfp-sfpplus1"})
        self.assertNotIn(None, {p.porta_a for p in lembradas if p.fonte == "lldp" and p.a.startswith("host:")})

        # A porta muda de nome no equipamento: a lembrança acompanha, em vez de virar um segundo cabo por 7 dias.
        renomeada = avancar(amostra(), 1800)
        for i in renomeada["item.get"]:
            if i["hostid"] == "101":
                for campo in ("key_", "name", "lastvalue"):
                    i[campo] = i[campo].replace("sfp-sfpplus2", "sfp-sfpplus2-beta")
        (cabo,) = entre(ciclo(ler(renomeada), True), "101", "102")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"], fontes(cabo), cabo["confianca"]),
                         ("sfp-sfpplus2-beta", "sfp-sfpplus1", ["descricao", "lldp"], 95))

    def test_rd20_porta_sem_nome_e_reconhecida_pelo_numero(self):
        """Sem a tabela local a porta só tem número, e a prova sai sem porta: o descarte vale do mesmo jeito."""
        con = banco.abrir()
        ciclo = servidor.Ciclo(con)
        dados = amostra()
        dados["item.get"].remove(do_item(dados, "101", "tv.lldp.loc.walk"))
        self.assertEqual(fontes(entre(ciclo(ler(dados), True), "101", "102")[0]), ["descricao", "lldp"])
        dados = avancar(dados, DIA)
        walk = do_item(dados, "101", "tv.lldp.rem.walk")
        walk["lastvalue"] = walk["lastvalue"].replace("9.2-RB-POP-BETA", "10.3-SWT-GAMA")
        resultado = ciclo(ler(dados), True)
        self.assertEqual(fontes(entre(resultado, "101", "102")[0]), ["descricao"])
        self.assertEqual(fontes(entre(resultado, "101", "103")[0]), ["lldp"])
        self.assertNotIn("host:102", {p.b for p in banco.lembrar(con, dados["agora"])})

    def test_rf09_rd20_os_7_dias_contam_da_ultima_vez_em_que_a_prova_foi_vista(self):
        self.ciclo(ler(avancar(amostra(), 5 * DIA)), True)  # vista no dia 0 e de novo no dia 5
        self.assertEqual(resumidas(self.ciclo(ler(self.sem_lldp(10)), True)), ESPERADAS)  # dia 10: 5 dias sem ver
        resultado = self.ciclo(ler(self.sem_lldp(13)), True)  # dia 13: 8 dias sem ver
        self.assertNotIn("lldp", {f for l in resultado.ligacoes for f in fontes(l)})

    def test_rf09_falha_no_sqlite_nao_derruba_o_ciclo(self):
        """A memória é reforço, não pré-requisito do mapa: sem ela, sai o que a rede diz hoje."""
        self.con.execute("INSERT INTO ligacao_vista VALUES ('estragada', '{não é json', 1800000000)")
        self.assertNotIn("estragada", {p.chave for p in banco.lembrar(self.con, 1800000000)})  # linha ruim vale como esquecida
        self.assertEqual(len(banco.lembrar(self.con, 1800000000)), 6)
        with mock.patch.object(banco, "lembrar", side_effect=sqlite3.OperationalError("disco cheio em /dados/cliente-ficticio-02")), \
                self.assertLogs("agente.servidor", level="ERROR") as log:
            resultado = self.ciclo(ler(self.sem_lldp(1)), True)
        self.assertEqual(fontes(entre(resultado, "101", "102")[0]), ["descricao"])
        self.assertIn("OperationalError", log.output[0])
        self.assertNotIn("cliente-ficticio-02", "\n".join(log.output))

    @unittest.skipIf(os.geteuid() == 0, "root escreve até em arquivo só de leitura")
    def test_t001_banco_so_de_leitura_e_recusado_ao_abrir(self):
        """Com as tabelas já criadas, o `CREATE TABLE IF NOT EXISTS` não escreve: é preciso tentar escrever."""
        with tempfile.TemporaryDirectory() as pasta:
            caminho = str(Path(pasta) / "agente.sqlite")
            banco.abrir(caminho).close()
            os.chmod(caminho, 0o444)
            with self.assertRaises(OSError):
                banco.abrir(caminho)

    def test_t001_banco_cria_as_tabelas_e_reabre_sem_perder_nada(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = str(Path(pasta) / "dados" / "agente.sqlite")
            con = banco.abrir(caminho)
            tabelas = {nome for (nome,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            self.assertEqual(tabelas, {"ligacao_vista", "decisao", "cache_ia", "coleta_vazia", "mapa_aceito", "correcao", "acesso_mcp",
                                       "definicao", "mudanca", "posicao"})
            prova = provas.Prova("radio", "host:107", "host:107", None, "host:108", None, "x", transporte=("radio",))
            banco.guardar_provas(con, [prova], 100)
            con.close()
            self.assertEqual(banco.lembrar(banco.abrir(caminho), 100 + 7 * DIA), [prova])
            self.assertEqual(banco.lembrar(banco.abrir(caminho), 101 + 7 * DIA), [])

    def test_t001_banco_de_antes_da_rd30_abre_e_passa_a_guardar_a_origem_e_as_tags_do_mapa(self):
        """O banco que já está no volume tem `mapa_aceito` sem a coluna da origem: o que há nele é recorte da IA. A das tags
        (014) também falta, e mapa nenhum dele tem tag."""
        with tempfile.TemporaryDirectory() as pasta:
            caminho = str(Path(pasta) / "agente.sqlite")
            antigo = sqlite3.connect(caminho)
            antigo.executescript("""CREATE TABLE mapa_aceito (id TEXT PRIMARY KEY, nome TEXT NOT NULL, hosts TEXT NOT NULL,
                                                              autor TEXT NOT NULL, aceito_em INTEGER NOT NULL);
                                    INSERT INTO mapa_aceito VALUES ('ia:0123456789ab', 'Anel', '["101"]', '7', 1800000000);""")
            antigo.close()
            aceito = {"id": "ia:0123456789ab", "nome": "Anel", "origem": "ia", "hosts": ["101"]}
            for _ in range(2):  # a segunda abertura já encontra a coluna
                con = banco.abrir(caminho)
                self.assertEqual(banco.mapas_guardados(con), [aceito])
                con.close()
            con = banco.abrir(caminho)
            criado = {"id": "manual:ba9876543210", "nome": "Meu mapa", "origem": "manual", "hosts": ["102", "114"]}
            banco.guardar_mapa(con, criado, "7", 1800000001)
            banco.guardar_mapa(con, {**criado, "nome": "Outro nome"}, "7", 1800000002)  # o mesmo id: troca, não soma
            con.execute("INSERT INTO mapa_aceito VALUES ('auto:1', 'De origem que não existe', '[\"103\"]', '7', 1, 'auto', '[]')")
            for n, torta in enumerate(('{', '7', '[7]', '[{"tag": "pop"}]')):  # linha estragada: como mapa que ninguém guardou
                con.execute("INSERT INTO mapa_aceito VALUES (?, 'Torto', '[\"103\"]', '7', 1, 'manual', ?)", (f"manual:{n:012}", torta))
            self.assertEqual(banco.mapas_guardados(con), [aceito, {**criado, "nome": "Outro nome"}])
            com_tag = {**criado, "hosts": [], "tags": [{"tag": "pop", "valor": "Centro"}, {"tag": "papel", "valor": ""}]}
            banco.guardar_mapa(con, com_tag, "7", 1800000003)
            self.assertEqual(banco.mapas_guardados(con), [aceito, com_tag])
            banco.apagar_mapa(con, "ia:0123456789ab")
            con.close()
            self.assertEqual([m["id"] for m in banco.mapas_guardados(banco.abrir(caminho))], ["manual:ba9876543210"])


class Decisoes(unittest.TestCase):
    def setUp(self):
        self.con = banco.abrir()
        self.ciclo = servidor.Ciclo(self.con)
        ativar = self.assertLogs("agente.servidor")
        ativar.__enter__()
        self.addCleanup(ativar.__exit__, None, None, None)
        self.primeiro = self.ciclo(ler(), True)

    def test_rf10_rd28_rejeitada_nao_volta_no_ciclo_seguinte(self):
        banco.decidir(self.con, correlacao.ligacao(self.primeiro, "lig:ca6ca71d72ed"), "rejeitada", "7", 1800000000)
        resultado = self.ciclo(ler(), True)
        self.assertEqual(entre(resultado, "104", "113"), [])
        (outra,) = entre(resultado, "104", "111")  # sem a rival, o conflito acaba
        self.assertEqual((outra["conflito"], outra["confianca"]), (False, 75))
        self.assertEqual(resultado.cobertura["so_gerencia"], 3)  # órfão zero vem depois das decisões

        # Fonte forte que a pessoa já viu ao rejeitar não é "fonte nova": o rádio (85) continua fora.
        banco.decidir(self.con, correlacao.ligacao(self.primeiro, "lig:0623b814416b"), "rejeitada", "7", 1800000000)
        self.assertEqual(entre(self.ciclo(ler(), True), "107", "108"), [])

    def test_rd28_so_volta_com_fonte_nova_de_base_85_ou_mais(self):
        banco.decidir(self.con, correlacao.ligacao(self.primeiro, "lig:ca6ca71d72ed"), "rejeitada", "7", 1800000000)
        dados = amostra()
        dados["item.get"].append(porta("113", "ether9", "LINK-SWT-DELTA"))  # descrição de novo: fonte velha
        self.assertEqual(entre(self.ciclo(ler(dados), True), "104", "113"), [])
        do_host(dados, "113")["tags"] = [{"tag": "nt:uplink", "value": "10.4-SWT-DELTA:gigabit-ethernet-1/1/5"}]
        (voltou,) = entre(self.ciclo(ler(dados), True), "104", "113")
        self.assertEqual((fontes(voltou), voltou["confianca"]), (["descricao", "tag"], 95 + 10 + 5 - 20))

    def test_rd28_o_limite_da_fonte_nova_e_85(self):
        """Rádio tem base 85, exatamente o limite: basta para a rejeitada voltar. O par PTP (70) não basta."""
        banco.decidir(self.con, correlacao.ligacao(self.primeiro, "lig:ca6ca71d72ed"), "rejeitada", "7", 1800000000)
        dados = amostra()
        dados["item.get"].append(item("113", "sinal[2.0.0.0.0.4]", "10.4-SWT-DELTA (Sinal)", "-50"))
        (voltou,) = entre(self.ciclo(ler(dados), True), "104", "113")
        self.assertEqual((fontes(voltou), voltou["confianca"]), (["descricao", "radio"], 85 + 5 - 20))

        banco.decidir(self.con, correlacao.ligacao(self.primeiro, "lig:c4fa67f05489"), "rejeitada", "7", 1800000000)
        dados = amostra()
        do_host(dados, "103")["name"], do_host(dados, "104")["name"] = "PTP-GAMA-DELTA", "PTP-DELTA-GAMA"
        self.assertEqual(entre(self.ciclo(ler(dados), True), "103", "104"), [])

    def test_rd02_decisao_e_lembranca_acompanham_a_visao_principal(self):
        """Vincular um template à visão que era só de ping troca a principal. O que a pessoa decidiu e o que a memória guarda falam do
        equipamento, não do hostid daquele dia."""
        def dia(*itens):
            dados = rede("10.1-RTR-ALFA", "10.2-SWT-BRAVO", "10.2-SWT-BRAVO--VISTA-SUL", "10.4-SWT-CHARLIE", itens=[
                porta("1", "ether5", "PTP-BRAVO"), porta("1", "ether6"), porta("3", "ether1"), *itens])
            do_host(dados, "3")["interfaces"][0]["ip"] = "192.0.2.2"
            return ler(dados)
        lldp = [item("1", "tv.lldp.rem.walk", valor=walk_rem((6, 1, "10.2-SWT-BRAVO", "ether1"))),
                item("1", "tv.lldp.loc.walk", valor=walk_loc({6: "ether6"}))]
        troca = porta("2", "ether1")
        antes = self.ciclo(dia(*lldp), True)
        (velha, medida) = sorted(entre(antes, "1", "3"), key=lambda l: l["porta_a"])
        self.assertEqual((fontes(velha), fontes(medida)), (["descricao"], ["lldp"]))
        banco.decidir(self.con, velha, "rejeitada", "7", 1800000000)
        # A principal passa da 3 para a 2 e o LLDP desta vez não veio: a rejeitada não volta, e a lembrada não vira duas.
        depois = self.ciclo(dia(troca), True)
        self.assertEqual(entre(depois, "1", "3"), [])
        self.assertEqual([(l["porta_a"], l["porta_b"], l["conflito"]) for l in entre(depois, "1", "2")], [("ether6", "ether1", False)])
        banco.decidir(self.con, medida, "aceita", "7", 1800000001)
        (aceita,) = entre(self.ciclo(dia(troca, *lldp), True), "1", "2")
        self.assertEqual((aceita["confianca"], aceita["conflito"]), (100, False))
        # Se a principal nova vem depois da outra ponta na ordem da RD-29, as portas vão junto.
        ctx = provas.Contexto(dia())
        self.assertEqual(correlacao._decisao_na_principal(ctx, {"a": "host:2", "b": "host:2x", "porta_a": "ether1", "porta_b": "ether9"}),
                         {"a": "host:2x", "b": "host:3", "porta_a": "ether9", "porta_b": "ether1"})

    def test_rd15_aceita_vira_prova_manual_e_confianca_100(self):
        banco.decidir(self.con, correlacao.ligacao(self.primeiro, "lig:0f26af6fa189"), "aceita", "7", 1800000000)
        (aceita,) = entre(self.ciclo(ler(), True), "104", "111")
        self.assertEqual((aceita["id"], aceita["confianca"], aceita["veredito"]), ("lig:0f26af6fa189", 100, "confirmada"))
        self.assertEqual(fontes(aceita), ["manual", "mapa"])


class Estados(unittest.TestCase):
    def test_cenario_proxy_fora_do_ar_host_cego_e_ligacao_sem_epicentro(self):
        dados = amostra()
        do_host(dados, "102")["proxyid"] = "2"  # proxy-dois está offline; o último ping do 102 era 1
        resultado = correr(dados)
        self.assertEqual(no(resultado, "host:102")["estado"], "cego")
        (ligacao,) = entre(resultado, "101", "102")
        self.assertEqual((ligacao["estado"], ligacao["epicentro"]), ("cego", False))

    def test_rd22_cenario_proxy_fora_todo_host_cego_diz_quem_o_mede(self):
        """Requirements da 003, cenário "proxy fora": a faixa diz "Sem visão de N hosts: proxy X fora". A ligação de
        gerência só existe para o órfão (RD-21); para o host com vizinhança, quem aponta o proxy é o `medido_por`."""
        dados = amostra()
        for hostid in ("107", "108"):  # ligados por rádio e medidos pelo proxy-dois, que está offline
            do_host(dados, hostid)["proxyid"] = "2"
        do_host(dados, "109")["proxyid"] = "0"  # medido pelo servidor
        do_host(dados, "102").update(monitored_by="2", proxy_groupid="5", assigned_proxyid="9")  # proxy que a leitura não trouxe
        fora = {"id": "proxy:2", "nome": "proxy-dois", "estado": "queda"}
        resultado = correr(dados)
        resposta = correlacao.topologia(resultado)
        self.assertEqual([n["id"] for n in resposta["nos"] if n["estado"] == "cego" and n.get("medido_por") == fora],
                         ["host:107", "host:108", "host:110"])
        self.assertEqual(no(resultado, "host:101")["medido_por"], {"id": "proxy:1", "nome": "proxy-um", "estado": "vivo"})
        self.assertEqual(no(resultado, "host:109")["medido_por"], {"id": "servidor", "nome": "Zabbix server", "estado": "vivo"})
        self.assertEqual(no(resultado, "host:102")["medido_por"], {"id": "proxy:9", "nome": "proxy 9", "estado": "desconhecido"})
        self.assertFalse([n["id"] for n in resposta["nos"] if (n["tipo"] == "host") != ("medido_por" in n)])  # só host
        # Sem o órfão, o nó do proxy nem vem na resposta; os cegos dele continuam dizendo quem os mede, no recorte também.
        do_host(dados, "110")["proxyid"] = "1"
        recorte = correlacao.vizinhanca(correr(dados), "107")
        self.assertEqual([(n["id"], n["estado"], n["medido_por"]) for n in recorte["nos"]],
                         [("host:107", "cego", fora), ("host:108", "cego", fora)])

    def test_rd22_ordem_do_estado_do_host(self):
        agora, sem = 1000, {"interfaces": []}

        def ping(valor, idade, delay="1m"):
            return {"lastvalue": valor, "lastclock": str(agora - idade), "delay": delay}

        self.assertEqual(estado.do_host(sem, ping("1", 30), "queda", False, agora), "cego")  # proxy offline
        self.assertEqual(estado.do_host(sem, ping("1", 301), "vivo", False, agora), "cego")  # 3 × 1m < 5 min
        self.assertEqual(estado.do_host(sem, ping("1", 301, "5m"), "vivo", False, agora), "vivo")  # 3 × 5m
        self.assertEqual(estado.do_host(sem, ping("1", 899, "{$ICMP.INTERVALO}"), "vivo", False, agora), "vivo")  # macro = 5 min
        self.assertEqual(estado.do_host(sem, ping("0", 30), "vivo", True, agora), "queda")  # queda vence problema
        self.assertEqual(estado.do_host(sem, ping("1", 30), "vivo", True, agora), "problema")
        self.assertEqual(estado.do_host(sem, ping("", 30), "vivo", False, agora), "desconhecido")
        for disponivel, esperado in (("1", "vivo"), ("2", "queda"), ("0", "desconhecido")):
            interface = {"interfaces": [{"main": "1", "available": disponivel}]}
            self.assertEqual(estado.do_host(interface, None, "vivo", False, agora), esperado)  # sem icmpping

    def test_rd22_com_dois_pings_vale_o_do_proprio_host_e_nao_o_que_tem_outro_alvo(self):
        def ping(hostid: str, itemid: str, chave: str, valor: str) -> dict:
            return {**item(hostid, chave, "ICMP ping", valor), "itemid": itemid}

        dados = rede("SWT-ALFA", "SWT-BETA", "SWT-GAMA", "SWT-DELTA", "SWT-EPSILON")  # cada um com `icmpping` = 1
        dados["item.get"].append(ping("1", "21", "icmpping[192.0.2.9]", "0"))  # itemid menor que o do ping do host
        dados["item.get"].append(ping("2", "99999", "icmpping[192.0.2.9,3]", "0"))  # itemid maior
        # Sem alvo, ou com a macro do próprio host, também é o ping dele; aqui quem tem alvo é o de menor itemid.
        for hostid, propria in (("3", "icmpping[,3]"), ("4", 'icmpping["{HOST.CONN}",3]')):
            do_item(dados, hostid, "icmpping").update(key_="icmpping[192.0.2.9]", itemid=hostid + "0")
            dados["item.get"].append(ping(hostid, hostid + "1", propria, "0"))
        do_item(dados, "5", "icmpping").update(key_="icmpping[192.0.2.9]", lastvalue="0")  # o único ping que o host tem
        resultado = correr(dados)
        self.assertEqual([no(resultado, f"host:{n}")["estado"] for n in "12345"], ["vivo", "vivo", "queda", "queda", "queda"])

        # O ping que insiste antes de dar o host por caído, do Zabbix 8.0, com e sem parâmetros.
        dados = rede("SWT-ALFA", "SWT-BETA", "SWT-GAMA")
        for hostid, chave in (("1", "icmppingretry"), ("2", "icmppingretry[,3]"), ("3", "icmppingretry[192.0.2.9]")):
            do_item(dados, hostid, "icmpping").update(key_=chave, lastvalue="0")
        dados["item.get"].append(ping("3", "99999", "icmpping", "1"))
        self.assertEqual([no(correr(dados), f"host:{n}")["estado"] for n in "123"], ["queda", "queda", "vivo"])

    def test_rd22_grupo_de_proxies_sem_proxy_atribuido_e_medido_pelo_servidor(self):
        dados = amostra()
        do_host(dados, "109").update(monitored_by="2", proxy_groupid="5", assigned_proxyid="0", proxyid="0")
        do_host(dados, "110").update(monitored_by="2", proxy_groupid="5", assigned_proxyid="1", proxyid="0")
        resultado = correr(dados)
        (gerencia,) = [l for l in resultado.ligacoes if l["a"] == "host:109"]
        self.assertEqual((gerencia["b"], gerencia["transporte"], gerencia["estado"]), ("servidor", ["tcp"], "vivo"))
        self.assertEqual(no(resultado, "servidor")["estado"], "vivo")
        self.assertEqual([l["b"] for l in resultado.ligacoes if l["a"] == "host:110"], ["proxy:1"])

    def test_rd12_o_lag_caido_sem_ligacao_diz_os_membros_como_o_que_tem(self):
        """Se só o LAG com ligação dissesse os membros, eles contariam, a quem não a enxerga, que há um host do outro lado."""
        lag = [porta("1", "Eth-Trunk1", "TRONCO", "2"), porta("1", "GigabitEthernet0/0/1", "TRONCO"), porta("1", "GigabitEthernet0/0/2", "TRONCO")]
        self.assertEqual(no(correr(rede("10.1-SWT-ALFA", itens=lag)), "host:1")["portas"], [
            {"nome": "Eth-Trunk1", "descricao": "TRONCO", "membros": ["GigabitEthernet0/0/1", "GigabitEthernet0/0/2"], "estado": "down", "vlans": []}])

    def test_rd23_rd25_porta_down_derruba_a_ligacao_e_o_segmento(self):
        dados = amostra()
        do_item(dados, "101", "snmp.net.status.if[sfp-sfpplus2]")["lastvalue"] = "2"
        do_item(dados, "101", "snmp.net.status.if[sfp-sfpplus1]")["lastvalue"] = "7"
        do_item(dados, "101", "snmp.net.status.if[ether1]")["lastvalue"] = "2"
        resultado = correr(dados)
        (ligacao,) = entre(resultado, "101", "102")
        self.assertEqual((ligacao["estado"], ligacao["epicentro"]), ("queda", True))
        self.assertEqual(no(resultado, "segmento:101:sfp-sfpplus1")["estado"], "queda")
        # RD-12: porta em queda entra na resposta mesmo sem ligação nem VLAN
        self.assertIn({"nome": "ether1", "descricao": "NOBREAK", "estado": "down", "vlans": []}, no(resultado, "host:101")["portas"])
        self.assertEqual(estado.da_porta("6"), "desconhecido")

    def test_rd24_ligacao_de_gerencia_nunca_e_epicentro(self):
        dados = amostra()
        do_item(dados, "109", "icmpping")["lastvalue"] = "0"
        (gerencia,) = [l for l in correr(dados).ligacoes if l["a"] == "host:109"]
        self.assertEqual((gerencia["estado"], gerencia["epicentro"]), ("queda", False))

    def test_valor_fora_do_esperado_em_um_item_nao_derruba_a_rede(self):
        dados = amostra()
        do_item(dados, "101", "icmpping")["lastvalue"] = "inf"
        do_item(dados, "102", "icmpping")["lastvalue"] = "1e999"
        dados["item.get"].append(item("103", "nt.vlan.walk", valor=".1.3.6.1.2.1.17.7.1.4.3.1.2. = Hex-STRING: 80"))
        resultado = correr(dados)
        self.assertEqual((no(resultado, "host:101")["estado"], no(resultado, "host:102")["estado"]), ("desconhecido", "desconhecido"))
        self.assertEqual(no(resultado, "host:104")["estado"], "vivo")
        self.assertEqual([l["id"] for l in resultado.ligacoes], [l["id"] for l in correr().ligacoes])

    def test_estado_do_mapa_e_o_pior_dos_hosts_com_queda_na_frente_de_cego(self):
        """O PHP da 003 refaz o estado de um mapa filtrado com esta mesma ordem."""
        self.assertEqual(estado.PIOR, ("queda", "cego", "problema", "desconhecido", "vivo"))
        dados = amostra()
        for sysmapid, hosts in (("2", ("110", "111")), ("3", ("110", "113")), ("4", ("113", "109"))):  # cego, queda, problema, vivo
            dados["map.get"].append({"sysmapid": sysmapid, "name": f"MAPA-{sysmapid}", "links": [], "selements": [
                {"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in hosts]})
        estados = {m["id"]: m["estado"] for m in correr(dados).mapas}
        self.assertEqual((estados["zabbix:2"], estados["zabbix:3"], estados["zabbix:4"]), ("queda", "cego", "problema"))

    def test_gerado_em_usa_o_relogio_real_e_nao_o_dos_dados(self):
        """Contrato, modo amostra: a idade dos itens usa o `agora` do arquivo; `gerado_em` usa o relógio real."""
        dados = amostra()
        dados["agora"] += 400 * DIA  # o relógio dos dados bem longe do real
        for i in dados["item.get"]:
            i["lastclock"] = str(int(i["lastclock"]) + 400 * DIA)
        resultado = correr(dados)
        self.assertLess(abs(resultado.gerado_em - time.time()), 60)
        self.assertEqual(correlacao.topologia(resultado)["gerado_em"], resultado.gerado_em)
        self.assertEqual(no(resultado, "host:101")["estado"], "vivo")  # a idade do ping seguiu o relógio dos dados


class Mapas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resultado = correr()

    def test_rf11_rd30_mapa_so_com_motivo_e_host_sem_mapa_fica_no_mapa_total(self):
        mapas = correlacao.lista_de_mapas(self.resultado)["mapas"]
        self.assertEqual(set(mapas[0]), {"id", "nome", "origem", "hosts", "estado"})
        self.assertEqual(mapas[0], {"id": "zabbix:1", "nome": "POP-TETA", "origem": "zabbix",
                                    "hosts": ["104", "111", "112"], "estado": "queda"})
        # Depois do mapa do Zabbix, os que a tag `tv:mapa` dos hosts pede, por nome. E mais nenhum.
        self.assertEqual([(m["id"], m["nome"], m["origem"], m["hosts"], m["estado"]) for m in mapas[1:]], [
            (id_da_tag("Acesso DELTA"), "Acesso DELTA", "tag", ["104", "111", "113"], "queda"),
            (id_da_tag("Anel ALFA"), "Anel ALFA", "tag", ["101", "102", "114"], "vivo"),
            (id_da_tag("Torre ETA"), "Torre ETA", "tag", ["107", "108"], "vivo")])
        # Nada automático: nem "Vizinhança de …", nem "Só gerência: …". Quem ficou sem mapa vive no mapa total.
        sem_mapa = {h["hostid"] for h in amostra()["host.get"]} - {h for m in mapas for h in m["hosts"]}
        self.assertEqual(sem_mapa, {"103", "105", "106", "109", "110"})
        self.assertLessEqual({f"host:{h}" for h in sem_mapa}, {n["id"] for n in correlacao.topologia(self.resultado)["nos"]})
        # A comunidade (D-04) segue calculada entre os que a leitura não pôs em mapa, só como candidata a recorte
        # para o investigador: fica fora de `mapas`. Quem só tem gerência não forma comunidade.
        self.assertEqual(self.resultado.comunidades, (["105", "106"],))
        sem_tag = amostra()
        for h in sem_tag["host.get"]:
            h["tags"] = []
        sem_tag = correr(sem_tag)
        self.assertEqual([m["id"] for m in sem_tag.mapas], ["zabbix:1"])
        self.assertEqual(sem_tag.comunidades, (["101", "102", "114"], ["105", "106"], ["107", "108"]))

    def test_rd30_a_tag_tv_mapa_do_cadastro_do_host_cria_o_mapa(self):
        def com(*tags, hosts: int = 3) -> dict:
            """Rede de hosts "1", "2"…, com (hostid, nome da tag, valor) no cadastro de cada um."""
            dados = rede(*(f"10.{n}-RTR-N{n}" for n in range(1, hosts + 1)))
            for hid, tag, valor in tags:
                do_host(dados, hid)["tags"].append({"tag": tag, "value": valor})
            return dados

        def de_tag(dados: dict) -> list:
            return [(m["nome"], m["hosts"]) for m in correr(dados).mapas if m["origem"] == "tag"]

        self.assertEqual(correr(com()).mapas, ())  # sem tag e sem mapa do Zabbix, mapa nenhum
        # O nome é o valor em uma linha: sem espaço nas pontas, com um só por dentro e sem caractere de controle.
        self.assertEqual(de_tag(com(("1", "tv:mapa", "  Anel \t do\x00  norte\n"), ("2", "tv:mapa", "Anel do norte"))),
                         [("Anel do norte", ["1", "2"])])
        # Vazio, ou com mais de 64 caracteres, é ignorado; com 64 vale.
        self.assertEqual(de_tag(com(("1", "tv:mapa", ""), ("1", "tv:mapa", " \t "), ("2", "tv:mapa", "x" * 65),
                                    ("3", "tv:mapa", " " + "y" * 64 + " "))), [("y" * 64, ["3"])])
        # Nomes que só diferem na caixa são o mesmo mapa, com a grafia do host de menor hostid: o 9 vem antes do 10.
        self.assertEqual(de_tag(com(("10", "tv:mapa", "ANEL NORTE"), ("9", "tv:mapa", "Anel Norte"), hosts=10)),
                         [("Anel Norte", ["9", "10"])])
        # O id sai do nome sem a caixa: é o mesmo em qualquer grafia, e não muda quando entra ou sai host.
        ids = {m["id"] for dados in (com(("1", "tv:mapa", "Anel Norte")), com(("2", "tv:mapa", "ANEL  NORTE"), ("3", "tv:mapa", "anel norte")))
               for m in correr(dados).mapas}
        self.assertEqual(ids, {"tag:" + hashlib.sha256("anel norte".encode()).hexdigest()[:12]})
        # Host com várias tags entra em cada mapa; a mesma tag duas vezes conta uma. Os mapas saem por nome.
        self.assertEqual(de_tag(com(("1", "tv:mapa", "Beta"), ("1", "tv:mapa", "alfa"), ("1", "tv:mapa", "ALFA"), ("2", "tv:mapa", "Beta"))),
                         [("ALFA", ["1"]), ("Beta", ["1", "2"])])
        # Só a tag de nome `tv:mapa`, e só a do cadastro do host: a herdada de template, a de item e a de trigger não
        # valem, e o agente nem as pede ao Zabbix.
        outras = com(("1", "TV:MAPA", "Outra caixa"), ("1", "tv:mapa2", "Outro nome"), ("1", "nt:uplink", "10.2-RTR-N2"))
        do_host(outras, "2")["inheritedTags"] = [{"tag": "tv:mapa", "value": "Do template"}]
        outras["item.get"][0]["tags"] = [{"tag": "tv:mapa", "value": "Do item"}]
        outras["trigger.get"] = [{"triggerid": "1", "description": "x", "priority": "4", "value": "1", "hosts": [{"hostid": "3"}],
                                  "tags": [{"tag": "tv:mapa", "value": "Do trigger"}]}]
        self.assertEqual(de_tag(outras), [])
        pedidos = {}

        class Anota(Dados):
            def chamar(self, metodo, params=None):
                pedidos[metodo] = params or {}
                return super().chamar(metodo, params)

        zabbix.ler_estrutura(Anota(outras), CFG)
        self.assertEqual({metodo: sorted(p for p in params if "Tags" in p) for metodo, params in pedidos.items()},
                         {"host.get": ["selectTags"], "map.get": [], "item.get": [], "trigger.get": [], "proxy.get": []})

    def test_rd30_rd02_a_tag_de_qualquer_visao_poe_a_principal_no_mapa(self):
        """Como no mapa do Zabbix: o mesmo IP em dois hosts é um equipamento, e quem responde por ele é a visão principal."""
        dados = rede("10.1-RTR-ALFA", "10.2-SWT-BRAVO--VISTA-NORTE", "10.2-SWT-BRAVO", itens=[porta("3", "ether1")])
        do_host(dados, "3")["interfaces"][0]["ip"] = "192.0.2.2"  # o 2 e o 3 são o mesmo equipamento, e o 3 lê as portas
        do_host(dados, "2")["tags"] = [{"tag": "tv:mapa", "value": "Anel"}]
        self.assertEqual([(m["nome"], m["hosts"]) for m in correr(dados).mapas], [("Anel", ["3"])])

    def no_contrato(self, mapa: dict) -> dict:
        """O mapa, depois de conferido com o `mapa` do esquema: o que só serve ao filtro de permissão também é contrato."""
        if jsonschema:
            jsonschema.Draft202012Validator({"$ref": "#/$defs/mapa", "$defs": ESQUEMA["$defs"]}).validate(mapa)
        return mapa

    def test_rd30_rd02_o_mapa_diz_onde_esta_a_tag_que_nao_e_do_host_listado(self):
        """O nome do mapa é o valor da tag. Com a tag só em outra visão, quem enxerga a principal e não a visão que tem
        a tag leria um valor que o Zabbix não lhe mostra. O agente não conhece permissão: diz em `tag_em` onde a tag
        está, e o filtro do módulo só deixa o host no mapa de quem enxerga uma dessas visões."""
        dados = rede("10.1-RTR-ALFA", "10.2-SWT-BRAVO--VISTA-NORTE", "10.2-SWT-BRAVO", "10.2-SWT-BRAVO--VISTA-SUL",
                     itens=[porta("3", "ether1")])
        for hid in "34":
            do_host(dados, hid)["interfaces"][0]["ip"] = "192.0.2.2"  # 2, 3 e 4 são o mesmo equipamento; o 3 lê as portas
        for hid, nomes in (("1", ["Contrato SIGMA"]), ("2", ["Contrato SIGMA"]), ("3", ["Anel"]), ("4", ["contrato sigma", "Anel"])):
            do_host(dados, hid)["tags"] = [{"tag": "tv:mapa", "value": nome} for nome in nomes]
        mapas = {m["nome"]: self.no_contrato(m) for m in correlacao.lista_de_mapas(correr(dados))["mapas"]}
        # O 3 entrou em "Contrato SIGMA" pela tag do 2 e do 4. O 1 tem a tag no próprio cadastro, e não leva nota.
        # O 4 a escreve de outro jeito: as grafias vão junto, a de cada host que tem a tag (teste seguinte).
        self.assertEqual(mapas["Contrato SIGMA"], {"id": id_da_tag("Contrato SIGMA"), "nome": "Contrato SIGMA", "origem": "tag",
                                                   "hosts": ["1", "3"], "tag_em": {"3": ["2", "4"]}, "estado": "vivo",
                                                   "grafias": {"1": "Contrato SIGMA", "2": "Contrato SIGMA", "4": "contrato sigma"}})
        # Em "Anel" a principal tem a tag: quem a enxerga lê a tag nela, e o campo não vem.
        self.assertEqual(mapas["Anel"], {"id": id_da_tag("Anel"), "nome": "Anel", "origem": "tag", "hosts": ["3"], "estado": "vivo"})
        # Sem visões, nenhum mapa leva a nota: é o caso da amostra inteira.
        self.assertFalse([m["id"] for m in self.resultado.mapas if "tag_em" in m])

    def test_rd30_o_mapa_diz_como_cada_host_escreve_o_nome_quando_as_grafias_divergem(self):
        """Nomes que só diferem na caixa são um mapa só, com a grafia do host de menor hostid. Para quem não enxerga esse
        host, lê-la é saber que ele existe, e como a tag está escrita nele. O agente não conhece permissão: manda em
        `grafias` a de cada host que tem a tag, em ordem de hostid, e o filtro do módulo fica com a do menor que o
        usuário enxerga. Sem divergência o campo não vem."""
        dados = rede(*(f"10.{n}-RTR-N{n}" for n in range(1, 11)))
        for hid, nome in (("10", "anel alfa"), ("2", "Anel ALFA"), ("9", "Anel ALFA"), ("3", "Straße"), ("4", "STRASSE"), ("5", "Torre"), ("6", "Torre")):
            do_host(dados, hid)["tags"].append({"tag": "tv:mapa", "value": nome})
        do_host(dados, "9")["tags"].append({"tag": "tv:mapa", "value": "ANEL ALFA"})  # duas no mesmo host: vai uma só
        mapas = {m["nome"]: self.no_contrato(m) for m in correlacao.lista_de_mapas(correr(dados))["mapas"]}
        self.assertEqual(mapas["Anel ALFA"], {"id": id_da_tag("anel alfa"), "nome": "Anel ALFA", "origem": "tag", "hosts": ["2", "9", "10"],
                                              "grafias": {"2": "Anel ALFA", "9": "ANEL ALFA", "10": "anel alfa"}, "estado": "vivo"})
        self.assertEqual(list(mapas["Anel ALFA"]["grafias"]), ["2", "9", "10"])  # a ordem em que o filtro escolhe
        self.assertEqual(mapas["Straße"]["grafias"], {"3": "Straße", "4": "STRASSE"})  # o que o `casefold` iguala
        self.assertNotIn("grafias", mapas["Torre"])
        self.assertFalse([m["id"] for m in self.resultado.mapas if "grafias" in m])  # nem em mapa nenhum da amostra

    def test_rd30_o_mapa_guardado_diz_que_hosts_dele_sairam_da_leitura(self):
        """O mapa criado na página e o aceito só aparecem a quem enxerga todos os hosts com que foram guardados. O host
        apagado ou desativado no Zabbix sai da leitura e de `hosts`. Se saísse sem deixar rastro, o mapa passaria a
        aparecer a quem não o enxergava: os que saíram vão em `ausentes`, para o filtro do módulo."""
        guardados = [{"id": "manual:aaaaaaaaaaaa", "nome": "Anel do 10.11-SWT-TETA", "origem": "manual", "hosts": ["104", "111"]},
                     {"id": "manual:bbbbbbbbbbbb", "nome": "Par", "origem": "manual", "hosts": ["101", "102"]},
                     {"id": "ia:cccccccccccc", "nome": "TETA e IOTA", "origem": "ia", "hosts": ["999", "111", "113"]},
                     {"id": "ia:dddddddddddd", "nome": "Só quem saiu", "origem": "ia", "hosts": ["111"]}]
        dados = amostra()
        for metodo in ("host.get", "item.get"):  # o 111 foi desativado no Zabbix: o agente só lê host com status 0
            dados[metodo] = [linha for linha in dados[metodo] if linha["hostid"] != "111"]
        leitura = ler(dados)
        resultado = estado.calcular(correlacao.estruturar(leitura, mapas_guardados=guardados), leitura)
        mapas = {m["id"]: self.no_contrato(m) for m in correlacao.lista_de_mapas(resultado)["mapas"] if m["origem"] in ("manual", "ia")}
        self.assertEqual(mapas, {
            "manual:aaaaaaaaaaaa": {"id": "manual:aaaaaaaaaaaa", "nome": "Anel do 10.11-SWT-TETA", "origem": "manual",
                                    "hosts": ["104"], "ausentes": ["111"], "estado": "vivo"},
            "manual:bbbbbbbbbbbb": {"id": "manual:bbbbbbbbbbbb", "nome": "Par", "origem": "manual", "hosts": ["101", "102"],
                                    "estado": "vivo"},  # inteiro: sem a nota
            "ia:cccccccccccc": {"id": "ia:cccccccccccc", "nome": "TETA e IOTA", "origem": "ia", "hosts": ["113"],
                                "ausentes": ["999", "111"], "estado": "problema"}})  # sem nenhum host na leitura, o mapa não sai
        # Com o 111 de volta, o mapa volta inteiro: a nota fala da leitura de agora, e o banco não mudou.
        de_volta = correlacao.estruturar(ler(amostra()), mapas_guardados=guardados).mapas
        self.assertEqual([(m["id"], m["hosts"], m.get("ausentes")) for m in de_volta if m["origem"] == "manual"],
                         [("manual:aaaaaaaaaaaa", ["104", "111"], None), ("manual:bbbbbbbbbbbb", ["101", "102"], None)])

    def test_014_o_mapa_criado_por_tag_acompanha_quem_tem_a_tag(self):
        """Quem ganha a tag entra sozinho, e quem a perde sai. O mapa guarda as tags, e não os hosts delas."""
        def correr_com(tags: dict, *guardados) -> tuple[list, dict]:
            """{hostid: as tags do cadastro} e os mapas guardados → as linhas de `/tags` e {id: o mapa da lista}."""
            dados = rede("10.1-RTR-ALFA", "10.2-SWT-BRAVO--VISTA-NORTE", "10.2-SWT-BRAVO", *(f"10.{n}-RTR-N{n}" for n in range(4, 11)),
                         itens=[porta("3", "ether1")])
            do_host(dados, "3")["interfaces"][0]["ip"] = "192.0.2.2"  # o 2 e o 3 são o mesmo equipamento, e o 3 lê as portas
            for hid, pares in tags.items():
                do_host(dados, hid)["tags"] = [{"tag": tag, "value": valor} for tag, valor in pares]
            leitura = ler(dados)
            resultado = estado.calcular(correlacao.estruturar(leitura, mapas_guardados=guardados), leitura)
            linhas, mapas = correlacao.lista_de_tags(resultado)["tags"], correlacao.lista_de_mapas(resultado)["mapas"]
            return linhas, {m["id"]: self.no_contrato(m) for m in mapas if m["origem"] == "manual"}

        def mapa(ident: str, hosts=(), **tags) -> dict:
            return {"id": f"manual:{ident * 12}", "nome": ident, "origem": "manual", "hosts": list(hosts),
                    "tags": [{"tag": t, "valor": v} for t, v in tags.items()]}

        cadastro = {"1": [("pop", "Centro"), ("pop", "Centro")], "2": [("pop", "Centro")], "10": [("pop", "Centro"), ("papel", "core")],
                    "9": [("pop", "Norte")], "4": [("pop", "")], "5": [("Pop", "Centro")],
                    "6": [("tv:mapa", "Anel"), ("tv:sem-lldp-snmp", ""), ("nt:uplink", "10.1-RTR-ALFA"), ("nt:parent", "10.1-RTR-ALFA")]}
        centro, geral, soma, misto, ninguem = (mapa("a", pop="Centro"), mapa("b", pop=""), mapa("c", pop="Norte", papel="core"),
                                               mapa("d", ["8", "1", "999"], pop="Centro"), mapa("e", pop="Sul"))
        linhas, mapas = correr_com(cadastro, centro, geral, soma, misto, ninguem)
        # Uma linha por tag e valor, com a caixa como está, em ordem, e quem a tem pela visão principal: a do 2 é do 3.
        # As tags que já têm função no agente ficam de fora.
        self.assertEqual(linhas, [{"tag": "Pop", "valor": "Centro", "hosts": ["5"]}, {"tag": "papel", "valor": "core", "hosts": ["10"]},
                                  {"tag": "pop", "valor": "", "hosts": ["4"]}, {"tag": "pop", "valor": "Centro", "hosts": ["1", "3", "10"]},
                                  {"tag": "pop", "valor": "Norte", "hosts": ["9"]}])
        self.assertEqual(mapas[centro["id"]], {**centro, "hosts": ["1", "3", "10"], "fixos": [], "estado": "vivo"})
        self.assertEqual(mapas[geral["id"]]["hosts"], ["1", "3", "4", "9", "10"])  # valor vazio: qualquer valor
        self.assertEqual(mapas[soma["id"]]["hosts"], ["9", "10"])  # duas tags somam
        # Os escolhidos a dedo entram com os da tag. Só eles contam como ausentes, e o que também tem a tag vem uma vez.
        self.assertEqual({c: mapas[misto["id"]][c] for c in ("hosts", "fixos", "ausentes")},
                         {"hosts": ["1", "3", "8", "10"], "fixos": ["8", "1"], "ausentes": ["999"]})
        self.assertNotIn(ninguem["id"], mapas)
        # O 1 perde a tag, o 7 a ganha, e o Sul aparece: o que está guardado é o mesmo.
        _, mapas = correr_com({"2": [("pop", "Centro")], "7": [("pop", "Centro"), ("pop", "Sul")]}, centro, ninguem)
        self.assertEqual([m["hosts"] for m in mapas.values()], [["3", "7"], ["7"]])

    def test_rd30_ordem_dos_mapas_zabbix_tag_criado_e_aceito(self):
        dados = amostra()
        for sysmapid in ("10", "9"):
            dados["map.get"].append({"sysmapid": sysmapid, "name": f"MAPA-{sysmapid}", "links": [], "selements": [
                {"selementid": "1", "elementtype": "0", "elements": [{"hostid": "109"}]}]})
        guardados = [{"id": "ia:bbbbbbbbbbbb", "nome": "Anel", "origem": "ia", "hosts": ["101"]},
                     {"id": "manual:ffffffffffff", "nome": "beta", "origem": "manual", "hosts": ["102"]},
                     {"id": "ia:aaaaaaaaaaaa", "nome": "Zona", "origem": "ia", "hosts": ["103"]},
                     {"id": "manual:111111111111", "nome": "Gama", "origem": "manual", "hosts": ["104", "999"]},
                     {"id": "manual:000000000000", "nome": "Gama", "origem": "manual", "hosts": ["105"]},
                     {"id": "manual:222222222222", "nome": "Alfa", "origem": "manual", "hosts": ["999"]}]
        mapas = correlacao.estruturar(ler(dados), mapas_guardados=guardados).mapas
        # Zabbix por sysmapid; tag por nome; criado na página por nome (e, no empate, por id); aceito da IA por id.
        self.assertEqual([m["id"] for m in mapas], [
            "zabbix:1", "zabbix:9", "zabbix:10", id_da_tag("Acesso DELTA"), id_da_tag("Anel ALFA"), id_da_tag("Torre ETA"),
            "manual:ffffffffffff", "manual:000000000000", "manual:111111111111", "ia:aaaaaaaaaaaa", "ia:bbbbbbbbbbbb"])
        # Host que saiu do Zabbix sai do mapa guardado, e o mapa que fica sem nenhum não aparece.
        self.assertEqual(next(m["hosts"] for m in mapas if m["id"] == "manual:111111111111"), ["104"])
        self.assertNotIn("manual:222222222222", [m["id"] for m in mapas])

    def test_d04_comunidade_grande_e_cortada_em_mapas_de_ate_60_hosts(self):
        nos = [f"host:{n}" for n in range(1000, 1130)]  # 130 hosts em fila
        vizinhos = {n: set() for n in nos}
        for a, b in zip(nos, nos[1:]):
            vizinhos[a].add(b)
            vizinhos[b].add(a)
        grupos = correlacao._comunidades(vizinhos)
        self.assertEqual(sorted(n for g in grupos for n in g), nos)
        self.assertLessEqual(max(len(g) for g in grupos), correlacao.MAX_MAPA)

    def test_recorte_de_mapa_traz_os_hosts_e_os_vizinhos_diretos(self):
        recorte = correlacao.topologia(self.resultado, "zabbix:1")
        self.assertEqual([n["id"] for n in recorte["nos"]], ["host:103", "host:104", "host:111", "host:112", "host:113"])
        self.assertEqual(len(recorte["ligacoes"]), 4)
        self.assertEqual((recorte["mapa"], recorte["cobertura"]), ("zabbix:1", {"hosts": 5, "com_vizinhanca": 5, "so_gerencia": 0}))
        pelo_segmento = correlacao.topologia(self.resultado, id_da_tag("Anel ALFA"))
        self.assertEqual({n["id"] for n in pelo_segmento["nos"]}, {"host:101", "host:102", "host:114", "segmento:101:sfp-sfpplus1"})
        # Quem só tem gerência não tem mapa (RD-30): abre pela vizinhança, e o mapa automático dele não existe mais.
        so_gerencia = correlacao.vizinhanca(self.resultado, "110")
        self.assertEqual(([n["id"] for n in so_gerencia["nos"]], so_gerencia["cobertura"]["so_gerencia"]), (["host:110", "proxy:2"], 1))
        for sumiu in ("zabbix:404", "auto:101", "auto:proxy:2"):
            self.assertIsNone(correlacao.topologia(self.resultado, sumiu), sumiu)
        self.assertEqual(len(correlacao.topologia(self.resultado)["nos"]), 17)

    def test_vizinhanca_de_1_a_4_saltos(self):
        def ao_redor(hostid, saltos):
            return {n["id"] for n in correlacao.vizinhanca(self.resultado, hostid, saltos)["nos"]}

        self.assertEqual(ao_redor("113", 1), {"host:113", "host:104"})
        self.assertEqual(ao_redor("113", 2), {"host:113", "host:104", "host:103", "host:111"})
        self.assertEqual(ao_redor("113", 3), ao_redor("113", 9))  # no máximo 4 saltos, e a rede acabou no terceiro
        self.assertIn("host:112", ao_redor("113", 3))
        # o segmento não conta salto
        self.assertEqual(ao_redor("101", 1), {"host:101", "host:102", "host:114", "segmento:101:sfp-sfpplus1"})
        # o proxy não dá passagem: senão todo órfão seria vizinho de todo órfão
        dados = amostra()
        do_host(dados, "110")["proxyid"] = "1"  # dois órfãos no mesmo proxy
        self.assertEqual({n["id"] for n in correlacao.vizinhanca(correr(dados), "109", 4)["nos"]}, {"host:109", "proxy:1"})
        self.assertIsNone(correlacao.vizinhanca(self.resultado, "999"))

    def test_vizinhanca_para_no_quarto_salto(self):
        """Contrato: saltos de 1 a 4. Em uma fila de 7 hosts, 4 saltos trazem 5 nós; pedir 9 não traz mais."""
        dados = rede(*(f"10.{n}-RTR-FILA{n}" for n in range(1, 8)))
        for anterior, atual in zip(dados["host.get"], dados["host.get"][1:]):
            atual["tags"] = [{"tag": "nt:uplink", "value": anterior["host"]}]
        resultado = correr(dados)
        tamanhos = [len(correlacao.vizinhanca(resultado, "1", saltos)["nos"]) for saltos in (0, 1, 2, 3, 4, 5, 9)]
        self.assertEqual(tamanhos, [2, 2, 3, 4, 5, 5, 5])

    def test_recorte_nao_traz_ligacao_com_ponta_fora_dos_nos(self):
        """Para o mapa da 003, ligação com ponta fora de `nos` seria aresta sem nó."""
        recorte = correlacao.vizinhanca(self.resultado, "113", 1)
        self.assertEqual(recorte["mapa"], "vizinhanca:113")
        self.assertEqual([l["id"] for l in recorte["ligacoes"]], ["lig:ca6ca71d72ed"])  # as outras do 104 ficam de fora
        recortes = [correlacao.topologia(self.resultado, m["id"]) for m in self.resultado.mapas]
        recortes += [correlacao.vizinhanca(self.resultado, h["hostid"], saltos) for h in amostra()["host.get"] for saltos in (1, 2, 3, 4)]
        for recorte in recortes:
            nos = {n["id"] for n in recorte["nos"]}
            self.assertFalse([l["id"] for l in recorte["ligacoes"] if not {l["a"], l["b"]} <= nos], recorte["mapa"])

    def test_ligacao_pelo_id(self):
        self.assertEqual(correlacao.ligacao(self.resultado, "lig:0623b814416b")["transporte"], ["radio"])
        self.assertIsNone(correlacao.ligacao(self.resultado, "lig:000000000000"))


class Laco(unittest.TestCase):
    def setUp(self):
        self.dados, self.relogio, self.con = amostra(), [0.0], banco.abrir()
        self.coletor = zabbix.Coletor(Dados(self.dados), CFG, relogio=lambda: self.relogio[0],
                                      ciclo=servidor.Ciclo(self.con))

    def test_t013_estrutura_refaz_ligacoes_e_estado_so_recalcula_estados(self):
        with self.assertLogs("agente"):
            self.assertTrue(self.coletor.passo())
        primeiro = self.coletor.resultado
        self.assertEqual(resumidas(primeiro), ESPERADAS)

        do_item(self.dados, "113", "icmpping")["lastvalue"] = "0"
        self.dados["item.get"].append(porta("113", "ether9", "LINK-SWT-GAMA"))  # só entraria com a estrutura
        self.relogio[0] = 60.0
        with self.assertLogs("agente") as log, mock.patch.object(correlacao, "estruturar", side_effect=AssertionError):
            self.assertTrue(self.coletor.passo())
        self.assertIn("ciclo de estado", log.output[-1])  # T014: a linha diz qual dos dois ritmos rodou
        segundo = self.coletor.resultado
        self.assertIsNot(segundo, primeiro)  # trocado por referência: o anterior fica inteiro
        self.assertEqual((no(primeiro, "host:113")["estado"], no(segundo, "host:113")["estado"]), ("problema", "queda"))
        self.assertEqual([l["id"] for l in segundo.ligacoes], [l["id"] for l in primeiro.ligacoes])
        self.assertEqual(entre(segundo, "104", "113")[0]["epicentro"], True)

        self.relogio[0] = 60.0 + CFG.ciclo_estrutura_s
        with self.assertLogs("agente"):
            self.assertTrue(self.coletor.passo())
        self.assertEqual(len(entre(self.coletor.resultado, "103", "113")), 1)

    def test_t013_falha_na_correlacao_mantem_o_resultado_anterior_e_nao_vaza_no_log(self):
        with self.assertLogs("agente"):
            self.coletor.passo()
        bom, lida = self.coletor.resultado, self.coletor.leitura
        self.relogio[0] = 60.0
        with mock.patch.object(estado, "calcular", side_effect=ValueError("cliente-ficticio-01")), \
                self.assertLogs("agente.zabbix", level="ERROR") as log:
            self.assertFalse(self.coletor.passo())
        self.assertIs(self.coletor.resultado, bom)
        self.assertIs(self.coletor.leitura, lida)  # leitura e resultado andam juntos: a nova também não é publicada
        self.assertIn("ValueError", log.output[0])
        self.assertNotIn("cliente-ficticio-01", log.output[0])

    def test_t013_falha_do_estado_em_ciclo_de_estrutura_nao_mistura_ligacoes_novas_com_leitura_velha(self):
        """Ou o resultado anterior inteiro, ou o novo inteiro: a estrutura só troca depois que o estado saiu."""
        with self.assertLogs("agente"):
            self.coletor.passo()
        guardadas = len(banco.lembrar(self.con, self.dados["agora"]))
        # entra um host novo no Zabbix, e o ciclo de estrutura que o veria falha no cálculo do estado
        self.dados["host.get"] = self.dados["host.get"] + [host("120", "10.20-RB-NOVO", "192.0.2.20")]
        self.dados["item.get"] = self.dados["item.get"] + [
            porta("120", "ether1", "LINK-SWT-DELTA"), item("120", "sinal[2.0.0.0.0.4]", "10.4-SWT-DELTA (Sinal)", "-50")]
        self.relogio[0] = float(CFG.ciclo_estrutura_s)
        with mock.patch.object(estado, "calcular", side_effect=ValueError), self.assertLogs("agente.zabbix", level="ERROR"):
            self.assertFalse(self.coletor.passo())
        self.assertEqual(len(banco.lembrar(self.con, self.dados["agora"])), guardadas)  # nem a memória andou
        self.relogio[0] += 60.0  # ciclo de estado
        with self.assertLogs("agente"):
            self.assertTrue(self.coletor.passo())
        self.assertEqual((len(self.coletor.leitura.hosts), self.coletor.resultado.cobertura["hosts"]), (14, 14))
        self.assertEqual(resumidas(self.coletor.resultado), ESPERADAS)

    def test_rf10_no_laco_a_rejeicao_vale_ja_no_ciclo_seguinte(self):
        """Decisão nova refaz as ligações no próximo ciclo, de estado que seja, sem reler a estrutura no Zabbix."""
        with self.assertLogs("agente"):
            self.coletor.passo()
        banco.decidir(self.con, correlacao.ligacao(self.coletor.resultado, "lig:ca6ca71d72ed"), "rejeitada", "7", 1800000000)
        self.relogio[0] = 60.0
        with self.assertLogs("agente") as log, mock.patch.object(zabbix, "ler_estrutura", side_effect=AssertionError):
            self.assertTrue(self.coletor.passo())
        self.assertIn("ciclo de estrutura", log.output[-1])
        self.assertIsNone(correlacao.ligacao(self.coletor.resultado, "lig:ca6ca71d72ed"))
        self.assertFalse(correlacao.ligacao(self.coletor.resultado, "lig:0f26af6fa189")["conflito"])  # a rival ficou sozinha
        self.relogio[0] = 120.0  # sem decisão nova, o ciclo de estado volta a só recalcular estados
        with self.assertLogs("agente"), mock.patch.object(correlacao, "estruturar", side_effect=AssertionError):
            self.assertTrue(self.coletor.passo())

    def test_t014_uma_linha_por_ciclo_so_com_contagens(self):
        with self.assertLogs("agente.servidor") as log:
            self.coletor.passo()
        (linha,) = log.output
        for trecho in ("ciclo de estrutura", "14 hosts", "12 com vizinhança", "2 só gerência",
                       "descricao=3 gerencia=2 lldp=3 mapa=2 par_ptp=1 radio=1", "2 conflitos"):
            self.assertIn(trecho, linha)
        for h in self.dados["host.get"]:
            self.assertNotIn(h["host"], linha)

    def test_t015_relatorio_sem_nomes(self):
        saida = io.StringIO()
        with mock.patch.dict("os.environ", {"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": "t" * 24}, clear=True), \
                contextlib.redirect_stdout(saida):
            self.assertEqual(relatorio.main(), 0)
        texto = saida.getvalue()
        for trecho in ("hosts: 14", "com vizinhança: 12 (85.7%)", "só gerência: 2", "ligações: 11",
                       "descricao 3, gerencia 2, lldp 3, mapa 2, par_ptp 1, radio 1", "conflitos: 2", "epicentros: 1",
                       "segmentos: 1"):
            self.assertIn(trecho, texto)
        for h in self.dados["host.get"]:
            self.assertNotIn(h["host"], texto)


if __name__ == "__main__":
    unittest.main()
