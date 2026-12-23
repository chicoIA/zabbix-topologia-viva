# Actions: Escada de coleta

> Identificador: `004-escada-de-coleta`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/004-escada-de-coleta/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 9 |
| Paralelizáveis (`[//]`) | 4 |
| Maior cadeia de dependência | 4 |

## Fase 1, Preparação

Sem ações nesta fase.

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Testar a classificação com um caso por degrau | - | `[//]` | `agente/tests/test_coleta.py` | 🟢 | `[X]` |
| T002 | Testar leitura de saídas SSH fictícias de MikroTik e Huawei | - | `[//]` | `agente/tests/test_ssh.py` | 🟡 | `[X]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T003 | Criar a classificação em degraus | T001 | - | `agente/coleta.py` | 🟢 | `[X]` |
| T004 | Criar os leitores SSH e ligar à fonte `ssh` | T002, T003 | - | `agente/coleta.py` | 🟡 | `[X]` |
| T005 | Criar o template SNMP em YAML 7.0 | - | `[//]` | `templates/tv_vizinhanca_snmp.yaml` | 🟢 | `[X]` |
| T006 | Criar o template SSH com macros `{$TV.SSH.USUARIO}`, `{$TV.SSH.SENHA}` (secreta) e `{$TV.SSH.COMANDO.*}` | - | `[//]` | `templates/tv_vizinhanca_ssh.yaml` | 🟡 | `[X]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T007 | Criar a rota `GET /api/v1/coleta` | T003 | - | `agente/servidor.py` | 🟢 | `[X]` |
| T008 | Mostrar a escada na página; criar `actions/TopologiaVivaColeta.php` (só Super Admin) e registrá-la no `manifest.json` | T007 | - | `assets/js/viva/escada.js` | 🟢 | `[X]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T010 | Escrever `docs/COLETA.md`: passo a passo por fabricante | T004 | - | `docs/COLETA.md` | 🟡 | `[X]` |

## Notas de execução

Parte Python (T001 a T004 e T007). O que a tabela de degraus do roadmap não dizia e o código decidiu:

- **Quem entra na escada:** host sem nenhuma ligação provada por `lldp`, `cdp`, `ssh` ou `radio`, vista de qualquer ponta. Duas exceções, para o host cuja própria coleta roda sem proveito mesmo com a ligação no mapa: `formato_desconhecido`, e o item LLDP vazio em duas coletas seguidas (RD-19), que mantém o host em `liberar_mib`, ou em `ssh` se ele tiver a tag, ainda que a outra ponta o enxergue ou a memória guarde a ligação (RD-20).
- **Ordem:** `cego` → `formato_desconhecido` → `ssh` → `liberar_mib` → `aplicar_snmp` → `tag`. A tag `tv:sem-lldp-snmp` vence `liberar_mib` e `aplicar_snmp`.
- **`cego`** é o host de proxy fora, como na tabela do roadmap. `icmpping` parado com o proxy no ar deixa o nó `cego` no mapa (RD-22) e não muda o degrau.
- **`liberar_mib`** conta coletas do `tv.lldp.rem.walk` pelo `lastclock`. Coleta vazia é a que não traz linha com valor: texto em branco, só aviso do SNMP ou só valores vazios. A contagem fica na memória do processo (`servidor.Ciclo.vazias`); reiniciado o agente, o host volta a `liberar_mib` na coleta seguinte. Enquanto há uma coleta vazia só, ou o item ainda não coletou, o host fica em `aplicar_snmp`, com o motivo dizendo que o template já está vinculado.
- **Fabricante conhecido**, para o degrau `ssh`, é o que o template SSH atende: MikroTik, Huawei e Datacom. Ubiquiti sem SNMP cai em `tag`. O fabricante vem só do nome do template: o `sysDescr` da D-04 não está na leitura.
- **`tag`** é o último degrau: também recebe o host cuja coleta funciona e não mostra nenhum host do Zabbix, e o host de fabricante sem SSH que tem a tag `tv:sem-lldp-snmp`. Ele acaba quando o host declara o vizinho: com prova de fonte `tag` vinda dele, o host sai da escada. Nos outros degraus a tag não tira o host da lista.
- **Fonte `ssh`:** usa as mesmas regras do LLDP (segmento da RD-18, RD-26). Do `ssh.run[tv.ssh.vlans,…]` só sai a porta-mãe (RD-11, regra 1); o id da VLAN continua vindo do nome (RD-10).
- **Depois da revisão:** porta local de nome livre é reconhecida por um resumo do nome (`ssh-` + 8 dígitos do SHA-256), que serve ao segmento e à memória sem mostrar o nome; mãe de VLAN que é bridge (pelo nome, `bridge*` ou `br*`) ou outra VLAN não vale pela regra 1; de chave repetida vale a primeira nos vizinhos e a última nas VLANs; a saída quebra só em `\n` e perde a última linha quando bate em 65.535 caracteres; `GE` e `XGE` só vão por extenso se o Zabbix não conhecer a porta pelo nome curto; de dois itens de vizinhos no mesmo host vale o de menor itemid, no funil e na escada.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-23 | Notas de execução atualizadas depois da revisão da parte Python | agente-python |
