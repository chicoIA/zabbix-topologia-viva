# Roadmap: Rebuild da Topologia Viva

> Identificador: `013-rebuild`
> Data: `2026-12-25`
> Requirements: `_reversa_forward/013-rebuild/requirements.md`

## 1. Resumo da abordagem

Primeiro, em sequência, o que todos os outros trabalhos pisam: a limpeza do pacote, os contratos e as costuras entre as frentes. Depois, quatro frentes ao mesmo tempo, cada uma na sua branch e no seu diretório: **dados** (o agente diz o tipo do equipamento e a tecnologia da ligação), **tela**, **operador** (grupos, ajuste de tipo e acessos) e **instalação**. Em seguida a junção, a revisão independente, a demonstração e os roteiros no 7.0 e no 8.0. A versão só sai com o ok do mantenedor. A coleta de L2VPN é a etapa seguinte.

As escolhas abaixo foram lidas no código ou provadas em uma cópia antes de entrar aqui, e três críticos independentes leram o plano.

## 2. Contratos novos

Entram antes das frentes, em um commit só, com o esquema, o filtro do PHP e a amostra ajustados.

**Resposta do mapa** (`topologia.schema.json` e `FiltroPermissao::CAMPOS`), todos opcionais; ausente quer dizer "não sei":

| Onde | Campo | Valores |
|---|---|---|
| nó | `papel`, que já existe | ganha `proxy` e `nuvem` |
| nó `host` | `fabricante` | `huawei`, `mikrotik`, `datacom`, `ubiquiti` |
| nó `host` | `sessoes` | vizinhança OSPF cujo vizinho não é host do Zabbix, tem dois donos, ou caiu e não está em ligação nenhuma: `ip`, `interface`, `estado` |
| nó `host` e ligação, em queda | `desde` | quando o agente viu o estado mudar, em segundos. O filtro o tira de qualquer outro nó: no ponto compartilhado, ele contaria a queda de um host oculto |
| ligação | `segmentos` | só do agente para o filtro: os segmentos que o par tem em comum, quando só por eles ela não é `nao_identificada` |
| ligação | `vistos` | só do agente para o filtro: na `lan_to_lan`, os hosts vistos nas portas que a guarda conferiu |
| ligação | `tecnologia` | `cabo`, `dwdm`, `lan_to_lan`, `l2vpn`, `wireguard`, `eoip`, `gre`, `ipip`, `l2tp`, `pptp`, `sstp`, `openvpn`, `ipsec`, `tunel`, `nao_identificada` |
| prova `roteamento` | texto | leva a interface local, quando conhecida, e o IP de cada ponta |

**Conversa** (`http-agente.md`) **e mesa:**

| Campo | Quem escreve | Para quê |
|---|---|---|
| `usuario.corrige` | o portão do PHP | diz se a pessoa corrige; `super` implica `corrige` e segue valendo para configurar, mesa, mapas e acessos de todos |
| ação `definir_tipo` | painel e MCP | `ligacao` ou `host`, e `tipo` |
| `acessos_de_outros`, e `dono` em `fechar_mcp` | agente e página | só para o Super Admin |
| `tecnologia` no cartão da mesa | agente | a ligação aparece igual no mapa e na mesa |

## 3. Decisões técnicas

### Pacote

| ID | Decisão | Por quê | Descartado |
|---|---|---|---|
| D-01 | A remoção é um commit só, antes de tudo. Ficam as seis actions `topologia.viva.*`, `NetworkTopologyController`, `SharedConfig` e `nt-assign-guard.js`. `docs/`, `CHANGELOG`, `CONTRIBUTING` e `SECURITY` saem do ZIP; `LICENSE` e `THIRD-PARTY-LICENSES` ficam nele, com teste | provado em cópia: tudo o que fica passa. Misturada à tela nova, a revisão ficaria ilegível | remover aos poucos |
| D-02 | O id do módulo passa a `topologia_viva`, e o namespace a `TopologiaViva` | sem instalação a migrar, custa uma troca mecânica. Com o id atual, este módulo e o original se desligam um ao outro no mesmo Zabbix. Depois da primeira instalação, a troca perderia a configuração | manter `network_topology`, como mandava a arquitetura |
| D-03 | Um item **Sobre**, à vista de todo usuário, com a autoria original, a data da modificação, a licença e o link do código. `SECURITY.md` passa a falar deste fork | o único aviso estava na tela que sai, e a AGPL pede um na interface | só no README |
| D-04 | Os templates `nt_bgp`, `nt_ospf` e `nt_vlan` ficam no repositório | o agente lê as chaves deles, e nenhum teste acusaria a falta. Os dois `nt_lldp` saíram: o LLDP é dos `tv_vizinhanca_*`. O agente segue lendo `lldpRem*`, `nt.lldp.locports` e `cdpCache*` de quem já tem esses itens de um template de fora | apagar todos os herdados |

