# Roadmap: Investigador de IA

> Identificador: `005-investigador-ia`
> Data: `2026-12-22`
> Requirements: `_reversa_forward/005-investigador-ia/requirements.md`

## 1. Resumo da abordagem

Um laço de ferramentas pequeno, escrito à mão sobre `chat/completions`, e um modo sem ferramentas para as CLIs. Os dois recebem o mesmo caso e devolvem o mesmo objeto, que passa pelo mesmo validador.

## 2. Princípios aplicados

Todos os de `.reversa/principles.md`. Nenhum conflito.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | Sem framework de agentes | o laço tem cerca de 60 linhas | LangChain, SDKs | 🟢 |
| D-02 | `POST {IA_URL}/chat/completions` com `tools`, por `urllib` | formato comum a Thinker e OpenAI | SDK `openai` | 🟡 |
| D-03 | Claude: `claude -p --output-format json --json-schema <esquema> --tools "" --strict-mcp-config --no-session-persistence`, com `CLAUDE_CODE_OAUTH_TOKEN` | opções conferidas na versão 2.1.355 | API com chave | 🟢 |
| D-04 | Codex: `codex exec` com esquema de saída e sandbox somente leitura | equivalente | - | 🟡 |
| D-05 | CLIs em imagem separada, sufixo `-cli` | a imagem padrão continua pequena e sem Node | uma imagem só | 🟢 |
| D-06 | Prompt em português, em arquivo `agente/prompts/investigador.md` | edita sem mexer em código | texto no código | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| O Thinker aceita `tools` | se não aceitar, detectar o erro e cair no modo dossiê fechado |

## 5. Delta arquitetural

| Componente | Tipo de mudança | Resumo |
|---|---|---|
| `agente/ia.py`, `agente/investigador.py`, `agente/prompts/` | componente-novo | provedores, laço, validador |

### Variáveis

`IA_PROVEDOR` (`thinker`), `IA_URL`, `IA_CHAVE`, `IA_MODELO`, `IA_CASOS_CICLO` (40), `IA_TOKENS_DIA` (300000), `CLAUDE_CODE_OAUTH_TOKEN`. Sem `IA_URL` ou token, o provedor vira `nenhum`, com aviso.

### O caso

```json
{"caso":"c1","tipo":"ambiguo","host":{"id":"104","nome":"10.4-SWT-DELTA","papel":"switch"},
 "indicios":[{"n":1,"porta":"gigabit-ethernet-1/1/7","texto":"POP-UNIAO"}],
 "candidatos":[{"id":"120","nome":"10.20-SWT-POP-UNIAO"},{"id":"121","nome":"10.21-RB-POP-UNIAO"}]}
```

### Ferramentas (só leitura, exceto as duas últimas, que só registram)

| Nome | Entrada | Devolve |
|---|---|---|
| `buscar_hosts` | `texto` | até 10 hosts: id, nome, papel |
| `ver_host` | `id` | portas com descrição higienizada e ligações atuais |
| `ver_vizinhanca` | `id`, `saltos` (1 ou 2) | nomes e ligações ao redor |
| `propor_ligacao` | `a`, `b`, `porta_a`, `porta_b`, `camada`, `confianca`, `provas` (texto literal), `motivo` | aceita ou o motivo da recusa |
| `encerrar` | `motivo` | fim do caso, sem proposta |

"Mostrado no caso" inclui o que as ferramentas devolveram. O validador guarda esse conjunto.

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| Laço sem fim | médio | médio | 8 passos por caso e tempo limite de 60 s por chamada |
| Proposta plausível e errada | alto | médio | teto 60, prova literal, opacidade na tela e decisão humana |
| Token de assinatura vazar | alto | baixo | só por variável de ambiente; subprocesso recebe ambiente mínimo; erro da CLI não vai inteiro para o log |

## 10. Critério de pronto

Quem escreve entrega com os testes que rodam sem rede. O que exige Zabbix, Docker, navegador, Thinker ou publicação é conferido na bancada (`BANCADA.md`).

- [ ] os cinco cenários da seção 7 viraram testes e passam
- [ ] com `IA_PROVEDOR=nenhum` o gabarito continua idêntico

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
