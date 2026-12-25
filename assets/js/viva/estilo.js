// SPDX-License-Identifier: AGPL-3.0-or-later
// Folha de estilo do Cytoscape (RF-04): o traço diz a camada, a cor diz o
// estado, e o estado vai também na forma e no rótulo. As tabelas estão em
// _reversa_forward/003-mapa-vivo/roadmap.md, seção "Linguagem visual".
//
// A tela saudável é quase monocromática; só o que quebrou ganha cor. As cores
// vêm dos tokens --tv-* de topologia-viva.css, lidos pelo principal.js.
import { A_VLAN, BORDA, BORDA_PORTA, crescer, DEGRAU, L_VLAN } from './grafo.js';

const svg = (corpo, atributos) => 'data:image/svg+xml;utf8,' + encodeURIComponent(
    "<svg xmlns='http://www.w3.org/2000/svg' " + atributos + '>' + corpo + '</svg>');

// "Cego": hachura, com o ícone de olho riscado no canto.
const hachura = (cor) => svg(
    "<path d='M-2 2l4-4M0 8l8-8M6 10l4-4' stroke='" + cor + "' stroke-width='1'/>",
    "width='8' height='8'");
const olhoRiscado = (cor) => svg(
    "<path d='M2 12q10-9 20 0q-10 9-20 0z'/><circle cx='12' cy='12' r='2.5'/><path d='M4 20L20 4'/>",
    "width='24' height='24' viewBox='0 0 24 24' fill='none' stroke-width='2' stroke-linecap='round' stroke='" + cor + "'");

// O epicentro é o que se vê do outro lado da sala: com o zoom afastado, a
// espessura cresce na mesma medida (o grafo.js mantém `longe` em dia).
// No mapa total, de muito mais longe, para de crescer: senão o traço cobre o bairro.
const longe = (base) => (e) => base * Math.min(8, e.data('longe') || 1);
const deLonge = (e) => crescer(e.data('longe'));
const nomeDoBairro = (e) => Math.min(e.data('longe') || 1, e.data('l') / 160);   // cabem umas 18 letras

/** Os pontos do caminho (`rota`, grafo.js) como o Cytoscape os quer: quanto da reta entre as pontas, e a que distância dela. */
function naReta(e) {
    const p = e.source().position(), q = e.target().position(), dx = q.x - p.x, dy = q.y - p.y, c = Math.hypot(dx, dy) || 1;
    return e.data('rota').map(([x, y]) => [((x - p.x) * dx + (y - p.y) * dy) / (c * c), ((y - p.y) * dx - (x - p.x) * dy) / c]);
}
// A linha com dobras vai até o meio da ficha, que a cobre. Se parasse na borda, a dobra que cai dentro da ficha, que cresce de longe,
// faria o Cytoscape não desenhar a linha. No que está aberto ela para na borda: por dentro, passaria por cima das portas.
const ateOnde = (no) => (no.isParent() ? 'outside-to-node' : 'inside-to-node');
const doVao = (e) => e.source().position('x') + (e.data('barra') === 'leftward' ? -1 : 1) * (e.source().data('l') / 2 + DEGRAU);
/** O ícone de corte, a 16 px da borda da ficha, na direção da primeira dobra. */
function daBorda(no, x, y) {
    if (no.isParent()) return 16;
    const ux = Math.abs(x - no.position('x')) || 1e-6, uy = Math.abs(y - no.position('y')) || 1e-6, vezes = no.data('lc') ? deLonge(no) : 1;
    return 16 + Math.hypot(ux, uy) * Math.min((no.data('lc') || no.data('l')) * vezes / 2 / ux, (no.data('ac') || no.data('a')) * vezes / 2 / uy);
}

