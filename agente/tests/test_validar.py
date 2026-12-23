# SPDX-License-Identifier: AGPL-3.0-or-later
"""O comparador contra uma referência externa (`agente.validar`): as contagens de cada desfecho, o casamento de
nome por RD-02 e nenhum nome na saída (RD-26)."""
import contextlib
import copy
import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agente import correlacao, validar
from agente.tests.test_gabarito import AMOSTRA, FIXTURES, GABARITO, amostra, correr
from agente.tests.test_servidor import TOKEN, ComServidor

ARQUIVO = str(FIXTURES / "referencia-amostra.json")
REFERENCIA = json.loads(Path(ARQUIVO).read_text(encoding="utf-8"))
AMBIENTE = {"ZABBIX_AMOSTRA": AMOSTRA, "AGENTE_TOKEN": TOKEN}
ACHADAS = {"pares": 7, "achadas": 7, "ausentes": 0, "com_host_desconhecido": 0, "com_portas_na_referencia": 2,
           "portas_certas": 2, "hosts_desconhecidos": 0}


def rodar(*argumentos, ambiente=AMBIENTE) -> tuple[int, str, str]:
    saida, erro = io.StringIO(), io.StringIO()
    with mock.patch.dict("os.environ", ambiente, clear=True), contextlib.redirect_stdout(saida), \
            contextlib.redirect_stderr(erro):
        codigo = validar.main(list(argumentos))
    return codigo, saida.getvalue(), erro.getvalue()


def desfechos(contagens: dict) -> dict:
    return {chave: contagens["referencia"][chave] for chave in ACHADAS}


def folhas(valor):
    if isinstance(valor, dict):
        for parte in valor.values():
            yield from folhas(parte)
    else:
        yield valor


