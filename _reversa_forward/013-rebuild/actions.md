# Actions: Rebuild da Topologia Viva

> Identificador: `013-rebuild`
> Data: `2026-12-25`
> Roadmap: `_reversa_forward/013-rebuild/roadmap.md`

## Como se divide

Branch `codigo/013-rebuild`, a partir da 012. Cada frente da etapa 2 tem um subagente, uma branch local e um diretório de trabalho próprios. Quem codifica escreve antes o teste que falha. Quem revisa não é quem escreveu.

Dono de cada arquivo na etapa 2. Os outros não mexem nele:

| Frente | Arquivos |
|---|---|
| Dados | `agente/{papel,provas,correlacao,estado,zabbix,interfaces,coleta,investigador,validar}.py` e os testes deles |
| Tela | `assets/js/viva/` e `assets/js/mesa/`, menos `conversa.js` e `tipos.js`; `views/`; `assets/css/topologia-viva.css`, menos o bloco da conversa (a regra `.tv-conversa .tv-equipamento` está fora dele, e é da Tela); e os testes deles, com `pagina.test.mjs` |
| Operador | `agente/{conversa,banco,mcp,servidor,mesa,tipos}.py`, `agente/prompts/conversa.md`, `topology/Portao*.php`, `topology/ClienteAgente.php`, `actions/TopologiaViva*.php`, `assets/js/viva/conversa.js`, o bloco `.tv-conversa` do CSS e os testes deles |
| Instalação | `docs/`, `README.md`, `agente/README.md`, `docker-compose.yml`, `.env.exemplo`, `agente/tests/{conferir_zabbix,preparar_zabbix}.py` e `docker-compose.teste.yml` |

`tipos.js`, o esquema, o filtro do PHP e as amostras (`fixtures/`) só mudam na etapa 1. `assets/js/dist/` é refeito uma vez só, na junção.

## Ações

