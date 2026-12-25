# Actions: Zabbix 8.0

> Identificador: `008-zabbix-8`
> Data: `2026-12-24`
> Roadmap: `_reversa_forward/008-zabbix-8/roadmap.md`

## Ações

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Comparar, na fonte oficial, tudo o que a nossa parte usa do Zabbix no 7.0 e no 8.0 | - | `[//]` | - | 🟢 | `[X]` |
| T002 | Subir o ambiente de teste no 7.0 ou no 8.0 | - | `[//]` | `agente/tests/docker-compose.teste.yml`, `zabbix8.env` | 🟢 | `[X]` |
| T003 | Agente: walk vazio do 8.0, proxies escondidos e `icmppingretry` | T001 | `[//]` | `agente/zabbix.py`, `agente/estado.py` | 🟢 | `[X]` |
| T004 | Página: nome de proxy sem acesso, letra, altura do mapa e tema Dark blue | T001 | `[//]` | `topology/FiltroPermissao.php`, `actions/TopologiaVivaDados.php`, `assets/` | 🟢 | `[X]` |
| T005 | Guia de migração e documentos nas duas versões | T001 | `[//]` | `docs/ZABBIX8.md` | 🟢 | `[X]` |
| T006 | Rodar no 8.0 de teste: página, permissões, escada, mesa e coleta simulada | T002 a T005 | - | `agente/tests/conferir_zabbix.py`, `conferir_coleta.py`, `snmp_de_mentira.py` | 🟢 | `[X]` |
| T007 | Corrigir o que a T006 mostrar | T006 | - | `agente/zabbix.py`, `coleta.py`, `templates/`, `agente/README.md` | 🟢 | `[X]` |

## Notas de execução

- **T001.** 30 pontos levantados e conferidos um a um contra o código das duas versões: 26 valem, que sem os repetidos são 16, e 4 não atingem o nosso código. Mais de cem coisas foram conferidas e não mudam, entre elas os cinco métodos da API com os campos que o agente pede, o cabeçalho de autenticação, o token CSRF, o menu, a carga do módulo e o YAML no formato 7.0.
- **T004.** O mapa já crescia a cada medida com a página rolada, também no 7.0. Corrigido junto, porque medir a cada ciclo tornaria isso visível.
- **T006.** Zabbix 8.0.1 e 7.0.33 recém-instalados, lado a lado, com as imagens oficiais. Para o Super Admin, as 1.327 informações que a página recebe são iguais nas duas versões; para o restrito, só o nome do proxy muda. Nenhum aviso do PHP 8.5, com o registro do Zabbix de teste alterado para gravar todos, e provado com um aviso plantado.
- **T007.** O que só apareceu rodando: (1) a tabela que esvazia deixa o valor antigo no item, e uma falha no meio da coleta seguinte o traz de volta; (2) a coleta vazia não tem hora na API, e a conta pela hora cheia contava uma como duas; (3) o usuário criado como o `agente/README.md` mandava não enxerga os templates, e a escada perdia o fabricante, também no 7.0; (4) nove templates herdados falham na primeira importação de um Zabbix novo, também no 7.0: o projeto de base trocou entre si os UUID de fábrica dos grupos "Templates" e "Templates/Network devices", lidos de um banco já alterado. Corrigidos nos doze arquivos.
- **Revisão da T006 e da T007.** Nove achados de um revisor independente, todos tratados. Os roteiros ficaram mais rígidos: cada equipamento tem de ver o vizinho na própria coleta, um deles em SNMPv1; o aviso do PHP é reconhecido no formato em que o Zabbix o mostra; e a falha no meio da tabela entrou no roteiro da coleta.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial; T001 a T005 feitas | reversa |
| 2026-12-24 | T006 e T007 feitas | bancada |