### Dados

| ID | Decisão | Por quê | Descartado |
|---|---|---|---|
| D-05 | Tipo do equipamento: definição de uma pessoa, palavra do nome, template, nessa ordem. Sem resposta, sem campo. A função `_papel` do investigador muda para `agente/papel.py`, com mais palavras, e serve à IA e ao mapa | dá tipo à maioria dos hosts. O nome vence porque template de switch aparece em OLT | forma da interface e `deviceType` do código antigo, que erram muito; tag nova, que ninguém pediu |
| D-06 | Fabricante é o `coleta.fabricante()` que já existe, passando a ignorar o template que só mede o host de longe. "Outro" vira campo ausente | esse template cita o fabricante de quem mede, e não o do host. Uma regra só para a escada, a IA e o mapa | modelo do equipamento, que pede coleta nova |
| D-07 | Depois de ler as sessões de todos os hosts, a porta cuja descrição cita **um** dos vizinhos OSPF do host, e nenhum outro, vira prova `descricao` de cabo com ele. Ficam de fora a porta com vizinho medido, a VLAN e o túnel. Um cabo por par: a única porta; se são várias, o único LAG, com a prova de cada membro; se não há, prova sem porta. A decisão de uma pessoa não toma a porta, e a sessão que ela tirou não volta por aqui. O caso resolvido sai de pendentes | os candidatos são poucos, e o nome ambíguo na rede inteira deixa de ser. Medido: um cabo por par, sem conflito novo | ligar pela rede IP |
| D-08 | A interface da vizinhança é a que está na mesma rede IP do vizinho, onde a tabela de IPs é lida. De túnel: VPN, com a tecnologia pelo mesmo `_TUNEL` de `provas.py`. Física ou VLAN, com as duas pontas lendo vizinhos e nenhuma vendo a outra: `lan_to_lan`. Presumido é o tipo: a confiança da ligação continua a da RD-15. "Ler vizinhos" é ter trazido vizinho hoje, ou as portas locais com a tabela vazia (RD-19). Não vale se a porta mostra vizinho ambíguo ou de fora do Zabbix. Os hosts vistos nela vão em `vistos`, para o filtro | é a regra do mantenedor, com uma guarda: fibra direta também usa OSPF em VLAN, e sem a guarda quase todo cabo que falta viraria LAN-to-LAN | inferir pela VLAN só |
| D-09 | A interface vai em campo próprio da prova e no texto dela, nunca em `porta_a` ou `porta_b` | medido: na porta, o par com cabo virava duas ligações e trocava de id | - |
| D-10 | `nao_identificada`: ligação virtual com prova OSPF, em que o resto é só `rede` ou descrição virtual, sem tecnologia, e cujo par não tem cabo nem segmento em comum. Decide-se no fim de `_ligar`; se foi só o segmento que tirou o rótulo, os ids vão em `segmentos`, e o filtro o põe de volta para quem não enxerga nenhum. Se o par já tem cabo, a sessão é prova dele, e não ligação à parte | é o que a pessoa precisa ver para resolver | chamar de VPN |
| D-11 | A sessão BGP leva `transporte: tcp` e aparece no filtro TCP. Nunca é `nao_identificada` nem `lan_to_lan` | BGP entre loopbacks não tem cabo próprio, e isso não é falta no mapa | tratar como OSPF |
| D-12 | Túnel cuja descrição cita um host: os candidatos são só os que têm o mesmo tipo de túnel. O texto da prova não fala dos outros (RD-26) | medido: o nome ambíguo na rede inteira passa a ter dono | casar pelo nome igual do túnel, que errou |
| D-13 | `dwdm` pela palavra na descrição da porta ou por uma pessoa. A camada continua física | transporte de camada 1 não muda quem é vizinho | nó para a rede DWDM |
| D-14 | `desde` é a hora em que o agente viu o estado mudar, guardada no SQLite. Na primeira vez que vê um host já caído, vale o `lastchange` mais recente dos alertas dele, na consulta que já existe. Sem isso, sem campo | o alerta mais grave pode ser antigo, e não o da queda. Só na memória, todo reinício faria tudo parecer recente | histórico de eventos |
| D-15 | Só prova medida (`lldp`, `cdp`, `ssh`, `radio`), ou outra sessão de pé, diz que a ligação está de pé (RD-14) | defeito de hoje: descrição, mapa, tag ou decisão de uma pessoa escondem a queda da sessão OSPF. A D-07 o espalharia. Medido em cópia: a queda volta a aparecer, e os testes passam | consertar só `manual` |

