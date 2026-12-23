# SPDX-License-Identifier: AGPL-3.0-or-later
"""Leitura das saídas SSH fictícias (feature 004, RF-04 a RF-06) e a fonte `ssh` no funil. O contrato das amostras
é `fixtures/ssh/LEIA.md`."""
import json
import unittest
from pathlib import Path

from agente import banco, coleta, correlacao, servidor, zabbix
from agente.coleta import Vizinho, Vlan
from agente.tests.test_correlacao import entre, fontes, item, porta, rede
from agente.tests.test_gabarito import CFG, ESPERADAS, GABARITO, Dados, amostra, correr, ler, resumidas

SSH = Path(__file__).parent / "fixtures" / "ssh"
VIZINHOS = "ssh.run[tv.ssh.vizinhos,,{$TV.SSH.PORTA},,{$TV.SSH.OPCOES}]"
VLANS = "ssh.run[tv.ssh.vlans,,{$TV.SSH.PORTA},,{$TV.SSH.OPCOES}]"


def saida(arquivo: str) -> str:
    return (SSH / arquivo).read_text(encoding="utf-8")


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
        """A VLAN vê o que passa pela porta-mãe: vários vizinhos nela são provas da VLAN, não um trecho."""
        linha = " {} interface=vlan-clientes-ficticios mac-address=02:00:00:00:00:B{} identity={}\n"
        dados = amostra()
        dados["item.get"].append(item("112", VIZINHOS, valor=linha.format(0, 0, "10.14-RB-LAMBDA")
                                      + linha.format(1, 1, "10.13-SWT-IOTA")))
        resultado = correr(dados)
        self.assertFalse([no for no in resultado.nos if no["id"].startswith("segmento:112:")])
        self.assertTrue(entre(resultado, "112", "113") and entre(resultado, "112", "114"))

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
