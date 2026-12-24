# SPDX-License-Identifier: AGPL-3.0-or-later
"""Leitura das saídas SSH fictícias (feature 004, RF-04 a RF-06) e a fonte `ssh` no funil. O contrato das amostras
é `fixtures/ssh/LEIA.md`."""
import json
import unittest
from pathlib import Path

from agente import banco, coleta, correlacao, servidor, zabbix
from agente.coleta import Vizinho, Vlan
from agente.tests.test_correlacao import conflitos, entre, fontes, item, no, porta, rede, walk_loc, walk_rem
from agente.tests.test_gabarito import CFG, ESPERADAS, GABARITO, Dados, amostra, correr, ler, resumidas

SSH = Path(__file__).parent / "fixtures" / "ssh"
VIZINHOS = "ssh.run[tv.ssh.vizinhos,,{$TV.SSH.PORTA},,{$TV.SSH.OPCOES}]"
VLANS = "ssh.run[tv.ssh.vlans,,{$TV.SSH.PORTA},,{$TV.SSH.OPCOES}]"


def saida(arquivo: str) -> str:
    return (SSH / arquivo).read_text(encoding="utf-8")


# O formato medido em 2026-12-23 (`huawei-vizinhos-medido.txt`): o host 1 é o Huawei que respondeu; o vizinho dele
# tem nome de 27 caracteres e sai cortado em 21, e as portas dele saem cortadas em 22.
LOCAL, DELTA, CORTADO = "10.3-SWT-POP-GAMA", "10.4.250-SWT-DELTA-NORTE-01", "10.4.250-SWT-DELTA-NO..."
PORTAS_100G = [f"hundred-gigabit-ethernet-1/1/{n}" for n in (1, 2, 3, 4)]


def huawei(*vizinhos) -> str:
    """Saída no formato medido, com as larguras de coluna dele: (porta local, vizinho, porta remota) por linha."""
    return ("Local Intf       Neighbor Dev             Neighbor Intf             Exptime(s)\n"
            + "".join(f"{local:<16} {nome:<24} {remota:<25} 101\n" for local, nome, remota in vizinhos))


# A amostra medida com mais uma linha: um segundo vizinho, de nome inteiro, na primeira das quatro portas.
COM_OMEGA = (saida("huawei-vizinhos-medido.txt")
             + huawei(("100GE0/0/1", "10.9-RB-POP-OMEGA", "ether1")).split("\n", 1)[1])


def medida(*outros, tabela: str | None = None, itens=()) -> dict:
    """Rede pequena em que o host 1 colheu a tabela por SSH (a amostra medida, se nenhuma for dada); `outros` são
    os nomes dos hosts 2, 3, ..."""
    valor = saida("huawei-vizinhos-medido.txt") if tabela is None else tabela
    return rede(LOCAL, *outros, itens=[item("1", VIZINHOS, valor=valor), *itens])


def so_com_ssh(hostid: str, arquivo: str) -> dict:
    """A amostra com o host sem LLDP e com a tabela de vizinhos colhida por SSH."""
    dados = amostra()
    dados["item.get"] = [i for i in dados["item.get"]
                         if not (i["hostid"] == hostid and i["key_"].startswith("tv.lldp."))]
    dados["item.get"].append(item(hostid, VIZINHOS, "TV SSH: vizinhos", saida(arquivo)))
    return dados


