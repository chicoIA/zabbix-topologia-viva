# Requirements: Mapa sem sobreposição

> Identificador: `011-mapa-sem-sobreposicao`
> Data: `2026-12-25`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

O mapa se arruma sozinho, e nada fica por cima de um equipamento: nem outro equipamento, nem uma linha, nem o nome de um bairro. Vale para todas as visões (um mapa, a vizinhança de um host, o mapa total e o livre), no primeiro desenho, quando a rede muda e depois de a pessoa arrastar um host. Pedido do mantenedor em 2026-12-25: deixar os mapas organizados, procurando uma forma sem sobreposição.

## 2. Contexto a partir do legado

| Fonte | Trecho relevante | Confidência |
|---|---|---|
| `_reversa_forward/003-mapa-vivo/`, RF-13, RF-15 e RF-17 | nenhum equipamento por cima de outro no desenho novo, nas quatro visões, e o lugar das portas reservado | 🟢 |
| `_reversa_forward/010-mapas-com-motivo/`, D-12 | quem não tem mapa fica fora das molduras, com quem se liga; quem só tem a gerência, em fila debaixo de quem o lê | 🟢 |
| `assets/js/viva/grafo.js`, `encostar` | em um mapa já desenhado, o host novo ia para a direita do vizinho sem conferir quem estava lá: em 136 desenhos da rede real em que um em cada quatro nós chega depois, 82 ficavam com equipamento em cima de equipamento | 🟢 |
| a foto da rede real (1.409 hosts, 121 mapas) | as linhas passavam por cima de equipamentos 2.741 vezes no mapa total, 2.520 no livre, 305 nos 121 mapas e 896 na vizinhança de 202 hosts a dois saltos; no total, 79% disso era o leque de linhas de cada proxy sobre os hosts em fila | 🟢 |

## 5. Requisitos Funcionais

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Nenhum equipamento por cima de outro, em nenhuma visão | Must | zero no primeiro desenho; zero quando hosts chegam a um mapa já desenhado, e quem já estava não se move; o host que a pessoa solta em cima de outro vai para o lugar livre mais perto | 🟢 |
| RF-02 | Nenhuma linha por cima de um equipamento que não é ponta dela | Must | zero nas quatro visões, com a foto da rede real; a linha contorna quem está no caminho | 🟢 |
| RF-03 | Quem só tem a gerência vira um organograma | Must | em colunas alinhadas, com quem o lê em cima; a linha sobe no vão entre as colunas, e nenhuma passa por cima de host; quem chega vai para o pé de uma coluna | 🟢 |
| RF-04 | De longe, o desenho continua limpo | Must | a ficha que cresce para o nome ser lido volta ao tamanho dela quando o nome já não se lê, e não tapa moldura nem nome de bairro | 🟢 |
| RF-06 | O desenho procura o arranjo em que as linhas quase não se cruzam | Must | quem tem mais ligações fica no meio do que alimenta, os ramos separados e as linhas curtas; menos da metade dos cruzamentos de antes no mapa total e no livre, e menos de um décimo nos mapas um a um | 🟢 |
| RF-05 | Quem não mudou não sai do lugar | Must | como na 003 (RF-06): só o primeiro desenho e o **Reorganizar** arrumam do zero | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Evidência | Confidência |
|---|---|---|---|
| Desempenho | o mapa total da rede real em até 1,5 s, e 1.500 hosts em qualquer forma em até 3 s (Node) | 1,4 s e 2,4 s | 🟢 |
| Determinismo | a mesma rede dá o mesmo desenho e os mesmos caminhos, em qualquer ordem de chegada | teste | 🟢 |
| Dependência | nenhuma nova: só o Cytoscape 3.28.1 que o módulo já leva | | 🟢 |
| Versão | Zabbix 7.0 e 8.0 com o mesmo código | só a página mudou | 🟢 |

## 10. Lacunas

- 🟡 Em rede com malha sobra cruzamento de linha com linha: o arranjo procura o menor número, e não promete zero.
- 🟡 A ligação provisória do rascunho da conversa (009) vai em linha reta: é um destaque, que some ao confirmar ou descartar.
- 🟡 Rede em que uma linha teria de contornar gente demais (a conta tem teto por linha e por desenho): essa linha vai reta. Não acontece na rede real.

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-25 | Versão inicial, a partir do pedido do mantenedor | bancada |
