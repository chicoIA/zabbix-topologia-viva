# Requirements: Mapas com motivo

> Identificador: `010-mapas-com-motivo`
> Data: `2026-12-24`
> Pasta da extração reversa: `_reversa_sdd/`
> Confidência: 🟢 CONFIRMADO, 🟡 INFERIDO, 🔴 LACUNA

## 1. Resumo executivo

Um mapa (submapa) só existe quando há motivo: é um mapa do Zabbix, uma tag do host o pede, ou uma pessoa o criou escolhendo os hosts. Os mapas automáticos, um por comunidade de vizinhança e um por proxy, deixam de existir. O host que não está em mapa nenhum fica no mapa total.

Nas palavras do mantenedor, em 2026-12-24: "Sobre os mapas, submapas: eu posso usar os mapas do Zabbix, ou eu posso definir uma tag para ser usada como criação de mapa; ou eles podem ficar no mapa total, que é todos os hosts tentando ser assimilados. Essa deve ser a lógica. Não devem ser criados submapas aleatórios ou sem nenhum motivo. A tag é uma tag do host, tá? Coloca isso bem claro. Ou eu posso criar um mapa e escolher quais hosts vão entrar nele."

## 2. Contexto a partir do legado

| Fonte | Trecho relevante | Confidência |
|---|---|---|
| `_reversa_forward/002-correlacao-orfao-zero/`, RF-11, D-04 e D-05 | até aqui, além dos mapas do Zabbix, um mapa por comunidade ("Vizinhança de …", com o nome escolhido por desempate) e um por proxy para quem só tem gerência ("Só gerência: …"), para todo host estar em ao menos um | 🟢 |
| `agente/zabbix.py` | o agente já recebe as tags do cadastro de cada host (`host.get` com `selectTags`) | 🟢 |
| `_reversa_forward/006-mesa-a2ui/` | a mesa já guarda o recorte da IA que uma pessoa aceita (tabela `mapa_aceito`); aceito por engano, só saía mexendo no SQLite | 🟢 |
| `_reversa_forward/005-investigador-ia/`, RF-09 | o investigador sugeria recortes a partir dos mapas automáticos de comunidade | 🟢 |

## 4. Regras de negócio

A RD-30 de `_reversa_sdd/domain.md`, escrita com esta feature. **A tag é do host: é posta no cadastro do próprio host no Zabbix, na aba Tags.** Tag de item, de trigger ou herdada de template não vale.

## 5. Requisitos Funcionais

| ID | Requisito | Prioridade | Critério de aceite | Confidência |
|---|---|---|---|---|
| RF-01 | Mapa do Zabbix, como já era | Must | `zabbix:<sysmapid>`, origem `zabbix` | 🟢 |
| RF-02 | Mapa pela tag `tv:mapa` do host, com o nome do mapa no valor | Must | na amostra, `Acesso DELTA`, `Anel ALFA` e `Torre ETA`, origem `tag`; nomes que só diferem em maiúsculas são um mapa; host com várias tags entra em cada um; tag de item, de trigger ou herdada não cria mapa | 🟢 |
| RF-03 | Mapa criado por uma pessoa, escolhendo os hosts: ação `salvar_mapa` da mesa, só para Super Admin | Must | sem `id` cria (`manual:` + 12 hexadecimais); com `id` troca nome e hosts; o mapa está na lista quando a resposta chega | 🟢 |
| RF-04 | Apagar o mapa criado e o recorte da IA aceito: ação `apagar_mapa`, e o botão **Apagar** na superfície `mapas` | Must | o apagado sai da lista; o recorte da IA volta a ser só sugestão | 🟢 |
| RF-05 | Nenhum mapa automático | Must | não existe mapa de origem `auto`, "Vizinhança de …" nem "Só gerência: …"; o host sem mapa está no mapa total | 🟢 |
| RF-06 | As comunidades continuam calculadas, só como candidatas a recorte para o investigador | Should | ficam em `comunidades`, fora de `mapas`; quem o Zabbix ou a tag já pôs em mapa não é candidato | 🟢 |
| RF-07 | Permissão: mapa de tag só com os hosts visíveis, com o estado refeito; mapa criado ou aceito com host oculto sai da lista. O nome do mapa de tag só chega a quem enxerga um host que tem a tag, e o mapa criado ou aceito só a quem enxerga todos os hosts com que foi guardado, mesmo os que saíram da leitura | Must | `tests/FiltroPermissaoTest.php` e `tests/TopologiaVivaDadosTest.php`, e o usuário restrito do roteiro `conferir_zabbix.py` | 🟢 |
| RF-08 | Diálogo **Criar mapa** na página: cria, e no mapa criado que está aberto edita e apaga | Must | `tools/testes/mapa-novo.test.mjs`; no navegador, no Zabbix 7.0 de teste: criar, renomear e tirar um host, e apagar, com a lista de mapas conferida depois de cada passo | 🟢 |
| RF-09 | A página segue a regra. No mapa total, o bairro de um mapa só tem os hosts dele; o host sem mapa não ganha moldura e fica com quem se liga, ou com o proxy que o lê quando só tem a gerência. A rede com poucos mapas, ou nenhum, abre no tempo do RF-13 da 003. E o mapa aberto que deixa de existir avisa, e a página volta para todos os mapas | Must | `tools/testes/grafo.test.mjs` e `pagina.test.mjs`; medido: 1.491 hosts ligados e sem mapa em 1,7 s (eram 12,4 s); na rede de verdade, 1.493 nós, o mapa total em 0,8 s e o livre em 1,0 s no navegador, com 120 molduras, nenhuma por cima de outra, e nenhum dos 922 nós sem mapa dentro de uma | 🟢 |

