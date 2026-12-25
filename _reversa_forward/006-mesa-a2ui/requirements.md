# Requirements: Mesa de investigação (A2UI)

> Identificador: `006-mesa-a2ui`
> Data: `2026-12-22`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

Um painel ao lado do mapa em que o agente monta a própria interface, em A2UI 1.0: apresenta o caso, mostra as provas dos dois lados e pede uma decisão. O mapa continua em Cytoscape.

## 2. Contexto a partir do legado

| Fonte | Trecho relevante | Confidência |
|---|---|---|
| https://a2ui.org/specification/v1.0-a2ui/ | especificação 1.0, vigente | 🟢 |
| `_reversa_forward/006-mesa-a2ui/prova/` | prova executada no navegador em 2026-12-22 | 🟢 |
| `_reversa_sdd/contratos/http-agente.md` | rota `POST /api/v1/a2ui` | 🟢 |

## 3. Personas e cenários de uso

| Persona | Objetivo | Cenário-chave |
|---|---|---|
| Super Admin | decidir rápido | passa por 20 propostas em poucos minutos, com o mapa ao lado |
| Operador de NOC | achar a causa | tela aberta durante um incidente |

## 4. Regras de negócio

Valem as regras `RD-nn` de `_reversa_sdd/domain.md`, citadas em cada requisito.

## 5. Requisitos Funcionais

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Superfície `dossie`: a ligação explicada | Must | substitui o dossiê simples da 003 quando a mesa está aberta | 🟢 |
| RF-02 | Superfície `fila`: uma proposta por vez, com **Aceitar**, **Rejeitar** e **Pular** | Must | decisão vale no ciclo seguinte e fica com autor e hora | 🟢 |
| RF-03 | Superfície `conflito`: as duas versões da mesma porta, lado a lado | Must | escolher uma rejeita a outra | 🟢 |
| RF-04 | Superfície `escada`: degraus de coleta | Should | usa os dados da 004 | 🟢 |
| RF-05 | Superfície `mapas`: recortes sugeridos pela IA, para aceitar ou renomear; e, desde a feature 010 (RD-30), os mapas guardados (criados na página e aceitos), cada um com **Apagar** | Should | aceito aparece no seletor; apagado sai dele | 🟢 |
| RF-06 | Componentes próprios: `CartaoLigacao`, `BalancaDeProvas`, `MiniVizinhanca` | Must | catálogo `urn:topologia-viva:catalogo:v1` | 🟢 |
| RF-07 | Mapa e mesa conversam: passar o mouse no cartão acende a linha | Must | evento local, sem ir ao agente | 🟢 |
| RF-08 | Só Super Admin decide; usuário comum abre apenas `dossie` de ligação cujas duas pontas ele enxerga | Must | conferido no PHP antes de repassar; o agente recebe `usuario.hosts` e não cita host fora dela | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Justificativa | Confidência |
|---|---|---|---|
| Peso | a mesa só carrega ao abrir; até 250 KB comprimida | medido: 148 KB só com o renderizador e um componente | 🟢 |
| Segurança | a IA **não** gera A2UI; quem monta é código do agente, e textos da IA entram só como valor de dado | evita interface forjada | 🟢 |
| Acessibilidade | decisão por teclado: `A` aceita, `R` rejeita, `P` pula; foco volta ao cartão seguinte | uso repetitivo | 🟢 |

## 7. Critérios de Aceitação

```gherkin
Cenário: aceitar uma proposta
  Dado a superfície "fila" com a proposta lig:abc
  Quando o Super Admin aciona "Aceitar"
  Então o PHP confere CSRF e perfil, repassa a ação, e o agente grava a decisão com o id do usuário
  E a resposta traz a próxima proposta
  E no ciclo seguinte a ligação tem confiança 100

Cenário: ação forjada
  Dado um usuário comum que envia a ação "aceitar_ligacao" direto à rota do PHP
  Então recebe 403 e o agente não é chamado

Cenário: ligação já decidida em outra tela
  Então a resposta explica e mostra a próxima, sem erro

Cenário: motivo com marcação maliciosa
  Dado um motivo da IA contendo "<img onerror=...>" ou um link
  Então aparece como texto puro
```

## 8. Prioridade MoSCoW

Ver a coluna Prioridade da seção 5.

## 9. Esclarecimentos

> Entrevista única feita com o mantenedor em 2026-12-22. As decisões estão em `CLAUDE.md` e no `roadmap.md`.

## 10. Lacunas

- 🟡 `@a2ui/*` ainda está em 0.x: fixar versões exatas.

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-24 | RF-05 soma a lista dos mapas guardados e o botão de apagar (feature 010, RD-30) | agente-python |
