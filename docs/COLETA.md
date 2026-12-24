# Escada de coleta

Quando falta vizinhança medida, a Topologia Viva não desiste do host: diz qual é o próximo meio de descobrir o vizinho. Este guia é o passo a passo de cada degrau, por fabricante.

A lista de hosts por degrau aparece na página da Topologia Viva (só para Super Admin) e em `GET /api/v1/coleta` do agente.

## Antes de tudo

- **O sistema só aponta.** Ele nunca escreve no Zabbix nem no equipamento. Quem importa, vincula e configura é você.
- **Zabbix de produção:** importar ou vincular template só com pedido explícito do mantenedor.
- **Um degrau por vez.** Faça o que o degrau pede, espere a coleta seguinte e veja em que degrau o host ficou. O agente relê os itens a cada 15 minutos.
- **Vazio não é "sem vizinho" (RD-19).** Walk LLDP vazio com sucesso significa "não sei". Nenhuma ligação é apagada por isso.
- Nada do que você colher entra neste repositório com nome, IP ou cliente real.

## Os degraus

| Degrau | Quando aparece | O que fazer | Seção |
|---|---|---|---|
| `aplicar_snmp` | o host responde SNMP e não tem item LLDP | vincular `TV Vizinhança por SNMP` | [3](#3-degrau-aplicar_snmp) |
| `liberar_mib` | o item LLDP veio vazio em duas coletas seguidas | ligar o LLDP no equipamento ou liberar a MIB LLDP na visão SNMP | [4](#4-degrau-liberar_mib) |
| `ssh` | fabricante conhecido e: sem SNMP, ou host com a tag `tv:sem-lldp-snmp` | vincular `TV Vizinhança por SSH` e preencher as macros | [5](#5-degrau-ssh) |
| `formato_desconhecido` | o SSH coletou e o agente não entendeu a saída | conferir o comando; depois, mandar o formato | [6](#6-degrau-formato_desconhecido) |
| `aguardar_coleta` | o template já está vinculado e a coleta ainda não trouxe nada | esperar a próxima coleta (1 h no SNMP, 6 h no SSH) e conferir o item em *Latest data* | — |
| `tag` | só ping ou web, sem fabricante conhecido, e ainda sem vizinho declarado | declarar com `nt:uplink=<host>:<porta>` | [7](#7-degrau-tag) |
| `cego` | o proxy do host está fora | resolver o proxy antes de tudo | [8](#8-degrau-cego) |

Rádio já ligado por `sinal[...]` não aparece na escada: a ligação dele é medida por outro caminho. Host que o vizinho já enxerga por LLDP, CDP ou SSH também não aparece, com uma exceção: se o item LLDP do próprio host veio vazio duas vezes, ele fica em `liberar_mib` (ou em `ssh`, com a tag `tv:sem-lldp-snmp`) até a coleta dele responder. A ligação que o vizinho mede não conserta a coleta do host.

### O caminho esperado, por fabricante

| Fabricante | O que o piloto mediu | Caminho provável |
|---|---|---|
| MikroTik RouterOS | LLDP por SNMP completo | `aplicar_snmp` resolve. SSH só para porta-mãe de VLAN, ou para o equipamento sem SNMP |
| Huawei VRP | SNMP responde, walk LLDP vazio | `aplicar_snmp` → `liberar_mib`. Se a MIB não for liberada: tag `tv:sem-lldp-snmp` → `ssh` |
| Datacom DmOS | SNMP responde; o walk do piloto, que só pedia a LLDP-MIB, veio vazio | `aplicar_snmp` com o template atual, que pede também a LLDP-V2-MIB, a que o DmOS publica (a confirmar na primeira coleta). Por SSH, cai em `formato_desconhecido` até a bancada trazer a saída real |
| Só ping ou web | sem dado | `tag` |

## 1. Importar os templates

Uma vez, em **Coleta de dados → Templates → Importar**:

| Arquivo | Template | Coleta |
|---|---|---|
| `templates/tv_vizinhanca_snmp.yaml` | `TV Vizinhança por SNMP` | dois walks LLDP por hora |
| `templates/tv_vizinhanca_ssh.yaml` | `TV Vizinhança por SSH` | um comando de leitura por item, a cada 6 h |

Os dois entram no grupo `Templates/Topologia Viva`, criado na importação. São para Zabbix 7.0.

## 2. Trocar o piloto pelo definitivo

O template `TV Piloto Vizinhanca LLDP by SNMP` usa as **mesmas chaves** do definitivo (`tv.lldp.rem.walk` e `tv.lldp.loc.walk`). Um host não pode ter os dois ao mesmo tempo: o Zabbix recusa o segundo, porque a chave já veio de outro template. Por isso o piloto sai primeiro, com **Desvincular e limpar**, que não deixa item solto para trás.

Nos mesmos 5 hosts do piloto:

1. **Coleta de dados → Hosts**, abra o host. No campo de templates, em `TV Piloto Vizinhanca LLDP by SNMP`, clique em **Desvincular e limpar**. Atualize.
2. Abra o host de novo, vincule `TV Vizinhança por SNMP` e atualize.
3. Em **Monitoramento → Dados recentes**, use **Executar agora** nos dois itens `TV: LLDP …` e confira o texto.

Em lote: marque os hosts, **Atualização em massa**, aba de templates, desvincular com a opção de limpar; depois outra atualização em massa para vincular o novo.

"Desvincular e limpar" apaga o histórico dos dois itens. As ligações não somem do mapa: o agente guarda cada prova por 7 dias (RD-20).

Quando nenhum host usar o piloto, apague o template dele.

## 3. Degrau `aplicar_snmp`

1. Vincule `TV Vizinhança por SNMP` ao host. Pode ser em lote: são dois walks por hora, só leitura, e SNMP não bloqueia conta. Antes do primeiro lote, teste em um host só que não tenha a LLDP-V2-MIB (um MikroTik, por exemplo): nele os endereços da V2 ficam depois do fim da MIB, caso ainda não medido nesta rede. O walk tem de voltar sem erro e com as linhas `.1.0.8802`.
2. Espere uma hora, ou use **Executar agora** nos dois itens.
3. Confira em **Dados recentes**. O que se espera:

```
.1.0.8802.1.1.2.1.4.1.1.7.0.27.4 = STRING: "bridge1/sfp-sfpplus1"
.1.0.8802.1.1.2.1.4.1.1.9.0.27.4 = STRING: "9.2-RB-POP-BETA"
```

O número do meio (`27`) é a porta local; o nome dela está no item `TV: LLDP portas locais (walk)`.

O template pede as duas MIBs do padrão no mesmo walk, e o equipamento responde pela que tem. Quem publica a LLDP-V2-MIB, como deve ser o caso do Datacom DmOS, devolve outro endereço e um número a mais no índice:

```
.1.3.111.2.802.1.1.13.1.4.1.1.8.0.9.1.1 = STRING: "ether2"
.1.3.111.2.802.1.1.13.1.4.1.1.10.0.9.1.1 = STRING: "9.2-RB-POP-BETA"
```

Ali a porta local é o `9`, o ifIndex dela, e o nome continua vindo do item das portas locais.

| Resultado | Significado |
|---|---|
| linhas como as de cima | o host sai da escada no próximo ciclo |
| texto vazio, só aviso do SNMP (`No Such Object…`) ou só linhas com valor vazio (`= ""`), sem erro | "não sei". Depois da segunda coleta vazia o host passa a `liberar_mib` |
| item não suportado | problema de SNMP (comunidade, tempo esgotado), não de LLDP |

## 4. Degrau `liberar_mib`

O equipamento respondeu ao SNMP e entregou a tabela LLDP vazia duas vezes. As causas possíveis são duas:

1. **o LLDP está desligado** no equipamento;
2. **a MIB LLDP está fora da visão SNMP.** A LLDP-MIB mora no ramo `1.0.8802`, fora de `1.3.6.1`, que é onde muitas visões padrão terminam. A LLDP-V2-MIB mora em `1.3.111.2.802.1.1.13`: também fora de `1.3.6.1`, mas dentro de `1.3`.

Para separar uma da outra, olhe no próprio equipamento se ele enxerga vizinhos. Se enxerga e o walk vem vazio, é a visão.

O host fica neste degrau mesmo quando o mapa já mostra a ligação dele, medida pelo vizinho ou lembrada dos últimos 7 dias (RD-20): é o caso típico da visão, em que o equipamento continua anunciando LLDP e só não responde ao walk.

Do servidor ou do proxy, `NT_COMMUNITY=<comunidade> tools/nt-lldp-probe.sh <ip>` faz a mesma pergunta por SNMP e separa os três casos: SNMP sem resposta, MIB LLDP escondida e LLDP sem vizinho. O resumo que ele imprime traz contagens, sem nome de vizinho.

As mudanças abaixo são no equipamento: quem decide e aplica é o engenheiro, na janela dele. **Aplique em um equipamento, confira o walk e só então repita nos outros.**

Se a MIB não vai ser liberada, diga isso ao sistema: crie no host a tag de nome `tv:sem-lldp-snmp`, sem valor. O host passa ao degrau `ssh`.

### Huawei VRP

Ver os vizinhos e o estado do LLDP:

```
display lldp neighbor brief
display lldp local
```

Se o LLDP estiver desligado:

```
system-view
lldp enable
```

Se o LLDP funciona e o walk vem vazio, a visão padrão está escondendo o ramo. Confira com `display snmp-agent mib-view` e `display snmp-agent community read`. Para liberar, crie uma visão que comece em `iso` e aponte a comunidade para ela:

```
system-view
snmp-agent mib-view included tv-iso iso
snmp-agent community read <comunidade> mib-view tv-iso
```

Se a comunidade já tem lista de acesso (`acl`), repita-a no mesmo comando, para não trocar a comunidade restrita por uma aberta, e confira o resultado com `display snmp-agent community read`. Com SNMPv3, a visão entra no grupo, como visão de leitura.

Esses dois comandos estão confirmados em um S5700 pelo projeto de base (`docs/LLDP-SETUP.md`). Nesta rede ainda **não** foram conferidos: é a premissa aberta do roadmap da 004.

### Datacom DmOS

O pacote de MIBs que o DmOS exporta traz a **LLDP-V2-MIB** (`1.3.111.2.802.1.1.13`) e não traz a LLDP-MIB antiga (`1.0.8802`). É a explicação mais provável para o walk do piloto, que pedia só a antiga, ter vindo vazio em dois equipamentos, até na identidade local. A visão SNMP padrão do DmOS (`snmp vacm view root`, subárvore `1.3`) já cobre a V2. **Falta confirmar na primeira coleta com o template atual; os comandos abaixo vêm do manual do fabricante e também não foram conferidos em equipamento.**

Host que ainda está com o template de piloto: troque-o antes pelo definitivo (seção 2). O piloto só pede a LLDP-MIB antiga, e mexer no equipamento não muda isso.

1. Veja se o equipamento enxerga vizinhos: `show lldp neighbors` (a confirmar). Sem vizinhos, ligue o LLDP nas interfaces:

```
config
lldp
 interface ten-gigabit-ethernet-1/1/1
  admin-status tx-and-rx
commit
```

2. Confira em **Dados recentes** se o item trouxe linhas `.1.3.111.2.802.1.1.13…`. Se continuar vazio com o LLDP funcionando, veja a visão SNMP na configuração: se ela foi restrita abaixo de `1.3` (só `1.3.6.1`, por exemplo), inclua a subárvore da V2 na visão que a comunidade usa:

```
config
snmp vacm view <visão>
 subtree 1.3.111.2.802.1.1.13
  included
commit
```

3. Se o DmOS não entregar o LLDP por SNMP de jeito nenhum, use a tag `tv:sem-lldp-snmp` e siga para o `ssh`.

O roteiro `tools/nt-lldp-probe.sh` pergunta só pela LLDP-MIB antiga: em um DmOS ele deve responder "MIB escondida" mesmo com a V2 no ar.

Anote em `BANCADA.md` o que funcionou, para este trecho virar passo a passo confirmado.

### MikroTik RouterOS

No piloto, o MikroTik entregou as duas tabelas completas. Se vier vazio:

```
/ip neighbor discovery-settings print
/ip neighbor print
```

O primeiro mostra em quais interfaces a descoberta está ligada e, no RouterOS 7, com quais protocolos; `lldp` precisa estar entre eles. O RouterOS responde à LLDP-MIB por walk, e não por consulta de um valor só: por isso o template usa walk.

## 5. Degrau `ssh`

Para o equipamento de fabricante conhecido que não entrega LLDP por SNMP. Quem abre a sessão é o Zabbix, do servidor ou do proxy que já monitora o host. O agente da Topologia Viva só lê o texto coletado e nunca vê a senha.

Cada item roda **um comando de leitura**, a cada 6 h. O template não traz senha nem comando de configuração.

> **Teste em um host antes de vincular em lote.** Com a senha errada, cada host vinculado gera tentativas de login recusadas, todas vindas do IP do Zabbix. Em lote, isso pode bloquear a conta ou o IP no equipamento, ou no servidor de autenticação.

### Passo a passo

1. **Crie no equipamento um usuário só de leitura**, de preferência aceito apenas a partir do IP do Zabbix ou do proxy. Os exemplos por fabricante estão abaixo.
2. **Preencha as macros** do template, em **Coleta de dados → Templates → TV Vizinhança por SSH → Macros**:

   | Macro | Valor |
   |---|---|
   | `{$TV.SSH.USUARIO}` | o usuário de leitura |
   | `{$TV.SSH.SENHA}` | a senha. É macro secreta: fica no Zabbix, nunca em arquivo, conversa ou repositório |
   | `{$TV.SSH.PORTA}` | `22`, ou a porta SSH do equipamento |
   | `{$TV.SSH.COMANDO.VIZINHOS}` | o comando de vizinhos do fabricante |
   | `{$TV.SSH.COMANDO.VLANS}` | o comando de VLANs (só MikroTik) |
   | `{$TV.SSH.OPCOES}` | vazio. Só para equipamento antigo, veja os erros abaixo |

   Se usuário, senha ou comando mudam de um lote para outro, defina a macro nos hosts, por **Atualização em massa → Macros**. Macro do host vence a do template.

   Reimportar o template pode apagar a senha preenchida nele: confira a macro depois de cada importação.

3. **Vincule a um host só.** Nos itens `TV SSH: …`, use **Executar agora**, ou o botão **Testar** do item.
4. **Confira o valor** em **Dados recentes**: tem de ser a tabela de vizinhos. Se o item ficar "não suportado", leia o erro:

   | Erro | Causa provável |
   |---|---|
   | autenticação recusada | usuário ou senha. **Pare aqui**, não vincule mais nenhum host |
   | não conecta, tempo esgotado | porta, firewall, ou a lista de acesso do equipamento não libera o IP do Zabbix |
   | não há algoritmo em comum (`kex`, `hostkey`) | equipamento antigo. Preencha `{$TV.SSH.OPCOES}`, por exemplo `KexAlgorithms=diffie-hellman-group14-sha1;HostkeyAlgorithms=ssh-rsa` |
   | o pedido de execução é recusado | o equipamento só aceita comando com terminal. O `ssh.run` não abre terminal: anote em `BANCADA.md` e use a `tag` |

5. **Só então vincule em lote**, um fabricante por vez.
6. **Fora do MikroTik, desative o item `TV SSH: VLANs`** nos hosts. Sem leitor, ele só abriria uma sessão a cada 6 h.

### Comandos por fabricante

| Fabricante | `{$TV.SSH.COMANDO.VIZINHOS}` | `{$TV.SSH.COMANDO.VLANS}` | Leitor no agente |
|---|---|---|---|
| MikroTik RouterOS | `/ip neighbor print terse` | `/interface vlan print terse` | sim, os dois |
| Huawei VRP | `display lldp neighbor brief` | desative o item | sim, vizinhos |
| Datacom DmOS | `show lldp neighbors` (a confirmar) | desative o item | não: `formato_desconhecido` |

O padrão do template é o do MikroTik. Nunca coloque comando de configuração nessas macros.

### O que o agente faz com a saída

- **Um item de vizinhos por host.** Se houver dois com a chave começada por `ssh.run[tv.ssh.vizinhos,` (item clonado para outro endereço), vale o de menor id, no mapa e na escada.
- **Saída com 65.535 caracteres ou mais** foi cortada pelo Zabbix: a última linha é descartada, porque um nome pela metade pode ser o nome de outro host.
- **Porta com vários vizinhos** é um segmento, como no LLDP (RD-18).
- **MikroTik, porta de nome livre.** Porta que o Zabbix não conhece e cujo nome não tem forma de porta (`uplink-torre`, nome de cliente) não aparece com o nome (RD-26). Se ela vê vários vizinhos, o segmento sai com um código no lugar do nome: `Segmento em ssh-1a2b3c4d`.
- **MikroTik, VLAN criada sobre bridge ou sobre outra VLAN.** A saída não diz por qual porta física a VLAN sai. O agente não aninha a VLAN na bridge: procura a porta pelas outras regras (RD-11), ou deixa a VLAN em `sem porta`. A bridge é reconhecida pelo nome, começado por `bridge` ou `br`.
- **Huawei, porta abreviada.** `GE0/0/9` vira `GigabitEthernet0/0/9`, a não ser que o Zabbix conheça a porta pelo nome curto.
- **Huawei, valor cortado.** O `display lldp neighbor brief` corta o que não cabe na coluna e termina o valor em `...`. O agente não trata o pedaço como nome inteiro: casa o vizinho pelo começo, e só quando um único host começa pela parte visível (RD-02). Com dois ou mais, o caso fica como ambíguo, para o investigador. A porta remota cortada só aparece se uma única interface conhecida do vizinho começa pela parte visível; senão a ligação sai sem porta remota (RD-05). Os detalhes estão na seção do Huawei, abaixo.

### MikroTik RouterOS

No MikroTik com SNMP, o SSH é opcional: serve para dizer em que porta cada VLAN mora (RD-11.1), o que o LLDP não informa.

Usuário de leitura, aceito só a partir do IP do Zabbix (`192.0.2.100` no exemplo):

```
/user group add name=tv-leitura policy=ssh,read
/user add name=tv-zabbix group=tv-leitura address=192.0.2.100 password=<senha>
```

O que se espera no item de vizinhos, uma linha por vizinho:

```
 3 interface=sfp-sfpplus2,bridge1 address=192.0.2.2 mac-address=02:00:00:00:00:B1 identity=9.2-RB-POP-BETA … interface-name=bridge1/sfp-sfpplus1 …
```

E no de VLANs:

```
 0 R name=VLAN803-PTP-BETA … vlan-id=803 interface=sfp-sfpplus2 …
```

### Huawei VRP

Usuário de nível de monitoração (nível 1), só com serviço SSH. Exemplo da linha S; a sintaxe muda entre linhas e versões, confira no manual da sua:

```
system-view
aaa
 local-user tv-zabbix password irreversible-cipher <senha>
 local-user tv-zabbix privilege level 1
 local-user tv-zabbix service-type ssh
 quit
ssh user tv-zabbix authentication-type password
ssh user tv-zabbix service-type stelnet
```

O que se espera no item de vizinhos. O formato foi medido em 2026-12-23 em um switch desta rede; os nomes aqui são inventados:

```
<10.3-SWT-POP-GAMA>display lldp neighbor brief
Local Intf       Neighbor Dev             Neighbor Intf             Exptime(s)
100GE0/0/1       10.4.250-SWT-DELTA-NO... hundred-gigabit-ethern... 101
100GE0/0/2       10.4.250-SWT-DELTA-NO... hundred-gigabit-ethern... 108
```

- **A primeira linha** é o eco do comando com o prompt. O agente a ignora. Não sabemos se ela chega no item do Zabbix ou só aparece em sessão de terminal: se o seu item começar direto no cabeçalho, está certo também.
- **O valor que não cabe na coluna é cortado** e termina em `...`: sobram 21 caracteres do nome do vizinho e 22 da porta remota. Pela largura das colunas, nome com mais de 24 caracteres e porta com mais de 25 saem assim; o limite exato ainda não foi conferido.
- **O nome cortado** casa com o host quando um único host tem o nome começando pela parte visível e continuando depois dela. Se o vizinho anuncia o prefixo numérico antigo (RD-01), vale o começo do núcleo. É o começo exato do que o equipamento mostrou, não casamento aproximado. Parte visível com menos de 16 caracteres não casa.
- **Dois hosts com o mesmo começo** (`…-DELTA-NORTE-01` e `…-DELTA-NOROESTE`) deixam o vizinho ambíguo: a ligação não nasce por esse caminho, e o caso entra na contagem de ambíguos do relatório e na fila do investigador. Para resolver sem IA, declare o cabo com `nt:uplink` (seção 7) ou libere o LLDP por SNMP (seção 4), que traz o nome inteiro.
- **A porta remota cortada** quase sempre perde o número do fim (`hundred-gigabit-ethern...` serve para todas as portas de 100G do vizinho). Ela só aparece na ligação quando o Zabbix conhece no vizinho uma única interface que começa pela parte visível, e só uma porta local aponta para ela. Senão a ligação sai sem porta remota; se o vizinho também mede o cabo, a porta vem da medição dele.
- **O mesmo vizinho em várias portas locais** é um cabo por porta. Se as portas são membros de um `Eth-Trunk` que o Zabbix conhece (mesma descrição, RD-08), vira uma ligação só, no LAG. Não é segmento nem conflito.

Algumas linhas do VRP trocam a ordem das colunas; o agente lê pelo cabeçalho. Se a saída parar em `---- More ----`, troque a macro por `display lldp neighbor brief | no-more`, nas versões que aceitam esse filtro.

#### `brief` ou a forma longa?

`display lldp neighbor`, sem o `brief`, é a forma longa. Pelo manual, ela traz um bloco de várias linhas por vizinho, com o nome do sistema e o identificador da porta por inteiro. **Isso não foi medido nesta rede**, e o agente não tem leitor para ela: com a forma longa na macro, o host cai em `formato_desconhecido`.

| | `display lldp neighbor brief` (o que a macro usa) | `display lldp neighbor` (forma longa) |
|---|---|---|
| Nome e porta do vizinho | cortados em 21 e 22 caracteres | inteiros, pelo manual |
| Tamanho da saída | uma linha por vizinho | várias linhas por vizinho: chega antes ao limite de 65.535 caracteres do item e ao `---- More ----` |
| Leitor no agente | sim, com o tratamento do corte | não |

**Decisão por enquanto: a macro continua com o `brief`.** O corte custa o vizinho ambíguo e a porta remota, e os dois têm saída (tag, ou a medição da outra ponta). Trocar o comando sem leitor custaria todos os vizinhos do host. A troca passa a valer a pena quando a bancada trouxer uma saída real da forma longa, de um equipamento com muitos vizinhos, com o tamanho dela em caracteres: o leitor nasce a partir dessa amostra. A pergunta está em `BANCADA.md`.

A conferir na bancada: se o VRP aceita o comando sem terminal, se o nível 1 basta para esse `display`, se a saída longa vem inteira e se o item traz a linha de eco.

### Datacom DmOS

**A confirmar por inteiro**: o comando, o formato da saída e se o DmOS aceita comando sem terminal. É a lacuna aberta do `requirements.md` da 004.

O que se sabe pedir: um usuário do grupo de auditoria (só leitura) e `show lldp neighbors` na macro de vizinhos. Teste em um equipamento. Enquanto o agente não tiver leitor para a saída, o host fica em `formato_desconhecido`, e isso é o esperado.

## 6. Degrau `formato_desconhecido`

O SSH coletou, e o agente não reconheceu a saída. Na ordem:

1. Abra o valor em **Dados recentes**. Se for mensagem de erro do equipamento ("comando não reconhecido"), a macro de comando é de outro fabricante: corrija no host.
2. Se a saída estiver certa, o formato é novo para o agente. O host continua neste degrau, com ou sem IA, até existir leitor para o formato. Com o investigador ligado (feature 005), a saída vai para ele, só com as linhas da tabela de vizinhos (RD-26), e o motivo do degrau passa a dizer isso. O que ele consegue ler vira proposta com confiança 60, para uma pessoa decidir na mesa: não é prova medida, e por isso não tira o host daqui.
3. Para o agente aprender o formato por regra: copie a saída, troque nomes e IPs pelos da amostra, salve em `agente/tests/fixtures/ssh/` e registre em `BANCADA.md`. O leitor nasce a partir dela.

## 7. Degrau `tag`

O host só tem ping ou web e não tem fabricante conhecido: nobreak, câmera, conversor. Ele não sabe dizer quem é o vizinho; você diz.

No host, em **Tags**, crie:

| Nome | Valor |
|---|---|
| `nt:uplink` | `<host>:<porta>`, por exemplo `10.1-CRS-POP-ALFA:ether1` |

Uma tag por cabo. A ligação entra como fonte `tag` (RD-14), e o host sai da escada no ciclo seguinte. Se ele continuar na lista, a tag não casou com nenhum host: confira o nome.

## 8. Degrau `cego`

O proxy que mede o host está fora. Nenhum template resolve: enquanto o proxy não voltar, nenhum item do host é coletado, nem SNMP nem SSH.

Veja o proxy em **Administração → Proxies**. Quando ele voltar, o host cai no degrau que realmente é o dele.

Host com o `icmpping` parado e o proxy no ar aparece cego no mapa, mas não neste degrau: o conserto dele não é no proxy.

## A conferir na bancada

Este guia foi escrito sem acesso a equipamento. A exceção é o formato do `display lldp neighbor brief` do Huawei, medido em 2026-12-23. O que falta medir:

| Ponto | Onde |
|---|---|
| os dois templates importam sem erro em um 7.0 limpo | seção 1 |
| liberar a visão `iso` resolve o walk vazio no Huawei desta rede | seção 4 |
| causa do walk vazio no Datacom, e o conserto | seção 4 |
| o `ssh.run` conversa com VRP e DmOS, que nem sempre aceitam comando sem terminal | seção 5 |
| formato real das saídas do MikroTik e do Datacom, e o que ficou em aberto no Huawei, contra `agente/tests/fixtures/ssh/LEIA.md` | seção 5 |
| saída real de `display lldp neighbor`, a forma longa do Huawei, para decidir a troca do comando | seção 5 |
| reimportar o template apaga mesmo a senha da macro secreta | seção 5 |