## 6. Requisitos Não Funcionais

| Tipo | Requisito | Justificativa | Confidência |
|---|---|---|---|
| Compatibilidade | o banco SQLite que já existe continua abrindo, e os recortes aceitos nele continuam valendo | estão no volume do agente | 🟢 |
| Segurança | ações em lista fechada, conferidas no PHP e no agente; nome de mapa é dado, nunca marcação (RD-27) | a mesa grava no agente | 🟢 |
| Versão | Zabbix 7.0 e 8.0 com o mesmo código | a tag de host vem do mesmo `host.get` nas duas | 🟢 |

## 10. Lacunas

- RF-08: o diálogo está em `assets/js/viva/mapa-novo.js`, escrito a partir do contrato do catálogo. Quem diz se o mapa foi gravado é o `salvo` do modelo da tela que o agente devolve, e não a chegada da resposta. **Apagar** pede a confirmação do navegador, porque não há desfazer.
- O roteiro `agente/tests/conferir_zabbix.py` roda no Zabbix de teste, 7.0 e 8.0 (ação T009). Na revisão final ele ganhou os passos que criam, abrem e apagam um mapa pelo PHP, e apaga o mapa pelo id que criou.
- 🟡 Apagar não tem desfazer: a mesa só usa o catálogo básico do A2UI. Quem pede a confirmação é o diálogo da página.
- RF-09: feito na página, sem pedir nada novo ao agente (ações T011 a T013). O caminho de o agente entregar as comunidades como grupos de desenho ficou descartado: a página já tem a rede inteira e agrupa quem não tem mapa pela adjacência (D-12 do roadmap).
- A grafia do nome do mapa de tag, fechada na revisão final: quando os hosts escrevem o nome de jeitos diferentes, o agente manda `grafias` ao filtro do PHP, e quem não enxerga todos lê a do host de menor hostid que ele enxerga (RD-30; D-02 e D-11 do roadmap).

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial, a partir da regra dita pelo mantenedor | agente-python |
| 2026-12-25 | Revisão de dois revisores, cinco achados: o RF-07 ganhou a tag em outra visão (RD-02) e o host que saiu da leitura; RF-09 novo, com o que ficou para a página | agente-python |
| 2026-12-25 | RF-08 e RF-09 feitos na página: diálogo que cria, edita e apaga; mapa total sem host em bairro alheio e no tempo do RF-13; aviso do mapa que deixou de existir | bancada |
| 2026-12-25 | Revisão final: a lacuna da grafia fechada com `grafias`; a do roteiro posta em dia com a T009 e com os passos novos | bancada |
