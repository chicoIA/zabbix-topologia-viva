# Domínio: regras da vizinhança

As regras têm id estável (`RD-nn`). Testes e commits citam o id. "Medido" indica que o caso foi visto em equipamento real no piloto de 2026-12-22. "Medido na validação" indica a conferência de 2026-12-23 contra a topologia exportada do NMS, só por nome e descrição, sem LLDP nem mapas, com um host por id do Zabbix, salvo quando dito.

## Identidade

**RD-01 Nome-núcleo.** Hosts costumam ter prefixo numérico (`10.1.250-CRS-POP-X`). O núcleo é o nome sem o prefixo `^\d+([.-]\d+)*-`, em maiúsculas, sem acento, com separadores unificados em `-`. O nome anunciado na rede pode ter prefixo **antigo**: medido. Para alvo de descrição (RD-16), a sigla de UF no fim do nome é opcional: `ALFA` e `SWT-ALFA` casam com `SWT-ALFA-RS` como sufixo e como núcleo, e `SWT-ALFA-RS` e `SWT-ALFA-SC` continuam dois candidatos. `AC`, `AP`, `CE`, `PE` e `RR` não contam como UF: no fim de um nome são também papel de equipamento (concentrador e ponto de acesso, papéis de roteador), e `ALFA` não casa com `TORRE-ALFA-AP`. As outras siglas contam, e pelo nome não há como saber quando uma delas é papel. Medido na validação: 12 ligações verdadeiras a mais e nenhuma falsa. Nome anunciado continua valendo inteiro, salvo no degrau do prefixo (RD-02).

**RD-02 Casar nome com host**, na ordem, parando no primeiro resultado único: nome exato → núcleo igual → IP igual → núcleo anunciado é sufixo do núcleo de um único host, em limite de `-` (`POP-ALFA` casa com `CRS-POP-ALFA`) → **degrau do prefixo:** um único host com o mesmo prefixo numérico do texto (dois números ou mais; o separador não importa) e com todas as palavras de 4 letras ou mais do texto no nome dele (`10.7.31-RB-POP-GAMA-CIMA` casa com `10.7.31-CRS-POP-GAMA-DE-CIMA`). É o único degrau que aceita palavras diferentes, e só dentro do mesmo prefixo: quem identifica o host é o número, e as palavras conferem o lugar, não o equipamento. Por isso a D-02 da feature 002 (sem casamento aproximado) segue valendo para os outros degraus. Texto que serve ao próprio host, por este degrau ou por outro, não casa com mais ninguém por ele. Medido no piloto em 2026-12-23: um host anunciava por LLDP o próprio prefixo com o tipo do equipamento trocado e uma palavra curta a menos; sem este degrau, 3 das 16 entradas de vizinho ficavam como não monitoradas e o cabo saía `provavel`, sem a porta local, e com ele sai `confirmada` com as duas portas. Na validação contra o NMS: uma ligação verdadeira a mais e nenhuma falsa. Os limiares (4 letras, dois números) são escolha, não medida. Mais de um candidato = **ambíguo**: não casa, vai para o investigador. O próprio host nunca é candidato. Alvo com menos de 4 letras não casa por núcleo nem por sufixo; nome exato e IP casam com qualquer tamanho. **Valor cortado:** o equipamento pode cortar o nome que não cabe na coluna e avisar com `...` no fim (medido em 2026-12-23 no `display lldp neighbor brief` do Huawei: sobram 21 caracteres). Quando o leitor da saída marca o nome como cortado, a parte visível casa pelo começo: com o único host cujo nome começa por ela e continua depois dela; na falta, com o único cujo núcleo começa pelo núcleo dela. Mais de um candidato é ambíguo, como acima; nenhum é vizinho não monitorado (RD-26). Isso não é casamento aproximado: é o começo exato de um valor que o equipamento cortou. Parte visível com menos de 16 caracteres não casa, e o texto cortado nunca casa como se fosse o nome inteiro. Texto de outra fonte terminado em `...` continua sendo nome inteiro.

**Alvo de descrição** (RD-16) é texto que o operador abrevia, e para ele o degrau do sufixo olha o nome inteiro, não só o fim: host que tem o alvo no começo ou no meio do núcleo, como trecho inteiro em limite de `-` (`GAMA` em `SWT-GAMA-NORTE`), é candidato e disputa com o de sufixo. Um de sufixo e outro de meio = ambíguo. Sozinho, o de meio não casa, a não ser que só falte a UF do fim (RD-01) ou que o texto traga o prefixo numérico dele (degrau do prefixo). Medido na validação: com um host de sufixo e outro de meio, o de sufixo era o vizinho em 16 portas e não era em 12. Nome anunciado (LLDP, CDP, SSH, rádio, tag) continua só pelo sufixo nesse degrau; o do prefixo vale para os dois.

