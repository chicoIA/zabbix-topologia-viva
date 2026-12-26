# SPDX-License-Identifier: AGPL-3.0-or-later
"""A voz no servidor (feature 014, RD-37), com um motor de mentira: um programa que fala o protocolo do `hex service --embedded` e
se porta mal quando a fala manda. Nenhum teste usa o Hex nem a rede."""
import base64
import contextlib
import io
import json
import logging
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import wave
from pathlib import Path
from unittest import mock

from agente import servidor, voz
from agente.tests.test_servidor import TOKEN, ComServidor

# O primeiro quadro da fala diz o que o motor faz com ela.
FALA, DEMORA, MORRE, ERRO, DOENTE = 1, 2, 3, 4, 5
DITO = "a porta certa é a ether5"

MOTOR = r'''#!%s
import http.server, json, os, sys, threading, time
TOKEN = "hex_ficticio"

class M(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def responder(self, status, corpo, tipo="application/json"):
        self.send_response(status); self.send_header("Content-Type", tipo); self.end_headers(); self.wfile.write(corpo)
    def do_POST(self):
        corpo = self.rfile.read(int(self.headers["Content-Length"]))
        if self.headers["Authorization"] != "Bearer " + TOKEN:
            return self.responder(401, b"")
        if self.path == "/models/sem_rede/prepare?language=pt" and not os.path.exists("chegou"):
            return self.responder(200, b'data: {"type":"downloading"}\n\n: keep-alive\n\ndata: {"type":"error","error":{"code":"download-failed","message":"detalhe interno"}}\n\n')
        if self.path.startswith("/models/desconhecido/"):
            return self.responder(404, b'{"code":"unknown-model"}')
        if self.path.startswith("/models/"):
            return self.responder(200, b'data: {"type":"loading"}\n\n: keep-alive\n\ndata: {"type":"ok"}\n\n')
        ordem = corpo[44]
        if ordem == 2: time.sleep(1.5)
        if ordem == 3: os._exit(9)
        if ordem == 4: return self.responder(500, b'{"code":"transcription-failed"}')
        if ordem == 5: return self.responder(503, b'{"code":"service-gone"}')
        with open("ambiente", "w") as f: json.dump(dict(os.environ), f)
        self.responder(200, json.dumps({"transcript": " a porta certa \u00e9 a ether5\n", "durationMs": len(corpo) // 32}).encode())

servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), M)
threading.Thread(target=servidor.serve_forever, daemon=True).start()
print("barulho que nao pode ir para o log", file=sys.stderr, flush=True)
url, pid = "http://127.0.0.1:%%d" %% servidor.server_address[1], os.getpid()
if os.path.exists("url"): url = open("url").read()
if os.path.exists("pid"): pid += 1
assert sys.argv[1:] == ["service", "--embedded"]
print(json.dumps({"type": "ready", "url": url, "token": TOKEN, "apiVersion": "2", "pid": pid}), flush=True)
if os.path.exists("mortal"): time.sleep(0.2); os._exit(137)
sys.stdin.read()
''' % sys.executable


def wav(ordem: int = FALA, quadros: int = 1600, canais: int = 1, largura: int = 2, taxa: int = 16000) -> bytes:
    saida = io.BytesIO()
    with wave.open(saida, "wb") as w:
        w.setnchannels(canais), w.setsampwidth(largura), w.setframerate(taxa)
        w.writeframes(bytes([ordem]) * bool(quadros) + bytes(max(0, quadros * canais * largura - 1)))
    return saida.getvalue()


