# Actions: Investigador de IA

> Identificador: `005-investigador-ia`
> Data: `2026-12-22`
> Roadmap: `_reversa_forward/005-investigador-ia/roadmap.md`

## Resumo

| Métrica | Valor |
|---|---|
| Total de ações | 13 |
| Paralelizáveis (`[//]`) | 5 |
| Maior cadeia de dependência | 6 |

## Fase 1, Preparação

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Escrever o prompt e os esquemas de resposta | - | `[//]` | `agente/prompts/investigador.md` | 🟢 | `[X]` |
| T002 | Somar as variáveis `IA_*` à configuração | - | `[//]` | `agente/config.py` | 🟢 | `[X]` |

## Fase 2, Testes

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T003 | Testar higienização e validador: nome de cliente, host fora do caso, prova inventada, teto | - | `[//]` | `agente/tests/test_investigador.py` | 🟢 | `[X]` |
| T004 | Testar o laço contra um servidor falso local: sucesso, ferramenta inválida, limite, 429, `tools` recusado | - | `[//]` | `agente/tests/test_ia.py` | 🟢 | `[X]` |

## Fase 3, Núcleo

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T005 | Criar o provedor compatível com OpenAI, com `tools` | T002, T004 | - | `agente/ia.py` | 🟢 | `[X]` |
| T006 | Criar os provedores por CLI | T005 | - | `agente/ia.py` | 🟡 | `[X]` |
| T007 | Criar a montagem do caso, a higienização e as ferramentas | T003 | - | `agente/investigador.py` | 🟢 | `[X]` |
| T008 | Criar o validador e a gravação de propostas e cache | T007 | - | `agente/investigador.py` | 🟢 | `[X]` |
| T009 | Criar a fila e os limites | T008 | - | `agente/investigador.py` | 🟢 | `[X]` |
| T010 | Criar nome e recorte de mapas | T008 | - | `agente/investigador.py` | 🟢 | `[X]` |

## Fase 4, Integração

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T011 | Rodar o investigador em linha de execução própria, após o ciclo de estrutura, sem atrasar o estado | T005, T009 | - | `agente/servidor.py` | 🟢 | `[X]` |
| T012 | Criar o alvo `cli` no Dockerfile e publicar `-cli` no workflow | T006 | `[//]` | `agente/Dockerfile` | 🟡 | `[X]` |

## Fase 5, Polimento

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T014 | Somar a `/saude` e ao log: casos, propostas, descartadas, tokens | T011 | - | `agente/servidor.py` | 🟢 | `[X]` |

## Notas de execução

