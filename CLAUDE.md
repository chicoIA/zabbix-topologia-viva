# Topologia Viva para Zabbix

Fork de `linuser/zabbix-network-topology` (AGPL-3.0; preserve os avisos de autoria). Um agente em container correlaciona vizinhança de hosts e o módulo do Zabbix desenha o mapa vivo.

**A missão inclui o Zabbix 7.0, onde está a produção, e o 8.0:** toda feature tem de passar nos dois, com um código só (feature 008, `docs/ZABBIX8.md`).

**Estado: 001 a 016 na `main`, publicadas em 2026-12-28 na v6.0.0, a primeira versão; cada uma segue também na sua branch `codigo/<NNN-nome>`. A branch `codigo/007-validacao-rede-real` soma as regras medidas contra a topologia do NMS, o comparador `agente.validar`, o leitor do Huawei para a saída real, o degrau do prefixo (RD-02), medido no piloto, a leitura da LLDP-V2-MIB, a dos vizinhos OSPF que os templates do provedor já coletam, o switch sem gerência desenhado nos mapas, a rede IP ligada a cada roteador e a tabela de vizinhos do MikroTik, que acham os rádios, e as visões: o mesmo IP em vários hosts é um equipamento só. A `codigo/008-zabbix-8` traz a compatibilidade com o 8.0, conferida em um 8.0.1 de teste, e os roteiros que a repetem em qualquer versão. A `codigo/010-mapas-com-motivo` acaba com o mapa automático: submapa só de mapa do Zabbix, da tag `tv:mapa` do host ou criado na página (RD-30), e traz os pedidos da revisão ao vivo (busca que leva ao host, filtro UDP e TCP, mapa livre, nome curto de porta). A `codigo/009-conversa-no-mapa`, feita em cima dela, traz o painel de conversa, o rascunho que só vira correção com o Confirmar e o servidor MCP do agente (RD-31 e RD-32). As duas passaram nos roteiros do 7.0 e do 8.0. A `codigo/011-mapa-sem-sobreposicao`, em cima da 009, só mexe na página: ninguém e nenhuma linha por cima de um equipamento. Ela leva também os consertos da 009 que saem do teste do mantenedor (a voz e o assunto da conversa), e esses mexem no agente. A `codigo/012-meu-agente-no-mapa`, em cima da 011, liga ao mapa o agente que a pessoa já usa (Claude Code, Codex, OpenCode e outros), com o plano dela, pelo servidor MCP da 009 (RD-33). A `codigo/013-rebuild`, em cima da 012, é a obra: tela nova, tipo de equipamento e de ligação, grupos do Zabbix que corrigem, MCP pelo HTTPS do Zabbix, e o módulo com o nome `topologia_viva` (a pasta `network_topology` sai). A `codigo/014-voz-e-mapa-por-tag`, em cima da 013, põe a captura de voz no servidor, com o motor do Hex dentro do container do agente (RD-37), e o mapa criado por tag de host (RD-30). A `codigo/015-trafego-no-dossie`, em cima da 014, mostra o tráfego e os erros da porta no dossiê da ligação, com itens achados em qualquer template ou associados por uma pessoa (RD-38). A `codigo/016-plano-no-painel`, em cima da 015, faz o painel responder com a assinatura do Claude de quem instalou, também em servidor remoto. A `codigo/018-posicao-e-copia`, em cima da `main`, guarda no banco a posição padrão de cada mapa (RD-39) e traz a cópia do que as pessoas definiram, diária e pela página, que serve em outro Zabbix (RD-40); saiu em 2026-12-29 na v6.1.0.** Comece por `COMECE-AQUI.md`.

## Dois papéis

| Papel | Quem | Faz | Não faz |
|---|---|---|---|
| **Escrita** | a conta que só tem este repositório | código e testes que rodam sem rede, usando a amostra | acessar Zabbix, equipamento, Thinker ou publicar versão |
| **Bancada** | a conta ligada ao ecossistema (Zabbix, Docker, navegador, GitHub) | implanta, testa de verdade, anota em `BANCADA.md`, corrige o pequeno e publica | reescrever feature |

