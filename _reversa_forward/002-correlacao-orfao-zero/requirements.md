# Requirements: Correlação e órfão zero

> Identificador: `002-correlacao-orfao-zero`
> Data: `2026-12-22`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

Transforma dados limpos em ligações com provas, veredito e estado. Ao fim desta feature, todo host tem ligação, e o sistema já sabe dizer onde está o epicentro, sem IA.

## 2. Contexto a partir do legado

| Fonte | Trecho relevante | Confidência |
|---|---|---|
| `_reversa_sdd/domain.md` RD-01 a RD-30 | todas as regras | 🟢 |
| `agente/tests/fixtures/gabarito.json` | resultado esperado | 🟢 |
| `topology/LldpEdgeBuilder.php` | casos de borda de LLDP já conhecidos | 🟢 |

## 3. Personas e cenários de uso

| Persona | Objetivo | Cenário-chave |
|---|---|---|
| Operador de NOC | achar a causa | tela aberta durante um incidente |
| Engenheiro de rede | confiar no mapa | pergunta por que o sistema acha que A liga em B |

## 4. Regras de negócio

Valem as regras `RD-nn` de `_reversa_sdd/domain.md`, citadas em cada requisito.

## 5. Requisitos Funcionais

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Extrair provas de cada fonte da RD-14 presente nos dados | Must | cada fonte tem ao menos um caso na amostra ou em teste próprio | 🟢 |
| RF-02 | Ler os `walk` LLDP dos itens `tv.lldp.rem.walk` e `tv.lldp.loc.walk` e os itens `lldpRem*` do template herdado | Must | nas duas formas, sai a mesma ligação | 🟢 |
| RF-03 | Juntar provas e calcular confiança e veredito (RD-15) | Must | confianças do gabarito, exatas | 🟢 |
| RF-04 | Marcar conflito sem esconder nenhum lado (RD-17) | Must | as duas ligações de `gigabit-ethernet-1/1/5` saem com `conflito: true` | 🟢 |
| RF-05 | Criar segmento compartilhado (RD-18) | Must | `segmento:101:sfp-sfpplus1` com `nao_monitorados: 2` | 🟢 |
| RF-06 | Aninhar VLAN na porta (RD-10 a RD-13) | Must | 803 medido, 807 inferido | 🟢 |
| RF-07 | Garantir órfão zero (RD-21) | Must | `cobertura` = 14 / 12 / 2 | 🟢 |
| RF-08 | Calcular estado, epicentro, sombra e cego (RD-22 a RD-25) | Must | estados do gabarito | 🟢 |
| RF-09 | Lembrar ligações por 7 dias (RD-20) | Must | apagar o item LLDP da amostra mantém a ligação; após 7 dias simulados ela some | 🟢 |
| RF-10 | Guardar decisões humanas (RD-28) | Should | rejeitada não volta no ciclo seguinte | 🟢 |
| RF-11 | Gerar mapas só com motivo (RD-30): um por mapa do Zabbix, um por nome na tag `tv:mapa` posta no cadastro dos hosts, e os que uma pessoa cria na página ou aceita na mesa (feature 010) | Must | a lista só traz as origens `zabbix`, `tag`, `manual` e `ia`; nenhum mapa é criado sozinho, e o host fora de todos continua no mapa `todos` | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Justificativa | Confidência |
|---|---|---|---|
| Desempenho | 1.400 hosts e 30 mil portas em até 10 s | ciclo de 60 s | 🟡 |
| Determinismo | mesma entrada, mesma saída, na mesma ordem | ids e comparação estáveis | 🟢 |

## 7. Critérios de Aceitação

```gherkin
Cenário: gabarito completo
  Dado "zabbix-amostra.json" e o relógio igual a "agora"
  Quando a correlação roda sem IA
  Então o conjunto de ligações é igual ao de "gabarito.json", comparando "fontes" com o conjunto de prova.fonte
  E a resposta valida contra "topologia.schema.json"
  E nenhum texto de "nao_vaza" aparece na resposta

Cenário: LLDP vazio
  Dado um host cujo walk LLDP voltou vazio e que tinha ligação ontem
  Então a ligação continua

Cenário: proxy fora do ar
  Dado que o proxy do host está offline e o último ping era 1
  Então o host está "cego" e a ligação não é epicentro

Cenário: nome ambíguo
  Dado dois hosts com núcleo terminando em "POP-UNIAO"
  Quando uma descrição cita "POP-UNIAO"
  Então nenhuma ligação é criada e o caso fica pendente para o investigador
```

## 8. Prioridade MoSCoW

Ver a coluna Prioridade da seção 5.

## 9. Esclarecimentos

> Entrevista única feita com o mantenedor em 2026-12-22. As decisões estão em `CLAUDE.md` e no `roadmap.md`.

## 10. Lacunas

- 🟡 A qualidade da detecção de comunidades só se mede com dados reais. Começar simples. Desde a RD-30 a comunidade não vira mapa: é só de onde o investigador tira a sugestão de recorte (005, RF-09).

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-24 | RF-11 reescrito: mapa só com motivo (RD-30, feature 010). Antes, um mapa por comunidade e todo host em ao menos um | agente-python |
