# Requirements: Zabbix 8.0

> Identificador: `008-zabbix-8`
> Data: `2026-12-24`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

A Topologia Viva passa a funcionar no Zabbix 7.0, onde está a produção, e no 8.0, com o mesmo código. Compatibilidade com o 8.0 é parte da missão do projeto, definida pelo mantenedor em 2026-12-24.

## 2. Contexto a partir do legado

| Fonte | Trecho relevante | Confidência |
|---|---|---|
| `README.md` | o projeto de base declara 7.0, 7.4 e 8.0, conferido no 8.0.0rc1 | 🟡 |
| Docker Hub, imagens oficiais | 8.0.0 de 2026-11-05 e 8.0.1 de 2026-12-22 | 🟢 |
| `BANCADA.md`, perguntas da escrita | a partir do 7.4 o walk sem resultado deixa de gravar texto vazio e o item fica não suportado (ZBX-25984) | 🟢 |
| manuais e código oficiais do 7.0 e do 8.0 | comparados em 2026-12-24, resumo em `docs/ZABBIX8.md` | 🟢 |

O que nasceu neste fork (páginas `topologia.viva.*`, agente e templates) tinha sido testado só no 7.0. Desde 2026-12-24 o mesmo roteiro passa no 7.0.33 e no 8.0.1.

## 4. Regras de negócio

As `RD-nn` de `_reversa_sdd/domain.md`. A RD-19 ("vazio não é sem vizinho") tem de valer também quando o 8.0 marca o walk vazio como não suportado.

## 5. Requisitos Funcionais

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Página, dossiê, escada, mesa e configuração do agente iguais no 7.0 e no 8.0 | Must | o roteiro da 003, 004 e 006 passa nos dois, com usuário restrito (`conferir_zabbix.py`); os temas foram vistos à mão | 🟢 |
| RF-02 | O agente lê a API do 8.0 com os mesmos cinco métodos e o mesmo papel de usuário | Must | a mesma rede fictícia dá o mesmo resultado lida do 7.0 e do 8.0 (`conferir_coleta.py`) | 🟢 |
| RF-03 | Os templates importam no 8.0 e coletam | Must | os 14 arquivos importam em um Zabbix recém-instalado, e os equipamentos simulados coletam em SNMPv1 e v2c | 🟢 |
| RF-04 | A escada entende o walk vazio do 8.0 | Must | equipamento com a MIB escondida chega a `liberar_mib` nas duas versões | 🟢 |
| RF-05 | O ambiente de teste sobe nas duas versões, lado a lado | Must | `docker-compose.teste.yml` com e sem `zabbix8.env` | 🟢 |
| RF-06 | Nada do 7.0 se perde | Must | os testes e o roteiro do 7.0 continuam passando | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Justificativa | Confidência |
|---|---|---|---|
| Versão mínima | 8.0.1; no 7.0, 7.0.33 para quem usa grupo de proxies | ZBX-28376: host no proxy errado e servidor derrubado | 🟢 |
| Manutenção | um código só; diferença de versão só onde o Zabbix obriga, e em um lugar | a produção migra um dia sem trocar de módulo | 🟢 |

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial | reversa |
| 2026-12-24 | RF-01 a RF-04 confirmados em um 8.0.1 de teste | bancada |
