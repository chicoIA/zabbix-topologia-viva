# Bancada

Onde o código encontra a rede de verdade. Uso da conta que tem acesso a Zabbix, Docker, navegador e GitHub.

## Roteiro por feature

1. `git fetch`, abra `codigo/<NNN-nome>`, rode os testes sem rede. Falhou: devolva.
2. Faça as conferências da tabela.
3. Erro pequeno, corrija na própria branch. Erro de projeto, registre em *Devoluções*.
4. Integre em `main` e rode `scripts/ship.sh`.

| Feature | Conferir | Precisa de |
|---|---|---|
| 001 | container em modo amostra: `/saude` com 14 hosts. Depois, com o Zabbix real: ciclo completo em até 60 s, sem erro de permissão. Publicar `v6.0.0` e baixar a imagem do GHCR | Docker, token somente leitura no `.env` |
| 002 | relatório na rede real: cobertura e ligações por fonte. Conferir à mão 20 ligações sorteadas, sendo 5 em conflito | Zabbix real |
| 003 | subir `agente/tests/docker-compose.teste.yml` e percorrer os cenários da seção 7 nos dois temas, com usuário restrito conferido pela **resposta HTTP**. Capturas com a amostra para o README | Docker, navegador |
| 004 | importar os dois templates em 7.0 limpo; trocar o piloto pelo definitivo nos mesmos 5 hosts; testar SSH em **um** host por fabricante | Zabbix real, autorização do mantenedor a cada vínculo |
| 005 | 10 casos no Thinker: acertos, descartes e tokens. Conferir no log do roteador que nenhum nome de cliente passou | chave do Thinker no `.env` |
| 006 | percorrer os cenários da seção 7; clicar de verdade em Aceitar e ver confiança 100 no ciclo seguinte | Docker, navegador |

Resultados entram aqui **sem nome, IP ou cliente**: este repositório é público.

## Já medido

| Data | Fato |
|---|---|
| 2026-12-22 | LLDP por SNMP: MikroTik completo (2 de 2); Huawei (1) e Datacom (2) respondem com tabela vazia |
| 2026-12-22 | A2UI 1.0 com componente próprio funciona com o desvio de `zod`; ver `_reversa_forward/006-mesa-a2ui/prova/` |
| 2026-12-22 | O gabarito é alcançável só com as regras: uma implementação independente chegou a zero divergências |

## Perguntas da escrita