Sem acesso ao Zabbix nas suas ferramentas, você é a **escrita**. Não peça credencial nem pare por falta de ambiente: se um fato do ambiente faltar, siga a spec, anote a dúvida em `BANCADA.md`, seção *Perguntas da escrita*, e continue.

## O que ler, e quando

| Para | Leia |
|---|---|
| Qualquer tarefa | `_reversa_sdd/domain.md`: regras `RD-nn`, a fonte da verdade |
| Saber onde o código entra | `_reversa_sdd/architecture.md` |
| Codificar uma feature | `requirements.md`, `roadmap.md` e `actions.md` dela, em `_reversa_forward/` |
| Formato de dados | `_reversa_sdd/contratos/` e `agente/tests/fixtures/` |

Ordem: 001 → 002 → 003 → 004 → 005 → 006 → 008 → 010 → 009 → 011 → 012 → 013 → 014 → 015 → 016 → 018. A 007 é só branch: regras medidas na rede real. A 009, conversa no mapa, foi codificada depois da 010, mapas com motivo, e leva o código dela.

## Modo de trabalho

Projeto pessoal, um só mantenedor, sem obrigação de compatibilidade com o projeto de base. Velocidade acima de formalidade.

1. **Pergunte uma vez, depois execute.** Só no início, em um lote, e só decisões de produto que pedido, código, specs e bom senso não resolvem. Depois decida, aja e relate.
2. **Menor mudança que entrega.** Leia só o necessário. Não refatore nem renomeie além do pedido. ADR só quando uma decisão nova contrariar uma anterior.
3. **Teste o mínimo que prova.** Testes do pacote alterado; teste novo só para lógica não trivial. Teste em containers só quando a ação pedir, em mudança de autenticação ou quando o mantenedor solicitar.
4. **Entregue por feature.** A *escrita* faz commit e push em `codigo/<NNN-nome>`, criada a partir da branch da feature anterior, e segue para a próxima sem esperar a bancada. A *bancada* testa, integra em `main` e publica com `scripts/ship.sh "<mensagem convencional>" [minor]`, sem PR e sem esperar CI.
5. **Pare só se estiver bloqueado** (segredo ausente, build sem conserto, ação impedida pelo sistema) e diga exatamente o que falta.
6. **Relate uma vez, em português:** o que mudou, como foi testado e, na bancada, qual versão saiu.
7. Faça você mesmo. Subagente só para trabalho grande e separável; se criar um fixo, registre em `docs/agentes.md`.

## Limites que não se negociam

- **Zabbix de produção: somente leitura.** Importar ou vincular template exige pedido explícito do mantenedor na conversa.
- **Repositório público.** Nada de nome, IP, circuito ou cliente real em código, teste, doc, captura ou mensagem de commit. Use a amostra.
- Segredo só em `.env`, preenchido pelo mantenedor.
- O que entra no ZIP do módulo fica público na web: pasta nova na raiz precisa de `--exclude` no `deploy.sh`. Confira com `npm run ci:package`.
- `requirements.md` e `domain.md` mandam. Achou erro neles? Corrija o documento no mesmo commit e diga.

## Fatos que economizam horas

