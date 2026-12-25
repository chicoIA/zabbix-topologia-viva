# Actions: Mapa sem sobreposição

> Identificador: `011-mapa-sem-sobreposicao`
> Data: `2026-12-25`
> Roadmap: `_reversa_forward/011-mapa-sem-sobreposicao/roadmap.md`

## Ações

| ID | Descrição | Dependências | Paralelismo | Arquivos | Confidência | Status |
|---|---|---|---|---|---|---|
| T001 | Medir a sobreposição de verdade, em cada visão da foto da rede real: equipamento sobre equipamento, linha sobre equipamento, moldura sobre moldura | - | - | fora do repositório | 🟢 | `[X]` |
| T002 | Quem chega a um mapa já desenhado, e o host solto em cima de outro, vão para o lugar livre mais perto (RF-01) | T001 | - | `assets/js/viva/grafo.js`, `principal.js` | 🟢 | `[X]` |
| T003 | O organograma de quem só tem a gerência (RF-03) | T001 | - | `assets/js/viva/grafo.js`, `estilo.js` | 🟢 | `[X]` |
| T004 | A linha que contorna (RF-02) | T001 | - | `assets/js/viva/grafo.js`, `estilo.js`, `principal.js` | 🟢 | `[X]` |
| T005 | De longe, a ficha no tamanho dela; de perto, o lugar do nome do host aberto (RF-04) | - | `[//]` | `assets/js/viva/grafo.js`, `estilo.js` | 🟢 | `[X]` |
| T006 | A chave nova das posições guardadas (D-10) | T003, T004 | - | `assets/js/viva/principal.js` | 🟢 | `[X]` |
| T008 | A busca de lugares (RF-06) | T004 | - | `assets/js/viva/arranjo.js`, `grafo.js` | 🟢 | `[X]` |
| T007 | Conferir no Zabbix 7.0 e no 8.0, e no navegador com a foto da rede real | T002 a T006 | - | `BANCADA.md` | 🟢 | `[X]` |

## Notas de execução

- **T001, o que se media antes não bastava.** As conferências das features 003 e 010 contavam equipamento sobre equipamento no primeiro desenho, e davam zero. O que se via como bagunça eram as linhas por cima dos equipamentos: 2.741 vezes no mapa total, 2.520 no livre, 305 nos 121 mapas do Zabbix, 145 e 896 na vizinhança de 202 hosts, a um e a dois saltos. E a chegada de host a um mapa já desenhado nunca tinha sido medida: 82 de 136 desenhos ficavam com equipamento em cima de equipamento.
- **Depois.** Zero em tudo isso, no Node e na geometria que o Cytoscape desenha no navegador. O mapa total se arruma em 1,4 s e o livre em 1,7 s. 1.500 hosts em leque, em árvore, em malha, em cadeia ou em um mapa só: até 2,4 s no primeiro desenho, um processo por vez.
- **T003, por que o lado de fora.** O `taxi` do Cytoscape 3.28.1, com a direção forçada para longe do alvo, sai do host pelo lado, anda `taxi-turn`, sobe até a altura do alvo e vai na horizontal. Com o alvo quase na mesma vertical ele cai em um caso à parte, e a linha sobe reta por cima dos hosts: por isso o proxy fica no vão do meio, e nunca na vertical de uma coluna.
- **T004, quem conta como obstáculo.** O lugar reservado do host, e não a ficha; a moldura dos bairros que não são os das pontas; e, dentro dos bairros das pontas, os hosts de lá. Quem mora em outro bairro não entra na conta: a moldura já é contornada.
- **T008, quantas rodadas.** Quatro, de duas voltas: com seis, nada melhora; com duas de quatro voltas, o total fica com 920 cruzamentos em vez de 708. O teto da conta é o mesmo para todas as buscas de um desenho.
- **O lugar do host aberto.** O centro que o Cytoscape dá a um host com as portas à vista não é o lugar dele, e desde a D-11 fica 8 px abaixo. Quem precisa do lugar pergunta a `lugar()`.
- **Cada regra tem teste que falha sem ela:** 26 mutações do código de produção, todas pegas por `tools/testes/grafo.test.mjs` e `arranjo.test.mjs`.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-25 | Versão inicial; T001 a T007 feitas | bancada |
