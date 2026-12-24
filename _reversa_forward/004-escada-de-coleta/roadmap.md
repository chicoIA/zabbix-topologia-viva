# Roadmap: Escada de coleta

> Identificador: `004-escada-de-coleta`
> Data: `2026-12-22`
> Requirements: `_reversa_forward/004-escada-de-coleta/requirements.md`

## 1. Resumo da abordagem

Uma função classifica, os templates coletam (três de SNMP, por fabricante, e um de SSH) e um leitor converte saída SSH em provas. O agente **não** abre SSH: quem coleta é o Zabbix, com as credenciais dele, pelo proxy certo. Isso mantém o agente sem senha de equipamento.

## 2. Princípios aplicados

Todos os de `.reversa/principles.md`. Nenhum conflito.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | SSH pelo item nativo `ssh.run[...]` | pedido do mantenedor; reaproveita proxies e macros secretas | SSH a partir do agente | 🟢 |
| D-02 | Chaves `tv.lldp.rem.walk`, `tv.lldp.loc.walk`, `tv.ip.walk`, `tv.if.walk`, `ssh.run[tv.ssh.vizinhos,…]`, `ssh.run[tv.ssh.vlans,…]` | as duas primeiras já rodam no piloto; as de IP e de interface são de 2026-12-24 (RD-14, `rede`) | reusar `nt.lldp.walk` | 🟢 |
| D-03 | Grupo próprio `Templates/Topologia Viva`, uuid `31dca0a061514a41a855a10c080060ae` | o grupo `Templates/Network devices` tem um uuid no Zabbix de fábrica e outro nos templates herdados, e o portão `ci:templates` exige um só por nome | reusar o grupo herdado | 🟢 |
| D-04 | Fabricante pelo nome do template vinculado e por `sysDescr`, se houver | já está nos dados | consulta nova | 🟡 |
| D-05 | Um template SNMP por fabricante, em um arquivo só, com as mesmas chaves | passar do fim da MIB derruba o item em SNMPv1 e pode calar equipamento; medido em 2026-12-24 no Zabbix 7.0 com equipamento simulado, e há equipamentos que respondem em v1 | um template que pergunta tudo a todos (a primeira versão) | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| Liberar a MIB LLDP no Huawei exige incluir o ramo `1.0.8802` na visão SNMP | a recomendação aponta o caminho errado; confirmar em um equipamento antes de publicar o texto |

## 5. Delta arquitetural

| Componente | Tipo de mudança | Resumo |
|---|---|---|
| `agente/coleta.py` | componente-novo | classificação e leitura SSH |
| `templates/tv_vizinhanca_snmp.yaml`, `tv_vizinhanca_ssh.yaml` | componente-novo | coleta |

### Os degraus

| Degrau | Condição | O que a tela diz |
|---|---|---|
| `aplicar_snmp` | SNMP disponível e sem item LLDP | vincular `TV Vizinhança por SNMP`, ou o do fabricante (D-05) |
| `liberar_mib` | item LLDP com 2 coletas (`lastclock` distintos) seguidas vazias | ligar LLDP no equipamento ou liberar a MIB LLDP na visão SNMP |
| `outra_ponta` | as mesmas 2 coletas vazias, com portas no item das portas locais: a MIB está visível | ligar o LLDP na outra ponta; nasceu da medição de 2026-12-24 em um Datacom |
| `roteador` | rádio com template airOS e nenhuma ligação além da gerência | vincular o template de SNMP do fabricante no equipamento da torre: o rádio não publica vizinhança por SNMP |
| `ssh` | fabricante conhecido e: SNMP indisponível, ou host com a tag `tv:sem-lldp-snmp` (é assim que a pessoa diz que a MIB não será liberada) | vincular `TV Vizinhança por SSH` e preencher as macros |
| `formato_desconhecido` | SSH coletado e não interpretado | aguardar o investigador ou informar o formato |
| `aguardar_coleta` | o template de SNMP ou de SSH já está vinculado e a coleta ainda não trouxe nada | aguardar a próxima coleta e conferir o item no Zabbix; nasceu na revisão, para a escada não mandar vincular o que já está vinculado |
| `tag` | só ping ou web, sem fabricante | declarar com `nt:uplink=<host>:<porta>` |
| `cego` | proxy fora | resolver o proxy antes de tudo |

### Resultado do piloto (referência)

| Fabricante | Hosts | Resultado |
|---|---|---|
| MikroTik | 2 | tabela remota e local completas; índice local é o de `lldpLocPortId` |
| Huawei | 1 | sucesso com texto vazio nos dois walks |
| Datacom | 2 | sucesso com texto vazio nos dois walks |

Formato real do walk, por linha: `.1.0.8802.1.1.2.1.4.1.1.9.<TimeMark>.<PortaLocal>.<Índice> = STRING: "<valor>"`. Valor vazio vem como `= ""`, sem `STRING:`.

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| Equipamento bloquear conta por tentativas SSH | alto | baixo | testar em um host antes de vincular em lote; o texto do degrau avisa |
| Template de piloto e definitivo com a mesma chave no mesmo host | médio | alto | desvincular e limpar `TV Piloto Vizinhanca LLDP by SNMP` antes; está em `COMECE-AQUI.md` |

## 10. Critério de pronto

Quem escreve entrega com os testes que rodam sem rede. O que exige Zabbix, Docker, navegador, Thinker ou publicação é conferido na bancada (`BANCADA.md`).

- [ ] os quatro templates, em dois arquivos, importam sem erro em um 7.0 limpo
- [x] todo host sem prova medida tem degrau

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
