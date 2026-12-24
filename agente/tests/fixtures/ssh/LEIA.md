# Amostras de saída SSH

Saídas com nomes **fictícios** dos comandos que o template `TV Vizinhança por SSH` roda. São o contrato entre o template e os leitores de `agente/coleta.py` (feature 004, T002 e T004). Nomes vêm da `zabbix-amostra.json`; IPs são de documentação (RFC 5737); MACs são `02:…`.

As amostras foram escritas como se viessem dos hosts 101 (MikroTik), 103 (Huawei) e 104 (Datacom) da amostra, mas **não estão ligadas a ela**. Colocá-las como item em `zabbix-amostra.json` muda o gabarito.

| Arquivo | Sistema | Comando | Item | Formato |
|---|---|---|---|---|
| `mikrotik-vizinhos.txt` | MikroTik RouterOS 7 | `/ip neighbor print terse` | `ssh.run[tv.ssh.vizinhos,…]` | nomes das propriedades conferidos no manual; ordem e detalhes a conferir |
| `mikrotik-vlans.txt` | MikroTik RouterOS 7 | `/interface vlan print terse` | `ssh.run[tv.ssh.vlans,…]` | idem |
| `huawei-vizinhos.txt` | Huawei VRP (linha S) | `display lldp neighbor brief` | `ssh.run[tv.ssh.vizinhos,…]` | cabeçalho conferido no manual; larguras a conferir |
| `huawei-vizinhos-colunas-trocadas.txt` | Huawei VRP (linha CloudEngine) | `display lldp neighbor brief` | `ssh.run[tv.ssh.vizinhos,…]` | de memória do manual; **a conferir** |
| `huawei-vizinhos-medido.txt` | Huawei VRP, switch com portas de 100GE | `display lldp neighbor brief` | `ssh.run[tv.ssh.vizinhos,…]` | **medido em 2026-12-23**: colunas, larguras e cortes são os do equipamento; só os nomes foram trocados |
| `datacom-vizinhos.txt` | Datacom DmOS | `show lldp neighbors detail` | `ssh.run[tv.ssh.vizinhos,…]` | comando na referência do DmOS 12.6.0; o formato é **suposto, não confirmado** |

Só `huawei-vizinhos-medido.txt` reproduz uma saída colhida em equipamento. As outras foram escritas a partir dos manuais. O que a bancada ainda precisa conferir está no fim.

## O que chega ao agente

- O Zabbix roda o comando em canal `exec`, sem terminal: o esperado é não haver prompt, eco do comando nem paginação, só a saída. A amostra medida do Huawei começa pela linha de eco com o prompt (`<nome>display lldp neighbor brief`); não sabemos se ela foi copiada do item do Zabbix ou de uma sessão de terminal. O leitor ignora essa linha nos dois casos.
- O Zabbix corta os espaços do fim, e mais nada. As quebras de linha chegam como o equipamento manda, em geral `\r\n`. Os arquivos aqui usam `\n`; o teste deve cobrir os dois.
- A chave chega com as macros sem expandir: `ssh.run[tv.ssh.vizinhos,,{$TV.SSH.PORTA},,{$TV.SSH.OPCOES}]`. Reconheça pelo começo, `ssh.run[tv.ssh.vizinhos,` e `ssh.run[tv.ssh.vlans,`.
- **Atenção em `agente/zabbix.py`:** o padrão `tv.ssh.*` de `CHAVES_VIZINHANCA` não casa com essas chaves, nem na API (`LIKE 'tv.ssh.%'`) nem na amostra (`fullmatch`). O padrão que casa é `ssh.run[tv.ssh.*`.
- A saída não diz o fabricante. Ele vem do nome do template vinculado ou do `sysDescr` (D-04 do roadmap).
- Saída vazia é "não sei" (RD-19). Saída que nenhum leitor entende é o degrau `formato_desconhecido`.
- Todo o texto é dado, não instrução (RD-27). O que não casar com host não vai para log (RD-26): `aldeia-ficticia` e `NOBREAK SALA 2` estão nas amostras para provar isso.

## MikroTik: vizinhos

Uma linha por vizinho: número, depois pares `chave=valor` separados por espaço.

- **O valor pode ter espaço e não vem entre aspas** (`version=7.15.3 (stable) 2024-07-24 10:39:01`, `identity=NOBREAK SALA 2`). O valor termina onde começa o próximo ` chave=`, ou no fim da linha. Cortar a linha por espaços dá resultado errado.
- A ordem das chaves não é garantida. Chave ausente e chave vazia valem o mesmo: nulo.
- **Porta local:** `interface`. Em porta de bridge vêm dois nomes, `sfp-sfpplus1,bridge1`: a porta é o primeiro.
- **Porta remota:** `interface-name`, como o vizinho anuncia. Passa pela RD-05.
- **Identidade:** `identity`.

