# Actions: Investigador de IA

> Identificador: `005-investigador-ia`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/005-investigador-ia/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 14 |
| Paralelizáveis (`[//]`) | 5 |
| Maior cadeia de dependência | 6 |

## Fase 1, Preparação

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Escrever o prompt e os esquemas de resposta | - | `[//]` | `agente/prompts/investigador.md` | 🟢 | `[ ]` |
| T002 | Somar as variáveis `IA_*` à configuração | - | `[//]` | `agente/config.py` | 🟢 | `[ ]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T003 | Testar higienização e validador: nome de cliente, host fora do caso, prova inventada, teto | - | `[//]` | `agente/tests/test_investigador.py` | 🟢 | `[ ]` |
| T004 | Testar o laço contra um servidor falso local: sucesso, ferramenta inválida, limite, 429, `tools` recusado | - | `[//]` | `agente/tests/test_ia.py` | 🟢 | `[ ]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T005 | Criar o provedor compatível com OpenAI, com `tools` | T002, T004 | - | `agente/ia.py` | 🟢 | `[ ]` |
| T006 | Criar os provedores por CLI | T005 | - | `agente/ia.py` | 🟡 | `[ ]` |
| T007 | Criar a montagem do caso, a higienização e as ferramentas | T003 | - | `agente/investigador.py` | 🟢 | `[ ]` |
| T008 | Criar o validador e a gravação de propostas e cache | T007 | - | `agente/investigador.py` | 🟢 | `[ ]` |
| T009 | Criar a fila e os limites | T008 | - | `agente/investigador.py` | 🟢 | `[ ]` |
| T010 | Criar nome e recorte de mapas | T008 | - | `agente/investigador.py` | 🟢 | `[ ]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T011 | Rodar o investigador em linha de execução própria, após o ciclo de estrutura, sem atrasar o estado | T005, T009 | - | `agente/servidor.py` | 🟢 | `[ ]` |
| T012 | Criar o alvo `cli` no Dockerfile e publicar `-cli` no workflow | T006 | `[//]` | `agente/Dockerfile` | 🟡 | `[ ]` |
| T013 | Rodar com o Thinker real sobre 10 casos e registrar acertos, sem nomes | T011 | - | `NOTAS.md` | 🟡 | `[ ]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T014 | Somar a `/saude` e ao log: casos, propostas, descartadas, tokens | T011 | - | `agente/servidor.py` | 🟢 | `[ ]` |

## Notas de execução

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
