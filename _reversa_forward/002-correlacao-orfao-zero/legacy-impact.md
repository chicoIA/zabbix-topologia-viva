# Legacy impact: Correlação e órfão zero

> Identificador: `002-correlacao-orfao-zero`
> Data: `2026-12-23`
> Política de edição no momento da execução: `allowLegacyEdits: true`, `allowedPaths: []` (projeto inteiro liberado)

## Arquivos afetados

| Arquivo afetado | Componente | Tipo | Severidade | Justificativa |
|---|---|---|---|---|
| `agente/provas.py`, `correlacao.py`, `estado.py`, `banco.py`, `relatorio.py` | Agente (`architecture.md` §3) | componente-novo | HIGH | núcleo do produto: provas, ligações, veredito, estado, memória e decisões |
| `agente/servidor.py`, `agente/zabbix.py` | Agente | regra-nova | MEDIUM | o laço passa a rodar o funil depois de cada leitura boa |
| `agente/interfaces.py` | Agente | regra-nova | LOW | `SEM_PORTA` e `parece_porta` |
| `agente/tests/test_gabarito.py`, `test_correlacao.py` | Agente | componente-novo | LOW | 80 testes, sem rede |
| `_reversa_sdd/domain.md` | Domínio | regra-alterada | MEDIUM | oito regras ganharam a frase que faltava (ver "Modificadas") |

## Diff conceitual

**Agente.** O processo deixa de só ler e passa a concluir. Cada leitura boa vira provas, as provas viram ligações com confiança e veredito, e o estado diz onde está o epicentro. As provas `lldp`, `cdp`, `ssh` e `radio` ficam 7 dias em SQLite. Nada do módulo PHP herdado foi tocado.

## Preservadas

- Todas as peças de `architecture.md` §1.
- RD-01, RD-03 a RD-10, RD-12, RD-15, RD-16, RD-19, RD-21 a RD-25 e RD-27 a RD-29, como escritas.

## Modificadas

A revisão adversarial mostrou casos que o texto não cobria. O sentido das regras não mudou; cada uma ganhou a frase que faltava:

- **RD-02:** o limite de 4 letras vale para núcleo e sufixo; nome exato e IP casam com qualquer tamanho.
- **RD-11:** a VLAN pode citar o nome de qualquer porta do host, inteiro e entre separadores.
- **RD-13:** prova virtual com porta fica em ligação própria.
- **RD-14:** como a sessão de roteamento caída usa a memória.
- **RD-17:** a ligação da porta com o próprio segmento não conta como conflito.
- **RD-18:** interface VLAN não vira segmento; o próprio host não é vizinho; nome ambíguo não soma em `nao_monitorados`.
- **RD-20:** a porta é reconhecida pelo número, e qualquer anúncio de hoje descarta a lembrança.
- **RD-26:** porta remota anunciada e rótulo de mapa só entram com forma de porta.
