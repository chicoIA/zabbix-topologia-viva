# Roadmap: Conversa no mapa

> Identificador: `009-conversa-no-mapa`
> Data: `2026-12-24`
> Requirements: `_reversa_forward/009-conversa-no-mapa/requirements.md`

## 1. Resumo da abordagem

Três ações, e só elas: **explicar** uma ligação, **propor** uma correção e **desfazer**. Quem as chama pode ser a IA do agente (pelo painel), um cliente MCP de fora (Claude Code, OpenCode, Antigravity) ou a própria pessoa, por botão, sem IA nenhuma. As três portas dão no mesmo código.

Propor e desfazer só escrevem no **rascunho** de quem pediu, que fica na memória do agente e aparece no mapa dele como uma camada à parte. O mapa de todos só muda quando a pessoa aperta **Confirmar**, e esse botão não existe para a IA.

A correção confirmada é um grupo de decisões de pessoa (RD-28), guardado em um diário com autor e hora. Desfazer devolve as decisões que havia antes.

## 2. Princípios aplicados

Todos os de `.reversa/principles.md`. A promessa 6 do PRD manda: tudo aqui funciona com a IA desligada, pelos botões.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | **Só Super Admin corrige** (propõe, confirma e desfaz). Usuário comum conversa e pede explicação do que enxerga, e vê a marca de quem está editando | é a regra da mesa (006, RF-08): decisão se toma vendo a rede inteira. Abrir para o usuário comum é trocar uma linha na tabela de ações | usuário comum confirma no que enxerga | 🟡 decisão da bancada, o mantenedor pode vetar |
| D-02 | A IA do painel é o provedor já configurado no agente (`IA_PROVEDOR`), o mesmo do investigador. Cliente MCP de fora entra pelo mesmo servidor, com um acesso que a pessoa gera no painel (feature 012) | nada novo para configurar; Claude Code, OpenCode e Antigravity falam MCP | um provedor só para a conversa | 🟡 |
| D-03 | O servidor MCP é o próprio agente, em `POST /mcp`, escrito à mão sobre `http.server`: só `tools`, sem SSE e sem sessão de protocolo. Atende as duas eras da especificação: a do `initialize` (até `2025-11-25`) e a sem aperto de mão (`2026-07-28`) | nenhuma dependência nova; a especificação permite responder em JSON simples | SDK oficial; processo à parte | 🟢 |
| D-04 | O laço da conversa chama as ações pelo mesmo despachante do MCP, dentro do processo | a lista fechada e as recusas ficam em um lugar só | tabela de ferramentas duplicada | 🟢 |
| D-05 | Correção = decisões da RD-28 em grupo. Tirar é `rejeitada`; criar é `aceita` (prova `manual`, confiança 100); trocar porta ou vizinho é as duas juntas | o funil já sabe aplicar as duas; nenhuma fonte nova | tabela de ligações manuais à parte | 🟢 |
| D-06 | Diário `correcao` no SQLite: cada correção guarda as decisões que escreveu e as que havia antes. Toda decisão de pessoa entra nele, também as da mesa | desfazer vira devolver o que havia; a mesa ganha o desfazer de graça | desfazer só para o que veio da conversa | 🟢 |
| D-07 | Rascunho e conversa ficam **na memória** do agente, por usuário. O acesso MCP, que também ficava, foi para o banco (012, D-03). Rascunho parado por 30 min é descartado, e a marca sai. Parado é sem pedido da pessoa: a consulta do painel não conta, e a ação pedida pelo cliente MCP conta | não são decisão: perder no reinício do agente é aceitável | SQLite | 🟢 |
| D-08 | Ao vivo por consulta: a página pergunta o estado da conversa a cada 3 s com o painel aberto ou com algum rascunho ou marca à vista, e a cada 30 s no resto do tempo | o PHP fica entre o navegador e o agente; SSE prenderia um processo por usuário (006, D-04) | SSE, WebSocket | 🟢 |
| D-09 | A pergunta à IA roda em uma linha de execução do agente; o pedido volta na hora com `pensando`, e a resposta chega pela consulta | a IA pode levar mais que os 20 s que o PHP espera | segurar o pedido | 🟢 |
| D-10 | Vale quem confirma primeiro: cada item do rascunho guarda o número da última correção que viu. Se depois dele outra correção tocou a mesma ligação ou a mesma porta, a confirmação é recusada e o item fica marcado para revisão. Propor de novo é ter revisto | RF-10; sem trava: ninguém fica preso pelo rascunho parado de outro | trava de edição | 🟢 |
| D-11 | Voz pela Web Speech API do navegador, desligada até a pessoa ligar. Pede reconhecimento local quando o navegador oferece; se não, o aviso diz que o áudio pode ir para o serviço de voz do fabricante do navegador | o agente não recebe áudio; nada novo no servidor. **Trocada em 2026-12-26 pela D-05 da 014**, a pedido do mantenedor: com o motor de voz instalado, quem transcreve é o servidor. Sem ele, esta continua valendo | serviço de voz próprio | 🟡 |
| D-12 | Nas correções, as duas pontas são hosts. Ligação com segmento, proxy ou servidor não é corrigida aqui | cobre porta errada, vizinho errado, ligação que falta e ligação que não existe; o resto continua na mesa e na tag | corrigir qualquer nó | 🟡 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| O provedor de IA aceita `tools` (Thinker), ou responde em JSON (CLI) | sem os dois, a conversa por texto não anda, e os botões continuam |
| O cliente MCP de fora alcança a porta do agente | o mantenedor expõe a porta ou usa um túnel; o painel mostra o endereço que o módulo conhece |
| A CLI (`claude`, `codex`) fica mesmo sem ferramenta com as opções que o agente passa | a fala da pessoa vai crua para ela, que roda no container do agente, com o banco e os tokens ao alcance de um arquivo. Não foi conferido com a CLI de verdade (pergunta da 005 e da 009 em `BANCADA.md`): até lá, com provedor de CLI só o Super Admin conversa por texto |

