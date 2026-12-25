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
| T009 | Revisão independente, em duas rodadas, e os consertos (D-13 a D-17) | T002 a T008 | - | `assets/js/viva/`, `tools/testes/` | 🟢 | `[X]` |

## Notas de execução

- **T001, o que se media antes não bastava.** As conferências das features 003 e 010 contavam equipamento sobre equipamento no primeiro desenho, e davam zero. O que se via como bagunça eram as linhas por cima dos equipamentos: 2.741 vezes no mapa total, 2.520 no livre, 305 nos 121 mapas do Zabbix, 145 e 896 na vizinhança de 202 hosts, a um e a dois saltos. E a chegada de host a um mapa já desenhado nunca tinha sido medida: 82 de 136 desenhos ficavam com equipamento em cima de equipamento.
- **Depois.** Zero em tudo isso, no Node e na geometria que o Cytoscape desenha no navegador. O mapa total se arruma em 1,3 s e o livre em 1,7 s; recarregar leva 0,2 s, e refazer todos os caminhos, 70 ms.
- **T003, por que o lado de fora.** A linha que sai para o lado de quem a lê passaria por cima da própria coluna. Saindo para fora, sobe pelo vão, e as da mesma coluna sobem juntas. O proxy fica no vão do meio, e nunca na vertical de uma coluna.
- **T004, quem conta como obstáculo.** O lugar reservado do host, e não a ficha; a moldura em que nenhuma das pontas está; e, das molduras em que uma está, o nome e os hosts. Quem cabe inteiro em uma moldura fechada não entra na conta, porque a linha já dá a volta nela; quem está na beira entra.
- **T008, quantas rodadas.** Quatro, de duas voltas: com oito voltas, na média de cinco larguras de ficha, nada melhora. O teto da conta é o mesmo para todas as buscas de um desenho.
- **O lugar do host aberto.** O centro que o Cytoscape dá a um host com as portas à vista não é o lugar dele, e desde a D-11 fica 8 px abaixo. Quem precisa do lugar pergunta a `lugar()`.
- **T009, o que a revisão achou.** Duas rodadas, cada uma com dois revisores que não viram o trabalho um do outro: 32 e 15 achados, cada um com um roteiro que o reproduz. Os que mais pesavam: de longe, metade das linhas do organograma não era desenhada; um toque de 1 px jogava o host até 800 px; a linha do organograma não era conferida contra ninguém, e com um proxy a menos passava por cima de dezenas; com as portas à vista, a conta valia para o centro do host, e a linha saía da porta. Nada disso aparecia nas medidas do primeiro desenho.
- **Um defeito antigo, da 003.** A porta que sai e entra com o mesmo id na mesma leva (`detalhar`) ficava sem estilo, porque o Cytoscape acha que ela já está na lista: aparecia encolhida, com a linha fora do centro.
- **O que só se vê com a conta do próprio Cytoscape.** Os testes medem a linha que ele traça (`tools/testes/tracado.mjs`), e não a que o código pediu: assim aparecem a linha que ele desiste de desenhar e a curva que ele muda por conta própria.
- **Cada regra tem teste que falha sem ela:** 121 mutações do código de produção, todas pegas por `grafo.test.mjs`, `arranjo.test.mjs`, `estilo.test.mjs` e `pagina.test.mjs`.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-25 | Versão inicial; T001 a T008 feitas | bancada |
| 2026-12-25 | T009, a revisão independente | bancada |
