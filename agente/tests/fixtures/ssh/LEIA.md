# Amostras de saída SSH

Saídas **fictícias** dos comandos que o template `TV Vizinhança por SSH` roda. São o contrato entre o template e os leitores de `agente/coleta.py` (feature 004, T002 e T004). Nomes vêm da `zabbix-amostra.json`; IPs são de documentação (RFC 5737); MACs são `02:…`.

As amostras foram escritas como se viessem dos hosts 101 (MikroTik), 103 (Huawei) e 104 (Datacom) da amostra, mas **não estão ligadas a ela**. Colocá-las como item em `zabbix-amostra.json` muda o gabarito.

| Arquivo | Sistema | Comando | Item | Formato |
|---|---|---|---|---|
| `mikrotik-vizinhos.txt` | MikroTik RouterOS 7 | `/ip neighbor print terse` | `ssh.run[tv.ssh.vizinhos,…]` | nomes das propriedades conferidos no manual; ordem e detalhes a conferir |
| `mikrotik-vlans.txt` | MikroTik RouterOS 7 | `/interface vlan print terse` | `ssh.run[tv.ssh.vlans,…]` | idem |
| `huawei-vizinhos.txt` | Huawei VRP (linha S) | `display lldp neighbor brief` | `ssh.run[tv.ssh.vizinhos,…]` | cabeçalho conferido no manual; larguras a conferir |
| `huawei-vizinhos-colunas-trocadas.txt` | Huawei VRP (linha CloudEngine) | `display lldp neighbor brief` | `ssh.run[tv.ssh.vizinhos,…]` | de memória do manual; **a conferir** |
| `datacom-vizinhos.txt` | Datacom DmOS | `show lldp neighbors` | `ssh.run[tv.ssh.vizinhos,…]` | **suposto, não confirmado** |

Nenhuma delas foi colhida em equipamento. O que a bancada precisa conferir está no fim.

## O que chega ao agente

- O Zabbix roda o comando em canal `exec`, sem terminal: não há prompt, eco do comando nem paginação. Vem só a saída.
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

- **Porta local:** coluna `Local Int…`. Vem abreviada: `GE0/0/9` é `GigabitEthernet0/0/9` e `XGE0/0/2` é `XGigabitEthernet0/0/2`; `10GE`, `40GE`, `100GE` e `Eth-Trunk` já são o nome completo. As classes são as da RD-07.
- **Porta remota:** coluna `Neighbor Int…`, como o vizinho anuncia. Passa pela RD-05.
- **Identidade:** coluna `Neighbor Dev…`.
- Linha em branco, linha de traços e qualquer linha antes do cabeçalho não são vizinho.
- Nome comprido empurra a coluna seguinte (primeira linha das duas amostras): corte por espaços, não por posição fixa.
- Linha que não tem exatamente quatro campos não é interpretada. Não há esse caso nas amostras.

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

## Datacom: vizinhos

**Não escreva leitor para esta amostra.** O comando e o formato do DmOS são a lacuna aberta do `requirements.md`; a tabela do arquivo é um palpite com cara de DmOS.

O que se espera dela: nenhum leitor (MikroTik ou Huawei) extrai vizinho, e o host cai no degrau `formato_desconhecido` (RF-05). Quando a bancada trouxer a saída real, este arquivo é trocado e o leitor nasce com ela.

## Para a bancada conferir

Colher a saída em **um** equipamento de cada tipo, trocar nomes e IPs pelos da amostra e substituir o arquivo.

| Item | Dúvida |
|---|---|
| MikroTik, vizinhos | em porta de bridge, a ordem é mesmo `porta,bridge`? Há linha de `Flags:` no modo `terse`? Propriedade vazia some ou vem como `chave=`? Vizinho visto só por LLDP traz `interface-name`? |
| MikroTik, VLANs | o comentário vem como `comment=` na mesma linha? |
| Huawei | qual dos dois cabeçalhos o equipamento usa; nome comprido empurra a coluna ou é cortado; nome com espaço aparece? A saída vem inteira ou para em `---- More ----`? |
| Huawei e Datacom | o equipamento aceita o comando em canal `exec`, sem terminal? |
| Datacom | o comando (`show lldp neighbors`?) e o formato inteiro |