class Leitores(unittest.TestCase):
    maxDiff = None

    def test_rf04_mikrotik_vizinhos(self):
        """Valor com espaço e sem aspas, chave ausente, porta de bridge com dois nomes. A RD-05 fica para quem usa."""
        esperado = [
            Vizinho("sfp-sfpplus1", "bridge/sfp-sfpplus2", "RouterOS", "02:00:00:00:00:A1"),
            Vizinho("sfp-sfpplus1", "bridge1/ether1", "aldeia-ficticia", "02:00:00:00:00:A2"),
            Vizinho("sfp-sfpplus1", "bridge1/sfp1", "10.14-RB-LAMBDA", "02:00:00:00:00:A3"),
            Vizinho("sfp-sfpplus2", "bridge1/sfp-sfpplus1", "9.2-RB-POP-BETA", "02:00:00:00:00:B1"),
            Vizinho("VLAN803-PTP-BETA", "vlan803", "9.2-RB-POP-BETA", "02:00:00:00:00:B1"),
            Vizinho("ether1", None, "NOBREAK SALA 2", "02:00:00:00:00:C1"),
        ]
        texto = saida("mikrotik-vizinhos.txt")
        self.assertEqual(coleta.ler_vizinhos(texto), esperado)
        self.assertEqual(coleta.ler_vizinhos(texto.replace("\n", "\r\n")), esperado)  # como o equipamento manda
        self.assertEqual(coleta.ler_vizinhos(" 0 identity=X interface-name= interface=ether2,bridge1"),
                         [Vizinho("ether2", None, "X", None)])  # ordem livre; chave vazia é nula

    def test_rd27_nome_anunciado_nao_troca_a_porta_local(self):
        """O vizinho escolhe o nome que anuncia. Um nome com ` interface=` dentro não muda a porta em que ele foi
        visto: de chave repetida vale a primeira, que é a do equipamento."""
        linha = " 0 interface=ether2 mac-address=02:00:00:00:00:A9 identity=torre interface=sfp-sfpplus2 age=3s"
        self.assertEqual(coleta.ler_vizinhos(linha), [Vizinho("ether2", None, "torre", "02:00:00:00:00:A9")])
        # Nem com separador de linha que só o Python reconhece (`str.splitlines`): a linha é uma só.
        for separador in ("\u2028", "\x85", "\x1c", "\x0c", "\x0b", "\r"):
            linha = (f" 0 interface=ether1 mac-address=02:00:00:00:00:A9 identity=torre{separador}7 interface=ether5 "
                     "identity=10.3-SWT-GAMA age=3s")
            self.assertEqual([(v.porta, v.mac) for v in coleta.ler_vizinhos(linha)],
                             [("ether1", "02:00:00:00:00:A9")], repr(separador))
            dados = amostra()
            dados["item.get"].append(item("112", VIZINHOS, valor=linha))
            self.assertFalse(entre(correr(dados), "112", "103"), repr(separador))

    def test_rd02_saida_cortada_no_limite_do_zabbix_perde_a_ultima_linha(self):
        """O Zabbix corta o valor em 65.535 caracteres. A última linha pode ter ficado pela metade, e o nome
        cortado (`10.3-SWT-GAMA` de `10.3-SWT-GAMA-RESERVA`) casaria com outro host: fica de fora, como no walk.
        Um caractere abaixo do limite, a saída está inteira e a última linha vale."""
        def com(inicio: str, fim: str, tamanho: int = coleta.LIMITE_TEXT) -> str:
            return inicio + " " * (tamanho - len(inicio) - len(fim) - 1) + "\n" + fim

        inicio = " 0 interface=ether1 mac-address=02:00:00:00:00:A1 identity=aldeia-ficticia\n"
        cortada = " 9 interface=ether5 mac-address=02:00:00:00:00:FF identity=10.3-SWT-GAMA"  # era `…-GAMA-RESERVA`
        self.assertEqual(len(com(inicio, cortada)), coleta.LIMITE_TEXT)
        self.assertEqual([v.porta for v in coleta.ler_vizinhos(com(inicio, cortada))], ["ether1"])
        self.assertEqual([v.porta for v in coleta.ler_vizinhos(com(inicio, cortada, coleta.LIMITE_TEXT - 1))],
                         ["ether1", "ether5"])
        dados = amostra()
        dados["item.get"].append(item("112", VIZINHOS, valor=com(inicio, cortada)))
        self.assertFalse(entre(correr(dados), "112", "103"))
        # O mesmo corte nos outros dois leitores: porta remota do Huawei e porta-mãe de VLAN.
        cabecalho, linha = "Local Intf  Neighbor Dev  Neighbor Intf  Exptime(s)\n", "GE0/0/1  SWT-DELTA  ether1  10"
        self.assertEqual(coleta.ler_vizinhos(com(cabecalho, linha)), [])  # no equipamento era `ether10  108`
        self.assertEqual(len(coleta.ler_vizinhos(com(cabecalho, linha, coleta.LIMITE_TEXT - 1))), 1)
        vlan = " 0 R name=vlan10 vlan-id=10 interface=ether1"  # no equipamento era `ether10`
        self.assertEqual(coleta.ler_vlans(com("", vlan)), [])
        self.assertEqual(coleta.ler_vlans(com("", vlan, coleta.LIMITE_TEXT - 1)), [Vlan(10, "vlan10", "ether1")])

    def test_rf06_mikrotik_vlans(self):
        """O id é o `vlan-id`, nunca o número do nome; comentário com espaços antes do nome; marcas `R`, `X` ou
        nenhuma."""
        esperado = [Vlan(803, "VLAN803-PTP-BETA", "sfp-sfpplus2"), Vlan(710, "vlan710", "sfp-sfpplus2"),
                    Vlan(999, "vlan-teste", "ether1"), Vlan(50, "GERENCIA", "bridge1")]
        texto = saida("mikrotik-vlans.txt")
        self.assertEqual(coleta.ler_vlans(texto), esperado)
        self.assertEqual(coleta.ler_vlans(texto.replace("\n", "\r\n")), esperado)
        self.assertEqual(coleta.ler_vlans(saida("mikrotik-vizinhos.txt")), [])

    def test_rd27_comentario_da_vlan_nao_troca_nome_id_nem_mae(self):
        """Na saída de VLANs o texto livre é o `comment`, que sai antes de `name`, `vlan-id` e `interface`: de
        chave repetida vale a última, que é a do equipamento."""
        fim = "name=vlan710 mtu=1500 vlan-id=710 interface=sfp-sfpplus2 use-service-tag=no"
        for comentario in ("antes era interface=ether1", "ver name=vlan999 depois", "ver vlan-id=10 interface=ether9",
                           "ver vlan-id=\u00b2"):
            self.assertEqual(coleta.ler_vlans(f" 0 R comment={comentario} {fim}"),
                             [Vlan(710, "vlan710", "sfp-sfpplus2")], comentario)

    def test_rd27_vlan_id_estragado_fica_nulo_e_nao_derruba_o_ciclo(self):
        """`str.isdigit` aceita `²` e `int` recusa; `int` também recusa número de 5.000 dígitos. Um valor desses
        em um host não pode parar o mapa de todos."""
        for estragado in ("\u00b2", "9" * 5000, "12345", "dez", ""):
            linha = f" 0 R name=vlan10 vlan-id={estragado} interface=ether1"
            self.assertEqual(coleta.ler_vlans(linha), [Vlan(None, "vlan10", "ether1")], estragado[:10])
            dados = amostra()
            dados["item.get"] += [item("101", VLANS, valor=linha), porta("101", "vlan10")]
            coletor = zabbix.Coletor(Dados(dados), CFG, ciclo=servidor.Ciclo(banco.abrir()))
            with self.assertLogs("agente", level="INFO"):
                self.assertTrue(coletor.passo(), estragado[:10])
            self.assertIsNotNone(coletor.resultado)

    def test_rf04_huawei_vizinhos_pelo_cabecalho(self):
        """A ordem das colunas muda com a linha do produto; nome comprido empurra a coluna seguinte; `GE` e `XGE`
        são abreviações (RD-07)."""
        esperado = [
            Vizinho("100GE0/0/1", "ten-gigabit-ethernet-1/1/1", "SWT-DELTA", None),
            Vizinho("GigabitEthernet0/0/9", "ether1", "RouterOS", None),
            Vizinho("GigabitEthernet0/0/9", "eth0", "aldeia-ficticia", None),
            Vizinho("XGigabitEthernet0/0/2", "bridge1/sfp-sfpplus4", "9.2-RB-POP-BETA", None),
        ]
        texto = saida("huawei-vizinhos.txt")
        self.assertEqual(coleta.ler_vizinhos(texto), esperado)
        self.assertEqual(coleta.ler_vizinhos(texto.replace("\n", "\r\n")), esperado)
        self.assertEqual(coleta.ler_vizinhos(saida("huawei-vizinhos-colunas-trocadas.txt")), [
            Vizinho("100GE1/0/1", "ten-gigabit-ethernet-1/1/1", "SWT-DELTA", None),
            Vizinho("10GE1/0/9", "ether1", "RouterOS", None),
        ])

    def test_rf04_huawei_formato_medido_valor_cortado_sai_marcado(self):
        """Medido em 2026-12-23: a primeira linha é o eco do comando com o prompt, e o valor que não cabe na
        coluna vem cortado, com `...` no fim. O leitor entrega a parte visível e diz que foi cortada; as
        reticências não saem como se fossem do nome."""
        cortado = Vizinho("", "hundred-gigabit-ethern", "10.4.250-SWT-DELTA-NO", None,
                          nome_cortado=True, remota_cortada=True)
        esperado = [cortado._replace(porta=f"100GE0/0/{n}") for n in (1, 2, 3, 4)]
        texto = saida("huawei-vizinhos-medido.txt")
        self.assertEqual(coleta.ler_vizinhos(texto), esperado)
        self.assertEqual(coleta.ler_vizinhos(texto.replace("\n", "\r\n")), esperado)
        self.assertEqual(coleta.ler_vizinhos(texto.split("\n", 1)[1]), esperado)  # sem a linha de eco dá no mesmo
        self.assertEqual(coleta.ler_vizinhos(texto + "<10.3-SWT-POP-GAMA>"), esperado)  # e com o prompt no fim
        # Só um dos dois valores cortado; e a porta local cortada, que não diz de que porta a linha fala.
        self.assertEqual(coleta.ler_vizinhos(huawei(("GE0/0/1", "10.4-SWT-DELTA", "ten-gigabit-ethernet-1..."),
                                                    ("GE0/0/2", CORTADO, "ether1"),
                                                    ("Eth-Trunk1...", "10.4-SWT-DELTA", "ether2"))),
                         [Vizinho("GigabitEthernet0/0/1", "ten-gigabit-ethernet-1", "10.4-SWT-DELTA", None,
                                  nome_cortado=False, remota_cortada=True),
                          Vizinho("GigabitEthernet0/0/2", "ether1", "10.4.250-SWT-DELTA-NO", None,
                                  nome_cortado=True, remota_cortada=False)])

    def test_rf05_formato_que_nenhum_leitor_entende(self):
        """Datacom não tem leitor. Só o cabeçalho do Huawei é formato conhecido, sem vizinho."""
        for texto in (saida("datacom-vizinhos.txt"), "", "Error: Unrecognized command found at '^' position."):
            self.assertIsNone(coleta.ler_vizinhos(texto))
        self.assertEqual(coleta.ler_vizinhos(saida("huawei-vizinhos.txt").splitlines()[0]), [])


