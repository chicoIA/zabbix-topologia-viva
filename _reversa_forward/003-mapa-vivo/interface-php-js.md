# Interface entre o PHP e o JS (feature 003)

O PHP e o JS da página são escritos em paralelo, por subagentes diferentes. Este arquivo é o contrato entre os dois. Quem precisar mudar algo aqui muda o arquivo e avisa no relato.

## Actions

| Action | Classe | Quem pode | Devolve |
|---|---|---|---|
| `topologia.viva.view` | `TopologiaVivaView` | qualquer usuário logado | a página |
| `topologia.viva.dados` | `TopologiaVivaDados` | qualquer usuário logado | JSON |
| `topologia.viva.config` | `TopologiaVivaConfig` | só Super Admin | JSON |

### `topologia.viva.dados` (GET)

| Parâmetro | Valor |
|---|---|
| `recurso` | `topologia`, `vizinhanca`, `mapas` ou `ligacao` |
| `mapa` | id do mapa, para `topologia`; ausente = `todos` |
| `host`, `saltos` | hostid e 1 a 4, para `vizinhanca` |
| `id` | `lig:…`, para `ligacao` |

A resposta é sempre HTTP 200 com JSON.

- **Sucesso:** o corpo do agente (`_reversa_sdd/contratos/http-agente.md`), já filtrado pelo que o usuário enxerga. Em `topologia` e `vizinhanca`, o objeto de `topologia.schema.json`, com `cobertura` recalculada sobre o que sobrou. Em `mapas`, `{"mapas":[…]}` sem hosts invisíveis; mapa que ficar sem host some. Em `ligacao`, a ligação.
- **Falha:** `{"erro":"<código>","detalhe":"<frase>"}`. Códigos: `nao_configurado` (falta URL ou token do agente), `agente_fora` (sem resposta ou tempo esgotado), `sem_dados` (o agente respondeu 503), `nao_encontrado`, `pedido_invalido`. Ligação com ponta invisível responde `nao_encontrado`, igual a uma que não existe.

O JS decide pelo campo `erro`, não pelo código HTTP.

### `topologia.viva.config`

- **GET:** `{"url":"http://agente:8090","tem_token":true}`. O token nunca volta.
- **POST:** campos `url`, `token` (vazio mantém o atual), `testar` (`1` só testa, sem gravar) e o token CSRF no campo `nt_csrf`. Resposta: `{"ok":true,"saude":{…}}` com o corpo de `/saude`, ou `{"erro":…}`.

## Página

A view entrega, nesta ordem:

1. `<link rel="stylesheet" href="modules/network_topology/assets/css/topologia-viva.css?v=…">`
2. `<div id="tv-raiz"></div>`: o JS monta tudo aqui dentro.
3. `<script type="application/json" id="tv-config">…</script>` com:

   ```json
   {"urls": {"dados": "zabbix.php?action=topologia.viva.dados",
             "config": "zabbix.php?action=topologia.viva.config"},
    "csrf": {"config": "<token>"},
    "super": false,
    "mapa": "todos", "host": "", "saltos": 1,
    "intervalo_s": 30, "velho_s": 180}
   ```

   `mapa`, `host` e `saltos` vêm da URL da página, já validados. `csrf.config` só é preenchido para Super Admin.
4. `nt-assign-guard.js` → `NT_ASSIGN_GUARD.on()` → `cytoscape.min.js` → `NT_ASSIGN_GUARD.off()`.
5. `<script defer src="modules/network_topology/assets/js/dist/nt-viva.js?v=…">`.

O pacote `nt-viva.js` é IIFE, usa `window.cytoscape`, lê `#tv-config` e começa em `DOMContentLoaded`. Ele mantém a URL em dia com `history.replaceState` (`mapa`, `host`, `saltos`), para a URL reproduzir a visão.

## Quem cria o quê

| Arquivo | Dono |
|---|---|
| `manifest.json`, `Module.php`, `actions/TopologiaViva*.php`, `topology/ClienteAgente.php`, `topology/FiltroPermissao.php`, `views/topologia.viva.view.php`, `tests/FiltroPermissaoTest.php` | `zabbix-php` |
| `package.json` (scripts), `assets/js/viva/*`, `assets/css/topologia-viva.css`, `assets/js/dist/nt-viva.js`, `tools/testes/*`, CI do `ci:viva` | `mapa-js` |
| `agente/servidor.py` (rotas), `agente/tests/test_servidor.py`, `agente/tests/docker-compose.teste.yml`, `agente/tests/preparar_zabbix.py` | `agente-python` |

As features 004 e 006 somam `topologia.viva.coleta` e `topologia.viva.mesa`, e as chaves `urls.coleta`, `urls.mesa` e `csrf.mesa` no `tv-config`.
