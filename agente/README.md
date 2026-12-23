# Agente da Topologia Viva

Lê o Zabbix em modo somente leitura e entrega a topologia ao módulo PHP. Python 3.12, só biblioteca padrão.

## Subir

```bash
cp .env.exemplo .env                  # preencha ZABBIX_URL, ZABBIX_TOKEN e AGENTE_TOKEN
docker compose up -d                  # imagem do GHCR; use --build para montar a local
curl -s http://127.0.0.1:8090/saude   # {"ok":true,"idade_s":3,"hosts":1400,"ia":"nenhum"}
```

Sem Zabbix, para demonstrar: no `.env`, deixe só `AGENTE_TOKEN` e `ZABBIX_AMOSTRA=/app/agente/tests/fixtures/zabbix-amostra.json`. O `/saude` responde com 14 hosts.

`/saude` devolve `503` enquanto a primeira leitura não termina e quando a última tem mais de 300 s.

## Rotas

O contrato completo está em `_reversa_sdd/contratos/http-agente.md`. Fora o `/saude`, toda rota exige `Authorization: Bearer <AGENTE_TOKEN>`.

| Rota | Devolve |
|---|---|
| `GET /saude` | se o agente leu o Zabbix há pouco |
| `GET /api/v1/topologia?mapa=<id>` | a rede inteira, ou os hosts de um mapa com os vizinhos diretos; sem `mapa`, `todos` |
| `GET /api/v1/vizinhanca?host=<hostid>&saltos=1..4` | o recorte ao redor de um host; sem `saltos`, 1 |
| `GET /api/v1/mapas` | a lista de mapas, com o pior estado entre os hosts de cada um |
| `GET /api/v1/ligacao/<id>` | uma ligação, com as provas |

```bash
curl -s -H "Authorization: Bearer $AGENTE_TOKEN" 'http://127.0.0.1:8090/api/v1/vizinhanca?host=113&saltos=2'
```

Erros vêm como `{"erro":"<código>","detalhe":"<frase>"}`: `400 pedido_invalido` (parâmetro ausente, repetido ou fora do formato, ou pedido malformado), `401 nao_autorizado`, `404 nao_encontrado` (rota, mapa, host ou ligação que não existe) e `503 sem_dados` (nenhuma leitura completa ainda). Só há rotas `GET`: qualquer outro método recebe `401` sem o token e `404` com ele, inclusive em `/saude`. Leitura velha continua sendo servida: quem chama decide pelo `gerado_em`.

Cada host traz `medido_por`: o proxy (ou o servidor) que o mede, com nome e estado. O nó do proxy só aparece em `nos` para o host sem vizinhança; é pelo `medido_por` que a tela escreve "Sem visão de N hosts: proxy X fora".

O agente não conhece permissão de usuário. Quem recorta a resposta ao que cada um enxerga é o módulo PHP; por isso o navegador nunca fala direto com o agente.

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
| `DADOS_DIR` | `/dados` | SQLite, a partir da feature 002 |
| `IA_PROVEDOR` | `thinker` | `thinker`, `claude`, `codex` ou `nenhum` |
| `IA_URL` | vazio | base da API compatível com OpenAI, como `https://thinker.exemplo/v1`; o agente completa `/chat/completions` |
| `IA_CHAVE` | vazio | chave da API (`Authorization: Bearer`); no `codex`, a chave da OpenAI |
| `IA_MODELO` | vazio | nome do modelo no provedor |
| `IA_CASOS_CICLO` | `40` | perguntas novas à IA por ciclo de estrutura |
| `IA_TOKENS_DIA` | `300000` | teto de tokens por dia (UTC); um caso em andamento para ao gastar o que resta |
| `CLAUDE_CODE_OAUTH_TOKEN` | vazio | token da assinatura Claude, de `claude setup-token` |

Faltando uma obrigatória, o processo sai com código 2 e diz qual.

## Investigador de IA

Opcional. As regras montam o mapa sozinhas; a IA só recebe o que elas não fecharam (nome que serve a mais de um host, porta em conflito, host sem vizinho) e devolve propostas com prova citada. Cada proposta entra no mapa com confiança de até 60 e espera a decisão de uma pessoa.

| `IA_PROVEDOR` | Precisa de | Como fala |
|---|---|---|
| `thinker` | `IA_URL` (e `IA_CHAVE`, `IA_MODELO` se o provedor pedir) | `POST {IA_URL}/chat/completions` com ferramentas de leitura; se o provedor recusar `tools`, uma pergunta só, com resposta em JSON |
| `claude` | `CLAUDE_CODE_OAUTH_TOKEN` e a imagem `-cli` | `claude -p`, sem ferramentas, uma pergunta por caso |
| `codex` | `IA_CHAVE`, ou o `auth.json` do `codex login` em `DADOS_DIR/cli`, e a imagem `-cli` | `codex exec`, em sandbox somente leitura e com as ferramentas desligadas por `-c` (a conferir na bancada antes de usar: veja `BANCADA.md`) |
| `nenhum` | nada | sem IA |

Sem `IA_URL` ou sem token, o agente avisa no log e segue sem IA. A imagem padrão não traz Node: para `claude` e `codex`, troque no `docker-compose.yml` a imagem pela de sufixo `-cli` (`:latest-cli`), ou monte a local com `docker build --target cli agente`.

