# Requirements: Rebuild da Topologia Viva

> Identificador: `013-rebuild`
> Data: `2026-12-25`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

O motor fica, a tela do mapa é refeita e o pacote passa a ter só a Topologia Viva. O mapa ganha ícone por tipo de equipamento, um traço por tipo de ligação e as VPNs separadas por tecnologia. O operador, e não só o Super Admin, passa a corrigir o que enxerga, pela conversa ou pelo agente que já usa.

Este documento junta as features 001 a 012 e os pedidos feitos depois delas. O que elas garantem continua valendo, menos o que a seção 4 diz que muda.

## 2. Decisões do mantenedor

Entrevista de 2026-12-25, doze perguntas em três rodadas, todas respondidas.

| Nº | Decisão |
|---|---|
| Q1 | O rebuild mantém o motor (agente, conversa, rascunho, permissões) e refaz a tela do mapa. A parte das interrupções continua, mais discreta: ela ocupava mais tela do que o mapa |
| Q2 | As telas do projeto de base saem do pacote. A autoria original continua citada, como a licença exige |
| Q3 | A topologia exportada do NMS serve só para teste e validação. Não é fonte do mapa |
| Q4 | Corrigem o Super Admin e os grupos de usuários do Zabbix que o mantenedor definir. Cada um só o que enxerga |
| Q5 | A coleta das L2VPNs vem depois da tela nova: uma caixa por fabricante, com autorização a cada vínculo. Até lá o filtro avisa que não há coleta |
| Q6 | L2VPN fica fora de "Todas": aparece no filtro dela e ao clicar em um equipamento. VPN de internet fica em "Todas" |
| Q7 | Interrupções em uma linha fina no topo. A lista abre por cima do mapa, as mais recentes primeiro, e o mapa nunca perde espaço |
| Q8 | Quem está nos grupos também conecta o próprio agente, com o mesmo limite. Quem sai do grupo perde o acesso |
| Q9 | Uma versão só, na `main`, depois que o mantenedor aprovar na demonstração. Nada vai ao GitHub sem o ok dele |
| Q10 | A instalação é por um passo a passo testado no 7.0, seguido por outra equipe. A página pode começar só para o Super Admin e ser aberta depois |
| Q11 | O agente de cada pessoa chega ao mapa pelo mesmo HTTPS do Zabbix, por um caminho liberado só na rede interna |
| Q12 | O acesso do agente vale 90 dias. O Super Admin vê todos os acessos e encerra qualquer um |

Ditas antes ou no meio da entrevista:

- O visual é o das três imagens de referência que ele mandou: linha de base fina, caminho grosso e colorido, ícone com a forma do equipamento, nome em negrito, porta em cada ponta, moldura com etiqueta e legenda flutuante.
- Equipamento sem tipo ganha um ícone genérico: redondo, cinza, apagado, que não sugira o que ele é. Operador e agente definem o tipo depois.
- L2VPN e VPN de internet (WireGuard, EoIP, GRE, OpenVPN e outras) são coisas diferentes, e o mapa as distingue.
- Vizinhança OSPF sem cabo no mapa pode ser LAN-to-LAN, ou estar atrás de uma rede DWDM, que é transporte de camada 1. Só é VPN se a interface dela for de túnel. O que não der para inferir aparece como **Vizinhança não identificada**, com o que se sabe de onde ela liga, e o operador pede ao agente que ajuste.
- O painel de conversa, a mesa e o servidor MCP continuam, com o visual e o estilo aproximados aos do mapa novo. A IA do painel por chave de API continua como opção, desligada de fábrica.

## 3. Contexto

Medido na bancada. Os números da rede real ficam fora do repositório.

| Fato | Confidência |
|---|---|
| O motor tem perto de 31 mil linhas nossas, com mais de 600 testes. As telas herdadas somam mais de 78 mil, e não há instalação a migrar | 🟢 |
| O tipo do equipamento sai do nome e do template na maioria dos hosts | 🟡 |
| Em regra, a vizinhança que só o OSPF mostra é cabo que falta no mapa, não VPN. Em boa parte delas, a descrição de uma porta física cita aquele vizinho e nenhum outro | 🟢 |
| Sem a tabela de IPs, que vem do template de vizinhança, o agente não sabe a interface da vizinhança. Os templates de hoje não coletam L2VPN | 🟢 |
| O arranjo, as curvas e os ícones novos cabem no motor de desenho atual, sem linha por cima de equipamento e com os quadros por segundo de hoje (protótipo). Filtro, cores finais, vista de longe e painel ainda não foram desenhados | 🟢 |