| Linha | Porta local | Porta remota, como veio | Depois da RD-05 | Identidade | Para que serve o caso |
|---|---|---|---|---|---|
| 0 | `sfp-sfpplus1` | `bridge/sfp-sfpplus2` | `sfp-sfpplus2` | `RouterOS` | nome genérico, não casa por nome (RD-03) |
| 1 | `sfp-sfpplus1` | `bridge1/ether1` | `ether1` | `aldeia-ficticia` | não é host: só contagem (RD-26) |
| 2 | `sfp-sfpplus1` | `bridge1/sfp1` | `sfp1` | `10.14-RB-LAMBDA` | três vizinhos na mesma porta: segmento (RD-18) |
| 3 | `sfp-sfpplus2` | `bridge1/sfp-sfpplus1` | `sfp-sfpplus1` | `9.2-RB-POP-BETA` | prefixo antigo no nome (RD-01) |
| 4 | `VLAN803-PTP-BETA` | `vlan803` | `vlan803` | `9.2-RB-POP-BETA` | o mesmo vizinho na porta e na VLAN (RD-11.4) |
| 5 | `ether1` | ausente → nula | nula | `NOBREAK SALA 2` | identidade com espaço; sem porta remota |

As cinco primeiras linhas repetem o que o walk LLDP do host 101 traz na amostra.

## MikroTik: VLANs

Uma linha por VLAN: número, marcas opcionais (`R` ativa, `X` desativada, `D` dinâmica, ou nenhuma), depois os pares `chave=valor`, com as mesmas regras de cima.

- **Id:** `vlan-id`, nunca o número que aparece no nome.
- **Nome:** `name`.
- **Interface-mãe:** `interface` (RD-11.1).
- As marcas não mudam a extração: VLAN desativada continua tendo mãe.

| Linha | Id | Nome | Interface-mãe | Para que serve o caso |
|---|---|---|---|---|
| 0 | 803 | `VLAN803-PTP-BETA` | `sfp-sfpplus2` | o aninhamento que o gabarito espera no host 101 |
| 1 | 710 | `vlan710` | `sfp-sfpplus2` | `comment=PTP OSPF BETA`, com espaços, antes do nome |
| 2 | 999 | `vlan-teste` | `ether1` | marca `X` |
| 3 | 50 | `GERENCIA` | `bridge1` | sem marca; nome sem número; a mãe é uma bridge |

## Huawei: vizinhos

Tabela com uma linha de cabeçalho. **A ordem das colunas muda conforme a linha do produto**: leia pelo cabeçalho, não pela posição.

| Arquivo | Cabeçalho |
|---|---|
| `huawei-vizinhos.txt` | `Local Intf`, `Neighbor Dev`, `Neighbor Intf`, `Exptime(s)` |
| `huawei-vizinhos-colunas-trocadas.txt` | `Local Interface`, `Exptime(s)`, `Neighbor Interface`, `Neighbor Device`, e uma linha de traços |
| `huawei-vizinhos-medido.txt` | o mesmo de `huawei-vizinhos.txt`, depois da linha de eco com o prompt |

- **Porta local:** coluna `Local Int…`. Vem abreviada: `GE0/0/9` é `GigabitEthernet0/0/9` e `XGE0/0/2` é `XGigabitEthernet0/0/2`; `10GE`, `40GE`, `100GE` e `Eth-Trunk` já são o nome completo. As classes são as da RD-07.
- **Porta remota:** coluna `Neighbor Int…`, como o vizinho anuncia. Passa pela RD-05.
- **Identidade:** coluna `Neighbor Dev…`.
- Linha em branco, linha de traços e qualquer linha antes do cabeçalho não são vizinho. O eco do comando com o prompt, na amostra medida, é uma dessas.
- As colunas são separadas por espaços, não por posição fixa. Nas duas amostras escritas a partir do manual, o nome comprido empurra a coluna seguinte (primeira linha de cada uma). **No equipamento medido ele não empurra: é cortado.**
- **Valor cortado (medido).** O que não cabe na coluna termina em `...`. Do nome do vizinho sobram 21 caracteres; da porta remota, 22. O leitor entrega só a parte visível e marca o campo como cortado (`Vizinho.nome_cortado`, `Vizinho.remota_cortada`); as reticências nunca saem como parte do nome. Quem casa a parte visível com host e com porta é o funil (RD-02 e RD-05).
- Linha com a **porta local** cortada não é lida: não dá para saber de que porta ela fala. Esse caso não foi visto no equipamento.
- Linha que não tem exatamente quatro campos não é interpretada. É o que acontece com nome de vizinho que tem espaço.

