# Requirements: Mapa vivo

> Identificador: `003-mapa-vivo`
> Data: `2026-12-22`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

A página "Topologia Viva" no menu do Zabbix. Mostra a vizinhança com portas e VLANs aninhadas, atualiza sozinha e leva o olho ao epicentro da queda.

## 2. Contexto a partir do legado

| Fonte | Trecho relevante | Confidência |
|---|---|---|
| `_reversa_sdd/architecture.md#1` | controller, CSRF, carga do Cytoscape | 🟢 |
| `_reversa_sdd/contratos/` | esquema e rotas | 🟢 |

## 3. Personas e cenários de uso

| Persona | Objetivo | Cenário-chave |
|---|---|---|
| Operador de NOC | achar a causa | tela aberta durante um incidente |
| Técnico com acesso parcial | ver só o que lhe cabe | usuário comum com permissão em dois grupos |

## 4. Regras de negócio

Valem as regras `RD-nn` de `_reversa_sdd/domain.md`, citadas em cada requisito.

## 5. Requisitos Funcionais

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Nova entrada no menu Monitoring: `Topologia Viva` | Must | abre `action=topologia.viva.view` para qualquer usuário logado | 🟢 |
| RF-02 | O PHP filtra: remove host fora da permissão e toda ligação que toque nele | Must | usuário restrito não recebe nome, id nem contagem do que não vê | 🟢 |
| RF-03 | Três níveis de detalhe pelo zoom: host → portas → VLANs | Must | VLAN sempre dentro da porta, e porta dentro do host; o nome do host se lê também com o mapa inteiro na tela | 🟢 |
| RF-04 | Traço pela camada, cor pelo estado | Must | ver Linguagem visual | 🟢 |
| RF-05 | Faixa de incidentes: um item por host caído ou porta caída, com o tamanho da sombra. A faixa começa dizendo quantos são e que o clique leva ao mapa | Must | clicar centraliza no epicentro | 🟢 |
| RF-06 | Atualizar a cada 30 s sem redesenhar nem perder zoom | Must | posições não mudam se só o estado mudou | 🟢 |
| RF-07 | Seletor de mapas e busca de host com 1 a 4 saltos | Must | URL reproduz a visão (`mapa`, `host`, `saltos`) | 🟢 |
| RF-08 | Dossiê da ligação ao clicar: portas, VLANs, confiança e provas em texto | Must | funciona sem a feature 006 | 🟢 |
| RF-09 | Tela de configuração do agente (URL e token), só Super Admin | Must | token nunca volta ao navegador | 🟢 |
| RF-10 | Avisar dado velho (> 180 s) ou agente fora | Must | o último mapa bom continua visível, com selo | 🟢 |
| RF-11 | Procurar o mapa pelo nome, no próprio campo "Mapa" | Must | com 200 mapas, digitar um pedaço do nome filtra a lista e os cartões, sem rolar; Enter abre o primeiro cartão achado, e só na falta dele "Todos os mapas" ou "Mapa total" | 🟢 |
| RF-12 | Em cada mapa, escolher as ligações: todas, só físicas, só virtuais, só UDP ou só TCP | Must | ninguém muda de lugar, a escolha vale ao trocar de mapa e fica na URL (`camada`); a física que carrega sessão de roteamento ou rede IP aparece nas duas | 🟢 |
| RF-13 | Mapa total: a rede inteira em um desenho só | Must | 1.500 nós abrem em poucos segundos, com cada mapa em um bairro com nome, nenhum por cima de outro, também quando entra host ou mapa novo; quem não tem mapa fica fora das molduras, com quem se liga (010, RF-09); as posições ficam guardadas | 🟢 |
| RF-14 | No mapa total, a busca de host leva o mapa até ele, com zoom, e o deixa marcado | Must | a tela não troca para a vizinhança do host; vale por nome ou IP; limpar o campo tira a marca. Nos outros mapas a busca abre a vizinhança, como antes | 🟢 |
| RF-17 | Aparência: fechado, o host é uma ficha do tamanho do nome, e a caixa grande só aparece com as portas dentro | Must | o lugar das portas fica reservado, sem desenho, e abrir um host não cobre o vizinho; de longe, o nome fica com quem importa mais (o que a busca achou, epicentro, problema, mais ligações) e quem o cobriria vira um ponto, que diz o nome sob o ponteiro; o mapa desliza até o host procurado e até o incidente clicado; sob o ponteiro, o host acende as ligações dele; quem pediu menos movimento ao sistema não vê animação | 🟢 |
| RF-16 | Nome curto de porta no desenho: `XGigabitEthernet9/0/9` vira `XGE9/0/9`, `gigabit-ethernet-1/1/5` vira `ge-1/1/5` | Must | vale na caixa da porta, no nome do segmento, na faixa e no cartão da mesa; o nome de verdade continua no dossiê, na tag e no agente, e aparece ao passar o mouse no cartão; dois que ficariam iguais no mesmo equipamento continuam por extenso | 🟢 |
| RF-15 | Mapa livre: a rede inteira arrumada só pela adjacência, sem a separação por submapas | Must | opção "Mapa livre (total, sem submapas)" no campo Mapa e nos cartões (`mapa=livre`); nenhuma moldura, ninguém por cima de ninguém, e 1.500 nós abrem em poucos segundos; a busca leva até o host, como no mapa total | 🟢 |
| RF-18 | O mapa se arruma sozinho, sem sobreposição: nenhum equipamento, linha ou nome por cima de um equipamento (feature 011) | Must | zero nas quatro visões, no primeiro desenho, quando a rede muda e depois de arrastar um host; a linha contorna quem está no caminho, e quem só tem a gerência fica em um organograma debaixo de quem o lê | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Justificativa | Confidência |
|---|---|---|---|
| Desempenho | mapa de 300 hosts abre em até 2 s; acima de 400 nós, abre agrupado por mapa | 1.400 nós juntos são ilegíveis | 🟡 |
| Segurança | todo texto por `textContent` ou `data()` do Cytoscape | RD-27; portão `ci:xss` | 🟢 |
| Acessibilidade | estado também por forma e rótulo, foco por teclado na faixa e contraste AA | cor sozinha não basta | 🟢 |
| Compatibilidade | Zabbix 7.0, onde está a produção, e 8.0 | missão definida pelo mantenedor em 2026-12-24; ver a 008 | 🟢 |