| ID | Descrição | Requisitos | Depende de | Status |
|---|---|---|---|---|
| **Etapa 1** | **Base, em sequência** | | | |
| T001 | Remoção das telas herdadas, com portões, build, deploy e CI ajustados (D-01, D-04) | RF-21 | - | `[X]` |
| T002 | Id e namespace do módulo (D-02), o item Sobre e o `SECURITY.md` (D-03) | RF-21 | T001 | `[X]` |
| T003 | Contratos da seção 2 do roadmap: esquema, filtro do PHP, `http-agente.md` e amostra. Regras em `domain.md`: RD-34 tipo do equipamento, RD-35 tecnologia da ligação, RD-36 tipo definido por uma pessoa; RD-14, RD-24, RD-26 e RD-31 a RD-33 atualizadas | todos | T002 | `[X]` |
| T004 | Costuras entre as frentes: `agente/tipos.py` com as listas e `definicoes()`, já chamada no fim de `estruturar`; as tabelas `definicao` e a da hora da queda; `assets/js/viva/tipos.js` com `tipoDa`, `filtrosDa` e os nomes; a assinatura de `pintarEquipamento`; a retirada da abertura do host; e o diálogo do agente com lugar para os grupos | todos | T003 | `[X]` |
| **Etapa 2** | **Quatro frentes em paralelo** | | T004 | |
| T010 | Dados: tipo e fabricante (D-05, D-06) | RF-01, RF-02 | | `[X]` |
| T011 | Dados: só prova medida diz que está de pé (D-15) e a hora da queda (D-14) | RF-07 | | `[X]` |
| T012 | Dados: cabo pela porta que cita o vizinho OSPF (D-07), medido contra o NMS | RF-13 | T011 | `[X]` |
| T013 | Dados: interface da vizinhança, VPN por tecnologia, LAN-to-LAN, túnel pela descrição, DWDM, BGP, não identificada e sessão sem dono (D-08 a D-13) | RF-12, RF-14 a RF-16 | T012 | `[X]` |
| T020 | Tela: desenhar primeiro o que o protótipo não provou (filtro, "Todas" nas cores finais e nos dois temas, vista de longe), medir na demonstração e mandar as imagens ao mantenedor | RF-03, RF-05, RF-09 | | `[ ]` |
| T021 | Tela: ícones, nó com três linhas, curvas e nome da porta nas pontas (D-16, D-17, D-20, D-23), curto por `curtos()`, de `portas.js` | RF-01, RF-02, RF-04, RF-09 | T020 | `[ ]` |
| T022 | Tela: traços, filtros, legenda, sinais por cima do tipo e L2VPN fora de "Todas" (D-18, D-19); no dossiê, a tecnologia, a origem dela e o botão Ajustar | RF-03, RF-05, RF-06, RF-10, RF-12, RF-15, RF-16 | T020 | `[ ]` |
| T023 | Tela: painel do equipamento, também dentro da Conversa, e interrupções em uma linha (D-21, D-22) | RF-07, RF-08, RF-15 | T021 | `[ ]` |
| T024 | Tela: mesa, dossiê, escada e diálogos no estilo do mapa novo. A Conversa é da T054 | RF-11 | T021, T022 | `[ ]` |
| T030 | Operador: grupos na configuração, com o aviso de que a pessoa também precisa do módulo no papel; `corrige`; ensaio, correções e avisos pela visão de quem pediu; MCP com os hosts da pessoa (D-24 a D-27) | RF-17, RF-18 | | `[X]` |
| T031 | Operador: `definir_tipo` no agente, no portão, no MCP e no painel (D-28, D-29) | RF-19 | T030 | `[X]` |
| T032 | Operador: acessos de todos para o Super Admin, e aviso de endereço sem TLS (D-31) | RF-20, RF-22 | T030 | `[X]` |
| T040 | Instalação: guia em português no lugar do herdado, com nginx, Apache, papéis, cópia e volta atrás (D-30, D-32, D-33) | RF-22, RF-23 | | `[X]` |
| T041 | Instalação: escrever o roteiro contra os contratos: papel com o módulo negado, grupo, ajuste de tipo, quatro ferramentas, e o caminho HTTPS (405 no GET, 403 de fora, 404 nas outras rotas) | RF-17 a RF-23 | | `[X]` |
| **Etapa 3** | **Junção e prova** | | etapa 2 | |
| T050 | Juntar as quatro frentes, refazer o pacote e passar todos os portões | todos | | `[ ]` |
| T054 | A Conversa no estilo do mapa novo: letra, ícone e traço no Assunto, em `conversa.js` e no bloco `.tv-conversa`. Só depois da junção, porque os dois arquivos são do Operador na etapa 2 | RF-11 | T050 | `[ ]` |
| T051 | Revisão independente em paralelo: vazamento ao operador, regras contra a rede real, tela e acessibilidade, simplicidade. Cada achado passa por um cético antes do conserto | todos | T054 | `[ ]` |
| T052 | Demonstração: sobreposição, desempenho, tipos contra o NMS, ordem das interrupções com alertas fictícios, Chrome e Firefox, dois temas | RF-03 a RF-16 | T051 | `[ ]` |
| T053 | Zabbix 7.0 e 8.0 criados do zero: roteiros completos; Claude Code e OpenCode pelo HTTPS, com certificado de CA interna; e o guia seguido por um subagente que não o escreveu | RF-17 a RF-23 | T051 | `[ ]` |
| **Etapa 4** | **Com o mantenedor** | | etapa 3 | |
| T060 | Ele vê na demonstração e aprova ou pede ajuste | Q9 | | `[ ]` |
| T061 | Com o ok dele: enviar, juntar na `main` e publicar a versão | Q9 | T060 | `[ ]` |
| T062 | A instalação pelo guia, por outra equipe | Q10 | T061 | `[ ]` |
| T063 | Com o ok dele: liberar o módulo no papel de quem vai usar e escolher os grupos | Q10 | T062 | `[ ]` |
| **Etapa 5** | **Coleta (RF-24), com autorização a cada vínculo** | RF-24 | T061 | `[ ]` |

## Notas de execução

