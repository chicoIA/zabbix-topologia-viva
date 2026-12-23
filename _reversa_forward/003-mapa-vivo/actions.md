# Actions: Mapa vivo

> Identificador: `003-mapa-vivo`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/003-mapa-vivo/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 16 |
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

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T016 | Criar o ambiente de teste (Zabbix 7.0 + módulo + agente em modo amostra) e o script `agente/tests/preparar_zabbix.py`, que cria os hosts, gera a amostra com os hostids reais e habilita o módulo. A bancada executa | T006, T009, T010, T012, T014, T015 | - | `agente/tests/docker-compose.teste.yml` | 🟢 | `[X]` |

## Fase 5, Polimento

Sem ações nesta fase; a conferência é da bancada (`BANCADA.md`).

## Notas de execução

- **T004:** o script `ci:viva` ficou `node --test tools/testes/*.test.mjs`. A lista de arquivos, expandida pelo shell, não depende de como cada versão do Node trata uma pasta nesse argumento (o CI usa o 22; aqui só o 26 foi testado, e nele as duas formas passam). O `ci:bundle-drift` passou a comparar também o `nt-viva.js`.
- **T013:** a faixa lista o host caído (não a linha), o host caído que nenhuma sombra explica, a porta caída entre dois vivos e o proxy fora. "· N na sombra" só aparece com N maior que zero. Host cego sem proxy caído ao lado soma em "Sem visão de N hosts", sem causa (pergunta no `BANCADA.md`).
- **T013:** leiaute da primeira vez com o `cose`, sem gravidade e com as ilhas arrumadas no próprio `grafo.js`, para dar as mesmas posições em qualquer janela. O `cose` do Cytoscape 3.28.1 trata a caixa do nó com largura e altura trocadas; a saída é transposta (comentário em `arrumar`).
- **T014:** o epicentro engrossa quando o zoom afasta, para continuar visível com o mapa inteiro na tela. O `papel` do nó ainda não muda o desenho.
- **T005, T006:** as rotas conferem a entrada com os mesmos formatos do PHP (`TopologiaVivaDados`): parâmetro ausente, repetido ou fora do formato é `400`; mapa, host ou ligação que não existe é `404`; sem nenhuma leitura completa, `503`. Leitura velha continua sendo servida, e a tela avisa pelo `gerado_em`. Dois pontos do filtro do PHP ficaram presos em teste do agente: toda prova vem de uma ponta da ligação, do host dono de um segmento ou de `servidor`, e o estado do mapa segue queda > cego > problema > desconhecido > vivo.
- **T015:** o dossiê usa a ligação que já veio na resposta do mapa; `recurso=ligacao` não é chamado. A busca de host pede `todos` uma vez, ao primeiro foco no campo, para alcançar a rede inteira. Não há legenda na tela.
- **T016:** conferido em 2026-12-23 com os containers do projeto `tv-teste`: `/saude` e as quatro rotas no agente (`127.0.0.1:8095`), e `topologia.viva.dados` para o Admin no Zabbix de teste (`127.0.0.1:8085`). Para o Admin, `topologia`, `vizinhanca`, `mapas` e o recorte de um mapa saem do PHP iguais aos do agente, sem perder prova. Falta a bancada conferir no navegador e com o usuário restrito (`roadmap.md`, seção 10).
- **Revisão, T006:** só há rotas `GET`. Qualquer outro método, e o pedido que a biblioteca recusa sozinha, respondem no formato do contrato: `401` sem o token, `404` com ele, `400` para pedido malformado. Antes saía a página de erro em HTML da biblioteca, com o pedido repetido no texto.
- **Revisão, contrato:** o nó de host ganhou `medido_por` (`id`, `nome` e `estado` de quem o mede), em `topologia.schema.json`. A ligação de gerência só existe para o órfão (RD-21), então o host cego que tem vizinhança chegava sem nada que apontasse o proxy caído, e a faixa dizia "Sem visão de N hosts" sem a causa. O agente já manda o campo; falta a faixa (`assets/js/viva/incidentes.js`) agrupar os cegos por ele.
- **Revisão, portões:** o `ci:xss` passou a conhecer os campos de texto do contrato (`nome`, `descricao`, `texto`, `interface`, `porta_a`, `porta_b`, `membros`, `detalhe`, `rotulo`) e, a cada execução, planta uma linha insegura por campo e sai com 2 se não acusar todas. O `deploy.sh` exclui todo arquivo ou pasta oculta com `'.*'`, e o `ci:package` falha se algum entrar no pacote.
- **Revisão, T008 e T009:** o recorte passou a ser feito no PHP, depois do filtro. `TopologiaVivaDados` pede sempre a rede inteira ao agente, filtra e só então recorta o mapa ou a vizinhança (`FiltroPermissao::recorte`, com a regra do agente: segmento não conta salto, proxy e servidor não dão passagem); a ligação avulsa é procurada na rede já filtrada. As rotas de recorte do agente não são mais chamadas pelo PHP: feitas antes do filtro, elas atravessavam o host oculto. O pedido pelo que está oculto faz as mesmas chamadas que o pedido pelo que não existe. Para quem vê tudo, a resposta continua igual à do agente (conferido com as respostas do agente de teste).
- **Revisão, T008:** o filtro também tira a marca de conflito quando a outra ligação da porta saiu (devolvendo os 20 pontos da RD-15 e refazendo o veredito), soma em `nao_monitorados` o host oculto que o segmento anuncia por LLDP, e só deixa passar os campos de `topologia.schema.json` em nó, porta, VLAN, ligação e prova (o teste compara a lista do filtro com o esquema). Em `mapas`: mapa do Zabbix só para quem o enxerga no Zabbix (`API::Map()->get`), mapa automático que perde host ganha id e nome do primeiro host visível, e `mapa=<id>` só vale se o id estiver na lista que o usuário recebe.
- **Revisão, T008, o que ficou aberto:** host que perde todos os vizinhos continua sem ligação nenhuma. Fechar isso pede a ligação de gerência (RD-21) igual à que o agente daria, com id, transporte, estado e posição na lista; isso é cálculo de topologia e fica com o agente.
- **Revisão, T010:** do `/saude` só passam `ok`, `idade_s`, `hosts` e `ia`, cada um com o tipo do contrato (`ClienteAgente::saude`). Endereço que não responde como o agente dá sempre `agente_fora`, seja porta fechada, 404 ou outro serviço; o 503 continua `sem_dados`.
- **Revisão, T013, causa única:** `incidentes.js` tem uma análise só, lida pela faixa (`agrupar`) e pelo desenho (`causas`, em `elementos`): os dois apontam a mesma causa. Segmento não é host: epicentro com segmento caído vai para o dono, se foi ele que caiu, ou vira o item da porta dona (`<host>: porta <porta> caiu`, com a sombra que houver atrás); o segmento não conta em "N na sombra" e é desenhado "na sombra".
- **Revisão, T013, grupo caído sem epicentro na resposta** (o vizinho vivo ficou fora do recorte ou da permissão, ou a ilha caiu inteira): em `vizinhanca`, responde quem está mais longe do centro, porque é na borda do recorte que a ligação com o vizinho vivo se perde; em mapa e em permissão parcial, o de menor id, só para a ordem da resposta não mudar a escolha. Acertar sempre nesses dois casos pede que o agente marque a causa no nó (contrato); a faixa também ainda não lê o `medido_por`.
- **Revisão, T014:** a ligação presumida fica a 85% de opacidade, não a 45% (`roadmap.md` corrigido): a 45% o traço dava 1,8:1 sobre o fundo claro e 2,1:1 sobre o escuro; a 85% dá 3,3:1 e 4,5:1. Na sombra a linha vai inteira, porque no tema escuro ela já parte de 3,7:1. `tools/testes/estilo.test.mjs` faz a conta com os tokens da folha e o estilo que o Cytoscape aplica.
- **Revisão, T015:** a lista de mapas é pedida a cada ciclo. Com o dossiê aberto o mapa cede a largura dele (`.tv-com-dossie`), e a ligação clicada nessa faixa é trazida para a parte livre (`trazer`, só deslocamento, sem zoom). Valor do contrato sem acento ou em sigla minúscula passa por uma tabela antes de ir para a tela (`provável`, `gerência`, `descrição`, `TCP`). A coluna dos termos do dossiê para na metade da largura. `tools/testes/pagina.test.mjs` roda a página inteira no Node, com um DOM mínimo.
- **Revisão, T013 a T015, conferido no Zabbix de teste** (`tv-teste`, sessão já aberta no navegador, tema claro, janela de 1680x950): `recurso=mapas` em 0, 30 e 60 s; `host=<KAPA>&saltos=1` com a TETA "✕ parou" e a KAPA "na sombra", igual a `saltos=2`; ligação clicada sob o dossiê trazida para a parte livre, sem mudar o zoom; dossiê com nome de 128 caracteres: termos em 164 px, valores em 152 px, "queda · epicentro" em uma linha. Falta o tema escuro e o usuário restrito.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
