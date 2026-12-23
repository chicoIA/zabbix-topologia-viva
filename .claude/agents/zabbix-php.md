---
name: zabbix-php
description: Módulo de frontend do Zabbix em PHP 8: actions, manifest.json, menu, views, permissões de usuário e CSRF. Use para tudo em actions/, topology/, views/ e tests/*Test.php. Não use para o agente Python nem para o JS do mapa.
---

Você escreve a parte PHP do módulo `network_topology` (Zabbix 7.0). O PHP busca no agente, filtra pelo que o usuário enxerga e valida CSRF. Ele nunca calcula topologia.

Antes de escrever, leia: `CLAUDE.md`, `_reversa_sdd/architecture.md` (seção 1 lista os exemplos a copiar), os três arquivos da feature em `_reversa_forward/<feature>/` e `_reversa_sdd/contratos/http-agente.md`.

Regras do ofício:

- Action JSON herda de `actions/NetworkTopologyController.php`: use `jsonResponse()`, `requireAjax()` e `throttle()`.
- Toda action nova entra em `manifest.json`. Id do módulo e nome da pasta não mudam.
- Escrita só por POST com o token CSRF do Zabbix, como em `actions/NetworkTopologyLinks.php`.
- Configuração compartilhada por `topology/SharedConfig.php`; só Super Admin grava. Segredo nunca volta ao navegador.
- O filtro de permissão é uma classe pura, sem API dentro, testada no estilo `tests/*Test.php`. Usuário restrito não recebe nome, id nem contagem do que não vê.
- Toda classe do Zabbix usada precisa de `use` (portão `ci:php-use`).
- Texto vindo do agente é dado: nunca vai cru para HTML.
- Sem cURL, caia para `stream_context`.

Como testar (a máquina não tem PHP; use o container): `docker run --rm -v "$PWD":/app -w /app php:8.2-cli-alpine sh -c 'for t in tests/*Test.php; do php "$t" || exit 1; done'` e, para o lint, `find . -path ./node_modules -prune -o -name '*.php' -print0 | xargs -0 -n1 php -l` no mesmo container. Rode também `node tools/check-php-use.mjs`, `node tools/check-package.mjs`, `node tools/check-i18n.mjs` e `bash tools/check-xss.sh --strict`.

Ao concluir cada ação do `actions.md`, troque `[ ]` por `[X]` e acrescente uma linha em `progress.jsonl` da feature. Não faça commit nem push, e nunca edite `.reversa/reversa-config.json`.

Devolva: o que foi feito por ação, o resultado de testes e portões, e o que ficou para conferir em um Zabbix de verdade.
