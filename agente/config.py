# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configuração só por variáveis de ambiente. Falha cedo e diz o que falta (RF-01)."""
import os
import re
from dataclasses import dataclass

CHAVES_STATUS_PADRAO = "snmp.net.status.if*,net.if.status[*,ifOperStatus[*"
PROVEDORES_IA = ("thinker", "claude", "codex", "nenhum")  # feature 005, RF-01
PROVEDORES_VOZ = ("hex", "nenhum")  # feature 014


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
    # Investigador de IA (feature 005). `ia_provedor` é o que foi pedido: quem decide se há endereço ou token para
    # ele, e segue sem IA se não houver, é `ia.criar`.
    ia_provedor: str = "nenhum"
    ia_url: str = ""
    ia_chave: str = ""
    ia_modelo: str = ""
    ia_casos_ciclo: int = 40
    ia_tokens_dia: int = 300000
    claude_token: str = ""
    mcp_url: str = ""  # feature 012: o /mcp como a máquina de quem usa o próprio agente o alcança
    # A voz no servidor (feature 014), em `voz.py`. O comando é um executável só, sem argumentos.
    voz_provedor: str = "nenhum"
    voz_modelo: str = "parakeet_v3"
    voz_comando: str = "hex"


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

    provedor = texto("IA_PROVEDOR", "thinker").lower()
    if provedor not in PROVEDORES_IA:
        raise ErroConfig("IA_PROVEDOR precisa ser um de: " + ", ".join(PROVEDORES_IA))
    ia_url = texto("IA_URL").rstrip("/")
    if ia_url and not ia_url.startswith(("http://", "https://")):
        raise ErroConfig("IA_URL precisa começar com http:// ou https://")
    if not ia_url.endswith("/chat/completions"):  # com `ia_url` vazio continua vazio
        ia_url = ia_url and ia_url + "/chat/completions"
    mcp_url = texto("MCP_URL").rstrip("/")
    if mcp_url and not mcp_url.startswith(("http://", "https://")):
        raise ErroConfig("MCP_URL precisa começar com http:// ou https://")
    if not mcp_url.endswith("/mcp"):
        mcp_url = mcp_url and mcp_url + "/mcp"
    voz_provedor = texto("VOZ_PROVEDOR", "nenhum").lower()
    if voz_provedor not in PROVEDORES_VOZ:
        raise ErroConfig("VOZ_PROVEDOR precisa ser um de: " + ", ".join(PROVEDORES_VOZ))
    voz_modelo = texto("VOZ_MODELO", "parakeet_v3")
    if not re.fullmatch(r"[a-z0-9_-]{1,64}", voz_modelo):  # vai no endereço do pedido ao motor
        raise ErroConfig("VOZ_MODELO precisa ser o id de um modelo do Hex, como parakeet_v3")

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
        ia_provedor=provedor,
        ia_url=ia_url,
        ia_chave=texto("IA_CHAVE"),
        ia_modelo=texto("IA_MODELO"),
        ia_casos_ciclo=max(0, inteiro("IA_CASOS_CICLO", 40)),
        ia_tokens_dia=max(0, inteiro("IA_TOKENS_DIA", 300000)),
        claude_token=texto("CLAUDE_CODE_OAUTH_TOKEN"),
        mcp_url=mcp_url,
        voz_provedor=voz_provedor,
        voz_modelo=voz_modelo,
        voz_comando=texto("VOZ_COMANDO", "hex"),
    )
