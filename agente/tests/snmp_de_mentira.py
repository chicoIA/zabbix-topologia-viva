#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Equipamentos SNMP de mentira, para o Zabbix de TESTE coletar com os nossos templates (conferir_coleta.py, feature 008).

A comunidade escolhe o equipamento: `huawei` responde o que está em <pasta>/huawei.walk, no formato em que o Zabbix mostra um walk
(`.1.3.6… = TIPO: valor`). Comunidade sem arquivo não responde, como equipamento fora do ar; e o tipo MUDO faz o equipamento emudecer
quando a tabela chega naquele OID. Só get, get-next e get-bulk, em SNMPv1 e v2c.

Uso: python3 snmp_de_mentira.py <pasta> [porta]
"""
import re
import socket
import sys
from bisect import bisect_right
from pathlib import Path

GET, NEXT, RESPOSTA, BULK = 0xA0, 0xA1, 0xA2, 0xA5
TIPOS = {  # nome no texto do walk → (tag, valor em bytes)
    "INTEGER": (0x02, lambda v: _inteiro(int(v))),
    "STRING": (0x04, lambda v: v.strip('"').encode()),
    "Hex-STRING": (0x04, bytes.fromhex),
    "IpAddress": (0x40, lambda v: bytes(map(int, v.split(".")))),
}


def _tlv(tag: int, corpo: bytes) -> bytes:
    if len(corpo) < 128:
        return bytes([tag, len(corpo)]) + corpo
    tamanho = len(corpo).to_bytes(2, "big")
    return bytes([tag, 0x82]) + tamanho + corpo


def _ler(dados: bytes) -> list:
    """Os [(tag, corpo)] de um nível."""
    saida, i = [], 0
    while i < len(dados):
        tag, tamanho, i = dados[i], dados[i + 1], i + 2
        if tamanho & 0x80:
            n = tamanho & 0x7F
            tamanho, i = int.from_bytes(dados[i:i + n], "big"), i + n
        saida.append((tag, dados[i:i + tamanho]))
        i += tamanho
    return saida


def _inteiro(n: int) -> bytes:
    return n.to_bytes(n.bit_length() // 8 + 1, "big", signed=True)


def _oid(oid: tuple) -> bytes:
    saida = bytes([oid[0] * 40 + oid[1]])
    for n in oid[2:]:
        parte = bytes([n & 0x7F])
        while n := n >> 7:
            parte = bytes([0x80 | n & 0x7F]) + parte
        saida += parte
    return saida


def _ler_oid(dados: bytes) -> tuple:
    saida, n = [dados[0] // 40, dados[0] % 40], 0
    for b in dados[1:]:
        n = n << 7 | b & 0x7F
        if not b & 0x80:
            saida.append(n)
            n = 0
    return tuple(saida)


def equipamento(texto: str) -> dict:
    """{oid: (tipo, valor)}, em ordem de OID."""
    linhas = re.findall(r"^\.([\d.]+) = ([\w-]+):? ?(.*)$", texto, re.M)
    return dict(sorted((tuple(map(int, oid.split("."))), (tipo, valor)) for oid, tipo, valor in linhas))


def responder(pasta: Path, pedido: bytes) -> bytes | None:
    """A resposta a um datagrama, ou None: comunidade desconhecida, outro tipo de pedido ou equipamento que emudece no meio."""
    (_, versao), (_, comunidade), (tag, pdu) = _ler(_ler(pedido)[0][1])
    (_, numero), (_, a), (_, b), (_, pares) = _ler(pdu)
    arquivo = pasta / (comunidade.decode() + ".walk")
    if tag not in (GET, NEXT, BULK) or arquivo.parent != pasta or not arquivo.is_file():
        return None
    tabela = equipamento(arquivo.read_text(encoding="utf-8"))
    ordem = list(tabela)
    oids = [_ler_oid(_ler(par)[0][1]) for _, par in _ler(pares)]

    def proximo(oid):
        i = bisect_right(ordem, oid)
        return (ordem[i], tabela[ordem[i]]) if i < len(ordem) else (oid, None)

    if tag == GET:
        achados = [(oid, tabela.get(oid)) for oid in oids]
    else:
        fixos, vezes = (len(oids), 0) if tag == NEXT else (int.from_bytes(a, "big"), int.from_bytes(b, "big"))
        achados, fila = [proximo(oid) for oid in oids[:fixos]], oids[fixos:]
        for _ in range(vezes if fila else 0):
            passo = [proximo(oid) for oid in fila]
            achados += passo
            fila = [oid for oid, _ in passo]
    mudo = next((i for i, (_, valor) in enumerate(achados) if valor and valor[0] == "MUDO"), None)
    if mudo == 0:
        return None
    achados = achados[:mudo]

    erro, indice = 0, 0
    if versao == b"\0" and any(valor is None for _, valor in achados):  # o v1 não tem exceção por valor: erro noSuchName
        erro, indice = 2, 1 + next(i for i, (_, valor) in enumerate(achados) if valor is None)
        achados = [(oid, None) for oid in oids]

    def valor_em_bytes(valor):
        if valor is None:
            return _tlv(0x05 if erro else 0x81 if tag == GET else 0x82, b"")  # nulo, noSuchInstance ou endOfMibView
        tipo, texto = valor
        return _tlv(TIPOS[tipo][0], TIPOS[tipo][1](texto))

    corpo = b"".join(_tlv(0x30, _tlv(0x06, _oid(oid)) + valor_em_bytes(valor)) for oid, valor in achados)
    pdu = _tlv(0x02, numero) + _tlv(0x02, _inteiro(erro)) + _tlv(0x02, _inteiro(indice)) + _tlv(0x30, corpo)
    return _tlv(0x30, _tlv(0x02, versao) + _tlv(0x04, comunidade) + _tlv(RESPOSTA, pdu))


def main():
    pasta, porta = Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 1161
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("0.0.0.0", porta))
        print("equipamentos:", ", ".join(sorted(a.stem for a in pasta.glob("*.walk"))), flush=True)
        while True:
            pedido, de = s.recvfrom(65535)
            try:
                resposta = responder(pasta, pedido)
            except (IndexError, ValueError):  # datagrama torto não derruba o laboratório
                continue
            if resposta:
                s.sendto(resposta, de)


if __name__ == "__main__":
    main()
