# Roadmap: Mapa vivo

> Identificador: `003-mapa-vivo`
> Data: `2026-12-22`
> Requirements: `_reversa_forward/003-mapa-vivo/requirements.md`

## 1. Resumo da abordagem

Página nova, sem tocar na antiga. Uma action PHP fina busca no agente, filtra e devolve. O desenho usa nós compostos do Cytoscape já empacotado: host > porta > VLAN. O código JS novo fica em pasta própria, com pacote próprio.

## 2. Princípios aplicados

Todos os de `.reversa/principles.md`. Nenhum conflito.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | Actions novas com prefixo `topologia.viva.*` | não colide com o que vier do projeto original | alterar `network.topology.data` | 🟢 |
| D-02 | Permissão por `API::Host()->get(['output'=>['hostid'],'hostids'=>...])` a cada resposta | é a permissão real do usuário naquele instante | filtrar no JS | 🟢 |
| D-03 | Segmento, proxy e servidor só aparecem se restar ao menos um host visível ligado a eles; no Zabbix 8.0, em que proxy tem permissão, quem não a tem lê `proxy sem acesso` no lugar do nome (008); `nao_monitorados` some se o dono não for visível | evita vazamento lateral | mostrar sempre | 🟢 |
| D-04 | `cobertura` recalculada no PHP após o filtro | o total geral revelaria hosts ocultos | repassar | 🟢 |
| D-04b | `mapas`: hostids fora da permissão saem da lista, mapa que ficar vazio some, e `estado` é recalculado no PHP só com os hosts visíveis (pior estado) | nome e estado de mapa também revelam | repassar | 🟢 |
| D-05 | Config em `SharedConfig`, chave `topologia_viva` = `{url, token}` | padrão do módulo | arquivo no servidor | 🟢 |
| D-06 | URL do agente só `http(s)`, sem usuário na URL e sem seguir redirecionamento | reduz abuso do servidor como intermediário | aceitar qualquer | 🟢 |
| D-07 | Leiaute `cose` do próprio Cytoscape só na primeira vez; posições em `localStorage` por mapa | sem dependência | dagre, elk | 🟡 |
| D-08 | Cor: tokens CSS próprios nos dois temas, pelo `color-scheme` que o Zabbix põe no `<html>` (até a 013, medindo o fundo, como a página antiga) | segue o tema do Zabbix | seletor de tema | 🟢 |
| D-09 | RF-11: campo de busca com `<datalist>`, como o de host; o mesmo texto filtra os cartões | o navegador já filtra por qualquer pedaço do nome | `<select>`, que não procura; componente próprio | 🟢 |
| D-10 | RF-12: a camada é classe no desenho, sem novo pedido ao agente. "Só virtuais" traceja também a física que carrega sessão | trocar é na hora, e a rede lógica aparece inteira: medido, 60 das 164 ligações com sessão são também físicas | um pedido por camada | 🟢 |
| D-11 | RF-13: `mapa=total` arruma cada mapa por dentro e depois os mapas entre si, pelas ligações que os cruzam. O host aparece uma vez só: no mapa feito para a Topologia Viva (criado na página, aceito na mesa ou pedido pela `tv:mapa`), antes do que veio do Zabbix, e entre iguais no menor. O mapa que fica sem nenhum host tem o nome escrito na moldura em que está a maior parte dos hosts dele. Quem entra ou troca de mapa vai para o bairro dele, que empurra, inteiros, os que tocar; os outros ficam como a pessoa deixou. Quem não tem mapa não ganha bairro: fica em grupos sem moldura, pela adjacência (010, D-12). `todos` continua em cartões | de uma vez só o `cose` leva 90 s com 1.493 nós; assim, menos de 5 s, sem bairro por cima de outro, e o nome do mapa se lê de longe | desenhar tudo no `todos`; outra biblioteca de leiaute | 🟢 |
| D-12 | RF-14: no mapa total e no livre a busca não troca de visão: leva o desenho até o host, com zoom, e o marca. Nos outros mapas ela abre a vizinhança, como antes | quem procura no mapa grande quer ver onde o host está, sem perder o lugar | abrir sempre a vizinhança | 🟢 |
| D-13 | RF-12: "Só UDP" e "Só TCP" são mais duas classes no desenho, tiradas do `transporte` que a ligação já traz | nenhum pedido novo ao agente; em "todas" elas continuam | filtro no agente | 🟢 |
| D-14 | RF-15: `mapa=livre` usa a mesma resposta de `todos` e o mesmo arranjo, sem os bairros: os grupos de adjacência de quem não tem mapa (010, D-12), que nele são a rede inteira | um arranjo só para manter; 1.493 nós abrem em 1 s | outro leiaute para o mapa livre | 🟢 |
| D-15 | RF-16: o nome curto da porta é só do desenho (`portas.js`, tabela de tipos). Dois nomes que ficariam iguais no mesmo host continuam inteiros | o agente, a tag e o dossiê seguem com o nome de verdade: nada perde o contexto | abreviar no agente | 🟢 |
| D-16 | RF-17: fechado, o host é uma ficha do tamanho do nome, medido no canvas; o lugar das portas fica reservado no arranjo. De longe, o nome fica com quem importa mais e o resto vira ponto. A tela desliza até o alvo, menos para quem pede menos movimento | a caixa grande vazia cansava a vista, e abrir um host não pode cobrir o vizinho | ícone por tipo de equipamento, enquanto o agente não manda o `papel` | 🟢 |
| D-17 | RF-05: a faixa tem título: quantos incidentes há e que o clique leva até cada um | sem ele não se sabia o que eram os itens acima do mapa | legenda à parte | 🟢 |

