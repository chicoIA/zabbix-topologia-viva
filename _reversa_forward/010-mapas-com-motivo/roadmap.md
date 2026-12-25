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
| D-02 | A tag é `tv:mapa`, **do host**: a do cadastro dele, que o agente já recebe em `host.get` com `selectTags`. Um mapa por nome: o valor em uma linha, vazio ou com mais de 64 caracteres ignorado, sem diferenciar maiúsculas, com a grafia do host de menor hostid. Id `tag:` + 12 hexadecimais do SHA-256 do nome | nenhuma chamada nova ao Zabbix; o id sai do nome para não mudar quando entra ou sai host, e para o filtro de permissão não precisar refazê-lo | tag de template ou de item, que marcaria hosts sem ninguém pedir; grupo de hosts; macro | 🟢 |
| D-03 | O mapa criado fica na tabela `mapa_aceito`, que ganha a coluna `origem` (`manual` ou `ia`). O banco de antes ganha a coluna ao abrir, e o que já está nele é `ia` | uma lista só para o ciclo comparar e para a mesa mostrar e apagar | tabela nova, com as mesmas colunas | 🟢 |
| D-04 | Criar e apagar são ações da mesa, `salvar_mapa` e `apagar_mapa`, em lista fechada e só para Super Admin. A resposta é a superfície `mapas`, com `aviso` e, quando gravou, `salvo` com o id | reaproveita portão, token CSRF, autor e hora, e o funil que roda antes da resposta: a lista de mapas já vem certa na busca seguinte | action nova no PHP e rota nova no agente | 🟢 |
| D-05 | O id do mapa criado nasce no agente, ao acaso (`manual:` + 12 hexadecimais), e não muda | renomear ou trocar hosts não pode trocar o id: a URL da página o guarda | resumo do nome ou dos hosts, como no recorte da IA | 🟢 |
| D-06 | Validação nos dois lados, com as mesmas regras: nome com a limpeza e o corte do `aceitar_mapa` (40 caracteres), de 1 a 500 hostids em texto só de dígitos, sem repetição. O portão remonta o contexto, só com as chaves do contrato. Hostid que não está na leitura é ignorado pelo agente; sem nenhum, nada é gravado e o aviso diz por quê | o agente grava o que o PHP mandar: cada lado confere por si | validar só no agente | 🟢 |
| D-07 | Ordem da lista: Zabbix pelo sysmapid, tag pelo nome, criado pelo nome, aceito da IA pelo id | previsível no seletor, e igual a cada ciclo | ordem de criação | 🟢 |
| D-08 | As comunidades seguem calculadas entre os hosts com vizinhança que não estão em mapa do Zabbix nem de tag, só as de dois hosts ou mais, e vão em `comunidades`, fora de `mapas`. O investigador lê de lá | o recorte da IA continua existindo como sugestão, e só vira mapa com o aceite de uma pessoa | apagar a detecção de comunidades, e com ela a sugestão | 🟢 |
| D-09 | Permissão, no PHP: o mapa de tag fica só com os hosts visíveis, com o estado refeito, e o nome fica; o criado e o aceito com host oculto saem da lista; origem que o filtro não conhece não passa, nem id que não é o da origem | quem enxerga um host do mapa enxerga a tag dele no Zabbix; nome livre, escrito por quem via tudo, pode citar o oculto; e mapa automático de um agente de antes não pode voltar pela porta dos fundos | refazer nome e id, como se fazia com o automático | 🟢 |
| D-10 | O aviso das ações de mapa é um `Text` próprio no começo da superfície (`/aviso`), como na fila e no conflito. Antes vinha colado no `resumo` | o diálogo da página precisa da frase sozinha | deixar no `resumo` e mandar a página cortar o texto | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| `selectTags` de `host.get` só traz as tags do cadastro do host; as herdadas de template vêm em `selectInheritedTags`, que o agente não pede | um template com `tv:mapa` poria todos os hosts dele em um mapa. O teste confere o que o agente pede |
| Só Super Admin cria mapa, e ele enxerga todos os hosts | o portão teria de conferir cada hostid contra a permissão de quem cria |
| O módulo e o agente são atualizados juntos | com o agente de antes, o filtro novo não deixa passar os mapas automáticos, para ninguém; com o módulo de antes, o usuário restrito perde o mapa de tag que tem host oculto |

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| O pacote `nt-mesa.js` não foi refeito: a mesa desenha a tela nova, mas só avisa o mapa (`tv:mesa-decidiu`) depois de `salvar_mapa` e `apagar_mapa` com o pacote novo | baixo | certo, até o build | `npm run build:mesa` na bancada; até lá a lista se atualiza na busca seguinte, em até 30 s |
| Apagar um mapa criado, por engano, perde o nome e a lista de hosts | médio | baixo | o botão é só de Super Admin, e a resposta diz o nome do que foi apagado; confirmação pede componente que o catálogo básico não tem |
| Rede que dependia dos mapas "Vizinhança de …" para navegar fica só com o mapa total até alguém pôr as tags | médio | médio | o mapa total e a busca acham qualquer host; `docs/COLETA.md` e os READMEs dizem como criar o submapa |

## 10. Critério de pronto

- [X] os testes sem rede passam: agente, PHP e JS
- [X] cada teste novo falha no código de antes
- [X] o pedido e a resposta das duas ações estão no `catalogo.md`, conferidos por teste contra o portão, o agente e o pacote da mesa
- [ ] diálogo **Criar mapa** na página (RF-08)
- [ ] `nt-mesa.js` refeito e roteiro `conferir_zabbix.py` rodado no Zabbix de teste, 7.0 e 8.0

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-24 | Versão inicial | agente-python |
