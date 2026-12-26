// SPDX-License-Identifier: AGPL-3.0-or-later
// Folha de estilo do Cytoscape: o equipamento é o ícone do tipo dele, com o nome, o IP e o que ele é embaixo (013, D-16). O estado vai
// na cor do ícone, no selo e na última linha. Na ligação, a cor e o traço dizem o tipo (tipos.js, D-18), e os sinais vêm por cima dele:
// a queda toma a cor, e o traço continua; o estado vai também no texto.
//
// As cores vêm dos tokens --tv-* de topologia-viva.css, lidos pelo principal.js; as dos tipos, de tipos.js.
import { icone, tamanho } from './icones.js';
import { aba, FINA, letraDaAba, NOME, textoApontado, textoDa, textoNo } from './letras.js';
import { LARGURA, naLargura, PRESUMIDA, RESTO, SEM_VISAO, TIPOS } from './tipos.js';

// O que se vê do outro lado da sala: quem parou tem um halo em volta do ícone, que de longe cresce.
const halo = (cor) => 'data:image/svg+xml;utf8,' + encodeURIComponent("<svg xmlns='http://www.w3.org/2000/svg' width='200' height='200' viewBox='0 0 100 100' "
    + `preserveAspectRatio='none'><rect x='1.5' y='1.5' width='97' height='97' rx='16' fill='${cor}' fill-opacity='.2' stroke='${cor}' stroke-width='2.5'/></svg>`);
const doHalo = (e, menor) => Math.max(menor, 15 * Math.min(20, e.data('longe') || 1));

// Os números que o grafo.js mantém em dia com o zoom (`detalhar`).
const fator = (e) => e.data('fator') || 1, icDe = (e) => { const { l, a } = tamanho(e.data('desenho')), vezes = e.data('cheio') || 1; return { l: l * vezes, a: a * vezes }; };
/** A largura da linha, que de longe engrossa, e o traço dela, que cresce junto. */
const larga = (w) => (e) => w * (e.data('grosso') || 1);
const doTipo = (w) => (e) => larga(w)(e) * (e.data('presumida') ? PRESUMIDA : 1);
const risco = (traco, w = LARGURA.tipo) => (e) => naLargura(traco, w).map(larga).map((f) => f(e));
const daMoldura = (e) => 1.1 * Math.min(16, e.data('longe') || 1);
const primeira = (e) => e.data('rotulo').split('\n')[0];
const noIcone = (qual) => (e) => '0px ' + (e[qual]().data('sobe') || 0) + 'px';

/** O texto em uma pílula: com a borda na cor do que ele diz. */
const pilula = (cor) => ({ 'text-border-width': 0.9, 'text-border-color': cor, 'text-border-opacity': 1, 'text-background-padding': 2.5 });

