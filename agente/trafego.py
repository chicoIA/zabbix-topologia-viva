# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-38: os itens do Zabbix que uma pessoa associou a uma porta, para o gráfico do dossiê (feature 015). Quem acha os itens sozinho e
lê o histórico é o módulo; aqui está só o que uma pessoa disse, guardado como as definições de tipo (RD-36). Só funções puras."""
import hashlib
import re

from . import tipos

PREFIXO = tipos.DE_PORTA  # `tipo:porta:<hostid>:<12 hexadecimais do nome da porta>:<papel>`: uma linha por papel, para desfazer um sem os outros
PAPEIS = {"entrada": "entrada", "saida": "saída", "erros_entrada": "erros de entrada", "erros_saida": "erros de saída"}
MARCA = "{porta}"  # topology/Trafego.php põe o nome da porta aqui
MAX_CHAVE, MAX_PORTA, MAX_MODELOS = 1024, 255, 50
_CHAVE = re.compile(r"[0-9A-Za-z_.-]+(\[.*\])?", re.S)


def chave_valida(texto: str) -> bool:
    return len(texto) <= MAX_CHAVE and texto.isprintable() and bool(_CHAVE.fullmatch(texto))


def alvo(no: str, porta: str) -> str:
    """O começo do id das linhas de uma porta, e o alvo do item do rascunho."""
    return f"{PREFIXO}{no[5:]}:{hashlib.sha256(porta.encode()).hexdigest()[:12]}"


def linha(no: str, porta: str, papel: str, chave: str, dono: str | None = None) -> dict:
    """Uma linha da tabela `definicao`: em `a`, o host e a porta; em `b`, o host de quem é o item, que pode ser outra visão do mesmo
    equipamento (RD-02); em `veredito`, a chave dele. Quem não enxerga o dono não lê a chave, pela regra de toda correção (RD-31)."""
    return {"id": f"{alvo(no, porta)}:{papel}", "a": no, "porta_a": porta, "b": dono or no, "porta_b": None, "camada": "", "veredito": chave,
            "fontes": [], "provas": ()}


def papel_de(definicao: dict) -> str:
    return definicao["id"].rpartition(":")[2]


def _modelo(chave: str, porta: str) -> str | None:
    """A chave com a marca no lugar da porta: `foo.rx[ether1]` ensina `foo.rx[{porta}]`. Só se a porta é um parâmetro inteiro, uma vez, e
    não é um número: `ifInOctets[2]` pode ser o índice, e não a porta 2."""
    funcao, abre, dentro = chave.partition("[")
    partes = re.split(r"""(["',\]])""", dentro)
    onde = [i for i, parte in enumerate(partes) if parte.strip() == porta]
    if not abre or len(onde) != 1 or porta.isdigit():
        return None
    partes[onde[0]] = partes[onde[0]].replace(porta, MARCA)
    return funcao + abre + "".join(partes)


def da_porta(decisoes, hosts, porta: str) -> dict:
    """O que o módulo pergunta de uma porta: os itens associados a ela, em qualquer visão do equipamento (RD-02), e as chaves que as
    associações ensinam às outras portas. A mais nova por último: no módulo, ela vence."""
    itens, modelos = {}, {}
    for d in sorted((d for d in decisoes if d["id"].startswith(PREFIXO)), key=lambda d: d["decidido_em"]):
        papel, chave = papel_de(d), d["veredito"]
        if d["a"][5:] in hosts and d["porta_a"] == porta:
            itens[papel] = chave
        if modelo := _modelo(chave, d["porta_a"]):
            modelos.pop((papel, modelo), None)
            modelos[papel, modelo] = {"papel": papel, "chave": modelo}
    return {"hosts": list(hosts), "itens": itens, "modelos": list(modelos.values())[-MAX_MODELOS:]}
