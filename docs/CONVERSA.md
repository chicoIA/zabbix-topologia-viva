# Conversa no mapa

Quem conhece a rede corrige o mapa sem sair dele: clica na ligação, diz o que está errado, vê a correção como rascunho e confirma. Sem a confirmação, o mapa que todos veem não muda.

A conversa funciona por botão, por texto e por voz. Por texto e por voz há dois caminhos: [o agente que você já usa](#usar-o-seu-agente-com-o-seu-plano), com o seu plano, ou uma IA configurada no agente do mapa (`IA_PROVEDOR`, veja o README dele). **Sem IA nenhuma, os botões fazem tudo.**

Ela pede o módulo e o agente na mesma versão. Se o painel disser que o agente ainda não tem a conversa, atualize o agente: na atualização, o módulo vai primeiro e o agente em seguida ([guia](INSTALACAO.md#16-atualizar)).

## O painel

O botão **Conversa**, na barra da Topologia Viva, abre o painel ao lado do mapa. Com ele aberto, a ligação ou o host clicado vira o **assunto**, desenhado no painel como no mapa. O host que você procura no campo **Buscar equipamento ou IP** também, mesmo antes de abrir o painel:

| Assunto | Botões |
|---|---|
| uma ligação | **Explicar**; entre dois hosts, também **Esta ligação não existe** e **Corrigir…** (a porta de cada ponta ou o outro host) |
| um host | **Explicar** e **Falta uma ligação…** |

Para quem corrige, logo abaixo vem uma lista de tipos, com o de hoje no rótulo: escolha um e aperte **Definir tipo**. Ela aparece para host e para ligação entre dois hosts.

Depois ficam a conversa, o **Rascunho** (com **Confirmar** e **Descartar**), a lista de **Correções** já confirmadas e **Conectar o meu agente (MCP)**. O Super Admin tem ainda **Acessos de outras pessoas**.

### Falar em vez de escrever

- Aperte **Falar** e espere aparecer "Pode falar.": até lá o botão diz **Abrindo…**. Ele ouve até você apertar de novo (**Parar e enviar**, ou **Parar de ouvir** na voz do navegador). Pausa não encerra. O tempo aparece em cima do botão, e o limite é de 2 minutos. **Descartar** joga a fala fora.
- A frase vai inteira, uma vez só. Ela fica no campo, para você conferir e enviar, se a IA ainda está respondendo, se o limite de 2 minutos chegou, se a voz caiu no meio, se o painel foi fechado antes de o texto chegar se você estava escrevendo quando ele chegou ou se trocou de assunto nesse meio-tempo. Recarregar a página com uma fala em curso faz o navegador perguntar antes.
- Se a transcrição no servidor falha, a gravação não se perde: **Tentar de novo** manda a mesma. Só a que o navegador não consegue ler, em geral curta demais, tem de ser falada outra vez, e a tela diz isso.
- Uma fala vai até 3.000 caracteres. O que passa não é cortado: fica no campo, e o painel diz quanto tirar.
- **Ler as respostas** lê cada resposta até o fim. A que chega enquanto você fala é lida depois. Para quando você desmarca a caixa, começa a falar ou fecha o painel.

## As ações

Tudo o que o painel, a IA e um cliente de fora conseguem fazer são estas ações. Não existe ação para confirmar, para rodar comando nem para mudar o Zabbix.

| Ação | O que faz |
|---|---|
| **Explicar** | diz as pontas de uma ligação, as portas, as provas, se há conflito, quem decidiu e quem a está editando; ou lista as ligações de um host. Só lê |
| **Propor uma correção** | põe no seu rascunho: **tirar** uma ligação que não existe, **criar** uma que falta ou **trocar** a porta ou o vizinho de uma que está errada |
| **Definir o tipo** | põe no seu rascunho o tipo de um equipamento (switch, OLT, rádio…) ou o de uma ligação entre dois hosts (cabo, DWDM, GRE, LAN-to-LAN…). É uma etiqueta: não cria, não tira e não muda a ligação nem o estado dela. L2VPN só se define em ligação virtual, e ela deixa de aparecer em "Todas". O tipo que o mapa já mostra é recusado, porque não há o que mudar |
| **Procurar itens** | lista os itens numéricos de um equipamento no Zabbix, pelo nome ou pela chave. Só lê, e só para quem corrige |
| **Associar itens** | põe no seu rascunho de quais itens do Zabbix sai o gráfico de tráfego de uma porta |
| **Desfazer** | tira um item do rascunho, esvazia o rascunho, ou põe nele o desfazer de uma correção já confirmada |

A correção é sempre entre dois hosts. Ligação com segmento, proxy ou servidor em uma ponta continua com a mesa e com a tag `nt:uplink`.

A porta tem de ser uma das que o painel oferece: as interfaces que o Zabbix conhece naquele host, sem as interfaces VLAN, os membros de LAG e as portas de segmento. Nessas o mapa desenha a ligação em outro lugar (na porta física, no LAG ou no segmento). Se o Zabbix não conhece interface nenhuma do host, a porta vai como texto, e pode ficar em branco.

Entre dois hosts que já têm ligação no mapa, a ligação nova pede a porta das duas pontas. Sem elas o mapa não saberia que é outro cabo, e juntaria a nova à que já existe.

O rascunho só aceita o que o mapa cumpre. O agente ensaia cada item nas regras do próprio mapa, ao propor e de novo ao confirmar. Se a ligação nova fosse se juntar a outra, mudar outra de lugar ou cair em um segmento, ele recusa e diz o caminho: corrigir a que existe, ou desfazer a correção que a tirou.

## Tráfego da porta

Clique em uma ligação: o dossiê mostra, em um gráfico, o que entra e o que sai da porta, com os erros na base. Ele abre nos últimos 30 minutos e anda sozinho.

- **Período e zoom.** Escolha de 30 minutos a 30 dias, ou arraste sobre o gráfico para aproximar um trecho. **Agora** volta ao presente.
- **As duas pontas.** Os dois botões trocam a porta vista. O que entra em uma sai da outra.
- **Mais espaço.** Arraste a borda esquerda do dossiê, ou use **Soltar em uma janela**: ela se move pelo título e muda de tamanho pelo canto.
- **Nada fica guardado.** Com o dossiê aberto, cada ligação lembra o próprio jeito. Fechou o dossiê, ele reabre no padrão.

O mapa acha os itens sozinho, em qualquer template que diga de que porta é o item e se ele é entrada ou saída. Quando não acha, o dossiê fica sem o gráfico, e quem corrige o mapa vê **Associar itens**: procure pelo nome ou pela chave, escolha e salve. Também dá para pedir na conversa, ou ao seu agente: "o tráfego da ether5 desse roteador é o item WAN principal". Se a chave do item tem o nome da porta, as outras portas passam a usar a mesma regra. Para voltar atrás, desfaça em **Correções**.

O gráfico conta os erros que o Zabbix guardou. O item de "erros por segundo" guardado como número inteiro (*Numeric unsigned*) perde tudo o que é menos de um erro por segundo: para contá-los, mude no template o tipo para *Numeric (float)*, ou o pré-processamento para *Simple change*.

## Rascunho, confirmar e desfazer

- **O rascunho é seu.** Aparece no seu mapa com uma faixa por baixo e o texto do que muda: `rascunho: sai`, `rascunho: entra` ou `rascunho: novo tipo`. O traço da ligação continua o do tipo dela. Se a correção muda outra ligação, ela aparece com a mesma faixa: o host que perde a única ligação passa a pender de quem o alcança pela rede, ou de quem o mede, e o que ganha uma deixa de pender. Os outros usuários só veem uma marca com o seu nome na ligação que você está editando.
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
| Super Admin | tudo: propor, confirmar, desfazer, ver as Correções e conectar o próprio agente. Vê os acessos de agente de todos e encerra qualquer um |
| quem está em um grupo que corrige | o mesmo, só no que enxerga no Zabbix. Desfaz também a correção de outra pessoa, se enxerga todas as pontas dela |
| os demais | conversar, pedir explicação do que enxergam e ver a marca de quem está editando |

Se você perde o acesso a um host no Zabbix, ou se ele é apagado de lá, a conversa e o rascunho recomeçam, com um aviso: os dois podiam falar dele.

Os grupos que corrigem quem escolhe é o Super Admin ([guia, passo 14](INSTALACAO.md#14-escolher-quem-corrige)). O convidado nunca corrige.

A conversa só cita o que você enxerga no Zabbix. Ligação com uma ponta que você não vê responde igual a uma que não existe.

Dois limites na conversa por texto, para quem não é Super Admin: cada pessoa gasta, por dia, até um décimo dos tokens de IA do agente (`IA_TOKENS_DIA`); e, se a IA do agente for uma CLI (`IA_PROVEDOR=claude` ou `codex`), a conversa por texto fica só com o Super Admin. Os botões seguem para todos.

## Usar o seu agente, com o seu plano

Você pode conversar sobre o mapa no agente que já usa na sua máquina, com o plano que já tem nele: **sem chave de API e sem crédito pré-pago**. O mapa expõe um servidor MCP com as mesmas ações, e o seu agente se conecta a ele. É para quem corrige, e o agente lê só o que você enxerga.

1. No painel, abra **Conectar o meu agente (MCP)**, escolha o seu e aperte **Gerar acesso**.
2. Copie o texto e cole onde a tela diz: no terminal ou na configuração do agente. Isso se faz uma vez.
3. Com a **Conversa** aberta na página, clique em uma ligação, ou procure um host, e fale com o seu agente, **na janela dele**. No painel do mapa ele não ouve: *"que ligação é essa que eu selecionei?"*, *"essa ligação não existe"*, *"a porta certa desse lado é ether5"*, *"tira tudo do meu rascunho"*.
4. O que ele propõe aparece no **seu** mapa, com a faixa do rascunho. Quem confirma é você, no painel.

| Agente | Onde se cola | Conferido |
|---|---|---|
| Claude Code | terminal | sim, na 2.1.355, com a assinatura |
| OpenCode | terminal | conexão, na 1.17.7. Na versão 2, some `--global` ao comando |
| Gemini CLI | terminal | conexão, na 0.20.2 |
| Codex | `~/.codex/config.toml` | não: segue a documentação |
| Antigravity | `~/.gemini/config/mcp_config.json` | não: segue a documentação |
| Outro | a configuração de MCP dele | a forma que mais clientes aceitam, com o endereço e o token à parte |

O que saber:

- **Um acesso por agente.** Conectar outro não derruba o primeiro. Gerar de novo para o mesmo troca o que estava em uso, e **Encerrar** o revoga na hora. Vale 90 dias, também se o agente do mapa reiniciar.
- **Deixe a página aberta.** Quem confere que você ainda corrige é o Zabbix, a cada consulta que a página faz. Com ela fechada, ou em uma aba escondida, por mais de uma hora, o seu agente continua conectado, mas não lê nem propõe nada até você voltar. Com a página em duas janelas, "essa ligação" é a da que consultou por último: deixe a **Conversa** aberta em uma só. Por isso, tirar alguém do grupo, ou desativar a conta dele no Zabbix, corta o acesso em até uma hora, e na hora se ele abrir a página já sem a permissão. Para cortar na hora, o Super Admin aperta **Encerrar** em **Acessos de outras pessoas**, a lista que mostra a pessoa, o agente, o último uso e a validade. Isso não impede a pessoa de gerar outro: para isso, tire-a do grupo.
- **O token fica na configuração do seu agente, em texto**, e o comando colado fica também no histórico do terminal. Trate-o como senha.
- **O seu agente pode mais que o mapa.** O mapa só lhe dá essas ações, e nenhuma confirma, roda comando ou acessa equipamento. O que mais ele faz na sua máquina é o que você permitiu a ele.
- **O endereço tem de ser alcançado pela sua máquina.** O caminho é o HTTPS do próprio Zabbix, `https://<zabbix>/topologia-viva/mcp`, que só abre nas redes que a sua equipe liberou, em geral a do NOC e a da VPN. Quem o liga é quem cuida do servidor ([guia, passo 12](INSTALACAO.md#12-o-caminho-https-para-o-agente-de-ia-de-cada-pessoa)). Sem `MCP_URL`, a tela mostra o endereço que o módulo usa, e avisa que é o do módulo: ele pode não servir da sua máquina. Se o endereço não é https, a tela avisa também que o token vai aberto pela rede; não avisa quando ele é o da própria máquina, como em um túnel SSH.
- **Certificado da empresa.** Se o Zabbix usa uma CA interna, o seu agente precisa dela: `NODE_EXTRA_CA_CERTS`, no [passo 13 do guia](INSTALACAO.md#13-certificado-de-ca-interna-na-máquina-da-pessoa).
- **Agente que só abre servidor local**, como o Claude Desktop fora da aba Code, precisa de uma ponte: `npx mcp-remote <endereço> --header "Authorization:${AUTH_HEADER}"`, com `AUTH_HEADER` valendo `Bearer <token>` no ambiente. Se o endereço é http e não é 127.0.0.1, some `--allow-http`.
- Só o token do painel abre o `/mcp`. O token do agente do mapa, o que o módulo usa, não abre.

### E a IA do próprio painel?

Continua como opção, para quem quer escrever ou falar sem sair da página. Ela é a do agente do mapa (`IA_PROVEDOR`): uma API por chave, paga por uso, que serve a todos os usuários, ou a assinatura de quem instalou, para uso próprio ([como ligar](#falar-no-painel-com-a-sua-assinatura)). Sem nenhuma, os botões e o seu agente fazem tudo.

## Privacidade

- **O que vai para a IA.** Nomes de host e de porta, e de qual fonte é cada prova. Palavra que não está no nome de nenhum host nem no vocabulário de rede vira `[…]`, e número longo também (telefone, documento, IP, MAC). Descrição de porta e o texto das provas não vão.
- **O que você escreve vai como está.** Não escreva nome de cliente na conversa.
- **Voz.** O microfone e a leitura das respostas ficam desligados até você ligar, e o navegador só libera o microfone em https. O **Falar** ouve até você parar, ou até 2 minutos: pausa não encerra a fala. Quem a transforma em texto é um destes dois:
  - **O servidor**, se a voz está instalada nele. O áudio sai da sua máquina só até o Zabbix, que o passa ao agente, e nada vai para a internet. O agente, o módulo e o motor não gravam o áudio nem o texto dele em disco ou em log. O servidor web e o PHP podem guardar o pedido em um arquivo temporário enquanto o atendem, e o apagam em seguida.
  - **O seu navegador**, se não está, ou se a voz do servidor está fora. Ele usa o reconhecimento de voz local quando tem; quando não tem, o áudio pode ir para o serviço de voz do fabricante dele, e o painel avisa antes de ligar o microfone pela primeira vez. Uma linha embaixo dos botões diz sempre quem está ouvindo.

  A leitura das respostas em voz alta é sempre do navegador.

## Falar no painel com a sua assinatura

É opcional, e é para quem cuida do servidor. O painel passa a responder, por texto e por voz, com o seu plano do Claude (Pro, Max, Team ou Enterprise), sem chave de API. Serve com o Zabbix na sua máquina ou em um servidor longe: quem fala com o Claude é o container do agente, e a sua máquina pode estar desligada.

**Só o Super Admin fala por este caminho**, porque a assinatura é de uma pessoa. Os demais usam [o agente deles](#usar-o-seu-agente-com-o-seu-plano), cada um com o próprio plano, ou uma API por chave (`IA_PROVEDOR=thinker`).

1. **Gere o código, na sua máquina.** Onde você já usa o Claude Code, rode `claude setup-token` e autorize no navegador. O código aparece uma vez, vale um ano e é uma senha.

2. **Monte a imagem**, em uma máquina com internet e Docker. Ela não vem pronta, porque o Claude Code tem licença própria: ao montar, você o baixa do npm e aceita os [termos dele](https://code.claude.com/docs/en/legal-and-compliance):

   ```bash
   VERSAO=6.1.0
   git clone --depth 1 --branch "v$VERSAO" https://github.com/chicoIA/zabbix-topologia-viva.git
   docker build --platform linux/amd64 --target voz-cli --build-arg CODEX_CLI= -t "ghcr.io/chicoia/zabbix-topologia-viva:$VERSAO-voz-cli" zabbix-topologia-viva/agente
   ```

   O processador e o jeito de levá-la ao servidor são os do passo 1 de [Ligar a voz no servidor](#ligar-a-voz-no-servidor). Não quer a voz? Troque `voz-cli` por `cli`, no alvo e no nome. Vai usar o Codex? Tire o `--build-arg CODEX_CLI=`.

3. **Ligue.** No `.env` do servidor, que só o dono deve ler (`chmod 600 .env`):

   ```
   AGENTE_VERSAO=6.1.0-voz-cli
   IA_PROVEDOR=claude
   CLAUDE_CODE_OAUTH_TOKEN=o código do passo 1
   IA_MODELO=claude-opus-5-6
   IA_CASOS_CICLO=0
   ```

   O `IA_CASOS_CICLO=0` deixa a assinatura só para a conversa: sem ele, o agente também a gasta sozinho, para investigar a rede. Para a voz, some `VOZ_PROVEDOR=hex`. Depois, `docker compose up -d`.

4. **Confira.** `docker compose logs agente | grep ouvindo` deve terminar em `ia claude`. Abra o mapa, clique em uma ligação e pergunte no painel: *"que ligação é essa?"*.

O servidor precisa sair por HTTPS para `api.anthropic.com`. Se ele só sai por um proxy, ponha `HTTPS_PROXY` no `.env`; se o proxy troca o certificado, ponha também a CA da empresa: grave-a em `/dados/ca.pem`, como no [guia](INSTALACAO.md), e some `NODE_EXTRA_CA_CERTS=/dados/ca.pem`.

| O painel diz | O que fazer |
|---|---|
| o código venceu, foi trocado ou está errado | repita o passo 1, troque a linha no `.env` e rode `docker compose up -d` |
| o plano acabou, ou a organização não deixa | veja o plano em claude.ai; no Team e no Enterprise, fale com quem administra a conta |
| chegou ao limite de uso | espere o limite do seu plano voltar |
| não conseguiu chegar ao serviço da IA | a saída do servidor: DNS, firewall ou proxy |

O Claude roda ali sem ferramenta nenhuma: não lê arquivo, não roda comando e não abre endereço. Ele recebe o que está em [Privacidade](#privacidade) e devolve texto e pedidos das mesmas ações da tabela, que passam pelo rascunho e pelo seu Confirmar.

## Ligar a voz no servidor

É opcional, e é para quem cuida do servidor. O motor é o do [Hex](https://github.com/anomalyco/hex), rodando dentro do container do agente. Ele não abre porta na rede.

| Pede | Quanto |
|---|---|
| disco | uns 740 MB para o modelo, em `/dados/voz`, e uns 160 MB a mais na imagem |
| memória | 1,2 GB com a voz parada e até 1,8 GB em uma fala de 2 minutos |
| processador | não pede placa de vídeo, e usa no máximo 4 núcleos, só enquanto transcreve. Uma fala de 2 min 10 s levou 13 s com 4 núcleos, 24 s com 2 e 46 s com 1 |
| sistema | Linux de 64 bits, x64 ou arm64 |

> Esses números são de um container em um Mac M2 Pro (arm64). **Em servidor x64 ainda não foram medidos.** Se a transcrição passar de 80 s, a tela avisa que a voz falhou: dê mais núcleos ao agente, até 4, ou fale em partes menores.

**O servidor vive cheio?** Enquanto transcreve, a voz disputa esses núcleos com o Zabbix de igual para igual. Para ela ceder a vez, ponha `cpu_shares: 256` no serviço `agente`, no `docker-compose.override.yml`. Vale para o agente inteiro: com a máquina cheia, o mapa também cede.

1. **Monte a imagem com a voz.** Ela não vem pronta. Em uma máquina com internet e Docker, com a versão do seu módulo:

   ```bash
   VERSAO=6.1.0
   git clone --depth 1 --branch "v$VERSAO" https://github.com/chicoIA/zabbix-topologia-viva.git
   docker build --platform linux/amd64 --target voz -t "ghcr.io/chicoia/zabbix-topologia-viva:$VERSAO-voz" zabbix-topologia-viva/agente
   ```

   O `linux/amd64` é o processador **do servidor**, e não o da máquina em que você monta: a imagem de um não roda no outro, e o mapa cairia junto. No servidor, `uname -m` diz qual é. Com `x86_64`, deixe como está. Com `aarch64`, troque por `linux/arm64`.

   Se você montou em outra máquina, leve a imagem ao servidor:

   ```bash
   docker save "ghcr.io/chicoia/zabbix-topologia-viva:$VERSAO-voz" | gzip > voz.tar.gz     # onde você montou
   docker load < voz.tar.gz                                                               # no servidor
   ```

2. **Só se o servidor não sai para a internet: leve os dois arquivos do modelo.** Baixe-os em outra máquina e confira o `sha256sum` de cada um:

   | Arquivo | Para quê | `sha256sum` |
   |---|---|---|
   | [`parakeet-tdt-0.6b-v3-Q8_0.gguf`](https://huggingface.co/handy-computer/parakeet-tdt-0.6b-v3-gguf/tree/85ac09ea12fc4b1112fa76810059364bc6adc9de) (740 MB) | transforma a fala em texto | `5859f77944efcd8eafa23a6350731960b2b55b2203df51f319665c807d802cc7` |
   | [`silero-vad-v6.2-F32.gguf`](https://huggingface.co/handy-computer/silero-vad-v6.2-gguf/tree/a9b2d61c20ae4ddf3644edb34969e8185a485448) (1,2 MB) | separa fala de ruído. Sem ele a voz não liga, porque um barulho viraria uma frase que ninguém disse | `0d871a800c420fdd5d1b17a3aea4296d1c39608f0ff4a9295eb76457eb1c88e6` |

   Depois, no servidor, antes do passo 3, com os dois na pasta do `docker-compose.yml`:

   ```bash
   for arquivo in parakeet-tdt-0.6b-v3-Q8_0.gguf silero-vad-v6.2-F32.gguf; do
     docker compose run --rm -T agente sh -c "mkdir -p /dados/voz/models && cat > /dados/voz/models/$arquivo" < "$arquivo"
   done
   ```

   Não use `docker cp`: o arquivo troca de dono. Com os dois no lugar, o motor não pede internet para nada.

3. **Ligue.** No `.env`, troque a versão e some a linha da voz. Depois, `docker compose up -d`:

   ```
   AGENTE_VERSAO=6.1.0-voz
   VOZ_PROVEDOR=hex
   ```

   Vai usar também `IA_PROVEDOR=claude` ou `codex`? A imagem com a voz não traz esses programas: monte a de alvo `voz-cli`, que traz os dois ([como](#falar-no-painel-com-a-sua-assinatura)). Com `IA_PROVEDOR=thinker`, a da voz basta.

4. **Deixe o servidor web aceitar o áudio.** Uma fala de 2 minutos é um pedido de uns 5 MB, e o nginx recusa mais de 1 MB se ninguém disser outra coisa. No `server { }` que atende o Zabbix, ponha `client_max_body_size 8m;` e recarregue o nginx. As imagens oficiais `zabbix-web-nginx-*` já aceitam. O `post_max_size` do PHP é o que o Zabbix já exige (16 MB).

5. **Confira.** `docker compose logs agente | grep voz` deve dizer `voz pronta, modelo parakeet_v3`. Na primeira vez, com internet, ele antes baixa o modelo, e leva o tempo da sua conexão. Se disser `sem voz no servidor`, a frase traz o motivo, e o agente tenta de novo a cada 5 minutos. O mesmo acontece se o motor cair três vezes seguidas sem transcrever nada: até ele voltar, vale a voz do navegador. Se ela fala do `silero-vad`, o servidor não conseguiu baixá-lo: leve-o como no passo 2.

**Para atualizar**, repita antes o passo 1 com a versão nova, em uma pasta vazia. Essa imagem não é publicada: no passo 16 do guia, ponha `AGENTE_VERSAO=<nova>-voz` e rode só `docker compose up -d`, sem o `pull`. O modelo já baixado continua valendo.

Uma fala é transcrita por vez, e quem chega espera até 20 s pela outra. Para desligar, volte a `AGENTE_VERSAO` de antes e tire a linha `VOZ_PROVEDOR`: o mapa e a conversa não mudam, e a voz volta a ser a do navegador.