### Tela

| ID | Decisão | Por quê | Descartado |
|---|---|---|---|
| D-16 | Tudo dentro do Cytoscape atual. O nó é o ícone com as linhas de texto; a linha é curva, com cada dobra arredondada só até onde não toca ninguém. O nome sai inteiro. As linhas que dobram no mesmo canto se afastam 8 pixels uma da outra, e as que chegam pela mesma direção encostam no ícone lado a lado | medido na rede inteira: zero linha sobre equipamento, e quadros por segundo como hoje. O arranjo da 011 não muda; o traçado, sim: sem as faixas, uma linha corria em cima da outra. A folga da moldura caiu de 70 para 40 pixels, porque a aba do nome foi para o canto | curva direto nas dobras, camada própria de desenho (cliques no vazio), outra biblioteca |
| D-17 | Ícones em SVG com cores fixas, desenhados por nós, em um arquivo só: uma família azul, com um selo de estado no canto. Vermelho é só de quem parou, e quem não tem tipo é um círculo cinza liso | cor de tema some na impressão | pacote de ícones |
| D-18 | `assets/js/viva/tipos.js`: `tipoDa(ligacao)` decide cor, traço e nome; `filtrosDa(ligacao)`, todos os filtros em que ela entra; `amostra(tipo, tema)`, um pedaço da linha como ela sai no mapa; `larguraDa` e `riscoDo`, a largura e o traço em cada estado, no mapa e fora dele. Servem ao traço, ao filtro, à legenda, ao dossiê, à conversa e à mesa. Fora do mapa a ligação é um desenho só, `desenharLigacao` (`ligacao.js`), com os dois ícones, a linha e o texto dela, no dossiê, no Assunto e no cartão da mesa. O pacote da mesa não o repete: pede-o à página, por `window.TVMapa` | a física que carrega sessão está em Físicas e em Virtuais; a VPN sobre UDP, em VPN e em UDP | uma regra em cada lugar |
| D-19 | Em "Todas", cada tipo na sua cor e no seu traço. Com um filtro, o escolhido engrossa, e o resto vira linha fina cinza no mesmo lugar, e se cala. Queda, conflito, rascunho e edição nunca ficam cinza. Só a L2VPN sai do desenho (RF-06). Filtro sem ligação nenhuma diz isso em cima do mapa | a pessoa não perde o contexto, e nada se move | esconder o resto |
| D-20 | O nome da porta procura um lugar ao longo da curva, só para o que está à vista, a partir do zoom 0,9. Sem lugar, aparece com o ponteiro. O texto do meio da linha também procura, a partir do zoom 0,55; se só houver lugar em cima de outra linha, passa por cima dela | a distância fixa tocava em equipamento, e o ponto do meio tapava nome. Em rede densa, parte dos nomes de porta não acha lugar | sempre à mesma distância; o ícone de corte na ponta, que ficava em cima do equipamento |
| D-21 | Clicar no equipamento abre um painel com estado, portas, VLANs, sessões e ligações, inclusive L2VPN. É uma função só, `pintarEquipamento(no, onde)`: no lugar do dossiê ou, com a Conversa aberta, dentro do Assunto. A ligação da lista leva a ela no mapa. Em um mapa recortado, ela pede a vizinhança do host a cada leitura, pela rota que já existe, e a ligação que não está desenhada abre a vizinhança dele. Ela cita também os outros hosts com o mesmo IP, que em regra são o mesmo equipamento medido de outra origem (RD-02). O host não se abre mais dentro do mapa | a caixa aberta tomava o lugar do ícone. Quem corrige trabalha com a Conversa aberta | manter a caixa pelo zoom |
| D-22 | Interrupções: um botão de uma linha na barra, de tamanho fixo, com a contagem e há quanto tempo foi a última, que em barra de menos de 1.380 pixels fica só na lista; a lista é um balão do próprio navegador (`popover`), por cima do mapa. O clique leva o ponto ao meio do que ela deixa livre, e ela só fecha se sobram menos de 400 pixels. A barra é uma linha só: o que não se usa a toda hora (Reorganizar, Agente, Escada de coleta, Criar mapa e a cobertura) fica no botão Mais, e Saltos só aparece com a vizinhança de um host aberta | Q7. O balão do navegador já traz o Esc, o clique fora e a volta do foco | faixa que empurra o mapa |
| D-23 | De longe, o ícone fica do tamanho dele e só o nome cresce, com perto de 8,5 pixels na tela, em degraus de 15%; a linha também engrossa em degraus. Os desenhos vão ao Cytoscape por um endereço curto (`blob:`): ele soma o texto do estilo letra por letra a cada mudança. O nome não tapa ícone, outro nome nem aba de mapa. Só abaixo do zoom 0,2 o ícone cresce, até 1,9 vez, dentro da pegada dele. Quem parou tem um halo, que também cresce | com tudo crescendo, menos nomes cabiam. No mapa inteiro o ícone teria 3 pixels. | ficha inteira crescendo; letra de 6,5 pixels |

