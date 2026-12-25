# Roadmap: Mapas com motivo

> Identificador: `010-mapas-com-motivo`
> Data: `2026-12-24`
> Requirements: `_reversa_forward/010-mapas-com-motivo/requirements.md`

## 1. Resumo da abordagem

A lista de mapas é montada em um lugar só, `correlacao._mapas`, e passa a ter três fontes: o Zabbix, a tag `tv:mapa` do host e a mesa, que guarda o mapa criado por uma pessoa ao lado do recorte da IA aceito. O que era mapa automático some. As comunidades, que só serviam para nomear esses mapas, saem de `mapas` e ficam em um campo próprio, para o investigador.

O mapa criado entra pelo caminho que já existia para decidir: a página manda uma ação ao portão do PHP, que confere e repassa ao agente. Não há rota nova, nem JS novo na mesa.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | Só três fontes de mapa, e nenhuma automática. Saem o mapa por comunidade e o de "Só gerência" (D-04 e D-05 da 002, reescritas) | é a regra do mantenedor: nada de submapa sem motivo | manter os automáticos atrás de uma opção | 🟢 |
| D-02 | A tag é `tv:mapa`, **do host**: a do cadastro dele, que o agente já recebe em `host.get` com `selectTags`. Um mapa por nome: o valor em uma linha, vazio ou com mais de 64 caracteres ignorado, sem diferenciar maiúsculas, com a grafia do host de menor hostid (para quem não enxerga todos, a do menor que ele enxerga: D-11). Id `tag:` + 12 hexadecimais do SHA-256 do nome | nenhuma chamada nova ao Zabbix; o id sai do nome para não mudar quando entra ou sai host, e para o filtro de permissão não precisar refazê-lo | tag de template ou de item, que marcaria hosts sem ninguém pedir; grupo de hosts; macro | 🟢 |
| D-03 | O mapa criado fica na tabela `mapa_aceito`, que ganha a coluna `origem` (`manual` ou `ia`). O banco de antes ganha a coluna ao abrir, e o que já está nele é `ia` | uma lista só para o ciclo comparar e para a mesa mostrar e apagar | tabela nova, com as mesmas colunas | 🟢 |
| D-04 | Criar e apagar são ações da mesa, `salvar_mapa` e `apagar_mapa`, em lista fechada e só para Super Admin. A resposta é a superfície `mapas`, com `aviso` e, quando gravou, `salvo` com o id | reaproveita portão, token CSRF, autor e hora, e o funil que roda antes da resposta: a lista de mapas já vem certa na busca seguinte | action nova no PHP e rota nova no agente | 🟢 |
| D-05 | O id do mapa criado nasce no agente, ao acaso (`manual:` + 12 hexadecimais), e não muda | renomear ou trocar hosts não pode trocar o id: a URL da página o guarda | resumo do nome ou dos hosts, como no recorte da IA | 🟢 |
| D-06 | Validação nos dois lados, com as mesmas regras: nome com a limpeza e o corte do `aceitar_mapa` (40 caracteres), de 1 a 500 hostids em texto só de dígitos, sem repetição. O portão remonta o contexto, só com as chaves do contrato. Hostid que não está na leitura é ignorado pelo agente; sem nenhum, nada é gravado e o aviso diz por quê | o agente grava o que o PHP mandar: cada lado confere por si | validar só no agente | 🟢 |
| D-07 | Ordem da lista: Zabbix pelo sysmapid, tag pelo nome, criado pelo nome, aceito da IA pelo id | previsível no seletor, e igual a cada ciclo | ordem de criação | 🟢 |
| D-08 | As comunidades seguem calculadas entre os hosts com vizinhança que não estão em mapa do Zabbix nem de tag, só as de dois hosts ou mais, e vão em `comunidades`, fora de `mapas`. O investigador lê de lá | o recorte da IA continua existindo como sugestão, e só vira mapa com o aceite de uma pessoa | apagar a detecção de comunidades, e com ela a sugestão | 🟢 |
| D-09 | Permissão, no PHP: o mapa de tag fica só com os hosts visíveis, com o estado refeito, e o nome fica; o criado e o aceito com host oculto saem da lista; origem que o filtro não conhece não passa, nem id que não é o da origem | quem enxerga um host que tem a tag enxerga a tag dele no Zabbix (ver a D-11 para quando o host do mapa não é o que tem a tag); nome livre, escrito por quem via tudo, pode citar o oculto; e mapa automático de um agente de antes não pode voltar pela porta dos fundos | refazer nome e id, como se fazia com o automático | 🟢 |
| D-10 | O aviso das ações de mapa é um `Text` próprio no começo da superfície (`/aviso`), como na fila e no conflito. Antes vinha colado no `resumo` | o diálogo da página precisa da frase sozinha | deixar no `resumo` e mandar a página cortar o texto | 🟢 |
| D-11 | O agente manda ao módulo, em cada mapa, o que só o filtro de permissão usa, e o filtro não repassa: `tag_em`, no mapa de tag, diz que hosts têm a tag quando ela não está no cadastro do host listado (RD-02), e o host só fica no mapa de quem enxerga um deles; `ausentes`, no mapa criado e no aceito, lista os hosts com que o mapa foi guardado e que saíram da leitura, e eles contam como os outros; `grafias`, no mapa de tag cujos hosts escrevem o nome de jeitos diferentes, diz a de cada host que tem a tag, e o nome que o usuário lê é o do menor hostid que ele enxerga. O PHP pergunta ao Zabbix também por esses hostids. O Super Admin segue com o mapa quando o ausente não existe mais | a D-02 (a tag de qualquer visão põe a principal no mapa) e a D-09 (o nome fica) juntas entregavam o valor de uma tag a quem não a lê no Zabbix; e o mapa guardado passava a aparecer, quando o host oculto saía da leitura, a quem não enxergava o conjunto. O agente não conhece permissão, e o PHP não conhece visão nem o que está guardado: cada um diz o que sabe | aceitar os dois casos e só corrigir a frase da RD-30; contar os ausentes e tirar o mapa de todo usuário comum, que também o tira de quem enxerga o host desativado; o PHP perguntar a tag ao Zabbix, que é refazer a conta do agente | 🟢 |
| D-12 | Na página, quem não tem mapa não ganha bairro. No mapa total e no livre ele fica em grupos de desenho, sem nome nem moldura: a ilha dos ligados entre si, ou que pendem do mesmo nó de um mapa, e a fila de quem só tem a gerência, debaixo de quem o lê. A ilha grande se reparte em galhos. Só o bloco de quem não tem nem ligação leva nome, "Sem mapa e sem ligação". Esses grupos só valem para arrumar do zero: quando a rede muda, quem não tem mapa é colocado um a um, no lugar livre mais perto de um vizinho (os que chegam ligados entre si vão juntos, por galhos se forem muitos), e o bairro novo vai inteiro para o lugar livre mais perto de onde os hosts dele estavam, sem empurrar ninguém. A ilha que perde o host que lhe dava o id continua a mesma. Sem mapa nenhum, o bloco de quem não tem ligação é um grupo sem nome como os outros: com o primeiro mapa os membros dele vão juntos para a moldura, que nasce em lugar livre. A posição guardada pela versão anterior dentro de um mapa automático não serve: quem estava em um é arrumado de novo | o bairro com nome de mapa tem de ter só os hosts do mapa, e o resto "fica no mapa total, tentando ser assimilado": perto de quem se liga. E o grupo pequeno é o que deixa o leiaute rápido | um bairro só, "Fora dos mapas", com 892 de 1.409 hosts na rede de verdade; o agente entregar as comunidades como grupos de desenho, o que mudaria o contrato para dizer o que a página já sabe | 🟢 |
| D-13 | O mapa aberto que sai da lista leva a página de volta a "Todos os mapas", com o aviso no selo. O diálogo **Criar mapa** também edita e apaga o mapa criado que está aberto, e apagar pede a confirmação do navegador | o desenho velho com o selo de "sem atualização" dizia que o agente tinha parado; e criar, editar e apagar ficam no mesmo lugar | só limpar o desenho e deixar a mensagem; apagar só pela mesa | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| `selectTags` de `host.get` só traz as tags do cadastro do host; as herdadas de template vêm em `selectInheritedTags`, que o agente não pede | um template com `tv:mapa` poria todos os hosts dele em um mapa. O teste confere o que o agente pede |
| Só Super Admin cria mapa, e ele enxerga todos os hosts | o portão teria de conferir cada hostid contra a permissão de quem cria |
| O módulo e o agente são atualizados juntos, o módulo primeiro | com o agente de antes, o filtro novo não deixa passar os mapas automáticos, para ninguém: é o lado fechado. Com o módulo de antes e o agente novo, o usuário restrito perde o mapa de tag que tem host oculto entre os hosts dele, mas **recebe** o nome do mapa de tag cuja tag está só em outra visão, que ele não enxerga, e o do mapa criado com host que saiu da leitura: o filtro antigo não conhece `tag_em`, `ausentes` nem `grafias` (D-11), e nem pergunta ao Zabbix por esses hosts. Medido na revisão final, com o filtro do 008 diante da resposta do agente novo. Não há conserto no agente que o módulo antigo perceba: a ordem de atualização está no `README.md` e no `agente/README.md` |
| O `host.get` do Zabbix devolve o host desativado a quem tem permissão nele, porque a action não pede só os monitorados. Conferido pela API no 7.0.33 e no 8.0.1, com o usuário restrito do roteiro e um host desativado e religado (nota da T010 em `actions.md`) | o mapa guardado com um host desativado sumiria para todo usuário comum, e não só para quem não o enxerga: falha para o lado fechado |

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| O pacote `nt-mesa.js` não tinha sido refeito: a mesa desenhava a tela nova, mas só avisaria o mapa (`tv:mesa-decidiu`) depois de `salvar_mapa` e `apagar_mapa` com o pacote novo | baixo | resolvido | ação T009: os três pacotes refeitos na bancada, sem diferença contra o commit |
| Apagar um mapa criado, por engano, perde o nome e a lista de hosts | médio | baixo | o botão é só de Super Admin, e a resposta diz o nome do que foi apagado; confirmação pede componente que o catálogo básico não tem |
| Rede que dependia dos mapas "Vizinhança de …" para navegar fica só com o mapa total até alguém pôr as tags | médio | médio | o mapa total e a busca acham qualquer host; `docs/COLETA.md` e os READMEs dizem como criar o submapa |
| Mapa total de uma rede com poucos mapas, ou nenhum: tudo cairia em um grupo só, e o leiaute de um grupo só trava a aba (12,4 s com 1.491 hosts ligados) | alto | resolvido | D-12 e ação T012: grupos pela adjacência, e a ilha grande em galhos. Medido: 1,7 s na mesma rede, e 0,8 s na rede de verdade |
| Mapa total: o host sem mapa era desenhado dentro do bairro do primeiro vizinho que tem mapa, com o nome de um mapa a que não pertence | médio | resolvido | D-12 e ação T011, feita na página |
| O mapa aberto é apagado na mesa, ou a tag sai do último host: o desenho continuava na tela, sem aviso, e o selo acabava dizendo que o agente parou | baixo | resolvido | D-13 e ação T013, feita na página |
| Um host apagado do Zabbix tira o mapa criado, ou o aceito, de todo usuário comum, até o Super Admin refazer o mapa: salvar de novo o criado, ou apagar o aceito. O mesmo vale para o recorte aceito depois que um host dele já tinha saído | baixo | baixo | é o lado fechado da D-11: não há como saber quem enxergava o host que não existe mais. A mesa ainda não avisa que o mapa tem host ausente |
| Voltar o agente para a versão anterior com o banco que a nova abriu: a tabela `mapa_aceito` ganhou a coluna `origem` (D-03), o `aceitar_mapa` do agente antigo falha com `500 erro_interno`, e o mapa criado na página aparece nele como recorte aceito da IA | baixo | baixo | restaurar o `agente.sqlite` de antes da atualização, junto com a imagem anterior: está no `README.md` e no `agente/README.md`. Medido na revisão final, com o agente do 008 sobre o banco que o código novo abriu |