class ComMotor(ComServidor):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name) / "voz"
        self.detector = self.pasta / "models/silero-vad-v6.2-F32.gguf"
        self.detector.parent.mkdir(parents=True)
        self.detector.touch()
        self.comando = Path(pasta.name) / "hex"
        self.comando.write_text(MOTOR, encoding="utf-8")
        self.comando.chmod(0o700)
        self.registro = io.StringIO()
        saida = logging.StreamHandler(self.registro)
        voz.log.addHandler(saida), voz.log.setLevel(logging.INFO)
        self.addCleanup(voz.log.removeHandler, saida)
        voz.log.propagate = False
        self.addCleanup(setattr, voz.log, "propagate", True)

    def ligar(self, modelo: str = "parakeet_v3", situacao: str = "pronta") -> voz.Motor:
        motor = voz.Motor(str(self.comando), modelo, str(self.pasta))
        self.addCleanup(motor.fechar)
        self.espera(motor, situacao)
        return motor

    def espera(self, motor, situacao: str) -> None:
        fim = time.monotonic() + 15
        while motor.situacao != situacao and time.monotonic() < fim:
            time.sleep(0.01)
        self.assertEqual(motor.situacao, situacao, self.registro.getvalue())

    def recusa(self, codigo: str, funcao, *args) -> None:
        with self.assertRaises(voz.Recusa) as erro:
            funcao(*args)
        self.assertEqual(erro.exception.codigo, codigo)


class Fala(unittest.TestCase):
    def test_so_passa_wav_pcm_mono_de_16_bits_e_16_khz_inteiro_e_de_ate_2_min_10_s(self):
        self.assertEqual(voz.quadros(wav()), 1600)
        self.assertEqual(voz.quadros(wav(quadros=130 * 16000)), 130 * 16000)
        inteiro = wav()
        for caso, audio, codigo in (
                ("longo", wav(quadros=130 * 16000 + 1), "audio_longo"), ("estéreo", wav(canais=2), "pedido_invalido"),
                ("8 bits", wav(largura=1), "pedido_invalido"), ("48 kHz", wav(taxa=48000), "pedido_invalido"),
                ("cortado", inteiro[:-2], "pedido_invalido"), ("só o cabeçalho", inteiro[:30], "pedido_invalido"), ("vazio", b"", "pedido_invalido"),
                ("webm", b"\x1aE\xdf\xa3" + bytes(400), "pedido_invalido"),
                ("ponto flutuante", inteiro[:20] + b"\x03\x00" + inteiro[22:], "pedido_invalido")):
            with self.subTest(caso), self.assertRaises(voz.Recusa) as erro:
                voz.quadros(audio)
            self.assertEqual((erro.exception.status, erro.exception.codigo), (400, codigo), caso)