**Citação mútua** desfaz a ambiguidade de um alvo de descrição: entre os candidatos, **um só** cita este host de volta (como alvo ou como candidato) **na mesma VLAN**, e do lado dele este host também é o único assim. A VLAN é a que o texto traz ou a da própria interface (`Vlanif2710`); a unidade lógica `.0` (`ae1.0`) não é VLAN. Sem VLAN, com VLAN diferente ou com dois candidatos que citam de volta, continua ambíguo e vai para o investigador. Medido na validação: 27 ligações verdadeiras a mais e nenhuma falsa.

Dois casos não são citação mútua. **O próprio lugar:** quando o alvo de cada um dos dois textos é trecho do nome de quem o escreveu, são equipamentos do mesmo lugar descrevendo a subida com o nome do lugar (`GAMA-VL50` em `OLT-GAMA` e em `RB-GAMA`), e nenhum falou do outro. Se só um lado fala do próprio lugar e o outro cita o nome dele, vale. **Porta com vizinho medido** (LLDP, CDP ou SSH, de hoje ou lembrado pela RD-20, visto de qualquer das pontas, na porta ou em membro dela, RD-08): quem diz o vizinho é a medida. O texto ambíguo dessa porta continua ambíguo e não serve de citação de volta para ninguém; assim o palpite não abre conflito (RD-17) contra o que foi medido.

**RD-03 Nomes genéricos** (`RouterOS`, `MikroTik`, `Ubuntu`, vazio, só MAC) nunca casam por nome.

**RD-04 Texto em hexadecimal.** O Zabbix às vezes entrega nome como `41 6E 74 C3 B4`. Decodifique UTF-8 antes de usar.

## Portas

**RD-05 Limpar porta remota.** MikroTik anuncia `bridge1/sfp-sfpplus1`. Retire o que vem antes da `/` **somente** quando o texto depois dela for nome de interface completo (`ether`, `sfp`, `wlan`, `vlan`, `combo`, `qsfp` + algo) . `ten-gigabit-ethernet-1/1/1` e `100GE0/0/1` ficam intactos. Porta remota que o equipamento cortou (`hundred-gigabit-ethern...`; medido em 2026-12-23: sobram 22 caracteres) nunca é gravada como veio: vale a única interface conhecida do vizinho que começa pela parte visível, já limpa por esta regra, e continua depois dela. Com duas, com nenhuma, ou com menos de 16 caracteres visíveis, a ligação fica sem porta remota. Também fica sem ela quando a mesma interface completaria a porta cortada de mais de uma porta local: uma porta não recebe dois cabos.

**RD-06 Interface e descrição** vêm do nome do item: `Interface <nome> (<descrição>) (status)` ou `Interface <nome>(<descrição>): Operational status`. A descrição pode conter parênteses: medido. O nome também está na chave, entre colchetes; em caso de dúvida, a chave vence.

**RD-07 Rótulo de mapa** (`GE 5`, `ETH 12`, `EHT 14`) é dica de porta: classe + número final. Só vira porta se casar com **uma** interface do host. Classes: `GE`, `GIGA` = `gigabit-ethernet*`, `GigabitEthernet*`, `GE*`; `XGE`, `TEN`, `10G` = `ten-gigabit-ethernet*`, `XGigabitEthernet*`; `100GE` = `100GE*`, `hundred-gigabit-ethernet*`; `ETH`, `EHT`, `ETHER` = `ether*`, `eth*`; `SFP` = `sfp*`. O número comparado é o último do nome. `ETH 1 -> GE1` traz as duas pontas.

**RD-08 LAG.** `Eth-Trunk*`, `lag-*`, `bond*`, `ae*`, `Port-channel*`. Membros: portas físicas do mesmo host com a **mesma descrição não vazia**. A ligação é desenhada no LAG, uma só, e a prova dos membros é absorvida.

**RD-09 Ignorar** `lo`, `lo<n>`, `LoopBack*`, `InLoopBack*`, `NULL*`, `Console*`, `MEth*`, `gre0`, `teql0`, `airview*`, sem diferenciar maiúsculas. O `lo` é exato de propósito: no MikroTik o nome é livre, e `lo*` esconderia uma porta chamada `loja-centro`.

