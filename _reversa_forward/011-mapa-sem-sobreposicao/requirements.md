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
| RF-01 | Nenhum equipamento por cima de outro, em nenhuma visão | Must | zero no primeiro desenho; zero quando hosts chegam, voltam ou ganham portas em um mapa já desenhado; o host que a pessoa solta em cima de outro vai para o lugar livre mais perto, e o que ela só encosta fica | 🟢 |
| RF-02 | Nenhuma linha por cima de um equipamento que não é ponta dela | Must | zero nas quatro visões, com a foto da rede real, em qualquer zoom, com as portas fechadas ou à vista, quando a rede muda e depois de arrastar; a linha contorna quem está no caminho, o nome dos bairros e o nome do host de onde ela sai, e nenhuma some | 🟢 |
| RF-03 | Quem só tem a gerência vira um organograma | Must | em toda visão: em colunas alinhadas, com quem o lê em cima; a linha sobe no vão entre as colunas, e as de fora dão a volta; quem chega vai para o pé de uma coluna, e o proxy novo traz o organograma pronto | 🟢 |
| RF-04 | De longe, o desenho continua limpo | Must | a ficha que cresce para o nome ser lido volta ao tamanho dela quando o nome já não se lê, e não tapa moldura nem nome de bairro | 🟢 |
| RF-06 | O desenho procura o arranjo em que as linhas quase não se cruzam | Must | quem tem mais ligações fica no meio do que alimenta, os ramos separados e as linhas curtas; cerca de metade dos cruzamentos de antes no mapa total e no livre, e de um décimo nos mapas um a um | 🟢 |
| RF-05 | Quem não mudou não sai do lugar | Must | como na 003 (RF-06), e quem só muda de estado também não muda de tamanho. Arrumam do zero o primeiro desenho, o **Reorganizar** e a leitura em que metade do mapa é nova ou em que chegam 100 hosts de uma vez | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Evidência | Confidência |
|---|---|---|---|
| Desempenho, rede real | o mapa total em até 1,5 s e o livre em até 2 s; recarregar em 0,2 s; refazer todos os caminhos, ao soltar um host ou quando a rede muda, em 0,1 s (Node) | 1,3 s, 1,7 s, 0,2 s e 0,07 a 0,1 s | 🟢 |
| Desempenho, 1.500 hosts | rede de acesso (leque, árvore, provedor) em até 3 s; malha densa, com duas ou três ligações por host, em até 8 s no primeiro desenho e 2 s para refazer os caminhos | dez formas medidas, com três processos ao mesmo tempo: acesso, de 0,5 a 2,6 s; malha, até 6,7 s e 1,75 s | 🟢 |
| Determinismo | a mesma rede dá o mesmo desenho, em qualquer ordem de chegada e em qualquer zoom, e a página recarregada repete os lugares e os caminhos | teste e redes sorteadas | 🟢 |
| Dependência | nenhuma nova: só o Cytoscape 3.28.1 que o módulo já leva | | 🟢 |
| Versão | Zabbix 7.0 e 8.0 com o mesmo código | só a página mudou | 🟢 |

## 10. Lacunas

- 🟡 Em rede com malha sobra cruzamento de linha com linha: o arranjo procura o menor número, e não promete zero.
- 🟡 A ligação provisória do rascunho da conversa (009) não contorna ninguém: vai em linha reta, ou em arco ao lado da de verdade. É um destaque, que some ao confirmar ou descartar.
- 🟡 Rede em que uma linha teria de contornar gente demais (a conta tem teto por linha e por desenho): essa linha vai reta. Não acontece na rede real, nem nas dez redes artificiais de 1.500 hosts em que se mediu.

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-25 | Versão inicial, a partir do pedido do mantenedor | bancada |
| 2026-12-25 | Depois da revisão independente: portas à vista, arrasto e host que cresce no RF-01 e no RF-02; o organograma em toda visão; quando se arruma do zero no RF-05; números do RF-06 e do desempenho | bancada |