## 5. Delta arquitetural

| Componente | Tipo de mudança | Resumo |
|---|---|---|
| `agente/conversa.py` | componente-novo | sessões por usuário, rascunho, as três ações, confirmar, desfazer, marcas e o laço com a IA |
| `agente/mcp.py` | componente-novo | despachante JSON-RPC do MCP sobre as três ações |
| `agente/banco.py` | tabela-nova | `correcao`, o diário; `decidir` passa a escrever nele |
| `agente/servidor.py` | rota-nova | `POST /api/v1/conversa` e `POST /mcp` |
| `topology/PortaoConversa.php`, `actions/TopologiaVivaConversa.php` | contrato-novo | portão: lista fechada, perfil, CSRF e o campo `usuario` |
| `assets/js/viva/conversa.js` | componente-novo | painel, formulário, voz, consulta e a camada de rascunho no Cytoscape |

### 5.1 As três ações

São as ferramentas do MCP e os botões do painel. O resultado é sempre um texto; recusa vem com `isError`.

| Ação | Argumentos | O que faz | Quem |
|---|---|---|---|
| `explicar_ligacao` | `ligacao` (`lig:…`) **ou** `host`; ou nada: o que está na tela da pessoa | Com `ligacao`: pontas (com o id de cada nó), portas, camada, estado, confiança, provas (para a IA e para o cliente MCP, só a fonte de cada uma), conflito, decisão de pessoa que houver, quem a está editando e as interfaces conhecidas de cada ponta. Com `host`: as ligações dele, uma por linha, com o id. Só lê | qualquer um, no que enxerga |
| `propor_correcao` | `ligacao`, `a`, `porta_a`, `b`, `porta_b`, `camada` (todos opcionais) | Só `ligacao`: propõe **tirar** a ligação. `ligacao` e pontas novas: propõe **trocar** (sai a antiga, entra a nova; o que não vier repete a antiga). Sem `ligacao`, com `a` e `b`: propõe **criar**. Escreve só no rascunho de quem pediu; propor de novo para a mesma ligação troca o item | Super Admin |
| `desfazer` | `correcao` (número) **ou** `ligacao`; ou nada | Com `ligacao` que tem item no rascunho: tira o item. Com `correcao`, ou `ligacao` com correção confirmada: põe no rascunho o **desfazer** dela, que também espera a confirmação. Sem argumento: esvazia o rascunho | Super Admin |

Regras das três:

