# Actions: Mapa vivo

> Identificador: `003-mapa-vivo`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/003-mapa-vivo/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 17 |
| Paralelizáveis (`[//]`) | 7 |
| Maior cadeia de dependência | 5 |

## Fase 1, Preparação

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Registrar actions e o item de menu | - | `[//]` | `manifest.json` | 🟢 | `[ ]` |
| T002 | Somar `build:viva` (entrada `assets/js/viva/principal.js` → `assets/js/dist/nt-viva.js`) ao script `build` | - | `[//]` | `package.json` | 🟢 | `[ ]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T003 | Testar o filtro no estilo `tests/*Test.php`: host oculto, segmento, proxy, cobertura e lista de mapas | - | `[//]` | `tests/FiltroPermissaoTest.php` | 🟢 | `[ ]` |
| T004 | Testar agrupamento de incidentes e diferença de estado; criar o script `ci:viva` (`node --test tools/testes/`) e somá-lo ao CI | - | `[//]` | `tools/testes/incidentes.test.mjs` | 🟢 | `[ ]` |
| T005 | Testar rotas do agente com a amostra: autenticação, recorte com vizinhos, saltos | - | `[//]` | `agente/tests/test_servidor.py` | 🟢 | `[ ]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T006 | Criar rotas `topologia`, `vizinhanca`, `mapas` e `ligacao` | T005 | - | `agente/servidor.py` | 🟢 | `[ ]` |
| T007 | Criar o cliente HTTP do agente | - | `[//]` | `topology/ClienteAgente.php` | 🟢 | `[ ]` |
| T008 | Criar o filtro de permissão, puro, sem API dentro | T003 | `[//]` | `topology/FiltroPermissao.php` | 🟢 | `[ ]` |
| T009 | Criar a action de dados: valida entrada, busca, filtra, responde | T007, T008 | - | `actions/TopologiaVivaDados.php` | 🟢 | `[ ]` |
| T010 | Criar action e formulário de configuração, com teste de conexão em `/saude` | T007 | - | `actions/TopologiaVivaConfig.php` | 🟢 | `[ ]` |
| T011 | Criar a página | T001 | - | `actions/TopologiaVivaView.php` | 🟢 | `[ ]` |
| T012 | Criar a view com a ordem de carga do Cytoscape e o objeto de configuração em JSON seguro | T011 | - | `views/topologia.viva.view.php` | 🟢 | `[ ]` |
| T013 | Criar `incidentes.js` (testado na T004) e converter a resposta em elementos compostos, aplicando só diferenças | T002, T004 | - | `assets/js/viva/grafo.js` | 🟢 | `[ ]` |
| T014 | Criar o estilo: camadas, estados, níveis de zoom | T013 | - | `assets/js/viva/estilo.js` | 🟢 | `[ ]` |
| T015 | Criar a faixa de incidentes, seletor, busca e dossiê | T013 | - | `assets/js/viva/principal.js` | 🟢 | `[ ]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T016 | Subir Zabbix 7.0 em containers, com o módulo montado e o agente em modo amostra, e conferir os cenários da seção 7 no navegador | T006, T009, T010, T012, T014, T015 | - | `agente/tests/docker-compose.teste.yml` | 🟢 | `[ ]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T017 | Registrar capturas claro e escuro, com a amostra, no README | T016 | - | `README.md` | 🟢 | `[ ]` |

## Notas de execução

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