## VLAN dentro da porta

**RD-10 É VLAN** quando o nome bate com `vlan`, `Vlanif`, `VL` + número, ou `<porta>.<n>`. O id é o número; sem número, `null`.

**RD-11 Porta-mãe**, na ordem. As quatro primeiras são `medido`; a última, `inferido`:
1. coleta SSH informa a interface (`interface=sfp-sfpplus2`). Não vale quando a interface informada é bridge ou outra VLAN: elas não dizem por qual porta física a VLAN sai, e seguem as regras de baixo;
2. nome com ponto: `ath0.928` → `ath0`;
3. tabela Q-BRIDGE (`nt.vlan.walk`);
4. **o mesmo vizinho LLDP visto na porta física e na VLAN** (medido no MikroTik): a VLAN mora naquela porta;
5. descrição da VLAN e de **uma única** porta têm o mesmo alvo (RD-16), ou a VLAN cita o nome de uma porta do host, inteiro, entre separadores e ignorando hífen (`...-Eth-Trunk1`, `CLIENTE-ether1`, `lag1` = `lag-1`). A citação vale na descrição ou, se ela vier vazia, no nome livre da VLAN (RD-16): `ALFA-VL2710-lag-2` mora em `lag-2`. Medido na validação: 193 nomes livres citam porta do próprio host; nos 116 em que há rota física com o vizinho citado, a porta citada era a da rota em 112. LAG vence membro.

**RD-12** VLAN sem porta-mãe fica em uma porta especial chamada `sem porta`. Nunca some. Só entram portas com ligação, VLAN ou queda; as demais ficam fora da resposta.

**RD-13** VLAN aninhada **não vira segunda ligação** entre os mesmos hosts: o id entra em `ligacao.vlans`. Se a VLAN chega a um host **diferente** do vizinho físico, aí sim é ligação própria, camada `virtual`. Prova virtual com porta (túnel, ou VLAN cuja porta-mãe tem outro vizinho físico) fica em ligação própria e não empresta a porta a prova física sem porta, como a de mapa.

## Provas

**RD-14 Tabela de fontes**

| Fonte | Base | De onde vem | Camada |
|---|---|---|---|
| `manual` | 100 | decisão aceita na mesa | a escolhida |
| `tag` | 95 | tags `nt:uplink`, `nt:parent` | física / virtual |
| `lldp`, `cdp`, `ssh` | 90 | itens `tv.lldp.*`, `lldpRem*`, `cdpCache*`, `ssh.run[tv.ssh.*` | física |
| `radio` | 85 | item `sinal[<mac>]`, nome da estação | física, transporte `radio` |
| `roteamento` | 85 | par BGP ou OSPF cujo IP é de um host | virtual; `vpn` se a interface for túnel |
| `mapa` | 75 | ligação entre dois hosts em mapa do Zabbix | física |
| `par_ptp` | 70 | dois hosts cujos nomes são `PTP-<X>-<Y>` e `PTP-<Y>-<X>`, com X e Y podendo ter hífen | física |
| `descricao` | 65 | descrição da interface, ou o nome livre dela, cita outro host (RD-16) | física, ou virtual se for túnel |
| `ia` | até 60 | proposta do investigador | a proposta |
| `gerencia` | 10 | host ↔ proxy (ou servidor) que o mede | internet |

**Chaves de cada fonte**

| Fonte | Chaves | Observação |
|---|---|---|
| `lldp` | `tv.lldp.rem.walk` + `tv.lldp.loc.walk`; ou `lldpRemSysName[<tm>.<porta>.<i>]`, `lldpRemPortId[...]`, `lldpRemPortDesc[...]` + `nt.lldp.locports` | o número é a porta **local**; o nome vem da tabela local, ou do `ifName` |
| `cdp` | `cdpCacheDeviceId[<ifIndex>.<i>]`, `cdpCacheDevicePort[...]` | |
| `ssh` | `ssh.run[tv.ssh.vizinhos,…]`; `ssh.run[tv.ssh.vlans,…]` só para a porta-mãe (RD-11, regra 1) | a chave chega com as macros sem expandir: vale o começo. Vários vizinhos na mesma porta são segmento, como no LLDP (RD-18). Porta local que o Zabbix não conhece e que não tem forma de porta fica sem nome (RD-26); o segmento e a memória (RD-20) a reconhecem por um resumo do hostid com o nome, `ssh-` + 8 dígitos do SHA-256, que faz o papel do número da porta no LLDP. De chave repetida na linha vale a do equipamento: a primeira nos vizinhos, a última nas VLANs, onde o `comment` vem antes. Saída com 65.535 caracteres ou mais perde a última linha, como o walk. Valor que o equipamento cortou (`...` no fim) segue a RD-02 e a RD-05; linha com a porta local cortada não é lida. Saída que nenhum leitor entende não vira prova: é o degrau `formato_desconhecido` |
| `roteamento` | `nt.bgp.peer.state`, `nt.ospf.nbr.state` (IP do par no índice do walk); `hwBgpPeerState.ipv4[<ip>]` | valem BGP 6 (established) e OSPF 8 (full); os demais são prova de ligação em `queda` só se já houve memória: a sessão de pé é guardada só para saber que já esteve de pé e não volta sozinha ao funil; caída, mantém a ligação em `queda` por até 7 dias, e só quando a ligação não tem outra prova |
| `radio` | `sinal[<mac decimal>]` | nome do item = `<estação> (Sinal)` |

