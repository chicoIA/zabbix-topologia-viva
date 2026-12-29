# Interface entre o PHP e o JS (feature 003)

O PHP e o JS da página são escritos em paralelo, por subagentes diferentes. Este arquivo é o contrato entre os dois. Quem precisar mudar algo aqui muda o arquivo e avisa no relato.

## Actions

| Action | Classe | Quem pode | Devolve |
|---|---|---|---|
| `topologia.viva.view` | `TopologiaVivaView` | qualquer usuário logado | a página |
| `topologia.viva.dados` | `TopologiaVivaDados` | qualquer usuário logado | JSON |
| `topologia.viva.config` | `TopologiaVivaConfig` | só Super Admin | JSON |
| `topologia.viva.coleta` | `TopologiaVivaColeta` | só Super Admin | JSON (feature 004) |
| `topologia.viva.mesa` | `TopologiaVivaMesa` | qualquer usuário logado; decisão, só Super Admin | JSON |
| `topologia.viva.conversa` | `TopologiaVivaConversa` | qualquer usuário logado; correção, só Super Admin | JSON (feature 009) |
| `topologia.viva.voz` | `TopologiaVivaVoz` | qualquer usuário logado, menos o convidado | JSON (feature 014) |
| `topologia.viva.guardar` | `TopologiaVivaGuardar` | só Super Admin | JSON (feature 018) |

### `topologia.viva.dados` (GET)

| Parâmetro | Valor |
|---|---|
| `recurso` | `topologia`, `vizinhanca`, `mapas`, `ligacao` ou `tags` |
| `mapa` | id do mapa, para `topologia`; ausente = `todos`. `todos`, `total` e `livre` são a rede inteira, cada um com a sua posição padrão (018) |
| `host`, `saltos` | hostid e 1 a 4, para `vizinhanca` |
| `id` | `lig:…`, para `ligacao` |

A resposta é sempre HTTP 200 com JSON.

- **Sucesso:** o corpo do agente (`_reversa_sdd/contratos/http-agente.md`), já filtrado pelo que o usuário enxerga. Em `topologia` e `vizinhanca`, o objeto de `topologia.schema.json`, com `cobertura` recalculada sobre o que sobrou. Em `mapas`, `{"mapas":[…]}` sem hosts invisíveis; mapa que ficar sem host some. Em `ligacao`, a ligação. Em `tags` (014), `{"tags":[{"tag","valor","hosts"}]}`, as tags dos hosts para o Criar mapa, só para o Super Admin; os outros recebem `nao_encontrado`. Com um agente anterior à 014, sem a rota, o Super Admin recebe `pedido_invalido`, e o `detalhe` manda atualizar o agente.
- **Falha:** `{"erro":"<código>","detalhe":"<frase>"}`. Códigos: `nao_configurado` (falta URL ou token do agente), `agente_fora` (sem resposta ou tempo esgotado), `sem_dados` (o agente respondeu 503), `nao_encontrado`, `pedido_invalido`. Ligação com ponta invisível responde `nao_encontrado`, igual a uma que não existe. O PHP confere o pedido antes de mandar: quando quem responde `400` é o agente, em qualquer das actions, o código é `pedido_invalido` e o `detalhe` diz que o módulo e o agente podem ser de versões diferentes (é o que a pessoa lê ao criar mapa com um agente de antes da 010).

O JS decide pelo campo `erro`, não pelo código HTTP.

O que o filtro muda para quem não é Super Admin (para o Super Admin, a resposta é a do agente, sem diferença). O primeiro item vale mesmo para quem enxerga todos os hosts; os outros, para quem não enxerga algum:

