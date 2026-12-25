# Roadmap: Mapa sem sobreposição

> Identificador: `011-mapa-sem-sobreposicao`
> Data: `2026-12-25`
> Requirements: `_reversa_forward/011-mapa-sem-sobreposicao/requirements.md`

## 1. Resumo da abordagem

Só a página muda (`assets/js/viva/grafo.js`, `arranjo.js` e `estilo.js`): o agente continua dizendo quem se liga a quem, e a página decide onde cada um fica e por onde a linha passa. Quatro partes: ninguém ganha um lugar ocupado; quem só tem a gerência vira um organograma; o desenho procura o arranjo de menos cruzamento; e a linha que ainda passaria por cima de alguém contorna. As quatro visões usam o mesmo código; só o mapa total tem molduras.

## 3. Decisões técnicas

| ID | Decisão | Por quê | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | O host que chega a um mapa já desenhado usa a mesma regra do mapa total (`acomodar`, `lugarLivre`): o lugar livre mais perto do vizinho | um caminho só no código, e nenhum equipamento por cima de outro. Metade do mapa nova, ou 100 hosts de uma vez, arruma do zero: encaixados, os 121 mapas ficavam com 757 cruzamentos em vez de 39, e o mapa total com o dobro | conferir a sobreposição na regra antiga, que punha à direita do vizinho; nunca arrumar do zero | 🟢 |
| D-02 | O host solto em cima de outro vai para o lugar livre mais perto de onde a pessoa o soltou | o arranjo da pessoa vale, menos quando esconderia alguém. Encostado não é em cima: exigir a rua fazia um toque de 1 px jogar o host longe. O lugar livre não é a moldura de outro mapa | empurrar o de baixo | 🟢 |
| D-03 | Quem só tem a gerência fica em colunas alinhadas, com quem o lê em cima, no vão do meio. A linha sai pelo lado de fora do host, sobe no vão entre as colunas e corre até quem o lê: duas dobras, como qualquer linha que não vai reta. Até seis, uma linha só, e a ligação vai direto. Para as linhas de fora as colunas são um bloco, que elas contornam | era 79% das linhas por cima de equipamento no mapa total; as da mesma coluna sobem juntas, como em um organograma | tirar as linhas da gerência do desenho (o mantenedor pediu que elas ficassem no "Todas"); círculos em volta do proxy, que não cabem com 178 hosts; o `taxi` do Cytoscape, que não desenha a linha quando a ficha cresce de longe por cima da dobra | 🟢 |
| D-04 | O rótulo UDP ou TCP da linha do organograma só aparece com o ponteiro no host ou na linha. A de quem o Zabbix não vê, ou não sabe, tem o traço mais ralo | repetido em cada linha do mesmo vão, um tapava o outro; o estado continua no traço, e não só na cor | um rótulo por coluna | 🟢 |
| D-05 | A linha que passaria por cima de um host, ou de um bairro que não é o das pontas, passa pelos cantos de quem está no caminho: um trajeto curto com poucas dobras (A* nos cantos), só com as caixas que ele encontra. Conta o lugar das portas, e não só a ficha, e vale entre as pontas de verdade: a porta, se está à vista. Conta também o nome dos bairros das pontas e o do próprio host aberto, que uma em cada três linhas riscava. A linha comprida no meio de muita gente vai por etapas de 400 px, e uma grade diz que caixas conferir em cada trecho | zero linhas por cima, sem mexer nas posições; na rede real custa de 70 a 100 ms. Por etapas o caminho sai do mesmo tamanho do ótimo (1,19 e 1,20 vez a reta, em uma grade de mil hosts) em um quadragésimo do tempo | procurar posições que não deixem linha por cima de ninguém: em rede com malha não existe; desenhar a linha por trás da moldura, que esconde em quem ela chega | 🟢 |
| D-06 | Entre dois hosts, e entre dois bairros, sobra uma rua de 16 px (`RUA`) | com os 8 px de antes a linha não tinha por onde passar: 408 passagens sobravam nas vizinhanças e nos mapas densos; com 24 px, nada melhora | 8 e 24 px, medidos | 🟢 |
| D-07 | O caminho só é refeito quando chega ou sai alguém, quando um host muda de tamanho ou uma moldura muda, no **Reorganizar**, quando a pessoa solta um host e, só o das ligações dele, quando um host mostra as portas | o ciclo de 30 s que só traz estado não paga a conta | refazer a cada ciclo | 🟢 |
| D-08 | Cada linha tem o seu teto de conta, em conferências e não em tempo; há outro, folgado, para o desenho inteiro. O que passar dele vai reto, a gerência por último | a página nunca trava, o desenho é o mesmo em qualquer máquina, e a linha refeita sozinha acha o mesmo caminho | prazo em milissegundos; um teto só para todas, que as primeiras difíceis gastavam inteiro, e que fazia o caminho mudar só de aproximar e afastar | 🟢 |
| D-09 | Abaixo do zoom 0,2 a ficha do host volta ao tamanho dela | ali o nome não se lê mais, e a ficha crescida só saía da moldura e tapava o nome do bairro | crescer até o fim | 🟢 |
| D-10 | O lugar guardado no navegador muda de nome (`tv-lugar:`), e o da versão anterior é apagado | com as posições de antes, o desenho continuaria o de antes até alguém apertar **Reorganizar** | converter as posições antigas | 🟢 |
| D-11 | O lugar reservado do host com portas conta também o nome, que ao abrir sai de dentro da ficha e fica em cima da caixa | a linha passava pela rua, por cima do nome do host aberto | pôr o nome dentro da caixa, que tira espaço das portas | 🟢 |
| D-12 | Depois do leiaute de forças, uma busca de lugares (`arranjo.js`): cada nó com as folhas dele, cada nó sozinho e cada bairro experimentam os lugares livres em volta dos vizinhos, e ficam no de menor custo (passar por cima de um equipamento vale 2.000 px de linha, cruzar outra, 600). Quem está em um bairro e tem ligação para fora procura sem sair dele. Um índice em células deixa a conta barata | três protótipos julgados pela mesma medida: este deu o maior ganho por linha de código. Cruzamentos, antes e depois: 523 e 35 nos 121 mapas, 1.759 e 734 no total, 918 e 480 no livre. O número oscila com qualquer mudança de tamanho: em cinco larguras, de 34 a 57, de 700 a 836 e de 474 a 672 | arrumar como árvore, com um espaço por ramo: desenho bom em rede sem anel, e muito mais código; só contornar: zero por cima de equipamento, mas com o nó central na borda e centenas de cruzamentos | 🟢 |
| D-13 | Um mapa, a vizinhança e "todos" se arrumam como o mapa livre: cada ilha de adjacência por dentro, as ilhas entre si, e quem só tem a gerência em organograma | medido nos 121 mapas e em 125 vizinhanças: o mesmo desenho ou melhor (40 cruzamentos para 34), e um caminho a menos no código. Em uma rede pequena, "todos" é a primeira tela, e sem isso ela abria com um leque em volta do proxy | manter o arranjo antigo nessas visões | 🟢 |
| D-14 | O tamanho do host não depende do estado: a linha do estado cabe sempre, com o texto mais comprido. A largura conta maiúsculas, minúsculas e sinais à parte. O que muda de tamanho é o host que ganha portas: se passa a cobrir alguém, sai ele; e, no organograma, cresce para dentro, com o lado de fora alinhado, para não trancar o vão dos outros | com o estado no tamanho, o host que adoecia mudava de lugar. Com 6,5 px por letra, 275 dos 1.493 nomes da rede real encostavam na borda da ficha | reservar o lugar de todas as portas, que o agente não manda (RD-12) | 🟢 |
| D-15 | As várias ligações do mesmo par abrem em leque pela nossa conta, na ordem dos ids. Com alguém no caminho, ou com um dos hosts aberto, vão lado a lado | o leque do Cytoscape troca os lados conforme a ordem de chegada e, com o traço grosso do epicentro, de longe, jogava a curva por cima dos vizinhos; com o host aberto, a curva fica dentro da caixa, e ele não desenha a linha | lado a lado sempre, com dobras, que é mais feio onde há espaço | 🟢 |
| D-16 | As dobras e as pontas vão direto na linha (`tracar`), conferidas, e não pela folha de estilo; os textos delas saem do cache do Cytoscape | ele guarda cada texto do estilo por um número de 32 bits, sem conferir: em milhares de linhas dois podem coincidir, e a linha saía com o nome de um host no lugar das dobras, ou dava erro. O cache nunca esvazia, e uma tela de parede fica semanas aberta | conferir depois de desenhar: o erro acontece antes; pela folha de estilo, ele lê o texto de novo quando quer | 🟢 |
| D-17 | Os lugares são pixels inteiros, e as medidas dos hosts são pares | o navegador guarda inteiros: com meio pixel de diferença, a página recarregada fazia alguns caminhos diferentes | guardar com casas decimais | 🟢 |