class Comparar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.topologia = correlacao.topologia(correr())

    def comparar(self, mudar=lambda linhas: None):
        referencia = copy.deepcopy(REFERENCIA)
        mudar(referencia["ligacoes"])
        return validar.comparar(referencia, self.topologia, 0)

    def test_tudo_achado(self):
        """A referência da fixture são as ligações entre hosts do gabarito: o agente acha todas, e nada sobra."""
        contagens, detalhes = self.comparar()
        do_gabarito = [l for l in GABARITO["ligacoes"] if l["b"].startswith("host:") and l["fontes"] != ["gerencia"]]
        self.assertEqual(len(do_gabarito), 7)
        self.assertEqual(contagens["referencia"], {
            "ligacoes": 8, "no_mesmo_host": 0, **ACHADAS,
            "por_veredito": {"confirmada": 3, "presumida": 1, "provavel": 3},
            "por_fonte": {"descricao": 3, "lldp": 1, "mapa": 2, "par_ptp": 1, "radio": 1}, "conflitos": 2})
        # O par 101-102 está nas duas origens; porta só de um lado não entra na conta de portas.
        self.assertEqual({o: (b["pares"], b["achadas"], b["com_portas_na_referencia"], b["portas_certas"])
                          for o, b in contagens["por_origem"].items()}, {"enlace": (4, 4, 0, 0), "rota": (4, 4, 2, 2)})
        self.assertEqual(contagens["cobertura"], GABARITO["cobertura"])
        self.assertEqual(contagens["agente"]["pares"], 7)
        self.assertEqual(contagens["agente"]["conflitos"], 2)
        self.assertEqual(contagens["agente"]["ligacoes_com_segmento"], 2)  # RD-18: segmento fica fora da comparação
        self.assertEqual(contagens["agente"]["pendentes"], 0)
        self.assertEqual(contagens["fora_da_referencia"],
                         {"pares": 0, "por_veredito": {}, "por_fonte": {}, "conflitos": 0})
        self.assertEqual([len(v) for k, v in detalhes.items() if k != "_leia"], [0, 0, 0, 0, 0])

    def test_ligacao_ausente(self):
        contagens, detalhes = self.comparar(lambda linhas: linhas.append({"a": "101", "b": "103", "origem": "rota"}))
        self.assertEqual(desfechos(contagens), {**ACHADAS, "pares": 8, "ausentes": 1})
        self.assertEqual(contagens["por_origem"]["rota"]["ausentes"], 1)
        self.assertEqual([d["par"] for d in detalhes["ausentes"]], [["10.1-CRS-POP-ALFA", "10.3-SWT-GAMA"]])

    def test_ligacao_a_mais(self):
        """O rádio 107-108 some da referência: o agente continua achando, e ele vira ligação fora da referência."""
        contagens, detalhes = self.comparar(lambda linhas: linhas.pop(6))
        self.assertEqual((contagens["referencia"]["pares"], contagens["referencia"]["achadas"]), (6, 6))
        self.assertEqual(contagens["fora_da_referencia"],
                         {"pares": 1, "por_veredito": {"confirmada": 1}, "por_fonte": {"radio": 1}, "conflitos": 0})
        self.assertEqual([d["par"] for d in detalhes["fora_da_referencia"]], [["10.7-AP-ETA", "10.8-CLI-ETA"]])

    def test_porta_errada(self):
        """A ligação continua achada; só deixa de contar como porta certa. Porta é texto exato."""
        contagens, detalhes = self.comparar(lambda linhas: linhas[0].update(porta_b="sfp-sfpplus9"))
        self.assertEqual(desfechos(contagens), {**ACHADAS, "portas_certas": 1})
        (diferente,) = detalhes["portas_diferentes"]
        self.assertEqual(diferente["referencia"], [
            {"10.1-CRS-POP-ALFA": "sfp-sfpplus2", "10.2-RB-POP-BETA": "sfp-sfpplus9"},
            {"10.2-RB-POP-BETA": None, "10.1-CRS-POP-ALFA": None}])
        self.assertEqual(diferente["agente"][0]["porta_b"], "sfp-sfpplus1")

    def test_host_desconhecido(self):
        """Ligação com host que o agente não tem não é ausente: é falta de monitoramento, contada à parte.
        Origem ausente conta como `outra`."""
        def mudar(linhas):
            linhas += [{"a": "101", "b": "SWT-INEXISTENTE"}, {"a": 999, "b": "SWT-INEXISTENTE", "origem": None}]
        contagens, detalhes = self.comparar(mudar)
        self.assertEqual(desfechos(contagens), {
            **ACHADAS, "pares": 9, "com_host_desconhecido": 2, "hosts_desconhecidos": 2})
        self.assertEqual(contagens["por_origem"]["outra"]["com_host_desconhecido"], 2)
        self.assertEqual(detalhes["hosts_desconhecidos"], ["999", "SWT-INEXISTENTE"])

    def test_rd02_nome_em_vez_de_hostid(self):
        """Nome exato, núcleo (RD-01), IP e sufixo em limite de `-` casam como no agente. As duas pontas no mesmo
        host não são ligação."""
        nomes = {"101": "POP-ALFA", "102": "192.0.2.2", "103": "10.3-SWT-GAMA", "104": "swt delta",
                 "105": "PTP-EPSILON-ZETA", "106": "PTP-ZETA-EPSILON", "111": "SWT-TETA", "112": "RB-KAPA",
                 "113": "10.13-SWT-IOTA"}

        def mudar(linhas):
            for linha in linhas:
                linha.update(a=nomes.get(linha["a"], linha["a"]), b=nomes.get(linha["b"], linha["b"]))
            linhas.append({"a": "101", "b": "CRS-POP-ALFA", "origem": "rota"})
        contagens, _ = self.comparar(mudar)
        self.assertEqual(desfechos(contagens), ACHADAS)
        self.assertEqual((contagens["referencia"]["ligacoes"], contagens["referencia"]["no_mesmo_host"]), (9, 1))

    def test_rd02_nome_ambiguo_ou_parecido_nao_casa(self):
        nos = [{"id": f"host:{n}", "tipo": "host", "nome": nome, "portas": []}
               for n, nome in enumerate(("10.1-RB-POP-ALFA", "10.2-SWT-POP-ALFA", "10.3-SWT-GAMA"), 1)]
        referencia = {"ligacoes": [{"a": "POP-ALFA", "b": "3"}, {"a": "SWT-GAM", "b": "1"},
                                   {"a": "SWT-GAMA", "b": "2"}]}
        contagens, _ = validar.comparar(referencia, {"cobertura": {}, "nos": nos, "ligacoes": []})
        self.assertEqual((contagens["referencia"]["hosts_desconhecidos"], contagens["referencia"]["ausentes"]), (2, 1))
        # com o prefixo numérico do host, o nome com outra palavra casa (RD-02, degrau do prefixo)
        contagens, _ = validar.comparar({"ligacoes": [{"a": "10.3-RB-GAMA", "b": "1"}]},
                                        {"cobertura": {}, "nos": nos, "ligacoes": []})
        self.assertEqual(contagens["referencia"]["hosts_desconhecidos"], 0)

    def test_referencia_fora_do_formato(self):
        """O erro diz o número da linha, nunca o texto dela (RD-26)."""
        for referencia in ([], {"ligacoes": {}}, {"ligacoes": [{"a": "cliente-ficticio-01", "b": " "}]}):
            with self.assertRaises(validar.ErroValidacao) as erro:
                validar.comparar(referencia, self.topologia)
            self.assertNotIn("cliente", str(erro.exception))