- **Texto livre de prova.** Em prova de fonte `ia`, `texto` vem sempre `proposta do investigador de IA; o motivo só aparece para o Super Admin` (a frase da mesa); em prova de fonte `mapa`, vem `mapa do Zabbix`, sem o nome do sysmap nem o rótulo. O motivo da IA pode citar um terceiro host, e o nome do sysmap tem compartilhamento próprio no Zabbix. As outras fontes falam só das duas pontas e passam como vieram. Fonte fora do esquema vem com `texto` vazio. O JS mostra `texto` como está.
- **Recorte feito no PHP.** O PHP pede sempre a rede inteira ao agente, filtra e só então recorta o mapa ou a vizinhança, com a regra do agente (segmento não conta salto; proxy e servidor não dão passagem). O caminho não passa por host oculto: quem só se alcança por ele não vem. `mapa` na resposta é o id pedido, ou `vizinhanca:<hostid>`.
- **`mapa` só vale se estiver em `mapas`.** Id que o usuário não recebe em `recurso=mapas` responde `nao_encontrado`.
- **Mapa do Zabbix** (`zabbix:<sysmapid>`) só aparece para quem enxerga esse mapa no Zabbix (compartilhamento do mapa, conferido por `map.get`).
- **Mapa de tag** (`tag:<resumo do nome>`, `origem` `tag`, feature 010) vem só com os hosts visíveis, com o `estado` refeito, e com o nome que a tag dá. Não há mapa automático (RD-30): id `auto:…`, de versão anterior, responde `nao_encontrado`.
- **Mapa criado na página ou aceito na mesa** (`manual:<12 hex>` e `ia:<resumo>`, `origem` `manual` e `ia`, features 010 e 006) só aparece para quem enxerga todos os hosts com que ele foi guardado, e aí vem como o agente mandou, com o nome que a pessoa deixou. Quem não enxerga algum não o recebe, e o id responde `nao_encontrado`: o nome é texto livre, feito para o conjunto inteiro. No criado por tag (014) contam também os hosts que entraram por ela, e só o Super Admin recebe `tags` e `fixos`. Os hosts visíveis continuam no mapa total. A lista de um usuário comum pode, por isso, encolher sem ninguém apagar nada: a página trata o `nao_encontrado` de um mapa que saiu da lista avisando e voltando para todos os mapas.
- **Um id por mapa.** Em `mapas` nenhum id se repete.
- **`conflito`** só fica `true` se a outra ligação da mesma porta também está na visão do usuário; senão vem `false`, com a `confianca` sem os 20 pontos do conflito e o `veredito` refeito.
- **`nao_monitorados`** do segmento soma os hosts ocultos que ele anuncia por LLDP: para esse usuário são vizinhos fora do Zabbix.
- **Campo fora de `topologia.schema.json`** não passa, em nó, porta, VLAN, ligação ou prova.
- **Host que perdeu todos os vizinhos** vem sem ligação nenhuma e conta em `cobertura.so_gerencia`. O PHP não inventa a ligação de gerência.

### `topologia.viva.config`

- **GET:** `{"url":"http://agente:8090","tem_token":true}`. O token nunca volta. Desde a 013 vem também `grupos`, e o POST o aceita: `_reversa_sdd/contratos/http-agente.md`, "Configuração do módulo".
- **POST:** campos `url`, `token` (vazio mantém o atual), `testar` (`1` só testa, sem gravar) e o token CSRF no campo `nt_csrf`. Resposta: `{"ok":true,"saude":{"ok":true,"idade_s":12,"hosts":14,"ia":"nenhum"}}` ou `{"erro":…}`. De `/saude` só passam esses quatro campos, e só com o tipo do contrato: `idade_s` e `hosts` inteiros (sem eles a resposta não é do agente) e `ia` uma palavra curta, que fica de fora se vier diferente. Endereço que não responde como o agente dá sempre `agente_fora`, e `/saude` com 503 dá `sem_dados`.

### `topologia.viva.coleta` (GET, feature 004)

Sem parâmetros. Sempre HTTP 200 com JSON, como em `topologia.viva.dados`.