- `a` e `b` são `host:<hostid>`, o hostid sozinho ou o nome visível do host, sem diferença de maiúscula nem de acento. Pelo nome vale o igual; na falta dele, o igual sem contar o separador (hífen, ponto, sublinhado, espaço); e, na falta dos dois, o único host que o contém. `host:` com id que não existe é recusa, e não nome; nome que casa com mais de um host é recusa, com até 5 candidatos. A ponta em outra visão do mesmo equipamento (RD-02) vai para a principal.
- Porta: se o agente conhece as interfaces do host, a porta tem de ser uma das que aceitam ligação entre dois hosts (sem diferença de maiúscula; vale o nome como o Zabbix o tem). Ficam de fora a interface VLAN (RD-13), o membro de LAG (RD-08) e a porta que dá em segmento (RD-18): com elas o funil desenharia a ligação em outro lugar, e o mapa não faria o que o rascunho prometeu. Se não conhece, texto com forma de porta física, de até 64 caracteres. Porta ausente é porta não identificada.
- Ao trocar, a porta acompanha o host: a ponta que muda de host não herda a porta da antiga.
- Ligação nova com porta não identificada é recusa quando os dois hosts já têm outra ligação no mapa: no funil a prova sem porta se junta à ligação do par (RD-15), e a nova não nasceria. Com as duas portas é outro cabo entre os mesmos hosts, se o funil concordar (regra seguinte).
- **O mapa tem de cumprir o que o item promete.** Antes de aceitar a proposta, e de novo ao confirmar, o agente ensaia o item no próprio funil, sem gravar nada: entre os hosts do item sai a ligação antiga, entra a nova, com a prova `manual`, e nenhuma outra ligação entre eles muda. Se não for assim, é recusa. É o que pega o que só o funil sabe: a ligação que uma pessoa tirou e que a prova nova traria de volta no lugar da prometida (a recusa diz qual correção desfazer ou, se a rejeição é de antes do diário, com que portas propor, como na regra seguinte), a ligação que mostra as duas portas mas é feita de uma prova de cada ponta, e a porta digitada que o LLDP já tornou segmento. O que o item faz o funil mudar **fora** desse par não é recusa: o host que perde a única ligação é ligado a quem o alcança pela VLAN ou pela rede IP (RD-18, RD-14), ou a quem o mede (RD-21), e o que ganha uma perde essa. Recusar deixaria sem correção toda ligação de uma rede assim. Essas ligações vão no item, em `sai` e `entra` (5.2), e a página as desenha antes do Confirmar. O item é desenhado sozinho: se, com os anteriores do rascunho aplicados ou com a rede de agora, o mapa não fosse ficar como ele desenhou, o confirmar para nele e o desenha de novo (5.2).
- Ligação nova que casa com uma rejeição de pessoa que ainda vale e guarda a fonte `manual` (a da mesa, sobre ligação que uma pessoa tinha criado) é recusa, com o número da correção a desfazer: pela RD-28 o funil a deixaria fora do mapa. Se a rejeição é de antes do diário (banco anterior a esta feature), não há o que desfazer, e a recusa diz com que portas propor: a decisão nova fica no lugar da rejeitada. A conferência se repete ao confirmar.
- `camada`: `fisica` (padrão ao criar) ou `virtual`. Ao trocar, a da ligação antiga; pedir outra é recusa. Pedir a mesma não é ponta nova: só com `ligacao`, o pedido continua sendo tirar.
- Argumento nulo ou vazio é o mesmo que ausente, também o que a ação não tem: é assim que muito modelo preenche o que não usa. No portão do PHP, que só atende a página, argumento fora da lista continua sendo `pedido_invalido`.
- Ligação que não existe e ligação que o usuário não enxerga respondem a mesma frase (RF-08).
- Não há ação para confirmar. Pedido fora da lista é recusado: no MCP, `-32602 Unknown tool`.
- Todo texto que vai para a IA, de dentro ou de fora, passa por `investigador.higienizar` (RD-26) e vai marcado como dado (RD-27). O id do segmento leva o nome da porta, e vai higienizado como ela; os outros ids de nó (host, proxy, servidor) não trazem texto do equipamento, e vão como são. O que vai para a pessoa, pelo botão, não precisa: passa pela visão dela.

### 5.2 `POST /api/v1/conversa` (PHP → agente)

Corpo: `{"usuario": {"id": "7", "nome": "Ana", "super": true, "hosts": null}, "pedido": {…}}`. `usuario` segue a regra da mesa (`hosts` é `null` só com `super`); `nome` é o nome de exibição da sessão do Zabbix, escrito pelo PHP, sem caractere de controle, até 60 caracteres. Token do agente, como nas outras rotas.

