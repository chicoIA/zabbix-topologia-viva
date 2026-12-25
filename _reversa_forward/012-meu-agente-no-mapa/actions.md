# Actions: O meu agente no mapa

> Identificador: `012-meu-agente-no-mapa`
> Data: `2026-12-25`
> Roadmap: `_reversa_forward/012-meu-agente-no-mapa/roadmap.md`

## Ações

| ID | Descrição | Dependências | Arquivos | Status |
|---|---|---|---|---|
| T001 | Levantar como cada agente cadastra um servidor MCP por HTTP com token | - | fora do repositório | `[X]` |
| T002 | O acesso por agente, no banco, por 90 dias; executar só com a página no ar (RF-02, RF-03, RF-06) | - | `agente/banco.py`, `conversa.py`, `servidor.py` | `[X]` |
| T003 | A tela da pessoa em `explicar_ligacao` sem argumento, e as instruções ao agente (RF-04) | - | `agente/conversa.py`, `mcp.py` | `[X]` |
| T004 | `MCP_URL` (D-06) | - | `agente/config.py`, `topology/PortaoConversa.php` | `[X]` |
| T005 | O painel: escolher o agente, gerar, copiar, ver e encerrar (RF-01, RF-02) | T002 | `assets/js/viva/conversa.js`, `assets/css/topologia-viva.css` | `[X]` |
| T006 | Conectar agentes de verdade com o texto do painel, e conversar por um deles | T002 a T005 | fora do repositório | `[X]` |
| T007 | Conferir no Zabbix 7.0 e no 8.0 | T002 a T005 | `agente/tests/conferir_zabbix.py` | `[X]` |

## Notas de execução

- **T001.** Cada agente lê o endereço de um jeito: `url` no Codex, `httpUrl` no Gemini CLI, `serverUrl` no Antigravity. A forma geral (`mcpServers` com `type`, `url` e `headers`) serve ao Claude Code e a quem o segue, e não ao Gemini CLI, que a toma por SSE.
- **T006.** Com o texto exato do painel, em configurações temporárias: Claude Code 2.1.355, OpenCode 1.17.7 e Gemini CLI 0.20.2 conectaram. Pelo Claude Code, com a assinatura e sem chave de API, só com os dados fictícios: "que ligação é essa que eu selecionei?" foi respondida em 5 s; "essa ligação não existe" pôs o item no rascunho; "o que tem no meu rascunho? pode tirar tudo" leu e esvaziou.