Cores e traços, com os valores que o desenho da T020 aprovou. Um teste confere 3:1 em todo tipo e estado, nos três fundos do Zabbix. O traço é em risco e vão, na largura 2,2, e cresce com a linha:

| Tipo | Claro | Escuro | Traço |
|---|---|---|---|
| Física | `#2a8439` | `#5cc46d` | contínuo, com 1,7 de largura; DWDM em risco duplo, rádio com o sinal que já tem |
| VPN | `#b0268f` | `#e879c9` | traço e ponto (11 4 2 4), com o nome da tecnologia |
| L2VPN | `#6b3fa0` | `#b492e6` | traço e dois pontos (11 4 2 4 2 4) |
| LAN-to-LAN | `#8a5a00` | `#d9a441` | traço longo (20 5) |
| Não identificada | `#5b6670` | `#a9b4be` | traço curto e vão longo (5 9), com o nome por extenso |
| Outra virtual | `#24406e` | `#c3d3ea` | traço curto (5 3) |
| TCP | `#0b7a86` | `#4cc3cf` | tracejado (10 5) |
| UDP | `#2c3fd0` | `#8f9cff` | pontilhado, com a ponta redonda |
| Resto, com filtro | `#848e98` | `#7a848e` | contínuo, com 1 de largura |

Sinais por cima do tipo, que continuam como hoje e valem em qualquer um:

| Sinal | Como aparece |
|---|---|
| Queda | vermelho `#c22d2d` e `#ff7b72`, traço do tipo, com 3,4 de largura e o texto "✂ caiu" no meio da linha |
| Sombra | cinza escuro, no traço do tipo, nunca vermelha |
| Sem visão, desconhecido | traço ralo e o texto; o "?" continua sendo só deles. A DWDM perde o risco duplo, em que o traço não se via |
| Presumida | 0,6 da largura do tipo, e um pouco mais clara. Só mais clara, quase não se notava; menos que 85% de cor passaria do piso de contraste. Na DWDM, o par se estreita: 2,2 em vez de 3,4 |
| Conflito | "≠" no meio da linha; onde ele não está escrito, de longe ou por falta de lugar, um losango âmbar |
| Rascunho, em edição | faixa por baixo da linha ou do equipamento, com o que muda ou o nome de quem edita (na DWDM, cujo risco duplo ocupa esse lugar, por cima e transparente); o traço de baixo não muda, para não se confundir com UDP. A cor dele muda só o bastante para ter 3:1 contra a faixa: a sombra nos temas escuros, e quase nada no claro |