class VidaDoMotor(ComMotor):
    def test_transcreve_e_do_motor_so_o_codigo_do_erro_vai_para_o_log(self):
        motor = self.ligar()
        self.assertEqual(motor.transcrever(wav()), DITO)
        self.assertEqual(motor.transcrever(wav(quadros=0)), "")  # nada gravado: nem chega ao motor, que recusaria
        self.recusa("voz_indisponivel", motor.transcrever, wav(ERRO))
        self.assertEqual(motor.transcrever(wav()), DITO)  # o erro de uma fala não derruba o motor
        self.assertIn("a transcrição falhou (transcription-failed)", self.registro.getvalue())
        for segredo in ("ether5", "hex_ficticio", "barulho"):
            self.assertNotIn(segredo, self.registro.getvalue())

    def test_o_motor_nao_recebe_os_segredos_do_agente_nem_o_que_o_faria_guardar_audio(self):
        fora = {"AGENTE_TOKEN": "x", "ZABBIX_TOKEN": "x", "IA_CHAVE": "x", "TRANSCRIBE_DUMP_DIR": "/tmp", "HEX_RETAIN_DICTATION_AUDIO": "1"}
        with mock.patch.dict(os.environ, {**fora, "HTTPS_PROXY": "http://proxy.invalid:3128"}):
            self.ligar().transcrever(wav())
        ambiente = json.loads((self.pasta / "ambiente").read_text())
        self.assertFalse(set(fora) & set(ambiente))
        self.assertEqual((ambiente["HTTPS_PROXY"], ambiente["HEX_APPLICATION_SUPPORT_DIR"]), ("http://proxy.invalid:3128", str(self.pasta)))

    def test_motor_que_morre_sobe_de_novo_sozinho(self):
        motor = self.ligar()
        morto = motor._filho
        self.recusa("voz_indisponivel", motor.transcrever, wav(MORRE))
        morto.wait(5)
        self.espera(motor, "preparando")
        self.espera(motor, "pronta")
        self.assertIsNot(motor._filho, morto)
        self.assertEqual(motor.transcrever(wav()), DITO)

    def test_motor_que_so_morre_deixa_de_subir_sem_pausa(self):
        (self.pasta / "mortal").touch()
        motor = self.ligar(situacao="indisponivel")
        self.assertEqual(self.registro.getvalue().count("voz pronta"), voz.MORTES)
        self.assertIn("código 137; tento de novo", self.registro.getvalue())
        self.recusa("voz_indisponivel", motor.transcrever, wav())

    def test_motor_que_nao_transcreve_mais_nada_e_trocado_e_a_fala_que_da_certo_zera_a_conta(self):
        motor = self.ligar()
        for _ in range(2):  # a segunda volta só chega ao fim se a fala que deu certo zerou a conta das mortes
            for _ in range(voz.MORTES - 1):
                doente = motor._filho
                self.recusa("voz_indisponivel", motor.transcrever, wav(DOENTE))
                self.assertEqual(doente.wait(5), -9)
                while motor._filho is doente:
                    time.sleep(0.01)
                self.espera(motor, "pronta")
            self.assertEqual(motor.transcrever(wav()), DITO)
        self.assertIn("a transcrição falhou (service-gone)", self.registro.getvalue())

    def test_sem_o_detector_de_fala_nao_ha_voz_porque_ruido_viraria_frase(self):
        self.detector.unlink()
        with mock.patch.object(voz, "DETECTOR_S", 0.3), mock.patch.object(voz, "DE_NOVO_S", 0.05):
            motor = self.ligar(situacao="indisponivel")
            time.sleep(1)
            self.detector.touch()  # o motor o baixou, ou alguém o copiou
            self.espera(motor, "pronta")
        self.assertEqual(self.registro.getvalue().count("silero-vad"), 1)

    @unittest.skipUnless(sys.platform == "linux", "só o Linux separa núcleos e prioridade por linha de execução")
    def test_o_motor_cede_a_vez_e_o_agente_nao_muda(self):
        def de(pid):
            return len(os.sched_getaffinity(pid)), os.getpriority(os.PRIO_PROCESS, pid), Path(f"/proc/{pid or 'self'}/oom_score_adj").read_text()
        antes = de(0)
        filho = self.ligar()._filho.pid
        self.assertEqual(de(filho), (min(voz.NUCLEOS, antes[0]), 10, "1000\n"))
        self.assertEqual(de(0), antes)

    def test_uma_fala_por_vez_e_quem_espera_demais_ouve_que_esta_ocupado(self):
        motor, saiu = self.ligar(), []
        primeira = threading.Thread(target=lambda: saiu.append(motor.transcrever(wav(DEMORA))))
        primeira.start()
        time.sleep(0.3)
        with mock.patch.object(voz, "ESPERA_S", 0.2):
            self.recusa("voz_ocupada", motor.transcrever, wav())
        self.assertEqual(motor.transcrever(wav()), DITO)  # com tempo, a vez chega
        primeira.join()
        self.assertEqual(saiu, [DITO])

    def test_fala_que_nao_termina_e_abandonada_com_o_motor(self):
        motor = self.ligar()
        for _ in range(voz.MORTES + 1):  # quem o encerra é o agente: não conta como motor doente, e a voz dos outros volta logo
            preso = motor._filho
            with mock.patch.object(voz, "PRAZO_S", 0.3):
                self.recusa("voz_indisponivel", motor.transcrever, wav(DEMORA))
            self.assertEqual(preso.wait(5), -9)
            self.espera(motor, "preparando")
            self.espera(motor, "pronta")

    def test_modelo_que_nao_veio_deixa_a_voz_fora_diz_o_codigo_uma_vez_e_tenta_de_novo(self):
        with mock.patch.object(voz, "DE_NOVO_S", 0.05):
            motor = self.ligar("sem_rede", "indisponivel")
            self.recusa("voz_indisponivel", motor.transcrever, wav())
            time.sleep(0.5)
            (self.pasta / "chegou").touch()  # a internet voltou, ou alguém copiou o arquivo
            self.espera(motor, "pronta")
        self.assertEqual(self.registro.getvalue().count("download-failed"), 1)
        self.assertNotIn("detalhe interno", self.registro.getvalue())
        self.ligar("desconhecido", "indisponivel")
        self.assertIn("unknown-model", self.registro.getvalue())

    def test_so_serve_o_filho_que_ouve_nesta_maquina_e_diz_o_pid_dele(self):
        for arquivo, conteudo in (("url", "http://203.0.113.9:80"), ("url", "http://127.0.0.1:80/x"), ("pid", "")):
            (self.pasta / arquivo).write_text(conteudo)
            motor = self.ligar(situacao="indisponivel")
            self.assertIsNotNone(motor._filho.poll())
            (self.pasta / arquivo).unlink()
        self.comando.unlink()
        self.ligar(situacao="indisponivel")
        self.assertIn("VOZ_COMANDO", self.registro.getvalue())

    def test_encerra_com_o_agente(self):
        motor = self.ligar()
        motor.fechar()
        self.assertEqual(motor._filho.returncode, 0)  # saiu porque a entrada fechou, sem ser morto


