# Requirements: Escada de coleta

> Identificador: `004-escada-de-coleta`
> Data: `2026-12-22`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

Quando falta LLDP, o sistema não desiste: aponta, host a host, qual é o próximo meio de descobrir o vizinho e entrega os templates prontos, por SNMP e por SSH.

## 2. Contexto a partir do legado

| Fonte | Trecho relevante | Confidência |
|---|---|---|
| `_reversa_sdd/domain.md` RD-19 | vazio não é sem vizinho | 🟢 |
| `templates/nt_lldp_snmp_template.yaml` | template LLDP herdado | 🟢 |
| Piloto de 2026-12-22 | MikroTik respondeu; Huawei e Datacom vieram vazios | 🟢 |

## 3. Personas e cenários de uso

| Persona | Objetivo | Cenário-chave |
|---|---|---|
| Engenheiro de rede | aumentar a cobertura | quer a lista do que fazer, em lotes por fabricante |
| Mantenedor | instalar e evoluir sozinho | sobe o container e publica versões |

## 4. Regras de negócio

Valem as regras `RD-nn` de `_reversa_sdd/domain.md`, citadas em cada requisito.

## 5. Requisitos Funcionais

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Classificar cada host em um degrau (tabela no roadmap) | Must | todo host sem `lldp`, `cdp`, `ssh` ou `radio` tem degrau e motivo; o do degrau `tag`, que é o último, sai da escada quando declara o vizinho ou quando a rede IP de um roteador ou uma VLAN (RD-18) diz onde ele está; o rádio airOS só entra (`roteador`) se não tiver vizinho nenhum | 🟢 |
| RF-02 | Template `TV Vizinhança por SNMP`: LLDP remoto e local, IPs do equipamento e nome das interfaces, em quatro walks por hora. MikroTik e Datacom têm o próprio, com as mesmas chaves | Must | os três importam em 7.0; mesmas chaves do piloto; nenhum pedido sai da MIB do fabricante (no Datacom a LLDP-V2-MIB é a última: SNMPv2c ou v3) | 🟢 |
| RF-03 | Template `TV Vizinhança por SSH` para Huawei VRP, MikroTik RouterOS e Datacom DmOS | Must | credenciais só em macros secretas; um item por comando | 🟡 |
| RF-04 | Ler a saída SSH de MikroTik e Huawei por regra | Must | testes com saídas fictícias | 🟡 |
| RF-05 | Saída SSH de formato desconhecido vai para o investigador (feature 005) | Should | sem IA, fica como degrau `formato_desconhecido` | 🟢 |
| RF-06 | Porta-mãe de VLAN por SSH no MikroTik (RD-11.1) | Should | `/interface vlan print terse` resolve | 🟢 |
| RF-07 | Mostrar os degraus na página, agrupados por ação e fabricante, com copiar lista | Must | só Super Admin | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Justificativa | Confidência |
|---|---|---|---|
| Segurança | usuário SSH de leitura; o template não traz senha nem comando de configuração | produção | 🟢 |
| Carga | SSH a cada 6 h | sessão SSH pesa em CPU de equipamento pequeno | 🟡 |

## 7. Critérios de Aceitação

```gherkin
Cenário: SNMP responde e LLDP vem vazio em um Huawei
  Então o degrau é "liberar_mib"
  E o texto explica as duas causas possíveis: LLDP desligado ou MIB fora da visão SNMP

Cenário: host só com ping
  Então o degrau é "ssh" se o fabricante for conhecido, senão "tag"

Cenário: rádio já ligado por "sinal[...]"
  Então ele não aparece na escada

Cenário: saída de "/ip neighbor print terse"
  Então cada vizinho vira prova "ssh" com porta local, porta remota e identidade
```

## 8. Prioridade MoSCoW

Ver a coluna Prioridade da seção 5.

## 9. Esclarecimentos

> Entrevista única feita com o mantenedor em 2026-12-22. As decisões estão em `CLAUDE.md` e no `roadmap.md`.

## 10. Lacunas

- 🔴 Comando e formato exatos do LLDP no Datacom DmOS, e se o DmOS expõe a MIB LLDP em outro ramo. Descobrir no equipamento, com o mantenedor.
- 🟡 Se `ssh.run` do Zabbix conversa bem com VRP e DmOS, que nem sempre aceitam comando sem terminal.

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-23 | RF-01: o aceite passa a citar `radio` (cenário do rádio, seção 7) e a saída do degrau `tag` | agente-python |
| 2026-12-24 | RF-01 e RF-02: rádio airOS tem degrau próprio, `roteador`, porque não publica vizinhança; o template ganha a tabela de IPs e o nome das interfaces (RD-14, `rede`) | escrita |