`huawei-vizinhos.txt`:

| Linha | Porta local | Nome completo | Porta remota, como veio | Depois da RD-05 | Identidade |
|---|---|---|---|---|---|
| 1 | `100GE0/0/1` | `100GE0/0/1` | `ten-gigabit-ethernet-1/1/1` | igual | `SWT-DELTA` |
| 2 | `GE0/0/9` | `GigabitEthernet0/0/9` | `ether1` | igual | `RouterOS` |
| 3 | `GE0/0/9` | `GigabitEthernet0/0/9` | `eth0` | igual | `aldeia-ficticia` |
| 4 | `XGE0/0/2` | `XGigabitEthernet0/0/2` | `bridge1/sfp-sfpplus4` | `sfp-sfpplus4` | `9.2-RB-POP-BETA` |

A linha 1 é a ligação 103 ↔ 104 do gabarito, vista pelo membro do LAG. As linhas 2 e 3 dividem a mesma porta (RD-18).

`huawei-vizinhos-colunas-trocadas.txt`:

| Linha | Porta local | Porta remota | Identidade |
|---|---|---|---|
| 1 | `100GE1/0/1` | `ten-gigabit-ethernet-1/1/1` | `SWT-DELTA` |
| 2 | `10GE1/0/9` | `ether1` | `RouterOS` |

`huawei-vizinhos-medido.txt`, as quatro linhas iguais a não ser pela porta local:

| Linha | Porta local | Identidade, como veio | Parte visível | Porta remota, como veio | Parte visível |
|---|---|---|---|---|---|
| 1 a 4 | `100GE0/0/1` a `100GE0/0/4` | `10.4.250-SWT-DELTA-NO...` | `10.4.250-SWT-DELTA-NO`, cortada | `hundred-gigabit-ethern...` | `hundred-gigabit-ethern`, cortada |

O host que respondeu é o `10.3-SWT-POP-GAMA` do prompt. Os nomes não estão na `zabbix-amostra.json`: os testes montam uma rede pequena com eles (`test_ssh.py`, `medida`).

- **O mesmo vizinho em quatro portas** são quatro cabos, ou um LAG de quatro membros (RD-08). Não é segmento: segmento é uma porta com vários vizinhos (RD-18). Não é conflito: as quatro portas apontam para o mesmo host (RD-17).
- O nome anunciado tem prefixo numérico próprio, diferente do prefixo do equipamento local, e pode ser o antigo (RD-01): a parte visível casa também pelo começo do núcleo.
- A porta remota cortada perde justamente o número do fim. Com quatro portas `hundred-gigabit-ethernet-…` no vizinho, nenhuma é a única que começa pela parte visível, e a ligação sai sem porta remota.

## Datacom: vizinhos

**Não escreva leitor para esta amostra.** O comando e o formato do DmOS são a lacuna aberta do `requirements.md`; a tabela do arquivo é um palpite com cara de DmOS.

O que se espera dela: nenhum leitor (MikroTik ou Huawei) extrai vizinho, e o host cai no degrau `formato_desconhecido` (RF-05). Quando a bancada trouxer a saída real, este arquivo é trocado e o leitor nasce com ela.

## Para a bancada conferir

Colher a saída em **um** equipamento de cada tipo, trocar nomes e IPs pelos da amostra e substituir o arquivo.

| Item | Dúvida |
|---|---|
| MikroTik, vizinhos | em porta de bridge, a ordem é mesmo `porta,bridge`? Há linha de `Flags:` no modo `terse`? Propriedade vazia some ou vem como `chave=`? Vizinho visto só por LLDP traz `interface-name`? |
| MikroTik, VLANs | o comentário vem como `comment=` na mesma linha? |
| Huawei, **medido em 2026-12-23** em um switch | o cabeçalho é `Local Intf`, `Neighbor Dev`, `Neighbor Intf`, `Exptime(s)`; nome comprido é **cortado** e termina em `...` (21 caracteres visíveis no nome, 22 na porta remota); a primeira linha copiada é o eco do comando com o prompt; em quatro linhas de saída não houve `---- More ----` |
| Huawei, ainda em aberto | o item do Zabbix traz a linha de eco, ou ela só aparece em sessão de terminal? Saída longa para em `---- More ----`? Nome com 22 a 24 caracteres sai inteiro? A porta local chega a ser cortada? Nome com espaço aparece, e como? Algum equipamento desta rede usa o outro cabeçalho (`Local Interface`, `Exptime(s)`, …), e com que larguras? Como é a saída de `display lldp neighbor`, a forma longa, que não corta? |
| Huawei e Datacom | o equipamento aceita o comando em canal `exec`, sem terminal? |
| Datacom | o formato inteiro de `show lldp neighbors detail` |
