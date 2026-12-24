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
| T006 | Rodar no 8.0 de teste: página, permissões, escada, mesa e coleta simulada | T002 a T005 | - | `BANCADA.md` | 🔴 | `[ ]` |
| T007 | Corrigir o que a T006 mostrar | T006 | - | - | 🔴 | `[ ]` |

## Notas de execução

- **T001.** 30 pontos levantados e conferidos um a um contra o código das duas versões: 26 valem, que sem os repetidos são 16, e 4 não atingem o nosso código. Mais de cem coisas foram conferidas e não mudam, entre elas os cinco métodos da API com os campos que o agente pede, o cabeçalho de autenticação, o token CSRF, o menu, a carga do módulo e o YAML no formato 7.0.
- **T004.** O mapa já crescia a cada medida com a página rolada, também no 7.0. Corrigido junto, porque medir a cada ciclo tornaria isso visível.
- **T006** pede as imagens oficiais do Zabbix 8.0 (103 MB) na máquina de teste.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial; T001 a T005 feitas | reversa |
