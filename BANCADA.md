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

## Devoluções

| Feature | O que falhou, com o passo para repetir | Situação |
|---|---|---|
