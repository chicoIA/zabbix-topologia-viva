# Agente da Topologia Viva

Lê o Zabbix em modo somente leitura e entrega a topologia ao módulo PHP. Python 3.12, só biblioteca padrão.

## Subir

```bash
cp .env.exemplo .env                  # preencha ZABBIX_URL, ZABBIX_TOKEN e AGENTE_TOKEN
docker compose up -d                  # imagem do GHCR; use --build para montar a local
curl -s http://127.0.0.1:8090/saude   # {"ok":true,"idade_s":3,"hosts":1400,"ia":"nenhum"}
```

Sem Zabbix, para demonstrar: no `.env`, deixe só `AGENTE_TOKEN` e `ZABBIX_AMOSTRA=/app/agente/tests/fixtures/zabbix-amostra.json`. O `/saude` responde com 14 hosts.

`/saude` devolve `503` enquanto a primeira leitura não termina e quando a última tem mais de 300 s.

## Variáveis

| Nome | Padrão | Uso |
|---|---|---|
| `ZABBIX_URL` | obrigatória | endereço da API; o agente completa `/api_jsonrpc.php` se faltar |
| `ZABBIX_TOKEN` | obrigatória | token de API de um usuário somente leitura |
| `ZABBIX_AMOSTRA` | vazio | caminho do JSON de amostra; dispensa as duas acima |
| `ZABBIX_CA` | vazio | arquivo da CA própria; a verificação TLS nunca é desligada |
| `AGENTE_TOKEN` | obrigatória | segredo entre o PHP e o agente, 24 caracteres ou mais |
| `AGENTE_PORTA` | `8090` | porta HTTP |
| `CICLO_ESTRUTURA_S` | `900` | hosts, mapas e itens de vizinhança |
| `CICLO_ESTADO_S` | `60` | `icmpping`, status de porta, problemas e proxies |
| `CHAVES_STATUS` | `snmp.net.status.if*,net.if.status[*,ifOperStatus[*` | chaves dos itens de status de porta, separadas por vírgula |
| `DADOS_DIR` | `/dados` | SQLite, a partir da feature 002 |

Faltando uma obrigatória, o processo sai com código 2 e diz qual.

## Permissões do token

Crie um usuário só para o agente, em um grupo com acesso de **leitura** aos grupos de hosts. O papel dele precisa liberar, na API, apenas:

`host.get`, `item.get`, `map.get`, `proxy.get`, `trigger.get`

O agente recusa qualquer método que não seja `*.get` antes de chegar à rede. Se o papel negar um método, o log diz qual. Os mapas precisam estar compartilhados com esse usuário para servirem de prova.

## Testes

```bash
python3 -m unittest discover -s agente/tests -t .
```

Rodam sem rede, com a amostra de `agente/tests/fixtures/`.

## Relatório

```bash
ZABBIX_AMOSTRA=agente/tests/fixtures/zabbix-amostra.json AGENTE_TOKEN=$(python3 -c "print('x'*24)") DADOS_DIR=/tmp python3 -m agente.relatorio
```

Imprime cobertura e contagem de ligações por fonte, sem nenhum nome. Com `ZABBIX_URL` e `ZABBIX_TOKEN` no lugar da amostra, mede a rede real.