class Rota(ComMotor):
    def falar(self, corpo, token: str | None = TOKEN) -> tuple:
        pedido = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/v1/voz", data=corpo if isinstance(corpo, bytes) else
                                        json.dumps({"audio": base64.b64encode(corpo["audio"]).decode()}).encode(), method="POST")
        if token:
            pedido.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(pedido, timeout=20) as resposta:
                return resposta.status, json.load(resposta)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)["erro"]

    def test_a_fala_mais_longa_passa_sem_leitura_do_zabbix_e_com_a_trava_dos_outros_presa(self):
        self.subir(motor=self.ligar())
        with self.srv.trava:
            self.assertEqual(self.falar({"audio": wav(quadros=130 * 16000)}), (200, {"texto": DITO}))
        self.assertEqual(self.falar({"audio": wav()}, None), (401, "nao_autorizado"))
        self.assertEqual(self.falar({"audio": wav(quadros=130 * 16000 + 1)}), (400, "audio_longo"))
        for torto in (b"[]", b"{}", b'{"audio":1}', b'{"audio":"UklGRg"}', b'{"audio":"****"}', b'{"audio":"\xc3\xa9"}', b"nada"):
            self.assertEqual(self.falar(torto), (400, "pedido_invalido"), torto)

    def test_corpo_de_6_mb_que_chega_aos_pedacos_nao_cai_pelo_tempo_limite(self):
        """O limite da conexão vale por espera, e não para o corpo inteiro: aqui ele chega em mais tempo que o limite."""
        self.subir(motor=self.ligar())
        audio = base64.b64encode(wav(quadros=130 * 16000))
        corpo = b'{"audio":"' + audio + b'"' + b" " * (servidor.MAX_VOZ - len(audio) - 12) + b"}"
        self.assertEqual(len(corpo), servidor.MAX_VOZ)
        with (mock.patch.object(servidor.Manipulador, "timeout", 0.6),
              contextlib.closing(socket.create_connection(self.srv.server_address, timeout=20)) as conexao):
            conexao.sendall(f"POST /api/v1/voz HTTP/1.0\r\nAuthorization: Bearer {TOKEN}\r\nContent-Length: {len(corpo)}\r\n\r\n".encode())
            parte = len(corpo) // 5 + 1
            for inicio in range(0, len(corpo), parte):
                conexao.sendall(corpo[inicio:inicio + parte])
                time.sleep(0.25)
            resposta = b"".join(iter(lambda: conexao.recv(65536), b""))
        self.assertIn(b" 200 ", resposta.split(b"\r\n")[0])
        self.assertIn(DITO.encode(), resposta)

    def test_o_estado_da_conversa_diz_se_ha_voz(self):
        pedido = {"usuario": {"id": "7", "nome": "Ana", "super": True, "corrige": True, "hosts": None}, "pedido": {"tipo": "estado"}}
        self.subir()
        self.coletor.passo()
        self.assertEqual(self.srv.conversa.atender(pedido)["voz"], "nenhuma")
        self.assertEqual(self.falar({"audio": wav()}), (503, "voz_nenhuma"))
        motor = self.ligar()
        self.subir(motor=motor)
        self.coletor.passo()
        self.assertEqual(self.srv.conversa.atender(pedido)["voz"], "pronta")
        motor.situacao = "preparando"
        self.assertEqual(self.falar({"audio": wav()}), (503, "voz_preparando"))
