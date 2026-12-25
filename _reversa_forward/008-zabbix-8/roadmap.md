# Roadmap: Zabbix 8.0

> Identificador: `008-zabbix-8`
> Data: `2026-12-24`
> Requirements: `_reversa_forward/008-zabbix-8/requirements.md`

## 1. Resumo da abordagem

Um código só. A diferença entre as versões é tratada onde o dado entra (`agente/zabbix.py`, `TopologiaVivaDados::buscar`), para o resto não saber em que versão está. Nada pergunta a versão do servidor: vale o que chegou.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | O walk não suportado com `No Such …` volta à forma do 7.0 (texto vazio) logo na leitura. Com a interface SNMP do item respondendo, o erro é de agora, e conta-se uma coleta a cada hora; senão fica a hora antiga. O valor que um vazio desmentiu não volta com outro erro | conserta de uma vez a escada, o OSPF e o BGP congelados e a memória. Decide item a item: o proxy que coleta pode ser de outra versão | passo de pré-processamento nos templates: seis passos, nova importação na produção, e não cobre o piloto nem os itens `nt.*`; tratar em cada leitor, que mudaria o 7.0 na falha parcial de SNMP | 🟢 |
| D-02 | Proxy que mede host e não veio em `proxy.get` vira aviso no log, só com a contagem | no 8.0 a falta é calada, e o mapa perde a causa do host cego | exigir Super Admin | 🟢 |
| D-03 | Nome de proxy sem permissão vira `proxy sem acesso`, no PHP; na mesa, quem não é Super Admin lê `Proxy` | é o que o 8.0 faz nas telas dele; no 7.0 todos têm acesso, e no mapa nada muda | mandar a lista de proxies do usuário ao agente, o que mudaria o contrato da mesa | 🟢 |
| D-04 | Letra de sistema no desenho | a do 8.0 é baixada, e o Cytoscape mede o nome uma vez só: na primeira visita, 17 de 17 nomes saíam cortados | esperar a fonte antes de desenhar | 🟢 |
| D-05 | Tema "Dark blue" do 8.0: só os três fundos mudam | o resto da paleta escura já dá contraste | paleta própria | 🟡 |
| D-06 | O ambiente de teste sobe nas duas versões, lado a lado, pelo mesmo arquivo | repetir o mesmo roteiro nas duas é o teste | dois arquivos | 🟢 |
| D-07 | Os equipamentos do roteiro são um servidor SNMP de mentira, em Python puro, em que a comunidade escolhe o arquivo com o walk | o Zabbix coleta de verdade, pelos nossos templates, sem baixar nada; trocar a comunidade troca o equipamento | `snmpd` com MIB montada: mais uma imagem, e não emudece no meio da tabela | 🟢 |
| D-08 | Se nenhum host mostra template, o agente avisa no log | o Zabbix esconde o template de quem não tem leitura no grupo dele, nas duas versões, e a escada perde o fabricante sem dizer por quê | exigir Super Admin | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| Proxy 7.0 com servidor 8.0 grava o walk vazio como o 7.0 | nenhum: o agente aceita os dois jeitos ao mesmo tempo, item a item. Não foi visto rodando |

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| Migração por pacote apaga o endereço e o token do agente | alto | médio | `docs/ZABBIX8.md`, passo 5 |
| Host no proxy errado e servidor derrubado ao mudar host de grupo de proxies ou de nome (ZBX-28376) | alto | baixo | mínimo 8.0.1; no 7.0, 7.0.33 |

## 10. Critério de pronto

- [X] os testes sem rede passam, com os casos do 8.0
- [X] o roteiro da 003, 004 e 006 passa no 8.0 e no 7.0, com Super Admin e com o usuário restrito, e a tela foi vista nos temas do 8.0
- [X] os templates importam no 8.0, e os equipamentos simulados chegam aos mesmos degraus nas duas versões

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial, depois da comparação das duas versões na fonte oficial | reversa |
| 2026-12-24 | D-01 refeita, D-07 e D-08, depois de rodar em um 8.0.1 | bancada |
