# Roadmap: Mapa sem sobreposição

> Identificador: `011-mapa-sem-sobreposicao`
> Data: `2026-12-25`
> Requirements: `_reversa_forward/011-mapa-sem-sobreposicao/requirements.md`

## 1. Resumo da abordagem

Só a página muda (`assets/js/viva/grafo.js`, `arranjo.js` e `estilo.js`): o agente continua dizendo quem se liga a quem, e a página decide onde cada um fica e por onde a linha passa. Quatro partes: ninguém ganha um lugar ocupado; quem só tem a gerência vira um organograma; o desenho procura o arranjo de menos cruzamento; e a linha que ainda passaria por cima de alguém contorna.

## 3. Decisões técnicas

| ID | Decisão | Por quê | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | O host que chega a um mapa já desenhado usa a mesma regra do mapa total (`acomodar`, `lugarLivre`): o lugar livre mais perto do vizinho | um caminho só no código, e nenhum equipamento por cima de outro | conferir a sobreposição na regra antiga, que punha à direita do vizinho | 🟢 |
| D-02 | O host solto em cima de outro vai para o lugar livre mais perto de onde a pessoa o soltou | o arranjo da pessoa vale, menos quando esconderia alguém | empurrar o de baixo | 🟢 |
| D-03 | Quem só tem a gerência fica em colunas alinhadas, com quem o lê em cima, no vão do meio. A linha sai pelo lado de fora do host, sobe no vão entre as colunas e corre até quem o lê (`curve-style: taxi`). Até seis, uma linha só, e a ligação vai direto | era 79% das linhas por cima de equipamento no mapa total; as da mesma coluna sobem juntas, como em um organograma | tirar as linhas da gerência do desenho (o mantenedor pediu que elas ficassem no "Todas"); círculos em volta do proxy, que não cabem com 178 hosts | 🟢 |
| D-04 | O rótulo UDP ou TCP da linha do organograma só aparece sob o ponteiro | repetido em cada linha do mesmo vão, um tapava o outro | um rótulo por coluna | 🟢 |
| D-05 | A linha que passaria por cima de um host, ou de um bairro que não é o das pontas, passa pelos cantos de quem está no caminho: o trajeto mais curto com poucas dobras (A* nos cantos), só com as caixas que ele encontra. Conta o lugar das portas, e não só a ficha | zero linhas por cima, sem mexer nas posições; na rede real custa um terço de segundo | procurar posições que não deixem linha por cima de ninguém: em rede com malha não existe; desenhar a linha por trás da moldura, que esconde em quem ela chega | 🟢 |
| D-06 | Entre dois hosts, e entre dois bairros, sobra uma rua de 16 px (`RUA`) | com os 8 px de antes a linha não tinha por onde passar: 408 passagens sobravam nas vizinhanças e nos mapas densos; com 24 px, nada melhora | 8 e 24 px, medidos | 🟢 |
| D-07 | O caminho só é refeito quando chega ou sai alguém, no **Reorganizar** e quando a pessoa solta um host | o ciclo de 30 s que só traz estado não paga a conta | refazer a cada ciclo | 🟢 |
| D-08 | A conta tem teto, em conferências e não em tempo, por linha e no desenho inteiro; o que passar dele vai reto, a gerência por último | a página nunca trava, e o desenho é o mesmo em qualquer máquina | prazo em milissegundos | 🟢 |
| D-09 | Abaixo do zoom 0,2 a ficha do host volta ao tamanho dela | ali o nome não se lê mais, e a ficha crescida só saía da moldura e tapava o nome do bairro | crescer até o fim | 🟢 |
| D-10 | O lugar guardado no navegador muda de nome (`tv-lugar:`), e o da versão anterior é apagado | com as posições de antes, o desenho continuaria o de antes até alguém apertar **Reorganizar** | converter as posições antigas | 🟢 |
| D-11 | O lugar reservado do host com portas conta também o nome, que ao abrir sai de dentro da ficha e fica em cima da caixa | a linha passava pela rua, por cima do nome do host aberto | pôr o nome dentro da caixa, que tira espaço das portas | 🟢 |
| D-12 | Depois do leiaute de forças, uma busca de lugares (`arranjo.js`): cada nó com as folhas dele, cada nó sozinho e cada bairro experimentam os lugares livres em volta dos vizinhos, e ficam no de menor custo (passar por cima de um equipamento vale 2.000 px de linha, cruzar outra, 600). Quem está em um bairro e tem ligação para fora procura sem sair dele. Um índice em células deixa a conta barata | três protótipos julgados pela mesma medida: este deu o maior ganho por linha de código. Cruzamentos, antes e depois: 523 e 39 nos 121 mapas, 1.759 e 708 no total, 918 e 464 no livre | arrumar como árvore, com um espaço por ramo: desenho bom em rede sem anel, e muito mais código; só contornar: zero por cima de equipamento, mas com o nó central na borda e centenas de cruzamentos | 🟢 |

## 9. Riscos e mitigações

| Risco | Impacto | Situação | Mitigação |
|---|---|---|---|
| Quem arrumou um mapa à mão perde o arranjo na atualização (D-10) | baixo | aceito | acontece uma vez; nenhuma versão foi publicada ainda |
| Concentrador com centenas de folhas: muita linha para desviar | médio | resolvido | teto da conta (D-08): um nó com 1.499 folhas abre em menos de 2 s |

## 10. Critério de pronto

- [x] Zero equipamento por cima de equipamento e zero linha por cima de equipamento nas quatro visões, com a foto da rede real, também na geometria que o Cytoscape desenha no navegador.
- [x] Cada regra com teste que falha sem ela (mutações).
- [x] As redes sorteadas que mudam aos poucos continuam sem sobreposição, e a página recarregada não move ninguém.
- [x] Roteiros nos Zabbix de teste: `conferir_zabbix.py` com 113 conferências no 7.0.33 e 114 no 8.0.1, sem falha.

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-25 | Versão inicial | bancada |
