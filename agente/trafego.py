# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-38: os itens do Zabbix que uma pessoa associou a uma porta, para o gráfico do dossiê (feature 015). Quem acha os itens sozinho e
lê o histórico é o módulo; aqui está só o que uma pessoa disse, guardado como as definições de tipo (RD-36). Só funções puras."""
import hashlib
import json
import re

from . import tipos

PREFIXO = tipos.PREFIXO + "porta:"  # `tipo:porta:<hostid>:<12 hexadecimais do nome da porta>`
PAPEIS = {"entrada": "entrada", "saida": "saída", "erros_entrada": "erros de entrada", "erros_saida": "erros de saída"}
MARCA = "{porta}"  # topology/Trafego.php põe o nome da porta aqui
MAX_CHAVE, MAX_PORTA, MAX_MODELOS = 1024, 255, 50
_CHAVE = re.compile(r"[0-9A-Za-z_.-]+(\[.*\])?", re.S)


def chave_valida(texto: str) -> bool:
    return len(texto) <= MAX_CHAVE and texto.isprintable() and bool(_CHAVE.fullmatch(texto))


def linha(no: str, porta: str, itens: dict) -> dict:
    """A linha da tabela `definicao`: o host nas duas pontas, a porta e, em `veredito`, {papel: chave do item}."""
    return {"id": f"{PREFIXO}{no[5:]}:{hashlib.sha256(porta.encode()).hexdigest()[:12]}", "a": no, "porta_a": porta, "b": no, "porta_b": porta,
            "camada": "", "veredito": json.dumps(itens, ensure_ascii=False, sort_keys=True), "fontes": [], "provas": ()}


def itens_de(definicao: dict | None) -> dict:
    """{papel: chave} de uma linha. Linha estragada vale como nenhuma associação."""
    try:
        itens = json.loads(definicao["veredito"]) if definicao else {}
    except ValueError:
        return {}
    return {papel: itens[papel] for papel in PAPEIS if isinstance(itens.get(papel), str)} if isinstance(itens, dict) else {}


def _modelo(chave: str, porta: str) -> str | None:
    """A chave com a marca no lugar da porta: `foo.rx[ether1]` ensina `foo.rx[{porta}]`. Só se a porta é um parâmetro inteiro, uma vez."""
    funcao, abre, dentro = chave.partition("[")
    partes = re.split(r"""(["',\]])""", dentro)
    onde = [i for i, parte in enumerate(partes) if parte.strip() == porta]
    if not abre or len(onde) != 1:
        return None
    partes[onde[0]] = partes[onde[0]].replace(porta, MARCA)
    return funcao + abre + "".join(partes)


def da_porta(decisoes, hosts, porta: str) -> dict:
    """O que o módulo pergunta de uma porta: os itens associados a ela, em qualquer visão do equipamento (RD-02), e as chaves que as
    associações ensinam às outras portas. A mais nova por último: no módulo, ela vence."""
    itens, modelos = {}, {}
    for d in sorted((d for d in decisoes if d["id"].startswith(PREFIXO)), key=lambda d: d["decidido_em"]):
        dela = itens_de(d)
        if d["a"][5:] in hosts and d["porta_a"] == porta:
            itens |= dela
        for papel, chave in dela.items():
            if modelo := _modelo(chave, d["porta_a"]):
                modelos.pop((papel, modelo), None)
                modelos[papel, modelo] = {"papel": papel, "chave": modelo}
    return {"hosts": list(hosts), "itens": itens, "modelos": list(modelos.values())[-MAX_MODELOS:]}