## 4. O que muda nas features anteriores

| Onde | Era | Passa a ser |
|---|---|---|
| 003, RF-03 | o zoom abre o host em portas e VLANs, dentro da caixa | a porta aparece em cada ponta da linha; portas e VLANs do host ficam em um painel, ao clicar nele |
| 003, RF-04 | traço pela camada, cor pelo estado | cor e traço pelo tipo de ligação; os sinais de estado vêm por cima do tipo |
| 003, RF-05, e RD-24 | faixa de incidentes no topo, um item por queda, a maior sombra primeiro | uma linha com a contagem; a lista por cima do mapa, a mais recente primeiro |
| 003, RF-12 | o filtro esconde o resto | o resto fica em linha fina cinza |
| 009, D-01, e RD-31 a RD-33 | só o Super Admin corrige e conecta agente | também os grupos escolhidos, dentro do que cada um enxerga |
| RD-14 | prova de texto conta como ligação de pé | só prova medida conta: a queda da sessão OSPF volta a aparecer |
| PRD, fora de escopo | as telas antigas continuam no pacote | saem |

## 5. Requisitos Funcionais

### Tela

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Cada equipamento tem ícone pelo tipo, nome inteiro em negrito e, embaixo, IP e "tipo fabricante" | Must | switch, OLT, rádio, roteador, firewall, servidor, proxy, nuvem e rede têm desenhos distintos; quem parou ou tem problema diz isso na última linha | 🟢 |
| RF-02 | Quem não tem tipo ganha o ícone genérico: redondo, cinza e apagado | Must | nenhum palpite na tela; o tipo entra quando uma regra o prova ou uma pessoa o define | 🟢 |
| RF-03 | Cada tipo de ligação tem cor e traço próprios, e a legenda flutuante os explica | Must | dá para distinguir sem a cor; contraste de ao menos 3:1 no claro e no escuro | 🟢 |
| RF-04 | A porta aparece em cada ponta da linha | Must | nome curto (010), sem tocar equipamento, nome nem outra linha; o que não couber aparece com o ponteiro | 🟢 |
| RF-05 | Filtros: Todas, Físicas, VPN, L2VPN, Virtuais, Não identificadas, UDP, TCP | Must | o escolhido engrossa na cor dele, e o resto vira linha fina cinza, no mesmo lugar; a física que carrega sessão aparece em Físicas e em Virtuais; a escolha fica na URL, e os valores antigos seguem valendo | 🟢 |
| RF-06 | L2VPN só no filtro dela e nas ligações do equipamento clicado | Must | em "Todas" ela não aparece, salvo caída ou quando é a única ligação de um equipamento, o que só se decide de quem tem todas as ligações no mapa aberto; sem coleta, o filtro diz que ainda não há | 🟢 |
| RF-07 | Interrupções em uma linha no topo | Must | altura fixa, com a contagem; a lista abre por cima do mapa: proxy fora primeiro, depois da mais recente para a mais antiga, e as sem hora no fim; o clique leva ao ponto em qualquer filtro; o mapa não muda de tamanho | 🟢 |
| RF-08 | Clicar em um equipamento mostra as portas, as VLANs e as ligações dele | Must | tudo o que o host aberto mostrava continua acessível, inclusive porta caída sem ligação, e também com a Conversa aberta | 🟢 |
| RF-09 | De longe o mapa continua legível | Must | na rede inteira, ícones, nomes que cabem, quedas em destaque e linhas visíveis | 🟡 |
| RF-10 | Todo estado e todo sinal continuam distinguíveis em qualquer tipo de ligação | Must | queda, sombra, sem visão, presumida, conflito, rascunho e "em edição", sem depender da cor; queda, conflito, rascunho e edição nunca viram linha cinza no filtro | 🟢 |
| RF-11 | Conversa, mesa, dossiê, escada e diálogos no estilo do mapa novo | Must | mesma letra, ícones, cores e traços; a ligação aparece igual no mapa, no dossiê e no cartão da mesa | 🟢 |

