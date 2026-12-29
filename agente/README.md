# Agente da Topologia Viva

Lê o Zabbix em modo somente leitura e entrega a topologia ao módulo PHP. Python 3.12, só biblioteca padrão.

## Subir

Em um Zabbix de verdade, siga o [guia de instalação](../docs/INSTALACAO.md): ele cria o usuário só de leitura, preenche o `.env` e confere cada passo.

Sem Zabbix, para demonstrar: copie o `.env.exemplo` para `.env` e deixe nele só `AGENTE_VERSAO=local`, um `AGENTE_TOKEN` e `ZABBIX_AMOSTRA=/app/agente/tests/fixtures/zabbix-amostra.json`. Depois, `docker compose up -d --build`: o `/saude` responde com 14 hosts.

`/saude` devolve `503` enquanto a primeira leitura não termina e quando a última tem mais de 300 s.

## Atualizar e voltar atrás

Os comandos estão no guia: [atualizar](../docs/INSTALACAO.md#16-atualizar), [voltar atrás](../docs/INSTALACAO.md#17-voltar-atrás) e a [cópia do `agente.sqlite`](../docs/INSTALACAO.md#15-cópia-de-segurança). Aqui, só o porquê da ordem.

- **O módulo primeiro.** Módulo novo com agente antigo é o lado fechado: o que o módulo não conhece ele não mostra, e criar mapa e conversa avisam que o agente tem de ser atualizado. Agente novo com módulo antigo, não: o filtro de permissão antigo não conhece o que o agente novo manda só para ele (os campos `tag_em`, `ausentes` e `grafias`, na seção [Mapas](#mapas)), e o usuário restrito pode receber nome de mapa que o novo esconde.
- **Voltar o agente pede o banco de antes.** O agente novo acrescenta tabelas e colunas, e o anterior pode falhar com elas. O que foi decidido e corrigido depois da cópia se perde.

## Rotas

O contrato completo está em `_reversa_sdd/contratos/http-agente.md`. Fora o `/saude` e o `/mcp`, toda rota exige `Authorization: Bearer <AGENTE_TOKEN>`. O `/mcp` tem token próprio, um por agente que a pessoa conecta.

| Rota | Devolve |
|---|---|
| `GET /saude` | se o agente leu o Zabbix há pouco |
| `GET /api/v1/topologia?mapa=<id>` | a rede inteira, ou os hosts de um mapa com os vizinhos diretos; sem `mapa`, `todos` |
| `GET /api/v1/vizinhanca?host=<hostid>&saltos=1..4` | o recorte ao redor de um host; sem `saltos`, 1 |
| `GET /api/v1/mapas` | a lista de mapas, com o pior estado entre os hosts de cada um. Só há mapa com motivo (seção [Mapas](#mapas), abaixo) |
| `GET /api/v1/tags` | as tags do cadastro dos hosts, com quem tem cada uma: é de onde o Criar mapa escolhe |
| `GET /api/v1/trafego?host=&porta=` | os itens de tráfego que uma pessoa associou a uma porta, para o módulo |
| `GET /api/v1/ligacao/<id>` | uma ligação, com as provas |
| `GET /api/v1/coleta` | a escada de coleta: o próximo passo de cada host sem vizinhança medida (seção própria, abaixo) |
| `POST /api/v1/a2ui` | a mesa de investigação: um array de envelopes A2UI 1.0 (seção própria, abaixo) |
| `POST /api/v1/conversa` | a conversa no mapa: o estado da conversa de um usuário (seção própria, abaixo) |
| `GET` e `POST /api/v1/posicao` | a posição padrão de um mapa (RD-39): ler, salvar e tirar |
| `GET` e `POST /api/v1/copia` | a cópia do que as pessoas definiram (RD-40): baixar, conferir e restaurar, também em outro Zabbix |
| `POST /api/v1/voz` | o texto de uma fala gravada na página, com o motor de voz ligado (seção própria, abaixo) |
| `POST /mcp` | o servidor MCP, para o agente que a pessoa usa na máquina dela, com o acesso que ela gera no painel (idem) |

```bash
curl -s -H "Authorization: Bearer $AGENTE_TOKEN" 'http://127.0.0.1:8090/api/v1/vizinhanca?host=113&saltos=2'
```

Erros vêm como `{"erro":"<código>","detalhe":"<frase>"}`: `400 pedido_invalido` (parâmetro ausente, repetido ou fora do formato, ou pedido malformado), `401 nao_autorizado`, `404 nao_encontrado` (rota, mapa, host ou ligação que não existe) e `503 sem_dados` (nenhuma leitura completa ainda). Os `POST` são os da tabela: qualquer outro método, ou `POST` em outro caminho, recebe `401` sem o token e `404` com ele, inclusive em `/saude`. No `/mcp`, `GET` e `DELETE` recebem `405`. Leitura velha continua sendo servida: quem chama decide pelo `gerado_em`.

Conexão que fica 10 s sem mandar o pedido inteiro é fechada, sem resposta. O agente não limita o número de conexões: mantenha a porta publicada só para o servidor web do Zabbix, como no `docker-compose.yml`.

Cada host traz `medido_por`: o proxy (ou o servidor) que o mede, com nome e estado. O nó do proxy só aparece em `nos` para o host sem vizinhança; é pelo `medido_por` que a tela escreve "Sem visão de N hosts: proxy X fora".

Nas rotas `GET` o agente não conhece permissão de usuário. Quem recorta a resposta ao que cada um enxerga é o módulo PHP; por isso o navegador nunca fala direto com o agente. A exceção é a mesa: lá o PHP diz quem é o usuário e quais hosts ele enxerga, e o agente monta a tela só com eles.

## Mapas

Um mapa (submapa) só existe com motivo (RD-30). Há três jeitos de criar um, e nenhum mapa nasce sozinho:

| Jeito | Como | Na lista de mapas |
|---|---|---|
| Mapa do Zabbix | desenhe o mapa no Zabbix, com os hosts, e compartilhe com o usuário do agente | `zabbix:<sysmapid>`, `"origem":"zabbix"`, com o nome do mapa. O que tem `DESATIVADO` no nome fica de fora |
| Tag no host | no Zabbix, abra o cadastro do host, aba **Tags**, e crie a tag `tv:mapa` com o nome do mapa no valor | `tag:<12 hexadecimais>`, `"origem":"tag"`: um mapa por nome, com todos os hosts que têm a tag |
| Criar na página | na Topologia Viva, como Super Admin, crie o mapa e escolha os hosts que entram nele, um a um ou por uma tag que eles já têm | `manual:<12 hexadecimais>`, `"origem":"manual"`; fica no SQLite do agente (`DADOS_DIR`) |

> **A tag `tv:mapa` é uma tag do host: ela é posta no próprio host, na aba Tags do cadastro dele.** Tag de item, de trigger ou herdada de template não cria mapa: o agente só lê as tags do cadastro do host.

Como a tag é lida:

- O nome do mapa é o valor em uma linha, sem espaço nas pontas e com um só por dentro. Valor vazio, ou com mais de 64 caracteres, é ignorado.
- `Anel Norte` e `ANEL NORTE` são o mesmo mapa, e aparece a grafia do host de menor hostid; para quem não enxerga todos os hosts, a do menor que ele enxerga. O id sai do nome, e por isso não muda quando entra ou sai host.
- O host com várias tags `tv:mapa` entra em cada um dos mapas.
- De um equipamento cadastrado em vários hosts com o mesmo IP (RD-02), a tag de qualquer um põe no mapa o host que responde por ele.
- O mapa aparece na leitura de estrutura seguinte (`CICLO_ESTRUTURA_S`, 15 minutos) e some quando a tag sai do último host.

O mapa criado por tag guarda a tag, e não os hosts: a cada leitura de estrutura entra quem a ganhou e sai quem a perdeu. Várias tags somam. Se ninguém mais a tem, o mapa sai da lista, continua guardado e volta quando um host a ganhar.

O host que não está em mapa nenhum não fica perdido: continua no mapa total (`mapa=todos`) e é achado pela busca da página. O recorte que o investigador de IA sugere só vira mapa (`"origem":"ia"`) quando uma pessoa o aceita na mesa. O mapa criado na página e o recorte aceito se apagam na mesa, aba **Mapas**.

Para quem não enxerga todos os hosts de um mapa, o módulo entrega o do Zabbix e o de tag só com os hosts visíveis; o criado na página e o aceito só aparecem para quem enxerga todos os hosts deles. O agente não conhece permissão, e manda ao módulo três campos que a página nunca recebe:

- `tag_em`, no mapa de tag: quando a tag está só em outra visão do equipamento (RD-02), diz qual host a tem. O nome do mapa é o valor da tag, e o host só fica no mapa de quem enxerga um host que tem a tag.
- `ausentes`, no mapa criado e no aceito: os hosts com que o mapa foi guardado e que saíram da leitura, apagados ou desativados no Zabbix. Eles saem do desenho e continuam contando: quem não enxergava um deles segue sem o mapa. Se o host foi apagado, o mapa fica só para o Super Admin, até ser refeito sem ele: o criado, salvando de novo; o aceito, apagando e aceitando outra sugestão.
- `grafias`, no mapa de tag cujos hosts escrevem o nome de jeitos diferentes: a de cada host que tem a tag. O módulo mostra a do menor hostid que o usuário enxerga, para o nome não denunciar o host que ele não vê.

## Variáveis

| Nome | Padrão | Uso |
|---|---|---|
| `ZABBIX_URL` | obrigatória | endereço da API; o agente completa `/api_jsonrpc.php` se faltar |
| `ZABBIX_TOKEN` | obrigatória | token de API de um usuário somente leitura |
| `ZABBIX_AMOSTRA` | vazio | caminho do JSON de amostra; dispensa as duas acima |
| `ZABBIX_CA` | vazio | arquivo da CA própria; a verificação TLS nunca é desligada |
| `AGENTE_TOKEN` | obrigatória | segredo entre o PHP e o agente, 24 caracteres ou mais |
| `AGENTE_PORTA` | `8090` | porta HTTP |
| `CICLO_ESTRUTURA_S` | `900` | hosts, mapas e itens de vizinhança |
| `CICLO_ESTADO_S` | `60` | `icmpping`, status de porta, problemas e proxies |
| `CHAVES_STATUS` | `snmp.net.status.if*,net.if.status[*,ifOperStatus[*` | chaves dos itens de status de porta, separadas por vírgula |
| `DADOS_DIR` | `/dados` | `copias/`, com a cópia de cada dia (RD-40), e o `agente.sqlite`: memória de provas, decisões, diário das correções, mapas criados na página e recortes aceitos na mesa, respostas da IA e contagem de coletas LLDP vazias. Com a voz ligada, também a pasta `voz`, com o modelo e o log do motor |
| `IA_PROVEDOR` | `thinker` | `thinker`, `claude`, `codex` ou `nenhum`; outro valor é erro de configuração. Sem o endereço ou o token do provedor escolhido, vale `nenhum`, com aviso no log |
| `IA_URL` | vazio | base da API compatível com OpenAI, como `https://thinker.exemplo/v1`; o agente completa `/chat/completions` |
| `IA_CHAVE` | vazio | chave da API (`Authorization: Bearer`); no `codex`, a chave da OpenAI |
| `IA_MODELO` | vazio | nome do modelo no provedor |
| `IA_CASOS_CICLO` | `40` | perguntas novas à IA por ciclo de estrutura: casos, nomes de mapa e saídas SSH. Resposta guardada não conta; `0` desliga as perguntas e mantém as guardadas |
| `IA_TOKENS_DIA` | `300000` | teto de tokens por dia (UTC), contado no SQLite: vale depois de reiniciar. Um caso em andamento para ao gastar o que resta |
| `CLAUDE_CODE_OAUTH_TOKEN` | vazio | token da assinatura Claude, de `claude setup-token` |
| `HTTPS_PROXY`, `HTTP_PROXY`, `NO_PROXY`, `NODE_EXTRA_CA_CERTS` | vazio | o proxy e a CA da empresa, para as CLIs saírem do servidor. São as únicas variáveis do agente que passam para elas, além do token |
| `MCP_URL` | vazio | endereço do `/mcp` como a máquina de quem usa o próprio agente o alcança: `https://zabbix.exemplo/topologia-viva`, o caminho do [passo 12 do guia](../docs/INSTALACAO.md#12-o-caminho-https-para-o-agente-de-ia-de-cada-pessoa); o agente completa `/mcp`. Sem ele, o painel mostra o endereço que o módulo conhece |
| `VOZ_PROVEDOR` | `nenhum` | `hex` ou `nenhum`; outro valor é erro de configuração. `hex` pede a imagem do alvo `voz` |
| `VOZ_MODELO` | `parakeet_v3` | o id de um modelo do Hex; o padrão entende português |
| `VOZ_COMANDO` | `hex` | o executável do motor, sem argumentos |

Faltando uma obrigatória, o processo sai com código 2 e diz qual.

## Investigador de IA

Opcional. As regras montam o mapa sozinhas; a IA só recebe o que elas não fecharam (nome que serve a mais de um host, porta em conflito, host sem vizinho) e devolve propostas com prova citada. Cada proposta entra no mapa com confiança de até 60 e espera a decisão de uma pessoa.

| `IA_PROVEDOR` | Precisa de | Como fala |
|---|---|---|
| `thinker` | `IA_URL` (e `IA_CHAVE`, `IA_MODELO` se o provedor pedir) | `POST {IA_URL}/chat/completions` com ferramentas de leitura; se o provedor recusar `tools`, uma pergunta só, com resposta em JSON |
| `claude` | `CLAUDE_CODE_OAUTH_TOKEN` e a imagem do alvo `cli` ou `voz-cli` | `claude -p`, sem ferramentas, uma pergunta por caso; na conversa, até três por fala, para ela ler antes de propor |
| `codex` | `IA_CHAVE`, ou o `auth.json` do `codex login` em `DADOS_DIR/cli`, e a imagem do alvo `cli` ou `voz-cli` | `codex exec`, em sandbox somente leitura e com as ferramentas desligadas por `-c` (a conferir na bancada antes de usar: veja `BANCADA.md`) |
| `nenhum` | nada | sem IA |

Sem `IA_URL` ou sem token, o agente avisa no log e segue sem IA. A imagem padrão não traz Node: para `claude` e `codex`, monte a sua com `docker build --target cli agente`. Ela não é publicada, porque leva programas de terceiros; o passo a passo está em [docs/CONVERSA.md](../docs/CONVERSA.md#falar-no-painel-com-a-sua-assinatura).

O que sai para a IA passa antes por uma função só (`investigador.higienizar`): ficam as palavras que existem no nome de algum host ou no vocabulário de rede, e o resto vira `[…]`, assim como número de 6 dígitos ou mais, mesmo escrito com pontuação, espaço ou letra no meio (telefone, documento, IP), e tudo o que tem forma de MAC ou de IPv6. Nome de estação de rádio nunca vai. As respostas ficam guardadas pelo hash do material: sem mudança na rede, o ciclo seguinte não gasta chamada. O prompt está em `agente/prompts/investigador.md` e pode ser editado sem mexer em código.

Regra antes de IA: a proposta entra depois das regras e não muda o que elas fizeram. A prova citada tem de estar no material dos dois hosts, e uma delas tem de ser porta ou descrição de um que traz o nome do outro; porta que as regras já ligaram não recebe outro cabo; par que uma pessoa rejeitou não volta. A resposta guardada passa por essa conferência de novo a cada ciclo, e cai quando a rede deixa de sustentá-la.

A fila de cada ciclo, por valor: nomes ambíguos, portas em conflito, hosts sem vizinho com indício, hosts sem vizinho sem indício (só com ferramentas) e, no fim, as saídas SSH de formato desconhecido. Nessas, a IA só lê a tabela de vizinhos: recebe as linhas que trazem porta ou nome de host, já higienizadas, e cada campo que devolve precisa existir literalmente nelas. Quem casa o nome lido com um host é a regra (RD-02), e só pelo nome inteiro (exato ou sem o prefixo numérico: sufixo e IP não valem, porque a higienização pode ter escondido parte do nome). O que sai é proposta, com confiança 60, nunca prova `ssh`: entra depois das regras, só com porta que o Zabbix conhece, e espera a decisão na mesa. Porta com mais de um vizinho lido é segmento, e as propostas dela saem sem a porta local.

Com a IA ligada, o `/saude` troca `"ia"` pelo provedor em uso, ou por `"indisponivel"` desde a última pergunta que falhou, e soma `"investigador": {"casos", "propostas", "descartadas", "tokens"}`: casos respondidos no último ciclo, propostas em vigor, propostas que o validador recusou e tokens gastos hoje.

## Permissões do token

O usuário, o grupo, o papel com os cinco métodos e o que muda no 8.0 estão no [passo 8 do guia](../docs/INSTALACAO.md#8-criar-o-usuário-do-agente). O agente recusa qualquer método que não seja `*.get` antes de chegar à rede. Se o papel negar um método, o log diz qual.

## Escada de coleta

`GET /api/v1/coleta`, com o mesmo `Authorization: Bearer <AGENTE_TOKEN>`, diz o próximo meio de descobrir o vizinho de cada host sem vizinhança medida (LLDP, CDP, SSH ou rádio):

```bash
curl -s -H "Authorization: Bearer $AGENTE_TOKEN" http://127.0.0.1:8090/api/v1/coleta
# {"degraus":[{"host":"104","nome":"10.4-SWT-DELTA","fabricante":"datacom","degrau":"aplicar_snmp",
#              "motivo":"O host responde por SNMP e não tem item LLDP.","template":"TV Vizinhança por SNMP Datacom"}]}
```

De um equipamento cadastrado em vários hosts com o mesmo IP entra um só (RD-02): o que já tem o item; senão, o de proxy no ar e com SNMP. O código (`coleta._degrau`) confere nesta ordem e para no primeiro que servir:

| Ordem | Degrau | Quando |
|---|---|---|
| 1 | `cego` | o proxy que mede o host está fora (`state` 1) e o host não tem vizinhança medida. `icmpping` parado com o proxy no ar deixa o nó cego no mapa (RD-22), mas não muda o degrau |
| 2 | `formato_desconhecido` | o item `ssh.run[tv.ssh.vizinhos,…]` trouxe saída que nenhum leitor entende. Vale mesmo para quem já tem vizinhança medida. Com IA ligada, o investigador lê a tabela e propõe as ligações na mesa, e o motivo diz isso; o host só sai do degrau quando houver leitor para o formato |
| 3 | fora da escada | host ligado por `sinal[...]`, ou com ligação provada por LLDP, CDP ou SSH, vista de qualquer ponta ou lembrada (RD-20). Exceção: se o `tv.lldp.rem.walk` dele veio vazio em duas coletas seguidas e ele não tem outra tabela, continua na escada (RD-19) |
| 3b | `roteador` | rádio Ubiquiti airOS (pelo nome do template) sem nenhuma ligação além da gerência: o SNMP dele não publica vizinhança, e o template vai no switch ou roteador da torre. Sai da escada com qualquer ligação, venha do mapa, da descrição, da tag ou da rede IP do roteador |
| 4 | `tag` (coleta sem host) | a coleta funciona (SSH com saída lida, ou item LLDP ou CDP com linha) e não mostra vizinho direto que seja host do Zabbix. No MikroTik, quem só aparece em VLAN com outros não é vizinho direto (RD-18) |
| 5 | `ssh` ou `aguardar_coleta` | fabricante MikroTik, Huawei ou Datacom e: tag `tv:sem-lldp-snmp` no host, ou nenhuma interface SNMP disponível. Com o template SSH já vinculado e sem saída, o degrau é `aguardar_coleta`, e o motivo manda conferir as macros |
| 6 | `tag` (sem MIB) | tag `tv:sem-lldp-snmp` em fabricante sem coleta por SSH |
| 7 | `liberar_mib` | o host tem item LLDP ou CDP e o `tv.lldp.rem.walk` veio vazio em duas coletas seguidas (`lastclock` distintos). Vazio é texto em branco, só aviso do SNMP, só valores vazios ou, no MikroTik, só a tabela do `/ip neighbor`; e, no Zabbix 8.0, item não suportado com `No Such …` no erro: sem a hora da coleta, conta outra a cada hora com a interface SNMP do item respondendo. Se o `tv.lldp.loc.walk` trouxe portas, o degrau é `outra_ponta`: a MIB está visível, e quem não anuncia é o outro lado, ou há no meio um switch de terceiro, que não repassa LLDP |
| 8 | `aguardar_coleta` | o item LLDP ou CDP existe e ainda não trouxe vizinho: é a espera da segunda coleta |
| 9 | `aplicar_snmp` | há SNMP disponível e nenhum item LLDP. O campo `template` traz o do fabricante: MikroTik e Datacom têm o próprio |
| 10 | `tag` | o resto: só ping ou web, sem fabricante com SSH |

`aguardar_coleta` é o host que já tem o template e ainda não tem coleta. É um degrau à parte de `aplicar_snmp` e de `ssh` porque a tela escreve uma ação por degrau, e a desses dois é vincular o template. O campo `template` só vem preenchido quando há template a vincular.

O degrau `tag` acaba quando o vizinho já é conhecido: o host declara por `nt:uplink` ou `nt:parent`, a outra ponta o mede, ou a tabela de IPs de um roteador ou uma VLAN (RD-18) mostra onde ele está. Fora dele e do `roteador`, a tag não tira o host da lista.

O agente não abre SSH. Ele lê o texto que o Zabbix coletou com os templates de `templates/tv_vizinhanca_*.yaml`: MikroTik (`/ip neighbor print terse`, `/interface vlan print terse`) e Huawei (`display lldp neighbor brief`) têm leitor em `agente/coleta.py`. O fabricante vem do nome do template vinculado ao host. A contagem de coletas vazias fica no SQLite (`DADOS_DIR`): reiniciar o agente não recomeça a conta. O passo a passo de cada degrau está em `docs/COLETA.md`.

## Mesa de investigação

`POST /api/v1/a2ui` devolve a tela da mesa, pronta para o renderizador A2UI 1.0 do módulo: sempre `deleteSurface` e `createSurface` da superfície `mesa`. O contrato dos componentes e dos dados é `_reversa_forward/006-mesa-a2ui/catalogo.md`. Quem chama é o PHP (`topologia.viva.mesa`), que confere o perfil e escreve `usuario`:

```bash
curl -s -H "Authorization: Bearer $AGENTE_TOKEN" -H 'Content-Type: application/json' \
  -d '{"abrir":"conflito","usuario":{"id":"1","super":true,"hosts":null}}' http://127.0.0.1:8090/api/v1/a2ui
```

| Pedido | Tela |
|---|---|
| `{"abrir":"dossie","alvo":"lig:…"}` | a ligação explicada: cartão, provas de cada ponta com o peso da RD-14 e a vizinhança de um salto |
| `{"abrir":"fila"}` | as propostas da IA que ninguém decidiu, uma por vez, da mais confiável para a menos, com Aceitar, Rejeitar e Pular |
| `{"abrir":"conflito"}` | as duas versões de uma porta que aponta para dois hosts (RD-17); ficar com uma rejeita a outra |
| `{"abrir":"escada"}` | os degraus da escada de coleta, com o passo de cada host |
| `{"abrir":"mapas"}` | os recortes que o investigador sugeriu, para aceitar com o nome que a pessoa deixar; e os mapas já guardados, os criados na página e os aceitos, cada um com **Apagar** |
| `{"mensagem":<envelope de ação>}` | a tela seguinte: `aceitar_ligacao`, `rejeitar_ligacao`, `pular_ligacao`, `resolver_conflito`, `aceitar_mapa`, `salvar_mapa`, `apagar_mapa` ou `abrir_dossie` |

Todo pedido leva `"usuario":{"id","super","hosts"}`. `hosts` é a lista de hostids que o usuário enxerga, ou `null` para o Super Admin, e só para ele.

- **Quem decide.** Só Super Admin decide e abre `fila`, `conflito`, `escada` e `mapas`. O portão do PHP já barra; se mesmo assim chegar, o agente responde `400 pedido_invalido`.
- **O que o usuário comum vê.** Só o dossiê, e só com o que está em `usuario.hosts`: ligação com ponta oculta responde igual a ligação que não existe; host oculto não entra na vizinhança; a marca de conflito some se a outra versão da porta é de host oculto; o motivo da IA e o nome do mapa do Zabbix que serviu de prova, que são texto livre, aparecem só para o Super Admin.
- **Decisão.** Vai para o SQLite com o id do usuário e a hora: a aceita vira prova `manual`, confiança 100; a rejeitada some e só volta com prova de fonte nova de base 85 ou mais (RD-28). Antes de responder, o agente refaz o resultado com a leitura que já tem, sem ir ao Zabbix: a tela busca o mapa de novo assim que a resposta chega, e já recebe a decisão. Se essa conta falhar, a decisão vale no ciclo seguinte, de estado ou de estrutura, e até lá a mesa já tira da fila o que foi decidido. Só se decide o que ainda espera decisão: ação repetida, ou sobre ligação decidida em outra tela, devolve uma tela que explica e mostra a próxima.
- **Mapa aceito.** Fica no SQLite com o nome escolhido (uma linha, até 40 caracteres, sem caractere de controle) e entra em `GET /api/v1/mapas` com `"origem":"ia"` na mesma hora, pela mesma conta.
- **Mapa criado na página.** `salvar_mapa` leva `{"nome", "hosts", "tags"?, "id"?}`: o nome com a mesma limpeza, de 1 a 500 hostids em texto, sem repetição, e até 20 tags, com as quais a lista de hosts pode vir vazia. Sem `id` cria o mapa, com `"origem":"manual"` e um id `manual:…` que não muda mais; com o `id` de um mapa criado antes, troca o nome, os hosts e as tags dele. Hostid que não está na leitura é ignorado; se o mapa não tiver nenhum host, nada é gravado e a tela diz por quê. `apagar_mapa` leva `{"id"}`, de um mapa criado ou de um recorte aceito. As duas respondem com a tela dos mapas, com o aviso do que foi feito; o contrato inteiro, com o pedido e a resposta, está na seção 6 do `catalogo.md`.
- **Texto é dado.** A IA não gera A2UI. Nome de host, porta, descrição e motivo da IA entram só no `dataModel`; nos componentes ficam apenas os rótulos escritos no código.

Fila vazia e ligação já decidida não são erro: a resposta é `200` com uma tela de um texto só. Pedido fora do contrato é `400`; se a mesa não conseguir montar a resposta (banco fora, por exemplo), `500 erro_interno`, com frase fixa.

## Conversa no mapa

Seis ações, e só elas: `explicar_ligacao`, `propor_correcao`, `definir_tipo`, `procurar_itens`, `associar_item` e `desfazer`. Chegam por três portas, que dão no mesmo código (`agente/conversa.py`, pelo despachante de `agente/mcp.py`): os botões do painel, a IA do painel e um cliente MCP de fora. O contrato é `_reversa_forward/009-conversa-no-mapa/roadmap.md`, e o guia de uso, `docs/CONVERSA.md`.

- **Rascunho.** Propor e desfazer só escrevem no rascunho de quem pediu, na memória do agente. Parado por 30 minutos, ele some. O mapa de todos só muda quando a pessoa confirma no painel, e não existe ação para confirmar. Cada item é ensaiado no funil, sem gravar, ao ser proposto e ao ser confirmado: o rascunho só aceita o que o mapa cumpre, e o item leva em `sai` e `entra` tudo o que o ensaio muda no mapa, também em outro par (a ligação de rede IP ou de gerência de quem fica sem vizinho). `confirmar` leva a `edicao` do rascunho que a página mostrou, e o que entrou depois dela não é aplicado. Cada item é desenhado sozinho e aplicado na ordem, ensaiado de novo no mapa que os anteriores deixaram: se o mapa não fosse ficar como ele desenhou, o confirmar para nele, refaz o `sai` e o `entra`, sobe a `edicao`, e a pessoa confirma de novo.
- **Correção.** Cada item confirmado é uma correção: um grupo de decisões de pessoa (RD-28), guardado no diário do SQLite com autor, nome e hora. Desfazer devolve as decisões que havia antes. As decisões da mesa também entram no diário.
- **Quem pode.** Propõe, confirma, desfaz e conecta o próprio agente quem corrige: o Super Admin e quem está nos grupos que ele escolheu, cada um só no que enxerga. O portão do PHP é quem diz, em `usuario.corrige`. Os demais conversam e pedem explicação do que enxergam. O que a pessoa não vê responde igual ao que não existe.
- **IA.** A do painel é o provedor de `IA_PROVEDOR`, e gasta da mesma conta de `IA_TOKENS_DIA`; quem não é Super Admin, até um décimo dela por dia. Com provedor de CLI (`claude`, `codex`), só o Super Admin conversa por texto: a assinatura é de uma pessoa, e no `codex` a bancada ainda não conferiu que ele fica sem ferramenta (`BANCADA.md`). Quando a IA não responde, o painel diz por quê (código vencido, plano, limite ou servidor sem saída), pelo número do erro: o texto do provedor não vai adiante. O prompt está em `agente/prompts/conversa.md`. O que vai para ela, e para o cliente de fora, passa por `investigador.higienizar` e vai entre `<dados>` e `</dados>`. Sem IA, os botões fazem tudo.

`POST /api/v1/conversa` é chamado pelo PHP (`topologia.viva.conversa`), que confere o perfil e escreve `usuario`:

```bash
curl -s -H "Authorization: Bearer $AGENTE_TOKEN" -H 'Content-Type: application/json' \
  -d '{"usuario":{"id":"1","nome":"Ana","super":true,"corrige":true,"hosts":null},"pedido":{"tipo":"acao","nome":"explicar_ligacao","argumentos":{"host":"10.1-CRS-POP-ALFA"}}}' \
  http://127.0.0.1:8090/api/v1/conversa
```

`POST /mcp` atende o agente que a pessoa usa na máquina dela (Claude Code, Codex, OpenCode e outros), nas duas eras da especificação: a do `initialize` e a sem aperto de mão. O acesso ela gera no painel: é um por agente, vale 90 dias e fica no SQLite, só com o resumo do token. Conectar e ler a lista das ações pode a qualquer hora; executar, só enquanto o painel do dono segue consultando como quem corrige, porque quem confere o perfil é o PHP: uma hora sem essa consulta, e a ação volta como recusa, até ele voltar. A ação roda com os hosts que o dono enxerga, e o Super Admin vê e encerra o acesso de qualquer um. `explicar_ligacao` sem argumento devolve o que está na tela da pessoa: o selecionado no mapa e o rascunho. O token do agente do mapa não vale nessa rota, e pedido com `Origin` é recusado: nenhum navegador fala com ela.

## Voz no servidor

Opcional (RD-37). Com `VOZ_PROVEDOR=hex`, o agente sobe o motor do [Hex](https://github.com/anomalyco/hex) como filho (`hex service --embedded`) e transcreve em `POST /api/v1/voz` a fala que a página gravou. Como ligar, o que pede da máquina e o servidor sem internet estão em [CONVERSA.md](../docs/CONVERSA.md#ligar-a-voz-no-servidor).

- **O motor.** Atende só em `127.0.0.1`, em porta sorteada e com um token que só o agente recebe. O ambiente dele é mínimo: não leva os segredos do agente, nem as variáveis com que o Hex guardaria áudio. Passam o proxy (`HTTPS_PROXY`, `NO_PROXY`…) e o `HF_ENDPOINT`, porque é ele quem baixa o modelo. O `HF_ENDPOINT` só vale com `https`; o proxy não foi conferido. Fechar a entrada padrão o encerra, e assim ele morre com o agente.
- **O que ele ocupa.** Até 4 dos núcleos que o agente pode usar, com prioridade menor que a do resto do agente (`nice` 10), e só no Linux. Diante dos outros programas da máquina a prioridade não conta, porque o container tem a dele: ali o que vale é o limite de núcleos, e o `cpu_shares` do compose. Se a memória acaba, o sistema encerra o motor, e não o agente.
- **Se ele cai**, sobe de novo sozinho. Se não sobe, se o modelo não vem ou se ele cai três vezes sem transcrever nada entre elas, o log diz por quê, e o agente tenta de novo a cada 5 minutos. Quando ele recusa uma fala, o log traz o código do erro. O mapa não espera por nada disso.
- **Ruído não é fala.** Quem os separa é um segundo arquivo da pasta `models`, o `silero-vad*.gguf`, que o motor baixa por fora. Sem ele o motor transcreve assim mesmo, e ruído vira frase. Por isso, se ele não chega em 20 s, a voz fica fora, e o log diz o que falta.
- **Uma fala por vez**, de até 2 min 10 s, em WAV PCM de 16 bits, mono, de 16 kHz. Quem chega com o motor ocupado espera até 20 s. Em 80 s, com a espera, o agente desiste e troca o motor por um novo.
- **O que fica.** Em `DADOS_DIR/voz`, o modelo (`models`) e o log do motor (`logs`), sem áudio e sem texto. No log do agente, só a situação e o código do erro. Com `read_only` no compose, ele não precisa de `/tmp`.
- **A imagem.** `docker build --target voz agente` baixa o pacote oficial do Hex 3.9.1 e confere a soma. Pelo compose, com o repositório ao lado: `AGENTE_ALVO=voz` e uma `AGENTE_VERSAO` própria, como `6.0.0-voz`, no `.env`, e `docker compose up -d --build`. O alvo `voz-cli` soma a ela as CLIs do Claude e do Codex. Nenhuma das duas é publicada.

```bash
python3 -c 'import base64,json,sys; print(json.dumps({"audio": base64.b64encode(open(sys.argv[1],"rb").read()).decode()}))' fala.wav |
  curl -s -H "Authorization: Bearer $AGENTE_TOKEN" --data-binary @- http://127.0.0.1:8090/api/v1/voz
# {"texto": "Essa ligação está errada."}
```

## Testes

```bash
python3 -m unittest discover -s agente/tests -t .
```

Rodam sem rede, com a amostra de `agente/tests/fixtures/`. A validação contra o esquema e a das telas da mesa pelo `a2ui-core` pedem `pip install -r agente/requirements-teste.txt`; sem ele, só essas conferências são puladas.

### Com um Zabbix de teste

Para ver a página de verdade: Zabbix 7.0 ou 8.0, o módulo e o agente em modo amostra, tudo em containers presos a `127.0.0.1`. Rode `npm run build` antes, na raiz.

```bash
docker compose -f agente/tests/docker-compose.teste.yml up -d --build   # no Zabbix 8.0: ver o alto do arquivo
python3 agente/tests/preparar_zabbix.py   # cria os 14 hosts, gera a amostra com os hostids deles e habilita o módulo
curl -s http://127.0.0.1:8095/saude
python3 agente/tests/conferir_zabbix.py   # a página, a permissão, quem corrige, a mesa, a conversa e o /mcp pelo HTTPS
python3 agente/tests/conferir_coleta.py   # os templates, a coleta de equipamentos SNMP de mentira e a escada
docker compose -f agente/tests/docker-compose.teste.yml down -v   # apaga tudo
```

O Zabbix fica em `http://127.0.0.1:8085`, e em HTTPS na 8445, com uma CA de teste e o bloco nginx do guia de instalação. O agente fica em `http://127.0.0.1:8095`. O roteiro entra como Super Admin, como operador de um grupo que corrige, como usuário fora do grupo e como usuário com o módulo negado no papel. O usuário e a senha de teste estão no topo de `preparar_zabbix.py`, e o token do agente, no arquivo do compose. O agente lê a amostra uma vez, ao subir: se o script gerar outra, reinicie o serviço `agente`.

A IA dos testes é um servidor local e um script no lugar das CLIs. Para ensaiar a conversa por texto no Zabbix de teste, sem IA de verdade, o compose tem uma IA de mentira (`agente/tests/ia_de_mentira.py`), atrás do profile `ia`: o alto do arquivo diz como subir.

## Relatório

```bash
ZABBIX_AMOSTRA=agente/tests/fixtures/zabbix-amostra.json AGENTE_TOKEN=$(python3 -c "print('x'*24)") DADOS_DIR=/tmp python3 -m agente.relatorio
```

Imprime cobertura e contagem de ligações por fonte, sem nenhum nome. Com `ZABBIX_URL` e `ZABBIX_TOKEN` no lugar da amostra, mede a rede real.

## Comparar com uma referência

Quando existe uma lista das ligações verdadeiras (a topologia exportada de um NMS, uma planilha de enlaces), o comparador mede o agente contra ela, no lugar da conferência à mão. A referência é um JSON neutro, que qualquer ferramenta consegue gerar:

```json
{"ligacoes": [
  {"a": "101", "b": "102", "porta_a": "sfp-sfpplus2", "porta_b": "sfp-sfpplus1", "origem": "rota"},
  {"a": "10.7-AP-ETA", "b": "10.8-CLI-ETA", "porta_a": null, "porta_b": null, "origem": "enlace"}
]}
```

- `a` e `b`: hostid do Zabbix ou nome do host. O nome casa pelas regras do agente (RD-02: exato, núcleo, IP, sufixo em limite de `-`, mesmo prefixo numérico com as palavras do nome); ambíguo não casa, nome só parecido casa apenas com o prefixo numérico do host, e fora disso o host conta como desconhecido.
- `porta_a` e `porta_b`: o nome da porta como o Zabbix a mostra, ou `null`. A comparação é por texto exato.
- `origem`: rótulo curto de onde a ligação veio (`rota`, `enlace`). **Ele aparece na saída**: não ponha nome de cliente nem de circuito. O que não tem forma de rótulo (mais de 24 caracteres, ponto, barra, parêntese) conta como `outra`.

Há um exemplo em `agente/tests/fixtures/referencia-amostra.json`.

```bash
# o funil sobre a amostra (ou sobre o Zabbix, com ZABBIX_URL e ZABBIX_TOKEN), sem memória e sem IA
ZABBIX_AMOSTRA=agente/tests/fixtures/zabbix-amostra.json AGENTE_TOKEN=$(python3 -c "print('x'*24)") \
  python3 -m agente.validar agente/tests/fixtures/referencia-amostra.json

# um agente no ar, pelo GET /api/v1/topologia: o que ele mostra, com memória, decisões e IA
AGENTE_TOKEN=... python3 -m agente.validar /caminho/fora/do/repositorio/referencia.json --agente http://127.0.0.1:8090
```

A saída é um JSON só de contagens, sem nenhum nome (RD-26). A conta é por **par de hosts**: cabos paralelos entre os mesmos dois contam uma vez.

| Campo | O que conta |
|---|---|
| `referencia` | linhas do arquivo (`ligacoes`) e pares de hosts (`pares`); deles, `achadas` (o agente tem ligação de vizinhança no par, com `por_veredito`, `por_fonte` e `conflitos`), `ausentes` e `com_host_desconhecido`. `hosts_desconhecidos` são os hosts da referência que o agente não tem; `no_mesmo_host`, as linhas cujas duas pontas casaram com o mesmo host, que ficam fora |
| `com_portas_na_referencia` e `portas_certas` | das achadas, as que têm as duas portas na referência e, dessas, as que o agente mostra com as duas portas iguais |
| `por_origem` | a mesma conta para cada `origem` |
| `agente` | pares de hosts com ligação de vizinhança, conflitos, ligações que chegam a um segmento (RD-18, fora da comparação) e casos ambíguos pendentes (`null` com `--agente`: a API não informa) |
| `fora_da_referencia` | pares que o agente liga e a referência não tem, por veredito e por fonte |

`--detalhes <arquivo>` grava a lista com nomes: ausentes, portas diferentes, hosts desconhecidos e ligações fora da referência. Esse arquivo **tem dado real da rede**: o comando recusa caminho dentro de um repositório, grava com permissão só do dono e avisa na tela. Referência e detalhes ficam fora do repositório, e para `BANCADA.md` vão só as contagens.

