# Tarefas da 014

| # | Tarefa | RF | Feita |
|---|---|---|---|
| T001 | "de pé" vira "UP" na tela, na mesa e na prova da sessão | RF-01 | `[X]` |
| T002 | Agente e PHP: `tags` no mapa criado, `GET /api/v1/tags` | RF-02 | `[X]` |
| T003 | Tela: escolher por tag no Criar mapa | RF-02 | `[X]` |
| T004 | Agente, PHP e imagem: o motor do Hex e `POST /api/v1/voz` | RF-04 | `[X]` |
| T005 | Tela: gravar até a pessoa parar, transcrever no servidor, ler a resposta inteira | RF-03, RF-04 | `[X]` |
| T006 | Prova no Zabbix 7.0 e no 8.0 | todos | `[X]` |
| T007 | Tela: no mapa total, o mapa criado vem antes dos do Zabbix, e nenhum some calado (003, D-11) | RF-05 | `[X]` |

## Notas

- **Decidido por quem codificou, a confirmar com o mantenedor:** a imagem `-voz` não é publicada pelo `imagem.yml`: quem quer a voz a monta (docs/CONVERSA.md). `cpu_shares` fica como opção no guia, e não no compose de todos.
- **Fora desta feature:** vocabulário da rede no reconhecimento (o Parakeet não lê lista de palavras; o Whisper, que lê, pede mais processador) e voz sintetizada no servidor.