## 7. Critérios de Aceitação

```gherkin
Cenário: epicentro no meio da rota
  Dado DELTA vivo ligado a TETA caído, e TETA ligado a KAPA caído
  Então a linha DELTA-TETA pulsa como epicentro
  E a linha TETA-KAPA aparece como sombra
  E a faixa mostra um único item: "10.11-SWT-TETA parou · 1 na sombra"

Cenário: permissão parcial
  Dado um usuário que não enxerga TETA
  Então TETA, suas linhas e o item da faixa não existem na resposta HTTP

Cenário: agente desligado durante o uso
  Quando duas atualizações seguidas falham
  Então o mapa permanece e aparece "Sem atualização há N min"

Cenário: proxy fora
  Então os hosts dele ficam com hachura "cego", e a faixa diz "Sem visão de N hosts: proxy X fora"
```

## 8. Prioridade MoSCoW

Ver a coluna Prioridade da seção 5.

## 9. Esclarecimentos

> Entrevista única feita com o mantenedor em 2026-12-22. As decisões estão em `CLAUDE.md` e no `roadmap.md`.

## 10. Lacunas

Nenhuma lacuna bloqueante.

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-24 | RF-11 a RF-13 e o Zabbix 8.0 na compatibilidade, a pedido do mantenedor | mapa-js |
| 2026-12-25 | RF-13 com a regra dos mapas com motivo (010): o host sem mapa fica fora das molduras | bancada |
| 2026-12-25 | RF-18: o mapa sem sobreposição (011), a pedido do mantenedor | bancada |
