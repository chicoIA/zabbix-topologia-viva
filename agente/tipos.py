# SPDX-License-Identifier: AGPL-3.0-or-later
"""RD-34 a RD-36: os tipos de equipamento (`papel`) e de ligação (`tecnologia`), com o nome de cada um para a pessoa, e o tipo que
uma pessoa definiu. As chaves são as de `topologia.schema.json`, e os nomes, os de `assets/js/viva/tipos.js`: o teste compara.
Só funções puras. Quem infere o tipo é o funil; aqui está só o que vale por cima dele."""

PREFIXO = "tipo:"  # o id de uma definição: `tipo:host:<hostid>` ou `tipo:lig:<12 hexadecimais>`
DE_PORTA = PREFIXO + "porta:"  # RD-38: na mesma tabela, os itens de tráfego de uma porta (trafego.py). Não são tipo
PAPEIS = {"roteador": "Roteador", "switch": "Switch", "radio": "Rádio", "olt": "OLT", "firewall": "Firewall", "servidor": "Servidor",
          "proxy": "Proxy", "nuvem": "Nuvem", "outro": "Outro"}
TECNOLOGIAS = {"cabo": "Cabo", "dwdm": "DWDM", "lan_to_lan": "LAN-to-LAN", "l2vpn": "L2VPN", "wireguard": "WireGuard", "eoip": "EoIP",
               "gre": "GRE", "ipip": "IPIP", "l2tp": "L2TP", "pptp": "PPTP", "sstp": "SSTP", "openvpn": "OpenVPN", "ipsec": "IPsec",
               "tunel": "Túnel", "nao_identificada": "Vizinhança não identificada"}
NOMES = {**PAPEIS, **TECNOLOGIAS}  # nenhuma chave se repete: o tipo diz sozinho de que lista é
_DE_CABO = ("cabo", "dwdm")


def mesma(d: dict, ligacao: dict) -> bool:
    """RD-28: a decisão fala desta ligação? Pelo id, ou por par + portas + camada, com porta nula casando com qualquer uma. Uma que só
    sabe a porta de um lado e outra que só sabe a do outro não têm nada em comum: são duas ligações."""
    portas = [(d[porta], ligacao[porta]) for porta in ("porta_a", "porta_b")]
    return d["id"] == ligacao["id"] or (
        (d["a"], d["b"], d["camada"]) == (ligacao["a"], ligacao["b"], ligacao["camada"])
        and all(None in par or par[0] == par[1] for par in portas)
        and (any(par[0] and par[1] for par in portas) or any(not any(lado) for lado in zip(*portas))))


def servem(ligacao: dict | None) -> list:
    """Os tipos que uma pessoa pode dar: a um host (None) ou a uma ligação. L2VPN só existe em ligação virtual (RD-35), e segmento, proxy e
    servidor ficam de fora, como nas outras correções."""
    if ligacao is None:
        return list(PAPEIS)
    if not (ligacao["a"].startswith("host:") and ligacao["b"].startswith("host:")):
        return []
    return [tipo for tipo in TECNOLOGIAS if tipo != "l2vpn" or ligacao["camada"] == "virtual"]


def definicoes(ligacoes, decisoes) -> dict:
    """RD-36: {id do host ou da ligação: a definição que vale para ele}, das linhas de `banco.decisoes` (o tipo vai em `veredito`; as
    outras decisões são ignoradas). A ligação que trocou de id leva a definição se for a única que casa; a que sumiu a deixa
    esperando. Com duas para a mesma, vale a mais nova. As pontas já têm de ser as da visão principal (RD-02), como o funil as põe."""
    # ponytail: cada definição contra todas as ligações; indexar por par se passarem de centenas (medido: 300 × 3.000 em 0,3 s).
    valem = {}
    for d in sorted((d for d in decisoes if d["id"].startswith(PREFIXO) and not d["id"].startswith(DE_PORTA)), key=lambda d: d["decidido_em"]):
        if d["a"] == d["b"]:
            if d["veredito"] in PAPEIS:
                valem[d["a"]] = d
        elif d["veredito"] in TECNOLOGIAS:
            alvo = {**d, "id": d["id"][len(PREFIXO):]}
            # Cabo é cabo com ou sem LLDP: a prova física aparece ou some, a camada muda, e o tipo segue com a ligação.
            casam = [l["id"] for l in ligacoes if mesma({**alvo, "camada": l["camada"]} if d["veredito"] in _DE_CABO else alvo, l)]
            if alvo["id"] in casam:
                valem[alvo["id"]] = d
            elif len(casam) == 1:
                valem[casam[0]] = d
    return valem


def etiquetar(nos, ligacoes, decisoes) -> dict:
    """RD-36: no fim do funil, escreve por cima do que ele inferiu o tipo que uma pessoa definiu. Não muda mais nada. Devolve as que
    valem, de `definicoes`: quem precisa delas fora do funil as lê em `Resultado.definicoes`."""
    valem = definicoes(ligacoes, decisoes)
    for lista, campo in ((nos, "papel"), (ligacoes, "tecnologia")):
        for alvo in lista:
            if alvo["id"] in valem:
                alvo |= {campo: valem[alvo["id"]]["veredito"], "definido": True}
    return valem