| `pedido.tipo` | Outros campos | Efeito | Quem |
|---|---|---|---|
| `estado` | `desde`, `assunto` | só devolve o estado | todos |
| `dizer` | `texto` (1 a 3.000 caracteres; eram 1.000 até a 014), `assunto`, `desde` | guarda a fala e chama a IA em outra linha de execução; volta na hora com `pensando: true`. Sem IA, responde com uma mensagem do agente dizendo para usar os botões. Um turno por usuário por vez e dois no agente: fora disso, e quando a IA falha ou os tokens do dia acabam, a resposta também é uma mensagem fixa do agente | todos; com provedor de CLI, só Super Admin (seção 4), e os outros recebem a mensagem fixa |
| `acao` | `nome`, `argumentos`, `desde` | uma das três ações, direto, sem IA; o resultado entra na conversa como mensagem do agente. `argumentos` pode faltar quando a ação não leva nenhum | conforme 5.1 |
| `confirmar` | `edicao` (obrigatório), `desde` | aplica os itens do rascunho que não estão para revisão; cada item vira uma correção do diário. `edicao` é a do último estado que a página mostrou: se o rascunho ganhou ou trocou item depois dela, nada é aplicado, e a resposta avisa e traz o rascunho de agora. Com um turno da IA em andamento (`pensando`), também não: ela ainda pode mexer no rascunho, e a resposta manda esperar. Os itens são aplicados na ordem, cada um ensaiado de novo no mapa que os anteriores deixaram: o que não cumpre mais a promessa (5.1) sai do rascunho com um aviso; o que cumpre, mas deixaria o mapa diferente do que desenhou, não é aplicado, e o confirmar para nele. O que já foi aplicado fica; o item volta com `sai` e `entra` refeitos e a `edicao` nova, os seguintes esperam com ele, e a pessoa confere e confirma de novo | Super Admin |
| `descartar` | `item` (número, opcional), `desde` | tira um item do rascunho, ou todos | Super Admin |
| `nova` | | esvazia a conversa; o rascunho fica. A resposta de um turno da IA que ainda estava em andamento não entra na conversa nova | todos |
| `correcoes` | | o estado, mais `correcoes` | Super Admin |
| `abrir_mcp`, `fechar_mcp` | `agente` (opcional), `desde` | cria, ou troca, e revoga o acesso ao `/mcp` do agente que este usuário usa na máquina dele (012). Sem `agente`, abrir vale para `outro`, e fechar, para todos os dele. `abrir_mcp` devolve o estado mais `mcp` | Super Admin |

`assunto` é `{"ligacao": "lig:…"}`, `{"host": "<hostid>"}` ou `null`. `desde` é o `n` da última mensagem que a página já tem (padrão 0), e vale em todo tipo de pedido: a resposta é sempre o estado.

Resposta `200`, o **estado**:

```json
{
  "versao": 12,
  "ia": "thinker",
  "pode_corrigir": true,
  "pensando": false,
  "mensagens": [{"n": 5, "de": "ia", "texto": "Proponho trocar a porta…", "em": 1798000000}],
  "edicao": 4,
  "rascunho": [{
    "n": 1, "tipo": "trocar", "texto": "Trocar a porta em 10.2-RB-POP-BETA: de ether1 para ether5",
    "sai": ["lig:0123456789ab"],
    "entra": [{"a": "host:101", "porta_a": "sfp1", "b": "host:102", "porta_b": "ether5", "camada": "fisica"}],
    "revisar": null
  }],
  "marcas": [{"ligacao": "lig:ba9876543210", "a": "host:103", "b": "host:104", "nome": "Bruno"}],
  "assunto": {"portas": {"host:101": ["sfp1", "sfp2"], "host:102": ["ether1", "ether5"]}}
}
```