class Comando(ComServidor):
    def test_rd26_saida_sem_nenhum_nome(self):
        """Só contagens: toda folha é número, e nem host, IP, porta, host desconhecido ou origem com cara de
        descrição aparecem. O erro de formato também não repete a linha."""
        referencia = copy.deepcopy(REFERENCIA)
        referencia["ligacoes"] += [{"a": "101", "b": "103", "origem": "enlace (cliente-ficticio-01)"},
                                   {"a": "101", "b": "aldeia-ficticia", "origem": "rota"}]
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "referencia.json"
            arquivo.write_text(json.dumps(referencia), encoding="utf-8")
            codigo, saida, erro = rodar(str(arquivo))
        self.assertEqual((codigo, erro), (0, ""))
        contagens = json.loads(saida)
        self.assertEqual(sorted(contagens["por_origem"]), ["enlace", "outra", "rota"])
        self.assertEqual({type(folha) for folha in folhas(contagens)}, {int})
        proibidos = {*GABARITO["nao_vaza"], *(porta for linha in REFERENCIA["ligacoes"]
                                              for porta in (linha["porta_a"], linha["porta_b"]) if porta)}
        for host in amostra()["host.get"]:
            proibidos |= {host["host"], host["name"], *(i["ip"] for i in host["interfaces"])}
        for texto in proibidos:
            self.assertNotIn(texto, saida)

    def test_detalhes_so_fora_de_repositorio(self):
        """A lista com nomes é dado real: caminho dentro do repositório é recusado antes de qualquer leitura."""
        dentro = FIXTURES / "detalhes.json"
        codigo, saida, erro = rodar(ARQUIVO, "--detalhes", str(dentro))
        self.assertEqual((codigo, saida), (2, ""))
        self.assertIn("repositório", erro)
        self.assertFalse(dentro.exists())
        with tempfile.TemporaryDirectory() as pasta:
            fora = Path(pasta) / "detalhes.json"
            codigo, saida, erro = rodar(ARQUIVO, "--detalhes", str(fora))
            self.assertEqual(codigo, 0)
            self.assertIn("nomes reais", erro)
            self.assertNotIn("POP-ALFA", saida)
            self.assertEqual(stat.S_IMODE(fora.stat().st_mode), 0o600)
            self.assertEqual(sorted(json.loads(fora.read_text(encoding="utf-8"))),
                             ["_leia", "ausentes", "com_host_desconhecido", "fora_da_referencia", "hosts_desconhecidos",
                              "portas_diferentes"])

    def test_agente_no_ar_da_as_mesmas_contagens(self):
        """`--agente` lê `GET /api/v1/topologia` com o AGENTE_TOKEN; só os pendentes a API não informa. Agente sem
        leitura, token errado ou ausente, endereço que não é HTTP e referência ilegível saem com código 2."""
        self.subir()
        url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.assertEqual(rodar(ARQUIVO, "--agente", url, ambiente={"AGENTE_TOKEN": TOKEN})[0], 2)  # 503 sem_dados
        self.coletor.passo()
        do_funil = json.loads(rodar(ARQUIVO)[1])
        codigo, saida, _ = rodar(ARQUIVO, "--agente", url, ambiente={"AGENTE_TOKEN": TOKEN})
        self.assertEqual(codigo, 0)
        do_ar = json.loads(saida)
        self.assertIsNone(do_ar["agente"].pop("pendentes"))
        self.assertEqual(do_funil["agente"].pop("pendentes"), 0)
        self.assertEqual(do_ar, do_funil)
        for argumentos, ambiente in (((ARQUIVO, "--agente", url), {"AGENTE_TOKEN": "x" * 24}),
                                     ((ARQUIVO, "--agente", url), {}),
                                     ((ARQUIVO, "--agente", "file:///etc/hosts"), {"AGENTE_TOKEN": TOKEN}),
                                     ((AMOSTRA,), AMBIENTE), ((str(FIXTURES / "nao-existe.json"),), AMBIENTE)):
            codigo, saida, erro = rodar(*argumentos, ambiente=ambiente)
            self.assertEqual((codigo, saida), (2, ""), argumentos)
            self.assertTrue(erro.startswith("validar: "))


if __name__ == "__main__":
    unittest.main()
