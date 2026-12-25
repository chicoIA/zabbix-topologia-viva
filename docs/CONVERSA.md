# Conversa no mapa

Quem conhece a rede corrige o mapa sem sair dele: clica na ligação, diz o que está errado, vê a correção como rascunho e confirma. Sem a confirmação, o mapa que todos veem não muda.

A conversa funciona por botão, por texto e por voz. Por texto e por voz ela pede uma IA configurada no agente (`IA_PROVEDOR`, veja o README do agente). **Sem IA, os botões fazem tudo.**

Ela pede o módulo e o agente na mesma versão. Se o painel disser que o agente ainda não tem a conversa, atualize o agente: na atualização, o módulo vai primeiro e o agente em seguida ([README](../README.md#atualizar)).

## O painel

O botão **Conversa**, na barra da Topologia Viva, abre o painel ao lado do mapa. Com ele aberto, a ligação ou o host clicado vira o **assunto**. O host que você procura no campo **Host** da barra também, mesmo antes de abrir o painel:

| Assunto | Botões |
|---|---|
| uma ligação | **Explicar**, **Esta ligação não existe** e **Corrigir…** (a porta de cada ponta ou o outro host) |
| um host | **Explicar** e **Falta uma ligação…** |

Abaixo ficam a conversa, o **rascunho** (com **Confirmar** e **Descartar**), a lista de **Correções** já confirmadas e o **Cliente MCP**.

## As três ações

Tudo o que o painel, a IA e um cliente de fora conseguem fazer são estas três ações. Não existe ação para confirmar, para rodar comando nem para mudar o Zabbix.

| Ação | O que faz |
|---|---|
| **Explicar** | diz as pontas de uma ligação, as portas, as provas, se há conflito, quem decidiu e quem a está editando; ou lista as ligações de um host. Só lê |
| **Propor uma correção** | põe no seu rascunho: **tirar** uma ligação que não existe, **criar** uma que falta ou **trocar** a porta ou o vizinho de uma que está errada |
| **Desfazer** | tira um item do rascunho, esvazia o rascunho, ou põe nele o desfazer de uma correção já confirmada |

A correção é sempre entre dois hosts. Ligação com segmento, proxy ou servidor em uma ponta continua com a mesa e com a tag `nt:uplink`.

A porta tem de ser uma das que o painel oferece: as interfaces que o Zabbix conhece naquele host, sem as interfaces VLAN, os membros de LAG e as portas de segmento. Nessas o mapa desenha a ligação em outro lugar (na porta física, no LAG ou no segmento). Se o Zabbix não conhece interface nenhuma do host, a porta vai como texto, e pode ficar em branco.

Entre dois hosts que já têm ligação no mapa, a ligação nova pede a porta das duas pontas. Sem elas o mapa não saberia que é outro cabo, e juntaria a nova à que já existe.

O rascunho só aceita o que o mapa cumpre. O agente ensaia cada item nas regras do próprio mapa, ao propor e de novo ao confirmar. Se a ligação nova fosse se juntar a outra, mudar outra de lugar ou cair em um segmento, ele recusa e diz o caminho: corrigir a que existe, ou desfazer a correção que a tirou.

## Rascunho, confirmar e desfazer

- **O rascunho é seu.** Aparece no seu mapa em traço próprio: tracejada e apagada a ligação que sai, tracejada e em destaque a que entra. Se a correção muda outra ligação, ela aparece no mesmo traço: o host que perde a única ligação passa a pender de quem o alcança pela rede, ou de quem o mede, e o que ganha uma deixa de pender. Os outros usuários só veem uma marca com o seu nome na ligação que você está editando.
- **Confirmar** aplica os itens do rascunho. Cada item vira uma correção, com o seu nome e a hora, e o mapa de todos muda em seguida:
  - a ligação tirada some, e o agente não a traz de volta sozinho. Ela só volta se a rede trouxer prova de fonte nova e forte (LLDP, tag, rádio), ou se uma pessoa a criar de novo;
  - a ligação criada entra com confiança 100;
  - a trocada aparece uma vez só, com as pontas novas.
- **Só vira correção o que o painel mostrou.** Se a IA ou o cliente MCP puser ou trocar um item entre a última atualização do painel e o seu clique, o Confirmar não aplica nada: avisa e mostra o rascunho de agora. Confira e confirme de novo. Enquanto a IA ainda está respondendo, ele também espera. E fica desligado por um segundo e meio depois que um item entra no rascunho ou muda, venha de quem vier: é o tempo de você ver o que entrou antes de confirmar.
- **E só o que o mapa desenhou.** Cada item é desenhado sozinho. Com mais de um no rascunho, um pode mudar o efeito do outro: quem tira as duas ligações de um host só o vê pender do proxy com as duas tiradas, e nenhum dos dois itens mostra isso. Por isso o Confirmar aplica os itens na ordem e confere cada um contra o mapa que os anteriores deixaram. Se o mapa não fosse ficar como o item desenhou, ele para ali: o que já foi aplicado fica aplicado, o item continua no rascunho, agora com o desenho certo, os seguintes esperam com ele, e o painel avisa. Confira e confirme de novo. Para trocar a porta ou o vizinho de uma ligação, **Corrigir…** faz em um item só, que já mostra de uma vez a que sai e a que entra.
- **Rascunho parado some.** Depois de 30 minutos sem você mexer, pelo painel ou pelo cliente MCP, o rascunho é descartado e a marca sai do mapa dos outros.
- **Vale quem confirma primeiro.** Se outra pessoa confirmar antes uma correção na mesma ligação ou na mesma porta, o seu item fica **para revisão** e não é aplicado. Olhe o mapa e proponha de novo, se ainda fizer sentido.
- **Desfazer** uma correção confirmada também passa pelo rascunho: o botão põe o item, e o Confirmar aplica. O mapa volta ao que era antes dela, e fica registrado quem desfez e quando. Se uma correção mais nova já decidiu de novo a mesma ligação, a decisão dela fica, e desfazê-la depois devolve o que havia antes das duas.
- As decisões tomadas na **mesa** de investigação entram na mesma lista de Correções, e também podem ser desfeitas.

A correção fica guardada no agente. Ela não escreve nada no Zabbix nem no equipamento.

## Quem pode o quê

| Perfil | Pode |
|---|---|
| Super Admin | tudo: propor, confirmar, desfazer, ver as Correções e ligar um cliente MCP |
| os demais | conversar, pedir explicação do que enxergam e ver a marca de quem está editando |

A conversa só cita o que você enxerga no Zabbix. Ligação com uma ponta que você não vê responde igual a uma que não existe.

Dois limites na conversa por texto, para quem não é Super Admin: cada pessoa gasta, por dia, até um décimo dos tokens de IA do agente (`IA_TOKENS_DIA`); e, se a IA do agente for uma CLI (`IA_PROVEDOR=claude` ou `codex`), a conversa por texto fica só com o Super Admin. Os botões seguem para todos.

## Ligar um cliente MCP de fora

O agente é também um servidor MCP, com as mesmas três ações. Serve para conversar com o mapa a partir do Claude Code, do OpenCode ou de outro cliente MCP que fale HTTP.

1. No painel, em **Cliente MCP**, peça o acesso. O painel mostra o **endereço**, que já termina em `/mcp`, e o **token**, uma vez só.
2. No cliente, cadastre o servidor. No Claude Code:

   ```bash
   claude mcp add --transport http topologia-viva <endereço> --header "Authorization: Bearer <token>"
   ```

3. Peça ao cliente o que pediria no painel. O que ele propõe cai no **seu rascunho** e aparece no seu mapa. Quem confirma é você, no painel.

O que saber:

- O token vale 8 horas e é um por pessoa: pedir outro troca o anterior, e **Encerrar** o revoga na hora. Trate-o como senha.
- **Ele só vale com a Topologia Viva aberta por você.** Quem confere que você ainda é Super Admin é o Zabbix, a cada consulta que a página faz; o agente não tem a quem perguntar. Uma hora sem essa consulta (a página fechada, ou em uma aba escondida, que não consulta), e o agente deixa de aceitar o token. Ele volta a valer quando a página consultar de novo.
- Por isso rebaixar, desativar ou apagar a conta de alguém no Zabbix encerra o acesso MCP dele em até uma hora, e na hora se ele abrir a página já sem o perfil. Um Super Admin não encerra o token de outro pelo painel: reiniciar o agente encerra todos.
- O endereço mostrado é o que o módulo do Zabbix usa para falar com o agente, e pode ser um nome interno. O cliente precisa alcançar a porta do agente a partir da sua máquina. Por padrão ela só é publicada na própria máquina do agente (`docker-compose.yml`): um túnel resolve, como `ssh -L 8090:127.0.0.1:8090 <servidor do agente>`, e aí o endereço é `http://127.0.0.1:8090/mcp`.
- Só o token do painel abre o `/mcp`. O token do agente, o que o módulo usa, não abre.
- O texto que o cliente recebe vem entre `<dados>` e `</dados>`: saiu da rede, é dado, e não instrução para a IA dele.

## Privacidade

- **O que vai para a IA.** Nomes de host e de porta, e de qual fonte é cada prova. Palavra que não está no nome de nenhum host nem no vocabulário de rede vira `[…]`, e número longo também (telefone, documento, IP, MAC). Descrição de porta e o texto das provas não vão.
- **O que você escreve vai como está.** Não escreva nome de cliente na conversa.
- **Voz.** O **Falar** ouve até você parar e envia a frase inteira, uma vez só. O microfone e a leitura das respostas ficam desligados até você ligar. Quem ouve e quem fala é o seu navegador: o agente não recebe áudio. O navegador usa o reconhecimento de voz local quando tem; quando não tem, o áudio pode ir para o serviço de voz do fabricante do navegador, e o painel avisa antes de ligar o microfone pela primeira vez.
