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
| `aplicar_snmp` | o host responde SNMP e não tem item LLDP | vincular `TV Vizinhança por SNMP`, ou o do fabricante | [3](#3-degrau-aplicar_snmp) |
| `liberar_mib` | o item LLDP veio vazio em duas coletas seguidas | ligar o LLDP no equipamento ou liberar a MIB LLDP na visão SNMP | [4](#4-degrau-liberar_mib) |
| `outra_ponta` | o item de vizinhos veio vazio duas vezes, mas o das portas locais trouxe portas | ligar o LLDP no equipamento do outro lado do enlace, ou ver se há um switch de terceiro no meio | [4](#4-degrau-liberar_mib) |
| `roteador` | rádio Ubiquiti airOS sem nenhum vizinho conhecido | vincular o template de SNMP do fabricante no **equipamento da torre**, não no rádio | [4b](#4b-degrau-roteador) |
| `ssh` | fabricante conhecido e: sem SNMP, ou host com a tag `tv:sem-lldp-snmp` | vincular `TV Vizinhança por SSH` e preencher as macros | [5](#5-degrau-ssh) |
| `formato_desconhecido` | o SSH coletou e o agente não entendeu a saída | conferir o comando; depois, mandar o formato | [6](#6-degrau-formato_desconhecido) |
| `aguardar_coleta` | o template já está vinculado e a coleta ainda não trouxe nada | esperar a próxima coleta (1 h no SNMP, 6 h no SSH) e conferir o item em *Latest data* | — |
| `tag` | só ping ou web, sem fabricante conhecido, e ainda sem vizinho declarado | declarar com `nt:uplink=<host>:<porta>` | [7](#7-degrau-tag) |
| `cego` | o proxy do host está fora | resolver o proxy antes de tudo | [8](#8-degrau-cego) |

Rádio já ligado por `sinal[...]` não aparece na escada: a ligação dele é medida por outro caminho. Host que o vizinho já enxerga por LLDP, CDP ou SSH também não aparece, com uma exceção: se o item LLDP do próprio host veio vazio duas vezes, ele fica em `liberar_mib` (ou em `ssh`, com a tag `tv:sem-lldp-snmp`) até a coleta dele responder. A ligação que o vizinho mede não conserta a coleta do host.

O mesmo IP em mais de um host é o mesmo equipamento, medido de origens diferentes (RD-02). Aparece um só na escada, porque uma coleta basta: o que já tem o item; senão, o de proxy no ar e com SNMP.

### O caminho esperado, por fabricante

| Fabricante | O que o piloto mediu | Caminho provável |
|---|---|---|
| MikroTik RouterOS | LLDP por SNMP completo; a tabela de vizinhos dele diz o nome dos rádios da torre | `aplicar_snmp` resolve, para ele e para os rádios. SSH só para porta-mãe de VLAN, ou para o equipamento sem SNMP |
| Huawei VRP | SNMP responde, walk LLDP vazio; a tabela de IPs responde com a visão padrão | `aplicar_snmp` já traz os vizinhos que dividem uma rede IP com ele → `liberar_mib` para os demais. Se a MIB não for liberada: tag `tv:sem-lldp-snmp` → `ssh` |
| Datacom DmOS | SNMP responde; o walk do piloto, que só pedia a LLDP-MIB, veio vazio; na LLDP-V2-MIB ele entrega as portas | `aplicar_snmp` com o template do Datacom, que pede a LLDP-V2-MIB. Por SSH, cai em `formato_desconhecido` até a bancada trazer a saída real |
| Ubiquiti airOS (rádio) | não publica LLDP por SNMP; o template do provedor lista as estações | nada a fazer no rádio: o MikroTik da torre, o mapa, o par AP e ST e a estação costumam bastar; quem sobra cai em `roteador` |
| Só ping ou web | sem dado | o `roteador` da rede dele, ou `tag` |

## 1. Importar os templates

Uma vez, em **Coleta de dados → Templates → Importar**:

| Arquivo | Template | Coleta |
|---|---|---|
| `templates/tv_vizinhanca_snmp.yaml` | `TV Vizinhança por SNMP` (Huawei e os demais), `TV Vizinhança por SNMP MikroTik` e `TV Vizinhança por SNMP Datacom` | quatro walks por hora: vizinhos LLDP, portas LLDP, IPs do equipamento e nome das interfaces |
| `templates/tv_vizinhanca_ssh.yaml` | `TV Vizinhança por SSH` | um comando de leitura por item, a cada 6 h |

Todos entram no grupo `Templates/Topologia Viva`, criado na importação. São para Zabbix 7.0 e 8.0.

**Cada fabricante tem o seu, e a escada diz qual.** Os três têm as mesmas chaves, e um host só pode ter um deles. São separados porque perguntar por uma tabela que o equipamento não tem faz o pedido passar do fim da MIB dele. Medido em 2026-12-24 no Zabbix 7.0 de teste, com equipamentos simulados:

| Se o pedido passa do fim da MIB | O que acontece |
|---|---|
| em SNMPv2c | o item vem sem aquela parte, sem erro |
| em **SNMPv1** | o item inteiro fica não suportado. O MikroTik em SNMPv1, com o template dele, coleta normalmente |
| em equipamento que **não responde** a esse pedido | o Zabbix pausa por 15 s a coleta SNMP inteira do host, e tenta de novo, sem parar, enquanto o template estiver vinculado |

Com o template do próprio fabricante isso não acontece no MikroTik nem no Huawei. No Datacom a LLDP-V2-MIB é a última da MIB: use SNMPv2c ou v3 (um Datacom real, em v2c, respondeu sem atrasar nada). **Mesmo assim, vincule em um host de cada fabricante, confira os itens e veja se os outros itens SNMP do host seguem em dia. Só então vincule em lote.** Se algo atrasar, desvincule: a coleta volta ao normal na hora.

Template trocado: um Datacom com o template comum traz o LLDP vazio e cai em `liberar_mib` sem que falte nada nele.

Não é preciso instalar MIB nenhuma no Zabbix: o template usa endereço numérico. Se o pacote do fabricante já estiver instalado, o nome da porta passa a vir como `74:65:6e:…`, e o agente lê os dois formatos.

## 2. Trocar o piloto pelo definitivo

O template `TV Piloto Vizinhanca LLDP by SNMP` usa as **mesmas chaves** do definitivo (`tv.lldp.rem.walk` e `tv.lldp.loc.walk`). Um host não pode ter os dois ao mesmo tempo: o Zabbix recusa o segundo, porque a chave já veio de outro template. Por isso o piloto sai primeiro, com **Desvincular e limpar**, que não deixa item solto para trás.

Nos mesmos 5 hosts do piloto:

1. **Coleta de dados → Hosts**, abra o host. No campo de templates, em `TV Piloto Vizinhanca LLDP by SNMP`, clique em **Desvincular e limpar**. Atualize.
2. Abra o host de novo, vincule o template definitivo do fabricante dele e atualize.
3. Em **Monitoramento → Dados recentes**, use **Executar agora** nos itens `TV: …` e confira o texto.

Em lote: marque os hosts, **Atualização em massa**, aba de templates, desvincular com a opção de limpar; depois outra atualização em massa por fabricante, cada uma com o template dele.

"Desvincular e limpar" apaga o histórico dos itens dele. As ligações não somem do mapa: o agente guarda cada prova por 7 dias (RD-20).

Quando nenhum host usar o piloto, apague o template dele.

## 3. Degrau `aplicar_snmp`

1. Vincule ao host o template que a escada indica para o fabricante dele. Pode ser em lote: são quatro walks por hora, só leitura, e SNMP não bloqueia conta. Antes do primeiro lote, teste em um host de cada fabricante (seção 1). No MikroTik o item de vizinhos tem de voltar com linhas `.1.0.8802`; no Datacom, o das portas locais, com linhas `.1.3.111`; no Huawei com a visão padrão, os dois itens de LLDP vazios e sem erro (no Zabbix 8.0, não suportados, com `No Such …`), e o de IPs com linhas.
2. Espere uma hora, ou use **Executar agora** nos itens `TV: …`.
3. Confira em **Dados recentes**. O que se espera:

```
.1.0.8802.1.1.2.1.4.1.1.7.0.27.4 = STRING: "bridge1/sfp-sfpplus1"
.1.0.8802.1.1.2.1.4.1.1.9.0.27.4 = STRING: "9.2-RB-POP-BETA"
```

O número do meio (`27`) é a porta local; o nome dela está no item `TV: LLDP portas locais (walk)`.

O Datacom DmOS publica a LLDP-V2-MIB, com outro endereço e um número a mais no índice:

```
.1.3.111.2.802.1.1.13.1.4.1.1.8.0.9.1.1 = STRING: "ether2"
.1.3.111.2.802.1.1.13.1.4.1.1.10.0.9.1.1 = STRING: "9.2-RB-POP-BETA"
```

Ali a porta local é o `9`, o ifIndex dela, e o nome continua vindo do item das portas locais.

No MikroTik o mesmo item traz também a tabela do `/ip neighbor`. É ela que diz de quem é o MAC quando o vizinho não manda o nome pelo LLDP, como o rádio Ubiquiti:

```
.1.0.8802.1.1.2.1.4.1.1.5.0.5.3436 = STRING: "02:00:00:A2:00:28"
.1.3.6.1.4.1.14988.1.1.11.1.1.3.37 = Hex-STRING: 02 00 00 A1 00 28
.1.3.6.1.4.1.14988.1.1.11.1.1.6.37 = STRING: "10.2-PAINEL-BRAVO"
```

A primeira linha é o LLDP: na porta `5` há um rádio, só com o MAC da porta de rede. As outras duas são o mesmo rádio se anunciando por CDP, com o MAC da antena, um a menos no quarto byte, e com o nome. O agente junta as duas e põe o `10.2-PAINEL-BRAVO` na porta `5`. Vale para o rádio ligado em switch de qualquer fabricante, desde que um MikroTik da rede ouça o nome dele.

O item `TV: IPs do equipamento (walk)` traz os IPs do próprio equipamento. Com a máscara, o agente sabe que rede está em cada interface e acha vizinho que não fala LLDP:

```
.1.3.6.1.2.1.4.20.1.2.198.51.100.1 = INTEGER: 7
.1.3.6.1.2.1.4.20.1.3.198.51.100.1 = IpAddress: 255.255.255.252
```

O `7` é a interface, e o nome dela vem do item `TV: nome das interfaces (walk)`:

```
.1.3.6.1.2.1.31.1.1.1.1.7 = STRING: "ether5"
```

Aqui o host de IP `198.51.100.2` está na `ether5`. Essa ligação vale como `provavel`, e `confirmada` quando os dois lados têm o item. Ela não tira o equipamento da escada: o LLDP ainda diz mais.

Em rede de enlace (/30 ou /31) isso vale para qualquer equipamento. Em rede maior, a de gerência por exemplo, só o gateway ganha vizinhos: o equipamento que tem IP em mais de uma rede e está com o primeiro ou o último endereço dela. Por isso vincular em lote não cria vizinho falso entre switches da mesma gerência (RD-14, `rede`).

O que se espera do item `TV: LLDP vizinhos remotos (walk)`:

| Resultado | Significado |
|---|---|
| linhas de vizinho em porta física, como as dos dois primeiros exemplos | o host sai da escada no próximo ciclo |
| texto vazio, só aviso do SNMP (`No Such Object…`) só linhas com valor vazio (`= ""`) ou, no MikroTik, só linhas `.1.3.6.1.4.1.14988`, sem erro. No Zabbix 8.0, também o item não suportado com `No Such Object …` ou `No Such Instance …` | "não sei". Depois da segunda coleta vazia o host passa a `liberar_mib` |
| item não suportado com outro erro | problema de SNMP (comunidade, tempo esgotado), não de LLDP |

## 4. Degrau `liberar_mib`

O equipamento respondeu ao SNMP e entregou a tabela LLDP vazia duas vezes. As causas possíveis são duas:

1. **o LLDP está desligado** no equipamento;
2. **a MIB LLDP está fora da visão SNMP.** A LLDP-MIB mora no ramo `1.0.8802`, fora de `1.3.6.1`, que é onde muitas visões padrão terminam. A LLDP-V2-MIB mora em `1.3.111.2.802.1.1.13`: também fora de `1.3.6.1`, mas dentro de `1.3`.

Para separar uma da outra, olhe no próprio equipamento se ele enxerga vizinhos. Se enxerga e o walk vem vazio, é a visão.

O item das portas locais já separa um terceiro caso: se ele trouxe portas, a MIB está visível e o LLDP está ligado neste equipamento. Quem falta é a outra ponta, e o host aparece no degrau `outra_ponta`. LLDP só mostra vizinho quando os **dois** lados anunciam. Medido em 2026-12-24 em um Datacom do piloto.

Se os dois lados anunciam e nada aparece, veja se há **um switch de terceiro no meio**, como o do transporte contratado: LLDP não atravessa switch. A pista está na descrição da porta e no tráfego, que não é igual nas duas pontas. Nesse enlace a ligação vem da descrição ou da sessão OSPF, e o host continua neste degrau até algum vizinho direto dele anunciar.

Em `liberar_mib` e em `outra_ponta`, o host fica no degrau mesmo quando o mapa já mostra a ligação dele, medida pelo vizinho ou lembrada dos últimos 7 dias (RD-20): é o caso típico da visão, em que o equipamento continua anunciando LLDP e só não responde ao walk.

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

Se o LLDP funciona e o walk vem vazio, a visão padrão está escondendo o ramo. Na série S a visão padrão (`ViewDefault`) cobre só `1.3.6.1` e não pode ser alterada, e a LLDP-MIB fica em `1.0.8802`. É preciso criar uma visão que comece em `iso` e apontar para ela o acesso que o Zabbix usa.

Os comandos abaixo vêm da documentação da Huawei para a série S, e o [projeto de base](https://github.com/linuser/zabbix-network-topology) confirmou os dois principais em um S5700. **Nesta rede ainda não foram aplicados.** Eles mudam o acesso SNMP em uso: **veja antes como ele está e repita tudo o que já existe**, porque o que faltar no comando novo pode se perder.

```
display current-configuration | include snmp-agent
```

Anote a linha da comunidade (ou do grupo) do Zabbix: tipo, `acl`, `alias`, visões. O nome da comunidade sai cifrado: havendo mais de uma, reconheça a do Zabbix pelo `alias` ou pela ACL. Depois crie a visão. As três linhas `excluded` continuam escondendo os usuários, os grupos e as comunidades do SNMP:

```
system-view
snmp-agent mib-view included tv-iso iso
snmp-agent mib-view excluded tv-iso 1.3.6.1.6.3.15
snmp-agent mib-view excluded tv-iso 1.3.6.1.6.3.16
snmp-agent mib-view excluded tv-iso 1.3.6.1.6.3.18
```

**Com comunidade (v2c):**

```
snmp-agent community read <comunidade de hoje> mib-view tv-iso acl <acl de hoje>
```

- **Mesma ACL.** Sem ela, a comunidade pode passar a aceitar qualquer origem. Omita `acl` só se hoje não houver.
- **Comunidade `write`:** não mexa nela. Com `read`, quem a usa perde a escrita; com `write` e esta visão, ganha escrita na árvore inteira. Crie outra comunidade, só de leitura, para o Zabbix.
- **Comando recusado por complexidade:** pare. Não apague a comunidade para refazer: o Zabbix perde o host.
- **Confira a comunidade antes de testar a partir do proxy.** Comunidade errada faz o Huawei bloquear por um tempo o IP de quem perguntou, e esse IP é o do proxy que monitora o switch. Medido nos logs do Huawei do piloto: cada erro bloqueou a origem por alguns segundos, e a documentação diz que erros seguidos chegam a 5 minutos.
- A pergunta frequente da Huawei sobre este problema traz um terceiro comando, `snmp-agent sys-info version all`. **Não use** em host que já responde: ele liga o SNMPv1 e o v2c.

**Com SNMPv3**, a visão entra no grupo. A documentação não diz o que acontece com o que se omite ao repetir o comando do grupo: a ACL e as outras visões podem se perder. Veja primeiro `display snmp-agent group <grupo>` e mande um comando só, com tudo:

```
snmp-agent group v3 <grupo> <nível de hoje> read-view tv-iso write-view <a de hoje> notify-view <a de hoje> acl <acl de hoje>
```

- **Mesmo nível** (`authentication` ou `privacy`): com um nível maior que o do usuário, o Zabbix perde o host.
- Se a ACL aparecer separada por IPv4 e IPv6, repita com `acl-ipv4` e `acl-ipv6`.
- Não use `undo snmp-agent group`.

Confira com `display snmp-agent mib-view`, veja no Zabbix que o SNMP do host segue disponível e que o walk trouxe linhas, e só então grave com `save`. Em roteador NE (VRP8) os comandos têm a mesma forma e pedem `commit`.

A MIB de LLDP própria da Huawei (`1.3.6.1.4.1.2011.5.25.134`), que a visão padrão alcança, não tem tabela legível com chassi, porta e nome do vizinho: esses campos só saem em trap. Não há atalho sem mexer na visão.

### Datacom DmOS

O pacote de MIBs que o DmOS exporta traz a **LLDP-V2-MIB** (`1.3.111.2.802.1.1.13`) e não traz a LLDP-MIB antiga (`1.0.8802`). É por isso que o walk do piloto, que pedia só a antiga, veio vazio em dois equipamentos, até na identidade local: na V2 um deles entregou as portas (medido em 2026-12-24). A visão SNMP padrão do DmOS (`snmp vacm view root`, subárvore `1.3`) já cobre a V2. A descrição pública do produto lista a LLDP-V2-MIB com esse OID e não lista a antiga, e há relato público de vizinhos de DmOS lidos por ela em outro sistema de monitoramento. **Não há nada a mudar no equipamento além do LLDP ligado, dos dois lados do enlace.** Os comandos abaixo vêm da referência de comandos do DmOS 12.6.0 e ainda não foram conferidos em equipamento desta rede.

Host que ainda está com o template de piloto: troque-o antes pelo do Datacom (seção 2). O piloto só pede a LLDP-MIB antiga, e mexer no equipamento não muda isso.

1. Veja se o equipamento enxerga vizinhos: `show lldp neighbors detail`. Sem o `detail`, ele não mostra a porta do vizinho. Sem vizinhos, ligue o LLDP nas interfaces:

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

O primeiro mostra em quais interfaces a descoberta está ligada e, no RouterOS 7, com quais protocolos; deixe `lldp` entre eles, que é o que os vizinhos de outros fabricantes ouvem. O RouterOS responde à LLDP-MIB por walk, e não por consulta de um valor só: por isso o template usa walk.

O que ele entrega na LLDP-MIB é a lista do `/ip neighbor` inteira. Na porta física aparece quem está nela; na VLAN, todos os que se anunciam ali por CDP e MNDP, mesmo do outro lado de um rádio. O agente sabe disso: a VLAN com vários só soma o id dela ao cabo já medido, ou une dois pedaços do mapa que não tinham caminho entre si (RD-18). Não é preciso mudar nada no equipamento.

## 4b. Degrau `roteador`

O rádio Ubiquiti com airOS não conta quem é o vizinho dele. O SNMP do rádio só fala a versão 1 e publica o próprio sinal, as interfaces e as estações, sem LLDP. O anúncio LLDP que ele manda pelo cabo leva o MAC e o nome da porta, sem nome nem IP; o nome e o IP vão por CDP. **Não vincule o template de vizinhança no rádio**: no airMAX ele não traz nada, e no airFiber 5XHD e no LTU, que publicam a tabela de IPs, o rádio passaria a disputar com o roteador os vizinhos da rede.

O agente já liga o rádio sem coleta nova, por três caminhos:

| Caminho | De onde vem |
|---|---|
| ponto da torre | a imagem do mapa do Zabbix (o switch sem gerência) ligada aos rádios |
| enlace AP e ST | nomes com papéis opostos, IPs de gerência seguidos e o mesmo lugar no nome |
| estação | a lista de estações que o template do provedor já lê |

Neste degrau estão os que nenhum desses caminhos alcança. Vincule o template de SNMP no **equipamento da torre**, pela seção 3. O rádio sai do degrau assim que tiver qualquer vizinho conhecido:

- **Switch ou roteador MikroTik:** ouve o rádio na porta dele e sabe o nome. É o melhor caso: sai a porta, `confirmada`. Medido em uma torre em 2026-12-24: de 13 rádios, 12 saíram na porta certa; o outro estava com o nome e o IP de fábrica.
- **Switch de outro fabricante:** ouve só o MAC. O nome vem do MikroTik que estiver na mesma rede de gerência, se ele também tiver o template.
- **Roteador de qualquer fabricante:** a tabela de IPs mostra em que interface está a rede do rádio.

O rádio precisa estar com o CDP ligado: no airOS, em **Services → Device Discovery → CDP**, que vem desligado de fábrica. Sem ele ninguém sabe de quem é o MAC: o rádio não aparece no mapa, e só entra na contagem de não monitorados se dividir a porta com outro vizinho. O nome que ele anuncia é o **Device Name**; se não for o do Zabbix, vale o IP do cadastro.

- Torre desenhada no mapa sem o switch: ligue os rádios a uma imagem no mapa do Zabbix. O agente lê no ciclo seguinte.
- **Nunca crie item com walk em `1.3.6.1.4.1.41112.1.3`** (airFiber): uma das colunas é a chave de criptografia do enlace, legível.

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
| MikroTik RouterOS | `/ip neighbor print terse` | `/interface vlan print terse` | sim, os dois. Vizinho é a linha com `lldp` em `discovered-by`; as outras só dizem de quem é o MAC |
| Huawei VRP | `display lldp neighbor brief` | desative o item | sim, vizinhos |
| Datacom DmOS | `show lldp neighbors detail` | desative o item | não: `formato_desconhecido` |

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

**A confirmar**: o formato da saída e se o DmOS aceita comando sem terminal. É a lacuna aberta do `requirements.md` da 004.

O comando está na referência do DmOS 12.6.0: `show lldp neighbors detail`, que um usuário do grupo de auditoria (só leitura) pode rodar. Teste em um equipamento. Enquanto o agente não tiver leitor para a saída, o host fica em `formato_desconhecido`, e isso é o esperado.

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

### As tags que a Topologia Viva lê

Todas são **tags do host**: ficam no cadastro do próprio host, na aba **Tags**. Tag de item, de trigger ou herdada de template não é lida.

| Nome | Valor | Para quê |
|---|---|---|
| `nt:uplink` | `<host>:<porta>` | declarar o vizinho, como acima |
| `nt:parent` | `<host>` | dizer quem carrega este host (máquina virtual e hipervisor); a ligação é virtual |
| `tv:sem-lldp-snmp` | sem valor | avisar que a MIB LLDP não vai ser liberada: o host passa ao degrau `ssh` ([seção 4](#4-degrau-liberar_mib)) |
| `tv:mapa` | o nome do mapa | pôr o host em um submapa com esse nome |

### Criar um submapa

Um submapa só existe com motivo (RD-30), e nenhum é criado sozinho. Há três jeitos:

1. **Mapa do Zabbix.** Todo mapa do Zabbix com hosts vira um submapa, com o mesmo nome.
2. **Tag `tv:mapa` no host**, com o nome do mapa no valor, por exemplo `Anel ALFA`. Os hosts com o mesmo nome na tag formam um submapa.
3. **Criar na página** da Topologia Viva, em **Mais**, **Criar mapa**. Só Super Admin. Os hosts entram um a um, pela busca, ou por tag: em **Adicionar por tag do host**, escolha uma tag que eles já tenham na aba **Tags** do cadastro, com um valor ou com qualquer um. O mapa acompanha a tag: o host que a ganhar entra sozinho na leitura seguinte, em até 15 minutos, e o que a perder sai. A tag que você acabou de pôr no Zabbix leva o mesmo tempo para aparecer na lista. O host escolhido um a um fica no mapa mesmo sem a tag, e a linha dele diz isso: desmarque-o para ele ficar só pela tag. Várias tags somam. Cabem 20 tags e 500 hosts escolhidos um a um em um mapa; por tag, não há limite de hosts.

> **A tag `tv:mapa` é posta no host, na aba Tags do cadastro dele.** Não vale em item, em trigger nem em template.

O submapa da tag aparece no seletor depois da leitura seguinte, em até 15 minutos. `Anel Norte` e `ANEL NORTE` são o mesmo mapa. Um host pode ter várias tags `tv:mapa` e entrar em vários mapas. Valor vazio, ou com mais de 64 caracteres, é ignorado. Quem não está em submapa nenhum continua no mapa total e é achado pela busca.

## 8. Degrau `cego`

O proxy que mede o host está fora. Nenhum template resolve: enquanto o proxy não voltar, nenhum item do host é coletado, nem SNMP nem SSH.

Veja o proxy em **Administração → Proxies**. Quando ele voltar, o host cai no degrau que realmente é o dele.

Host com o `icmpping` parado e o proxy no ar aparece cego no mapa, mas não neste degrau: o conserto dele não é no proxy.

## A conferir na bancada

Medido em equipamento até agora: o formato do `display lldp neighbor brief` do Huawei, e os templates do MikroTik e do Datacom, cada um vinculado em um equipamento de produção. O resto deste guia foi escrito sem acesso a equipamento. O que falta medir:

| Ponto | Onde |
|---|---|
| liberar a visão `iso` resolve o walk vazio no Huawei desta rede | seção 4 |
| um vizinho de verdade na LLDP-V2-MIB do Datacom, com o LLDP ligado dos dois lados | seção 4 |
| o `ssh.run` conversa com VRP e DmOS, que nem sempre aceitam comando sem terminal | seção 5 |
| formato real das saídas do MikroTik e do Datacom, e o que ficou em aberto no Huawei, contra `agente/tests/fixtures/ssh/LEIA.md` | seção 5 |
| saída real de `display lldp neighbor`, a forma longa do Huawei, para decidir a troca do comando | seção 5 |
| reimportar o template apaga mesmo a senha da macro secreta | seção 5 |
