# SPDX-License-Identifier: AGPL-3.0-or-later
"""`python -m agente.validar <referência.json>`: o resultado do agente contra uma referência externa de ligações
(a topologia exportada de um NMS, uma planilha de enlaces). A saída só tem contagens (RD-26); a lista com nomes,
se pedida com `--detalhes`, vai para um arquivo fora de repositório.

Formato da referência: `{"ligacoes": [{"a": "<hostid ou nome do host>", "b": "…", "porta_a": "<nome ou null>",
"porta_b": "<nome ou null>", "origem": "<rótulo: rota, enlace…>"}]}`."""
import argparse
import json
import os
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

from . import config, correlacao, estado, zabbix
from .provas import Indice

RAIZ = Path(__file__).resolve().parents[1]
# O rótulo de origem sai na contagem. Só passa o que tem forma de rótulo; o resto conta como `outra`.
_ORIGEM = re.compile(r"[\w -]{1,24}")


class ErroValidacao(Exception):
    pass


def _contar(valores) -> dict:
    return dict(sorted(Counter(valores).items()))


def _porta(valor) -> str | None:
    return valor.strip() or None if isinstance(valor, str) else None


def comparar(referencia: dict, topologia: dict, pendentes: int | None = None) -> tuple[dict, dict]:
    """(contagens, detalhes) da referência contra uma resposta de `GET /api/v1/topologia`. Pura. Só as contagens
    podem ser impressas: os detalhes têm nomes. Do lado do agente entram as ligações de vizinhança entre dois
    hosts; as de gerência e as que chegam a um segmento (RD-18) ficam fora."""
    # ponytail: a conta é por par de hosts, e cabos paralelos entre os mesmos dois contam uma vez; a porta é
    # comparada como texto exato. Se a referência abreviar (`Gi0/1`), normalize a porta antes, com `interfaces`.
    linhas = referencia.get("ligacoes") if isinstance(referencia, dict) else None
    if not isinstance(linhas, list):
        raise ErroValidacao('a referência precisa ser {"ligacoes": [...]}')
    hosts = {no["id"]: no for no in topologia["nos"] if no["tipo"] == "host"}
    indice = Indice({"hostid": ident[5:], "name": no["nome"], "interfaces": [{"ip": no.get("ip")}]}
                    for ident, no in hosts.items())

    def ponta(valor) -> str:
        """Hostid, ou nome casado por RD-02 (ambíguo não casa). O que o agente não conhece leva `?` na frente."""
        valor = str(valor).strip()
        if f"host:{valor}" in hosts:
            return f"host:{valor}"
        hid, _ = indice.casar(valor)
        return f"host:{hid}" if hid else f"?{valor}"

    por_origem, uniao, no_mesmo_host = {}, {}, 0  # par de pontas → portas de cada linha da referência
    for n, linha in enumerate(linhas, 1):
        if not isinstance(linha, dict) or not all(
                isinstance(linha.get(k), (str, int)) and str(linha[k]).strip() for k in "ab"):
            raise ErroValidacao(f"ligação {n} da referência sem `a` ou `b`")  # só o número: o texto pode ser nome
        a, b = ponta(linha["a"]), ponta(linha["b"])
        if a == b:
            no_mesmo_host += 1
            continue
        origem = linha.get("origem")
        origem = origem.strip() if isinstance(origem, str) and _ORIGEM.fullmatch(origem.strip()) else "outra"
        portas = {a: _porta(linha.get("porta_a")), b: _porta(linha.get("porta_b"))}
        for pares in (por_origem.setdefault(origem, {}), uniao):
            pares.setdefault(frozenset((a, b)), []).append(portas)

    vizinhanca = [l for l in topologia["ligacoes"] if any(p["fonte"] != "gerencia" for p in l["provas"])]
    agente = {}  # par de hosts → ligações do agente
    for l in vizinhanca:
        if l["a"] in hosts and l["b"] in hosts:
            agente.setdefault(frozenset((l["a"], l["b"])), []).append(l)

    def separar(pares: dict) -> dict:
        """Os pares de um recorte da referência, por desfecho."""
        s = {"achadas": [], "ausentes": [], "com_host_desconhecido": [], "com_portas_na_referencia": [],
             "portas_certas": []}
        for par, entradas in pares.items():
            if not all(no in hosts for no in par):
                s["com_host_desconhecido"].append(par)
            elif par not in agente:
                s["ausentes"].append(par)
            else:
                s["achadas"].append(par)
                completas = [e for e in entradas if None not in e.values()]  # só linha com as duas portas
                if completas:
                    s["com_portas_na_referencia"].append(par)
                    vistas = [{l["a"]: l["porta_a"], l["b"]: l["porta_b"]} for l in agente[par]]
                    if any(e in vistas for e in completas):
                        s["portas_certas"].append(par)
        return s

    def do_agente(pares) -> dict:
        """Como o agente vê estes pares: o veredito da ligação mais confiante, as fontes e os conflitos."""
        ligacoes = [agente[par] for par in pares]
        return {
            "por_veredito": _contar(max(ls, key=lambda l: l["confianca"])["veredito"] for ls in ligacoes),
            "por_fonte": _contar(f for ls in ligacoes for f in {p["fonte"] for l in ls for p in l["provas"]}),
            "conflitos": sum(l["conflito"] for ls in ligacoes for l in ls),
        }

    def bloco(pares: dict) -> dict:
        s = separar(pares)
        return {"pares": len(pares), **{k: len(v) for k, v in s.items()}, **do_agente(s["achadas"])}

    fora = [par for par in agente if par not in uniao]
    desconhecidos = sorted({no[1:] for par in uniao for no in par if no not in hosts})
    contagens = {
        "cobertura": topologia["cobertura"],
        "referencia": {"ligacoes": len(linhas), "no_mesmo_host": no_mesmo_host, **bloco(uniao),
                       "hosts_desconhecidos": len(desconhecidos)},
        "por_origem": {origem: bloco(por_origem[origem]) for origem in sorted(por_origem)},
        "agente": {"pares": len(agente), **do_agente(agente),
                   "ligacoes_com_segmento": len(vizinhanca) - sum(map(len, agente.values())),
                   "pendentes": pendentes},
        "fora_da_referencia": {"pares": len(fora), **do_agente(fora)},
    }

    def nomes(par) -> list:
        return sorted(hosts[no]["nome"] if no in hosts else no[1:] for no in par)

    def do_par(par) -> dict:
        return {"par": nomes(par), "origens": sorted(o for o in por_origem if par in por_origem[o]),
                "referencia": [{hosts[no]["nome"] if no in hosts else no[1:]: porta for no, porta in e.items()}
                               for e in uniao[par]],
                "agente": agente.get(par, [])}

    s = separar(uniao)
    detalhes = {
        "_leia": "DADOS REAIS: nomes da rede. Não vai para repositório, chamado nem conversa.",
        "ausentes": [do_par(par) for par in s["ausentes"]],
        "portas_diferentes": [do_par(par) for par in s["com_portas_na_referencia"] if par not in s["portas_certas"]],
        "com_host_desconhecido": [do_par(par) for par in s["com_host_desconhecido"]],
        "hosts_desconhecidos": desconhecidos,
        "fora_da_referencia": [{"par": nomes(par), "agente": agente[par]} for par in fora],
    }
    return contagens, detalhes