/** `c`: { fundo, sup, sup2, texto, fraco, linha, ambar, vermelho, sombra, contra, cego, destaque, fonte }. */
export function estilo(c) {
    const regra = (seletor, regras) => ({ selector: seletor, style: regras });
    return [
        // ── Nós: host, segmento, proxy e servidor ───────────────────────────
        regra('node', {
            'shape': 'round-rectangle', 'width': 'data(l)', 'height': 'data(a)',
            'background-color': c.sup, 'border-width': 1, 'border-color': c.linha,
            'label': 'data(rotulo)', 'color': c.texto, 'font-family': c.fonte, 'font-size': 11,
            'text-valign': 'center', 'text-halign': 'center', 'text-wrap': 'wrap',
            'min-zoomed-font-size': 6,
        }),
        // RF-17: fechado, o host é uma ficha do tamanho do nome. O lugar das portas (`l` e `a`) fica reservado no leiaute, sem
        // desenho: a caixa grande só aparece quando há o que mostrar dentro dela.
        regra('node[nivel = "no"]', {
            'width': (e) => e.data('lc') * deLonge(e), 'height': (e) => e.data('ac') * deLonge(e),
            'font-size': (e) => 11 * deLonge(e),
        }),
        regra('node[tipo = "segmento"]', { 'shape': 'ellipse' }),
        regra('node[tipo = "proxy"], node[tipo = "servidor"]', { 'shape': 'hexagon' }),

        regra('node[visual = "problema"]', { 'border-width': 3, 'border-color': c.ambar }),
        regra('node[visual = "epicentro"]', { 'border-width': longe(4), 'border-color': c.vermelho }),
        regra('node[visual = "sombra"]', { 'background-color': c.sombra, 'border-color': c.sombra, 'color': c.contra }),
        regra('node[visual = "cego"]', {
            'border-style': 'dashed', 'border-color': c.cego,
            'background-image': [hachura(c.cego), olhoRiscado(c.texto)],
            'background-repeat': ['repeat', 'no-repeat'], 'background-fit': 'none',
            'background-width': ['8px', '14px'], 'background-height': ['8px', '14px'],
            'background-position-x': ['0px', '3px'], 'background-position-y': ['0px', '2px'],
            'background-clip': 'node',
            'text-background-color': c.sup, 'text-background-opacity': 0.9, 'text-background-padding': 2,
            // O olho riscado fica à esquerda do nome, e a ficha ganha o lugar dele, até onde o lugar reservado deixa.
            'width': (e) => Math.min(e.data('l'), e.data('lc') + 22) * deLonge(e), 'text-margin-x': (e) => 8 * deLonge(e),
        }),
        regra('node[visual = "desconhecido"]', { 'border-style': 'dotted', 'border-width': 2, 'color': c.fraco }),

        // De longe, quem não tem lugar para o nome vira um ponto (grafo.js, `nomear`). Sob o ponteiro ele diz quem é.
        regra('node[nivel = "no"][?calado]', {
            'shape': 'ellipse', 'width': (e) => 12 * deLonge(e), 'height': (e) => 12 * deLonge(e),
            'text-opacity': 0, 'background-image': 'none', 'text-margin-x': 0,
        }),
        regra('node[nivel = "no"][?calado].tv-perto', {
            'text-opacity': 1, 'text-valign': 'top', 'text-margin-y': -4, 'z-index': 20,
            'text-background-color': c.sup, 'text-background-opacity': 0.92, 'text-background-padding': 3,
        }),

        // Mapa total (RF-13): o fundo de cada mapa, com o nome no tamanho que se lê de longe e que cabe nele.
        regra('node[nivel = "bairro"]', {
            // Meio transparente: no tema escuro, a ligação na sombra sumiria em cima dele.
            'background-color': c.sup2, 'background-opacity': 0.4, 'border-width': longe(1), 'z-compound-depth': 'bottom', 'z-index': 0, 'events': 'no',
            'font-size': (e) => 14 * nomeDoBairro(e), 'font-weight': 'bold',
            'text-valign': 'top', 'text-margin-y': (e) => 17 * nomeDoBairro(e),
            'text-wrap': 'ellipsis', 'text-max-width': 'data(l)', 'min-zoomed-font-size': 5,
        }),

        // Host aberto: o nome sobe para cima da caixa e as portas a preenchem.
        regra('node[nivel = "no"]:parent', {
            'text-valign': 'top', 'text-margin-y': -3, 'padding': BORDA,
            'min-width': (e) => e.data('l') - 2 * BORDA, 'min-height': (e) => e.data('a') - e.data('titulo') - 2 * BORDA,
        }),

        // ── Porta e VLAN (níveis 2 e 3) ─────────────────────────────────────
        regra('node[nivel = "porta"]', {
            'background-color': c.sup2, 'font-size': 8, 'min-zoomed-font-size': 7,
            'text-wrap': 'ellipsis', 'text-max-width': 112,
        }),
        regra('node[nivel = "porta"]:parent', {
            'text-valign': 'top', 'text-margin-y': 11, 'padding': BORDA_PORTA,
            'min-width': (e) => e.data('l') - 2 * BORDA_PORTA, 'min-height': (e) => e.data('a') - 2 * BORDA_PORTA,
            'min-height-bias-top': '100%', 'min-height-bias-bottom': '0%',
        }),
        regra('node[nivel = "vlan"]', {
            'width': L_VLAN, 'height': A_VLAN, 'background-color': c.sup, 'border-width': 0.5,
            'font-size': 5, 'min-zoomed-font-size': 7,
        }),
        regra('node[nivel = "vlan"][?inferido]', { 'border-style': 'dashed' }),
        // Porta e VLAN de quem acabou de abrir entram aos poucos.
        regra('node[nivel = "porta"], node[nivel = "vlan"]', { 'transition-property': 'opacity', 'transition-duration': 160 }),
        regra('node.tv-nasce', { 'opacity': 0 }),
        regra('node[nivel != "no"][estado = "down"]', { 'border-width': 1.5, 'border-color': c.vermelho }),
        regra('node[nivel != "no"][estado = "desconhecido"]', { 'border-style': 'dotted', 'color': c.fraco }),

        // ── Ligações: traço pela camada ─────────────────────────────────────
        regra('edge', {
            'curve-style': 'bezier', 'width': 2, 'line-color': c.linha,
            'label': 'data(rotulo)', 'color': c.texto, 'font-family': c.fonte, 'font-size': 9,
            'text-background-color': c.fundo, 'text-background-opacity': 1, 'text-background-padding': 2,
            'text-background-shape': 'roundrectangle',
            'source-label': 'data(corte_a)', 'target-label': 'data(corte_b)',
            'source-text-offset': 16, 'target-text-offset': 16,
            'min-zoomed-font-size': 6,
        }),
        regra('edge[camada = "virtual"]', { 'line-style': 'dashed', 'line-dash-pattern': [7, 4] }),
        regra('edge[camada = "internet"]', { 'line-style': 'dotted' }),
        // O organograma de quem só tem a gerência (grafo.js, `enfileirar`): a linha sai pelo lado do host, sobe no vão entre as colunas
        // e corre até quem o lê. As da mesma coluna sobem juntas; o rótulo de cada uma taparia o das outras, e aparece sob o ponteiro.
        regra('edge[?barra]', {
            'curve-style': 'taxi', 'taxi-direction': 'data(barra)', 'edge-distances': 'node-position',
            'taxi-turn': (e) => e.source().data('l') / 2 + DEGRAU, 'taxi-turn-min-distance': 1,
            'source-endpoint': (e) => ateOnde(e.source()), 'target-endpoint': (e) => ateOnde(e.target()),
            'source-text-offset': (e) => daBorda(e.source(), doVao(e), e.source().position('y')),
            'target-text-offset': (e) => daBorda(e.target(), doVao(e), e.target().position('y')),
        }),
        regra('edge[?barra][!epicentro]', { 'label': '' }),
        // A linha que contorna quem está no caminho (grafo.js, `contornar`).
        regra('edge[?rota]', {
            'curve-style': 'segments', 'edge-distances': 'node-position',
            'segment-weights': (e) => naReta(e).map(([w]) => w).join(' '), 'segment-distances': (e) => naReta(e).map(([, d]) => d).join(' '),
            'source-endpoint': (e) => ateOnde(e.source()), 'target-endpoint': (e) => ateOnde(e.target()),
            'source-text-offset': (e) => daBorda(e.source(), ...e.data('rota')[0]),
            'target-text-offset': (e) => daBorda(e.target(), ...e.data('rota')[e.data('rota').length - 1]),
        }),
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
        regra('edge[estado = "sombra"]', { 'line-color': c.sombra, 'width': 3, 'line-opacity': 1 }),
        regra('edge[estado = "cego"], edge[estado = "desconhecido"]', { 'line-color': c.cego, 'color': c.fraco }),
        regra('edge[estado = "queda"]', { 'line-color': c.vermelho }),
        regra('edge[?epicentro]', {
            'width': longe(4), 'z-index': 10, 'font-size': 14, 'color': c.vermelho,
            // Em um mapa grande cada quadro da transição redesenha tudo, e o processador não para: lá o pulso só alterna.
            'transition-property': 'width', 'transition-duration': (e) => (e.cy().nodes().length > 400 ? 0 : 1000),
        }),
        regra('edge.tv-pulso', { 'width': longe(8) }),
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
        regra('edge.tv-perto', { 'label': 'data(rotulo)', 'underlay-color': c.destaque, 'underlay-opacity': 0.3, 'underlay-padding': 3, 'z-index': 9 }),
        regra('edge.tv-logica', { 'line-style': 'dashed', 'line-dash-pattern': [7, 4] }),

        // ── Conversa (009): o rascunho e quem está editando, uma camada à parte ─
        // Sai: tracejada e apagada. Apagada pelo traço ralo, não pela opacidade: a cor continua com o contraste do estado.
        regra('edge.tv-sai', { 'line-style': 'dashed', 'line-dash-pattern': [2, 7] }),
        // As arestas provisórias ainda não existem: vêm na cor de destaque, e não se clica nelas.
        regra('edge[?rascunho]', { 'events': 'no', 'line-color': c.destaque, 'color': c.destaque, 'z-index': 11 }),
        // Entra: tracejada, com as portas propostas no rótulo.
        regra('edge.tv-entra', { 'line-style': 'dashed', 'line-dash-pattern': [7, 4], 'width': 3 }),
        // Em edição por outra pessoa: o nome dela no rótulo, com moldura. A ligação que ela está criando vem pontilhada.
        regra('edge[marca]', { 'label': (e) => [e.data('rotulo'), e.data('marca')].filter(Boolean).join(' · ') }),
        regra('edge.tv-marca', { 'text-border-width': 1, 'text-border-color': c.destaque, 'text-border-opacity': 1 }),
        regra('edge.tv-marca[?rascunho]', { 'line-style': 'dotted' }),
        regra('node.tv-assunto', { 'outline-width': 3, 'outline-color': c.destaque, 'outline-offset': 3 }),

        // Aberta no dossiê, acesa pelo cartão da mesa (006, RF-07) ou assunto da conversa (009).
        regra('edge.tv-aberta, edge.tv-realce, edge.tv-assunto', { 'display': 'element', 'underlay-color': c.destaque, 'underlay-opacity': 0.35, 'underlay-padding': 5 }),
    ];
}