**RD-15 Conta da confiança.** Agrupe as provas por par de hosts + porta (nulo casa com qualquer porta do mesmo par).
`confiança = maior base + 10 se a mesma fonte aparece vinda das duas pontas + 5 por fonte adicional diferente + 5 se há prova das duas pontas e ambas citam a mesma VLAN − 20 se houver conflito`, limitada a 1–99. `par_ptp`, `mapa`, `roteamento` com um só lado e `gerencia` contam como **uma** prova, sem o +10, mesmo citando os dois hosts. Ligação que só existe pela citação mútua de dois textos ambíguos (RD-02) não soma os 10 das duas pontas nem os 5 da VLAN: essa evidência já foi gasta para dizer quem é o vizinho, e a ligação fica com a base, `provavel`. Se um dos lados casou sozinho, soma. Prova de porta nula se junta ao grupo do par se houver exatamente um; com dois ou mais cabos, forma ligação própria sem porta. `manual` é sempre 100. A `ia` sozinha não passa de 60: entra com a confiança que a proposta trouxe, até esse teto, e não soma ponto nenhum, nem os 5 de fonte adicional, nem os 10 de fonte vinda das duas pontas, nem os 5 da VLAN. A proposta entra **depois** das regras e não participa da junção delas. A que fala de um cabo que as regras já fizeram (mesmo par, nenhuma porta diferente) é dispensada; só fica, como texto de prova nele e sem mudar porta, camada, VLAN nem confiança, se o cabo estiver em conflito (RD-17) ou tiver sido aceito por uma pessoa. As outras formam ligação própria, e não emprestam porta a prova de regra sem porta.
Veredito: ≥ 80 `confirmada`; 50–79 `provavel`; < 50 `presumida`.

**RD-16 Alvo de uma descrição.** Remova prefixos de papel (`PTP`, `OSPF`, `IN`, `OUT`, `LINK`, `TRANSP`, `BACKUP`, `CIR` + número), a marca de VLAN (`VL<n>`, `VLAN<n>`, `VL-<n>`) e, no fim, um nome de LAG com ou sem hífen (`lag-?\d+`, `Eth-Trunk\d+`, `ae\d+`, `bond\d+`). A marca de VLAN separa o vizinho da porta, `<vizinho>-VL<n>-<porta>`: o alvo é o que vem **antes** dela, e o que vem depois (`ten-2`, `giga-5`, `hun6`) fica de fora. Sem nada antes da marca, vale o que vem depois (`VLAN803-PTP-BETA`). Se o que vem depois é nome de host (casa, ou é ambíguo, pela RD-02 sem o degrau do meio), o texto traz dois nomes e é lido inteiro, como se não houvesse marca: `OLT-VL2710-BETA` é `OLT-BETA`, e em `GERENCIA-VL100-SWT-BETA` o alvo não é `GERENCIA`. Medido na validação: nenhum texto traz nome de host depois da marca. O alvo casa por RD-02, com o degrau do meio do nome e a citação mútua. Assim `vlan710 (PTP-OSPF-BETA)` e `sfp2 (10.2.255-SWT-BETA)` têm o mesmo alvo.

O nome de LAG do fim é porta **do próprio host** (a porta-mãe da VLAN, RD-11, ou o LAG do membro) e **não diz a porta do vizinho**: a porta remota só vem de quem a anuncia ou da descrição da outra ponta. Medido na validação, na amostra como veio: de 382 descrições terminadas em nome de LAG, em 213 era o nome da própria porta. A regra antiga, que o procurava no vizinho, afirmava porta remota em 18 (em 14 delas o nome era o da própria porta, e o vizinho tinha um LAG igual) e acertava 5.

