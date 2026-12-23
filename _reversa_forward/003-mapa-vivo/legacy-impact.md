# Legacy impact: Mapa vivo

> Identificador: `003-mapa-vivo`
> Data: `2026-12-23`
> Política de edição no momento da execução: `allowLegacyEdits: true`, `allowedPaths: []` (projeto inteiro liberado)

## Arquivos afetados

| Arquivo afetado | Componente | Tipo | Severidade | Justificativa |
|---|---|---|---|---|
| `actions/TopologiaVivaView.php`, `TopologiaVivaDados.php`, `TopologiaVivaConfig.php`, `views/topologia.viva.view.php` | Módulo PHP | componente-novo | MEDIUM | página, dados e configuração |
| `topology/ClienteAgente.php`, `topology/FiltroPermissao.php` | Módulo PHP | componente-novo | HIGH | chamada ao agente e filtro de permissão; é aqui que um vazamento aconteceria |
| `assets/js/viva/*`, `assets/css/topologia-viva.css`, `assets/js/dist/nt-viva.js` | Mapa | componente-novo | MEDIUM | desenho em Cytoscape, faixa de incidentes, dossiê |
| `agente/servidor.py` | Agente | regra-nova | MEDIUM | rotas `topologia`, `vizinhanca`, `mapas` e `ligacao` |
| `manifest.json`, `Module.php` | Registro de actions e menu | delta-de-contrato-externo | LOW | três actions e a entrada "Topologia Viva"; a entrada herdada continua |
| `package.json`, `.github/workflows/gates.yml`, `.gitlab-ci.yml` | Portões de CI | regra-nova | LOW | `build:viva`, `ci:viva`, e o `bundle-drift` passa a comparar também o `nt-viva.js` |
| `tools/check-xss.sh`, `tools/check-package.mjs`, `deploy.sh` | Portões de CI, empacotamento | regra-alterada | MEDIUM | o portão de XSS passa a enxergar os campos do contrato novo; pasta local `.impeccable` fica fora do pacote |
| `_reversa_sdd/contratos/topologia.schema.json`, `http-agente.md` | Contratos | delta-de-contrato-externo | LOW | campo `no.medido_por`, para a faixa dizer qual proxy caiu |
| `agente/tests/docker-compose.teste.yml`, `agente/tests/preparar_zabbix.py` | Agente | componente-novo | LOW | Zabbix 7.0 de teste com o módulo e o agente em modo amostra |

## Diff conceitual

**Módulo PHP.** Ganhou uma segunda página, ao lado da herdada. O PHP não calcula nada: busca a rede inteira no agente, recorta e filtra pelo que o usuário enxerga. O que o usuário não vê responde igual ao que não existe.

**Mapa.** Página nova, sem framework. Aplica só a diferença a cada 30 s e mantém posições e zoom.

**Portões.** O pacote novo entra na comparação de `bundle-drift`, e o portão de XSS cobre os campos do contrato.

## Preservadas

- A página herdada `network.topology.view` e todas as actions dela.
- A ordem de carga do Cytoscape entre `NT_ASSIGN_GUARD.on()` e `.off()`, repetida na view nova.
- `SharedConfig`, o padrão de CSRF e os portões herdados, que continuam verdes.

## Modificadas

- **Menu** (`Module.php`): duas entradas em Monitoring em vez de uma.
- **Portão de XSS** (`tools/check-xss.sh`): cobre os campos do contrato da Topologia Viva e ganhou autoteste.
- **Empacotamento** (`deploy.sh`, `tools/check-package.mjs`): pastas ocultas locais não entram no pacote.
- **Linguagem visual** (`roadmap.md` da 003): ligação presumida a 85% de opacidade, não 45%, para cumprir o contraste AA. A decisão visual fica com o mantenedor (pergunta em `BANCADA.md`).
