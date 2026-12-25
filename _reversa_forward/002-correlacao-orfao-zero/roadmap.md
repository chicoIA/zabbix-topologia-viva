# Roadmap: Correlação e órfão zero

> Identificador: `002-correlacao-orfao-zero`
> Data: `2026-12-22`
> Requirements: `_reversa_forward/002-correlacao-orfao-zero/requirements.md`

## 1. Resumo da abordagem

Funil em linha reta, com funções puras: `provas(dados)` → `ligar(provas)` → `estado(ligacoes, dados)`. O SQLite entra só nas pontas: memória e decisões. A amostra e o gabarito são o teste principal.

## 2. Princípios aplicados

Todos os de `.reversa/principles.md`. Nenhum conflito.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | Índice de nomes por núcleo e por sufixo, montado uma vez por ciclo | casar 30 mil descrições com 1.400 hosts sem comparação total | similaridade textual | 🟢 |
| D-02 | Sem casamento aproximado (fuzzy). Em 2026-12-23 a RD-02 ganhou o degrau do prefixo numérico, medido no piloto: aceita palavras diferentes só dentro do mesmo prefixo e não compara semelhança de texto | `POP-NORTE-05` e `POP-NORTE-06` são lugares diferentes | Levenshtein | 🟢 |
| D-03 | SQLite pelo módulo `sqlite3` | um arquivo no volume | PostgreSQL, JSON em disco | 🟢 |
| D-04 | Comunidades por propagação de rótulos com ordem fixa, máximo de 60 hosts; acima disso, corta por salto. Só entre os hosts com vizinhança que não estão em mapa do Zabbix nem de tag, e só as de dois hosts ou mais. **Não viram mapa** (RD-30): ficam em `comunidades`, fora de `mapas`, e são só candidatas a recorte para o investigador (005, RF-09) | cerca de 30 linhas, sem dependência; e o mantenedor não quer submapa criado sem motivo | networkx, Louvain; um mapa automático por comunidade ("Vizinhança de …"), que foi a decisão até 2026-12-24 | 🟢 |
| D-05 | Host só de gerência não ganha mapa: fica no mapa total e é achado pela busca (RD-30) | um mapa por proxy era submapa sem motivo, e o nome dele ainda levava o do proxy | um mapa "Só gerência" por proxy, que foi a decisão até 2026-12-24; mapa de um host só | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| Os mapas do Zabbix refletem cabos reais | por isso base 75, e não 90 |
| Descrição de interface é mantida | por isso exige casamento único e perde pontos em conflito |

## 5. Delta arquitetural

| Componente | Tipo de mudança | Resumo |
|---|---|---|
| `agente/provas.py`, `correlacao.py`, `estado.py`, `banco.py` | componente-novo | núcleo do produto |

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| Falso vizinho por nome curto (`BETA`) | alto | médio | sufixo só em limite de hífen e com candidato único; alvo com menos de 4 letras não casa |
| LLDP atravessa rádio em ponte e vê hosts distantes | alto | alto | RD-18, medido no piloto |
| Mapas antigos marcados como desativados | médio | alto | ignorar mapas cujo nome contenha `DESATIVADO` |

## 10. Critério de pronto

Quem escreve entrega com os testes que rodam sem rede. O que exige Zabbix, Docker, navegador, Thinker ou publicação é conferido na bancada (`BANCADA.md`).

- [x] `test_gabarito` verde
- [ ] relatório rodado na rede real e a cobertura anotada em `NOTAS.md`, sem nomes

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-24 | D-04 e D-05 reescritas: nenhum mapa automático (RD-30, feature 010) | agente-python |
