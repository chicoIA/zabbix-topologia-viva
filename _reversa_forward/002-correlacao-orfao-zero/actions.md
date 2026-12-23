# Actions: Correlação e órfão zero

> Identificador: `002-correlacao-orfao-zero`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/002-correlacao-orfao-zero/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 15 |
| Paralelizáveis (`[//]`) | 4 |
| Maior cadeia de dependência | 10 |

## Fase 1, Preparação

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Criar tabelas `ligacao_vista`, `decisao` e `cache_ia` com `CREATE TABLE IF NOT EXISTS` | - | `[//]` | `agente/banco.py` | 🟢 | `[ ]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T002 | Escrever o teste do gabarito e a validação estrutural do contrato (`jsonschema` só como dependência de teste) | - | `[//]` | `agente/tests/test_gabarito.py` | 🟢 | `[ ]` |
| T003 | Escrever testes de vazio, ambíguo, cego, memória, rejeição, CDP, BGP e `nt:uplink` | - | `[//]` | `agente/tests/test_correlacao.py` | 🟢 | `[ ]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T004 | Criar índice de nomes e o casamento RD-01 a RD-03 | - | `[//]` | `agente/provas.py` | 🟢 | `[ ]` |
| T005 | Extrair provas LLDP (walk e itens), CDP e rádio, com segmento | T004 | - | `agente/provas.py` | 🟢 | `[ ]` |
| T006 | Extrair provas de mapa, par PTP, descrição, tag e roteamento | T005 | - | `agente/provas.py` | 🟢 | `[ ]` |
| T007 | Juntar provas: confiança, conflito, LAG e identificador | T006 | - | `agente/correlacao.py` | 🟢 | `[ ]` |
| T008 | Aninhar VLAN e tratar VLAN com destino diferente (RD-13) | T007 | - | `agente/correlacao.py` | 🟢 | `[ ]` |
| T009 | Guardar provas com `visto_em`, devolvê-las ao funil antes da junção (RD-20) e aplicar decisões (RD-28) | T001, T008 | - | `agente/correlacao.py` | 🟢 | `[ ]` |
| T010 | Garantir órfão zero e a cobertura, depois de memória e VLAN | T009 | - | `agente/correlacao.py` | 🟢 | `[ ]` |
| T011 | Calcular estados, epicentro e sombra | T010 | - | `agente/estado.py` | 🟢 | `[ ]` |
| T012 | Montar a lista de mapas | T010 | - | `agente/correlacao.py` | 🟡 | `[ ]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T013 | Ligar tudo ao laço: estrutura refaz ligações, estado só recalcula estados | T011, T012 | - | `agente/servidor.py` | 🟢 | `[ ]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T014 | Registrar por ciclo uma linha: hosts, cobertura, ligações por fonte, conflitos, duração | T013 | - | `agente/servidor.py` | 🟢 | `[ ]` |
| T015 | Criar `python -m agente.relatorio`: cobertura e contagem por fonte, sem nomes | T013 | - | `agente/relatorio.py` | 🟢 | `[ ]` |

## Notas de execução

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
