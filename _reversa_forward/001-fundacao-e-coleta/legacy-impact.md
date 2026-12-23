# Legacy impact: Fundação e coleta

> Identificador: `001-fundacao-e-coleta`
> Data: `2026-12-23`
> Política de edição no momento da execução: `allowLegacyEdits: true`, `allowedPaths: []` (projeto inteiro liberado)

## Arquivos afetados

| Arquivo afetado | Componente | Tipo | Severidade | Justificativa |
|---|---|---|---|---|
| `agente/config.py`, `zabbix.py`, `interfaces.py`, `servidor.py` | Agente (`architecture.md` §3) | componente-novo | MEDIUM | processo que lê o Zabbix e responde `/saude` |
| `agente/tests/test_*.py` | Agente | componente-novo | LOW | testes sem rede, com a amostra |
| `agente/Dockerfile`, `agente/.dockerignore`, `docker-compose.yml`, `.env.exemplo` | Agente | componente-novo | LOW | container sem root, raiz somente leitura |
| `scripts/ship.sh` | Empacotamento | componente-novo | MEDIUM | publicação em um comando; mexe em `manifest.json`, `package.json` e no lock |
| `.github/workflows/imagem.yml` | Portões de CI | componente-novo | LOW | imagem no GHCR a cada tag `v*` |
| `.github/workflows/gates.yml` | Portões de CI | regra-nova | LOW | job `agente` roda o `unittest`; os jobs herdados não mudaram |
| `actions/NetworkTopologyUpdateCheck.php` | Aviso de versão | regra-alterada | LOW | consulta as releases de `chicoIA/zabbix-topologia-viva` |
| `_reversa_sdd/domain.md` | Domínio | regra-alterada | LOW | RD-09: `lo*` virou `lo` e `lo<n>` |

## Diff conceitual

**Agente.** Não existia. Agora há um processo Python que lê hosts, mapas, proxies, problemas e itens de vizinhança por `*.get`, guarda a última leitura boa em memória e a renova em dois ritmos (15 min e 60 s). Ele ainda não calcula topologia: isso é da 002.

**Aviso de versão.** A action continua igual em comportamento (só Super Admin, só a pedido, sem seguir redirecionamento). Mudou o repositório consultado, do projeto de base para este fork.

**Portões de CI.** O `gates.yml` ganhou um job. Nenhum portão herdado foi alterado, e o `.gitlab-ci.yml` ficou como estava.

**Empacotamento.** O `deploy.sh` não mudou: `agente`, `scripts`, `docker-compose.yml` e `.env*` já estavam na lista de exclusão. O `ci:package` confirma 202 arquivos no pacote, nenhum do agente.

## Preservadas

- Todas as peças da tabela "O que existe" de `architecture.md` §1, exceto o aviso de versão: actions, `SharedConfig`, CSRF, ordem de carga do Cytoscape, `VlanParser`, `LldpEdgeBuilder`, `deploy.sh`.
- RD-01 a RD-08 e RD-10 a RD-29, como escritas.

## Modificadas

- **Aviso de versão** (`architecture.md` §1): aponta para este repositório.
- **RD-09** (`domain.md`): `lo` passa a ser exato (`lo`, `lo<n>`), sem diferenciar maiúsculas, para não esconder porta de nome livre que comece com "lo".
