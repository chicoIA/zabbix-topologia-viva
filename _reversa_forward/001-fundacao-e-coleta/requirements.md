# Requirements: Fundação e coleta

> Identificador: `001-fundacao-e-coleta`
> Data: `2026-12-22`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

O container sobe, lê o Zabbix em modo somente leitura e transforma itens crus em hosts, portas e VLANs limpos. Também entrega o comando único de publicação, para que cada feature seguinte já saia versionada.

## 2. Contexto a partir do legado

| Fonte | Trecho relevante | Confidência |
|---|---|---|
| `_reversa_sdd/architecture.md#2` | divisão agente, PHP, mapa e mesa | 🟢 |
| `_reversa_sdd/domain.md` RD-04 a RD-12 | normalização de portas e VLANs | 🟢 |
| `deploy.sh`, `release.yml` | ZIPs do módulo saem ao publicar uma release | 🟢 |

## 3. Personas e cenários de uso

| Persona | Objetivo | Cenário-chave |
|---|---|---|
| Mantenedor | instalar e evoluir sozinho | sobe o container e publica versões |
| Agente | ter dados limpos | lê cerca de 1.400 hosts e 30 mil itens a cada ciclo |

## 4. Regras de negócio

Valem as regras `RD-nn` de `_reversa_sdd/domain.md`, citadas em cada requisito.

## 5. Requisitos Funcionais

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Configurar só por variáveis de ambiente (tabela no roadmap) | Must | faltando `ZABBIX_URL`, `ZABBIX_TOKEN` ou `AGENTE_TOKEN`, o processo sai com código 2 e diz qual falta | 🟢 |
| RF-02 | Ler hosts, interfaces, tags, templates, proxies, mapas e itens de vizinhança | Must | contra a amostra: 14 hosts, 33 itens, 1 mapa, 2 proxies | 🟢 |
| RF-03 | Só chamar métodos `*.get` e `apiinfo.version` | Must | teste: o cliente recusa qualquer outro método antes da rede | 🟢 |
| RF-04 | Normalizar porta, descrição, LAG e VLAN (RD-04 a RD-10) | Must | casos da seção 7 passam | 🟢 |
| RF-05 | Dois ritmos: estrutura a cada 15 min, estado a cada 60 s | Must | o ciclo de estado pede só `icmpping`, status de porta, problemas e proxies | 🟢 |
| RF-06 | Falha do Zabbix mantém a última leitura boa | Must | com a API fora, `/saude` envelhece, e o processo não morre | 🟢 |
| RF-07 | `GET /saude` | Must | conforme `http-agente.md` | 🟢 |
| RF-08 | `scripts/ship.sh "<mensagem>" [minor]` publica tudo | Must | um comando gera commit, versão, notas, push, tag e release `latest` | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Justificativa | Confidência |
|---|---|---|---|
| Desempenho | leitura completa em até 60 s; uma chamada por vez; `item.get` em lotes de 200 hosts | o Zabbix de produção não pode sentir o agente | 🟡 |
| Segurança | container sem root, raiz somente leitura, volume só em `/dados`; token nunca em log | imagem pública | 🟢 |
| Dependências | zero: só a biblioteca padrão do Python 3.12 | princípio VI | 🟢 |

## 7. Critérios de Aceitação

```gherkin
Cenário: porta remota de MikroTik
  Dado o anúncio "bridge1/sfp-sfpplus1"
  Então a porta é "sfp-sfpplus1"

Cenário: porta que contém barra
  Dado o anúncio "ten-gigabit-ethernet-1/1/1"
  Então a porta continua "ten-gigabit-ethernet-1/1/1"

Cenário: descrição com parênteses
  Dado o item "Interface X-928 (CORE-1 (RESERVA-(Y))) (status)" com chave "snmp.net.status.if[X-928]"
  Então a interface é "X-928" e a descrição é "CORE-1 (RESERVA-(Y))"

Cenário: nome em hexadecimal
  Dado o nome "41 6E 74 C3 B4 6E 69 6F"
  Então o texto é "Antônio"

Cenário: tentativa de escrita
  Quando o código chama "host.update"
  Então ocorre erro local e nada vai para a rede
```

## 8. Prioridade MoSCoW

Ver a coluna Prioridade da seção 5.

## 9. Esclarecimentos

> Entrevista única feita com o mantenedor em 2026-12-22. As decisões estão em `CLAUDE.md` e no `roadmap.md`.

## 10. Lacunas

Nenhuma lacuna bloqueante.

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
