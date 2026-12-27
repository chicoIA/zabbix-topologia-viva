# Arquitetura

Confiança: 🟢 verificado no código ou em teste · 🟡 inferido · 🔴 a descobrir.

## 1. O módulo 🟢

Módulo de frontend do Zabbix em PHP 8 + JS sem framework. Id técnico, nome da pasta e nome do ZIP: `topologia_viva`; namespace `Modules\TopologiaViva` (013, D-02). Não renomeie depois da primeira instalação: a configuração fica presa ao id.

| Peça | Onde | O que interessa |
|---|---|---|
| Registro de actions | `manifest.json` | cada action nova precisa de entrada aqui |
| Menu | `Module.php` | entrada em Monitoring |
| Base das actions JSON | `actions/NetworkTopologyController.php` | use `jsonResponse()` e `rateLimitOk()` |
| Config compartilhada | `topology/SharedConfig.php` | `write($module, $chave, $valor)`; só Super Admin; fica em `module.config` |
| Exemplo de escrita com CSRF | `actions/TopologiaVivaConfig.php` | token no campo `nt_csrf`, só POST |
| Página | `views/topologia.viva.view.php` | ordem de carga: `nt-assign-guard.js` → `.on()` → `cytoscape.min.js` → `.off()`; sem isso o Zabbix 8 quebra |
| Empacotamento | `deploy.sh` | tudo que for ao ZIP fica **público** sob a raiz web |
| Portões de CI | `package.json` (`ci:*`), `.github/workflows/gates.yml` | rodam em cada push |

Do projeto original (v5.6.50) ficaram `NetworkTopologyController`, `SharedConfig`, `nt-assign-guard.js`, cinco portões e os templates `nt_bgp`, `nt_ospf` e `nt_vlan`, que o agente lê (013, D-01 e D-04). O original refazia a topologia a cada requisição, em PHP e sem memória entre leituras: por isso a correlação fica no agente.

## 2. O que passa a existir

```
 equipamentos ──SNMP/SSH/ICMP──► Zabbix (server + proxies)
                                    │  API JSON-RPC, token SOMENTE LEITURA
                                    ▼
                    ┌──────────  agente (container)  ──────────┐
                    │ coleta → provas → correlação → estado    │
                    │                     ▲            │       │
                    │      investigador IA┘         SQLite     │
                    │ (Thinker | Claude CLI | Codex CLI)       │
                    └───────────────┬──────────────────────────┘
                                    │ HTTP + Bearer (rede interna)
                                    ▼
        módulo PHP: confere permissão do usuário e filtra
                                    │ mesma origem, sessão do Zabbix
                                    ▼
        página "Topologia Viva": Cytoscape (mapa) + A2UI (mesa)
```

### Fronteiras

| Peça | Faz | Não faz |
|---|---|---|
| **Agente** (`agente/`, Python 3.12) | toda a lógica: provas, veredito, estado, mapas, A2UI | não lê permissão no Zabbix: nas rotas `GET` devolve a rede inteira; na mesa, recorta pelos hosts que o PHP informa em `usuario.hosts` (`mesa.Visao`). Não escreve no Zabbix |
| **PHP** (`actions/TopologiaViva*.php`; `topology/ClienteAgente.php`, `FiltroPermissao.php`, `PortaoMesa.php`) | busca no agente, filtra pelo que o usuário enxerga, valida CSRF e é o portão da mesa. Depois do filtro, recorta por mapa e por saltos (`FiltroPermissao::recorte`) e refaz a cobertura e o estado do mapa sobre o que sobrou | não cria ligação, prova, veredito nem estado de host |
| **Mapa** (`assets/js/viva/`) | desenha e atualiza | não decide estado |
| **Mesa** (`assets/js/mesa/`) | renderiza superfícies A2UI | não é carregada antes de alguém abrir |

### Onde o container roda

Qualquer lugar que alcance a API do Zabbix **e** seja alcançado pelo servidor web do Zabbix. Junto ou separado muda só a URL em duas configurações.

## 3. Módulos do agente

Um arquivo por assunto, sem camadas extras.

| Arquivo | Responsabilidade | Feature |
|---|---|---|
| `agente/config.py` | variáveis de ambiente, falha cedo se faltar | 001 |
| `agente/zabbix.py` | cliente da API; também lê o JSON de amostra | 001 |
| `agente/interfaces.py` | normaliza porta, VLAN, LAG e descrição | 001 |
| `agente/provas.py` | cada fonte vira lista de provas | 002 |
| `agente/correlacao.py` | provas → ligações, veredito, conflito, órfão | 002 |
| `agente/estado.py` | vivo, queda, epicentro, sombra, cego | 002 |
| `agente/papel.py` | o tipo do equipamento, pelo nome do host e pelo template (RD-34) | 013 |
| `agente/tipos.py` | os tipos de equipamento e de ligação, com os nomes, e o que uma pessoa definiu, que vale por cima do funil (RD-34 a RD-36). Os nomes são os de `assets/js/viva/tipos.js` | 013 |
| `agente/banco.py` | SQLite, nove tabelas: memória de provas, decisões, definições de tipo, diário das correções, hora em que cada estado começou, respostas da IA, coletas LLDP vazias, mapas guardados na mesa (os criados na página e os recortes aceitos, RD-30) e acessos dos agentes de fora | 002, 004 a 006, 009, 010, 012 e 013 |
| `agente/relatorio.py` | `python -m agente.relatorio`: cobertura e contagem por fonte, sem nomes | 002 |
| `agente/validar.py` | `python -m agente.validar`: o resultado do agente contra uma referência externa de ligações (NMS, planilha). Só contagens; os nomes, se pedidos, vão para um arquivo fora de repositório | 002 |
| `agente/servidor.py` | HTTP e laço de atualização; rota da escada, linha de execução do investigador e o `POST` da mesa | 001, 003, 004, 005 e 006 |
| `agente/coleta.py` | escada de coleta por host e leitores da saída SSH (MikroTik e Huawei) | 004 |
| `agente/ia.py`, `agente/investigador.py` | provedores e laço de ferramentas | 005 |
| `agente/prompts/investigador.md` | o prompt do investigador, editável sem mexer em código | 005 |
| `agente/mesa.py` | superfícies A2UI, ações e a visão de cada usuário (`Visao`) | 006 |
| `agente/conversa.py` | a conversa no mapa: as ações, o rascunho, o confirmar e o desfazer, com a vista de quem pede | 009, 012 e 013 |
| `agente/mcp.py` | as ações como ferramentas do servidor MCP | 009, 012 e 015 |
| `agente/trafego.py` | os itens de tráfego que uma pessoa associou a uma porta, e a chave que isso ensina (RD-38). Quem acha os itens sozinho e lê o histórico é o módulo: `topology/Trafego.php` e `actions/TopologiaVivaTrafego.php` | 015 |
| `agente/voz.py` | a voz no servidor: o motor do Hex como filho do agente, uma fala por vez (RD-37) | 014 |

## 4. Contratos

- `_reversa_sdd/contratos/topologia.schema.json`: a resposta do agente. Fonte da verdade.
- `_reversa_sdd/contratos/http-agente.md`: rotas, autenticação e erros.
- `agente/tests/fixtures/zabbix-amostra.json` + `gabarito.json`: entrada fictícia e resultado esperado, já validados contra o esquema. `zabbix-tipos.json` + `topologia-tipos.json`: o mesmo para os tipos de equipamento e de ligação (013).
