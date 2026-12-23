# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configuração só por variáveis de ambiente. Falha cedo e diz o que falta (RF-01)."""
import os
from dataclasses import dataclass

CHAVES_STATUS_PADRAO = "snmp.net.status.if*,net.if.status[*,ifOperStatus[*"


class ErroConfig(Exception):
    pass


@dataclass(frozen=True)
class Config:
    zabbix_url: str
    zabbix_token: str
    amostra: str
    ca: str
    agente_token: str
    porta: int
    ciclo_estrutura_s: int
    ciclo_estado_s: int
    chaves_status: tuple
    dados_dir: str


def carregar(env=None) -> Config:
    env = os.environ if env is None else env

    def texto(nome, padrao=""):
        return env.get(nome, "").strip() or padrao

    def inteiro(nome, padrao):
        try:
            return int(texto(nome, str(padrao)))
        except ValueError:
            raise ErroConfig(f"{nome} precisa ser um número inteiro") from None

    amostra = texto("ZABBIX_AMOSTRA")
    obrigatorias = ["AGENTE_TOKEN"] if amostra else ["ZABBIX_URL", "ZABBIX_TOKEN", "AGENTE_TOKEN"]
    faltam = [n for n in obrigatorias if not texto(n)]
    if faltam:
        raise ErroConfig("falta definir: " + ", ".join(faltam))
    if len(texto("AGENTE_TOKEN")) < 24:
        raise ErroConfig("AGENTE_TOKEN precisa de pelo menos 24 caracteres")

    url = texto("ZABBIX_URL")
    if url:
        if not url.startswith(("http://", "https://")):
            raise ErroConfig("ZABBIX_URL precisa começar com http:// ou https://")
        if not url.endswith("/api_jsonrpc.php"):
            url = url.rstrip("/") + "/api_jsonrpc.php"

    return Config(
        zabbix_url=url,
        zabbix_token=texto("ZABBIX_TOKEN"),
        amostra=amostra,
        ca=texto("ZABBIX_CA"),
        agente_token=texto("AGENTE_TOKEN"),
        porta=inteiro("AGENTE_PORTA", 8090),
        ciclo_estrutura_s=inteiro("CICLO_ESTRUTURA_S", 900),
        ciclo_estado_s=inteiro("CICLO_ESTADO_S", 60),
        chaves_status=tuple(p.strip() for p in texto("CHAVES_STATUS", CHAVES_STATUS_PADRAO).split(",") if p.strip()),
        dados_dir=texto("DADOS_DIR", "/dados"),
    )
