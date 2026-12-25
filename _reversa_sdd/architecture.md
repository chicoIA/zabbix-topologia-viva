# Arquitetura

Confiança: 🟢 verificado no código ou em teste · 🟡 inferido · 🔴 a descobrir.

## 1. O que existe (base v5.6.50) 🟢

Módulo de frontend do Zabbix em PHP 8 + JS sem framework. Id técnico e nome da pasta: `network_topology` (caminhos fixos no código, não renomeie).

| Peça | Onde | O que interessa |
|---|---|---|
| Registro de actions | `manifest.json` | cada action nova precisa de entrada aqui |
| Menu | `Module.php` | entrada em Monitoring |
| Base das actions JSON | `actions/NetworkTopologyController.php` | use `jsonResponse()`, `requireAjax()`, `throttle()` |
| Config compartilhada | `topology/SharedConfig.php` | `write($module, $chave, $valor)`; só Super Admin; fica em `module.config` |
| Exemplo de escrita com CSRF | `actions/NetworkTopologyLinks.php` | token no campo `nt_csrf`, só POST |
| Exemplo de página | `views/network.topology.view.php` | ordem de carga: `nt-assign-guard.js` → `.on()` → `cytoscape.min.js` → `.off()`; sem isso o Zabbix 8 quebra |
| Leitura de VLAN | `topology/VlanParser.php` | OIDs Q-BRIDGE e a armadilha das bitmasks |
| Leitura de LLDP | `topology/LldpEdgeBuilder.php` | referência de casos de borda; não é reaproveitado |
| Aviso de versão | `actions/NetworkTopologyUpdateCheck.php:49` | consulta as releases deste fork, `chicoIA/zabbix-topologia-viva` (trocado na 001) |
| Empacotamento | `deploy.sh` | tudo que for ao ZIP fica **público** sob a raiz web |
| Portões de CI | `package.json` (`ci:*`), `.github/workflows/gates.yml` | rodam em cada push |

O módulo original refaz a topologia a cada requisição, em PHP, por grupo de hosts (máximo 100 grupos) e sem memória entre leituras. Por isso a correlação nova fica fora dele.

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
| `agente/banco.py` | SQLite, cinco tabelas: memória de ligações, decisões, respostas da IA, coletas LLDP vazias e mapas guardados na mesa (os criados na página e os recortes aceitos, RD-30) | 002, 004, 005, 006 e 010 |
| `agente/relatorio.py` | `python -m agente.relatorio`: cobertura e contagem por fonte, sem nomes | 002 |
| `agente/validar.py` | `python -m agente.validar`: o resultado do agente contra uma referência externa de ligações (NMS, planilha). Só contagens; os nomes, se pedidos, vão para um arquivo fora de repositório | 002 |
| `agente/servidor.py` | HTTP e laço de atualização; rota da escada, linha de execução do investigador e o `POST` da mesa | 001, 003, 004, 005 e 006 |
| `agente/coleta.py` | escada de coleta por host e leitores da saída SSH (MikroTik e Huawei) | 004 |
| `agente/ia.py`, `agente/investigador.py` | provedores e laço de ferramentas | 005 |
| `agente/prompts/investigador.md` | o prompt do investigador, editável sem mexer em código | 005 |
| `agente/mesa.py` | superfícies A2UI, ações e a visão de cada usuário (`Visao`) | 006 |

## 4. Contratos

- `_reversa_sdd/contratos/topologia.schema.json`: a resposta do agente. Fonte da verdade.
- `_reversa_sdd/contratos/http-agente.md`: rotas, autenticação e erros.
- `agente/tests/fixtures/zabbix-amostra.json` + `gabarito.json`: entrada fictícia e resultado esperado, já validados contra o esquema.