## 4. Premissas

| Premissa | Risco se errada |
|---|---|
| O servidor web alcança o agente por HTTP | sem isso a tela só mostra o erro de configuração |

## 5. Delta arquitetural

| Componente | Tipo de mudança | Resumo |
|---|---|---|
| `actions/TopologiaVivaView.php`, `TopologiaVivaDados.php`, `TopologiaVivaConfig.php` | componente-novo | página, dados e configuração |
| `topology/ClienteAgente.php`, `topology/FiltroPermissao.php` | componente-novo | chamada HTTP e filtro puro |
| `manifest.json`, `Module.php` | contrato-alterado | actions e menu |

### Linguagem visual

| Significado | Traço |
|---|---|
| física | linha cheia |
| física por rádio | linha cheia com ondas no meio (`))) (((`) |
| virtual | tracejada |
| internet | pontilhada; selo `TCP`, `UDP`, `VPN` ou combinação |
| presumida | mesma linha, mais apagada: 85% de opacidade, o quanto o contraste de 3:1 deixa (a 45% o traço dava 1,8:1); na sombra, inteira |
| conflito | losango `≠` no meio da linha, na porta disputada |

| Estado | Cor e forma |
|---|---|
| vivo | neutro. O saudável não grita |
| problema | anel âmbar |
| epicentro | vermelho, pulso lento e ícone de corte no ponto exato; com `prefers-reduced-motion`, sem pulso |
| sombra | cinza escuro, sem vermelho: é consequência |
| cego | hachura, com ícone de olho riscado |

A tela saudável é quase monocromática. É isso que faz o epicentro ser visto do outro lado da sala.

### Preparo do teste em containers

`zabbix/zabbix-server-pgsql`, `zabbix/zabbix-web-nginx-pgsql` (7.0) e `postgres`. O módulo é montado em `/usr/share/zabbix/modules/topologia_viva` (confirme o caminho na imagem). Os hosts da amostra precisam existir com **os mesmos hostids** para o filtro funcionar: gere a amostra de teste a partir dos ids reais criados pela API, por script. Habilite o módulo por `module.create`.

## 9. Riscos e mitigações

| Risco | Impacto | Probabilidade | Mitigação |
|---|---|---|---|
| Mapa grande vira novelo | alto | alto | abrir no mapa com epicentro, ou na visão agrupada; nunca em `todos` com mais de 400 nós. Quem quer a rede inteira pede o mapa total, em bairros (D-11) |
| Nós compostos pesam | médio | médio | criar filhos só acima do zoom 1.2 e só do que está na tela |
| cURL ausente no PHP | médio | baixo | usar `stream_context` se `curl_init` não existir |

## 10. Critério de pronto

Quem escreve entrega com os testes que rodam sem rede. O que exige Zabbix, Docker, navegador, Thinker ou publicação é conferido na bancada (`BANCADA.md`).

- [ ] cenários da seção 7 conferidos no navegador, nos dois temas
- [ ] usuário restrito testado pela resposta HTTP, não só pela tela
- [ ] portões `ci:xss`, `ci:package`, `ci:php-use` verdes

## 11. Histórico de alterações

| Data | Alteração | Autor |
|---|---|---|
| 2026-12-22 | Versão inicial | reversa |
| 2026-12-23 | Linguagem visual: presumida a 85%, não a 45%, pelo contraste AA do `requirements.md` | revisão |
| 2026-12-24 | D-09 a D-11: busca de mapas, camada das ligações e mapa total | mapa-js |
| 2026-12-24 | D-11: o menor mapa no lugar do primeiro (sumiam 8 de 226 mapas; agora, 1), e o que acontece quando a rede muda | mapa-js |
| 2026-12-24 | D-12 a D-17: busca que leva ao host, filtro UDP e TCP, mapa livre, nome curto de porta, ficha do host e título da faixa, a pedido do mantenedor | bancada |
| 2026-12-25 | D-11 e D-14 com os grupos de quem não tem mapa (010, D-12) | bancada |
| 2026-12-26 | D-11: o mapa que uma pessoa faz vem antes do que veio do Zabbix, e nenhum some calado. O criado por tag repetia os hosts de mapas menores do Zabbix, ficava sem nenhum e não aparecia (014, RF-05) | bancada |