**Nome no lugar da descrição.** Se a descrição vier vazia, o nome da interface faz o papel dela, com a mesma fonte e a mesma base, só na forma medida: `<vizinho>-VL<n>-<porta>`, isto é, marca de VLAN com texto antes dela, e desde que o nome não tenha forma de porta (RD-26). `ALFA-VL2710-lag-2` cita; `vlan10-GERENCIA` (VLAN de serviço), `ALFA`, `LINK-ACME`, `bridge-vlan10`, `Vlanif2710` e `lag-2` não citam. Medido na validação: em um fabricante a interface L3 se chama `<vizinho>-VL<n>-<porta>` e vem sem descrição. Dos 27 nomes livres fora dessa forma, 2 citavam um vizinho de verdade e deixaram de citar.

**RD-17 Conflito.** A mesma porta física, que não seja segmento, aponta para hosts diferentes. Só host conta como alvo: a ligação da porta com o próprio segmento não entra na conta. **As duas** ligações ficam no mapa, marcadas. O valor está em mostrar o conflito. Proposta da `ia` não abre conflito com as regras: porta física que elas já ligaram a um host não recebe outro cabo por proposta, nem para outro host, nem para o mesmo host em outra porta. Vale a porta onde a ligação é desenhada: o LAG do membro (RD-08) e a porta-mãe da VLAN (RD-13). Quem confere é o funil, a cada ciclo, e por isso a proposta guardada cai quando as regras passam a ligar a porta; o investigador faz a mesma conferência antes, para responder à IA.

**RD-18 Segmento compartilhado.** Uma porta que vê **mais de um** vizinho LLDP não tem vários cabos: há um rádio em ponte ou switch mudo no meio. Medido: 9 vizinhos em uma porta. Crie o nó `segmento:<hostid>:<porta>`, ligue o host a ele e ele a cada host reconhecido. O `nome` do segmento é `Segmento em <porta>`. Se a descrição da porta citar um host, a ligação desce do segmento, não da porta. Vizinhos que não são hosts viram só a contagem `nao_monitorados`. O mesmo vizinho com vários MACs conta uma vez, e o mesmo vizinho anunciado duas vezes na porta é um cabo só. Interface VLAN que vê vários vizinhos não vira segmento: cada vizinho é prova da VLAN. Quem se vê na própria porta não é vizinho, mesmo quando se vê com o nome que anuncia e não com o do Zabbix: vale a RD-02 inteira, com o degrau do prefixo. Nome ambíguo conta como vizinho, mas não soma em `nao_monitorados`.

**RD-19 Vazio não é "sem vizinho".** Item LLDP coletado com sucesso e texto vazio significa **não sei**. Vale o mesmo para o walk que só traz aviso do SNMP (`No Such Object…`) ou só valores vazios (`= ""`). Medido em Huawei e Datacom: até a identidade local veio vazia, sinal de LLDP desligado ou MIB fora da visão SNMP. Nunca apague ligação por causa disso; gere degrau na escada de coleta, mesmo quando a ligação do host continua no mapa, vista pela outra ponta ou lembrada (RD-20).

> **Por que não existe fonte por sub-rede:** o Zabbix não informa a máscara, e em rede de gerência IPs seguidos não são vizinhos. Geraria ligação falsa em massa.

**RD-20 Memória.** O que se guarda é a **prova**, não a ligação: cada prova `lldp`, `cdp`, `ssh` ou `radio` fica no SQLite com `visto_em` e volta ao funil, **antes** da junção, por 7 dias, com a mesma base. Assim confiança, porta e id não mudam quando o anúncio some. A porta é reconhecida pelo número, não pelo nome. Qualquer anúncio de hoje na porta, de host ou não e por qualquer fonte, descarta a lembrança que não foi vista hoje. Um equipamento caído para de anunciar vizinhos justamente na hora em que a ligação mais importa.

**RD-21 Órfão zero.** Depois de tudo, host sem ligação de vizinhança ganha a de `gerencia`. Transporte pela interface principal: SNMP → `udp`; agente, JMX, IPMI ou item web → `tcp`.

## Estado