def _do_funil() -> tuple[dict, int]:
    """O funil sobre a amostra ou o Zabbix do ambiente, sem memória e sem IA, como no relatório."""
    cfg = config.carregar()
    api = zabbix.Amostra(cfg.amostra) if cfg.amostra else zabbix.Zabbix(cfg.zabbix_url, cfg.zabbix_token, cfg.ca)
    leitura = zabbix.ler_estrutura(api, cfg)
    resultado = estado.calcular(correlacao.estruturar(leitura), leitura)
    return correlacao.topologia(resultado), len(resultado.pendentes)


def _do_agente(url: str) -> tuple[dict, None]:
    """`GET /api/v1/topologia` de um agente no ar: o que ele mostra, com memória, decisões e IA. A API não diz
    quantos casos ambíguos estão pendentes."""
    token = os.environ.get("AGENTE_TOKEN", "").strip()
    if not url.startswith(("http://", "https://")) or not token:
        raise ErroValidacao("--agente pede um endereço http:// ou https:// e a variável AGENTE_TOKEN")
    pedido = urllib.request.Request(url.rstrip("/") + "/api/v1/topologia", headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(pedido, timeout=zabbix.TEMPO_LIMITE_S) as resposta:
        topologia = json.load(resposta)
    if not isinstance(topologia, dict) or not {"cobertura", "nos", "ligacoes"} <= topologia.keys():
        raise ErroValidacao("a resposta do agente não é uma topologia")
    return topologia, None


def _em_repositorio(destino: Path) -> bool:
    return RAIZ in destino.parents or any((pasta / ".git").exists() for pasta in destino.parents)


def main(argv=None) -> int:
    opcoes = argparse.ArgumentParser(prog="python -m agente.validar", description="O agente contra uma referência "
                                     "de ligações. Imprime só contagens.")
    opcoes.add_argument("referencia", help='JSON {"ligacoes": [{"a", "b", "porta_a", "porta_b", "origem"}]}')
    opcoes.add_argument("--agente", metavar="URL", help="compara com um agente no ar (usa AGENTE_TOKEN), em vez de "
                        "rodar o funil sobre ZABBIX_AMOSTRA ou ZABBIX_URL")
    opcoes.add_argument("--detalhes", metavar="ARQUIVO", help="grava a lista com nomes; só fora de repositório")
    args = opcoes.parse_args(argv)
    destino = Path(args.detalhes).resolve() if args.detalhes else None
    if destino and _em_repositorio(destino):
        print("validar: --detalhes grava nomes reais da rede e não pode ficar dentro de um repositório",
              file=sys.stderr)
        return 2
    try:
        referencia = json.loads(Path(args.referencia).read_text(encoding="utf-8"))
        contagens, detalhes = comparar(referencia, *(_do_agente(args.agente) if args.agente else _do_funil()))
        if destino:
            with os.fdopen(os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                json.dump(detalhes, f, ensure_ascii=False, indent=1)
            print(f"validar: {destino} tem nomes reais da rede. Não vai para repositório, chamado nem conversa.",
                  file=sys.stderr)
    except (ErroValidacao, config.ErroConfig, zabbix.ErroZabbix, OSError, json.JSONDecodeError) as e:
        print(f"validar: {e}", file=sys.stderr)
        return 2
    print(json.dumps(contagens, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