### Operador

| ID | Decisão | Por quê | Descartado |
|---|---|---|---|
| D-24 | O PHP lê os grupos da pessoa pelo núcleo do Zabbix (`getUserGroupsByUserId`), igual no 7.0 e no 8.0, e manda `corrige`. A escolha fica na configuração do módulo. O convidado nunca corrige | não depende de a pessoa ter acesso à API | grupo decidido no agente |
| D-25 | O ensaio do rascunho passa pela visão de quem pediu, no mesmo commit que abre a correção | provado: sem isso, todo item do operador mostrava equipamento que ele não enxerga | só trocar `super` por `corrige` |
| D-26 | A ação pelo MCP roda com o último usuário que o portão mandou, com os hosts dele, e não como Super Admin | sem isso, o agente do operador leria a rede inteira | consultar o Zabbix a cada ação |
| D-27 | A correção com ponta oculta, ou de ligação que só um host oculto prova, não aparece na lista, não se desfaz, não se confirma, não avisa e não prende item de rascunho. Se a visão principal do equipamento está oculta (RD-02), a resposta é a de host que não existe | medido: o aviso de que outra pessoa decidiu antes contava que havia um vizinho naquela porta, e a recusa de porta mostrava as interfaces do host oculto | avisar que há algo oculto |
| D-28 | O tipo definido por uma pessoa é uma etiqueta posta depois do funil, em tabela própria (`definicao`), com rascunho, diário e Desfazer. Não cria, não tira e não muda ligação, estado nem confiança. Segue a ligação pela regra da RD-28 | trocar a vizinhança por um cabo aceito esconderia a queda da sessão OSPF. Medido | guardar como decisão aceita |
| D-29 | Ferramenta nova, `definir_tipo`, e não um argumento de `propor_correcao`. `l2vpn` só se define em ligação virtual, e a frase do rascunho diz que ela deixa de aparecer em "Todas" | em `propor_correcao`, argumento vazio quer dizer tirar a ligação. E o rascunho diz tudo o que muda (RD-32) | reaproveitar |

### Instalação

| ID | Decisão | Por quê | Descartado |
|---|---|---|---|
| D-30 | Só o caminho exato `/topologia-viva/mcp` passa pelo proxy, no servidor HTTPS do Zabbix, com a lista de redes. O destino é um IP. O GET também chega ao agente, que responde 405 | testado no nginx das imagens do Zabbix e no Apache. O cliente MCP espera o 405. Com nome no destino e o agente fora do ar, a tela do Zabbix não subiria | publicar a porta 8090 |
| D-31 | Sem TLS, o painel avisa que o token vai aberto; o agente não recusa | o túnel SSH usa `http://127.0.0.1` | erro na configuração, que derrubaria o mapa |
| D-32 | Quem vê a página é decidido pelo papel de usuário do Zabbix (acesso a módulos). Ordem do guia: registrar o módulo desligado, negá-lo aos papéis, só então ligar | já existe nas duas versões e vale para todas as actions. Papel nasce com módulo novo liberado | opção no módulo |
| D-33 | A imagem do agente tem versão fixa. Volta atrás: o ZIP anterior, a imagem anterior e a cópia do banco | com `:latest` não há para onde voltar | - |

## 4. Decididas no seu lugar

O mantenedor confirma ou veta ao aprovar o plano:

1. **O painel do equipamento substitui a caixa que se abria com o zoom** (D-21).
2. **LAN-to-LAN tem uma guarda a mais** do que a regra que ele ditou (D-08).
3. **L2VPN caída, ou que é a única ligação do equipamento, aparece em "Todas"** (RF-06). Sem isso, a queda ficaria escondida.
4. **A mesa e o Criar mapa continuam só do Super Admin.** Elas supõem a rede inteira, e abrir pede filtrar tudo de novo.
5. **O operador desfaz correção de outra pessoa**, inclusive do Super Admin, se enxerga todas as pontas. O diário diz quem desfez.
6. **Efeito fora da vista:** se a correção do operador muda uma ligação que ele não enxerga, ela vale, e a tela traz a frase fixa "Só aparece aqui o efeito no que você enxerga".
7. **Quem sai do grupo com a página fechada** ainda lê pelo agente dele, por até 1 h, o que via antes. Não escreve nada. Para cortar na hora, o Super Admin encerra o acesso.
8. **Mais quedas vão aparecer** (D-15): sessão OSPF fora do ar em ligação que só tinha prova de texto.
9. **O módulo muda de id** (D-02).
10. **Falha de segurança deste fork** é avisada pelo canal privado do GitHub, que só o dono do repositório liga.
11. **Túnel MPLS não é VPN:** é transporte da L2VPN, e vem com a coleta dela.