- 2026-12-23: as 13 ações foram executadas na cópia de trabalho `wt/005`. Ficam com a bancada os 10 casos no Thinker e as perguntas da 005 em `BANCADA.md`.
- **Entrada no funil.** `correlacao.estruturar(leitura, lembradas, decisoes, propostas)`: as propostas são provas `ia` (`Prova.peso` leva a confiança, até 60). Elas entram **depois** das regras, uma a uma, por `correlacao._conferir`, e não mexem no que as regras fizeram: a que fala de um cabo que as regras já fizeram é dispensada, e só fica como texto de prova nele se o cabo estiver em conflito ou tiver sido aceito por uma pessoa; a que toca porta física que as regras já ligaram, par que uma pessoa rejeitou ou porta que saiu do Zabbix fica de fora; as outras formam ligação própria. `Estrutura.regras` guarda o que as regras fizeram, e `correlacao.conferir` dá ao validador o mesmo veredito do funil. O ciclo lê as propostas por referência de `Investigador.propostas` e refaz as ligações quando mudam, sem esperar a IA.
- **O investigador olha a rede sem a IA.** `investigador.Mundo` refaz a correlação sem propostas, na linha dele. Fila, material e cache não dependem do que a própria IA propôs: sem isso, uma proposta mudaria o material de outro caso e o cache nunca assentaria.
- **Material igual nos dois modos.** O caso do roadmap mais `vistos`: o host e cada candidato como `ver_host` os mostra. Com ferramentas a IA consulta além disso; em dossiê fechado é tudo o que recebe. O hash do cache é o desse material mais o texto do prompt e o modo (com ou sem ferramentas): editar o prompt refaz as perguntas, e resposta dada em dossiê fechado não vale para quando houver ferramentas. O número do caso (`"caso": "c1"`) vai na pergunta e fica fora do hash.
- **Cache revisto a cada ciclo.** O que fica guardado é a proposta como a IA a mandou. A cada ciclo, venha a resposta da IA ou do cache, ela passa de novo pelo validador em sessão limpa, com os dois hosts mostrados (`Sessao.rever`): se a prova citada, a porta ou a regra mudou, a proposta cai, mesmo quando a IA a viu por ferramenta e o hash do caso continua igual.
- **Validador (`investigador.Sessao`).** Guarda hosts e portas mostrados, e os textos mostrados de cada host, no caso e em cada resposta de ferramenta. Além do que o RF-05 pede: uma das pontas tem de ser o host do caso; porta precisa ter sido mostrada para aquele host; confiança acima de 60 entra como 60 (teto, não recusa); cada prova tem de estar no que foi mostrado de um dos dois hosts da proposta, e ao menos uma tem de ser porta ou descrição de um deles que traz o nome do outro (o nome do próprio host, palavra de rede ou texto de terceiro não ligam ninguém); trecho com `[…]` não vale como prova; e a conferência das regras (`correlacao.conferir`).
- **Decisões que a spec não trazia**, já escritas em `domain.md`: a `ia` não soma ponto nenhum, nem os da VLAN, e não participa da junção das regras (RD-15); proposta não abre conflito em porta física que as regras já ligaram, olhada onde a ligação é desenhada (RD-17); número de 6 dígitos ou mais é ocultado, contado através de pontuação e espaço (RD-26); par rejeitado não volta por proposta, com a porta ou a camada que for (RD-28).
- **Fila (RF-04).** Ambíguo: pendentes do mesmo host com os mesmos candidatos viram um caso; mais de 10 candidatos não vira caso. Conflito: uma porta física com dois ou mais hosts. Órfão com indício: uma porta dele cita palavra do nome de outro host, ou o contrário. Órfão sem indício só entra com ferramentas e se alguma descrição dele traz palavra de nome de host; se o provedor recusar `tools` no meio do ciclo, ele é pulado. `IA_CASOS_CICLO` conta perguntas novas, incluídas as de mapa e de SSH; resposta do cache não conta.
- **Limites (RF-08).** Por caso: 8 passos, 5 chamadas de ferramenta por passo e, como teto de tokens, o que resta do dia. O que um caso gastou antes de a IA falhar entra na conta do dia, em uma linha própria do cache (`sem-resposta:<dia>`), e vale depois de reiniciar.
- **Fila de decisão (RF-06).** `investigador.fila_de_decisao` traz as ligações que só a `ia` sustenta e as das regras que estão em conflito e a `ia` reforçou. Ligação das regras sem conflito não ganha prova `ia` nem entra na fila só porque a IA concordou com ela.
- **RF-09.** Cada comunidade com 2 hosts ou mais vira uma pergunta. Desde a RD-30 ela não é mapa: vem de `resultado.comunidades`, calculada entre os hosts com vizinhança que não estão em mapa do Zabbix nem de tag. As sugestões ficam em `Investigador.mapas` (`{"id": "ia:…", "nome", "origem": "ia", "hosts"}`); quem as aceita é a mesa (feature 006). O id sai dos hosts: sugestão com os mesmos hosts de outra é descartada. O nome é cortado em 40.
- **RF-10.** `Investigador.interpretar_ssh(saida, fabricante)` devolve `[{"porta_local", "vizinho", "porta_remota"}]`, só com o que existe literalmente e inteiro nas linhas de tabela (pedaço de porta, de índice ou de MAC não vale). O fabricante vai como um dos quatro do contrato, ou `outro`. As linhas são as de `coleta._linhas` (quebra só em `\n`), para um nome anunciado não abrir linha nova na tabela.
- **RF-10, a junção com a 004 (2026-12-23).** `investigador.casos` põe no fim da fila, uma por host, a saída do item `ssh.run[tv.ssh.vizinhos,…]` que `coleta.ler_vizinhos` não entende (a do item de menor itemid, a mesma que o funil lê). No ciclo, `Investigador.rodar` pergunta por `interpretar_ssh` e passa o que voltou por `investigador._do_ssh`: o nome lido é casado com um host pela RD-02, só pelo nome inteiro, exato ou pelo núcleo (ambíguo, ou que não é host, não vira nada; sufixo e IP não valem aqui, porque a higienização pode ter escondido parte do nome anunciado), a porta só fica se o Zabbix a conhece naquele host, e cada vizinho casado vira prova `ia` com o teto da fonte, conferida pelas regras (`correlacao.conferir`) como qualquer proposta. Porta com mais de um vizinho lido é segmento (RD-18): as propostas dela saem sem a porta local, para não abrirem conflito entre si. A pergunta conta em `IA_CASOS_CICLO` e o caso respondido conta em `casos`; a resposta fica no cache pelo hash das linhas higienizadas. Sem IA nada disso roda, e o host fica só com o degrau `formato_desconhecido`.
- **`/saude`.** Com IA ligada, soma `"investigador": {"casos", "propostas", "descartadas", "tokens"}`. Está em `_reversa_sdd/contratos/http-agente.md`.
- **Provedor (T005).** Conexão cortada, resposta que não é HTTP, JSON fundo demais e `usage` absurdo viram `ErroIA`; `usage` negativo não abate do gasto. O redirecionamento não é seguido, para a chave não ir a outro endereço. Erro 400 que fala em "tool" só vale como recusa de ferramentas enquanto o provedor nunca respondeu a um pedido com elas.
- **T006.** Opções do `claude` conferidas com `--help` (2.1.355 e 2.1.357) e as do `codex exec` no codex-cli 0.180.0, sem chamar modelo. A pergunta vai pela entrada padrão; o subprocesso recebe só `PATH`, `HOME`, `TMPDIR` e o token, roda em sessão própria e, no tempo limite, morre o grupo de processos inteiro. No `codex`, o sandbox somente leitura ainda lê arquivos: as ferramentas saem por `-c` (`features.shell_tool=false` e as outras de `ia.CODEX_SEM_FERRAMENTAS`), chaves da referência de configuração do Codex que **não** foram rodadas com a CLI. Conferir na bancada antes de usar `IA_PROVEDOR=codex` (pergunta em `BANCADA.md`).
- 2026-12-23, revisão da 005: 27 achados conferidos, um a um, com as sondas da revisão; correções e testes novos em `agente/tests/test_investigador.py` e `agente/tests/test_ia.py`. O que mudou está nas notas acima.
- **T012.** As duas imagens foram montadas uma vez: a padrão com 145 MB e sem Node; a `cli` com 1,07 GB. No Dockerfile o estágio padrão é o último.
- **Revisão do produto, higienização (T009).** A conta de dígitos da RD-26 atravessava pontuação e espaço, mas não letra: `00:1B:44:11:3A:B7` saía como `00:1[…]:44:11:3[…]7`, e inteiro quando algum host tinha uma letra solta no nome (`POP-A`), porque a letra entrava no vocabulário. Agora `investigador.higienizar` tira pela forma o MAC (`00:1b:…`, `00-1b-…`, `001b.…`, `001b-…` e os 12 colados) e o IPv6 (inteiro ou com `::`), e conta os dígitos também através de uma letra colada (`12345A67890`) e de palavra colada que não é do vocabulário (`12AB3456CD78`). Palavra do vocabulário continua cortando a conta: `100GE1/0/1` passa. Host que tem o MAC no nome continua citável, como o prefixo numérico. Nas linhas de SSH que vão à IA, o último dígito do MAC não sobra mais.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-23 | RF-10 ligado à escada da 004 | agente-python |
| 2026-12-23 | Revisão do produto: MAC, IPv6 e número com letra no meio na higienização | agente-python |
| 2026-12-24 | RF-09 lê as comunidades de `resultado.comunidades`, fora de `mapas` (RD-30, feature 010) | agente-python |
