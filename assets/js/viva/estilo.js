// SPDX-License-Identifier: AGPL-3.0-or-later
// Folha de estilo do Cytoscape: o equipamento é o ícone do tipo dele, com o nome, o IP e o que ele é embaixo (013, D-16). O estado vai
// na cor do ícone, no selo e na última linha. Na ligação, o traço diz a camada, a cor diz o estado, e o estado vai também no texto.
//
// As cores vêm dos tokens --tv-* de topologia-viva.css, lidos pelo principal.js.
import { icone, tamanho } from './icones.js';
import { aba, FINA, letraDaAba, NOME, textoDa } from './letras.js';

// O que se vê do outro lado da sala: quem parou tem um halo em volta do ícone, que de longe cresce.
const halo = (cor) => 'data:image/svg+xml;utf8,' + encodeURIComponent("<svg xmlns='http://www.w3.org/2000/svg' width='200' height='200' viewBox='0 0 100 100' "
    + `preserveAspectRatio='none'><rect x='1.5' y='1.5' width='97' height='97' rx='16' fill='${cor}' fill-opacity='.2' stroke='${cor}' stroke-width='2.5'/></svg>`);
const doHalo = (e, menor) => Math.max(menor, 15 * Math.min(20, e.data('longe') || 1));

// Os números que o grafo.js mantém em dia com o zoom (`detalhar`).
const fator = (e) => e.data('fator') || 1, icDe = (e) => { const { l, a } = tamanho(e.data('desenho')), vezes = e.data('cheio') || 1; return { l: l * vezes, a: a * vezes }; };
/** A largura da linha, que de longe engrossa, e o traço dela, que cresce junto. */
const larga = (w) => (e) => w * (e.data('grosso') || 1);
const risco = (...traco) => (e) => traco.map((x) => x * (e.data('grosso') || 1));
const daMoldura = (e) => 1.1 * Math.min(16, e.data('longe') || 1);
const primeira = (e) => e.data('rotulo').split('\n')[0];
const noIcone = (qual) => (e) => '0px ' + (e[qual]().data('sobe') || 0) + 'px';

