# Actions: Mapas com motivo

> Identificador: `010-mapas-com-motivo`
> Data: `2026-12-24`
> Roadmap: `_reversa_forward/010-mapas-com-motivo/roadmap.md`

## Ações

| ID | Descrição | Dependências | Paralelismo | Arquivo alvo | Confidência | Status |
|----|-----------|--------------|-------------|--------------|-------------|--------|
| T001 | Escrever a RD-30 e acertar os contratos: `origem` passa a ser `zabbix`, `tag`, `manual` ou `ia` | - | `[//]` | `_reversa_sdd/domain.md`, `contratos/`, `_reversa_forward/002-correlacao-orfao-zero/` | 🟢 | `[X]` |
| T002 | Agente: mapa só do Zabbix, da tag `tv:mapa` do host e dos guardados na mesa; comunidades fora de `mapas` | T001 | - | `agente/correlacao.py`, `estado.py`, `investigador.py` | 🟢 | `[X]` |
| T003 | Agente: a origem do mapa no banco, as ações `salvar_mapa` e `apagar_mapa` e a lista dos guardados na superfície `mapas` | T002 | - | `agente/banco.py`, `mesa.py`, `servidor.py` | 🟢 | `[X]` |
| T004 | PHP: as duas ações no portão, com a validação, e o filtro de permissão dos mapas pelas quatro origens | T001 | `[//]` | `topology/PortaoMesa.php`, `FiltroPermissao.php`, `actions/TopologiaVivaDados.php` | 🟢 | `[X]` |
| T005 | Mesa: `salvar_mapa` e `apagar_mapa` avisam o mapa | T003 | `[//]` | `assets/js/mesa/logica.js` | 🟢 | `[X]` |
| T006 | Amostra com a tag em oito hosts, testes de cada regra e roteiro do Zabbix de teste | T002 a T005 | - | `agente/tests/`, `tests/`, `tools/testes/mesa*.test.mjs` | 🟢 | `[X]` |
| T007 | Documentos: o contrato das duas ações no catálogo da mesa, e como criar um submapa | T003, T004 | `[//]` | `_reversa_forward/006-mesa-a2ui/catalogo.md`, `README.md`, `agente/README.md`, `docs/COLETA.md` | 🟢 | `[X]` |
| T008 | Página: o diálogo **Criar mapa**, a partir do catálogo | T007 | - | `assets/js/viva/` | 🔴 | `[ ]` |
| T009 | Refazer o pacote da mesa e rodar o roteiro no Zabbix de teste, 7.0 e 8.0 | T005, T008 | - | `assets/js/dist/nt-mesa.js`, `agente/tests/conferir_zabbix.py` | 🟡 | `[ ]` |

## Notas de execução

- **T002.** `correlacao._mapas` devolve os mapas e, à parte, as comunidades. A tag é lida de `host["tags"]`, o que `host.get` entrega com `selectTags`: só as do cadastro do host. Para as visões do mesmo equipamento (RD-02) vale a principal, como no mapa do Zabbix. Os mapas guardados na mesa não tiram host das comunidades: o investigador monta o mundo dele só com a leitura, sem os mapas guardados, como já era com o recorte aceito.
- **T003.** A tabela `mapa_aceito` foi reaproveitada, com a coluna `origem`; o banco de antes ganha a coluna na primeira abertura (`ALTER TABLE`), e o que há nele é `ia`. As funções do banco mudaram de nome com o que guardam: `guardar_mapa`, `mapas_guardados` e `apagar_mapa`. O aviso das ações de mapa passou a ser um `Text` próprio (`/aviso`), também no `aceitar_mapa`, que antes o colava no `resumo`.
- **T004.** O filtro deixou de refazer id e nome de mapa: nenhuma das quatro origens tira o id dos hosts visíveis. Com isso saiu também a reordenação, e a ordem é a do agente. Origem fora das quatro não passa, nem para o Super Admin: é o que acontece com os mapas automáticos de um agente ainda não atualizado. O nome de proxy trocado em nome de mapa (`semNomeDeProxy`, Zabbix 8.0) saiu, porque só o "Só gerência" o levava.
- **T004, nome do mapa.** O portão faz a limpeza do agente e manda o contexto remontado. A classe de caracteres do PHP deixa de fora o `\p{Cn}`: uma letra que o PCRE daquele PHP ainda não conhece segue como veio, e quem decide é o agente.
- **T005.** Só a lista `DECISOES` mudou. O pacote `assets/js/dist/nt-mesa.js` **não** foi refeito nesta entrega: a tela nova não precisa dele, porque só usa componentes que a mesa já tinha, e o teste a desenha com o pacote atual. O que falta até o build é o aviso ao mapa depois dessas duas ações.
- **T006.** Na amostra: `Anel ALFA` em 101, 102 e 114, `Torre ETA` em 107 e 108, e `Acesso DELTA` em 104, 111 e 113. O 111 é o host que o usuário restrito do roteiro não enxerga: é nesse mapa que se vê a permissão parcial. O gabarito de ligações não mudou. Com os mapas de tag, a amostra ficou com uma comunidade só (105 e 106), e as contas de perguntas e tokens de quatro testes do investigador foram refeitas.
- **T006, cada teste novo falha no código de antes.** Conferido em uma cópia, com os arquivos de produção voltados ao commit anterior e os testes, a amostra e os documentos como estão: no agente falham os 9 testes novos e mais 13 que foram reescritos ou ajustados; no PHP, os três arquivos de teste alterados; no JS, o teste da decisão. Os dois testes novos do JS conferem o catálogo contra o que a mesa já tinha, e falham com o catálogo de antes.
- **T007.** Os blocos `pedido=` do catálogo são lidos por máquina, como os `exemplo=`: o teste do portão e o do agente mandam cada pedido como está escrito, e a resposta do agente tem de ser a do exemplo.

## Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial; T001 a T007 feitas | agente-python |