- `versao`: número da última linha escrita no diário (correção ou desfazer). Mudou: a página busca o mapa de novo.
- `ia`: o provedor em uso, `nenhum` (também para quem não é Super Admin, com provedor de CLI), `indisponivel`, ou `limite` quando os tokens do dia acabaram (`IA_TOKENS_DIA`; a conversa gasta da mesma conta). Quem não é Super Admin gasta na conversa, por dia, até um décimo dessa conta: passou disso, é `limite` só para ele. O turno também para quando gasta o que restava.
- `mensagens`: só as de `n` maior que `desde`. `de` é `pessoa`, `ia` ou `agente` (resultado de botão, aviso, recusa). Só entra o que se imprime, e a quebra de linha. A conversa guarda as últimas 40. `desde` maior que o `n` da última mensagem é de antes de o agente reiniciar: a conversa recomeçou, e vêm todas.
- `edicao`: contador do rascunho deste usuário, que sobe a cada item que entra nele ou é trocado, por qualquer porta (botão, IA do painel ou cliente MCP), e quando o confirmar refaz o desenho de um item. `confirmar` devolve a que a página mostrou: assim só vira correção o que a pessoa viu (RF-06). Item tirado não muda a edição: do que ela viu, aplica-se o que ainda está lá.
- `rascunho`: os itens deste usuário, até 50. `tipo` é `tirar`, `trocar`, `criar` ou `desfazer`. `sai` são ids de ligações que deixam o mapa se confirmado; `entra`, as que passam a existir. Os dois vêm do ensaio no funil e valem para o mapa inteiro: primeiro a ligação do próprio item, depois o que o funil muda em outro lugar por causa dele (5.1). Por isso uma ponta de `entra` pode não ser host: `proxy:<id>` ou `servidor`, na ligação de gerência de quem fica sem vizinho, ou um segmento. São os do ensaio feito ao propor, com o item sozinho, contra o mapa daquela hora. O confirmar ensaia de novo e só aplica o item se o mapa ficar como ele desenhou: o de agora, sem as ligações de `sai`, com as de `entra`, e sem outra diferença; a que já saiu ou já entrou, por um item anterior ou pela rede, conta como feita. Se não, o confirmar para nele e refaz os dois (tabela acima). É o que acontece com dois itens que tiram as duas ligações de um host: nenhum mostra, sozinho, a ligação de gerência que só nasce com os dois. `revisar` é `null` ou `{"por": "<nome>", "em": <hora>}`: alguém decidiu antes na mesma ligação ou na mesma porta (D-10), por correção, por desfazer ou na mesa.
- `marcas`: itens dos rascunhos **dos outros**, só os que este usuário enxerga pelas duas pontas, uma por pessoa e par de nós. `ligacao` é o id da que está no mapa, e `null` na que ainda não existe. Desde a 013, a de quem define o tipo de um host é `{"host", "nome"}` (http-agente.md, **Quem corrige**).
- `assunto`: só quando o pedido trouxe `assunto` e o usuário o enxerga: de cada host do assunto, as interfaces que aceitam ligação (5.1), para o formulário.
- `correcoes` (só em `correcoes`): as 50 últimas, `{"n", "tipo", "texto", "nome", "feita_em", "desfeita_nome", "desfeita_em"}`; `tipo` inclui `decisao`, a decisão tomada na mesa.
- `acessos` (só para o Super Admin; feature 012): os agentes que ele conectou, `{"agente", "expira_em", "usado_em"}`. `agente` é `claude`, `codex`, `opencode`, `gemini`, `antigravity` ou `outro`; `usado_em` é nulo enquanto ninguém usou, e anda no máximo uma vez por minuto.
- `mcp` (só em `abrir_mcp`): `{"agente": "claude", "token": "…", "expira_em": <hora>}`, e `url` se o agente do mapa tem `MCP_URL`. O acesso vale 90 dias, é um por usuário e por agente, fica no banco (só o resumo do token) e sobrevive ao reinício. O token só é mostrado nessa resposta. O agente do mapa não tem a quem perguntar se o perfil do dono mudou: uma ação só é executada enquanto o painel dele segue chegando por esta rota como Super Admin. Uma hora sem pedido dele (conta rebaixada, desativada ou apagada no Zabbix, ou só a página fechada), e a ação é recusada; com o painel de volta, o mesmo acesso volta a servir. Se o painel chega como usuário comum, os acessos dele são apagados na hora. Pedido pelo `/mcp` não renova nada.

Erros: os do contrato (`400 pedido_invalido`, `503 sem_dados`, `500 erro_interno`), com frase fixa.

Confirmar e desfazer escrevem decisões: o funil roda antes da resposta, como na mesa.

### 5.3 `POST /mcp` (cliente MCP → agente)

