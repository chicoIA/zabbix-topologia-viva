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
- **`liberar_mib`** conta coletas do `tv.lldp.rem.walk` pelo `lastclock`. Coleta vazia é a que não traz linha com valor: texto em branco, só aviso do SNMP ou só valores vazios. A contagem fica no SQLite (tabela `coleta_vazia`, por `banco.vazias` e `banco.guardar_vazias`), e o `servidor.Ciclo` a relê ao subir: reiniciar o agente não recomeça a conta. Enquanto há uma coleta vazia só, ou o item ainda não coletou, o host fica em `aplicar_snmp`, com o motivo dizendo que o template já está vinculado.
- **Fabricante conhecido**, para o degrau `ssh`, é o que o template SSH atende: MikroTik, Huawei e Datacom. Ubiquiti sem SNMP cai em `tag`. O fabricante vem só do nome do template: o `sysDescr` da D-04 não está na leitura.
- **`tag`** é o último degrau: também recebe o host cuja coleta funciona e não mostra nenhum host do Zabbix, e o host de fabricante sem SSH que tem a tag `tv:sem-lldp-snmp`. Ele acaba quando o host declara o vizinho: com prova de fonte `tag` vinda dele, o host sai da escada. Nos outros degraus a tag não tira o host da lista.
- **Fonte `ssh`:** usa as mesmas regras do LLDP (segmento da RD-18, RD-26). Do `ssh.run[tv.ssh.vlans,…]` só sai a porta-mãe (RD-11, regra 1); o id da VLAN continua vindo do nome (RD-10).
- **Depois da revisão:** porta local de nome livre é reconhecida por um resumo do nome (`ssh-` + 8 dígitos do SHA-256), que serve ao segmento e à memória sem mostrar o nome; mãe de VLAN que é bridge (pelo nome, `bridge*` ou `br*`) ou outra VLAN não vale pela regra 1; de chave repetida vale a primeira nos vizinhos e a última nas VLANs; a saída quebra só em `\n` e perde a última linha quando bate em 65.535 caracteres; `GE` e `XGE` só vão por extenso se o Zabbix não conhecer a porta pelo nome curto; de dois itens de vizinhos no mesmo host vale o de menor itemid, no funil e na escada.
- **RF-05, a junção com a 005 (2026-12-23).** A saída SSH que nenhum leitor entende entra no fim da fila do investigador (`investigador.casos`, tipo `ssh`), uma por host. A IA só lê a tabela (005, RF-10); quem casa o nome com um host é a RD-02, e o que sai é proposta `ia`, com o teto da fonte, para a fila de decisão da mesa. Não vira prova `ssh` (RD-14): por isso o host continua no degrau `formato_desconhecido`, com ou sem IA, até existir leitor para o formato. Com IA ligada só o motivo muda, e diz que o investigador tenta ler.
- **Revisão do produto, T005 e T006:** os dois templates só passavam pela conferência de estrutura. O `tools/check-templates.mjs` ganhou a regra 6, só para `templates/tv_*.yaml`: as chaves dos itens são as quatro que o agente lê (conferidas contra o texto de `agente/coleta.py` e `agente/provas.py`), o nome do template é o que a escada sugere, a senha do SSH é macro `SECRET_TEXT` sem valor no arquivo, o usuário é macro sem valor, cada item SSH roda um comando só, de leitura, vindo de macro, e os intervalos são 1 h (SNMP) e 6 h (SSH). O autoteste da regra estraga o template de cinco jeitos e exige que cada um seja acusado.
- **Revisão do produto, T010:** a seção 6 de `docs/COLETA.md` dava a entender que, com IA, o host saía de `formato_desconhecido`. Ele fica no degrau com ou sem IA; o que a IA lê vira proposta de confiança 60, para a mesa.
- **Revisão do produto, degrau `aguardar_coleta` (T003).** O host que já tem o template e ainda não tem coleta ficava em `aplicar_snmp` (item LLDP à espera da segunda coleta) ou em `ssh` (item SSH sem saída), com o motivo dizendo "já está vinculado". As duas telas escrevem uma ação por degrau, e a desses dois é vincular o template: ação e motivo se contradiziam, e o host entrava na lista de "Copiar lista" de quem ia vincular. Agora esses dois casos saem como `aguardar_coleta`, com `template` nulo e os mesmos motivos; `aplicar_snmp` e `ssh` voltam a ser só o que a tabela do roadmap diz. O degrau novo está em `_reversa_sdd/contratos/http-agente.md` e em `agente/README.md`. **Falta fora do Python:** a linha dele na tabela do roadmap e em `docs/COLETA.md`, e o texto em `assets/js/viva/escada.js` (até lá o diálogo mostra o grupo no fim, com o código do degrau como título).

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-23 | Notas de execução atualizadas depois da revisão da parte Python | agente-python |
| 2026-12-23 | Contagem de coletas vazias no SQLite; junção do RF-05 com o investigador (005) | agente-python |
| 2026-12-23 | Revisão do produto: regra 6 do `check-templates.mjs` e seção 6 de `docs/COLETA.md` | rede |
| 2026-12-23 | Revisão do produto: degrau `aguardar_coleta` para o host que já tem o template | agente-python |
- **2026-12-24, rádios (feature 007).** O texto acima fica como registro. O que mudou: rádio airOS, com ou sem SNMP, cai em `roteador` e não em `aplicar_snmp` nem em `tag`; o template SNMP tem quatro itens (`tv.ip.walk` e `tv.if.walk` são os novos), e a regra 6 do `tools/check-templates.mjs` confere as seis chaves.
- **2026-12-24, um template por fabricante (feature 007).** `templates/tv_vizinhanca_snmp.yaml` traz agora três templates com as mesmas quatro chaves: o comum, o do MikroTik (com a tabela `/ip neighbor` no item de vizinhos) e o do Datacom (com a LLDP-V2-MIB). A escada diz qual vincular em cada host, e a regra 6 do `tools/check-templates.mjs` confere o nome dos três.