- **Sucesso:** `{"degraus":[{"host","nome","fabricante","degrau","motivo","template"}]}`, o corpo de `GET /api/v1/coleta` do agente só com esses campos. Lista vazia quer dizer que não há coleta pendente.
- **Falha:** `{"erro","detalhe"}` com os mesmos códigos. Quem não é Super Admin recebe `nao_encontrado`, igual ao que não existe. Agente anterior à 004, sem a rota, também responde `nao_encontrado`.

O JS (`assets/js/viva/escada.js`) agrupa por degrau e fabricante e traduz o degrau no texto da tabela "Os degraus" do roadmap da 004. O botão "Escada de coleta" só entra na barra com `super` verdadeiro e `urls.coleta` presente; a lista copiada traz um nome de host por linha.

### `topologia.viva.mesa` (POST, feature 006)

O portão da mesa de investigação. Formulário comum (`URLSearchParams`), como em `topologia.viva.config`:

| Campo | Valor |
|---|---|
| `nt_csrf` | `csrf.mesa` do `tv-config`; todo usuário logado recebe |
| `corpo` | JSON em texto, até 64 KB: `{"abrir":"<superfície>","alvo":"…"}` **ou** `{"mensagem":<envelope A2UI 1.0>}` |

- **`abrir`:** `dossie` (com `alvo` = `lig:…`, obrigatório), `fila`, `conflito`, `escada` ou `mapas` (`alvo` opcional, texto de até 200 caracteres).
- **`mensagem`:** o envelope da ação, `{"version":"1.0","action":{"name":"…","surfaceId":"…","sourceComponentId":"…","timestamp":"…","context":{…}}}`. `action.name` é um dos oito da tabela "Ações aceitas" do `roadmap.md` da 006 (com `salvar_mapa` e `apagar_mapa`, da 010, cujo pedido e resposta estão na seção 6 do `catalogo.md`); em `abrir_dossie`, `context.id` é `lig:…`.
- O campo `usuario` é escrito pelo PHP. Se vier do navegador, é descartado.

Resposta:

- **Sucesso:** HTTP 200 com o **array JSON** de envelopes A2UI, como o agente mandou.
- **Recusa do portão:** HTTP **403** com `{"erro":"proibido","detalhe":"<frase>"}`, e o agente não é chamado. Vale para superfície ou ação fora da lista e para o que o perfil não pode: usuário comum só abre `dossie` (`abrir` ou `abrir_dossie`).
- **Outras falhas:** HTTP 200 com `{"erro","detalhe"}` e os códigos de `topologia.viva.dados`. Token CSRF inválido e corpo fora do formato são `pedido_invalido`. Para usuário comum, ligação com ponta que ele não enxerga responde `nao_encontrado`, igual a uma que não existe.

O JS distingue pelo formato: array é sucesso, objeto com `erro` é falha. O PHP espera o agente por até 20 s nesta rota: o prazo do navegador precisa ser maior que isso.

### `topologia.viva.conversa` (POST, feature 009)

O portão da conversa no mapa. O contrato inteiro está em `_reversa_forward/009-conversa-no-mapa/roadmap.md`, seções 5.2 e 5.4; aqui fica o que é do PHP. Formulário comum, como na mesa:

| Campo | Valor |
|---|---|
| `nt_csrf` | `csrf.conversa` do `tv-config`; todo usuário logado recebe |
| `corpo` | JSON em texto, até 16 KB: o `pedido` da conversa, `{"tipo":"estado",…}` |

