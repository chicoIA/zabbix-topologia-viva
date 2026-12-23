# Legacy impact: Escada de coleta

> Identificador: `004-escada-de-coleta`
> Data: `2026-12-23`
> Política de edição no momento da execução: `allowLegacyEdits: true`, `allowedPaths: []` (projeto inteiro liberado)

## Arquivos afetados

| Arquivo afetado | Componente | Tipo | Severidade | Justificativa |
|---|---|---|---|---|
| `agente/coleta.py` | Agente (`architecture.md` §3) | componente-novo | MEDIUM | classificação em degraus e leitores SSH de MikroTik e Huawei |
| `agente/provas.py`, `correlacao.py`, `zabbix.py`, `servidor.py` | Agente | regra-nova | MEDIUM | fonte `ssh` no funil, RD-11 regra 1 e rota `/api/v1/coleta` |
| `templates/tv_vizinhanca_snmp.yaml`, `tv_vizinhanca_ssh.yaml` | Templates | componente-novo | MEDIUM | coleta por SNMP e por SSH; o de SSH roda comando em equipamento, só de leitura |
| `actions/TopologiaVivaColeta.php`, `assets/js/viva/escada.js` | Módulo PHP, Mapa | componente-novo | LOW | a escada na página, só para Super Admin |
| `manifest.json`, `views/topologia.viva.view.php`, `assets/js/viva/principal.js` | Registro de actions, Mapa | delta-de-contrato-externo | LOW | action `topologia.viva.coleta` e chave `urls.coleta` |
| `docs/COLETA.md`, `agente/tests/fixtures/ssh/*` | Documentação, testes | componente-novo | LOW | passo a passo por fabricante e amostras fictícias de saída |
| `_reversa_sdd/domain.md` | Domínio | regra-alterada | LOW | RD-11, RD-14 e RD-19 (ver "Modificadas") |

## Diff conceitual

**Agente.** Para cada host sem vizinhança provada por `lldp`, `cdp`, `ssh` ou `radio`, o agente diz qual é o próximo meio de coleta e por quê. A saída do `ssh.run` passa a ser lida por regra e vira prova `ssh`.

**Templates.** Dois templates novos no grupo próprio `Templates/Topologia Viva`. Os herdados não mudaram, e o portão `ci:templates` continua verde.

## Preservadas

- Os templates herdados e o grupo `Templates/Network devices`.
- `topology/VlanParser.php` e `topology/LldpEdgeBuilder.php`, que seguem só como referência.

## Modificadas

- **RD-11, regra 1:** a coleta SSH não vale quando a interface-mãe informada é bridge ou outra VLAN.
- **RD-14:** a chave real da fonte `ssh` é `ssh.run[tv.ssh.*`, não `tv.ssh.*`.
- **RD-19:** walk que traz só aviso do SNMP ou só valores vazios conta como vazio.
- **RF-01 da 004:** o aceite cita `radio`, como o cenário do rádio já pedia, e a saída do degrau `tag`.
