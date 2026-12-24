# Roadmap: Zabbix 8.0

> Identificador: `008-zabbix-8`
> Data: `2026-12-24`
> Requirements: `_reversa_forward/008-zabbix-8/requirements.md`

## 1. Resumo da abordagem

Um código só. A diferença entre as versões é tratada onde o dado entra (`agente/zabbix.py`, `TopologiaVivaDados::buscar`), para o resto não saber em que versão está. Nada pergunta a versão do servidor: vale o que chegou.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | O walk não suportado com `No Such …` volta à forma do 7.0 (texto vazio) logo na leitura; a coleta conta uma por hora cheia | conserta de uma vez a escada, o OSPF e o BGP congelados e a memória. Decide item a item: o proxy que coleta pode ser de outra versão | passo de pré-processamento nos templates: seis passos, nova importação na produção, e não cobre o piloto nem os itens `nt.*`; tratar em cada leitor, que mudaria o 7.0 na falha parcial de SNMP | 🟢 |
| D-02 | Proxy que mede host e não veio em `proxy.get` vira aviso no log, só com a contagem | no 8.0 a falta é calada, e o mapa perde a causa do host cego | exigir Super Admin | 🟢 |
| D-03 | Nome de proxy sem permissão vira `proxy sem acesso`, no PHP; na mesa, quem não é Super Admin lê `Proxy` | é o que o 8.0 faz nas telas dele; no 7.0 todos têm acesso, e no mapa nada muda | mandar a lista de proxies do usuário ao agente, o que mudaria o contrato da mesa | 🟢 |
| D-04 | Letra de sistema no desenho | a do 8.0 é baixada, e o Cytoscape mede o nome uma vez só: na primeira visita, 17 de 17 nomes saíam cortados | esperar a fonte antes de desenhar | 🟢 |
| D-05 | Tema "Dark blue" do 8.0: só os três fundos mudam | o resto da paleta escura já dá contraste | paleta própria | 🟡 |
| D-06 | O ambiente de teste sobe nas duas versões, lado a lado, pelo mesmo arquivo | repetir o mesmo roteiro nas duas é o teste | dois arquivos | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| O que os manuais e o código do 8.0 dizem é o que o servidor faz | os consertos foram simulados, não vistos em um 8.0: a T006 confere |

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| Migração por pacote apaga o endereço e o token do agente | alto | médio | `docs/ZABBIX8.md`, passo 5 |
| Host no proxy errado e servidor derrubado ao mudar host de grupo de proxies ou de nome (ZBX-28376) | alto | baixo | mínimo 8.0.1; no 7.0, 7.0.33 |

## 10. Critério de pronto

- [X] os testes sem rede passam, com os casos do 8.0
- [ ] o roteiro da 003, 004 e 006 passa no 8.0 e no 7.0, em Blue, Dark e Dark blue, com Super Admin e com o usuário restrito
- [ ] os templates importam no 8.0, e os equipamentos simulados chegam aos mesmos degraus nas duas versões

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial, depois da comparação das duas versões na fonte oficial | reversa |