`Authorization: Bearer <token do acesso>`; o token do agente do mapa **não** vale aqui. Sem token, ou com token errado, revogado ou vencido: `401`, com a mesma frase. Com o painel do dono há mais de uma hora sem consultar como Super Admin (5.2), o agente da pessoa conecta e lê a lista das ações, que é fixa, e `tools/call` devolve uma recusa (`isError`) que diz para abrir a página (012, D-04). `explicar_ligacao` sem argumento devolve o que está na tela dela: o assunto e o rascunho (012, D-05). Cabeçalho `Origin` presente: `403` (nenhum navegador fala com esta rota). `GET` e `DELETE`: `405`. Corpo de até 64 KiB, um objeto JSON-RPC; maior que isso: `413`. Resposta em `application/json`. Notificação (sem `id`): `202` sem corpo, e nada é executado.

Essas recusas do HTTP (`401`, `403`, `405`, `413`) vêm no formato de erro do agente, `{"erro","detalhe"}`. Corpo que não é JSON: `400` com `-32700`. Corpo que não é um pedido JSON-RPC (lote, `id` nulo, `params` que não é objeto): `400` com `-32600`. Falha do agente ao atender: `500` com `-32603`. O que veio no pedido não volta em mensagem de erro.

| Método | Era | Resposta |
|---|---|---|
| `initialize` | até `2025-11-25` | `protocolVersion` igual à pedida, se for `2025-03-26`, `2025-06-18` ou `2025-11-25`; senão `2025-11-25`. `capabilities: {"tools": {}}`, `serverInfo`, `instructions` |
| `notifications/initialized` | idem | `202` |
| `ping` | idem | `{}` |
| `server/discover` | `2026-07-28` | `supportedVersions`, `capabilities: {"tools": {}}`, `_meta` com `io.modelcontextprotocol/serverInfo`, `instructions`, `ttlMs`, `cacheScope` |
| `tools/list` | as duas | as três ações de 5.1, com `name`, `title`, `description` e `inputSchema` |
| `tools/call` | as duas | `{"content": [{"type": "text", "text": "…"}], "isError": false}` |

`supportedVersions` traz só `2026-07-28`: as anteriores se alcançam pelo `initialize`. `ttlMs` é 300000 e `cacheScope` é `private`; a especificação da era nova não foi conferida com um cliente de verdade, e os dois valores estão em `agente/mcp.py`.

O pedido é da era nova quando traz `params._meta["io.modelcontextprotocol/protocolVersion"]`. Nela: todo `result` leva `"resultType": "complete"`; `tools/list` leva `ttlMs` e `cacheScope`; os cabeçalhos `MCP-Protocol-Version`, `Mcp-Method` e, em `tools/call`, `Mcp-Name` têm de bater com o corpo (`400`, erro `-32020`); versão desconhecida é `400` com `-32022` e `data.supported`; argumento inválido é erro da ferramenta (`isError`). Na era antiga, argumento inválido é `-32602`. Método que não existe: `-32601` (na nova, com `404`). Ferramenta que não existe: `-32602`.

O que o cliente de fora propõe cai no rascunho do usuário dono do token, e aparece no mapa dele pela consulta do painel.

### 5.4 `topologia.viva.conversa` (navegador → PHP)

`POST` de formulário: `corpo` (o `pedido` de 5.2 em JSON, até 16 KiB) e `nt_csrf` (token CSRF da action). O portão confere o token, a lista fechada de `tipo` e de ações e o perfil, escreve `usuario` e repassa. Para o usuário comum, `hosts` é o que a API do Zabbix devolve para ele.

Resposta: o estado de 5.2. Em `abrir_mcp`, sem `mcp.url` válida do agente (`MCP_URL`), o PHP soma o endereço do agente que o módulo conhece, com `/mcp`, e `mcp.do_modulo: true`. Recusa do portão: HTTP `403` com `{"erro": "proibido"}`. As outras falhas: HTTP `200` com `{"erro", "detalhe"}`, como em `topologia.viva.dados`.

A página recebe no `#tv-config`, o JSON que a view já entrega com `urls.mesa` e `csrf.mesa`: `urls.conversa` e `csrf.conversa`. Sem `urls.conversa`, o botão não aparece.

### 5.5 O painel

