# Roadmap da 015

## 1. Decisões

| ID | Decisão | Por quê |
|---|---|---|
| D-01 | Quem lê o histórico é o módulo, pela API do Zabbix, com a sessão de quem olha. O agente só diz as associações e as visões do equipamento | a permissão é a do próprio Zabbix, e o agente não vira um segundo banco de séries |
| D-02 | A busca é por evidência (RD-38), e a nota decide entre dois itens que servem | o pedido é não depender de template |
| D-03 | Até 48 h, histórico; acima, ou sem histórico, tendências (1 h). O PHP resume em até 800 trechos, com média e pico | API pública, igual no 7.0 e no 8.0; o gerente interno do Zabbix faz o mesmo, mas muda entre versões |
| D-04 | Erros em barras na base do gráfico, com o total por extenso. Sem segundo eixo | duas escalas no mesmo eixo mentem |
| D-05 | SVG escrito à mão, sem biblioteca | são duas linhas e umas barras; o módulo não ganha dependência |
| D-06 | A associação é mais uma definição de pessoa (RD-36): mesma tabela, rascunho, diário e Desfazer | o caminho já existe, para o painel, a IA e o MCP |
| D-07 | Guarda-se a chave do item, e não o id | o item de descoberta pode ser recriado com outro id |
| D-08 | O estado das janelas vive na memória da página, por ligação, e morre com o dossiê | RF-05 |

## 2. Contrato

`topologia.viva.trafego` (PHP, GET), qualquer usuário do Zabbix, com os itens que ele enxerga:

- `host` (hostid), `porta` (nome, até 255), `de`, `ate` (epoch) e `pontos` (50 a 800, padrão 300) →

```json
{"itens": {"entrada": {"nome": "…", "chave": "…", "associado": false}, "saida": {}, "erros_entrada": {}, "erros_saida": {}},
 "velocidade": 10000000000, "de": 0, "ate": 0, "passo": 60, "lacuna": 600, "fonte": "historico",
 "pontos": [[clock, entrada, saida, pico_entrada, pico_saida, erros_entrada, erros_saida]],
 "erros": {"entrada": 0, "saida": 0}}
```

  Tráfego em bit/s; erro em número de erros no trecho. `null` é "sem dado". Sem entrada nem saída, `itens` vem vazio e não há `pontos`.
- `host`, `porta` e `procurar` (texto, até 128) → `{"achados": [{"nome", "chave", "unidade"}]}`, até 50 itens numéricos. Serve a quem associa.
- Falha: `{"erro","detalhe"}`, como em `topologia.viva.dados`.

`GET /api/v1/trafego?host=&porta=` (agente, token do módulo) → `{"hosts": ["…"], "itens": {"entrada": "chave"}, "modelos": [{"papel": "entrada", "chave": "foo.rx[{porta}]"}]}`. `hosts` são as visões do equipamento (RD-02). Agente antigo, ou fora do ar: o módulo segue só com o host pedido.

Ações da conversa e do MCP:

- `associar_item`: `host`, `porta` e ao menos um de `entrada`, `saida`, `erros_entrada`, `erros_saida` (chave de item, até 1.024). Vai para o rascunho. O papel que não vier fica como está.
- `procurar_itens`: `host` e `texto` (até 128). Lê do Zabbix até 30 itens numéricos do host. Só quem corrige.