- **`tipo`:** `estado`, `dizer`, `acao`, `nova` (todos), `confirmar`, `descartar`, `correcoes`, `abrir_mcp` e `fechar_mcp` (só Super Admin). Em `acao`, `nome` é `explicar_ligacao` (todos), `propor_correcao` ou `desfazer` (só Super Admin).
- **Campos:** cada tipo leva só os dele (`assunto`, `texto`, `nome`, `argumentos`, `item`, `edicao`), e `desde` vale em todos; campo de outro tipo, ou desconhecido, é descartado. Campo nulo é o mesmo que ausente, e só dois não podem faltar: `texto`, em `dizer`, e `edicao`, em `confirmar`, que é a do rascunho que a página mostrou (vem em todo estado). `desde` e `edicao` são inteiros a partir de 0, e `item`, a partir de 1. `assunto` é `{"ligacao":"lig:…"}` ou `{"host":"<hostid>"}`. `texto` tem de 1 a 1.000 caracteres.
- **`argumentos`:** só os da ação, com o tamanho de cada um (`ligacao` 16, `a`, `b` e `host` 128, `porta_a` e `porta_b` 64, `camada` 7; `correcao` é inteiro a partir de 1). Argumento fora da lista **não** é descartado: o pedido inteiro é `pedido_invalido`, porque sem ele a ação viraria outra. Vazio, `argumentos` não segue para o agente.
- O campo `usuario` é escrito pelo PHP: `id`, `nome` (nome e sobrenome da sessão do Zabbix, ou o nome de usuário; em uma linha, sem caractere de controle, até 60 caracteres), `super` e `hosts`. Se vier do navegador, é descartado.

Resposta:

- **Sucesso:** HTTP 200 com o **estado** da conversa, como o agente mandou. Em `abrir_mcp`, sem `mcp.url` válida do agente (`MCP_URL`), o PHP soma a do módulo: o endereço do agente que ele conhece, com `/mcp`, e `mcp.do_modulo: true`, com que a página avisa. `mcp.token` fora de `[A-Za-z0-9_-]{1,128}` é `agente_fora`: os dois entram no comando que a pessoa cola no terminal. Objeto vazio do agente chega como `[]`, como em toda resposta que passa pelo PHP.
- **Recusa do portão:** HTTP **403** com `{"erro":"proibido","detalhe":"<frase>"}`, e o agente não é chamado. Vale para tipo ou ação fora da lista e para o que o perfil não pode.
- **Outras falhas:** HTTP 200 com `{"erro","detalhe"}` e os códigos de `topologia.viva.dados`. Token CSRF inválido e pedido fora do formato são `pedido_invalido`; agente anterior à 009, sem a rota, responde `nao_encontrado`.

O JS distingue pelo campo `erro`. O limite é de 60 pedidos em 10 s por usuário: cabe a consulta a cada 3 s e as ações. Para o usuário comum, a ligação que ele não enxerga responde, na conversa, a mesma frase da que não existe: quem confere é o agente, com `usuario.hosts`.

### `topologia.viva.voz` (POST, feature 014)

Formulário comum: `audio`, a fala em base64 (WAV PCM de 16 bits, mono, de 16 kHz, de até 2 min 10 s, com o alfabeto comum e os `=` do fim), e `nt_csrf`, com `csrf.voz`. A página só a usa com `"voz":"pronta"` no estado da conversa.

- **Sucesso:** `{"texto":"…"}`, vazio se ninguém falou.
- **Convidado:** HTTP 403 com `{"erro":"proibido",…}`.
- **Outras falhas:** HTTP 200 com `{"erro","detalhe"}`, e `detalhe` é a frase para a tela: `voz_nenhuma`, `voz_preparando`, `voz_indisponivel`, `voz_ocupada`, `audio_longo` e os códigos de `topologia.viva.dados`.

O PHP espera o agente por até 90 s: o prazo do navegador precisa ser maior. O limite é de 10 falas por minuto, por usuário. Se o servidor web recusar o tamanho (HTTP 413), a resposta não é JSON.

### `topologia.viva.guardar` (feature 018)

GET devolve `{"criada_em","copia"}`, com a cópia do que as pessoas definiram (RD-40) em texto, para baixar. POST, com `nt_csrf` (`csrf.guardar`, que só o Super Admin recebe):

| Campo | Valor |
|---|---|
| `o_que` | `posicao` ou `copia` |
| `corpo` | em `posicao`, `{"mapa":"total","lugares":{…}}`, ou `lugares` nulo para tirar o padrão; em `copia`, o texto do arquivo, de até 12 MB |
| `confirmar` | `1` restaura; sem ele, em `copia`, só vem o resumo |

