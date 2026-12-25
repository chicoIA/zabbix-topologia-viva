# SPDX-License-Identifier: AGPL-3.0-or-later
"""Escada de coleta (feature 004): um caso por degrau, a contagem de coletas vazias e a rota `GET /api/v1/coleta`.
Tudo a partir da amostra, com pequenas alterações."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from agente import banco, coleta, config, correlacao, servidor, zabbix
from agente.tests.test_correlacao import do_host, do_item, entre, item, no, porta, rede, walk_rem
from agente.tests.test_gabarito import AMOSTRA, CFG, Dados, amostra, correr, ler

SSH = Path(__file__).parent / "fixtures" / "ssh"
TOKEN = "t" * 24
CHAVE_SSH = "ssh.run[tv.ssh.vizinhos,,{$TV.SSH.PORTA},,{$TV.SSH.OPCOES}]"
CAMPOS = {"host", "nome", "fabricante", "degrau", "motivo", "template"}


def escada(dados: dict | None = None, vazias=None, lembradas=()) -> dict:
    """Amostra → {hostid: linha da escada}."""
    dados = dados or amostra()
    linhas = coleta.resposta(correr(dados, lembradas), ler(dados), vazias)["degraus"]
    return {linha["host"]: linha for linha in linhas}


def mais_uma_coleta(dados: dict, hostid: str, valor: str = "") -> dict:
    """O item LLDP do host é coletado de novo, uma hora depois."""
    walk = do_item(dados, hostid, "tv.lldp.rem.walk")
    walk["lastclock"], walk["lastvalue"] = str(int(walk["lastclock"]) + 3600), valor
    return dados


class Degraus(unittest.TestCase):
    maxDiff = None

    def test_rf01_todo_host_sem_prova_medida_tem_degrau_e_motivo(self):
        """Na amostra: o 101 coleta LLDP e vê o 102 e o 114, e 107 e 108 estão ligados por `sinal[...]`: ficam
        fora da escada, porque a ligação medida vale vista de qualquer ponta."""
        linhas = escada()
        self.assertEqual({hid: linha["degrau"] for hid, linha in linhas.items()}, {
            "103": "aguardar_coleta",  # o item LLDP existe e só tem uma coleta vazia: ainda não é `liberar_mib`
            "104": "aplicar_snmp", "113": "aplicar_snmp",  # SNMP disponível e sem item LLDP
            "105": "tag", "106": "tag", "109": "tag",  # só ping ou web, sem fabricante
            "110": "cego",  # o proxy dele está fora
            "111": "ssh", "112": "ssh",  # fabricante conhecido e SNMP indisponível
        })
        self.assertEqual(list(linhas), sorted(linhas, key=int))
        medidos = {no[5:] for ligacao in correr().ligacoes for no in (ligacao["a"], ligacao["b"])
                   if {p["fonte"] for p in ligacao["provas"]} & {"lldp", "cdp", "ssh", "radio"}}
        self.assertEqual(set(linhas), {h["hostid"] for h in amostra()["host.get"]} - medidos)
        for linha in linhas.values():
            self.assertEqual(set(linha), CAMPOS)
            self.assertTrue(linha["motivo"])
        self.assertEqual(linhas["104"], {
            "host": "104", "nome": "10.4-SWT-DELTA", "fabricante": "datacom", "degrau": "aplicar_snmp",
            "motivo": "O host responde por SNMP e não tem item LLDP.", "template": "TV Vizinhança por SNMP Datacom"})
        self.assertEqual((linhas["112"]["fabricante"], linhas["112"]["template"]),
                         ("mikrotik", "TV Vizinhança por SSH"))
        # Cada fabricante com o seu template: nenhum pedido sai da MIB do equipamento.
        com_snmp = amostra()
        for h in com_snmp["host.get"]:
            for i in h["interfaces"]:
                i.update(type="2", available="1")
        self.assertEqual({(l["fabricante"], l["template"]) for l in escada(com_snmp).values() if l["degrau"] == "aplicar_snmp"}, {
            ("mikrotik", "TV Vizinhança por SNMP MikroTik"), ("datacom", "TV Vizinhança por SNMP Datacom"), ("outro", "TV Vizinhança por SNMP")})
        self.assertEqual((linhas["110"]["template"], linhas["109"]["template"]), (None, None))
        # Quem já tem o template não recebe o degrau que manda vincular: o passo dele é esperar a coleta.
        self.assertEqual(linhas["103"], {
            "host": "103", "nome": "10.3-SWT-GAMA", "fabricante": "huawei", "degrau": "aguardar_coleta",
            "motivo": "O template já está vinculado e o item LLDP ainda não trouxe vizinho: aguarde a segunda "
                      "coleta, ou veja se o item está como não suportado.", "template": None})
        for linha in linhas.values():
            self.assertEqual("já está vinculado" in linha["motivo"], linha["degrau"] == "aguardar_coleta", linha)
        self.assertEqual((linhas["109"]["fabricante"], linhas["103"]["fabricante"]), ("outro", "huawei"))

    def test_rd19_com_as_portas_locais_na_tabela_falta_a_outra_ponta(self):
        """Medido em um Datacom DmOS em 2026-12-24: a tabela local traz as portas com LLDP e a de vizinhos vem vazia. A
        MIB está visível e o LLDP, ligado: mandar liberar a MIB seria o passo errado."""
        duas = {"103": ("1800003570", 2)}
        for local, degrau in (
                ('.1.3.111.2.802.1.1.13.1.3.7.1.3.51412993 = STRING: "gigabit-ethernet-1/1/1"', "outra_ponta"),
                ('.1.0.8802.1.1.2.1.3.7.1.3.27 = STRING: "sfp-sfpplus1"', "outra_ponta"),
                ('.1.0.8802.1.1.2.1.3.3.0 = STRING: "10.3-SWT-GAMA"', "liberar_mib"),  # só o nome do host: nenhuma porta
                ("", "liberar_mib")):
            with self.subTest(local):
                dados = amostra()
                dados["item.get"].append(item("103", "tv.lldp.loc.walk", valor=local))
                linha = escada(dados, duas)["103"]
                self.assertEqual((linha["degrau"], linha["template"]), (degrau, None))
                self.assertEqual("outra ponta" in linha["motivo"], degrau == "outra_ponta")
                # Com a MIB visível já não é "não sei": se a outra ponta mede a ligação, nada falta a este host.
                dados["item.get"].append(item("102", "tv.lldp.rem.walk", valor=walk_rem((4, 1, "10.3-SWT-GAMA", ""))))
                self.assertEqual("103" in escada(dados, duas), degrau == "liberar_mib")

    def test_rd19_liberar_mib_so_com_duas_coletas_vazias_seguidas(self):
        dados = amostra()
        uma = coleta.contar_vazias(ler(dados))
        self.assertEqual(uma, {"103": ("1799999970", 1)})
        self.assertEqual(coleta.contar_vazias(ler(dados), uma), uma)  # a mesma coleta, lida em outro ciclo do agente
        self.assertIn("segunda coleta", escada(dados, uma)["103"]["motivo"])

        duas = coleta.contar_vazias(ler(mais_uma_coleta(dados, "103")), uma)
        linha = escada(dados, duas)["103"]
        self.assertEqual((linha["degrau"], linha["template"]), ("liberar_mib", None))
        for causa in ("LLDP está desligado", "MIB LLDP está fora da visão SNMP"):
            self.assertIn(causa, linha["motivo"])

        # Coleta com texto no meio zera a conta; item não suportado não conta como coleta vazia.
        cheia = '.1.0.8802.1.1.2.1.4.1.1.9.0.5.1 = STRING: "aldeia-ficticia"'
        self.assertEqual(coleta.contar_vazias(ler(mais_uma_coleta(dados, "103", cheia)), duas), {})
        do_item(mais_uma_coleta(dados, "103"), "103", "tv.lldp.rem.walk")["state"] = "1"
        self.assertEqual(coleta.contar_vazias(ler(dados), duas), {})
        # A tabela de vizinhos do MikroTik vem no mesmo item e não é LLDP: sozinha, a coleta do LLDP continua vazia.
        do_item(dados, "103", "tv.lldp.rem.walk").update(state="0", lastvalue='.1.3.6.1.4.1.14988.1.1.11.1.1.6.7 = STRING: "10.2-RB-POP-BETA"')
        self.assertEqual(coleta.contar_vazias(ler(dados), uma)["103"][1], 2)

    def test_rd19_no_zabbix_8_o_walk_vazio_vem_nao_suportado_e_leva_ao_mesmo_degrau(self):
        """Do 7.4 em diante o walk sem resultado deixa o item não suportado, com o último valor bom no lugar e o relógio parado."""
        sem_oid = "No Such Object available on this agent at this OID\nNo Such Instance currently exists at this OID"
        velho = '.1.0.8802.1.1.2.1.4.1.1.9.0.5.1 = STRING: "10.2-RB-POP-BETA"'
        def dia(horas: float, erro: str = sem_oid, vivo: bool = True):
            dados = amostra()
            dados["agora"] += int(horas * 3600)
            do_item(dados, "103", "tv.lldp.rem.walk").update(state="1", error=erro, lastvalue=velho)
            do_host(dados, "103")["interfaces"][0]["available"] = "1" if vivo else "2"
            return dados
        uma = coleta.contar_vazias(ler(dia(0)))
        # Lida de novo antes de passar uma hora é a mesma coleta, mesmo que o relógio vire a hora no meio.
        for horas in (0.25, 0.5, 0.75):
            self.assertEqual(coleta.contar_vazias(ler(dia(horas)), uma), uma)
        duas = coleta.contar_vazias(ler(dia(1)), uma)
        self.assertEqual((uma["103"][1], duas["103"][1], escada(dia(1), duas)["103"]["degrau"]), (1, 2, "liberar_mib"))
        # Equipamento fora do ar: o item continua com o mesmo erro, e não houve coleta nenhuma.
        self.assertEqual(coleta.contar_vazias(ler(dia(50, vivo=False)), uma), uma)
        # Vale a interface do item: a outra, que responde, não diz nada desta.
        duas_interfaces = dia(50, vivo=False)
        do_item(duas_interfaces, "103", "tv.lldp.rem.walk")["interfaceid"] = "1"
        do_host(duas_interfaces, "103")["interfaces"] = [
            {"interfaceid": i, "type": "2", "ip": "192.0.2.3", "available": d, "main": m} for i, d, m in (("1", "2", "1"), ("2", "1", "0"))]
        self.assertEqual(coleta.contar_vazias(ler(duas_interfaces), uma), uma)
        self.assertEqual(entre(correr(dia(1)), "102", "103"), entre(correr(), "102", "103"))  # o valor antigo não é vizinho de hoje
        # Outro erro de SNMP não é walk vazio: não se sabe, e o último valor continua valendo, como no 7.0.
        parcial = dia(1, "only partial data received, cannot retrieve OID: timed out")
        self.assertEqual(coleta.contar_vazias(ler(parcial), uma), {})
        self.assertIn("lldp", {p["fonte"] for l in entre(correr(parcial), "102", "103") for p in l["provas"]})
        # Mas, se veio depois de um walk vazio, o valor antigo já estava desmentido, e continua assim enquanto o relógio dele não andar.
        lido = lambda leitura: next(i["lastvalue"] for i in leitura.itens if i["key_"] == "tv.lldp.rem.walk" and i["hostid"] == "103")
        depois = zabbix.ler_estrutura(Dados(parcial), CFG, ler(dia(0)))
        self.assertEqual((lido(depois), lido(zabbix.ler_estrutura(Dados(parcial), CFG, depois))), ("", ""))
        do_item(parcial, "103", "tv.lldp.rem.walk")["lastclock"] = str(parcial["agora"])
        self.assertEqual(lido(zabbix.ler_estrutura(Dados(parcial), CFG, depois)), velho)

    def test_rd14_no_zabbix_8_antena_fora_do_ar_continua_no_mapa(self):
        """O walk vazio de um equipamento que ninguém lê há dias não prova que a antena é lida: a estação não saiu, não se sabe dela."""
        dados = amostra()
        for i in dados["item.get"]:
            if i["hostid"] in ("107", "108") and i["key_"].startswith("sinal["):
                i.update(lastclock="0", lastvalue="")
        dados["item.get"] += [{**item(hid, "tv.lldp.rem.walk", relogio=0), "state": "1", "error": "No Such Instance currently exists at this OID"}
                              for hid in ("107", "108")]
        radio = lambda: {p["fonte"] for l in entre(correr(dados), "107", "108") for p in l["provas"]}
        self.assertNotIn("radio", radio())  # a antena responde agora, e a estação não está mais nela: saiu
        for hid in ("107", "108"):
            do_host(dados, hid)["interfaces"][0]["available"] = "2"
        self.assertIn("radio", radio())

    def test_rd02_de_um_equipamento_com_varias_visoes_so_a_principal_esta_na_escada(self):
        """As outras visões são o mesmo equipamento medido de outra origem: pedir a coleta delas seria pedir de novo."""
        dados = rede("10.1-SWT-ALFA--VISTA-NORTE", "10.1-SWT-ALFA", "DNS-PUBLICO--VISTA-NORTE", "DNS-PUBLICO--VISTA-SUL",
                     itens=[porta("2", "ether1")])
        for h, ip in zip(dados["host.get"], ("192.0.2.1", "192.0.2.1", "192.0.2.3", "192.0.2.3")):
            h["interfaces"][0].update(ip=ip, available="1" if h["hostid"] == "2" else "0")
        degraus = lambda d: {hid: linha["degrau"] for hid, linha in escada(d).items()}
        self.assertEqual(degraus(dados), {"2": "aplicar_snmp", "3": "tag"})
        # Aparece a que dá para usar: a que já tem o item, antes da de proxy no ar, antes da que responde SNMP.
        dados["proxy.get"].append({"proxyid": "2", "name": "proxy-dois", "state": "1"})
        do_host(dados, "3")["proxyid"] = "2"
        self.assertEqual(degraus(dados), {"2": "aplicar_snmp", "4": "tag"})
        do_host(dados, "4")["proxyid"] = "2"
        self.assertEqual(degraus(dados), {"2": "aplicar_snmp", "3": "cego"})
        dados["item.get"].append(item("1", "tv.lldp.rem.walk"))
        self.assertEqual(degraus(dados), {"1": "aguardar_coleta", "3": "cego"})
        # E a ligação que a coleta dela mede tira o equipamento da escada.
        do_item(dados, "1", "tv.lldp.rem.walk")["lastvalue"] = walk_rem((5, 1, "DNS-PUBLICO--VISTA-SUL", "ether1"))
        self.assertEqual(degraus(dados), {})

    def test_rd19_a_contagem_de_coletas_vazias_fica_no_banco_e_vale_depois_de_reiniciar(self):
        """A escada não depende de há quanto tempo o processo está no ar: a segunda coleta vazia leva o host a
        `liberar_mib` mesmo quando o agente reiniciou entre as duas."""
        dados, con = amostra(), banco.abrir()
        servidor.Ciclo(con)(ler(dados), True)
        self.assertEqual(banco.vazias(con), {"103": ("1799999970", 1)})
        reiniciado = servidor.Ciclo(con)  # outro processo: da contagem só existe o que está no banco
        self.assertEqual(reiniciado.vazias, {"103": ("1799999970", 1)})
        reiniciado(ler(dados), True)  # a mesma coleta, lida de novo, não conta duas vezes
        self.assertEqual(banco.vazias(con), {"103": ("1799999970", 1)})
        resultado = reiniciado(ler(mais_uma_coleta(dados, "103")), True)
        self.assertEqual(banco.vazias(con), {"103": ("1800003570", 2)})
        (linha,) = [d for d in coleta.resposta(resultado, ler(dados), reiniciado.vazias)["degraus"] if d["host"] == "103"]
        self.assertEqual(linha["degrau"], "liberar_mib")
        # O item voltou a trazer vizinho: o host sai da contagem, no processo e no banco.
        reiniciado(ler(mais_uma_coleta(dados, "103", '.1.0.8802.1.1.2.1.4.1.1.9.0.5.1 = STRING: "aldeia-ficticia"')), True)
        self.assertEqual((reiniciado.vazias, banco.vazias(con)), ({}, {}))

    def test_d04_o_template_da_topologia_viva_nao_diz_o_fabricante(self):
        """Vincular em lote o do MikroTik em um Datacom é engano, e a escada tem de continuar dizendo Datacom."""
        dados = amostra()
        do_host(dados, "104")["parentTemplates"].append({"name": coleta._SNMP_DE["mikrotik"]})
        self.assertEqual(escada(dados)["104"]["fabricante"], "datacom")

    def test_ssh_quando_a_tag_diz_que_a_mib_nao_sera_liberada(self):
        dados = amostra()
        for hid in ("103", "109"):
            do_host(dados, hid)["tags"] = [{"tag": "tv:sem-lldp-snmp", "value": ""}]
        linhas = escada(dados, {"103": ("1799999970", 2)})
        self.assertEqual((linhas["103"]["degrau"], linhas["103"]["template"]), ("ssh", "TV Vizinhança por SSH"))
        self.assertIn("tv:sem-lldp-snmp", linhas["103"]["motivo"])
        self.assertEqual(linhas["109"]["degrau"], "tag")  # sem fabricante, a tag não leva a SSH nenhum

        # Vinculado, ainda sem saída: vazio é "não sei" (RD-19), nunca `formato_desconhecido`.
        dados["item.get"] += [item("103", CHAVE_SSH), item("104", CHAVE_SSH)]
        linhas = escada(dados)
        self.assertEqual((linhas["103"]["degrau"], linhas["103"]["template"]), ("aguardar_coleta", None))
        self.assertIn("O template SSH já está vinculado", linhas["103"]["motivo"])
        self.assertEqual(linhas["104"]["degrau"], "aplicar_snmp")

    def test_rf05_rd26_formato_desconhecido_sem_mostrar_a_saida(self):
        dados = amostra()
        saida = (SSH / "datacom-vizinhos.txt").read_text(encoding="utf-8")
        dados["item.get"] += [item("104", CHAVE_SSH, valor=saida), item("101", CHAVE_SSH, valor="% comando inválido")]
        linhas = escada(dados)
        self.assertEqual((linhas["104"]["degrau"], linhas["104"]["template"]), ("formato_desconhecido", None))
        self.assertEqual(linhas["101"]["degrau"], "formato_desconhecido")  # vale mesmo para quem já tem LLDP
        resposta = json.dumps(list(linhas.values()), ensure_ascii=False)
        for texto in ("02:00:00:00:00:C3", "Chassis ID", "comando inválido"):
            self.assertNotIn(texto, resposta)

    def test_coleta_que_funciona_e_nao_mostra_host_pede_tag(self):
        """Um vizinho só, que não é host do Zabbix: não há prova nem segmento, e outro template não resolveria."""
        dados = amostra()
        dados["item.get"].append(item("104", "tv.lldp.rem.walk", valor=(
            '.1.0.8802.1.1.2.1.4.1.1.9.0.5.1 = STRING: "aldeia-ficticia"')))
        linha = escada(dados)["104"]
        self.assertEqual(linha["degrau"], "tag")
        self.assertNotIn("aldeia", linha["motivo"])

    def test_rd19_item_lldp_vazio_duas_vezes_fica_na_escada_mesmo_com_ligacao_de_fora(self):
        """O caso da MIB fora da visão: o Huawei continua mandando LLDP, e o vizinho MikroTik o enxerga. A ligação
        medida pela outra ponta, ou só lembrada (RD-20), não conserta a coleta do próprio host."""
        dados, duas = amostra(), {"103": ("1800003570", 2)}
        dados["item.get"].append(item("102", "tv.lldp.rem.walk", valor=walk_rem((4, 1, "10.3-SWT-GAMA", ""))))
        self.assertEqual([p["de"] for p in entre(correr(dados), "102", "103")[0]["provas"] if p["fonte"] == "lldp"],
                         ["host:102"])
        self.assertNotIn("103", escada(dados, {"103": ("1799999970", 1)}))  # uma coleta vazia só: ainda de fora
        self.assertEqual(escada(dados, duas)["103"]["degrau"], "liberar_mib")
        do_host(dados, "103")["tags"] = [{"tag": "tv:sem-lldp-snmp", "value": ""}]  # a MIB não será liberada
        self.assertEqual(escada(dados, duas)["103"]["degrau"], "ssh")

        # Só a memória: ontem o 101 via os vizinhos, hoje o walk dele vem vazio pela segunda vez.
        lembradas = [p for p in correlacao.estruturar(ler()).memoraveis if p.fonte == "lldp"]
        dados = amostra()
        for chave in ("tv.lldp.rem.walk", "tv.lldp.loc.walk"):  # a visão fechada esconde também as portas locais
            do_item(dados, "101", chave)["lastvalue"] = ""
        self.assertTrue(entre(correr(dados, lembradas), "101", "102"))  # a ligação lembrada continua no mapa
        self.assertNotIn("101", escada(dados, lembradas=lembradas))
        self.assertEqual(escada(dados, {"101": ("1800003570", 2)}, lembradas)["101"]["degrau"], "liberar_mib")

        # Rádio ligado por `sinal[...]` não aparece na escada (requirements, seção 7), nem com o item LLDP vazio.
        dados = amostra()
        dados["item.get"].append(item("107", "tv.lldp.rem.walk"))
        self.assertNotIn("107", escada(dados, {"107": ("1800003570", 2)}))

    def test_rd19_walk_so_com_aviso_do_snmp_ou_valor_vazio_e_coleta_vazia(self):
        """A escada olha a tabela lida, não o texto cru: aviso do SNMP e linhas `= ""` são o mesmo "não sei"."""
        coluna = ".1.0.8802.1.1.2.1.4.1.1."
        for valor in (f"{coluna}9 = No Such Object available on this agent at this OID",
                      f"{coluna}9 = No more variables left in this MIB View (It is past the end of the MIB tree)",
                      f'{coluna}9.0.5.1 = ""\n{coluna}7.0.5.1 = ""'):
            dados = amostra()
            do_item(dados, "103", "tv.lldp.rem.walk")["lastvalue"] = valor
            uma = coleta.contar_vazias(ler(dados))
            self.assertEqual(uma, {"103": ("1799999970", 1)}, valor)
            self.assertEqual(escada(dados, uma)["103"]["degrau"], "aguardar_coleta", valor)
            duas = coleta.contar_vazias(ler(mais_uma_coleta(dados, "103", valor)), uma)
            self.assertEqual(escada(dados, duas)["103"]["degrau"], "liberar_mib", valor)

    def test_degrau_tag_acaba_quando_o_host_declara_o_vizinho(self):
        """Nobreak, câmera e site só saem da lista pela tag: declarado o vizinho, não há o que pedir de novo."""
        dados = amostra()
        do_host(dados, "109")["tags"] = [{"tag": "nt:uplink", "value": "10.1-CRS-POP-ALFA:ether1"}]
        linhas = escada(dados)
        self.assertNotIn("109", linhas)
        self.assertEqual((linhas["105"]["degrau"], linhas["106"]["degrau"]), ("tag", "tag"))
        # Tag que não casa com host nenhum não declara nada; e ser o alvo da tag de outro host também não.
        do_host(dados, "109")["tags"] = [{"tag": "nt:uplink", "value": "host-que-nao-existe:ether1"}]
        do_host(dados, "105")["tags"] = [{"tag": "nt:uplink", "value": "PTP-ZETA-EPSILON"}]
        linhas = escada(dados)
        self.assertEqual(linhas["109"]["degrau"], "tag")
        self.assertNotIn("105", linhas)
        self.assertEqual(linhas["106"]["degrau"], "tag")
        # Em outro degrau a tag não tira o host da escada: a coleta dele ainda pode ser ligada.
        do_host(dados, "104")["tags"] = [{"tag": "nt:uplink", "value": "10.3-SWT-GAMA"}]
        self.assertEqual(escada(dados)["104"]["degrau"], "aplicar_snmp")

    def test_dois_itens_de_vizinhos_no_mesmo_host_vale_o_de_menor_id_em_qualquer_ordem(self):
        """A chave é reconhecida pelo começo, e um item clonado para outro endereço começa igual. A escada lê o
        mesmo item que o funil, venha a leitura na ordem que vier."""
        boa = " 0 interface=ether5 mac-address=02:00:00:00:00:B1 identity=10.14-RB-LAMBDA interface-name=ether3"
        casos = ((boa, "% erro", None, 1), ("% erro", boa, "formato_desconhecido", 0))
        for primeiro, segundo, degrau, ligadas in casos:
            a = item("112", CHAVE_SSH, valor=primeiro)
            b = item("112", "ssh.run[tv.ssh.vizinhos,192.0.2.4,22]", valor=segundo)
            for extras in ([a, b], [b, a]):
                dados = amostra()
                dados["item.get"] += extras
                self.assertEqual(escada(dados).get("112", {}).get("degrau"), degrau)
                self.assertEqual(len(entre(correr(dados), "112", "114")), ligadas)

    def test_cego_e_so_o_host_de_proxy_fora(self):
        """Tabela do roadmap. `icmpping` parado com o proxy no ar deixa o nó `cego` no mapa (RD-22), mas quem
        resolve isso não é o proxy: o host fica no degrau que é o dele."""
        dados = amostra()
        ping = do_item(dados, "104", "icmpping")
        ping["lastclock"] = str(int(ping["lastclock"]) - 3600)
        self.assertEqual(no(correr(dados), "host:104")["estado"], "cego")
        linhas = escada(dados)
        self.assertEqual(linhas["104"]["degrau"], "aplicar_snmp")
        self.assertEqual(linhas["110"]["degrau"], "cego")
        self.assertIn("proxy", linhas["110"]["motivo"])

    def test_radio_airos_depende_do_roteador_da_torre(self):
        """O airOS não publica LLDP por SNMP: vincular o template nele não traz nada. O degrau aponta o roteador, e acaba com
        qualquer ligação, porque no rádio não há o que medir. O resto da Ubiquiti segue a escada normal."""
        def montar(*modelos, itens=(), snmp="1"):
            dados = rede("10.1-RB-ALFA", "10.2-PAINEL-BRAVO", itens=itens)
            do_host(dados, "2")["parentTemplates"] = [{"name": nome} for nome in modelos]
            do_host(dados, "2")["interfaces"][0]["available"] = snmp
            return escada(dados).get("2")
        linha = montar("Modelo Ubiquiti Air")
        self.assertEqual((linha["degrau"], linha["fabricante"], linha["template"]), ("roteador", "ubiquiti", None))
        self.assertEqual(montar("Ubiquiti AirOS by SNMP", snmp="2")["degrau"], "roteador")
        self.assertEqual(montar("Ubiquiti EdgeSwitch")["degrau"], "aplicar_snmp")
        # Com modelo de dois fabricantes vale a ordem da D-04.
        self.assertEqual(montar("Modelo Ubiquiti Air", "MikroTik by SNMP")["degrau"], "aplicar_snmp")
        do_roteador = item("1", "tv.ip.walk", valor=".1.3.6.1.2.1.4.20.1.2.192.0.2.1 = INTEGER: 3\n"
                           ".1.3.6.1.2.1.4.20.1.3.192.0.2.1 = IpAddress: 255.255.255.252")
        da_descricao = item("1", "snmp.net.status.if[ether1]", "Interface ether1 (10.2-PAINEL-BRAVO) (status)", "1")
        for nome, itens in (("rede IP", [do_roteador]), ("descrição da porta", [da_descricao])):
            with self.subTest(nome):
                self.assertIsNone(montar("Modelo Ubiquiti Air", itens=itens))
        # Quem só tem ping também deixa de precisar da tag quando a tabela do roteador diz onde ele está.
        self.assertEqual(montar(snmp="0")["degrau"], "tag")
        self.assertIsNone(montar(snmp="0", itens=[do_roteador]))
        # Também quando ele está em um ponto desenhado: a rede chega ao ponto, e a prova é dele.
        dados = rede("10.1-RB-ALFA", "10.2-NOBREAK-BRAVO", "10.3-NOBREAK-CHARLIE", itens=[
            do_roteador, item("1", "tv.ip.walk", valor=".1.3.6.1.2.1.4.20.1.3.203.0.113.1 = IpAddress: 255.255.255.252")])
        dados["host.get"][2]["interfaces"][0]["ip"] = "198.51.100.3"  # fora da rede do roteador
        for h in "23":
            do_host(dados, h)["interfaces"][0]["available"] = "0"
        dados["map.get"] = [{"sysmapid": "7", "name": "TORRE", "links": [
            {"linkid": h, "selementid1": h, "selementid2": "9", "label": ""} for h in "23"], "selements": [
            *({"selementid": h, "elementtype": "0", "elements": [{"hostid": h}]} for h in "23"), {"selementid": "9", "elementtype": "4", "elements": []}]}]
        self.assertEqual({h: linha["degrau"] for h, linha in escada(dados).items() if h != "1"}, {"3": "tag"})

    def test_d04_fabricante_pelo_nome_do_template(self):
        casos = {"Mikrotik": "mikrotik", "Template Net RouterOS SNMP": "mikrotik", "Huawei VRP by SNMP": "huawei",
                 "Datacom OLT": "datacom", "Ubiquiti AirMAX": "ubiquiti", "ICMP Ping": "outro"}
        for nome, esperado in casos.items():
            self.assertEqual(coleta.fabricante({"parentTemplates": [{"name": nome}]}), esperado, nome)
        self.assertEqual(coleta.fabricante({}), "outro")


class Rota(unittest.TestCase):
    """`GET /api/v1/coleta` de ponta a ponta: leitura, ciclo, contagem de coletas e resposta do contrato."""

    def setUp(self):
        self.dados, self.relogio, self.con = amostra(), [0.0], banco.abrir()
        cfg = config.carregar({"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN, "AGENTE_PORTA": "0"})
        self.coletor = zabbix.Coletor(Dados(self.dados), cfg, relogio=lambda: self.relogio[0],
                                      ciclo=servidor.Ciclo(self.con))
        self.srv = servidor.criar(self.coletor, cfg)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def pedir(self, token=TOKEN):
        pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/v1/coleta")
        if token:
            pedido.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return resposta.status, json.load(resposta)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_exige_token_e_dados(self):
        self.assertEqual(self.pedir(token=None)[0], 401)
        self.assertEqual(self.pedir(), (503, {"erro": "sem_dados", "detalhe": "nenhuma leitura completa ainda"}))

    def test_rf01_rd19_a_segunda_coleta_vazia_leva_a_liberar_mib(self):
        self.coletor.passo()
        codigo, corpo = self.pedir()
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo, coleta.resposta(self.coletor.resultado, self.coletor.leitura,
                                                {"103": ("1799999970", 1)}))
        self.assertEqual(next(d for d in corpo["degraus"] if d["host"] == "103")["degrau"], "aguardar_coleta")

        mais_uma_coleta(self.dados, "103")
        self.relogio[0] = CFG.ciclo_estrutura_s  # a próxima leitura é de estrutura: os itens LLDP são relidos
        self.coletor.passo()
        self.assertEqual(next(d for d in self.pedir()[1]["degraus"] if d["host"] == "103"), {
            "host": "103", "nome": "10.3-SWT-GAMA", "fabricante": "huawei", "degrau": "liberar_mib",
            "motivo": "O item LLDP veio vazio em duas coletas seguidas: o LLDP está desligado no equipamento "
                      "ou a MIB LLDP está fora da visão SNMP.",
            "template": None})

    def test_rd26_saida_de_formato_desconhecido_nao_vai_para_log_nem_banco(self):
        saida = (SSH / "datacom-vizinhos.txt").read_text(encoding="utf-8")
        self.dados["item.get"].append(item("104", CHAVE_SSH, valor=saida))
        with self.assertLogs("agente", level="DEBUG") as log:
            self.coletor.passo()
        corpo = self.pedir()[1]
        self.assertEqual(next(d for d in corpo["degraus"] if d["host"] == "104")["degrau"], "formato_desconhecido")
        guardado = "\n".join((*log.output, *self.con.iterdump(), json.dumps(corpo, ensure_ascii=False)))
        for texto in ("02:00:00:00:00:C3", "Chassis ID", "System Name"):
            self.assertNotIn(texto, guardado)


if __name__ == "__main__":
    unittest.main()
