# Legacy impact: Mesa de investigação (A2UI)

> Identificador: `006-mesa-a2ui`
> Data: `2026-12-23`
> Política de edição no momento da execução: `allowLegacyEdits: true`, `allowedPaths: []` (projeto inteiro liberado)

## Arquivos afetados

| Arquivo afetado | Componente | Tipo | Severidade | Justificativa |
|---|---|---|---|---|
| `agente/mesa.py` | Agente (`architecture.md` §3) | componente-novo | HIGH | monta as cinco superfícies e grava decisão de pessoa; é o único ponto em que o agente recorta por usuário (`Visao`) |
| `agente/servidor.py`, `agente/banco.py`, `agente/correlacao.py` | Agente | regra-nova | MEDIUM | `POST /api/v1/a2ui`, conexão própria da mesa com o SQLite, tabela `mapa_aceito` e mapa de origem `ia` no fim da lista |
| `actions/TopologiaVivaMesa.php`, `topology/PortaoMesa.php`, `topology/ClienteAgente.php`, `manifest.json` | PHP (`architecture.md` §2) | componente-novo | HIGH | portão da mesa: perfil, CSRF, lista fechada de ações e superfícies, e `usuario.hosts` escrito pelo PHP |
| `assets/js/mesa/` (`carga.js`, `catalogo.js`, `logica.js`, `principal.js`), `assets/js/dist/nt-mesa.js` | Mesa (`architecture.md` §2) | componente-novo | MEDIUM | painel em A2UI com catálogo próprio, em pacote separado, baixado no primeiro clique |
| `assets/js/viva/principal.js`, `assets/js/viva/estilo.js`, `assets/css/topologia-viva.css`, `views/topologia.viva.view.php` | Mapa | regra-nova | LOW | botão "Mesa", três eventos entre mapa e mesa e o realce da linha |
| `package.json`, `package-lock.json`, `THIRD-PARTY-LICENSES.md` | Empacotamento | regra-nova | MEDIUM | `@a2ui/lit`, `@a2ui/web_core`, `lit` e `zod` fixados; `build:mesa` com o desvio de `zod` |
| `.github/workflows/gates.yml`, `.gitlab-ci.yml` | Portões de CI | regra-nova | LOW | o `bundle-drift` passou a cobrir o `nt-mesa.js`; o `ci:viva` roda os testes da mesa |
| `_reversa_sdd/contratos/http-agente.md`, `_reversa_forward/003-mapa-vivo/interface-php-js.md` | Contratos | delta-de-contrato-externo | MEDIUM | rota `a2ui`, erro `500 erro_interno`, `origem` `ia` em `/api/v1/mapas` e a action `topologia.viva.mesa` |
| `agente/tests/test_mesa.py`, `tests/PortaoMesaTest.php`, `tools/testes/mesa.test.mjs` | Testes | componente-novo | LOW | superfícies contra os exemplos do `catalogo.md`, portão e peso do pacote, tudo sem rede |

## Diff conceitual

**Agente.** Ganhou a única rota de escrita, `POST /api/v1/a2ui`. Ela devolve sempre a tela inteira, montada por código: a IA não gera A2UI, e o texto dela entra só como valor de dado. Aceitar, rejeitar, resolver conflito e aceitar mapa gravam no SQLite com autor e hora, e valem no ciclo seguinte. Até a 005 o agente não sabia quem pedia; na mesa ele recebe do PHP `usuario.hosts` e não cita host fora da lista.

**PHP.** Uma action nova faz de portão. Só Super Admin decide e abre fila, conflito, escada e mapas; usuário comum só abre o dossiê de ligação cujas duas pontas enxerga. A recusa do portão é `403`; as outras falhas seguem em `200` com `{"erro","detalhe"}`.

**Mesa e mapa.** O pacote `nt-mesa.js` não viaja com a página: o `nt-viva.js` leva só o botão e a carga sob demanda. Mapa e mesa conversam por três eventos locais (`tv:ligacao-escolhida`, `tv:realcar`, `tv:mesa-decidiu`), sem ir ao agente.

**Empacotamento.** O build tem três pacotes. O A2UI só fecha com o desvio de `zod` no esbuild (`_reversa_forward/006-mesa-a2ui/prova/`).

## Preservadas

- O gabarito da 002 e todas as rotas `GET` do agente, que continuam devolvendo a rede inteira, sem saber de usuário.
- O filtro de permissão do PHP para o mapa (`topology/FiltroPermissao.php`), como a 003 deixou.
- RD-15, RD-17, RD-20, RD-27, RD-28 e RD-29, como escritas: a mesa grava decisões, e quem as aplica continua sendo o funil.
- O dossiê simples da 003, que segue abrindo quando a mesa está fechada.

## Modificadas

- **Fronteira do agente** (`architecture.md` §2): "não conhece permissões de usuário" deixou de valer na mesa. O agente continua sem ler permissão no Zabbix, mas recorta a tela pelos hosts que o PHP informa.
- **Contrato HTTP** (`contratos/http-agente.md`): o agente passou a ter um `POST`; `/api/v1/mapas` ganhou a origem `ia`.
- Nenhuma regra `RD-nn` de `domain.md` mudou nesta feature.