class FonteSsh(unittest.TestCase):
    maxDiff = None

    def test_rd14_rd18_ssh_do_mikrotik_vale_como_o_lldp(self):
        """As cinco primeiras linhas da amostra repetem o walk LLDP do host 101: sem o walk e com o SSH, saem as
        ligações do gabarito, com `ssh` no lugar de `lldp`. Porta local, porta remota (RD-05) e identidade."""
        resultado = correr(so_com_ssh("101", "mikrotik-vizinhos.txt"))
        esperadas = {ident: {**ligacao, "fontes": sorted("ssh" if f == "lldp" else f for f in ligacao["fontes"])}
                     for ident, ligacao in ESPERADAS.items()}
        self.assertEqual(resumidas(resultado), esperadas)
        resposta = correlacao.topologia(resultado)
        segmento = next(no for no in resposta["nos"] if no["tipo"] == "segmento")
        self.assertEqual((segmento["id"], segmento["nao_monitorados"]), ("segmento:101:sfp-sfpplus1", 2))
        aninhadas = [(no["id"], p["nome"], v["interface"], v["aninhamento"])
                     for no in resposta["nos"] for p in no["portas"] for v in p["vlans"] if no["id"] == "host:101"]
        self.assertEqual(aninhadas, [("host:101", "sfp-sfpplus2", "VLAN803-PTP-BETA", "medido")])  # RD-11, regra 4
        textos = [p["texto"] for p in entre(resultado, "101", "102")[0]["provas"] if p["fonte"] == "ssh"]
        self.assertEqual(textos, ['VLAN803-PTP-BETA: vizinho SSH "9.2-RB-POP-BETA" na porta vlan803',
                                  'sfp-sfpplus2: vizinho SSH "9.2-RB-POP-BETA" na porta sfp-sfpplus1'])

    def test_rd14_ssh_do_mikrotik_quem_so_aparece_por_cdp_nao_e_vizinho(self):
        """É a mesma tabela que o SNMP traz: CDP e MNDP atravessam ponte. A linha só por CDP diz de quem é o MAC que o LLDP trouxe
        sem nome, e o rádio da outra ponta não vira vizinho. RouterOS sem `discovered-by` vale como LLDP."""
        def linha(n, porta, mac, nome="", visto=""):
            return f" {n} interface={porta} mac-address={mac}" + (f" identity={nome}" if nome else "") + " age=9s" + (f" discovered-by={visto}" if visto else "")
        saida_ = "\n".join((linha(0, "ether5", "02:00:00:A2:00:28", visto="lldp"), linha(1, "vlan805", "02:00:00:A1:00:28", "10.2-PAINEL-BRAVO", "cdp"),
                            linha(2, "ether5", "02:00:00:B1:00:29", "10.3-ST-CHARLIE", "cdp,mndp")))
        def ligados(texto):
            dados = rede("10.1-RB-ALFA", "10.2-PAINEL-BRAVO", "10.3-ST-CHARLIE", itens=[item("1", VIZINHOS, valor=texto)])
            return [(l["a"], l["porta_a"], l["b"]) for l in correr(dados).ligacoes if fontes(l) == ["ssh"]]
        self.assertEqual(ligados(saida_), [("host:1", "ether5", "host:2")])
        self.assertEqual(ligados(linha(0, "ether5", "02:00:00:B1:00:29", "10.3-ST-CHARLIE")), [("host:1", "ether5", "host:3")])

    def test_rd18_rd08_ssh_do_huawei(self):
        dados = amostra()
        dados["item.get"].append(item("103", VIZINHOS, "TV SSH: vizinhos", saida("huawei-vizinhos.txt")))
        resultado = correr(dados)
        (lag,) = entre(resultado, "103", "104")  # a prova do membro é absorvida pelo LAG (RD-08)
        self.assertEqual((lag["porta_a"], lag["porta_b"], fontes(lag)), ("Eth-Trunk1", "lag-1", ["descricao", "ssh"]))
        (nova,) = entre(resultado, "102", "103")
        self.assertEqual((nova["porta_a"], nova["porta_b"], fontes(nova), nova["confianca"]),
                         ("sfp-sfpplus4", "XGigabitEthernet0/0/2", ["ssh"], 90))
        segmento = next(no for no in resultado.nos if no["id"] == "segmento:103:GigabitEthernet0/0/9")
        self.assertEqual(segmento["nao_monitorados"], 2)

    def test_rd02_nome_cortado_casa_com_o_unico_host_que_comeca_pela_parte_visivel(self):
        """Não é casamento aproximado: é o começo exato do nome que o equipamento cortou. O texto da prova mostra
        o que o equipamento mostrou. A porta remota cortada, sem interface conhecida que a complete, fica nula."""
        resultado = correr(medida(DELTA, "10.4.251-SWT-DELTA-SUL-01", tabela=huawei(
            ("100GE0/0/1", CORTADO, "hundred-gigabit-ethern..."))))
        (ligacao,) = entre(resultado, "1", "2")
        self.assertEqual((ligacao["porta_a"], ligacao["porta_b"], fontes(ligacao), ligacao["confianca"]),
                         ("100GE0/0/1", None, ["ssh"], 90))
        self.assertEqual([p["texto"] for p in ligacao["provas"]], [f'100GE0/0/1: vizinho SSH "{CORTADO}"'])
        self.assertFalse(entre(resultado, "1", "3") or resultado.pendentes)
        # Só o leitor SSH marca o corte: anunciado por LLDP, o texto com `...` é um nome inteiro, que não casa pelo
        # começo. O prefixo aqui é outro, para o degrau do prefixo (RD-02) não entrar na conta.
        inteiro = "10.40.250-SWT-DELTA-NO..."
        lldp = rede(LOCAL, DELTA, itens=[item("1", "tv.lldp.rem.walk", valor=walk_rem((5, 1, inteiro, "ether1"))),
                                         item("1", "tv.lldp.loc.walk", valor=walk_loc({5: "100GE0/0/1"}))])
        self.assertFalse(entre(correr(lldp), "1", "2"))

    def test_rd01_rd02_nome_cortado_com_prefixo_antigo_casa_pelo_comeco_do_nucleo(self):
        """O vizinho anuncia o nome com o prefixo numérico antigo (RD-01): nenhum nome começa pela parte visível,
        e vale o único host cujo núcleo começa pelo núcleo dela."""
        resultado = correr(medida("10.40.250-SWT-DELTA-NORTE-01", "10.4.251-SWT-DELTA-SUL-01"))
        self.assertEqual(sorted((l["porta_a"], fontes(l)) for l in entre(resultado, "1", "2")),
                         [(f"100GE0/0/{n}", ["ssh"]) for n in (1, 2, 3, 4)])
        self.assertFalse(entre(resultado, "1", "3") or resultado.pendentes)
        # Corte logo depois do separador: `SWT-DELTA-` não é o começo de `SWT-DELTA2-…`.
        tabela = huawei(("100GE0/0/1", "9.4.250-SWT-DELTA-...", "ether1"))
        self.assertFalse(entre(correr(medida("10.4.250-SWT-DELTA2-TORRE", tabela=tabela)), "1", "2"))
        resultado = correr(medida("10.4.250-SWT-DELTA2-TORRE", DELTA, tabela=tabela))
        self.assertTrue(entre(resultado, "1", "3") and not entre(resultado, "1", "2") and not resultado.pendentes)

    def test_rd02_rd18_nome_cortado_ambiguo_nao_casa_e_vai_para_os_pendentes(self):
        """Dois hosts começam pela parte visível: não casa com nenhum, e o caso fica para o investigador. Na
        porta que ele divide com outro vizinho, conta como vizinho e não como "não monitorado" (RD-18)."""
        resultado = correr(medida(DELTA, "10.4.250-SWT-DELTA-NOROESTE", "10.9-RB-POP-OMEGA", tabela=COM_OMEGA))
        self.assertFalse(entre(resultado, "1", "2") + entre(resultado, "1", "3"))
        self.assertEqual([(c["tipo"], c["host"], c["porta"], c["fonte"], c["texto"], c["candidatos"])
                          for c in resultado.pendentes],
                         [("ambiguo", "1", f"100GE0/0/{n}", "ssh", CORTADO, ("2", "3")) for n in (1, 2, 3, 4)])
        self.assertEqual([n["id"] for n in resultado.nos if n["tipo"] == "segmento"], ["segmento:1:100GE0/0/1"])
        self.assertNotIn("nao_monitorados", no(resultado, "segmento:1:100GE0/0/1"))

    def test_rd02_rd26_nome_cortado_que_nao_e_o_comeco_de_um_host_nao_casa(self):
        """Sem candidato é vizinho não monitorado: só contagem (RD-26). O texto cortado nunca casa como se fosse o
        nome inteiro, e parte visível com menos de 16 caracteres não casa nem sendo o começo de um host só."""
        # `SWT-DELTA-NO` é o núcleo inteiro do host 2, e o nome que o equipamento cortou continua depois disso.
        resultado = correr(medida("10.99-SWT-DELTA-NO", "10.9-RB-POP-OMEGA", tabela=COM_OMEGA))
        self.assertFalse(entre(resultado, "1", "2") or resultado.pendentes)
        self.assertEqual(no(resultado, "segmento:1:100GE0/0/1")["nao_monitorados"], 1)
        self.assertNotIn("SWT-DELTA-NO.", json.dumps(correlacao.topologia(resultado), ensure_ascii=False))
        curto = huawei(("100GE0/0/1", "10.4-SWT-DELTA...", "ether1"))  # 14 caracteres visíveis
        self.assertLess(len("10.4-SWT-DELTA"), coleta.VISIVEL_MIN)
        self.assertFalse(entre(correr(medida("10.4-SWT-DELTA-NORTE", tabela=curto)), "1", "2"))

    def test_rd18_quem_se_ve_cortado_na_propria_porta_nao_e_vizinho(self):
        """O host vê o próprio nome, cortado, na porta em que há um vizinho de verdade: é um cabo, não um trecho."""
        dados = rede("10.3.250-SWT-POP-GAMA-CENTRO", "10.9-RB-POP-OMEGA", itens=[item("1", VIZINHOS, valor=huawei(
            ("100GE0/0/1", "10.3.250-SWT-POP-GAMA...", "100GE0/0/2"), ("100GE0/0/1", "10.9-RB-POP-OMEGA", "ether1")))])
        resultado = correr(dados)
        (cabo,) = entre(resultado, "1", "2")
        self.assertEqual((cabo["porta_a"], cabo["porta_b"]), ("100GE0/0/1", "ether1"))
        self.assertNotIn("segmento", {n["tipo"] for n in resultado.nos})

    def test_rd05_porta_remota_cortada_so_vale_se_uma_unica_interface_do_vizinho_a_completa(self):
        """O texto com `...` nunca vira nome de porta. Com uma única interface conhecida do vizinho começando pela
        parte visível, a porta é ela; com duas, nenhuma, ou parte visível curta, a ligação sai sem porta remota."""
        def remota(visivel: str, *conhecidas) -> str | None:
            dados = medida("10.4-SWT-DELTA", tabela=huawei(("100GE0/0/1", "10.4-SWT-DELTA", visivel + "...")),
                           itens=[porta("2", nome) for nome in conhecidas])
            (ligacao,) = entre(correr(dados), "1", "2")
            return ligacao["porta_b"]

        dez, um = "ten-gigabit-ethernet-1/1/10", "ten-gigabit-ethernet-1/1/1"
        self.assertEqual(remota("ten-gigabit-ethernet-1", dez, "gigabit-ethernet-1/1/5"), dez)
        self.assertIsNone(remota("ten-gigabit-ethernet-1", dez, um))  # duas a completam
        self.assertIsNone(remota("ten-gigabit-ethernet-1"))  # antes saía `ten-gigabit-ethernet-1...`
        self.assertIsNone(remota("ten-gigabit-ethernet-1", "ten-gigabit-ethernet-1"))  # a cortada continua depois
        self.assertIsNone(remota("sfp-sfpplus", "sfp-sfpplus1"))  # 11 caracteres visíveis: não foi a coluna que cortou
        # RD-05 na parte visível: o que vem antes da `/` sai quando o resto é nome de interface.
        self.assertEqual(remota("bridge-interna1/sfp-sf", "sfp-sfpplus12", "ether1"), "sfp-sfpplus12")

    def test_rd15_rd17_rd18_quatro_portas_para_o_mesmo_vizinho_sao_quatro_cabos(self):
        """A amostra medida: o mesmo vizinho em quatro portas de 100GE. Segmento é uma porta com vários vizinhos,
        não um vizinho em várias portas (RD-18); as quatro portas apontam para o mesmo host, e não há conflito
        (RD-17). A porta remota cortada serve às quatro do vizinho: fica nula, e cada porta local é um cabo."""
        resultado = correr(medida(DELTA, itens=[porta("2", nome) for nome in PORTAS_100G]))
        self.assertEqual([(l["porta_a"], l["porta_b"], fontes(l), l["confianca"], l["conflito"])
                          for l in sorted(entre(resultado, "1", "2"), key=lambda l: l["porta_a"])],
                         [(f"100GE0/0/{n}", None, ["ssh"], 90, False) for n in (1, 2, 3, 4)])
        self.assertEqual((conflitos(resultado), [n["id"] for n in resultado.nos if n["tipo"] == "segmento"]), (0, []))
        self.assertNotIn("...", json.dumps(correlacao.topologia(resultado)["nos"], ensure_ascii=False))
        # O Zabbix só conhece uma das portas de 100G do vizinho: ela completaria as quatro linhas, e uma porta não
        # recebe quatro cabos. Nenhuma fica com ela.
        so_uma = correr(medida(DELTA, itens=[porta("2", PORTAS_100G[0])]))
        self.assertEqual(sorted((l["porta_a"], l["porta_b"]) for l in entre(so_uma, "1", "2")),
                         [(f"100GE0/0/{n}", None) for n in (1, 2, 3, 4)])
        # O vizinho vê os mesmos quatro cabos por LLDP, com as duas portas: cada meia prova do SSH entra no cabo
        # da porta local dela (RD-15), e continuam quatro.
        dados = medida(DELTA, itens=[*(porta("2", nome) for nome in PORTAS_100G),
                                     item("2", "tv.lldp.rem.walk", valor=walk_rem(
                                         *((n, 1, LOCAL, f"100GE0/0/{n}") for n in (1, 2, 3, 4)))),
                                     item("2", "tv.lldp.loc.walk", valor=walk_loc(dict(enumerate(PORTAS_100G, 1))))])
        resultado = correr(dados)
        self.assertEqual([(l["porta_a"], l["porta_b"], fontes(l), l["confianca"], l["conflito"])
                          for l in sorted(entre(resultado, "1", "2"), key=lambda l: l["porta_a"])],
                         [(f"100GE0/0/{n}", PORTAS_100G[n - 1], ["lldp", "ssh"], 95, False) for n in (1, 2, 3, 4)])

    def test_rd08_quatro_membros_do_lag_para_o_mesmo_vizinho_sao_uma_ligacao(self):
        """As quatro portas são membros do `Eth-Trunk1` (mesma descrição, RD-08): a prova de cada uma é absorvida
        pelo LAG, e sai uma ligação só."""
        membros = [porta("1", nome, "TRONCO-FICTICIO")
                   for nome in ("Eth-Trunk1", "100GE0/0/1", "100GE0/0/2", "100GE0/0/3", "100GE0/0/4")]
        resultado = correr(medida(DELTA, itens=membros))
        (lag,) = entre(resultado, "1", "2")
        self.assertEqual((lag["porta_a"], lag["porta_b"], fontes(lag), lag["confianca"], lag["conflito"]),
                         ("Eth-Trunk1", None, ["ssh"], 90, False))
        self.assertNotIn("segmento", {n["tipo"] for n in resultado.nos})

    def test_rd26_rd27_o_que_nao_casa_com_host_so_vira_contagem(self):
        """`aldeia-ficticia` e `NOBREAK SALA 2` não vão para resposta, pendentes, log nem banco."""
        con = banco.abrir()
        coletor = zabbix.Coletor(Dados(so_com_ssh("101", "mikrotik-vizinhos.txt")), CFG, ciclo=servidor.Ciclo(con))
        with self.assertLogs("agente", level="DEBUG") as log:
            self.assertTrue(coletor.passo())
        textos = {
            "resposta": json.dumps(correlacao.topologia(coletor.resultado), ensure_ascii=False),
            "pendentes": json.dumps(coletor.resultado.pendentes, ensure_ascii=False),
            "escada": json.dumps(coleta.resposta(coletor.resultado, coletor.leitura), ensure_ascii=False),
            "log": "\n".join(log.output),
            "banco": "\n".join(con.iterdump()),
        }
        self.assertIn('"ssh"', textos["banco"])  # a prova fica na memória (RD-20); o resto da saída, não
        for proibido in (*GABARITO["nao_vaza"], "NOBREAK SALA 2", "Placa de rede ficticia", "02:00:00:00:00:A2"):
            for onde, texto in textos.items():
                self.assertNotIn(proibido, texto, f"{proibido} apareceu em {onde}")

    def test_rd26_rd18_porta_local_de_nome_livre_fica_sem_nome_e_ainda_e_segmento(self):
        """No MikroTik o nome da interface é livre. Porta que o Zabbix não conhece e que não tem forma de porta não
        vai para a resposta, nem para o banco. Com um vizinho, a ligação sai sem porta; com vários, a porta é um
        segmento como outra qualquer (RD-18), chamado por um resumo do nome."""
        linha = " {} interface=cliente-ficticio-01 mac-address=02:00:00:00:00:B{} identity={} interface-name=ether3\n"
        nomes = ("10.14-RB-LAMBDA", "10.13-SWT-IOTA", "aldeia-ficticia")
        dados = amostra()
        dados["item.get"].append(item("112", VIZINHOS, valor=linha.format(0, 0, nomes[0])))
        (ligacao,) = entre(correr(dados), "112", "114")
        self.assertEqual((ligacao["a"], ligacao["porta_a"], ligacao["porta_b"], fontes(ligacao)),
                         ("host:112", None, "ether3", ["ssh"]))

        dados = amostra()
        dados["item.get"].append(item("112", VIZINHOS, valor="".join(linha.format(n, n, nome)
                                                                     for n, nome in enumerate(nomes))))
        con = banco.abrir()
        coletor = zabbix.Coletor(Dados(dados), CFG, ciclo=servidor.Ciclo(con))
        with self.assertLogs("agente", level="DEBUG") as log:
            self.assertTrue(coletor.passo())
        resultado = coletor.resultado
        (segmento,) = [no for no in resultado.nos if no["id"].startswith("segmento:112:")]
        self.assertRegex(segmento["id"], r"^segmento:112:ssh-[0-9a-f]{8}$")
        self.assertEqual(segmento["nao_monitorados"], 1)
        self.assertFalse(entre(resultado, "112", "113") + entre(resultado, "112", "114"))  # nenhum cabo direto
        vizinhos = {ligacao["a"] if ligacao["b"] == segmento["id"] else ligacao["b"]: ligacao["veredito"]
                    for ligacao in resultado.ligacoes if segmento["id"] in (ligacao["a"], ligacao["b"])}
        self.assertEqual(vizinhos, {"host:112": "confirmada", "host:113": "confirmada", "host:114": "confirmada"})
        guardado = "\n".join((json.dumps(correlacao.topologia(resultado), ensure_ascii=False), *log.output,
                              *con.iterdump()))
        self.assertNotIn("cliente-ficticio-01", guardado)

    def test_rd18_interface_vlan_de_nome_livre_nao_vira_segmento(self):
        """Um vizinho só na VLAN é ligação virtual com ele. Vários estão só na mesma rede: nem segmento, nem uma ligação para cada.
        A do 114 une dois pedaços do mapa; o 113 já está no pedaço dele."""
        linha = " {} interface=vlan-clientes-ficticios mac-address=02:00:00:00:00:B{} identity={}\n"
        um = linha.format(0, 0, "10.14-RB-LAMBDA")
        for saida, fonte in ((um, "ssh"), (um + linha.format(1, 1, "10.13-SWT-IOTA"), "rede")):
            dados = amostra()
            dados["item.get"].append(item("112", VIZINHOS, valor=saida))
            resultado = correr(dados)
            self.assertFalse([no for no in resultado.nos if no["id"].startswith("segmento:112:")])
            self.assertEqual([[(l["camada"], *(p["fonte"] for p in l["provas"])) for l in entre(resultado, "112", x)] for x in ("114", "113")],
                             [[("virtual", fonte)], []])

    def test_rd20_porta_de_nome_livre_que_anuncia_outro_vizinho_descarta_a_lembranca(self):
        """A memória reconhece a porta de nome livre pelo mesmo resumo: ontem ela anunciava um host, hoje anuncia
        só um vizinho que não é host, e a lembrança cai, como cairia em uma porta `ether5`."""
        def com(nome: str) -> dict:
            dados = amostra()
            dados["item.get"].append(item("112", VIZINHOS, valor=(
                f" 0 interface=uplink-torre-ficticia mac-address=02:00:00:00:00:B1 identity={nome}")))
            return dados

        ontem = [p for p in correlacao.estruturar(ler(com("10.14-RB-LAMBDA"))).memoraveis if p.fonte == "ssh"]
        self.assertEqual(len(ontem), 1)
        self.assertNotIn("uplink-torre-ficticia", repr(ontem))
        hoje = correlacao.estruturar(ler(com("aldeia-ficticia")), ontem)
        self.assertEqual(hoje.esquecer, (ontem[0].chave,))
        self.assertFalse(entre(correr(com("aldeia-ficticia"), ontem), "112", "114"))
        # Sem anúncio nenhum na porta (o equipamento caiu), a lembrança continua valendo.
        self.assertTrue(entre(correr(amostra(), ontem), "112", "114"))

    def test_rd07_rd15_porta_abreviada_que_o_zabbix_conhece_fica_como_veio(self):
        """`GE1/0/1` também é nome de interface (RD-07). Se o Zabbix conhece a porta pelo nome curto, a prova do
        SSH fala da mesma porta que a descrição, e as duas se juntam em uma ligação só (RD-15)."""
        dados = amostra()
        dados["item.get"] += [porta("103", "GE1/0/1", "PTP-RB-POP-BETA"), item("103", VIZINHOS, valor=(
            "Local Intf  Neighbor Dev  Neighbor Intf  Exptime(s)\nGE1/0/1  9.2-RB-POP-BETA  sfp-sfpplus4  101\n"))]
        resultado = correr(dados)
        (ligacao,) = entre(resultado, "102", "103")
        self.assertEqual((ligacao["porta_a"], ligacao["porta_b"], fontes(ligacao), ligacao["confianca"]),
                         ("sfp-sfpplus4", "GE1/0/1", ["descricao", "ssh"], 95))
        no = next(no for no in resultado.nos if no["id"] == "host:103")
        self.assertNotIn("GigabitEthernet1/0/1", [p["nome"] for p in no["portas"]])

    def test_rd20_prova_ssh_e_lembrada(self):
        leitura = ler(so_com_ssh("101", "mikrotik-vizinhos.txt"))
        lembradas = [p for p in correlacao.estruturar(leitura).memoraveis if p.fonte == "ssh"]
        self.assertEqual({p.local for p in lembradas}, {"sfp-sfpplus1", "sfp-sfpplus2", "VLAN803-PTP-BETA"})
        sem_coleta = amostra()
        sem_coleta["item.get"] = [i for i in sem_coleta["item.get"] if not i["key_"].startswith("tv.lldp.")]
        self.assertFalse(entre(correr(sem_coleta), "101", "114"))
        (ligacao,) = entre(correr(sem_coleta, lembradas), "101", "102")
        self.assertEqual((ligacao["porta_a"], fontes(ligacao), ligacao["confianca"]),
                         ("sfp-sfpplus2", ["descricao", "ssh"], 95))

    def test_rd11_regra_1_porta_mae_pela_coleta_ssh(self):
        """A coleta SSH vem antes das outras regras: aqui ela contraria a regra 4 (o mesmo vizinho LLDP na porta
        e na VLAN), que daria `sfp-sfpplus2`. VLAN que o Zabbix não conhece como interface é ignorada."""
        dados = amostra()
        vlans = saida("mikrotik-vlans.txt").replace("vlan-id=803 interface=sfp-sfpplus2",
                                                    "vlan-id=803 interface=sfp-sfpplus1")
        dados["item.get"] += [item("101", VLANS, "TV SSH: VLANs", vlans), porta("101", "vlan710")]
        no = next(no for no in correr(dados).nos if no["id"] == "host:101")
        aninhadas = {v["interface"]: (p["nome"], v["id"], v["aninhamento"]) for p in no["portas"] for v in p["vlans"]}
        self.assertEqual(aninhadas, {"VLAN803-PTP-BETA": ("sfp-sfpplus1", 803, "medido"),
                                     "vlan710": ("sfp-sfpplus2", 710, "medido")})

    def test_rd11_rd13_mae_que_e_bridge_ou_outra_vlan_nao_vale_pela_regra_1(self):
        """VLAN criada sobre a bridge: a saída não diz por qual porta ela sai. Aninhada na bridge, a prova da VLAN
        viraria segunda ligação entre os mesmos hosts (RD-13). Valem as regras seguintes, e o resultado é o do
        gabarito, pela regra 4."""
        dados = amostra()
        vlans = saida("mikrotik-vlans.txt").replace("vlan-id=803 interface=sfp-sfpplus2",
                                                    "vlan-id=803 interface=bridge1")
        dados["item.get"] += [item("101", VLANS, "TV SSH: VLANs", vlans), porta("101", "bridge1")]
        resultado = correr(dados)
        self.assertEqual(resumidas(resultado), ESPERADAS)
        aninhadas = [{"no": no["id"], "porta": p["nome"], "vlan": v["id"], "interface": v["interface"],
                      "aninhamento": v["aninhamento"]} for no in resultado.nos for p in no["portas"] for v in p["vlans"]
                     if p["nome"] != "sem porta"]
        self.assertEqual(aninhadas, GABARITO["aninhamento"])

        # Mãe que é outra VLAN: `vlan10` não vira porta com a `vlan20` dentro.
        dados = rede("10.1-RTR-ALFA", itens=[
            porta("1", "ether1"), porta("1", "vlan10"), porta("1", "vlan20"),
            item("1", VLANS, valor=" 0 R name=vlan10 vlan-id=10 interface=ether1\n"
                                   " 1 R name=vlan20 vlan-id=20 interface=vlan10\n")])
        (no,) = [no for no in correr(dados).nos if no["id"] == "host:1"]
        self.assertEqual({p["nome"]: [v["interface"] for v in p["vlans"]] for p in no["portas"]},
                         {"ether1": ["vlan10"], "sem porta": ["vlan20"]})

    def test_rd26_porta_mae_de_nome_livre_nao_entra(self):
        dados = amostra()
        dados["item.get"] = [i for i in dados["item.get"] if not i["key_"].startswith("tv.lldp.")]
        dados["item.get"].append(item("101", VLANS, valor=" 0 R name=VLAN803-PTP-BETA vlan-id=803 "
                                                          "interface=cliente-ficticio-01"))
        resultado = correr(dados)
        self.assertNotIn("cliente-ficticio-01", json.dumps(correlacao.topologia(resultado), ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
