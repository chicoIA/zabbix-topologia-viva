# Roadmap: Mesa de investigação (A2UI)

> Identificador: `006-mesa-a2ui`
> Data: `2026-12-22`
> Requirements: `_reversa_forward/006-mesa-a2ui/requirements.md`

## 1. Resumo da abordagem

O agente responde a cada pedido com um array de envelopes A2UI. O navegador usa o renderizador oficial Lit, empacotado pelo esbuild que o projeto já tem. Sem streaming: cada ação é um POST, e a resposta traz as mudanças.

## 2. Princípios aplicados

Todos os de `.reversa/principles.md`. Nenhum conflito.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | A2UI 1.0 na mesa, Cytoscape no mapa | A2UI descreve formulários e cartões; não é motor de grafo com 300 nós e zoom | mapa inteiro em A2UI; nenhum A2UI | 🟢 |
| D-02 | Fixar `@a2ui/lit@0.17.2`, `@a2ui/web_core@0.19.0`, `lit@3.3.3`, `esbuild` herdado | combinação testada | faixas `^` | 🟢 |
| D-03 | **`zod` 4.6.7 com `zod` e `zod/v3` redirecionados no esbuild para `./node_modules/zod/v3/index.js`** (comando exato em `prova/package.json`) | o A2UI pede zod 4, mas lê estruturas do 3: sem o desvio, os dados viram `[object Object]` e os botões falham. Com o desvio, tudo funcionou e o `npm audit` fica limpo | seguir o README; fixar `zod` 3.25.76, que tem falha alta de consumo de memória | 🟢 |
| D-04 | HTTP com array JSON | SSE prenderia um processo do PHP-FPM por usuário; a especificação permite HTTP simples | SSE, WebSocket | 🟢 |
| D-05 | Sem renderizador de Markdown; textos pela propriedade `text` em componentes próprios | menos superfície de ataque | `@a2ui/markdown-it` | 🟢 |
| D-06 | Envelopes montados em Python puro, validados nos testes com `a2ui-core==0.10.0` | sem dependência em produção | `a2ui-agent-sdk` | 🟡 |
| D-07 | `--target=es2022` no pacote da mesa | classes do Lit | es2019 | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| A CSP do Zabbix permite script de mesma origem | a página herdada já funciona assim |

## 5. Delta arquitetural

| Componente | Tipo de mudança | Resumo |
|---|---|---|
| `agente/mesa.py` | componente-novo | superfícies e ações |
| `actions/TopologiaVivaMesa.php` | contrato-novo | portão de permissão |
| `assets/js/mesa/` | componente-novo | renderizador e catálogo |

### Ações aceitas

| `action.name` | `context` | Quem |
|---|---|---|
| `aceitar_ligacao`, `rejeitar_ligacao`, `pular_ligacao` | `{id}` | Super Admin |
| `resolver_conflito` | `{vencedora, perdedora}` | Super Admin |
| `aceitar_mapa` | `{id, nome}` | Super Admin |
| `salvar_mapa` (feature 010, RD-30) | `{nome, hosts, id?}` | Super Admin |
| `apagar_mapa` (feature 010, RD-30) | `{id}` | Super Admin |
| `abrir_dossie` | `{id}` | qualquer um que veja as duas pontas |

O campo `usuario` é escrito pelo PHP. Se vier do navegador, é descartado.

### Desenho dos componentes

- **`CartaoLigacao`**: as duas pontas como placas, com a porta em destaque e a linha entre elas no mesmo traço do mapa.
- **`BalancaDeProvas`**: provas de cada ponta em cada prato, com o peso da RD-14. Quem decide vê *por que* pende.
- **`MiniVizinhanca`**: desenho SVG de um salto, até 12 nós, com a ligação proposta tracejada.

### Regra de montagem

Propriedades próprias usam `CommonSchemas` de `@a2ui/web_core/v1_0`. Componente próprio exige `"@catalogId": "urn:topologia-viva:catalogo:v1"`. Precisa existir um componente com `"id": "root"`. As ações chegam por `surface.onAction.subscribe(...)`.

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| `npm audit` reprovar dependência nova | médio | médio | rodar `npm run ci:audit` na T001; se reprovar por transitiva sem correção, registrar em `NOTAS.md` |
| Atualização do A2UI quebrar o vínculo de dados | médio | alto | o teste de navegador da T011 confere texto e ação, não só presença |

## 10. Critério de pronto

Quem escreve entrega com os testes que rodam sem rede. O que exige Zabbix, Docker, navegador, Thinker ou publicação é conferido na bancada (`BANCADA.md`).

- [ ] cenários da seção 7 conferidos no navegador
- [x] pacote da mesa até 250 KB comprimido
- [x] página abre sem baixar a mesa

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-24 | Ações `salvar_mapa` e `apagar_mapa`, da feature 010 (RD-30); o contexto exato está no `catalogo.md`, seção 6 | agente-python |