- Walk LLDP vazio com sucesso significa "não sei" (RD-19).
- Uma porta com vários vizinhos LLDP é um segmento, não vários cabos (RD-18).
- No MikroTik, a LLDP-MIB é o `/ip neighbor` inteiro: quem aparece em uma VLAN está na mesma rede, não na ponta do cabo (RD-18).
- A2UI só funciona com o desvio de `zod` no esbuild; siga `_reversa_forward/006-mesa-a2ui/prova/`, não o README oficial.
- Proxy no Zabbix: `state` 2 é online, 1 é offline.
- Mudou algo que fala com o Zabbix? `agente/tests/conferir_zabbix.py` e `conferir_coleta.py` conferem em um Zabbix de teste, 7.0 ou 8.0.
- Cytoscape carrega entre `NT_ASSIGN_GUARD.on()` e `.off()`.
- Submapa só nasce de mapa do Zabbix, da tag `tv:mapa` posta no host ou de alguém que o criou na página (RD-30). Quem não tem mapa fica no mapa total.
- O agente de teste lê a amostra ao subir: refez a amostra com ele no ar, reinicie-o.
- Módulo e agente andam juntos: atualize os dois, o módulo primeiro e o agente depois, e guarde antes o `agente.sqlite` (voltar o agente pede o banco de antes). A conversa pede a `edicao` do rascunho no Confirmar, e o filtro de mapas não conhece origem de agente antigo.

---

# Reversa

> Framework de Engenharia Reversa instalado neste projeto.

## Como usar

Use o fluxo adequado no chat:

- `/reversa` — descobrir e documentar um sistema existente
- `/reversa-new` — criar PRD e specs para um projeto novo
- `/reversa-forward` — implementar ou evoluir código a partir das specs
- `/reversa-migrate` — planejar a migração de um sistema legado
- `/reversa-docs` — gerar o mini-site visual da documentação
- `/impeccable` — design de front-end: criticar, auditar e polir interfaces (Impeccable, Apache 2.0)
- `/reversa-debugger`: time Bugs, registrar e triar bugs; depois `/reversa-debugger-fix`, `/reversa-debugger-debate`, `/reversa-depth-inspection` e `/reversa-debugger-graph`
- `/reversa-refactor`: time Code Quality, achar e priorizar melhorias no código; depois `/reversa-restructure`, `/reversa-modularize`, `/reversa-decouple`, `/reversa-optimize`, `/reversa-simplify`, `/reversa-standardize` e `/reversa-prune`
- `/reversa-agents-help` — consultar o catálogo completo de agentes

## Comportamento ao ativar

Quando o usuário digitar `/reversa` ou a palavra `reversa` sozinha em uma mensagem:

1. Ative o skill `reversa` disponível em `.claude/skills/reversa/SKILL.md`
2. Se não encontrar em `.claude/skills/`, tente `.agents/skills/reversa/SKILL.md`
3. Leia o SKILL.md na íntegra e siga exatamente as instruções do Reversa

## Regra não-negociável

Por padrão, nunca apague, modifique ou sobrescreva arquivos pré-existentes do projeto legado:
o Reversa escreve apenas em `.reversa/`, `_reversa_sdd/`, `_reversa_docs/`, `_reversa_forward/`, `_reversa_bugs/`, `_reversa_refactor/` e `_reversa_n8n/`.
A única exceção é a política configurável abaixo, controlada exclusivamente pelo usuário.

Antes de criar, modificar ou apagar qualquer arquivo fora das pastas próprias do Reversa, leia `.reversa/reversa-config.json` e obedeça ao resultado:

- Arquivo ausente, JSON inválido ou campo com tipo errado: trate como `allowLegacyEdits: false` (falha segura, nenhuma escrita fora das pastas do Reversa).
- `allowLegacyEdits: false`: recuse a escrita, informando o caminho recusado, o estado atual da config e o que o usuário deve editar para liberar.
- `allowLegacyEdits: true` com `allowedPaths` não vazio: escreva apenas em caminhos que casem com algum glob da lista (globs relativos à raiz do projeto, com `/`, suportando `*` e `**`).
- `allowLegacyEdits: true` com `allowedPaths` vazio ou ausente: projeto liberado; avise uma vez por sessão que a liberação é irrestrita.

Nunca crie nem edite `.reversa/reversa-config.json` por iniciativa própria: pedido na conversa não é liberação implícita, alterações nesse arquivo são ato exclusivo do usuário.
