# Roadmap: Fundação e coleta

> Identificador: `001-fundacao-e-coleta`
> Data: `2026-12-22`
> Requirements: `_reversa_forward/001-fundacao-e-coleta/requirements.md`

## 1. Resumo da abordagem

Um processo Python com duas partes: um laço que lê o Zabbix e um `ThreadingHTTPServer`. A leitura troca, de uma vez, uma referência em memória, e o HTTP só lê essa referência. O modo amostra (`ZABBIX_AMOSTRA=<arquivo>`) usa o JSON fictício no lugar da API e serve para teste e demonstração sem Zabbix.

## 2. Princípios aplicados

Todos os de `.reversa/principles.md`. Nenhum conflito.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | Python 3.12 com biblioteca padrão | menos peças, imagem pequena | FastAPI, NestJS | 🟢 |
| D-02 | Token no cabeçalho `Authorization: Bearer` | é o formato do Zabbix 7.0 | campo `auth`, obsoleto | 🟢 |
| D-03 | Padrões de chave em `CHAVES_STATUS`, padrão `snmp.net.status.if*,net.if.status[*,ifOperStatus[*` | templates de fábrica e próprios usam chaves diferentes; medido: 10.755 + 16.523 itens | fixar no código | 🟢 |
| D-04 | Buscar com `search` + `searchWildcardsEnabled` + `searchByAny`, `monitored: true` | evita baixar 244 mil itens | baixar tudo e filtrar | 🟢 |
| D-05 | Imagem no GHCR por workflow na tag, `linux/amd64` e `linux/arm64` | decisão do mantenedor; dispensa login local | build local, Docker Hub (pode ser somado depois) | 🟢 |
| D-06 | Versões começam em `6.0.0` | o fork herdou as tags v5.x; evita colisão | reiniciar em 0.1 | 🟢 |
| D-07 | Notas próprias em `NOTAS.md` | o `CHANGELOG.md` herdado tem 5 mil linhas em alemão | continuar o antigo | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| O papel do token no Zabbix permite `host`, `item`, `map`, `proxy`, `trigger` em leitura | ciclo falha; a mensagem precisa dizer qual método foi negado |

## 5. Delta arquitetural

| Componente | Tipo de mudança | Resumo |
|---|---|---|
| `agente/` | componente-novo | processo, coleta e normalização |
| `scripts/ship.sh` | componente-novo | publicação |
| `.github/workflows/imagem.yml` | componente-novo | imagem multiarquitetura |
| `NetworkTopologyUpdateCheck` | regra-alterada | passa a olhar este repositório |

### Variáveis de ambiente

| Nome | Padrão | Uso |
|---|---|---|
| `ZABBIX_URL` | obrigatória | termina em `/api_jsonrpc.php`; complete se faltar |
| `ZABBIX_TOKEN` | obrigatória | token de usuário com papel somente leitura |
| `ZABBIX_AMOSTRA` | vazio | caminho do JSON de amostra; dispensa as duas acima |
| `ZABBIX_CA` | vazio | CA própria; nunca desligar a verificação TLS |
| `AGENTE_TOKEN` | obrigatória, mínimo de 24 caracteres | segredo entre PHP e agente |
| `AGENTE_PORTA` | `8090` | |
| `CICLO_ESTRUTURA_S` / `CICLO_ESTADO_S` | `900` / `60` | |
| `CHAVES_STATUS` | ver D-03 | |
| `DADOS_DIR` | `/dados` | SQLite |

### Ordem do `ship.sh`

`set -euo pipefail`. Testes que roda: `python3 -m unittest` do agente (com `agente/requirements-teste.txt` num ambiente virtual em `.venv`), `npm run ci:viva` (os testes de JS, em `tools/testes/`), `ci:eslint`, `npm run build` e `ci:package`. PHP e `ci:xss` ficam para o CI, porque o macOS do mantenedor não tem `php` nem bash 4; para rodar à mão, use container `php:8.2-cli`. Recusa rodar fora de `main` ou se faltar `gh` autenticado. Incrementa patch (ou minor) a partir de `manifest.json`; a **primeira** execução vai para `6.0.0`. Não espera o CI. A release aciona o `release.yml` herdado, que anexa os ZIPs. Tags criadas com o login do mantenedor disparam workflows normalmente.

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| Actions desligado em fork recém-criado | alto | alto | passo humano em `COMECE-AQUI.md`; `ship.sh` avisa se `gh run list` vier vazio |
| Versão em dois arquivos sair do passo | médio | médio | `ship.sh` altera `manifest.json` e `package.json` + lock e confere no fim |
| Portões herdados reprovarem arquivo novo | médio | médio | rodar `ci:package`, `ci:php-use`, `ci:i18n` um a um; `ci:i18n` falha se o caminho do projeto tiver espaço |

## 10. Critério de pronto

Quem escreve entrega com os testes que rodam sem rede. O que exige Zabbix, Docker, navegador, Thinker ou publicação é conferido na bancada (`BANCADA.md`).

- [x] `docker compose up` com `ZABBIX_AMOSTRA` responde `/saude` com 14 hosts (visto no ambiente `tv-teste`)
- [ ] testes do agente e portões herdados verdes
- [ ] `scripts/ship.sh` publicou `v6.0.0` e a imagem existe no GHCR

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