- Botão **Conversa** na barra, para todos. Abre um `aside` ao lado do mapa, que cede a largura, como o dossiê.
- Com o painel aberto, a ligação ou o host clicado vira o **assunto** (no lugar do dossiê simples). O nome do host aberto e o rótulo da ligação contam como clique neles. O host achado pela busca da barra também vira, com o painel aberto ou não. Embaixo dele: **Explicar**, **Esta ligação não existe** e **Corrigir…**, que abre o formulário (porta de cada ponta e, para trocar o vizinho ou criar, o outro host). Com um host por assunto: **Explicar** e **Falta uma ligação…**.
- A conversa: lista de mensagens, campo de texto (Enter envia), e o aviso de `pensando`. Sem IA, o campo diz que a conversa por texto pede uma IA configurada, e os botões seguem.
- **Rascunho**: os itens, cada um com o texto e o botão **Remover**; **Confirmar** e **Descartar**. Item para revisão aparece com o aviso de quem confirmou antes e não é confirmado. O Confirmar devolve a `edicao` do rascunho que está na tela (5.2), fica desligado enquanto a IA pensa e espera um instante (1,5 s) a cada item que entra no rascunho ou muda nele, venha de quem vier e na resposta que for: a do pedido da própria pessoa, a da consulta, a de outro botão ou a da recusa do próprio Confirmar. A resposta não diz de quem é o item, e o pedido dela nem sempre traz um (o agente recusa, ou troca no lugar o que já estava): assim o clique duplo não aplica o que ninguém leu. Quando o agente para em um item (5.2), o aviso vem na conversa, o item continua na lista com o desenho de agora no mapa, e o Confirmar seguinte, depois da mesma espera, leva a edição nova.
- **Correções**: a lista do diário, com **Desfazer** em cada uma que ainda vale. Desfazer põe o item no rascunho; quem aplica é o Confirmar.
- **Conectar o meu agente (MCP)** (012): a escolha do agente, **Gerar acesso** e o texto pronto para colar nele, uma vez só, com o botão de copiar; `outro` mostra também o endereço e o token. A lista diz quais estão conectados, até quando e o último uso, cada um com o seu **Encerrar**.
- **Voz**: o microfone dita a fala e a envia uma vez, quando o reconhecimento termina: o do próprio computador manda palpites pelo caminho, mesmo sem `interimResults`, e só o último vale. Se ele cai no meio, a frase espera no campo. Falar cala a leitura em voz alta; a caixa "Ler as respostas" fala as respostas da IA. Os dois só aparecem se o navegador tiver a API, e o microfone pede o aceite da D-11 na primeira vez.
- No mapa: ligação que sai, tracejada e apagada; ligação que entra, tracejada na cor de destaque; ligação que outro está editando, com o nome dele. A camada é refeita a cada estado e a cada leitura do mapa, não entra no arranjo nem nas posições guardadas.
- Todo texto entra por `textContent` (RD-27).

## 6. Regras novas no `domain.md`

- **RD-31 Correção de pessoa.** Tirar, criar ou trocar uma ligação entre dois hosts é um grupo de decisões da RD-28, com autor, nome e hora, guardado no diário. Desfazer devolve as decisões que havia antes e ainda valem, e registra quem desfez e quando. A conta é pelo diário, por quem escreveu: onde uma correção mais nova, que ainda vale, decidiu de novo o mesmo id, a decisão fica, e essa correção passa a guardar o que havia antes das duas. O agente não desfaz sozinho. A rejeição que a correção escreve guarda as fontes da ligação sem a `manual`: decisão de pessoa não é fonte, e a decisão seguinte de uma pessoa pode trazer a ligação de volta. Tirar ou trocar uma ligação que tem a prova `manual` rejeita junto a decisão `aceita` de outro id que o funil juntou a ela (RD-15): sem isso ela ficaria no mapa.
- **RD-32 Rascunho.** O que a IA propõe é rascunho de quem pediu: não entra no funil, não muda o mapa de ninguém e expira parado. Só a confirmação da pessoa o torna correção, e só do que a página mostrou a ela. O rascunho só aceita o que o mapa cumpre: cada item é ensaiado no funil, sem gravar nada, ao ser proposto e ao ser confirmado. O item mostra tudo o que o ensaio muda no mapa, também a ligação que o funil cria ou tira em outro par por causa dele. Ele é desenhado sozinho e aplicado depois dos anteriores do rascunho: ao confirmar, só vira correção se o mapa ficar como ele desenhou; se não, é desenhado de novo e espera outra confirmação. Entre dois rascunhos na mesma ligação ou na mesma porta, vale o que for confirmado primeiro; o outro precisa ser revisto.

## 7. Fora desta entrega

- Usuário comum corrigindo (D-01).
- Corrigir ligação com segmento, proxy ou servidor (D-12).
- Refazer uma correção desfeita: a pessoa propõe de novo.
- Voz no servidor.
