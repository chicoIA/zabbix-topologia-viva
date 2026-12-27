# 015: tráfego da porta no dossiê da ligação

Pedido do mantenedor em 2026-12-26, por voz, depois de usar a 014 na demonstração.

| RF | O que ele pediu | Pronto quando |
|---|---|---|
| RF-01 | "se dentro do Zabbix, naquele host, tiver algum item que é entrada e saída, mostrar no campo que está livre do dossiê como está o consumo, em forma de gráfico contínuo" | o dossiê da ligação com porta conhecida mostra entrada e saída da porta em um gráfico, que anda sozinho. Vale para porta física, agregada ou virtual |
| RF-02 | "que tenha dentro do gráfico um contador de erro, contando junto, tudo num gráfico só, bem apresentável, minimalista" | os erros da porta aparecem no mesmo gráfico, em barras na base, com o total do período. Uma tabela pequena diz agora, média e pico |
| RF-03 | "selecionar tamanhos dele, dar zoom nele, dentro do próprio Topologia Viva" | abre nos últimos 30 minutos; períodos de 30 min, 1 h, 6 h, 24 h, 7 d e 30 d; arrastar no gráfico aproxima o trecho; botões aproximam, afastam, andam no tempo e voltam ao agora |
| RF-04 | "que eu consiga aumentar o espaço do dossiê, ou arrancar o gráfico fora, em uma janela flutuante, e levar para o meio" | a borda do dossiê se arrasta, também pelo teclado; o gráfico sai para uma janela que se move e muda de tamanho, e volta |
| RF-05 | "isso é temporário da sessão: fechei o dossiê, ele não deixa memória de como deixei as janelas; clicando no mesmo dossiê, venho com a janela fora; em outro dossiê, é a visão de outro dossiê". E depois: "se eu reabrir a mesma interface, vou ter que organizar tudo de novo; vem com o tempo padrão, os últimos 30 minutos; isso só vale naquela análise que estou fazendo" | com o dossiê aberto, cada ligação guarda o próprio jeito (porta, período, zoom, janela). Fechou o dossiê, tudo é esquecido: ele reabre no padrão, e nada vai para o navegador nem para o servidor |
| RF-06 | "essa lógica não tem que ser presa nos meus templates: precisa servir em outro ambiente, que usa outro nome para os itens" | a busca reconhece entrada, saída, erro e velocidade pelo que o item diz de si, sem lista de chaves de um template. Provado com itens dos modelos oficiais, dos do mantenedor e de um terceiro jeito |
| RF-07 | "quando ela não conseguir correlacionar, deixa aquele dossiê sem essa visão. E aí o operador, através do agente ou manual, pode associar ali um item e seguir nessa lógica" | sem item, o dossiê não fala de tráfego; só quem corrige o mapa vê "Associar itens". A associação se faz no dossiê, na conversa ou pelo agente da pessoa, passa pelo rascunho e pelo Confirmar, e se desfaz. O padrão da chave associada passa a valer para as outras portas |

Fora do escopo: gráfico no painel do equipamento e na mesa; guardar as janelas entre uma visita e outra; mudar qualquer item no Zabbix.