## 10. Critério de pronto

- [X] os testes sem rede passam: agente, PHP e JS
- [X] cada teste novo falha no código de antes
- [X] o pedido e a resposta das duas ações estão no `catalogo.md`, conferidos por teste contra o portão, o agente e o pacote da mesa
- [X] os dois achados de permissão da revisão corrigidos, com teste que falha sem o conserto (T010)
- [X] diálogo **Criar mapa** na página (RF-08): ação T008, conferida no navegador no Zabbix 7.0 de teste
- [X] a página segue a regra (RF-09): ações T011 a T013
- [X] `nt-mesa.js` refeito e roteiro `conferir_zabbix.py` rodado no Zabbix de teste, 7.0 e 8.0 (ação T009). Os passos que criam, abrem e apagam um mapa pelo PHP entraram no roteiro depois, na revisão final, conferidos só por simulação: falta rodá-los na bancada

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial | agente-python |
| 2026-12-25 | Revisão: D-11 (o que o agente manda só para o filtro), a premissa do host desativado e os riscos que ficaram para a página | agente-python |
| 2026-12-25 | D-12 e D-13: o desenho de quem não tem mapa, e o mapa que deixa de existir | bancada |
| 2026-12-25 | D-12, depois da revisão independente: quem não tem mapa não anda em grupo quando a rede muda, e o bairro novo procura lugar livre | bancada |
| 2026-12-25 | D-12, depois do verificador dos consertos: o primeiro mapa, a ilha que muda de id, o lote de hosts novos e a posição guardada em mapa automático | bancada |
| 2026-12-25 | Revisão final: `grafias` (D-02 e D-11); a premissa das versões desencontradas, com a ordem de atualização; a volta ao agente anterior, que pede o banco de antes; a do host desativado, os três riscos e o critério de pronto postos em dia com as ações | agente-python |