- **T001.** Saíram 357 arquivos, e o ZIP caiu de 1,9 MB para 448 KB. O `CHANGELOG.md` fica no repositório como histórico do original, fora do ZIP, e o `CONTRIBUTING.md` foi reescrito para os portões que sobraram. As descrições dos templates `nt_bgp`, `nt_ospf` e `nt_vlan` falavam das telas removidas e passaram a dizer o que o agente lê neles. O CI roda os testes PHP no 8.2 e no 8.5, que é o das imagens do Zabbix. No 8.5, `TopologiaVivaPortoesTest` falhava porque o teste imprimia antes da action responder.
- **T002.** O id, a pasta, o ZIP e o namespace trocaram de uma vez, com um teste que confere se os quatro andam juntos. O gerenciador de módulos do 7.0 e do 8.0 carrega este módulo ao lado do original (v5.6.50) sem conflito. Ao lado de uma cópia deste fork anterior à 013, na pasta `network_topology`, os dois se desligam, porque têm as mesmas rotas: apague a pasta antiga. O Sobre está em `assets/js/viva/sobre.js`: quem refizer a tela o leva junto. O ambiente de teste que já existe monta a pasta antiga e guarda nela o endereço do agente: crie-o de novo. Falta o dono do repositório ligar o aviso privado de falha no GitHub.
- **T003.** Três coisas o plano não previa e os contratos pediram. `definido`, no nó e na ligação: sem ele o dossiê não tinha como dizer que o tipo veio de uma pessoa (RF-12). `donos`, em cada item de `sessoes`, só do agente para o módulo: o agente manda **todas** as sessões OSPF do host, e o filtro tira as que a pessoa já vê como ligação. Se ele mandasse só as sem dono, a falta de uma diria que o IP é de um host oculto (RD-26). E o `POST` da configuração com `grupos`. A amostra nova é um par: `zabbix-tipos.json`, a entrada, e `topologia-tipos.json`, a resposta esperada, com `_leia` dizendo o que é esperado e o que é só exemplo.
- **T004.** O host não se abre mais no mapa: saiu também o lugar que o leiaute reservava para as portas, e as fichas ficam mais perto umas das outras. O mapa ainda não usa as cores e os traços de `tipos.js`, nem deixa o resto em cinza: é da T022. Uma L2VPN que é a única ligação de um equipamento ainda some de "Todas" (RF-06): também da T022.
- **Revisão da base.** Dois revisores independentes, onze achados, todos reais. O filtro passou a tirar a porta que só levava a um host oculto e a tratar `segmentos`; o painel do equipamento dentro da Conversa segue a leitura também na visão agrupada; o funil devolve as definições que valem; o item `definir` e a marca de host têm lugar no desenho. O resto foi decidido nos documentos (RD-14, RD-26 e RD-35, e as decisões D-04, D-08, D-10, D-12 e D-15). `curtos()` ficou sem chamador, e fica: é a regra dos nomes iguais no mesmo equipamento (003, RF-16), que a T021 usa nas pontas da linha.
- **T010.** O tipo está em `agente/papel.py`, e a IA lê o que o nó do mapa traz, com o que uma pessoa definiu. `coleta.templates()` diz quais templates falam do host, e serve ao tipo e ao fabricante. Uma regra a mais do que o plano: template de roteador e de switch no mesmo host não dão tipo (RD-34). A medida contra a rede mostrou switch de núcleo com o template de BGP de roteador.
- **T011.** `desde` vai só no host e na ligação em `queda`. A regra está em `estado.com_desde`, e o que se guarda é se cada um foi visto caído ou de pé, e quando: medida cega não apaga a hora, e quem some da leitura é esquecido (RD-24). A ligação que o agente já encontra caída fica sem hora, porque o alerta é do host. Prova medida lembrada (RD-20) ainda sustenta a ligação com a sessão fora: a D-15 não separa a de hoje da lembrada.
- **T012.** A regra está em `provas.cabo_da_sessao`, e roda depois da memória, para a queda não mudar o id. A medida pediu duas coisas a mais do que a D-07: o alvo que só está no meio do nome serve, e o texto que cita um pedaço do próprio lugar não serve (RD-35). Nenhum erro achado contra o NMS, nenhum conflito novo, e nenhum par ganhou ligação a mais.
- **T013.** A resposta à entrada da amostra é igual a `topologia-tipos.json`, campo a campo, e `test_contrato.py` confere. Cinco escolhas que o plano não dizia: a sessão de um par com vários cabos vai em todos, sem somar confiança (RD-15); entre os hosts com o mesmo tipo de túnel, vale o único que tem mais da metade das palavras do texto (RD-35); a porta de gerência do equipamento DWDM não marca a ligação; o `Tunnel<n>` do Huawei não é VPN; e o IP deste lado sai das interfaces OSPF quando não há tabela de IPs. LAN-to-LAN, VPN pela sessão e DWDM estão provadas só por teste: na rede medida não há caso. As duas primeiras pedem a tabela de IPs, da etapa 5.
- **Revisão da T012 e da T013.** Quatro achados, todos reais. A sessão cujo vizinho saiu da tabela OSPF vai em `sessoes`, em `queda`, sem virar prova (RD-14). A frase "o vizinho cita este host na mesma VLAN" é dita sempre que a citação existe, também para o alvo que só está no meio do nome (RD-26). O IP deste lado só sai do mesmo /30 ou /31. O túnel pede mais da metade das palavras. Falta o filtro do PHP, da etapa 1: ele ainda tira a sessão fora do ar com um dono à vista, mesmo quando nenhuma ligação a cita.
- **T030.** O ensaio, a lista de correções, o desfazer, as recusas e os avisos passam pela vista de quem pediu, em `agente/conversa.py`: `_da_vista` diz se uma correção existe para a pessoa, e `_enxerga`, se ela vê todos os nós e a visão principal de cada um. Quem somar um tipo de escrita ao diário (T031) passa por elas. As varreduras estão em `agente/tests/test_operador.py`: um host oculto por vez, duas pessoas ao mesmo tempo e visões do mesmo equipamento. Quatro coisas o plano não previa, todas de vazamento: o vocabulário que vai para a IA passa a ser só o dos hosts que a pessoa enxerga; quem perde um host recomeça a conversa e o rascunho; o turno da IA do painel usa a vista de agora, e não a da pergunta; e o desfazer não conta mais que uma correção oculta decidiu de novo depois. O aviso da D-10 sai na consulta seguinte de cada um, e não mais na hora do Confirmar do outro, para ser feito com a vista dela. O convidado não corrige nem com papel de Super Admin. Da revisão: enxergar as pontas não basta. A ligação que só a proposta da IA de um host oculto prova não existe para a pessoa, e a decisão sobre ela, também a do tipo (T031), aparecia na lista e se desfazia. O diário passou a guardar quem forneceu as provas (`de`), e `_da_vista` aplica a mesma regra da `mesa.Visao` (`le_prova`). A tela dos grupos, com o aviso do módulo no papel, já estava pronta da T004.
- **T031.** Definir um tipo não passa pelo ensaio do funil: a etiqueta entra depois dele, só no alvo. Desfazer passa, porque é o funil que diz que tipo volta. Cinco coisas o plano não dizia. `desfazer` aceita `host`: sem isso, o agente da pessoa só tirava o tipo de um host esvaziando o rascunho inteiro. O estado diz, no `assunto`, o tipo de hoje e os que ele pode ter, e a lista do painel sai daí: a regra da L2VPN fica só em `agente/tipos.py` (`servem`). A ligação trocada leva o tipo, e o item diz isso. Definir de novo escreve com o id de hoje, e a definição antiga volta se a nova for desfeita. E a frase do diário não diz o tipo de antes, que cada um lê como enxerga (RD-35). No painel são dois cliques, a lista e o botão, com o host ou a ligação como assunto.
- **T032.** O portão do PHP e o agente conferem, cada um, que só o Super Admin lista e encerra o acesso de outro. A tabela `acesso_mcp` ganhou a coluna `nome`, posta também no banco que já existe: sem ela, depois de um reinício a lista só diria o número da pessoa. Quem conectou antes da 013 aparece pelo número até consultar a página ou gerar outro acesso. O aviso de endereço sem TLS não aparece para `localhost`, `127.0.0.1` e `[::1]`, que são os do túnel SSH.
- **T040.** O guia é `docs/INSTALACAO.md`, e o fim dele diz o que foi provado e o que não. A versão da imagem é a variável `AGENTE_VERSAO`, no `.env`: sem ela, o `docker compose` para e diz por quê. Atualizar e voltar atrás é trocar esse valor. Quem já tem um `.env` precisa somá-la. O `CONVERSA.md` e o `agente/README.md` já falam das quatro ações e dos grupos, pelos contratos: a junção confere com o que o Operador entregou.
- **T041.** O roteiro é o `conferir_zabbix.py`, com quatro usuários: Super Admin, operador em um grupo que corrige, restrito fora do grupo e negado no papel. O compose de teste ganhou o HTTPS, na 8445 e na 8448, com uma CA própria e o bloco nginx tirado do `docs/INSTALACAO.md`: o roteiro prova o que o guia manda colar. O `preparar_zabbix.py` segue a ordem do guia, e quem marca o grupo é o próprio roteiro, pela página. Ambiente de teste que já existe precisa ser criado de novo. Na T053 ele roda inteiro: `definir_tipo` e `acessos_de_outros` foram escritos pelo contrato, antes do código.

