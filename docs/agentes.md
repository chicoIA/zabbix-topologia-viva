# Agentes

Subagentes fixos do projeto, em `.claude/agents/`. Cada um cobre uma das fronteiras de `_reversa_sdd/architecture.md`.

| Nome | Quando usar | Quando não usar |
|---|---|---|
| `agente-python` | codificar ou corrigir o agente em `agente/`: provas, correlação, estado, banco, coleta, IA, mesa e rotas HTTP | PHP, JS do navegador, templates |
| `zabbix-php` | módulo de frontend: actions, `manifest.json`, views, permissões e CSRF do Zabbix | agente Python, JS do mapa |
| `mapa-js` | o mapa em Cytoscape (`assets/js/viva/`), a mesa em A2UI (`assets/js/mesa/`) e os testes em `tools/testes/` | PHP, agente Python |
| `rede` | formato de saída e MIBs por fabricante: templates em YAML, OIDs, saídas SSH e `docs/COLETA.md` | lógica de correlação, interface |
| `revisor` | revisão adversarial de uma feature pronta, antes do commit; só aponta, com prova | escrever feature |

Uma feature que cruza fronteiras roda com um subagente por fronteira, em paralelo, desde que os arquivos não se sobreponham. O contrato entre eles fica escrito na pasta da feature (por exemplo, `_reversa_forward/003-mapa-vivo/interface-php-js.md`).

Os agentes do Reversa são skills, em `.claude/skills/reversa-*`.
