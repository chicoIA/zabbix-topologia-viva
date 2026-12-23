# SPDX-License-Identifier: AGPL-3.0-or-later
"""`python -m agente.relatorio`: cobertura e contagem por fonte da rede que o agente enxerga.
Só números, sem nomes."""
import sys
from collections import Counter

from . import config, correlacao, estado, zabbix


def resumo(resultado) -> dict:
    """As contagens de um resultado. É o que vai para o log de cada ciclo e para o relatório."""
    ligacoes = resultado.ligacoes
    por_fonte = Counter(fonte for ligacao in ligacoes for fonte in {p["fonte"] for p in ligacao["provas"]})
    return {
        **resultado.cobertura,
        "ligacoes": len(ligacoes),
        "por_fonte": dict(sorted(por_fonte.items())),
        "por_veredito": dict(sorted(Counter(ligacao["veredito"] for ligacao in ligacoes).items())),
        "por_estado": dict(sorted(Counter(ligacao["estado"] for ligacao in ligacoes).items())),
        "conflitos": sum(ligacao["conflito"] for ligacao in ligacoes),
        "epicentros": sum(ligacao["epicentro"] for ligacao in ligacoes),
        "segmentos": sum(no["tipo"] == "segmento" for no in resultado.nos),
        "mapas": len(resultado.mapas),
        "pendentes": len(resultado.pendentes),
    }


def texto(r: dict) -> str:
    def lista(contagem: dict) -> str:
        return ", ".join(f"{chave} {n}" for chave, n in contagem.items()) or "nenhuma"

    parte = 100 * r["com_vizinhanca"] / r["hosts"] if r["hosts"] else 0.0
    return "\n".join((
        "Topologia Viva: relatório da rede lida agora (sem memória e sem nomes)",
        f"hosts: {r['hosts']}",
        f"com vizinhança: {r['com_vizinhanca']} ({parte:.1f}%)",
        f"só gerência: {r['so_gerencia']}",
        f"ligações: {r['ligacoes']}",
        f"  por fonte: {lista(r['por_fonte'])}",
        f"  por veredito: {lista(r['por_veredito'])}",
        f"  por estado: {lista(r['por_estado'])}",
        f"conflitos: {r['conflitos']}",
        f"epicentros: {r['epicentros']}",
        f"segmentos: {r['segmentos']}",
        f"mapas: {r['mapas']}",
        f"casos ambíguos pendentes: {r['pendentes']}",
    ))


def main() -> int:
    try:
        cfg = config.carregar()
        api = zabbix.Amostra(cfg.amostra) if cfg.amostra else zabbix.Zabbix(cfg.zabbix_url, cfg.zabbix_token, cfg.ca)
        leitura = zabbix.ler_estrutura(api, cfg)
    except (config.ErroConfig, zabbix.ErroZabbix, OSError, ValueError) as e:
        print(f"relatório: {e}", file=sys.stderr)
        return 2
    print(texto(resumo(estado.calcular(correlacao.estruturar(leitura), leitura))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
