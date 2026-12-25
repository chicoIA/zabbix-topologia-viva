# Requirements: O meu agente no mapa

> Identificador: `012-meu-agente-no-mapa`
> Data: `2026-12-25`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

A pessoa conversa sobre o mapa no agente que ela já usa na máquina dela (Claude Code, Codex, OpenCode, Gemini CLI, Antigravity ou outro que fale MCP), com o plano que ela já tem nele: sem chave de API e sem crédito pré-pago. O mapa expõe o servidor MCP da 009; o painel entrega o texto pronto para colar em cada agente. A IA do painel por chave de API continua como opção.

Pedido do mantenedor em 2026-12-25, por voz, ao recusar a chave de API: o sistema do mapa expõe um MCP, e ele conecta o plano comum dele, no Claude Code, no Codex, no OpenCode ou em qualquer outro agente da máquina.

## 2. Contexto a partir do legado

| Fonte | Trecho relevante | Confidência |
|---|---|---|
| 009, D-02 e D-03 | o servidor MCP já existe, em `POST /mcp`, com as três ações; o que o cliente propõe cai no rascunho do dono do token | 🟢 |
| 009, 5.2 e 5.3, antes desta feature | o token valia 8 h, era um por pessoa, morria no reinício do agente e respondia `401` com a página fechada: o agente da pessoa, que abre antes da página, não conectava | 🟢 |
| 009, 5.4 | o endereço mostrado é o que o módulo usa (`http://agente:8090`), que a máquina da pessoa não alcança | 🟢 |
| 009, `assunto` | o que a pessoa seleciona no mapa só ia para a IA do painel: o agente de fora não sabia o que era "essa ligação" | 🟢 |

## 5. Requisitos Funcionais

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Conectar o agente da pessoa com o plano dela | Must | no painel ela escolhe o agente, gera o acesso e cola um texto só; o agente conecta sem chave de API | 🟢 |
| RF-02 | Vários agentes ao mesmo tempo | Must | um acesso por agente; gerar, trocar ou encerrar o de um não mexe nos outros; o painel lista os conectados, com o último uso | 🟢 |
| RF-03 | Conecta-se uma vez | Must | o acesso vale 90 dias e sobrevive ao reinício do agente do mapa; com a página fechada o agente da pessoa continua conectado | 🟢 |
| RF-04 | "Essa ligação" é a que a pessoa selecionou | Must | sem argumento, `explicar_ligacao` devolve o que está selecionado no mapa dela e o rascunho dela | 🟢 |
| RF-05 | A IA do painel por chave de API continua | Must | `IA_PROVEDOR`, `IA_URL`, `IA_CHAVE` e `IA_MODELO` seguem como eram | 🟢 |
| RF-06 | As mesmas travas da 009 | Must | três ações, sem ação para confirmar; nada muda no mapa dos outros sem o Confirmar; nada é executado se a página do dono está há mais de uma hora sem consultar como Super Admin | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Evidência | Confidência |
|---|---|---|---|
| Segurança | do token só fica guardado o resumo SHA-256; ele aparece uma vez, e a página não o repete | teste | 🟢 |
| Privacidade | o que vai para o agente da pessoa é o que já ia para o cliente da 009: nomes de host e de porta, higienizados, entre `<dados>` | teste | 🟢 |
| Versão | Zabbix 7.0 e 8.0 com o mesmo código | `conferir_zabbix.py` nos dois | 🟢 |

## 10. Lacunas

- 🔴 Codex e Antigravity: o texto segue a documentação de cada um, sem prova com o programa. O Codex não estava na máquina da bancada, e o Antigravity só tem janela.
- 🟡 Cliente que só abre servidor local (o Claude Desktop, fora da aba Code) precisa de uma ponte, como o `mcp-remote`. O guia diz como; não foi conferido.
- 🟡 Agente do mapa em outro servidor: a porta dele só é publicada na própria máquina. Quem quiser usar de outra precisa de um túnel, ou de um proxy com HTTPS, e de `MCP_URL`.

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-25 | Versão inicial, a partir do pedido do mantenedor | bancada |
