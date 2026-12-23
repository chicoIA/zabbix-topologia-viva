# Actions: Mesa de investigação (A2UI)

> Identificador: `006-mesa-a2ui`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/006-mesa-a2ui/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 12 |
| Paralelizáveis (`[//]`) | 4 |
| Maior cadeia de dependência | 5 |

## Fase 1, Preparação

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Instalar as dependências fixadas, o desvio de `zod` da D-03 e o script `build:mesa` → `assets/js/dist/nt-mesa.js` | - | - | `package.json` | 🟢 | `[ ]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T002 | Testar superfícies: validação A2UI, próxima da fila, decisão repetida, `usuario.hosts` respeitado em `MiniVizinhanca`, texto malicioso como dado | - | `[//]` | `agente/tests/test_mesa.py` | 🟢 | `[ ]` |
| T003 | Testar o portão: perfil, CSRF, ação desconhecida, ligação invisível | - | `[//]` | `tests/PortaoMesaTest.php` | 🟢 | `[ ]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T004 | Criar as superfícies `dossie`, `fila` e `conflito` e as ações | T002 | - | `agente/mesa.py` | 🟢 | `[ ]` |
| T005 | Criar as superfícies `escada` e `mapas` | T004 | - | `agente/mesa.py` | 🟢 | `[ ]` |
| T006 | Criar a rota `POST /api/v1/a2ui` | T004 | - | `agente/servidor.py` | 🟢 | `[ ]` |
| T007 | Criar a action do portão, com lista fechada de ações e superfícies e envio de `usuario.hosts`, e registrá-la no `manifest.json` | T003 | `[//]` | `actions/TopologiaVivaMesa.php` | 🟢 | `[ ]` |
| T008 | Criar o catálogo e os três componentes, a partir da `prova/` | T001 | - | `assets/js/mesa/catalogo.js` | 🟢 | `[ ]` |
| T009 | Criar o painel: carga sob demanda, envio de ações, atalhos e eventos com o mapa | T008 | - | `assets/js/mesa/principal.js` | 🟢 | `[ ]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T010 | Ligar mapa e mesa: clicar na linha abre o dossiê, o cartão acende a linha | T006, T007, T009 | - | `assets/js/viva/principal.js` | 🟢 | `[ ]` |
| T011 | Conferir no navegador os cenários da seção 7, com a amostra | T010 | - | `agente/tests/docker-compose.teste.yml` | 🟢 | `[ ]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T012 | Somar as licenças novas | T001 | `[//]` | `THIRD-PARTY-LICENSES.md` | 🟢 | `[ ]` |

## Notas de execução

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
