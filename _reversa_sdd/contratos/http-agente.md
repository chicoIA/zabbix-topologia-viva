# Contrato HTTP do agente

Base: `http://<agente>:8090`. Todas as rotas, menos `/saude`, exigem `Authorization: Bearer <AGENTE_TOKEN>`, comparado em tempo constante. JSON em UTF-8. Sem CORS: o navegador nunca fala direto com o agente.

| Rota | Resposta | Feature |
|---|---|---|
| `GET /saude` | `200 {"ok":true,"idade_s":12,"hosts":14,"ia":"thinker"}`; `503` se nunca completou uma leitura ou `idade_s > 300`. `ia` é o provedor em uso (`thinker`, `claude`, `codex`), `nenhum` sem IA, ou `indisponivel` desde a última pergunta que falhou. Com IA ligada vem também `"investigador":{"casos":4,"propostas":1,"descartadas":0,"tokens":800}`: as contagens do último ciclo do investigador, e em `tokens` o gasto do dia | 001, 005 |
| `GET /api/v1/topologia?mapa=<id>` | `topologia.schema.json`. `mapa` ausente = `todos`. O recorte traz os hosts do mapa **e os vizinhos diretos** | 003 |
| `GET /api/v1/vizinhanca?host=<hostid>&saltos=1..4` | mesmo formato, recorte ao redor de um host | 003 |
| `GET /api/v1/mapas` | `{"mapas":[{"id":"auto:3","nome":"POP TETA","origem":"zabbix\|auto\|ia","hosts":["111"],"estado":"queda"}]}` | 003 |
| `GET /api/v1/ligacao/<id>` | uma ligação do esquema | 003 |
| `GET /api/v1/coleta` | `{"degraus":[{"host":"103","nome":"10.3-SWT-GAMA","fabricante":"huawei\|mikrotik\|datacom\|ubiquiti\|outro","degrau":"liberar_mib","motivo":"<frase>","template":"<nome ou null>"}]}`; `degrau` conforme a tabela da 004 | 004 |
| `POST /api/v1/a2ui` | corpo `{"abrir":"dossie","alvo":"lig:…"}` **ou** `{"mensagem":<envelope A2UI>}`, sempre com `"usuario":{"id":"7","super":true,"hosts":null}`. Para usuário comum, `hosts` é a lista de hostids que ele enxerga, e o agente **não** inclui nenhum outro na resposta; `null` só com `super`. Resposta: **array JSON** de envelopes A2UI 1.0 | 006 |

Erros: `{"erro":"<código>","detalhe":"<frase>"}`. `400 pedido_invalido`, `401 nao_autorizado`, `404 nao_encontrado`, `503 sem_dados`. Detalhe nunca traz token, URL interna ou stack. Método fora da tabela é rota que não existe: `401` sem o token, `404` com ele. Pedido malformado é `400`.

**Modo amostra:** a idade dos itens (RD-22) usa o campo `agora` do arquivo; `gerado_em` e `idade_s` usam o relógio real.

O PHP usa tempo limite de 5 s para leitura e 20 s para `a2ui`. `gerado_em` com mais de 180 s faz a tela avisar que o mapa está desatualizado, sem apagar o que já mostra.
