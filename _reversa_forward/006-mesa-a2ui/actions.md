# Actions: Mesa de investigação (A2UI)

> Identificador: `006-mesa-a2ui`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/006-mesa-a2ui/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 12 |
| Paralelizáveis (`[//]`) | 4 |
| Maior cadeia de dependência | 4 |

## Fase 1, Preparação

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Instalar as dependências fixadas, o desvio de `zod` da D-03 e o script `build:mesa` → `assets/js/dist/nt-mesa.js` | - | - | `package.json` | 🟢 | `[X]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T002 | Testar superfícies: validação A2UI, próxima da fila, decisão repetida, `usuario.hosts` respeitado em `MiniVizinhanca`, texto malicioso como dado | - | `[//]` | `agente/tests/test_mesa.py` | 🟢 | `[X]` |
| T003 | Testar o portão: perfil, CSRF, ação desconhecida, ligação invisível | - | `[//]` | `tests/PortaoMesaTest.php` | 🟢 | `[X]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T004 | Criar as superfícies `dossie`, `fila` e `conflito` e as ações | T002 | - | `agente/mesa.py` | 🟢 | `[X]` |
| T005 | Criar as superfícies `escada` e `mapas` | T004 | - | `agente/mesa.py` | 🟢 | `[X]` |
| T006 | Criar a rota `POST /api/v1/a2ui` | T004 | - | `agente/servidor.py` | 🟢 | `[X]` |
| T007 | Criar a action do portão, com lista fechada de ações e superfícies e envio de `usuario.hosts`, e registrá-la no `manifest.json` | T003 | `[//]` | `actions/TopologiaVivaMesa.php` | 🟢 | `[X]` |
| T008 | Criar o catálogo e os três componentes, a partir da `prova/` | T001 | - | `assets/js/mesa/catalogo.js` | 🟢 | `[X]` |
| T009 | Criar o painel: carga sob demanda, envio de ações, atalhos e eventos com o mapa | T008 | - | `assets/js/mesa/principal.js` | 🟢 | `[X]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T010 | Ligar mapa e mesa: clicar na linha abre o dossiê, o cartão acende a linha | T006, T007, T009 | - | `assets/js/viva/principal.js` | 🟢 | `[X]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T011 | Testar a mesa na tela: o pacote `nt-mesa.js` em um DOM de teste, com os exemplos do contrato; confere texto, ação, eventos com o mapa e texto malicioso | T009 | - | `tools/testes/mesa-tela.test.mjs` | 🟢 | `[X]` |
| T012 | Somar as licenças novas | T001 | `[//]` | `THIRD-PARTY-LICENSES.md` | 🟢 | `[X]` |

## Notas de execução

- **T001:** `npm run ci:audit` sem nenhuma vulnerabilidade com as versões fixadas. `nt-mesa.js` tem 139 KB comprimido (teto de 250 KB, conferido em `tools/testes/mesa.test.mjs`).
- **T008 e T009:** o contrato com o agente e com o mapa está em `catalogo.md`, nesta pasta. O pacote só aceita oito componentes do catálogo padrão e nenhuma função. A parte da mesa que viaja com o `nt-viva.js` é `assets/js/mesa/carga.js` (botão e carga sob demanda): a T010 chama `ligarMesa(cfg, barra)`.
- **T010:** o mapa chama `ligarMesa(cfg, barra)` e fala com a mesa pelos três eventos da seção 7 do `catalogo.md`. Clique em linha dispara `tv:ligacao-escolhida`; se a mesa cancelar, o dossiê simples da 003 não abre (e fecha, se estava aberto). `tv:realcar` liga a classe `tv-realce` na linha, com o mesmo halo da ligação aberta no dossiê (`estilo.js`), uma linha por vez, e o realce é refeito quando o mapa troca de visão. `tv:mesa-decidiu` chama `atualizar`. A linha acesa não é trazida para a tela se estiver fora dela.
- **T010, conferido no Zabbix de teste** (`tv-teste`, Chrome sem tela, Admin, tema claro, 1680x950): a página abre sem erro nem aviso de console e sem pedido recusado; o `nt-mesa.js` não é pedido antes do clique em "Mesa" e é pedido uma vez depois; com a mesa fechada a linha clicada abre o dossiê simples; com ela aberta o evento sai cancelado, o POST `{"abrir":"dossie","alvo":…}` chega ao portão e o dossiê simples não abre; ao fechar, o foco volta ao botão e o mapa retoma a largura. A "Escada de coleta" da 004 abre para o Admin, com 9 hosts em 6 grupos. O agente de teste ainda não tinha `POST /api/v1/a2ui` (T006): toda superfície respondeu "Não encontrado.". Com o POST da mesa respondido no próprio navegador pelos exemplos do `catalogo.md` (sem PHP e sem agente), o cartão em foco ou sob o mouse acendeu a linha e a apagou ao sair, e a tecla `A` disparou `tv:mesa-decidiu` e um pedido novo de dados. Ao desenhar a primeira superfície, o A2UI escreve um aviso no console ("no markdown renderer is configured"): é a D-05, o pacote não tem renderizador de Markdown. Falta ver as superfícies com o agente de verdade, o tema escuro e o usuário restrito.
- **T002, T004, T005 e T006, a parte Python.** O que o `catalogo.md` não dizia e o código decidiu:
  - **Toda resposta é a tela inteira**, montada em `agente/mesa.py` com os mesmos ids de componente dos exemplos do `catalogo.md` (o teste compara a forma de cada superfície com o exemplo). Literal só em rótulo fixo; nome de host, porta, descrição, motivo da IA e nome de mapa vão no `dataModel`.
  - **Visão do usuário (RF-08).** `mesa.Visao` refaz, sobre o resultado, as regras de `topology/FiltroPermissao.php`: ligação com ponta oculta some, prova fornecida por nó oculto sai, e a marca de conflito (com os 20 pontos) só fica se a outra versão da porta ficou. Além disso, o motivo da IA é trocado por uma frase fixa para quem não decide: é texto livre e pode citar um terceiro host. Ligação que o usuário não enxerga responde a mesma tela da que não existe. `usuario.hosts` nulo só vale com `super`, e `super` só com `hosts` nulo.
  - **Recusa.** Pedido fora do contrato, decisão com `super` falso e superfície que não seja `dossie` pedida por usuário comum são `400 pedido_invalido`. Falha ao montar a resposta é `500 erro_interno`, com frase fixa. Os dois estão em `_reversa_sdd/contratos/http-agente.md`.
  - **Fila.** A ordem é a de `investigador.fila_de_decisao`. Pular mostra a seguinte; depois da última vem um aviso com quantas ficaram sem decisão, e abrir a fila de novo recomeça da primeira. Aceitar e rejeitar só valem para ligação que está na fila e ainda não tem decisão no banco: fora disso a resposta explica ("já tinha sido decidida em outra tela") e mostra a próxima, sem trocar a decisão gravada. O resultado só muda no ciclo seguinte; até lá a mesa tira da fila, e da lista de conflitos, o que foi decidido depois da leitura dele (`decidido_em` ≥ `gerado_em`). Decisão mais antiga o funil já aplicou: se a ligação rejeitada voltou ao mapa por fonte nova (RD-28), ela pode ser decidida de novo.
  - **Conflito.** Uma entrada por porta disputada, em ordem de host e porta, com as duas ligações mais confiáveis que apontam para hosts diferentes. `resolver_conflito` só rejeita a perdedora (a vencedora não vira `manual`); no ciclo seguinte ela some e a vencedora perde a marca. **Não há como pular um conflito:** o contrato não tem ação para isso, e a mesa mostra sempre o primeiro em aberto.
  - **Peso na balança.** A base da fonte (RD-14). Na ligação que só a `ia` sustenta, o peso é a confiança da proposta, sem o desconto do conflito. A prova fornecida pelo dono de um segmento pesa no prato do segmento.
  - **Mapas.** As sugestões vêm de `Investigador.mapas`. O aceito fica na tabela `mapa_aceito` do SQLite, com o nome que a pessoa deixou (uma linha, até 40 caracteres; vazio mantém o sugerido), autor e hora. `correlacao.estruturar` o soma ao fim da lista de mapas, com `origem` `ia`, e o ciclo refaz a estrutura quando a lista de aceitos muda, como faz com as decisões.
  - **Banco.** A mesa tem conexão própria com o SQLite e atende um pedido por vez (`servidor.criar(..., con)`).
- **T006, conferido no agente de teste** (`tv-teste`, 2026-12-23): imagem refeita com `docker compose -f agente/tests/docker-compose.teste.yml up -d --build agente`; o `/saude` respondeu com 14 hosts e o banco do volume ganhou as tabelas `coleta_vazia` e `mapa_aceito` sem erro. Dentro do container, com a amostra de hostids do Zabbix de teste e um banco de memória, `mesa.atender` montou o `dossie` de uma das ligações em conflito (cartão, balança e vizinhança de 5 nós) e o `conflito` da porta `gigabit-ethernet-1/1/5` do `10.4-SWT-DELTA` (ficar com `10.11-SWT-TETA` ou com `10.13-SWT-IOTA`); para um usuário que não vê o TETA, o dossiê dessa ligação respondeu a tela de "não está mais no mapa", e a outra versão saiu sem a marca de conflito, com confiança 65. **Falta a volta inteira pelo PHP**, com sessão de Admin no Zabbix de teste: `POST zabbix.php?action=topologia.viva.mesa`, com `nt_csrf` (o `csrf.mesa` do `tv-config` da página) e `corpo`.
- **Revisão do produto, fecho da feature:** faltavam `legacy-impact.md` e `regression-watch.md` nesta pasta; foram escritos. No critério de pronto do roadmap, os dois itens que `tools/testes/mesa.test.mjs` prova (250 KB e página sem a mesa) estão marcados. `_reversa_sdd/architecture.md` passou a descrever a fronteira como ela ficou: o agente recorta por `usuario.hosts` na mesa, e o PHP tem `ClienteAgente`, `FiltroPermissao` e `PortaoMesa`.
- **Revisão do produto, o que o usuário restrito recebe pelo mapa** (`topologia.viva.dados`, filtro da 003): o mapa aceito na mesa só aparece no seletor de quem enxerga todos os hosts dele, com o nome que a pessoa deixou; quem não enxerga algum não o recebe. O motivo da IA, no dossiê simples do mapa, só o Super Admin lê; os demais leem a mesma frase fixa da mesa. Detalhe em `_reversa_forward/003-mapa-vivo/interface-php-js.md`.
- **T011:** a ação estava citada no roadmap (seção 9) e faltava nesta lista. `tools/testes/mesa-tela.test.mjs` carrega o `nt-mesa.js` de `assets/js/dist/` em um DOM de teste (`happy-dom` 21.0.4, só de desenvolvimento, `npm audit` limpo) e troca o `fetch` pelos exemplos do `catalogo.md`. Confere o texto que cada componente desenha, o `tv:realcar` do cartão, o POST de cada decisão por clique e por tecla, o `tv:mesa-decidiu`, a recusa do portão, o dossiê de quem não decide e marcação maliciosa em todos os campos de texto do exemplo da fila. Sem o desvio de `zod` da D-03, os cinco testes falham. Roda no `ci:viva`, que por isso passa a precisar de `npm ci` e de `npm run build` antes: o job `node` do GitHub já faz o `npm ci`; o job `viva` do `.gitlab-ci.yml` não faz. Tema, foco visível e largura continuam com a bancada.
- **Revisão do produto, T008, `ci:xss`:** o portão acusava três linhas do `catalogo.js` (`${x.texto}`, `${n.nome}` e `${n.rotulo}` ao lado de uma tag). São ligações de texto do Lit, que escapam o valor; o `check-xss.sh` é uma busca por linha e não distingue isso de HTML montado à mão. Nas duas listas os campos agora chegam ao template desestruturados, e o portão volta a sair com 0. O que prova que o texto continua texto é o teste da T011, e `mesa.test.mjs` recusa `unsafeHTML`, `unsafeSVG`, `unsafeStatic` e `innerHTML` em `assets/js/mesa/`, que nem o `ci:xss` nem o `ci:eslint` veem.
- **Revisão do produto, conferido no Zabbix de teste** (`tv-teste`, sessão de Admin já aberta no navegador, tema claro), com o `nt-mesa.js` refeito: a mesa abre a fila pelo PHP e pelo agente ("Não há propostas esperando decisão."); com ela aberta, a linha clicada no mapa abre o dossiê na mesa, com o cartão, a prova do mapa na balança e os cinco nós da vizinhança com nome e rótulo; o mouse sobre o cartão acende a linha (`tv-realce`) e a apaga ao sair; console sem erro. Nenhuma decisão foi enviada.
- **Revisão do produto, a parte Python (T002, T004, T005, T006).**
  - **Escada.** O passo mostrado é o do degrau, e o host que já tem o template sai no degrau novo da 004, `aguardar_coleta` ("Aguardar a próxima coleta e conferir o item no Zabbix."): antes a mesa mandava vincular o template que o motivo dizia já estar vinculado.
  - **Nome do mapa aceito.** O corte em 40 caracteres não deixa mais espaço no fim, e há teste para o caractere de controle que não é espaço (NUL, ESC, U+202E).
  - **Visão do usuário (RF-08).** O nome do sysmap, na prova de fonte `mapa`, vira frase fixa para quem não é Super Admin, como o motivo da IA: o sysmap tem permissão própria, que o agente não conhece, e o nome pode citar host ou cliente que o usuário não vê.
  - **Decisão e mapa.** Depois de gravar uma decisão ou um mapa aceito, o agente refaz o resultado antes de responder (`zabbix.Coletor.refazer`, com a leitura que já tem, sem ir ao Zabbix): a busca que o `tv:mesa-decidiu` dispara já traz a decisão. Antes ela trazia o estado antigo, e o mapa levava até um ciclo do agente mais um da tela para mudar. O funil roda em uma linha de execução por vez (`Coletor._trava`). O `gerado_em` continua sendo a hora da leitura.
  - **Conexão parada.** O servidor HTTP fecha, sem resposta, a conexão que fica 10 s sem mandar o pedido inteiro (`servidor.TEMPO_LIMITE_S`). O número de conexões continua sem limite: a porta fica publicada só para o servidor web.
  - **Conferido em uma cópia do agente de teste** (mesma imagem, banco descartável, para não gravar decisão no `tv-teste`): `resolver_conflito` respondeu em 3 ms e, no pedido seguinte, a perdedora era `404` e a vencedora estava sem a marca, com o mesmo `gerado_em`; o dossiê de um usuário sem o `10.13-SWT-IOTA` trouxe a frase fixa no lugar do nome do sysmap; conexão sem pedido e POST com o corpo pela metade foram fechados em 10,0 s.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-23 | Notas de execução da parte Python (T002, T004, T005, T006) | agente-python |
| 2026-12-23 | Revisão do produto: T011 (teste da mesa na tela) e `ci:xss` verde | mapa-js |
| 2026-12-23 | Revisão do produto: `legacy-impact.md`, `regression-watch.md` e critério de pronto | rede |
| 2026-12-23 | Revisão do produto, parte Python: escada, nome do mapa, nome do sysmap, decisão que refaz o resultado, tempo limite | agente-python |
| 2026-12-24 | Feature 010 (RD-30): a tabela `mapa_aceito` passa a guardar também o mapa criado na página, com a coluna `origem`; a superfície `mapas` lista os guardados, com **Apagar**, e o aviso das ações de mapa virou um `Text` próprio (`/aviso`), como na fila | agente-python |