A resposta é a do agente. Em `topologia.viva.dados`, `topologia` traz `padrao` se o mapa tem um: `{"em","lugares"}`, só com o que a pessoa enxerga; o bairro de cada nó vai se ela enxerga o mapa dele, e `nome`, só para o Super Admin.

## Página

A view entrega, nesta ordem:

1. `<link rel="stylesheet" href="modules/topologia_viva/assets/css/topologia-viva.css?v=…">`
2. `<div id="tv-raiz"></div>`: o JS monta tudo aqui dentro.
3. `<script type="application/json" id="tv-config">…</script>` com:

   ```json
   {"urls": {"dados": "zabbix.php?action=topologia.viva.dados",
             "config": "zabbix.php?action=topologia.viva.config",
             "coleta": "zabbix.php?action=topologia.viva.coleta"},
    "csrf": {"config": "<token>"},
    "super": false,
    "mapa": "todos", "host": "", "saltos": 1,
    "intervalo_s": 30, "velho_s": 180}
   ```

   `mapa`, `host` e `saltos` vêm da URL da página, já validados. `mapa` pode ser `total` (RF-13): para os dados é o mesmo que `todos`, e o JS não o manda. `csrf.config` só é preenchido para Super Admin.
   A feature 006 soma `urls.mesa` (`zabbix.php?action=topologia.viva.mesa`) e `csrf.mesa`, este preenchido para todo usuário logado.
   A feature 009 soma `urls.conversa` (`zabbix.php?action=topologia.viva.conversa`) e `csrf.conversa`, também para todo usuário logado.
   A feature 014 soma `urls.voz` (`zabbix.php?action=topologia.viva.voz`) e `csrf.voz`, vazio para o convidado.
   A feature 010 soma `criar_mapa`, verdadeiro para o Super Admin quando o portão da mesa conhece `salvar_mapa`: é por ela, e por `urls.mesa`, que a página mostra o botão **Criar mapa**. Sem a chave, ou com ela falsa, o botão não aparece.
4. `nt-assign-guard.js` → `NT_ASSIGN_GUARD.on()` → `cytoscape.min.js` → `NT_ASSIGN_GUARD.off()`.
5. `<script defer src="modules/topologia_viva/assets/js/dist/nt-viva.js?v=…">`.

O pacote `nt-viva.js` é IIFE, usa `window.cytoscape`, lê `#tv-config` e começa em `DOMContentLoaded`. Ele mantém a URL em dia com `history.replaceState` (`mapa`, `host`, `saltos` e `camada`), para a URL reproduzir a visão. `camada` (um dos `FILTROS` de `assets/js/viva/tipos.js`; `fisica`, `virtual`, `udp` e `tcp` valem desde a 003) é só da tela: o próprio JS a lê da URL.

## Quem cria o quê

| Arquivo | Dono |
|---|---|
| `manifest.json`, `Module.php`, `actions/TopologiaViva*.php`, `topology/ClienteAgente.php`, `topology/FiltroPermissao.php`, `views/topologia.viva.view.php`, `tests/FiltroPermissaoTest.php`, `tests/TopologiaViva*Test.php` | `zabbix-php` |
| `package.json` (scripts), `assets/js/viva/*`, `assets/css/topologia-viva.css`, `assets/js/dist/nt-viva.js`, `tools/testes/*`, CI do `ci:viva` | `mapa-js` |
| `agente/servidor.py` (rotas), `agente/tests/test_servidor.py`, `agente/tests/docker-compose.teste.yml`, `agente/tests/preparar_zabbix.py` | `agente-python` |

As features 004 e 006 somam `topologia.viva.coleta` e `topologia.viva.mesa`, e as chaves `urls.coleta`, `urls.mesa` e `csrf.mesa` no `tv-config`. A 009 soma `topologia.viva.conversa`, com `urls.conversa` e `csrf.conversa`.
