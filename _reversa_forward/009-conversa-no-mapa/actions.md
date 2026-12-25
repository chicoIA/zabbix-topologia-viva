# Actions: Conversa no mapa

> Identificador: `009-conversa-no-mapa`
> Data: `2026-12-24`
> Roadmap: `_reversa_forward/009-conversa-no-mapa/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 18 |
| Paralelizáveis (`[//]`) | 7 |
| Maior cadeia de dependência | 6 |

O agente e o PHP (T001 a T003, T005 a T010 e T015 a T017) foram escritos em uma frente; a página (T004, T011 a T014), em outra. As duas se encontram no contrato das seções 5.2 e 5.4 do roadmap.

## Fase 1, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Testar o diário, as regras da seção 5.1, o rascunho, o confirmar com o funil de verdade, o desfazer, o conflito entre dois usuários, a expiração, o que o usuário comum não vê, o texto da rede como dado e o laço da IA com provedor de mentira | - | `[//]` | `agente/tests/test_conversa.py` | 🟢 | `[X]` |
| T002 | Testar o despachante MCP nas duas eras, com as recusas, e a rota `POST /mcp`: token de sessão, `Origin`, `405`, tamanho | - | `[//]` | `agente/tests/test_mcp.py` | 🟢 | `[X]` |
| T003 | Testar o portão: perfil, CSRF, listas fechadas de tipo, ação e campos, tamanhos, o campo `usuario` e o `mcp.url` | - | `[//]` | `tests/PortaoConversaTest.php` | 🟢 | `[X]` |
| T004 | Testar o painel em um DOM de teste: estado, formulário, rascunho, marcas e texto malicioso por `textContent` | - | `[//]` | `tools/testes/` | 🟢 | `[X]` |

## Fase 2, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T005 | Criar a tabela `correcao` (o diário, D-06), o contador `versao` e o desfazer; `decidir` passa a escrever nela | T001 | - | `agente/banco.py` | 🟢 | `[X]` |
| T006 | Criar o despachante JSON-RPC do MCP sobre as três ações (D-03) | T002 | `[//]` | `agente/mcp.py` | 🟢 | `[X]` |
| T007 | Criar as sessões por usuário, o rascunho, as três ações, o confirmar, o descartar e as marcas | T005, T006 | - | `agente/conversa.py` | 🟢 | `[X]` |
| T008 | Criar o laço com a IA (D-04, D-09) e o prompt de sistema | T007 | - | `agente/conversa.py`, `agente/prompts/conversa.md` | 🟢 | `[X]` |
| T009 | Criar as rotas `POST /api/v1/conversa` e `POST /mcp`, com o token de sessão | T007 | - | `agente/servidor.py` | 🟢 | `[X]` |
| T010 | Criar o portão e a action, registrá-la no `manifest.json` e entregar `urls.conversa` e `csrf.conversa` | T003 | `[//]` | `topology/PortaoConversa.php`, `actions/TopologiaVivaConversa.php` | 🟢 | `[X]` |
| T011 | Criar o painel: assunto, botões, formulário, conversa, rascunho, correções e cliente MCP | T004 | - | `assets/js/viva/conversa.js` | 🟢 | `[X]` |
| T012 | Criar a camada de rascunho no Cytoscape: a ligação que sai, a que entra e a marca de quem edita | T011 | - | `assets/js/viva/conversa.js` | 🟢 | `[X]` |
| T013 | Criar a voz pela Web Speech API, com o aceite da D-11 | T011 | `[//]` | `assets/js/viva/conversa.js` | 🟢 | `[X]` |

## Fase 3, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T014 | Ligar o painel ao mapa: botão na barra, assunto pelo clique, consulta a cada 3 s e busca do mapa quando `versao` muda | T010, T012 | - | `assets/js/viva/principal.js` | 🟢 | `[X]` |
| T015 | Criar a IA de mentira e o serviço `ia` do compose de teste, atrás de um profile | T008 | - | `agente/tests/ia_de_mentira.py`, `agente/tests/docker-compose.teste.yml` | 🟢 | `[X]` |
| T016 | Somar ao roteiro do Zabbix de teste os passos da conversa, como Super Admin e como usuário restrito | T009, T010 | - | `agente/tests/conferir_zabbix.py` | 🟡 | `[X]` |

## Fase 4, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T017 | Escrever a RD-31 e a RD-32, os contratos das duas rotas e da action, e o guia de uso | T009, T010 | - | `_reversa_sdd/domain.md`, `_reversa_sdd/contratos/http-agente.md`, `_reversa_forward/003-mapa-vivo/interface-php-js.md`, `docs/CONVERSA.md` | 🟢 | `[X]` |
| T018 | Conferir no Zabbix de teste, 7.0 e 8.0: o roteiro da T016, o painel na tela e um cliente MCP de verdade | T014, T016 | - | `BANCADA.md` | 🟢 | `[X]` |

## Notas de execução

- **T016, rodada na T018.** O roteiro pede a porta do agente alcançável de onde roda (`--agente`; o padrão é a porta do Zabbix mais 10, como no compose).
- **T005, o diário.** Cada linha de `correcao` guarda o que cada decisão escreveu e o que havia antes naquele id, as chaves da D-10, quem fez e, se foi desfeita, quem desfez. `versao` é o maior número entre as correções e os desfazeres, e sobe em toda escrita. A decisão da mesa entra como tipo `decisao`, sem frase e sem nome, que a mesa não tem: quem lista as correções monta a frase com os nomes de hoje e usa o nome que a conversa já viu para aquele usuário (ou `usuário <id>`).
- **T007, o que o roadmap não dizia e o código decidiu.** Está tudo no roadmap, seções 5.1 a 5.3, corrigido no mesmo commit:
  - **Porta.** As interfaces que valem são as que aceitam ligação entre dois hosts: sem a interface VLAN, o membro de LAG e a porta de segmento. Com elas o funil desenharia a ligação em outro lugar (porta-mãe, LAG, segmento), e o mapa não faria o que o rascunho prometeu. É a mesma lista que vai em `assunto.portas`.
  - **Ponta.** Além de `host:<hostid>` e do nome, vale o hostid sozinho e o único host que contém o texto. A ponta em outra visão do mesmo equipamento (RD-02) vai para a principal, onde o funil poria a decisão.
  - **Ligação nova sem porta entre hosts já ligados é recusa.** Medido com o funil: a prova `manual` sem porta se junta à ligação que o par já tem (RD-15). A que existia virava `manual`, e a pedida não aparecia. Com as duas portas é outro cabo, e passa.
  - **A varredura.** `test_varredura_toda_correcao_que_o_rascunho_aceita_o_mapa_cumpre_e_desfazer_devolve` propõe, na amostra, tirar, trocar cada porta e cada vizinho de cada ligação entre hosts, e criar entre cada par. Tudo o que o rascunho aceita (mais de 300 correções), o funil cumpre com o id prometido e confiança 100, e desfazer devolve o mapa de antes. Nenhum caso ficou como falha esperada.
  - **Rejeição sem a fonte `manual` (desvio do pedido, que dizia "as fontes que ela tem hoje").** Medido com o funil: criar uma ligação sem porta e depois trocar a porta dela apagava as duas. A rejeição da antiga guardava `manual`, e a nova, que só tem `manual` e casa com a antiga pela porta nula (RD-28), não era "fonte nova". Sem a `manual` nas fontes guardadas, a troca funciona, e a pessoa que tira uma ligação pode criá-la de novo depois. Está na RD-31. Teste: `test_trocar_a_porta_de_ligacao_que_uma_pessoa_criou_nao_apaga_as_duas`.
  - **Parado** (D-07) é sem pedido da pessoa: a consulta do painel, a cada 3 s, não conta.
  - **Revisão** (D-10) vale também para o desfazer e para a decisão tomada na mesa: a conversa os vê pelo diário, na consulta seguinte de cada um.
  - **Item cuja ligação saiu do mapa** entre a proposta e a confirmação sai do rascunho com um aviso, sem virar correção.
- **T007, a rejeição da mesa que guarda a `manual`.** Se a mesa rejeitar, em um conflito, uma ligação que uma pessoa tinha criado, a rejeição guarda a fonte `manual` (é `banco.decidir`, que não mudou). Outra ligação entre os mesmos hosts, com portas que casem com a rejeitada, ficaria fora do mapa. O rascunho pergunta ao próprio funil (`correlacao._rejeitada`) e recusa, dizendo qual correção desfazer; a conferência se repete ao confirmar. Teste: `test_rd28_rejeicao_da_mesa_sobre_ligacao_criada_por_pessoa_barra_a_nova_ate_ser_desfeita`.
- **T008, a IA.** O resultado de botão e o da ação pedida por quem não tem ferramentas entram na conversa como mensagem do agente, e não na da IA: são texto da rede sem higienizar, e a história que volta para a IA só leva as falas da pessoa e as dela. Para a IA, a explicação traz as fontes das provas, não o texto delas. A conta de tokens do dia é a do banco, relida pela conversa a cada minuto; o investigador soma o gasto da conversa na hora (`Investigador.gastar`).
- **T006, a era nova do MCP.** O roadmap dá o nome dos campos `ttlMs` e `cacheScope`, não os valores. Ficaram 300000 e `private`, em `agente/mcp.py`. Não foram conferidos com um cliente de `2026-07-28`.
- **T009.** Corpo maior que 64 KiB no `/mcp` é `413`; JSON torto, `400` com `-32700`. O `DELETE` ganhou resposta só no `/mcp` (`405`): nas outras rotas segue sendo rota que não existe.
- **T010.** O teste de `TopologiaVivaConfig` compara o `tv-config` inteiro, e foi ajustado para as duas chaves novas.
- **T015.** O agente de teste sobe com `IA_PROVEDOR=nenhum`, como antes subia sem IA. Com `TV_IA_PROVEDOR=thinker`, `TV_IA_URL=http://ia:8099/v1` e `--profile ia`, a conversa por texto anda com a IA de mentira. Não foi rodado em container; a regra dela e o caminho `IA_PROVEDOR` → provedor → fala → rascunho têm teste (`Ensaio` e `Rota`, em `test_conversa.py`).
- **Revisão de 2026-12-25.** O que mudou está no roadmap, seções 3 a 6, corrigido no mesmo commit:
  - **O funil de ensaio.** A conversa previa o que o funil faria com a prova `manual` (RD-15, RD-18, RD-28) e errava onde só ele sabe: a ligação que uma rejeição esconde, a que é feita de uma prova de cada ponta, a porta que o LLDP já tornou segmento. Agora cada item é ensaiado no funil, sem gravar, ao ser proposto e ao ser confirmado (`conversa._ensaio`): entre os hosts do item, as ligações têm de ficar exatamente as prometidas, ou é recusa. A varredura passou a conferir também que nada fora de `sai` deixou o mapa, com porta digitada nos hosts sem interface conhecida. No item de desfazer, `sai` e `entra` vêm do mesmo ensaio.
  - **Tirar o que uma `aceita` de outro id sustenta.** A `aceita` sem porta que o funil junta ao cabo com porta dá a `manual` a uma ligação de outro id. Tirar ou trocar essa ligação rejeita a `aceita` na mesma correção, e o desfazer devolve as duas.
  - **`edicao`.** `confirmar` aplicava o rascunho como estava no agente, e não o que a pessoa viu: entre a última consulta e o clique, a IA ou o cliente MCP trocava um item sob o mesmo número. O estado devolve a edição do rascunho, e `confirmar` a manda de volta; com um turno da IA em andamento, `confirmar` espera. **A página (T011) precisa mandar `edicao`**: sem ela, o portão responde `pedido_invalido`.
  - **Desfazer pelo diário.** A conferência era pelo valor da decisão. Desfeita fora de ordem, a correção devolvia a decisão de outra, que o diário já mostrava como desfeita. Agora é por quem escreveu: a correção mais nova que decidiu o mesmo id herda o `antes` da que é desfeita (`banco._devolucao`).
  - **CLI e tokens.** Com provedor de CLI, só o Super Admin conversa por texto, até a bancada responder a pergunta da 005 (`BANCADA.md`). Quem não é Super Admin gasta na conversa até um décimo de `IA_TOKENS_DIA` por dia, e o laço com ferramentas para quando gasta o que restava.
  - **Miúdos.** O id de segmento vai higienizado para a IA; argumento vazio vale como ausente também onde a ação não o tem; `nova` no meio de um turno descarta a resposta dele; a mensagem só guarda o que se imprime, e a resposta HTTP não cai com meio par substituto; linha estragada do diário vale como vazia; uma marca por pessoa e par, com o id da ligação que existe; a ação pedida pelo cliente MCP conta na D-07.
- **T004 e T011 a T014, a página.** Escrita em outra frente, a partir do contrato das seções 5.2, 5.4 e 5.5: `assets/js/viva/conversa.js`, com os testes em `tools/testes/conversa.test.mjs` e mais um em `pagina.test.mjs`. As arestas provisórias do rascunho levam o dado `rascunho`, e o desenho as ignora em quatro lugares (arranjo, bairros, grupos e filtro de camada).
- **A junção das duas frentes (2026-12-25).** As duas fecharam o mesmo defeito, o `confirmar` que aplicava o que a pessoa não tinha visto, de jeitos diferentes: a página passou a mandar os itens da tela, e o agente, a pedir a edição do rascunho. Ficou a do agente, `edicao`, e a página foi ajustada. O botão de cada item do rascunho se chama **Remover**. E o Confirmar espera 1,5 s quando um item chega sozinho, pela consulta, para não surgir debaixo do clique.
- **T018, feita (2026-12-25).** Com a 010 por baixo, nos Zabbix de teste subidos do zero. `conferir_zabbix.py` passa inteiro nos dois: 105 conferências no 7.0.33 (57 como Super Admin e 48 como restrito) e 106 no 8.0.1. No navegador, 7.0 claro e 8.0 escuro, sem erro no console: assunto pelo clique, explicar, rascunho com a camada no mapa, confirmar, correções, desfazer, o formulário de corrigir com a troca de porta, a ligação que faltava criada e desfeita, a caixa do cliente MCP, a marca "em edição" vista por um usuário restrito, que só tem o **Explicar**, e o aviso de revisar para quem confirma em segundo na mesma ligação (D-10). Com a IA de mentira (`--profile ia`), a fala virou item no rascunho e o pedido de comando foi recusado. Um cliente MCP de verdade (Claude Code 2.1.355) listou as três ações, explicou e propôs: a proposta apareceu no rascunho do painel aberto, e o token parou de valer ao encerrar. Não conferido: IA de verdade e voz com microfone.
- **O ensaio no funil, medido.** Sobre a foto da rede real, em memória (1.409 hosts, 1.682 ligações): propor leva 0,5 s em média e 1,1 s no pior caso; confirmar, 0,9 s e 1,1 s. Dez correções feitas e desfeitas devolvem as mesmas ligações.
- **Revisão independente do resultado junto (2026-12-25), a página.** O Confirmar só esperava o item que chegava pela consulta: com um clique duplo, o primeiro era recusado pela edição velha, a resposta já pintava o item do cliente MCP com a edição nova, e o segundo aplicava os dois. A espera de 1,5 s passou a valer para todo item que a pessoa não pediu agora, na resposta que for. O agente de mentira dos testes da página marcava o desfazer como linha nova do diário; passou a marcar a correção como desfeita, como o de verdade. Saíram duas sobras da página: a frase de um erro que o PHP nunca manda e a condição para uma linha de diário que não existe.
- **Revisão independente do resultado junto (2026-12-25), o agente e o PHP.** Cada achado reproduzido antes de mexer, e conferido depois por um verificador que não escreveu o conserto:
  - **O token MCP.** Ele guardava o perfil da hora em que foi aberto: a conta rebaixada ou desativada no Zabbix seguia lendo a rede por até 8 h. Quem confere o perfil é o portão do PHP, a cada consulta do painel: o agente só aceita o token enquanto essa consulta segue chegando como Super Admin. Uma hora sem ela e o `/mcp` responde 401; com o painel de volta, o mesmo token volta a valer, até vencer. A nota do painel diz isso ao mostrar o token.
  - **O item mostra o que muda no mapa inteiro.** Tirar a única ligação de um host faz o funil ligá-lo a quem o alcança pela VLAN ou pela rede IP, ou só a quem o mede, e criar uma tira essas. O `sai` e o `entra` do item vêm do ensaio no mapa inteiro, e a camada de rascunho desenha o resto.
  - **O Confirmar para no item que mudaria o que o rascunho não desenhou (RD-32).** Cada item é desenhado sozinho e aplicado depois dos anteriores: ao confirmar, ele é ensaiado de novo no mapa de agora, também o desfazer, e só vira correção se o mapa ficar como ele desenhou. Se não, o que já foi aplicado fica, o item recebe o desenho de agora e a edição nova, e a pessoa confirma de novo. Na amostra, em 18.542 rascunhos de dois itens, o Confirmar punha no mapa o que nenhum item mostrava em 24: agora nenhum, e ele para no segundo item em 970.
  - **Miúdos.** A rejeição de antes do diário, que a ligação nova traria de volta, diz as portas com que propor; a prova manual diz "aceita por uma pessoa", e não mais "na mesa"; a IA de mentira dos ensaios ficou fora da imagem do agente; o guia cadastra o servidor MCP com o endereço como o painel o mostra.
  - **Testes.** Três regras do agente e três das actions do PHP passavam com a linha quebrada: cada uma ganhou teste que falha sem ela.
- **Conferido do zero depois de tudo (2026-12-25).** `conferir_zabbix.py`: 113 conferências no 7.0.33 (63 como Super Admin e 50 como restrito) e 114 no 8.0.1; a coleta, 32 em cada um; sem falha. No navegador, nos dois: o Confirmar desligado por 1,5 s depois de cada item; no 7.0, dois itens que tiram as duas ligações do mesmo host: o primeiro Confirmar aplica um e para no outro, com o aviso e a gerência tracejada, o segundo aplica, e desfazer devolve as duas. Com a foto da rede real, pelo painel: explicar em 0,06 s, propor em 0,6 s, confirmar em 1,0 s.
- **Verificador dos consertos da página (2026-12-25).** A espera do Confirmar contava que o propor e o desfazer da pessoa sempre traziam um item novo, o dela. Não trazem quando ela propõe de novo o que já está no rascunho, ou quando o agente recusa: o único item novo da resposta era o do cliente MCP, e o botão ficava ligado. A espera de 1,5 s passou a valer para todo item que entra ou muda, também o que ela pediu, e o item que o Confirmar devolve redesenhado também a liga: a página compara o item inteiro, e não só o número e o texto. O agente de mentira dos testes troca no lugar o item proposto de novo, como o de verdade.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial, com a parte do agente e do PHP feita | agente-python |
| 2026-12-25 | Consertos da revisão: funil de ensaio, `edicao`, desfazer pelo diário | agente-python |
| 2026-12-25 | A página, a junção das duas frentes e a conferência nos dois Zabbix (T004, T011 a T014 e T018) | bancada |
| 2026-12-25 | Revisão independente: a espera do Confirmar em qualquer resposta | bancada |
| 2026-12-25 | Revisão independente: os achados do agente e do PHP, e a espera do Confirmar para todo item | bancada |
