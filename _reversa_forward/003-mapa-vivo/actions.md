# Actions: Mapa vivo

> Identificador: `003-mapa-vivo`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/003-mapa-vivo/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 25 |
| Paralelizáveis (`[//]`) | 7 |
| Maior cadeia de dependência | 4 |

## Fase 1, Preparação

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Registrar actions e o item de menu | - | `[//]` | `manifest.json` | 🟢 | `[X]` |
| T002 | Somar `build:viva` (entrada `assets/js/viva/principal.js` → `assets/js/dist/nt-viva.js`) ao script `build` | - | `[//]` | `package.json` | 🟢 | `[X]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T003 | Testar o filtro no estilo `tests/*Test.php`: host oculto, segmento, proxy, cobertura e lista de mapas | - | `[//]` | `tests/FiltroPermissaoTest.php` | 🟢 | `[X]` |
| T004 | Testar agrupamento de incidentes e diferença de estado; criar o script `ci:viva` (`node --test tools/testes/`) e somá-lo ao CI | - | `[//]` | `tools/testes/incidentes.test.mjs` | 🟢 | `[X]` |
| T005 | Testar rotas do agente com a amostra: autenticação, recorte com vizinhos, saltos | - | `[//]` | `agente/tests/test_servidor.py` | 🟢 | `[X]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T006 | Criar rotas `topologia`, `vizinhanca`, `mapas` e `ligacao` | T005 | - | `agente/servidor.py` | 🟢 | `[X]` |
| T007 | Criar o cliente HTTP do agente | - | `[//]` | `topology/ClienteAgente.php` | 🟢 | `[X]` |
| T008 | Criar o filtro de permissão, puro, sem API dentro | T003 | `[//]` | `topology/FiltroPermissao.php` | 🟢 | `[X]` |
| T009 | Criar a action de dados: valida entrada, busca, filtra, responde | T007, T008 | - | `actions/TopologiaVivaDados.php` | 🟢 | `[X]` |
| T010 | Criar action e formulário de configuração, com teste de conexão em `/saude` | T007 | - | `actions/TopologiaVivaConfig.php` | 🟢 | `[X]` |
| T011 | Criar a página | T001 | - | `actions/TopologiaVivaView.php` | 🟢 | `[X]` |
| T012 | Criar a view com a ordem de carga do Cytoscape e o objeto de configuração em JSON seguro | T011 | - | `views/topologia.viva.view.php` | 🟢 | `[X]` |
| T013 | Criar `incidentes.js` (testado na T004) e converter a resposta em elementos compostos, aplicando só diferenças | T002, T004 | - | `assets/js/viva/grafo.js` | 🟢 | `[X]` |
| T014 | Criar o estilo: camadas, estados, níveis de zoom | T013 | - | `assets/js/viva/estilo.js` | 🟢 | `[X]` |
| T015 | Criar a faixa de incidentes, seletor, busca e dossiê | T013 | - | `assets/js/viva/principal.js` | 🟢 | `[X]` |
| T017 | Trocar o seletor de mapas por um campo de busca que filtra a lista e os cartões (RF-11) | T015 | - | `assets/js/viva/principal.js` | 🟢 | `[X]` |
| T018 | Escolher as ligações: todas, só físicas ou só virtuais (RF-12) | T013, T014 | - | `assets/js/viva/grafo.js`, `estilo.js`, `principal.js` | 🟢 | `[X]` |
| T019 | Desenhar o mapa total, com cada mapa em um bairro (RF-13) | T013, T014 | - | `assets/js/viva/grafo.js`, `estilo.js`, `principal.js` | 🟢 | `[X]` |
| T020 | No mapa total, a busca leva até o host, com zoom, e o marca (RF-14) | T019 | - | `assets/js/viva/principal.js`, `estilo.js` | 🟢 | `[X]` |
| T021 | Somar "Só UDP" e "Só TCP" à escolha das ligações (RF-12) | T018 | - | `assets/js/viva/grafo.js`, `estilo.js`, `principal.js` | 🟢 | `[X]` |
| T022 | Mapa livre: a rede inteira sem a separação por submapas (RF-15) | T019 | - | `assets/js/viva/grafo.js`, `principal.js` | 🟢 | `[X]` |
| T023 | Nome curto de porta no desenho, na faixa e no cartão da mesa (RF-16) | T013 | - | `assets/js/viva/portas.js`, `grafo.js`, `incidentes.js`, `assets/js/mesa/catalogo.js` | 🟢 | `[X]` |
| T024 | Host fechado como ficha do tamanho do nome, nomes de longe e tela que desliza (RF-17) | T014 | - | `assets/js/viva/grafo.js`, `estilo.js`, `principal.js` | 🟢 | `[X]` |
| T025 | Título da faixa de incidentes (RF-05) | T015 | - | `assets/js/viva/principal.js`, `assets/css/topologia-viva.css` | 🟢 | `[X]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T016 | Criar o ambiente de teste (Zabbix 7.0 + módulo + agente em modo amostra) e o script `agente/tests/preparar_zabbix.py`, que cria os hosts, gera a amostra com os hostids reais e habilita o módulo. A bancada executa | T006, T009, T010, T012, T014, T015 | - | `agente/tests/docker-compose.teste.yml` | 🟢 | `[X]` |

## Fase 5, Polimento

Sem ações nesta fase; a conferência é da bancada (`BANCADA.md`).

## Notas de execução

- **T004:** o script `ci:viva` ficou `node --test tools/testes/*.test.mjs`. A lista de arquivos, expandida pelo shell, não depende de como cada versão do Node trata uma pasta nesse argumento (o CI usa o 22; aqui só o 26 foi testado, e nele as duas formas passam). O `ci:bundle-drift` passou a comparar também o `nt-viva.js`.
- **T013:** a faixa lista o host caído (não a linha), o host caído que nenhuma sombra explica, a porta caída entre dois vivos e o proxy fora. "· N na sombra" só aparece com N maior que zero. Host cego que não é medido por alguém em queda soma em "Sem visão de N hosts", sem causa.
- **T013:** leiaute da primeira vez com o `cose`, sem gravidade e com as ilhas arrumadas no próprio `grafo.js`, para dar as mesmas posições em qualquer janela. O `cose` do Cytoscape 3.28.1 trata a caixa do nó com largura e altura trocadas; a saída é transposta (comentário em `arrumar`).
- **T014:** o epicentro engrossa quando o zoom afasta, para continuar visível com o mapa inteiro na tela. O `papel` do nó ainda não muda o desenho.
- **T005, T006:** as rotas conferem a entrada com os mesmos formatos do PHP (`TopologiaVivaDados`): parâmetro ausente, repetido ou fora do formato é `400`; mapa, host ou ligação que não existe é `404`; sem nenhuma leitura completa, `503`. Leitura velha continua sendo servida, e a tela avisa pelo `gerado_em`. Dois pontos do filtro do PHP ficaram presos em teste do agente: toda prova vem de uma ponta da ligação, do host dono de um segmento ou de `servidor`, e o estado do mapa segue queda > cego > problema > desconhecido > vivo.
- **T015:** o dossiê usa a ligação que já veio na resposta do mapa; `recurso=ligacao` não é chamado. A busca de host pede `todos` uma vez, ao primeiro foco no campo, para alcançar a rede inteira. Não há legenda na tela.
- **T016:** conferido em 2026-12-23 com os containers do projeto `tv-teste`: `/saude` e as quatro rotas no agente (`127.0.0.1:8095`), e `topologia.viva.dados` para o Admin no Zabbix de teste (`127.0.0.1:8085`). Para o Admin, `topologia`, `vizinhanca`, `mapas` e o recorte de um mapa saem do PHP iguais aos do agente, sem perder prova. Falta a bancada conferir no navegador e com o usuário restrito (`roadmap.md`, seção 10).
- **Revisão, T006:** só há rotas `GET`. Qualquer outro método, e o pedido que a biblioteca recusa sozinha, respondem no formato do contrato: `401` sem o token, `404` com ele, `400` para pedido malformado. Antes saía a página de erro em HTML da biblioteca, com o pedido repetido no texto.
- **Revisão, contrato:** o nó de host ganhou `medido_por` (`id`, `nome` e `estado` de quem o mede), em `topologia.schema.json`. A ligação de gerência só existe para o órfão (RD-21), então o host cego que tem vizinhança chegava sem nada que apontasse o proxy caído, e a faixa dizia "Sem visão de N hosts" sem a causa. O agente manda o campo, e a faixa (`assets/js/viva/incidentes.js`) agrupa os cegos por ele (nota "Revisão, T013, proxy fora").
- **Revisão, portões:** o `ci:xss` passou a conhecer os campos de texto do contrato (`nome`, `descricao`, `texto`, `interface`, `porta_a`, `porta_b`, `membros`, `detalhe`, `rotulo`) e, a cada execução, planta uma linha insegura por campo e sai com 2 se não acusar todas. O `deploy.sh` exclui todo arquivo ou pasta oculta com `'.*'`, e o `ci:package` falha se algum entrar no pacote.
- **Revisão, T008 e T009:** o recorte passou a ser feito no PHP, depois do filtro. `TopologiaVivaDados` pede sempre a rede inteira ao agente, filtra e só então recorta o mapa ou a vizinhança (`FiltroPermissao::recorte`, com a regra do agente: segmento não conta salto, proxy e servidor não dão passagem); a ligação avulsa é procurada na rede já filtrada. As rotas de recorte do agente não são mais chamadas pelo PHP: feitas antes do filtro, elas atravessavam o host oculto. O pedido pelo que está oculto faz as mesmas chamadas que o pedido pelo que não existe. Para quem vê tudo, a resposta continua igual à do agente (conferido com as respostas do agente de teste).
- **Revisão, T008:** o filtro também tira a marca de conflito quando a outra ligação da porta saiu (devolvendo os 20 pontos da RD-15 e refazendo o veredito), soma em `nao_monitorados` o host oculto que o segmento anuncia por LLDP, e só deixa passar os campos de `topologia.schema.json` em nó, porta, VLAN, ligação e prova (o teste compara a lista do filtro com o esquema). Em `mapas`: mapa do Zabbix só para quem o enxerga no Zabbix (`API::Map()->get`), mapa automático que perde host ganha id e nome do primeiro host visível, e `mapa=<id>` só vale se o id estiver na lista que o usuário recebe.
- **Revisão, T008, o que ficou aberto:** host que perde todos os vizinhos continua sem ligação nenhuma. Fechar isso pede a ligação de gerência (RD-21) igual à que o agente daria, com id, transporte, estado e posição na lista; isso é cálculo de topologia e fica com o agente.
- **Revisão, T010:** do `/saude` só passam `ok`, `idade_s`, `hosts` e `ia`, cada um com o tipo do contrato (`ClienteAgente::saude`). Endereço que não responde como o agente dá sempre `agente_fora`, seja porta fechada, 404 ou outro serviço; o 503 continua `sem_dados`.
- **Revisão, T013, causa única:** `incidentes.js` tem uma análise só, lida pela faixa (`agrupar`) e pelo desenho (`causas`, em `elementos`): os dois apontam a mesma causa. Segmento não é host: epicentro com segmento caído vai para o dono, se foi ele que caiu, ou vira o item da porta dona (`<host>: porta <porta> caiu`, com a sombra que houver atrás); o segmento não conta em "N na sombra" e é desenhado "na sombra".
- **Revisão, T013, grupo caído sem epicentro na resposta** (o vizinho vivo ficou fora do recorte ou da permissão, ou a ilha caiu inteira): em `vizinhanca`, responde quem está mais longe do centro, porque é na borda do recorte que a ligação com o vizinho vivo se perde; em mapa e em permissão parcial, o de menor id, só para a ordem da resposta não mudar a escolha. Acertar sempre nesses dois casos pede que o agente marque a causa no nó (contrato).
- **Revisão, T014:** a ligação presumida fica a 85% de opacidade, não a 45% (`roadmap.md` corrigido): a 45% o traço dava 1,8:1 sobre o fundo claro e 2,1:1 sobre o escuro; a 85% dá 3,3:1 e 4,5:1. Na sombra a linha vai inteira, porque no tema escuro ela já parte de 3,7:1. `tools/testes/estilo.test.mjs` faz a conta com os tokens da folha e o estilo que o Cytoscape aplica.
- **Revisão, T015:** a lista de mapas é pedida a cada ciclo. Com o dossiê aberto o mapa cede a largura dele (`.tv-com-dossie`), e a ligação clicada nessa faixa é trazida para a parte livre (`trazer`, só deslocamento, sem zoom). Valor do contrato sem acento ou em sigla minúscula passa por uma tabela antes de ir para a tela (`provável`, `gerência`, `descrição`, `TCP`). A coluna dos termos do dossiê para na metade da largura. `tools/testes/pagina.test.mjs` roda a página inteira no Node, com um DOM mínimo.
- **Revisão, T013 a T015, conferido no Zabbix de teste** (`tv-teste`, sessão já aberta no navegador, tema claro, janela de 1680x950): `recurso=mapas` em 0, 30 e 60 s; `host=<KAPA>&saltos=1` com a TETA "✕ parou" e a KAPA "na sombra", igual a `saltos=2`; ligação clicada sob o dossiê trazida para a parte livre, sem mudar o zoom; dossiê com nome de 128 caracteres: termos em 164 px, valores em 152 px, "queda · epicentro" em uma linha. Falta o tema escuro e o usuário restrito.
- **Revisão, T013, proxy fora:** a faixa agrupa os hosts cegos por `medido_por.id` quando `medido_por.estado` é `queda` e escreve "Sem visão de N hosts: proxy X fora" com o `medido_por.nome`, haja ou não linha até o proxy e venha ou não o nó dele na resposta (recorte). A linha de gerência não é mais consultada. Proxy caído sem nenhum cego à vista continua como "Proxy X fora"; cego medido por quem está de pé, ou sem o campo, soma em "Sem visão de N hosts", sem causa. Conferido no Zabbix de teste: "Sem visão de 1 host: proxy proxy-dois fora". A amostra dos testes (`tools/testes/amostra.mjs`) ainda não traz `medido_por`; os testes da faixa o põem à mão.
- **Revisão do produto, documentos:** a pergunta da 003 sobre proxy fora, em `BANCADA.md`, passou a descrever o agrupamento por `medido_por` (nota "Revisão, T013, proxy fora"). `ci:xss`, do critério de pronto, está vermelho desde a mesa da 006: acusa três linhas de `assets/js/mesa/catalogo.js`.
- **Revisão do produto, T008 e T009, texto livre de prova:** o motivo da IA (prova `ia`) e o nome do sysmap (prova `mapa`) chegavam inteiros a quem não via o host que eles citavam, ou o sysmap. Agora só o Super Admin lê o texto do agente nessas duas fontes; os demais leem `proposta do investigador de IA; o motivo aparece para quem decide` (a frase da mesa) e `mapa do Zabbix`. `FiltroPermissao::FONTES` lista as fontes do esquema e diz qual tem frase fixa; o teste compara a lista com o esquema, e fonte que o esquema não tem sai com texto vazio. `TopologiaVivaDados` diz ao filtro quem é Super Admin. A prova de mapa perde o nome do sysmap mesmo para quem o enxerga no Zabbix: devolvê-lo pede o `sysmapid` na prova, que o contrato não tem.
- **Revisão do produto, T008, mapa aceito na mesa (006, RF-05):** o mapa de origem `ia` que perdia host saía com `id` `auto:<host>` e nome de mapa automático, repetindo o id do automático desses hosts; `mapa=auto:<host>` abria um ou outro, conforme a ordem. Agora ele só aparece para quem enxerga todos os hosts dele, como o agente mandou; quem não enxerga algum não o recebe, e o id responde `nao_encontrado`. O nome é texto livre e o id é um resumo dos hostids, feitos para o conjunto inteiro. Em `mapas` nenhum id se repete: se o agente repetir um, vale o primeiro.
- **Revisão do produto, T003, testes das actions:** `tests/TopologiaVivaConfigTest.php` cobre a RF-09 (só Super Admin entra; o token não volta no GET, no teste de conexão nem na recusa; o token guardado não segue para outra URL; só é gravado o que passou no teste) e a RF-01 (item de menu, manifest, `TopologiaVivaView` e o `tv-config` da view). `tests/TopologiaVivaDadosTest.php` roda `topologia.viva.dados` inteira para usuário restrito, admin e Super Admin. Nos dois o agente é o servidor embutido do PHP (`php -S`) em `127.0.0.1`, numa porta livre, só enquanto o teste roda. Falta conferir no Zabbix de teste, com sessão do `tv-restrito`.
- **Revisão do produto, T004, testes de página:** `tools/testes/pagina.test.mjs` passou a cobrir o clique no item da faixa (RF-05), a URL da visão e a página aberta por ela (RF-07), a falha do agente com e sem mapa na tela (RF-10) e a visão agrupada acima de 400 nós, com o item da faixa abrindo o mapa do epicentro. O DOM de mentira guarda os ouvintes, o `history` guarda a URL e o `fetch` falso responde o que o teste mandar. Sem tela o Cytoscape não tem área para medir: "centraliza" é conferido pelo que a página manda enquadrar. A amostra (`tools/testes/amostra.mjs`) agora traz `medido_por` em todo host, igual ao que o agente responde para as mesmas fixtures. Ela ainda difere do agente nas portas sem ligação, na descrição das VLANs, no `de` de algumas provas e no texto delas.
- **Revisão do produto, portões:** o `ci:xss` voltou a sair com 0 (nota da T008 na 006). `tools/testes/pacote.test.mjs` fecha a lista do que vai da raiz para o ZIP, lida com as exclusões do `deploy.sh`, e exige `nt-viva.js`, `nt-mesa.js`, `topologia-viva.css` e a view no pacote; `npm run ci:package` roda o `check-package.mjs` e este teste, que também entra no `ci:viva`. As listas do próprio `tools/check-package.mjs` e o `REQUIRED_FILES` do `nt-install.sh` continuam as do projeto de base.
- **Revisão do produto, conferido no Zabbix de teste** (`tv-teste`, sessão de Admin já aberta no navegador, tema claro, mapa de 1198x612): clicar em "10.11-SWT-TETA parou · 1 na sombra" leva o zoom de 0,6 a 1,6 e deixa a TETA e a linha do corte no meio da tela; escolher o mapa, buscar `10.4-swt-delta`, trocar para 2 saltos e limpar a busca deixam na URL `mapa=zabbix:1`, `host=<id>&saltos=1`, `saltos=2` e de novo só o mapa. A falha do agente e a visão agrupada só foram conferidas no teste de página.
- **T017 a T019 (2026-12-24, pedidos do mantenedor).** Conferidos no Zabbix de teste com a rede de verdade: 227 mapas na lista, 1.493 nós no mapa total. O leiaute ganhou um passo contra sobreposição, que o comentário do código já previa, e quem não tem ligação nenhuma saiu da conta do `cose`; por isso um mapa sem posição guardada pode abrir um pouco diferente de antes. No mapa total a ligação de gerência aparece, mas não puxa os bairros.
- **Revisão da T017 à T019 (2026-12-24).** 25 achados de dois revisores independentes, todos corrigidos. Os que mais pesavam: no mapa total, host ou mapa novo punha um bairro por cima de outro até alguém reorganizar (176 de 176 casos medidos; agora 0); aproximar de um host mudava o bairro do vizinho; sem a lista de mapas, a rede saía em um bairro só e ficava guardada assim; com a camada filtrada, o clique no incidente não levava a lugar nenhum; o Enter abria outro mapa que não o achado; e, com epicentro no mapa total, o pulso ocupava o processador o tempo todo (até 95%; agora 6%). Reorganizar passou a dar sempre o mesmo desenho, em qualquer zoom e camada. Uma segunda revisão, só dos consertos, achou mais seis: o que mais pesava era o bairro inteiro saltar quando o mapa automático trocava de id, porque o id é o do menor host dele.
- **T020 a T025 (2026-12-24, pedidos do mantenedor na revisão ao vivo).** Conferidos no Zabbix de teste com a rede de verdade, 1.493 nós: a busca no mapa total leva o zoom de 0,017 a 1,6 sem trocar a URL; o mapa livre abre em 4,6 s, sem ninguém por cima de ninguém e igual a cada vez; de longe, com zoom 0,27, 940 hosts ficam com nome e 553 viram ponto, sem ficha sobre ficha; as portas aparecem com o nome curto e o dossiê com o nome inteiro. Nenhum erro no console. O ícone por tipo de equipamento ficou de fora: o agente ainda não manda o `papel`.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-23 | Revisão do produto: testes de página, `medido_por` na amostra e teste do pacote | mapa-js |
| 2026-12-23 | Revisão do produto: linha do proxy fora em `BANCADA.md` | rede |
| 2026-12-23 | Revisão do produto: texto livre de prova, mapa aceito na mesa e testes das actions | zabbix-php |
| 2026-12-24 | T017 a T019: busca de mapas, camada das ligações e mapa total | mapa-js |