## 9. Riscos e mitigações

| Risco | Impacto | Situação | Mitigação |
|---|---|---|---|
| Quem arrumou um mapa à mão perde o arranjo na atualização (D-10) | baixo | aceito | acontece uma vez; nenhuma versão foi publicada ainda |
| Concentrador com centenas de folhas: muita linha para desviar | médio | resolvido | as etapas e a grade (D-05): um nó com 1.499 folhas abre em 2 s, sem nenhuma por cima |
| Em malha densa com 1.500 hosts, soltar um host para a tela por 1 a 2 s | baixo | aceito | não é a forma da rede real (70 a 100 ms); refazer só os caminhos afetados, se aparecer |

## 10. Critério de pronto

- [x] Zero equipamento por cima de equipamento e zero linha por cima de equipamento nas quatro visões, com a foto da rede real, também na geometria que o Cytoscape desenha no navegador.
- [x] Cada regra com teste que falha sem ela: 121 mutações, todas pegas.
- [x] Duas rodadas de revisão independente, 47 achados com roteiro que os reproduz. Todos consertados, menos dois que viraram regra escrita: arrumar do zero quando metade do mapa é nova (D-01) e o tempo em malha densa (requisito de desempenho).
- [x] As redes sorteadas que mudam aos poucos continuam sem sobreposição, e a página recarregada não move ninguém.
- [x] Roteiros nos Zabbix de teste: `conferir_zabbix.py` com 113 conferências no 7.0.33 e 114 no 8.0.1, sem falha.

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-25 | Versão inicial | bancada |
| 2026-12-25 | Depois da revisão: D-01 a D-05, D-07, D-08 e D-12 atualizadas; D-13 a D-17 novas | bancada |