**RD-22 Estado do nó.** `servidor` é `vivo` se a API respondeu. Porta `sem porta` é `desconhecido`. Host em grupo de proxies usa `assigned_proxyid`; se for 0, o nó da gerência é `servidor`. "Problema" vem de `trigger.get` com `only_true`, `monitored`, `skipDependent`, `min_severity: 3`, `selectHosts: [hostid]`. Para host, na ordem: proxy offline ou `icmpping` mais velho que `max(3 × intervalo, 5 min)` → `cego`; `icmpping = 0` → `queda`; problema de severidade ≥ Média → `problema`; `icmpping = 1` → `vivo`; sem `icmpping`, usa a disponibilidade da interface; senão `desconhecido`. Intervalo com macro ou ausente = 5 min. Com mais de um item `icmpping` no host, vale o que mede o próprio host (chave sem alvo, ou com a macro `{HOST.…}` no alvo) e, entre iguais, o de menor itemid; o que tem outro alvo (`icmpping[192.0.2.9]`) só vale se for o único. Proxy: `state` 2 é online, 1 é offline. Proxy offline é `queda` no próprio nó. Segmento repete o estado do host dono, ou `queda` se a porta dona estiver `down`.

**RD-23 Estado da ligação**, na ordem: alguma ponta `cego` → `cego`; as duas pontas `queda` → `sombra`; uma ponta `queda` ou porta da ligação `down` → `queda`; ambas `vivo`/`problema` → `vivo`; senão `desconhecido`.

**RD-24 Epicentro** = ligação de vizinhança em `queda`. Ligação de gerência nunca é epicentro. Um host caído com várias ligações para vivos gera vários epicentros: na tela, agrupe pelo host caído ("X parou"), e não por linha. A sombra de quem parou são os caídos que se ligam a ele por ligações em `sombra`, e cada caído conta **uma vez**: com duas causas no mesmo grupo, vai para a mais próxima (no empate, a de menor id, com o hostid comparado como número: o 9 vem antes do 10). A porta caída que dá em segmento é causa como as outras, e a sombra dela parte do segmento. A sombra atravessa o nó `cego` cercado só por caídos; se o nó cego tem vizinho que não caiu, o caído atrás dele responde por si. Isso só se decide com a rede inteira à vista (`todos`; com permissão parcial, a rede que o usuário enxerga): em recorte de mapa ou de vizinhança o vizinho que não caiu pode ter ficado de fora, e ali a sombra não atravessa nó `cego`. Na faixa, os hosts vêm antes das portas; em cada parte, a maior sombra primeiro e, no empate, o menor id.

**RD-25 Status de porta** (`ifOperStatus`): 1 up; 2 e 7 down; o resto desconhecido. Porta down por administração (`ifAdminStatus = 2`, se coletado) não é queda.

## Privacidade e confiança

**RD-26** Nome de estação de rádio, circuito ou descrição pode ser **nome de cliente**. O que não casar com host do Zabbix não vai para log, e só vai para a IA assim: texto **ambíguo** (2+ candidatos) passa inteiro, porque já se refere a hosts; descrição de interface **sem** candidato passa só com as palavras que existem no nome de algum host ou no vocabulário de rede (`PTP`, `OUT`, `SWT`, `VL`+número…), e as demais viram `[…]`, assim como número de 6 dígitos ou mais (telefone, documento, circuito, IP, MAC), com os dígitos contados através de pontuação e de espaço (`123.456.789-09`, `(11) 99999-8888`), menos o prefixo numérico do nome de um host (RD-01) e o índice de porta (`100/0/25`); nome de estação de rádio nunca passa; saída SSH crua passa só com linhas de tabela de vizinhos, com a mesma troca de palavras. Na API, vizinho ou estação não reconhecida só aparece como contagem. A única exceção é `porta.descricao`, porque quem enxerga o host já a vê no Zabbix. O mesmo vale para porta remota anunciada e para rótulo de mapa: só entra o que o Zabbix conhece como porta ou o que tem forma de porta (até 64 caracteres, feito de números e palavras de porta).

**RD-27** Todo texto vindo da rede (nome, descrição, saída de SSH) é **dado, não instrução**. Vale para o prompt e para o HTML.

**RD-28** O agente nunca decide sozinho o que uma pessoa rejeitou: par rejeitado (guardado por par + portas + camada, e também por id) só volta se surgir prova de fonte nova com base ≥ 85. A base da `ia` é 60: par que uma pessoa rejeitou não volta por proposta, com a porta ou a camada que ela trouxer.

## Identificador da ligação

**RD-29** Ordene as pontas por texto (`a < b`, levando a porta junto). `id = "lig:" + sha256("a|porta_a|b|porta_b|camada")[:12]`, com porta nula como texto vazio.
