# Actions: Fundação e coleta

> Identificador: `001-fundacao-e-coleta`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/001-fundacao-e-coleta/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 14 |
| Paralelizáveis (`[//]`) | 8 |
| Maior cadeia de dependência | 5 |

## Fase 1, Preparação

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Criar `config.py`: dataclass lida do ambiente, com a tabela do roadmap | - | `[//]` | `agente/config.py` | 🟢 | `[ ]` |
| T002 | Criar `Dockerfile` (python:3.12-slim, usuário 10001, `HEALTHCHECK` em `/saude`) e o `.dockerignore` | - | `[//]` | `agente/Dockerfile` | 🟢 | `[ ]` |
| T003 | Criar `docker-compose.yml` e `.env.exemplo`, com `read_only`, volume `/dados` e porta 8090 presa a `127.0.0.1` por padrão | T002 | - | `docker-compose.yml` | 🟢 | `[ ]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T004 | Testar RD-04 a RD-10 com os casos da seção 7 do requirements (`unittest`) | - | `[//]` | `agente/tests/test_interfaces.py` | 🟢 | `[ ]` |
| T005 | Testar cliente: recusa método de escrita, lê a amostra, mantém última leitura boa em falha | - | `[//]` | `agente/tests/test_zabbix.py` | 🟢 | `[ ]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T006 | Criar o cliente JSON-RPC (`urllib`), a lista permitida e o modo amostra | T001, T005 | - | `agente/zabbix.py` | 🟢 | `[ ]` |
| T007 | Criar a normalização de porta, descrição, LAG e VLAN | T004 | `[//]` | `agente/interfaces.py` | 🟢 | `[ ]` |
| T008 | Criar leitura de estrutura e de estado, com os dois ritmos | T006, T007 | - | `agente/zabbix.py` | 🟢 | `[ ]` |
| T009 | Criar o servidor com `/saude`, autenticação e laço de leitura | T008 | - | `agente/servidor.py` | 🟢 | `[ ]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T010 | Criar `ship.sh`: testes → versão → `NOTAS.md` → commit → push `main` → tag → `gh release create --latest` | - | `[//]` | `scripts/ship.sh` | 🟢 | `[ ]` |
| T011 | Criar o workflow de imagem na tag `v*`, com `GITHUB_TOKEN` e `packages: write` | T002 | `[//]` | `.github/workflows/imagem.yml` | 🟢 | `[ ]` |
| T012 | Criar `agente/requirements-teste.txt` (`jsonschema`, `a2ui-core==0.10.0`) e somar ao CI o job que o instala e roda `python -m unittest`, sem exigir par no GitLab (ajustar `tools/check-ci.mjs` se reclamar) | T009 | - | `.github/workflows/gates.yml` | 🟡 | `[ ]` |
| T013 | Apontar o aviso de versão para `chicoIA/zabbix-topologia-viva` | - | `[//]` | `actions/NetworkTopologyUpdateCheck.php` | 🟢 | `[ ]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T014 | Escrever `agente/README.md`: subir em 5 linhas, tabela de variáveis, permissões do token | T009 | - | `agente/README.md` | 🟢 | `[ ]` |

## Notas de execução

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
