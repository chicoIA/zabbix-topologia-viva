# Actions: Escada de coleta

> Identificador: `004-escada-de-coleta`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/004-escada-de-coleta/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 10 |
| Paralelizáveis (`[//]`) | 4 |
| Maior cadeia de dependência | 4 |

## Fase 1, Preparação

Sem ações nesta fase.

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Testar a classificação com um caso por degrau | - | `[//]` | `agente/tests/test_coleta.py` | 🟢 | `[ ]` |
| T002 | Testar leitura de saídas SSH fictícias de MikroTik e Huawei | - | `[//]` | `agente/tests/test_ssh.py` | 🟡 | `[ ]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T003 | Criar a classificação em degraus | T001 | - | `agente/coleta.py` | 🟢 | `[ ]` |
| T004 | Criar os leitores SSH e ligar à fonte `ssh` | T002, T003 | - | `agente/coleta.py` | 🟡 | `[ ]` |
| T005 | Criar o template SNMP em YAML 7.0 | - | `[//]` | `templates/tv_vizinhanca_snmp.yaml` | 🟢 | `[ ]` |
| T006 | Criar o template SSH com macros `{$TV.SSH.USUARIO}`, `{$TV.SSH.SENHA}` (secreta) e `{$TV.SSH.COMANDO.*}` | - | `[//]` | `templates/tv_vizinhanca_ssh.yaml` | 🟡 | `[ ]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T007 | Criar a rota `GET /api/v1/coleta` | T003 | - | `agente/servidor.py` | 🟢 | `[ ]` |
| T008 | Mostrar a escada na página; criar `actions/TopologiaVivaColeta.php` (só Super Admin) e registrá-la no `manifest.json` | T007 | - | `assets/js/viva/escada.js` | 🟢 | `[ ]` |
| T009 | Importar os dois templates no Zabbix de teste em container e conferir | T005, T006 | - | `agente/tests/docker-compose.teste.yml` | 🟢 | `[ ]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T010 | Escrever `docs/COLETA.md`: passo a passo por fabricante | T004, T009 | - | `docs/COLETA.md` | 🟡 | `[ ]` |

## Notas de execução

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