O que sai para a IA passa antes por uma função só (`investigador.higienizar`): ficam as palavras que existem no nome de algum host ou no vocabulário de rede, e o resto vira `[…]`, assim como número de 6 dígitos ou mais, mesmo escrito com pontuação ou espaço (telefone, documento, IP, MAC). Nome de estação de rádio nunca vai. As respostas ficam guardadas pelo hash do material: sem mudança na rede, o ciclo seguinte não gasta chamada. O prompt está em `agente/prompts/investigador.md` e pode ser editado sem mexer em código.

Regra antes de IA: a proposta entra depois das regras e não muda o que elas fizeram. A prova citada tem de estar no material dos dois hosts, e uma delas tem de ser porta ou descrição de um que traz o nome do outro; porta que as regras já ligaram não recebe outro cabo; par que uma pessoa rejeitou não volta. A resposta guardada passa por essa conferência de novo a cada ciclo, e cai quando a rede deixa de sustentá-la.

Com a IA ligada, o `/saude` troca `"ia"` pelo provedor em uso, ou por `"indisponivel"` desde a última pergunta que falhou, e soma `"investigador": {"casos", "propostas", "descartadas", "tokens"}`: casos respondidos no último ciclo, propostas em vigor, propostas que o validador recusou e tokens gastos hoje.

## Permissões do token

Crie um usuário só para o agente, em um grupo com acesso de **leitura** aos grupos de hosts. O papel dele precisa liberar, na API, apenas:

`host.get`, `item.get`, `map.get`, `proxy.get`, `trigger.get`

O agente recusa qualquer método que não seja `*.get` antes de chegar à rede. Se o papel negar um método, o log diz qual. Os mapas precisam estar compartilhados com esse usuário para servirem de prova.

## Escada de coleta

`GET /api/v1/coleta`, com o mesmo `Authorization: Bearer <AGENTE_TOKEN>`, diz o próximo meio de descobrir o vizinho de cada host sem vizinhança medida (LLDP, CDP, SSH ou rádio):

```bash
curl -s -H "Authorization: Bearer $AGENTE_TOKEN" http://127.0.0.1:8090/api/v1/coleta
# {"degraus":[{"host":"104","nome":"10.4-SWT-DELTA","fabricante":"datacom","degrau":"aplicar_snmp",
#              "motivo":"O host responde por SNMP e não tem item LLDP.","template":"TV Vizinhança por SNMP"}]}
```

| Degrau | Quando |
|---|---|
| `cego` | o Zabbix não está medindo o host (proxy fora ou `icmpping` parado, RD-22) |
| `formato_desconhecido` | o item `ssh.run[tv.ssh.vizinhos,…]` trouxe saída que nenhum leitor entende |
| `ssh` | fabricante MikroTik, Huawei ou Datacom e: SNMP indisponível, ou tag `tv:sem-lldp-snmp` no host |
| `liberar_mib` | `tv.lldp.rem.walk` vazio em duas coletas seguidas (`lastclock` distintos) |
| `aplicar_snmp` | SNMP disponível e sem item LLDP, ou item LLDP à espera da segunda coleta |
| `tag` | nenhum dos anteriores: só ping ou web, ou a coleta funciona e não mostra host do Zabbix |

O agente não abre SSH. Ele lê o texto que o Zabbix coletou com os templates de `templates/tv_vizinhanca_*.yaml`: MikroTik (`/ip neighbor print terse`, `/interface vlan print terse`) e Huawei (`display lldp neighbor brief`) têm leitor em `agente/coleta.py`. O fabricante vem do nome do template vinculado ao host. A contagem de coletas vazias fica na memória do processo: depois de reiniciar, o host volta a `liberar_mib` na coleta seguinte. O passo a passo de cada degrau está em `docs/COLETA.md`.

## Testes

```bash
python3 -m unittest discover -s agente/tests -t .
```

Rodam sem rede, com a amostra de `agente/tests/fixtures/`. A validação contra o esquema pede `pip install -r agente/requirements-teste.txt`; sem ele, só esse teste é pulado.

### Com um Zabbix de teste

Para ver a página de verdade: Zabbix 7.0, o módulo e o agente em modo amostra, tudo em containers presos a `127.0.0.1`. Rode `npm run build` antes, na raiz.

```bash
docker compose -f agente/tests/docker-compose.teste.yml up -d --build
python3 agente/tests/preparar_zabbix.py   # cria os 14 hosts, gera a amostra com os hostids deles e habilita o módulo
curl -s http://127.0.0.1:8095/saude
docker compose -f agente/tests/docker-compose.teste.yml down -v   # apaga tudo
```

O Zabbix fica em `http://127.0.0.1:8085` e o agente em `http://127.0.0.1:8095`. O usuário e a senha de teste estão no topo de `preparar_zabbix.py`, e o token do agente, no arquivo do compose. O agente lê a amostra uma vez, ao subir: se o script gerar outra, reinicie o serviço `agente`.

A IA dos testes é um servidor local e um script no lugar das CLIs.

## Relatório

```bash
ZABBIX_AMOSTRA=agente/tests/fixtures/zabbix-amostra.json AGENTE_TOKEN=$(python3 -c "print('x'*24)") DADOS_DIR=/tmp python3 -m agente.relatorio
```

Imprime cobertura e contagem de ligações por fonte, sem nenhum nome. Com `ZABBIX_URL` e `ZABBIX_TOKEN` no lugar da amostra, mede a rede real.