## 5. Riscos e mitigações

| Risco | Impacto | Mitigação |
|---|---|---|
| Vazamento de equipamento oculto ao operador | alto | D-24 a D-27 no mesmo commit, com a varredura que esconde um host por vez, com duas pessoas corrigindo e com visões do mesmo equipamento |
| Quatro frentes mexendo no mesmo arquivo | médio | as costuras da T004 e a tabela de donos em `actions.md` |
| Filtro, cores finais, vista de longe e painel ainda não desenhados | médio | a T020 veio antes das outras da tela, e o mantenedor aprovou as imagens em 2026-12-26 |
| O `drawText` do Cytoscape é interno (duas letras no mesmo rótulo) | baixo | a biblioteca é fixa e vai no pacote; `letras.test.mjs` falha se ela mudar |
| Tipo errado no ícone | baixo | quem não tem prova fica neutro, e o operador conserta |
| Firefox, Safari e Windows não medidos no protótipo | médio | conferir ao menos o Firefox antes da aprovação |
| Zabbix atrás de balanceador ou em container: a lista de redes pode ver um IP só, o do intermediário | médio | o guia manda conferir no log antes de liberar; se for sempre o mesmo, o `/mcp` não se publica por ali |
| Papel novo, ou registro do módulo refeito, volta a liberar a página | médio | o guia manda reconferir os papéis nos dois casos |
| Cópia antiga do banco traz de volta acesso já encerrado | baixo | o guia manda conferir a lista depois de restaurar |

## 6. Etapa seguinte: coleta

Fora desta versão, e cada passo na produção com autorização do mantenedor:

1. O template de vizinhança, que traz a tabela de IPs, onde há vizinhança não identificada: acende a D-08.
2. Huawei: L2VPN por SNMP. As MIBs são conferidas antes.
3. Datacom e MikroTik: o que o SNMP não der, por SSH, com usuário só de leitura e sem campo sensível.
4. Cada um provado no simulador, depois em uma caixa por fabricante, e medido contra o NMS.

## 7. Critério de pronto

- [ ] Os 23 requisitos da primeira versão, cada um com teste ou conferência anotada.
- [ ] Zero linha e zero equipamento por cima de equipamento, na demonstração e nas redes sorteadas.
- [ ] Varredura de host oculto sem vazamento, no painel e no MCP, também com duas pessoas e com visões do mesmo equipamento.
- [ ] Tipos de ligação medidos contra o NMS.
- [ ] Revisão independente sem achado aberto.
- [ ] Roteiros no 7.0 e no 8.0, criados do zero, com o id novo do módulo.
- [ ] Guia seguido por quem não o escreveu.
- [ ] O mantenedor viu na demonstração e aprovou.

## 8. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-25 | Versão inicial, revista por três críticos independentes | bancada |
| 2026-12-25 | Revisão da base: D-04, D-08, D-10, D-12 e D-15 completadas, e o campo `segmentos` | bancada |
| 2026-12-25 | Junção de Dados, Operador e Instalação: D-27 e os campos `desde` e `sessoes` | bancada |
| 2026-12-26 | Revisão da junção: D-07 e D-08 completadas, e o campo `vistos` | bancada |
| 2026-12-26 | O que a T023 completou em D-21 e D-22 | bancada |
| 2026-12-26 | O que a T024 e a T054 completaram em D-18 | bancada |
| 2026-12-26 | Revisão da tela: D-18, D-22, D-23 e a tabela de sinais | bancada |
| 2026-12-26 | O que o desenho da T020 corrigiu: D-16, D-17, D-19, D-20, D-23 e a tabela de cores, traços e sinais | bancada |