### Costuras: o que cada frente chama

Amostra das quatro frentes: em Python, `entrada()`, `RESPOSTA` e `TIPOS["definicoes"]`, de `agente/tests/test_contrato.py`; em JS, `respostaTipos()`, de `tools/testes/amostra.mjs`, já como a página a recebe; em PHP, o arquivo `agente/tests/fixtures/topologia-tipos.json`.

| Frente | O quê | Arquivo | Assinatura e regra |
|---|---|---|---|
| Dados | chaves de tipo | `agente/tipos.py` | `PAPEIS` e `TECNOLOGIAS`, `{chave: nome}`. O funil escreve `papel`, `fabricante` e `sessoes` no nó (`correlacao._nos`) e `tecnologia` na ligação (`correlacao._ligar`); não escreve `definido` |
| Dados | por cima de tudo | `agente/tipos.py` | `etiquetar(nos, ligacoes, decisoes)`, já chamada no fim de `estruturar`. A inferência vem antes dela, e não a chama |
| Dados | `sessoes` | `correlacao._nos` | `[{"ip", "interface"?, "estado", "donos": [[hostid, …], …]}]`, **todas** as sessões OSPF com leitura, uma lista de visões por equipamento dono; sem sessão, sem campo |
| Dados | segmento em comum | `correlacao._ligar` | a ligação que só não é `nao_identificada` porque o par tem segmento em comum sai sem `tecnologia` e com `segmentos: [id do segmento, …]`; nas outras, sem o campo. O filtro do PHP e a `mesa.Visao` já o tratam |
| Dados | texto de prova | `agente/provas.py` | só fala das duas pontas, e é o mesmo com ou sem outro candidato (RD-26) |
| Dados | hora da queda (T011) | `agente/estado.py` | `com_desde(resultado, leitura, antes) -> (resultado, guardar)`. Hoje devolve o que recebeu: escrever a regra só ali. `antes` e `guardar`: `{id: (estado, desde ou None)}`. O `servidor.Ciclo` já a chama a cada ciclo e guarda no banco só quando muda. O `lastchange` já está na amostra; falta pedi-lo em `zabbix._problemas_e_proxies` |
| Operador | gravar e desfazer um tipo | `agente/banco.py` | `corrigir(con, "decisao", texto, [definicao], toca, autor, nome, agora)`, com a linha nas colunas de `decisao`: `id` = `tipos.PREFIXO` + id do host ou da ligação, o tipo em `veredito`, `fontes` `[]`; no host, `a` = `b` = o nó e `camada` vazia. O prefixo escolhe a tabela. `desfazer`, `decisao` e `ao_desfazer` servem como estão |
| Operador | ler os tipos | `agente/banco.py`, `agente/tipos.py` | `decisoes(con)` traz as duas tabelas, e o ensaio já as passa a `estruturar`. As que valem estão em `Resultado.definicoes` (e em `Estrutura`, no ensaio): `{id do nó ou da ligação: a linha do banco}`, com os ids do mapa de hoje, também para a ligação que trocou de id e para o equipamento que trocou de visão principal (RD-02). O `id` da linha é o guardado. Não chame `tipos.definicoes` com as linhas cruas do banco: ela só recebe as já traduzidas para a principal |
| Operador | nomes no painel | `assets/js/viva/tipos.js` | `PAPEIS`, `TECNOLOGIAS` (`Map` chave → nome), `nomeDa(ligacao)`, `equipamentoDe(no)`. No agente, `tipos.PAPEIS[chave]` |
| Operador | painel do host no Assunto | `assets/js/viva/conversa.js` | já chama `pintarEquipamento(assunto.host, onde)` a cada assunto e a cada leitura; o `onde` é `.tv-conversa .tv-equipamento` |
| Operador | o tipo no desenho | `assets/js/viva/conversa.js`, `camada()` | já marca com `tv-define` o `alvo` do item `definir`, ligação ou host, e com `tv-marca` e `data('marca')` o host de uma marca `{"host", "nome"}`. O Operador só manda os dois do agente, com `alvo` na lista de campos do rascunho |
| Tela | o tipo no desenho | `assets/js/viva/estilo.js` | falta o estilo de `edge.tv-define`, `node.tv-define` e `node.tv-marca`: a faixa do rascunho e a de edição (D-19), que nunca ficam cinza no filtro. O nome de quem edita um nó está em `data('marca')` |
| Operador | grupos na configuração | `actions/TopologiaVivaConfig.php` | a tela está pronta: o `GET` manda `grupos: [{"id", "nome", "marcado"}]`, e o diálogo aparece; o `POST` recebe `grupos` com os ids separados por vírgula (vazio é nenhum; ausente, não mexe) |
| Operador | o que a pessoa enxerga | `agente/mesa.py`, `Visao` | se a conversa ou o MCP falar de `sessoes` ou de `desde`, vale a regra do filtro do PHP (RD-24, RD-26): `FiltroPermissao::sessoes` |
| Operador, Tela | cartão da mesa | `agente/mesa.py`, `_cartao` | já manda `tecnologia`; falta `assets/js/mesa/` desenhá-la |
| Tela | tipo, traço, filtro e nome | `assets/js/viva/tipos.js` | `tipoDa(ligacao)` → chave de `TIPOS` (`{nome, claro, escuro, traco}`); `filtrosDa(ligacao)` → chaves de `FILTROS`; `RESTO`. Cada aresta já tem um dado por filtro (`e.data('vpn')`), que `mostrar(cy, filtro)` lê. Ninguém mais mexe em `TIPOS`: se a T020 reprovar uma cor ou um traço, a Tela troca o valor ali |
| Tela | painel do equipamento | `assets/js/viva/equipamento.js` | `montarEquipamento({ criar, topo })` → `pintarEquipamento(no, onde)`: `no` é o id (`host:101`), `onde` o elemento, que ela esvazia; devolve se o host está no mapa aberto. Primeira versão, a ser refeita ali dentro (T023) sem mudar a assinatura. Título e botões são de quem chama |
| Tela | botão Ajustar | `assets/js/viva/conversa.js` | `conversa.abrir()` abre o painel com a ligação, ou o host, que está no dossiê como assunto; `conversa.podeCorrigir()` diz se a pessoa corrige |
| Tela | zoom | `assets/js/viva/grafo.js` | `detalhar(cy)`: só o tamanho de longe e os nomes que cabem |
| Instalação | contratos do roteiro | `_reversa_sdd/contratos/http-agente.md` | as seções marcadas (013): `usuario.corrige`, `definir_tipo`, `acessos_de_outros`, `dono` e `grupos` |