/** `c`: { tema, fundo, sup, sup2, texto, fraco, linha, moldura, ambar, vermelho, sombra, contra, cego, destaque, fonte }. */
export function estilo(c) {
    const regra = (seletor, regras) => ({ selector: seletor, style: regras });
    return [
        regra('node', { 'width': 'data(l)', 'height': 'data(a)', 'label': 'data(rotulo)', 'color': c.texto, 'font-family': c.fonte, 'font-weight': 'bold' }),
        // ── Equipamento, rede e quem mede ───────────────────────────────────
        // O nó é a pegada inteira, transparente, com o ícone no alto e o texto embaixo. As duas letras e o fundo do texto são do letras.js.
        regra('node[nivel = "no"]', {
            'shape': 'round-rectangle', 'background-opacity': 0, 'border-width': 0,
            'background-image': (e) => icone(e.data('desenho'), e.data('visual'), c), 'background-fit': 'none', 'background-clip': 'none', 'background-repeat': 'no-repeat',
            'background-width': (e) => icDe(e).l, 'background-height': (e) => icDe(e).a, 'background-position-x': '50%', 'background-position-y': '0px',
            // De longe só o nome, sempre do mesmo tamanho na tela.
            'label': (e) => (fator(e) > 1 ? primeira(e) : e.data('rotulo')), 'font-size': (e) => NOME * fator(e), 'min-zoomed-font-size': 5,
            'text-wrap': 'wrap', 'text-max-width': 2000, 'line-height': 1.05,
            'text-valign': 'bottom', 'text-halign': 'center', 'text-margin-y': (e) => icDe(e).a + 3 - e.data('a'),
        }),
        regra('node[tipo = "segmento"]', { 'font-weight': 'normal', 'font-size': (e) => FINA * fator(e), 'color': c.fraco }),
        regra('node[visual = "epicentro"]', {
            'background-image': (e) => [halo(c.vermelho), icone(e.data('desenho'), 'epicentro', c)], 'background-image-containment': ['over', 'over'],
            'background-fit': ['none', 'none'], 'background-clip': ['none', 'none'], 'background-repeat': ['no-repeat', 'no-repeat'],
            'background-width': (e) => [doHalo(e, 76), icDe(e).l], 'background-height': (e) => [doHalo(e, 48), icDe(e).a],
            'background-position-x': ['50%', '50%'], 'background-position-y': (e) => [(icDe(e).a - doHalo(e, 48)) / 2 + 'px', '0px'],
            'z-index': 12, 'bounds-expansion': (e) => doHalo(e, 76) / 2,
        }),
        // De longe, quem não tem lugar para o nome só mostra o ícone (grafo.js, `nomear`). Sob o ponteiro ele diz quem é. Calado é sem texto, e
        // não com ele transparente, que o Cytoscape ainda prepararia a cada quadro.
        regra('node[nivel = "no"][?calado]', { 'label': '' }),
        regra('node[nivel = "no"][?calado].tv-perto, node[nivel = "no"][?calado].tv-achado', { 'label': primeira, 'z-index': 20 }),

        // Mapa total (RF-13): a moldura de cada mapa, com o nome em uma aba no alto, à esquerda, no tamanho que se lê de longe e que cabe nela.
        regra('node[nivel = "bairro"]', {
            'shape': 'round-rectangle', 'background-opacity': 0, 'border-width': daMoldura, 'border-color': c.moldura, 'z-compound-depth': 'bottom', 'z-index': 0, 'events': 'no',
            'font-size': (e) => letraDaAba(e.data('l'), e.data('longe')), 'min-zoomed-font-size': 5, 'text-wrap': 'ellipsis', 'text-max-width': (e) => 0.9 * e.data('l'),
            // O deslocamento é nosso: por dentro, o Cytoscape só alinha no meio.
            'text-valign': 'top', 'text-margin-x': (e) => { const m = { ...e.data(), x: 0, y: 0 }; return aba(m, m.longe).x; }, 'text-margin-y': (e) => 1.28 * letraDaAba(e.data('l'), e.data('longe')),
            'text-background-color': c.sup, 'text-background-opacity': 1, 'text-background-padding': (e) => 0.18 * letraDaAba(e.data('l'), e.data('longe')), 'text-background-shape': 'roundrectangle',
            'text-border-width': daMoldura, 'text-border-color': c.moldura, 'text-border-opacity': 1,
        }),

        // ── Ligações: traço pela camada ─────────────────────────────────────
        // Reta, ou com as dobras que o `contornar` (grafo.js) lhe deu. Ela vai de ícone a ícone, e entra por baixo deles.
        regra('edge', {
            'curve-style': 'straight', 'edge-distances': 'endpoints', 'source-endpoint': noIcone('source'), 'target-endpoint': noIcone('target'),
            'width': larga(1.7), 'line-color': c.linha,
            'label': (e) => (e.data('calada') ? '' : textoDa(e)), 'color': c.texto, 'font-family': c.fonte, 'font-size': 10,
            'text-margin-x': (e) => e.data('mx') || 0, 'text-margin-y': (e) => e.data('my') || 0,   // o lugar que o letras.js achou
            'text-background-color': c.fundo, 'text-background-opacity': 1, 'text-background-padding': 2, 'text-background-shape': 'roundrectangle',
            'min-zoomed-font-size': 5, 'text-events': 'yes',   // o texto também é a ligação
        }),
        regra('edge[?cima]', { 'z-index': 13 }),   // o texto que só achou lugar em cima de outra linha
        // RF-04: o nome da porta, em cada ponta. O ângulo é nosso: o `autorotate` do 3.28.1 gira o texto da ponta pelo meio da linha.
        ...[['a', 'source'], ['b', 'target']].flatMap(([lado, qual]) => {
            const nome = { [qual + '-label']: `data(nome_${lado})`, [qual + '-text-offset']: `data(em_${lado})`, [qual + '-text-rotation']: (e) => e.data('giro_' + lado) + 'rad' };
            return [regra(`edge[?em_${lado}][!cala_${lado}]`, nome), regra(`edge[?em_${lado}].tv-perto`, nome)];
        }),
        regra('edge[camada = "virtual"]', { 'line-style': 'dashed', 'line-dash-pattern': risco(7, 4) }),
        regra('edge[camada = "internet"]', { 'line-style': 'dotted' }),
        // As linhas do organograma de quem só tem a gerência sobem juntas no vão da coluna: o rótulo de cada uma taparia o das outras, e
        // aparece sob o ponteiro. A de quem o Zabbix não vê, ou não sabe, diz isso no traço, mais ralo.
        regra('edge[?barra][!epicentro]', { 'label': '' }),
        regra('edge[?barra][estado = "cego"], edge[?barra][estado = "desconhecido"]', { 'line-style': 'dashed', 'line-dash-pattern': risco(2, 9) }),
        // As várias ligações entre os mesmos dois. A abertura é nossa: a do Cytoscape troca de lado com a ordem de chegada.
        regra('edge[?leque]', { 'curve-style': 'unbundled-bezier', 'control-point-weights': 0.5, 'control-point-distances': 'data(leque)' }),
        // A linha que não vai reta: a do organograma e a que contorna quem está no caminho. As dobras quem dá é o `tracar` (grafo.js).
        regra('edge[?rota]', { 'curve-style': 'unbundled-bezier' }),
        // Presumida: a mesma linha, mais apagada, até onde o contraste deixa.
        // No tema claro o piso de 3:1 fica em 80%; a 45% o traço dava 1,8:1.
        regra('edge[?presumida]', { 'line-opacity': 0.85 }),
        regra('edge[?selo]', { 'text-border-width': 1, 'text-border-color': c.linha, 'text-border-opacity': 1 }),
        regra('edge[?conflito]', {
            'mid-target-arrow-shape': 'diamond', 'mid-target-arrow-fill': 'hollow',
            'mid-target-arrow-color': c.texto, 'arrow-scale': 2.2,
        }),

        // ── Ligações: cor pelo estado ───────────────────────────────────────
        // A sombra vai inteira mesmo presumida: no tema escuro ela já parte de 3,7:1.
        regra('edge[estado = "sombra"]', { 'line-color': c.sombra, 'width': larga(2.4), 'line-opacity': 1 }),
        regra('edge[estado = "cego"], edge[estado = "desconhecido"]', { 'line-color': c.cego, 'color': c.fraco }),
        regra('edge[estado = "queda"]', { 'line-color': c.vermelho }),
        regra('edge[?epicentro]', {
            'width': larga(3.4), 'z-index': 10, 'font-weight': 'bold', 'color': c.vermelho,
            // Em um mapa grande cada quadro da transição redesenha tudo, e o processador não para: lá o pulso só alterna.
            'transition-property': 'width', 'transition-duration': (e) => (e.cy().mutableElements().length > 900 ? 0 : 1000),
        }),
        regra('edge.tv-pulso', { 'width': larga(6) }),
        // RF-12: fora da camada escolhida. Em "só virtuais", a física que carrega uma sessão aparece como a sessão.
        regra('.tv-fora', { 'display': 'none' }),
        regra('node.tv-realce', { 'display': 'element' }),
        // RF-14: o nó que a busca achou no mapa total.
        regra('node.tv-achado', {
            'outline-width': 3, 'outline-color': c.destaque, 'outline-offset': 3,
            'underlay-color': c.destaque, 'underlay-opacity': 0.18, 'underlay-padding': 12,
        }),
        // Sob o ponteiro: o host, as ligações dele e quem está na outra ponta.
        regra('node.tv-perto', { 'outline-width': 2, 'outline-color': c.destaque, 'outline-offset': 1 }),
        regra('edge.tv-perto', { 'label': textoDa, 'underlay-color': c.destaque, 'underlay-opacity': 0.3, 'underlay-padding': 3, 'z-index': 9 }),
        regra('edge.tv-logica', { 'line-style': 'dashed', 'line-dash-pattern': risco(7, 4) }),

        // ── Conversa (009): o rascunho e quem está editando, uma camada à parte ─
        // Sai: tracejada e apagada. Apagada pelo traço ralo, não pela opacidade: a cor continua com o contraste do estado.
        regra('edge.tv-sai', { 'line-style': 'dashed', 'line-dash-pattern': risco(2, 7) }),
        // As arestas provisórias ainda não existem: vêm na cor de destaque, e não se clica nelas.
        regra('edge[?rascunho], edge:loop', { 'curve-style': 'bezier' }),   // ao lado da de verdade, se houver
        regra('edge[?rascunho]', { 'events': 'no', 'line-color': c.destaque, 'color': c.destaque, 'z-index': 11 }),
        // Entra: tracejada, com as portas propostas no rótulo.
        regra('edge.tv-entra', { 'line-style': 'dashed', 'line-dash-pattern': risco(7, 4), 'width': larga(3) }),
        // Em edição por outra pessoa: o nome dela no texto, com moldura. A ligação que ela está criando vem pontilhada.
        regra('edge.tv-marca', { 'text-border-width': 1, 'text-border-color': c.destaque, 'text-border-opacity': 1 }),
        regra('edge.tv-marca[?rascunho]', { 'line-style': 'dotted' }),
        // O host do painel do equipamento (013) e o do assunto da conversa.
        regra('node.tv-aberta, node.tv-assunto', { 'outline-width': 1.8, 'outline-color': c.destaque, 'outline-offset': 3 }),

        // Aberta no dossiê, acesa pelo cartão da mesa (006, RF-07) ou assunto da conversa (009).
        regra('edge.tv-aberta, edge.tv-realce, edge.tv-assunto', { 'display': 'element', 'underlay-color': c.destaque, 'underlay-opacity': 0.35, 'underlay-padding': 5 }),
    ];
}
