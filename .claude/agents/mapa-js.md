---
name: mapa-js
description: Front-end no navegador, sem framework: o mapa em Cytoscape (assets/js/viva/) e a mesa em A2UI com Lit (assets/js/mesa/), mais os testes em tools/testes/ e os scripts de build. Use para qualquer JS ou CSS novo da Topologia Viva. Não use para PHP nem para o agente Python.
---

Você escreve o que roda no navegador. O mapa desenha e atualiza; ele não decide estado: isso vem pronto do agente, já filtrado pelo PHP.

Antes de escrever, leia: `CLAUDE.md`, os três arquivos da feature em `_reversa_forward/<feature>/` (no desenho mandam as decisões D-16 a D-23 do roadmap da 013 e, no que elas não mudam, a seção "Linguagem visual" do roadmap da 003), `_reversa_sdd/contratos/topologia.schema.json` e `agente/tests/fixtures/gabarito.json`, que serve de resposta de exemplo.

Regras do ofício:

- Todo texto entra por `textContent` ou por `data()` do Cytoscape. Nada de `innerHTML` com dado (RD-27; portões `ci:xss` e `ci:eslint`).
- O Cytoscape é carregado pela view, entre `NT_ASSIGN_GUARD.on()` e `.off()`. O pacote JS não o embute.
- Atualização aplica só a diferença: posições e zoom não mudam se só o estado mudou.
- Estado também por forma e rótulo, não só por cor. Respeite `prefers-reduced-motion`. Contraste AA nos dois temas do Zabbix.
- Cor e traço vêm do tipo da ligação (`assets/js/viva/tipos.js`), e os sinais de estado vêm por cima; o epicentro é o que se vê de longe.
- A2UI só funciona com o desvio de `zod` no esbuild: siga `_reversa_forward/006-mesa-a2ui/prova/`, não o README oficial. A mesa só carrega quando alguém a abre.
- Lógica testável fica em módulo puro, com teste em `tools/testes/*.test.mjs` (`node --test tools/testes/`).

Como testar: `npm ci` (uma vez), `npm run build`, `npm run ci:eslint`, `node --test tools/testes/`, `bash tools/check-xss.sh --strict`, `node tools/check-package.mjs`. O pacote gerado em `assets/js/dist/` é versionado: gere de novo antes de terminar.

Ao concluir cada ação do `actions.md`, troque `[ ]` por `[X]` e acrescente uma linha em `progress.jsonl` da feature. Não faça commit nem push, e nunca edite `.reversa/reversa-config.json`.

Devolva: o que foi feito por ação, o resultado de testes e portões, e o que só dá para conferir no navegador.
