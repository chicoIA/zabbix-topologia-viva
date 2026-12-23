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
| T001 | Criar `config.py`: dataclass lida do ambiente, com a tabela do roadmap | - | `[//]` | `agente/config.py` | 🟢 | `[X]` |
| T002 | Criar `Dockerfile` (python:3.12-slim, usuário 10001, `HEALTHCHECK` em `/saude`) e o `.dockerignore` | - | `[//]` | `agente/Dockerfile` | 🟢 | `[X]` |
| T003 | Criar `docker-compose.yml` e `.env.exemplo`, com `read_only`, volume `/dados` e porta 8090 presa a `127.0.0.1` por padrão | T002 | - | `docker-compose.yml` | 🟢 | `[X]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T004 | Testar RD-04 a RD-10 com os casos da seção 7 do requirements (`unittest`) | - | `[//]` | `agente/tests/test_interfaces.py` | 🟢 | `[X]` |
| T005 | Testar cliente: recusa método de escrita, lê a amostra, mantém última leitura boa em falha | - | `[//]` | `agente/tests/test_zabbix.py` | 🟢 | `[X]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T006 | Criar o cliente JSON-RPC (`urllib`), a lista permitida e o modo amostra | T001, T005 | - | `agente/zabbix.py` | 🟢 | `[X]` |
| T007 | Criar a normalização de porta, descrição, LAG e VLAN | T004 | `[//]` | `agente/interfaces.py` | 🟢 | `[X]` |
| T008 | Criar leitura de estrutura e de estado, com os dois ritmos | T006, T007 | - | `agente/zabbix.py` | 🟢 | `[X]` |
| T009 | Criar o servidor com `/saude`, autenticação e laço de leitura | T008 | - | `agente/servidor.py` | 🟢 | `[X]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T010 | Criar `ship.sh`: testes → versão → `NOTAS.md` → commit → push `main` → tag → `gh release create --latest` | - | `[//]` | `scripts/ship.sh` | 🟢 | `[X]` |
| T011 | Criar o workflow de imagem na tag `v*`, com `GITHUB_TOKEN` e `packages: write` | T002 | `[//]` | `.github/workflows/imagem.yml` | 🟢 | `[X]` |
| T012 | Criar `agente/requirements-teste.txt` (`jsonschema`, `a2ui-core==0.10.0`) e somar ao CI o job que o instala e roda `python -m unittest`, sem exigir par no GitLab (ajustar `tools/check-ci.mjs` se reclamar) | T009 | - | `.github/workflows/gates.yml` | 🟡 | `[X]` |
| T013 | Apontar o aviso de versão para `chicoIA/zabbix-topologia-viva` | - | `[//]` | `actions/NetworkTopologyUpdateCheck.php` | 🟢 | `[X]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T014 | Escrever `agente/README.md`: subir em 5 linhas, tabela de variáveis, permissões do token | T009 | - | `agente/README.md` | 🟢 | `[X]` |

## Notas de execução

- 2026-12-23: as 14 ações foram executadas na branch `codigo/001-fundacao-e-coleta`. Docker, Zabbix real e a publicação da `v6.0.0` ficam com a bancada.
- T004 e T005 ganharam um terceiro arquivo, `agente/tests/test_servidor.py`, para configuração, `/saude` e autenticação.
- T012: o `tools/check-ci.mjs` não reclamou do job só no GitHub; não foi preciso alterá-lo.
- RD-09 foi corrigida em `_reversa_sdd/domain.md`: `lo*` virou `lo` e `lo<n>`.
- **Revisão do produto, T010:** o `ship.sh` procurava os testes de JS em `assets/js`, onde não há nenhum, e publicava sem rodá-los. Agora roda `npm run ci:viva` e `npm run ci:eslint` antes do build. `tools/testes/ship.test.mjs` roda o script de verdade em um repositório descartável, com `gh`, `npm run` e o Python trocados por dublês: confere a ordem dos passos, a `6.0.0` nos três arquivos, `NOTAS.md`, a tag na origem e que, com os testes de JS vermelhos, nada é publicado. O script entrou no `shellcheck` (`scripts/*.sh` em `package.json`, `gates.yml` e `.gitlab-ci.yml`) e passa. PHP e `ci:xss` continuam com o CI, como no roadmap.
- **Revisão do produto, T002:** o `.dockerignore` só barrava `__pycache__` e `*.pyc` na raiz do contexto; o build local levava para a imagem os `.pyc` de `tests/`, entre eles o do `preparar_zabbix.py`. Passou a `**/__pycache__` e `**/*.pyc`. Conferido com `docker build agente`: nenhum `.pyc` na imagem.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-23 | 14 ações concluídas | reversa-coding |
| 2026-12-23 | Revisão do produto: `ship.sh` roda os testes de JS e ganhou teste e `shellcheck`; `.dockerignore` barra `.pyc` em qualquer pasta | rede |