/** `c`: { tema, fundo, sup, texto, fraco, moldura, ambar, vermelho, sombra, cego, destaque, fonte }. */
export function estilo(c) {
    const regra = (seletor, regras) => ({ selector: seletor, style: regras });
    const tipos = (seletor, w) => [...TIPOS].map(([id, t]) => regra(`${seletor}[tipo = "${id}"]`, {
        'line-color': t[c.tema], 'width': doTipo(id === 'fisica' && w === LARGURA.tipo ? LARGURA.fisica : w),
        ...(t.traco.length ? { 'line-style': 'dashed', 'line-dash-pattern': risco(t.traco, w), 'line-cap': t.ponta || 'butt' } : { 'line-style': 'solid' }),
    }));
    const corDaFaixa = (e) => ({ queda: c.vermelho, sombra: c.sombra }[e.data('estado')] || TIPOS.get('fisica')[c.tema]);
    // A faixa de destaque vai por baixo da linha. Na DWDM esse lugar é do risco duplo, e ela vai por cima, transparente. No resto do filtro,
    // a DWDM é uma linha como as outras.
    const faixa = (seletor, opacidade, sobra, mais) => [
        regra(seletor, { 'underlay-color': c.destaque, 'underlay-opacity': opacidade, 'underlay-padding': larga(sobra), ...mais }),
        regra(seletor.split(', ').map((um) => um + '[tecnologia = "dwdm"]').join(), {
            'underlay-color': corDaFaixa, 'underlay-opacity': (e) => (e.hasClass('tv-resto') ? 0 : 1), 'underlay-padding': larga(1.7),
            'overlay-color': c.destaque, 'overlay-opacity': opacidade, 'overlay-padding': larga(sobra),
        }),
    ];
    const daConversa = c.tema === 'escuro' ? 0.45 : 0.34;
    const contorno = (w) => ({ 'outline-width': w, 'outline-color': c.destaque, 'outline-offset': 3 });
    return [
        regra('node', { 'width': 'data(l)', 'height': 'data(a)', 'label': 'data(rotulo)', 'color': c.texto, 'font-family': c.fonte, 'font-weight': 'bold' }),
        // ── Equipamento, rede e quem mede ───────────────────────────────────
        // O nó é a pegada inteira, transparente, com o ícone no alto e o texto embaixo. As duas letras e o fundo do texto são do letras.js.
        regra('node[nivel = "no"]', {
            'shape': 'round-rectangle', 'background-opacity': 0, 'border-width': 0,
            'background-image': (e) => icone(e.data('desenho'), e.data('visual'), c), 'background-fit': 'none', 'background-clip': 'none', 'background-repeat': 'no-repeat',
            'background-width': (e) => icDe(e).l, 'background-height': (e) => icDe(e).a, 'background-position-x': '50%', 'background-position-y': '0px',
            // De longe só o nome, sempre do mesmo tamanho na tela.
            'label': (e) => (fator(e) > 1 ? primeira(e) : textoNo(e)), 'font-size': (e) => NOME * fator(e), 'min-zoomed-font-size': 5,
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

        // ── Ligações ────────────────────────────────────────────────────────
        // Reta, ou com as dobras que o `contornar` (grafo.js) lhe deu. Ela vai de ícone a ícone, e entra por baixo deles.
        regra('edge', {
            'curve-style': 'straight', 'edge-distances': 'endpoints', 'source-endpoint': noIcone('source'), 'target-endpoint': noIcone('target'),
            'label': (e) => (e.data('calada') ? '' : textoDa(e, e.data('breve'))), 'color': c.texto, 'font-family': c.fonte, 'font-size': 10,
            'text-margin-x': (e) => e.data('mx') || 0, 'text-margin-y': (e) => e.data('my') || 0,   // o lugar que o letras.js achou
            'text-background-color': c.fundo, 'text-background-opacity': 1, 'text-background-padding': 2, 'text-background-shape': 'roundrectangle',
            'min-zoomed-font-size': 5, 'text-events': 'yes',   // o texto também é a ligação
        }),
        // RF-04: o nome da porta, em cada ponta. O ângulo é nosso: o `autorotate` do 3.28.1 gira o texto da ponta pelo meio da linha.
        ...[['a', 'source'], ['b', 'target']].map(([lado, qual]) => {
            const nome = { [qual + '-label']: `data(nome_${lado})`, [qual + '-text-offset']: `data(em_${lado})`, [qual + '-text-rotation']: (e) => e.data('giro_' + lado) + 'rad' };
            return regra(`edge[?em_${lado}]`, nome);
        }),
        // As várias ligações entre os mesmos dois. A abertura é nossa: a do Cytoscape troca de lado com a ordem de chegada.
        regra('edge[?leque]', { 'curve-style': 'unbundled-bezier', 'control-point-weights': 0.5, 'control-point-distances': 'data(leque)' }),
        // A linha que não vai reta: a do organograma e a que contorna quem está no caminho. As dobras quem dá é o `tracar` (grafo.js).
        regra('edge[?rota]', { 'curve-style': 'unbundled-bezier' }),

        // ── O tipo: cor e traço ─────────────────────────────────────────────
        ...tipos('edge', LARGURA.tipo),
        ...[...TIPOS].filter(([id]) => id !== 'fisica').map(([id, t]) => regra(`edge[tipo = "${id}"]`, pilula(t[c.tema]))),
        // Presumida: mais fina e um pouco mais clara. Abaixo de 80% de cor o contraste passaria do piso de 3:1.
        regra('edge[?presumida]', { 'line-opacity': 0.85 }),
        // As do equipamento clicado, e o escolhido no filtro, engrossam.
        regra('edge.tv-doclicado', { 'width': doTipo(LARGURA.clicada), 'z-index': 5 }),
        ...tipos('edge.tv-escolhida', LARGURA.escolhida),
        regra('edge.tv-escolhida', { 'z-index': 6 }),

        // ── Os sinais, por cima do tipo ─────────────────────────────────────
        regra('edge[estado = "cego"], edge[estado = "desconhecido"]', { 'line-style': 'dashed', 'line-cap': 'butt', 'line-dash-pattern': risco(SEM_VISAO), 'color': c.fraco }),
        // A sombra vai inteira mesmo presumida: no tema escuro ela já parte de 3,7:1.
        regra('edge[estado = "sombra"]', { 'line-color': c.sombra, 'width': larga(LARGURA.sombra), 'line-opacity': 1 }),
        regra('edge.tv-escolhida[estado = "sombra"]', { 'width': larga(LARGURA.escolhida) }),
        regra('edge[?conflito]', { 'color': c.ambar, 'font-weight': 'bold', ...pilula(c.ambar) }),
        regra('edge[estado = "queda"]', { 'line-color': c.vermelho, 'width': larga(LARGURA.queda), 'z-index': 10, 'color': c.vermelho, 'font-weight': 'bold', ...pilula(c.vermelho) }),
        regra('edge[camada = "internet"][estado = "queda"]', { 'width': larga(1.5) }),
        regra('edge.tv-escolhida[estado = "queda"]', { 'width': larga(LARGURA.quedaEscolhida) }),
        regra('edge[?epicentro]', {
            // Em um mapa grande cada quadro da transição redesenha tudo, e o processador não para: lá o pulso só alterna.
            'transition-property': 'width', 'transition-duration': (e) => (e.cy().mutableElements().length > 900 ? 0 : 1000),
        }),
        regra('edge.tv-pulso', { 'width': larga(LARGURA.quedaEscolhida) }),
        // A gerência em colunas: o tronco é de todas. Fina e sem texto, também na queda, que o equipamento já mostra; o texto aparece sob o ponteiro.
        regra('edge[?barra]', { 'width': larga(1.1), 'label': '' }),
        regra('edge[?barra][estado = "queda"]', { 'width': larga(1.5) }),
        regra('edge[?barra].tv-escolhida', { 'width': larga(2.2) }),
        // DWDM: risco duplo. A linha leva a cor do fundo, e a faixa de baixo, a do tipo ou a do estado.
        regra('edge[tecnologia = "dwdm"]', { 'line-color': c.fundo, 'line-opacity': 1, 'width': larga(1.8), 'underlay-opacity': 1, 'underlay-padding': larga(1.7), 'underlay-color': corDaFaixa, ...pilula(TIPOS.get('fisica')[c.tema]) }),
        regra('edge[tecnologia = "dwdm"].tv-escolhida, edge[tecnologia = "dwdm"][estado = "queda"]', { 'width': larga(2.2), 'underlay-padding': larga(2.1) }),
        regra('edge[tecnologia = "dwdm"][estado = "queda"]', pilula(c.vermelho)),
        // RF-05: o resto, com um filtro. Depois dos sinais: a sombra e o sem visão também se calam. Queda, conflito, rascunho e edição nunca
        // levam esta classe (grafo.js, `mostrar`).
        regra('edge.tv-resto', { 'line-color': RESTO[c.tema], 'line-style': 'solid', 'width': larga(LARGURA.resto), 'line-opacity': 1, 'label': '', 'underlay-opacity': 0, 'z-index': 0 }),
        regra('edge.tv-resto[?em_a]', { 'source-label': '' }),
        regra('edge.tv-resto[?em_b]', { 'target-label': '' }),

        // ── O que a pessoa está vendo ou fazendo ────────────────────────────
        // RF-06: a L2VPN fora do filtro dela.
        regra('.tv-fora', { 'display': 'none' }),
        // RF-14: o nó que a busca achou no mapa total.
        regra('node.tv-achado', { ...contorno(3), 'underlay-color': c.destaque, 'underlay-opacity': 0.18, 'underlay-padding': 12 }),
        // Sob o ponteiro: o host, as ligações dele e quem está na outra ponta.
        regra('node.tv-perto', { ...contorno(2), 'outline-offset': 1 }),
        ...faixa('edge.tv-perto', 0.3, 3, { 'label': (e) => textoDa(e), 'z-index': 12 }),
        // A linha apontada vem para a frente até dos equipamentos: o texto dela, inteiro, pode ser maior que o vão entre os dois.
        regra('edge.tv-apontada', { 'label': textoApontado, 'z-index-compare': 'manual', 'z-index': 99 }),

        // Conversa (009): o rascunho e quem está editando. Uma faixa por baixo, e o texto diz o quê; o traço de baixo não muda, para não se
        // confundir com o de outro tipo. As arestas provisórias ainda não existem: não se clica nelas.
        regra('edge[?rascunho], edge:loop', { 'curve-style': 'bezier' }),   // ao lado da de verdade, se houver
        regra('edge[?rascunho]', { 'events': 'no' }),
        ...faixa('edge.tv-entra, edge.tv-sai, edge.tv-define, edge.tv-marca', daConversa, 5, { 'color': c.destaque, 'font-weight': 'bold', 'z-index': 11, ...pilula(c.destaque) }),
        regra('node.tv-define, node.tv-marca', { 'underlay-color': c.destaque, 'underlay-opacity': daConversa, 'underlay-padding': 4 }),
        // O host do painel do equipamento (013) e o do assunto da conversa.
        regra('node.tv-aberta, node.tv-assunto', contorno(1.8)),
        // Aberta no dossiê, acesa pelo cartão da mesa (006, RF-07) ou assunto da conversa (009).
        ...faixa('edge.tv-aberta, edge.tv-realce, edge.tv-assunto', 0.35, 5, { 'display': 'element' }),
        regra('edge[?cima]', { 'z-index': 13 }),   // o texto que só achou lugar em cima de outra linha
    ];
}
