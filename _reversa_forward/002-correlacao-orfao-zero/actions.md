# Actions: Correlação e órfão zero

> Identificador: `002-correlacao-orfao-zero`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/002-correlacao-orfao-zero/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 15 |
| Paralelizáveis (`[//]`) | 4 |
| Maior cadeia de dependência | 10 |

## Fase 1, Preparação

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Criar tabelas `ligacao_vista`, `decisao` e `cache_ia` com `CREATE TABLE IF NOT EXISTS` | - | `[//]` | `agente/banco.py` | 🟢 | `[X]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T002 | Escrever o teste do gabarito e a validação estrutural do contrato (`jsonschema` só como dependência de teste) | - | `[//]` | `agente/tests/test_gabarito.py` | 🟢 | `[X]` |
| T003 | Escrever testes de vazio, ambíguo, cego, memória, rejeição, CDP, BGP e `nt:uplink` | - | `[//]` | `agente/tests/test_correlacao.py` | 🟢 | `[X]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T004 | Criar índice de nomes e o casamento RD-01 a RD-03 | - | `[//]` | `agente/provas.py` | 🟢 | `[X]` |
| T005 | Extrair provas LLDP (walk e itens), CDP e rádio, com segmento | T004 | - | `agente/provas.py` | 🟢 | `[X]` |
| T006 | Extrair provas de mapa, par PTP, descrição, tag e roteamento | T005 | - | `agente/provas.py` | 🟢 | `[X]` |
| T007 | Juntar provas: confiança, conflito, LAG e identificador | T006 | - | `agente/correlacao.py` | 🟢 | `[X]` |
| T008 | Aninhar VLAN e tratar VLAN com destino diferente (RD-13) | T007 | - | `agente/correlacao.py` | 🟢 | `[X]` |
| T009 | Guardar provas com `visto_em`, devolvê-las ao funil antes da junção (RD-20) e aplicar decisões (RD-28) | T001, T008 | - | `agente/correlacao.py` | 🟢 | `[X]` |
| T010 | Garantir órfão zero e a cobertura, depois de memória e VLAN | T009 | - | `agente/correlacao.py` | 🟢 | `[X]` |
| T011 | Calcular estados, epicentro e sombra | T010 | - | `agente/estado.py` | 🟢 | `[X]` |
| T012 | Montar a lista de mapas | T010 | - | `agente/correlacao.py` | 🟡 | `[X]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T013 | Ligar tudo ao laço: estrutura refaz ligações, estado só recalcula estados | T011, T012 | - | `agente/servidor.py` | 🟢 | `[X]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T014 | Registrar por ciclo uma linha: hosts, cobertura, ligações por fonte, conflitos, duração | T013 | - | `agente/servidor.py` | 🟢 | `[X]` |
| T015 | Criar `python -m agente.relatorio`: cobertura e contagem por fonte, sem nomes | T013 | - | `agente/relatorio.py` | 🟢 | `[X]` |

## Notas de execução

- 2026-12-23: as 15 ações foram executadas na branch `codigo/002-correlacao-orfao-zero`. O relatório na rede real e a conferência das 20 ligações ficam com a bancada.
- O funil é `provas.extrair` → `correlacao.estruturar` → `estado.calcular`. As respostas do contrato (`topologia`, `vizinhanca`, `lista_de_mapas`, `ligacao`) são funções puras no fim de `agente/correlacao.py`; as rotas HTTP da 003 só as chamam com `coletor.resultado`.
- T008: a regra 1 da RD-11 (coleta SSH) entra com os leitores da feature 004. As fontes `ssh` e `ia` já têm base e lugar no funil, mas só ganham dados nas features 004 e 005.
- T009: a tabela `ligacao_vista` guarda a prova, como manda a RD-20. Sessão de roteamento de pé também é guardada, só para saber se "já esteve de pé" (RD-14); ela não volta sozinha ao funil.
- T013: `Coletor` ganhou o parâmetro `ciclo` e o atributo `resultado`. Se a correlação falhar, o resultado anterior continua valendo e o log traz só o tipo do erro e o lugar (RD-26).
- T014: a linha de log sai nos dois ritmos, de estrutura e de estado.
- Medido com rede sintética de 1.400 hosts e 29.400 portas: estrutura em 0,35 s e estado em 0,14 s.
- 2026-12-23, correções da revisão (T001, T003 a T009, T011 e T013 reabertas e fechadas de novo):
  - T005: interface VLAN que vê vários vizinhos não vira segmento; o próprio host e o nome ambíguo não contam como não monitorados; o mesmo vizinho anunciado duas vezes é um cabo só; o nome da porta local vem da tabela local antes do ifIndex, e a descrição local não vira nome; porta anunciada que o Zabbix não conhece só entra com forma de nome de interface; linha de walk pela metade é descartada.
  - T006 e T007: do rótulo de mapa só vai para a prova o lado que virou porta; segmento não conta como alvo no conflito (RD-17).
  - T008: a VLAN que cita o nome de qualquer porta mora nela (RD-11, regra 5). `porta_parecida` e a busca da porta única deixaram de varrer todas as interfaces a cada VLAN: com as 30 mil portas em 3 hosts, a estrutura caiu de 14,5 s para 1,0 s.
  - T009: a prova guarda o número da porta que anunciou (`Prova.local`). A lembrança é descartada quando a porta anuncia qualquer outro vizinho, host ou não, por qualquer fonte, e acompanha a porta quando o nome dela muda. `provas.extrair` passou a devolver também as portas que anunciam hoje.
  - T001, T011 e T013: banco só de leitura é recusado ao abrir, linha estragada vale como esquecida e falha do SQLite não derruba o ciclo; `icmpping` com `inf` não derruba o estado; a estrutura e a memória só trocam depois que o estado saiu; decisão nova na mesa refaz as ligações já no ciclo seguinte, mesmo de estado (RF-10).
  - Os casos ambíguos passaram a levar `candidatos` como tupla compartilhada (o JSON é o mesmo).
- **2026-12-24, VLAN com vários vizinhos (feature 007).** O T005 acima fazia de cada vizinho de uma interface VLAN uma prova `lldp`. A primeira coleta real do template no MikroTik mostrou que ali aparece a rede inteira da VLAN. A prova sai agora marcada (`Prova.compartilhada`), e `correlacao._da_vlan` decide: soma a VLAN ao cabo medido, ou une dois pedaços do mapa que não têm outro caminho, pela fonte `rede`. A VLAN de nome que não pode aparecer (RD-26), ou que o Zabbix ainda não descobriu, deixou de sair como cabo físico.
- **2026-12-24, mapa só com motivo (feature 010, RD-30).** A T012 criava, além dos mapas do Zabbix, um mapa por comunidade ("Vizinhança de …") e um por proxy para quem só tem gerência ("Só gerência: …"). O mantenedor não quer submapa sem motivo: `correlacao._mapas` agora só monta o mapa do Zabbix, o que a tag `tv:mapa` dos hosts pede e os guardados na mesa. As comunidades continuam calculadas e vão em `Estrutura.comunidades`, para o investigador.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-24 | VLAN com vários vizinhos: RD-18 nova, medida em uma torre | agente-python |
| 2026-12-24 | T012 refeita pela RD-30: nenhum mapa automático | agente-python |