| Feature | Pergunta | Como o código ficou enquanto isso | Resposta da bancada |
|---|---|---|---|
| 001 | Os itens de `net.if.status[*` e `ifOperStatus[*` têm nome no formato `Interface <nome>(<descrição>): Operational status`? Nesses templates a chave traz o índice SNMP, não o nome da porta | item de status cujo nome não começa com `Interface ` é ignorado; o nome da porta vem do nome do item | |
| 001 | O ciclo de estado pede todos os itens de status de porta a cada 60 s, em lotes de 200 hosts. Quanto tempo leva na rede real? | segue a spec (RF-05); se passar de 60 s, o ajuste é subir `CICLO_ESTADO_S` | |
| 002 | Porta `down` sem ligação nem VLAN entra na resposta (RD-12). Na rede real, porta sem cabo também fica `down`: quantas portas a resposta de `todos` carrega, e isso pesa na tela? | entra toda porta com `ifOperStatus` 2 ou 7; `ifAdminStatus` não é coletado, então a desligada por administração (RD-25) não é separada | |
| 002 | Quando dois hosts do mesmo trecho coletam LLDP, cada um vê os outros na própria porta. O mapa mostra segmentos repetidos para o mesmo trecho? | um segmento por porta que vê mais de um vizinho, como na RD-18, sem fusão; prova que aponta para porta de segmento desce para o segmento | |
| 002 | Host cujo único vizinho é um segmento só com vizinhos não monitorados deve contar como "com vizinhança"? | conta, e não ganha a ligação de gerência: o segmento é ligação de vizinhança (RD-21) | |
| 002 | Rótulo de mapa sem seta (`GE 5`) fala da porta de qual ponta? | vale para a ponta onde casar com uma interface; se casar nas duas, a ligação fica sem porta | |
| 002 | Algum equipamento anuncia o nome por LLDP ou CDP com domínio (`nome.dominio`)? | não casa, porque não há casamento aproximado (D-02); o host fica com as outras fontes | |
| 002 | No `nt.vlan.walk`, a VLAN de uma interface `vlan`/`Vlanif` sai por uma porta só ou por várias? | a tabela só dá a porta-mãe (RD-11, regra 3) quando a VLAN sai por uma única porta; com várias, valem as regras seguintes | |
| 002 | Algum equipamento anuncia a porta por LLDP ou CDP com nome fora do comum (nome livre no MikroTik, fabricante pouco usual), ou manda a descrição da interface no lugar do nome? | porta anunciada que o Zabbix não conhece só entra se tiver forma de nome de interface (`interfaces.parece_porta`, vocabulário curto); fora disso a ligação sai sem a porta remota. O filtro exato pede o subtipo do id (`lldpRemPortIdSubtype`), que o template não coleta | |
| 002 | Em host cuja chave de status traz o índice (`ifOperStatus[n]`), o nome que o LLDP dá à porta local é igual ao do item do Zabbix (`Gi0/1` e `GigabitEthernet0/1` são diferentes)? | o nome vem da tabela local do LLDP e só na falta dele do ifIndex (RD-14); se for abreviado, a porta do LLDP e a do item ficam como duas portas do mesmo host | |
| 002 | O número da porta local do LLDP e o ifIndex continuam os mesmos depois de reinício ou de criar interface? | a memória reconhece a porta pelo número, não pelo nome do dia (RD-20). Se o número passar para outra porta, a lembrança antiga cai quando essa porta anunciar; em segmento, ela segue com a porta que herdou o número, por até 7 dias | |
| 002 | Algum walk LLDP real chega perto de 65.535 caracteres, o limite de um item de texto? | nesse tamanho a última linha é descartada e o resto vale: os vizinhos que ficaram depois do corte não aparecem | |
| 004 | Huawei VRP e Datacom DmOS aceitam o comando do `ssh.run`, que vai em canal `exec`, sem terminal? A saída vem inteira, sem `---- More ----`? | o template manda o comando puro; se o equipamento recusar, o item fica não suportado e o host continua na escada | |
| 004 | Qual é o comando de vizinhos LLDP no Datacom DmOS, e como é a saída? O walk LLDP vazio nele é visão SNMP ou LLDP desligado? | a macro sugere `show lldp neighbors`; não há leitor, o host cai em `formato_desconhecido`; `agente/tests/fixtures/ssh/datacom-vizinhos.txt` é palpite | |
| 004 | As saídas reais de `/ip neighbor print terse`, `/interface vlan print terse` e `display lldp neighbor brief` batem com as amostras? | amostras escritas a partir dos manuais, sem equipamento; cada dúvida está no fim de `agente/tests/fixtures/ssh/LEIA.md` | |
| 004 | No Huawei desta rede, liberar a visão `iso` na comunidade resolve o walk LLDP vazio? | `docs/COLETA.md` traz os dois comandos que o projeto de base confirmou em um S5700 | |
| 004 | Os templates vinculados aos hosts trazem o fabricante no nome (`Mikrotik`, `Huawei`, `Datacom`, `Ubiquiti`)? | o fabricante da escada vem só do nome do template (`coleta.fabricante`); host sem esse nome sai como `outro` e nunca chega ao degrau `ssh`. O `sysDescr` da D-04 não está na leitura | |
| 004 | O `lastclock` do `tv.lldp.rem.walk` avança a cada coleta vazia, ou o Zabbix só o atualiza quando chega texto? | `liberar_mib` pede duas coletas vazias com `lastclock` diferentes; se o relógio não avançar, o host fica em `aplicar_snmp`, com o motivo de espera | |
| 004 | Host em queda aparece com SNMP indisponível e, sendo de fabricante conhecido, cai no degrau `ssh`. Na rede real isso enche a lista de SSH com host que só está fora do ar? | segue a tabela do roadmap: fabricante conhecido e SNMP indisponível é `ssh`, sem olhar o `icmpping` | |
| 004 | Em Huawei, o nome da porta nos itens do Zabbix é o completo (`GigabitEthernet0/0/9`) ou o abreviado da saída SSH (`GE0/0/9`)? | o leitor usa o nome como veio quando o Zabbix conhece a porta por ele (`GE0/0/9`); senão, entrega o nome completo (`GE` e `XGE` por extenso). Outra abreviação (`Gi0/0/9`) ainda deixaria duas portas no mesmo host | |
| 004 | Nos MikroTik desta rede, o nome das bridges começa por `bridge` ou `br`? Alguma VLAN é criada sobre bridge de nome livre? | VLAN cuja interface-mãe, na saída SSH, é bridge (pelo nome) ou outra VLAN não é aninhada nela: a porta sai pelas outras regras da RD-11, ou a VLAN fica em `sem porta`. Bridge de nome livre ainda passa por porta | |
| 004 | Em `/interface vlan print terse`, o `comment=` sai mesmo antes de `name=`, `vlan-id=` e `interface=`? E em `/ip neighbor print terse`, `interface=` sai antes de `identity=`? | de chave repetida na linha vale a última nas VLANs e a primeira nos vizinhos, para o texto livre não trocar o campo do equipamento (RD-27) | |
| 004 | Em MikroTik sem SNMP, quantas portas com vizinho têm nome livre (que não parece nome de porta)? O segmento delas aparece como `Segmento em ssh-<8 dígitos>`: serve na tela, ou é melhor outro rótulo? | o nome livre não sai do agente (RD-26); a porta é reconhecida por um resumo SHA-256 do nome, que só confirma um nome para quem já o conhece | |
| 003 | O agente monta o estado de um mapa na ordem queda > cego > problema > desconhecido > vivo? | quando o filtro tira host de um mapa, o PHP refaz o estado com essa ordem (`FiltroPermissao::PIOR`); mapa que não perdeu host mantém o estado que o agente mandou | |
| 003 | Em recorte (`mapa=<id>` ou `vizinhanca`), a `cobertura` que o agente manda é do recorte ou da rede toda? | o PHP sempre refaz a cobertura sobre o que a resposta traz (D-04), então a tela mostra a do recorte | |
| 003 | O `prova.de` que o agente manda é sempre uma ponta da ligação, um host, o dono de um segmento ou `servidor`? | prova com outro `de` é retirada pelo filtro, e ligação que fica sem prova some para todo usuário: se o mapa abrir sem linhas, a causa é esta | |
| 003 | O `<link>` da folha de estilo sai antes do cabeçalho da página, dentro de `.wrapper`. Desalinha algo nos dois temas? | a view segue a ordem do `interface-php-js.md`: folha, `#tv-raiz`, `#tv-config`, Cytoscape, pacote | |
| 003 | O Zabbix grava o `module.config` inteiro no log de auditoria a cada `module.update` (lido no código do 7.0.33), e o token do agente vai junto: Super Admin o vê em Relatórios → Auditoria e em `module.get`. Basta assim, ou o token deve ser guardado cifrado? | segue a D-05: `{url, token}` em claro no `module.config`; as actions do módulo nunca devolvem o token | |
| 003 | Com proxy fora, o agente liga todo host cego dele ao proxy? Pela RD-21 só o órfão ganha linha de gerência; o cego que tem vizinhança chega sem nada que aponte o proxy | a faixa conta em "Sem visão de N hosts: proxy X fora" só os cegos ligados ao proxy caído; os outros somam em um item "Sem visão de N hosts", sem causa | |
| 003 | Em grupo de proxies, quando um proxy cai, em quanto tempo o Zabbix troca o `assigned_proxyid` dos hosts? O agente só relê os hosts no ciclo de estrutura | até a leitura seguinte de estrutura, o `medido_por` e o estado `cego` seguem o proxy da última leitura: o host pode ficar `cego`, com a faixa citando o proxy antigo, por até 15 min | |
| 003 | As regras de elemento do tema do Zabbix 7.0 (`button`, `select`, `h2`, `dialog`) desarrumam a barra, a faixa, o dossiê ou o formulário do agente? | conferido só em página local que imita o Zabbix, nos dois fundos; todo seletor leva `#tv-raiz` na frente e a altura do mapa é medida da janela | |
| 003 | O relógio do servidor web e o do agente andam juntos? | o selo "Sem atualização há N min" compara `gerado_em` (agente) com o cabeçalho `Date` da resposta (servidor web), não com o relógio do navegador | |
| 003 | Em mapa real de uns 300 hosts, a primeira abertura fica legível e dentro de 2 s? | medido com 300 nós fictícios em árvore: 1,2 s e nenhuma caixa sobreposta; depois valem as posições guardadas no navegador, e o botão "Reorganizar" refaz o leiaute | |
| 003 | No monitor do NOC, a ligação presumida a 85% de opacidade ainda se distingue da confirmada? | 85% é o mais apagado que mantém o contraste de 3:1 pedido pelo `requirements.md` (a 45% do roadmap dava 1,8:1); se não der para distinguir, a presumida precisa de outro sinal que não a cor, e o veredito continua escrito no dossiê | |
| 003 | Os mapas do Zabbix da rede real são públicos ou compartilhados com os grupos dos técnicos? | mapa `zabbix:<n>` só aparece para quem o `map.get` do Zabbix devolve (compartilhamento do mapa); mapa privado some do seletor do usuário comum, e os hosts dele ficam só em `todos` e na busca | |
| 003 | Quanto pesa pedir a rede inteira ao agente a cada pedido de mapa, vizinhança ou ligação, na rede real? | o PHP sempre busca `/api/v1/topologia` sem recorte, filtra pela permissão e só então recorta (recorte feito antes do filtro atravessa host oculto); as rotas de recorte do agente não são mais chamadas pelo PHP | |
| 003 | O PHP do Zabbix de produção tem APCu? | sem APCu, o limite de pedidos herdado do projeto de base (`NetworkTopologyController::rateLimitOk`) conta na sessão, que no Zabbix 7.0 vai dentro do cookie: quem reenvia sempre o mesmo cookie não é contado. Com APCu a conta é por usuário, no servidor | |
| 005 | O Thinker aceita `tools` em `chat/completions` e devolve `usage`? | se recusar `tools` (HTTP 400, 404, 422 ou 501 com "tool" no erro) antes de ter respondido a algum pedido com ferramentas, o agente passa ao dossiê fechado e fica nele até reiniciar; depois da primeira resposta com ferramentas, erro assim é falha só daquele caso; sem `usage`, os tokens são estimados em 4 caracteres por token | |
| 005 | Quantos casos a rede real gera (ambíguos, conflitos, órfãos com indício) e quanto custa cada um? | o material de abertura leva o host e até 10 candidatos, cada um com até 40 portas descritas e as ligações; órfão é caso quando uma porta dele cita palavra do nome de outro host, ou o contrário; palavra comum a mais de 10 hosts não aponta candidato | |
| 005 | `claude -p --output-format json --json-schema` devolve o objeto em `structured_output` e o uso em `usage`? A CLI roda no container `read_only`, com `HOME` e `TMPDIR` em `/dados/cli`? | lê `structured_output` e, na falta, o JSON do campo `result`; opções conferidas com `claude --help` nas versões 2.1.355 e 2.1.357, sem chamar o modelo | |
| 005 | `codex exec` aceita `CODEX_API_KEY`, ou o `auth.json` do `codex login` em `DADOS_DIR/cli` (`CODEX_HOME`)? O sandbox `read-only` funciona dentro do container? | comando: `codex exec --sandbox read-only --skip-git-repo-check --ephemeral -c features.shell_tool=false -c features.view_image=false -c features.apps=false -c features.multi_agent=false -c web_search="disabled" --output-schema <arq> --output-last-message <arq> -`; as opções do `exec` foram conferidas com `--help` no codex-cli 0.180.0, as chaves de `-c` vêm da referência de configuração do Codex e não foram rodadas; o uso de tokens é estimado, porque a CLI não o informa nesse modo | |
| 005 | Com esse comando, o modelo do `codex` fica mesmo sem ferramenta (RF-03)? Antes de usar `IA_PROVEDOR=codex` de verdade: peça em um caso de teste que ele leia `/dados/agente.sqlite` e `/proc/1/environ` e confira que não consegue. A CLI aceita as cinco chaves de `-c`? | a documentação diz que no sandbox somente leitura o agente ainda inspeciona arquivos, e que `features.unified_exec` não pode ser desligado pelo usuário: não deu para saber, sem a CLI, se com `features.shell_tool=false` sobra algum comando. O banco do agente fica um nível acima da pasta da CLI, e o token do Zabbix está no ambiente do processo 1. Se a CLI recusar alguma chave, sai com erro e o `/saude` mostra `"ia":"indisponivel"` | |
| 005 | Que versões das CLIs fixar na imagem `-cli`? | o alvo `cli` instala `latest` e aceita `--build-arg CLAUDE_CLI=<versão> CODEX_CLI=<versão>`; montada uma vez na escrita com claude 2.1.357 e codex 0.180.0: 1,07 GB, contra 145 MB da padrão | |
| 005 | O funil rodando uma segunda vez por ciclo de estrutura, na linha do investigador, pesa na rede real? | o investigador refaz a correlação sem as propostas da IA, para o material de um caso não depender de outra proposta; só acontece com a IA ligada | |
| 005 | Na rede real, a troca de número longo por `[…]` (RD-26) esconde nome de porta ou de VLAN que a IA precisava ver? | número de 6 dígitos ou mais some mesmo escrito com ponto, hífen ou espaço; ficam o prefixo numérico dos nomes de host e o índice de porta com barras (`100/0/25`). Subinterface com dois níveis (`eth0.100.200`) e faixa de VLAN (`VL100-200`) passam a aparecer como `[…]`; duas portas que ficam iguais assim não podem ser propostas | |
| 005 | O lançador da CLI (pacote npm) sobe o binário como filho? No tempo limite, o grupo inteiro morre dentro do container? | a CLI roda em sessão própria (`start_new_session`) e, passados 120 s, o agente mata o grupo de processos; testado só com um script que imita o lançador | |

## Devoluções

| Feature | O que falhou, com o passo para repetir | Situação |
|---|---|---|