### Tipos de ligação

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-12 | A ligação diz a tecnologia quando há prova: WireGuard, EoIP, GRE, IPIP, L2TP, PPTP, SSTP, OpenVPN, IPsec, outro túnel, L2VPN, LAN-to-LAN ou DWDM | Must | a tecnologia vem da interface ou de uma pessoa, e o dossiê diz de onde | 🟢 |
| RF-13 | Vizinhança OSPF vira cabo quando a porta diz o vizinho | Must | a descrição cita aquele vizinho e nenhum outro; um cabo por par, sem conflito novo, medido contra o NMS antes de entrar | 🟢 |
| RF-14 | Vizinhança OSPF é VPN só se a interface dela for de túnel, e LAN-to-LAN só se a interface for física ou VLAN e as duas pontas lerem os vizinhos sem ver uma à outra | Must | sem saber a interface, nenhuma das duas | 🟡 |
| RF-15 | O resto é "Vizinhança não identificada: liga em … e em …" | Must | o dossiê diz os dois equipamentos, os IPs e as interfaces conhecidas, e tem o botão Ajustar. A sessão com um vizinho que não é host do Zabbix aparece no painel do equipamento, com o IP e o estado | 🟢 |
| RF-16 | Ligação que passa por DWDM continua física, com a marca | Should | pela descrição da porta ou por uma pessoa | 🟢 |

### Operador

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-17 | O Super Admin escolhe os grupos de usuários que corrigem | Must | na configuração do módulo; sair do grupo corta na consulta seguinte da página ou, sem ela, em até 1 h; o convidado nunca corrige | 🟢 |
| RF-18 | O operador só corrige e só lê o que enxerga no Zabbix, pelo painel e pelo agente dele | Must | conferido pela resposta HTTP e pelo MCP; equipamento oculto não aparece nem em recusa nem em aviso de que outra pessoa decidiu antes | 🟢 |
| RF-19 | A pessoa define o tipo de um equipamento e o de uma ligação, pelo painel ou pelo agente dela | Must | passa por rascunho, Confirmar, diário e Desfazer; vale para todos | 🟢 |
| RF-20 | O Super Admin vê e encerra qualquer acesso de agente | Must | lista com pessoa, agente e último uso; encerrar corta na hora, e a tela diz que para impedir outro é preciso tirar a pessoa do grupo | 🟢 |

### Pacote e instalação

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-21 | O pacote leva só a Topologia Viva | Must | telas, widgets, rotas e documentos herdados saem; os avisos de autoria e a licença ficam, também na tela; os portões que restam passam | 🟢 |
| RF-22 | O `/mcp` atende pelo HTTPS do Zabbix, só na rede interna | Must | nginx e Apache testados; nenhuma outra rota do agente exposta; um agente de verdade conectado por esse endereço, também com certificado de CA interna, e o que não der para provar dito no guia | 🟢 |
| RF-23 | Passo a passo de instalação para outra equipe | Must | seguido do começo ao fim em um Zabbix 7.0 limpo; o módulo é ligado já negado a todos os papéis menos o do Super Admin; com conferência, cópia de segurança e volta atrás | 🟢 |

### Depois da primeira versão

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-24 | Coletar L2VPN, túneis e a interface de cada vizinhança | Should | template por fabricante, provado em uma caixa de cada, com autorização a cada vínculo | 🔴 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Evidência | Confidência |
|---|---|---|---|
| Versão | Zabbix 7.0 e 8.0 com o mesmo código | roteiros nos dois | 🟢 |
| Desempenho | 1.500 equipamentos abrem em até 2 s, e o movimento fica em 60 quadros por segundo na máquina da bancada | medição | 🟢 |
| Desenho | nenhum equipamento e nenhuma linha por cima de equipamento (011) | teste com redes sorteadas e medição na bancada | 🟢 |
| Acessibilidade | teclado, leitor de tela e contraste como hoje; estado e tipo nunca só pela cor | teste e conferência no navegador | 🟢 |
| Segurança | produção somente leitura; nada é escrito no Zabbix | RD-28 a RD-33 | 🟢 |
| Privacidade | nenhum dado real no repositório | varredura antes de cada commit | 🟢 |

## 7. Fora de escopo

- Usar o NMS como fonte do mapa.
- Escrever no Zabbix, inclusive tag de tipo.
- Mostrar o modelo do equipamento: pede coleta nova.
- Recriar funções das telas antigas (capacidade, painel frontal, STP, PoE, UniFi).

## 8. Lacunas

- 🔴 L2VPN do Datacom: pode pedir SSH.
- 🟡 LAN-to-LAN e VPN por interface só aparecem sozinhas onde a tabela de IPs é coletada. Antes disso, pela mão do operador.
- 🟡 O tipo por nome e template foi conferido só por nós. Falta o olho de quem conhece a rede.

## 9. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-25 | Versão inicial, da entrevista e dos pedidos do mantenedor, revista por três críticos independentes | bancada |
