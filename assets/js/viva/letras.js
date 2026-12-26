// SPDX-License-Identifier: AGPL-3.0-or-later
// Os textos do desenho (013, D-16 e D-20): duas letras no mesmo rótulo do equipamento, e o lugar do nome da porta e do texto da
// ligação, que procuram ao longo da linha onde não tapam ninguém.
import { tamanho } from './icones.js';

/** A letra do nome e a das outras linhas, em pixels do modelo. O nome do ponto e da rede é todo na fina. */
export const NOME = 11, FINA = 9.5;
/** A partir de que zoom cada texto da linha aparece. */
export const ZOOM_TEXTO = 0.55, ZOOM_PORTA = 0.9;

/**
 * A primeira linha do rótulo como o Cytoscape a põe, em negrito; as outras, na letra fina e na cor fraca. E o fundo de cada linha do
 * tamanho dela: o do Cytoscape é um bloco só, da largura do nome, e apagava as ligações ao lado do IP.
 * O `drawText` do 3.28.1 é interno, e chama `fillText` uma vez por linha: troca-se a letra a partir da segunda. A medida, a cópia
 * guardada do rótulo e o clique continuam os dele. Um teste (letras.test.mjs) acusa se ele mudar.
 */
export function duasLetras(desenhista, c) {
    const original = desenhista.drawText;
    desenhista.drawText = function (ctx, ele, prefixo, ...resto) {
        if (!ele.isNode() || ele.data('nivel') !== 'no') return original.call(this, ctx, ele, prefixo, ...resto);
        const pinta = ctx.fillText, letra = ele.pstyle('font-size').pfValue, folga = letra / 4.4;
        let linha = 0;
        ctx.fillText = function (texto, x, y) {
            let tinta = ctx.fillStyle;
            if (linha++ && ele.data('tipo') !== 'segmento') {
                ctx.font = letra * FINA / NOME + 'px ' + c.fonte;
                tinta = c.fraco;
            }
            const largo = ctx.measureText(texto), alto = ctx.measureText('Hg');
            ctx.fillStyle = c.fundo;
            ctx.fillRect(x - largo.actualBoundingBoxLeft - folga, y - alto.actualBoundingBoxAscent - 0.7 * folga,
                largo.actualBoundingBoxLeft + largo.actualBoundingBoxRight + 2 * folga, alto.actualBoundingBoxAscent + alto.actualBoundingBoxDescent + 1.4 * folga);
            ctx.fillStyle = tinta;
            pinta.call(ctx, texto, x, y);
        };
        try {
            return original.call(this, ctx, ele, prefixo, ...resto);
        } finally {
            delete ctx.fillText;
        }
    };
}

/** O ponto (x, y) está no que se vê do equipamento: o ícone, ou o texto embaixo dele. */
function noDesenho(no, x, y) {
    const { l, a } = tamanho(no.data('desenho')), cheio = no.data('cheio') || 1, fator = no.data('fator') || 1, longe = fator > 1;
    const lado = Math.abs(x - no.position('x')), alto = no.position('y') - no.data('a') / 2, fim = alto + a * cheio + 3;
    if (y <= fim) return y >= alto - 3 && lado <= l * cheio / 2 + 3;
    return !no.data('calado') && lado <= (longe ? no.data('largo') * fator : no.data('texto')) / 2 && y <= (longe ? fim + 14 * fator : alto + no.data('a'));
}
/**
 * O nó é a pegada inteira do equipamento, transparente e por cima das linhas: o clique no meio de uma linha curta abria quem está na
 * ponta dela. Fora do que se vê do equipamento, ganha a linha. O `findNearestElements` do 3.28.1 é interno, e devolve o nó e a linha
 * que estão sob o ponteiro, o de cima primeiro; letras.test.mjs acusa se ele mudar.
 */
export function linhaPrimeiro(desenhista) {
    const original = desenhista.findNearestElements;
    desenhista.findNearestElements = function (x, y, ...resto) {
        const perto = original.call(this, x, y, ...resto), linha = perto.find((e) => e.isEdge());
        if (!linha || !perto[0].isNode() || perto[0].data('nivel') !== 'no' || noDesenho(perto[0], x, y)) return perto;
        return [linha, ...perto.filter((e) => e !== linha)];
    };
}

/** O que o rascunho faz com a ligação, ou com o tipo do equipamento, por extenso: a faixa por baixo diz só que há um. */
const RASCUNHO = [['tv-entra', 'rascunho: entra'], ['tv-sai', 'rascunho: sai'], ['tv-define', 'rascunho: novo tipo']];
const daConversa = (e) => RASCUNHO.filter(([classe]) => e.hasClass(classe)).map(([, texto]) => texto).concat(e.data('marca') || []);
/**
 * O que se escreve no meio da linha: o que ela é, o que muda no rascunho e, se outra pessoa a está editando, quem. `breve`, para a linha
 * curta: só o que pede atenção.
 */
export const textoDa = (e, breve = false) => (breve ? [e.data('estado') === 'queda' && '✂ caiu', e.data('conflito') && '≠'] : [e.data('rotulo')])
    .concat(daConversa(e)).filter(Boolean).join(' · ');
/** O mesmo, com o ponteiro na linha: e as portas, se uma delas não está escrita na ponta. */
export function textoApontado(e) {
    const { nome_a: a, nome_b: b, em_a: emA, em_b: emB } = e.data();
    return [textoDa(e), (a && !emA) || (b && !emB) ? (a || '?') + ' ↔ ' + (b || '?') : ''].filter(Boolean).join(' · ');
}
/** O rótulo do equipamento. O que há na conversa sobre ele toma a última linha, que é a que o leiaute reserva. */
export function textoNo(e) {
    const { rotulo, ultima } = e.data(), novo = daConversa(e).join(' · ');
    return novo ? (ultima ? rotulo.slice(0, -ultima.length - 1) : rotulo) + '\n' + novo : rotulo;
}

/** Por onde a linha passa, como o Cytoscape a traçou, com cada curva em oito trechos retos: [[x, y], …]. */
function pontosDe(e) {
    const { allpts: p = [], edgeType, badLine } = e[0]._private.rscratch, pontos = [];
    if (badLine) return pontos;
    if (!/bezier/.test(edgeType)) {
        for (let i = 0; i + 1 < p.length; i += 2) pontos.push([p[i], p[i + 1]]);
        return pontos;
    }
    for (let i = 0; i + 5 < p.length; i += 4) {   // ponta, controle, ponta, controle, …
        for (let k = i ? 1 : 0; k <= 8; k++) {
            const t = k / 8, u = 1 - t;
            pontos.push([0, 1].map((j) => u * u * p[i + j] + 2 * u * t * p[i + 2 + j] + t * t * p[i + 4 + j]));
        }
    }
    return pontos;
}

/** A linha contada em pixels a partir da ponta `a`: { total, em(s) }, com o ponto e o ângulo ali. */
function regua(pontos) {
    const ate = [0];
    pontos.slice(1).forEach(([x, y], i) => ate.push(ate[i] + Math.hypot(x - pontos[i][0], y - pontos[i][1])));
    return { total: ate[ate.length - 1], em: (s) => {
        let i = 0;
        while (i < ate.length - 2 && ate[i + 1] < s) i++;
        const [p, q] = [pontos[i], pontos[i + 1]], t = (s - ate[i]) / (ate[i + 1] - ate[i] || 1);
        return { x: p[0] + (q[0] - p[0]) * t, y: p[1] + (q[1] - p[1]) * t, g: Math.atan2(q[1] - p[1], q[0] - p[0]) };
    } };
}

/** Duas caixas { x, y, l, a, g }, giradas de `g`, se tocam? */
export function tocamGiradas(p, q) {
    if (Math.hypot(p.x - q.x, p.y - q.y) > (Math.hypot(p.l, p.a) + Math.hypot(q.l, q.a)) / 2) return false;
    const eixos = [p.g, q.g].flatMap((g) => [[Math.cos(g), Math.sin(g)], [-Math.sin(g), Math.cos(g)]]);
    const raio = (c, [x, y]) => (c.l * Math.abs(Math.cos(c.g) * x + Math.sin(c.g) * y) + c.a * Math.abs(Math.cos(c.g) * y - Math.sin(c.g) * x)) / 2;
    return eixos.every((e) => Math.abs((p.x - q.x) * e[0] + (p.y - q.y) * e[1]) < raio(p, e) + raio(q, e));
}

/** Um quadro onde se põem caixas, e que diz em quem uma toca. Em quadras, para não comparar todas com todas. */
function quadro() {
    const LADO = 256, quadras = new Map();
    const cada = (c, f) => {
        const l = (c.l * Math.abs(Math.cos(c.g)) + c.a * Math.abs(Math.sin(c.g))) / 2, a = (c.l * Math.abs(Math.sin(c.g)) + c.a * Math.abs(Math.cos(c.g))) / 2;
        for (let i = Math.floor((c.x - l) / LADO); i <= Math.floor((c.x + l) / LADO); i++) {
            for (let j = Math.floor((c.y - a) / LADO); j <= Math.floor((c.y + a) / LADO); j++) f(i * 65536 + j);
        }
    };
    return {
        por: (c) => cada(c, (k) => { if (quadras.has(k)) quadras.get(k).push(c); else quadras.set(k, [c]); }),
        quem: (c) => {
            const perto = new Set();
            cada(c, (k) => (quadras.get(k) || []).forEach((o) => perto.add(o)));
            return [...perto].filter((o) => tocamGiradas(c, o));
        },
    };
}

/** A letra do nome de um mapa: cresce de longe, até caber nele umas 18 letras. */
export const letraDaAba = (l, longe) => 14 * Math.min(longe || 1, l / 160);
/** A aba com o nome, no alto da moldura `m`, à esquerda. Ela começa sempre no mesmo ponto: à esquerda dela passam as linhas que a contornam. */
export function aba({ x, y, l, a, rotulo }, longe) {
    const t = letraDaAba(l, longe), larga = Math.min(0.95 * l, (0.6 * rotulo.length + 0.8) * t);
    return { x: x - 0.464 * l + larga / 2, y: y - a / 2 + 0.72 * t, l: larga, a: 1.44 * t };
}

/** O que cada equipamento ocupa agora, em duas caixas: o ícone e, embaixo, o texto que ele mostra. */
export function ocupa(n) {
    const { a, desenho, fator = 1, cheio = 1, calado, largo, texto } = n.data(), { x, y } = n.position(), ic = tamanho(desenho), topo = y - a / 2, alto = ic.a * cheio;
    const letras = fator > 1 ? { l: calado ? 0 : largo * fator, a: calado ? 0 : 14 * fator } : { l: texto, a: a - ic.a - 3 };
    return [{ x, y: topo + alto / 2, l: ic.l * cheio, a: alto, g: 0 }, { x, y: topo + alto + 3 + letras.a / 2, ...letras, g: 0 }].filter((c) => c.l);
}

/**
 * Põe os textos das linhas que estão à vista. O do meio procura um lugar ao longo da linha em que não tape equipamento, nome nem outro
 * texto, e de preferência nenhuma outra linha; se só houver em cima de uma, passa por cima dela. O nome da porta procura o dele perto
 * da ponta, sem tocar equipamento, texto nem outra linha. Quem não acha lugar fica calado, e aparece com o ponteiro na linha (estilo.js).
 * `desenhista` existe para o teste; no navegador é o do Cytoscape.
 */
export function escrever(cy, desenhista = cy.renderer()) {
    if (!desenhista || !desenhista.calculateLabelDimensions) return;   // sem tela não há o que escrever
    const zoom = cy.zoom(), v = cy.extent(), todas = cy.edges(), postos = quadro(), novos = new Map(todas.map((e) => [e.id(), { calada: true, breve: false, cima: false, em_a: null, em_b: null }]));
    if (zoom >= ZOOM_TEXTO) {
        desenhista.recalculateRenderedStyle(cy.elements());
        const linhas = todas.filter((e) => !e.hasClass('tv-fora')).map((e) => ({ e, pontos: pontosDe(e) })).filter(({ pontos }) => pontos.length > 1
            && [[0, v.x1, v.x2], [1, v.y1, v.y2]].every(([eixo, de, ate]) => pontos.some((p) => p[eixo] > de) && pontos.some((p) => p[eixo] < ate)));
        cy.nodes('[nivel = "no"]').forEach((n) => ocupa(n).forEach(postos.por));
        cy.nodes('[nivel = "bairro"]').forEach((m) => postos.por({ ...aba({ ...m.position(), ...m.data() }, m.data('longe')), g: 0 }));
        // As outras linhas também ocupam lugar: o Cytoscape pinta cada uma com o texto dela, e a que vem depois riscaria o texto. Em pedaços, para as quadras.
        linhas.forEach(({ e, pontos }) => pontos.slice(1).forEach(([x, y], i) => {
            const [px, py] = pontos[i], c = Math.hypot(x - px, y - py), n = Math.ceil(c / 200);
            for (let k = 0; k < n; k++) postos.por({ x: px + (x - px) * (k + 0.5) / n, y: py + (y - py) * (k + 0.5) / n, l: c / n, a: 3, g: Math.atan2(y - py, x - px), linha: e.id() });
        }));
        const mede = (e, texto) => desenhista.calculateLabelDimensions(e, texto).width;
        linhas.forEach((l) => { l.regua = regua(l.pontos); });
        // Primeiro o texto do meio, e antes de todos o de quem diz que algo está errado.
        const urge = (e) => e.data('estado') === 'queda' || e.data('conflito') || e.data('rascunho') || daConversa(e).length > 0;
        linhas.filter(({ e }) => textoDa(e) && !e.hasClass('tv-resto')).sort((p, q) => urge(q.e) - urge(p.e)).forEach(({ e, regua: { total, em } }) => {
            const id = e.id(), { midX, midY } = e[0]._private.rscratch;
            const procurar = (breve) => {
                const l = mede(e, textoDa(e, breve)) + 9;
                let melhor = null;
                for (let k = 0; k < 29 && !(melhor && !melhor.falta); k++) {   // do meio para as pontas, um lado de cada vez
                    const c = { ...em((0.5 + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * 0.025) * total), l, a: 18, g: 0 }, toca = postos.quem(c).filter((o) => o.linha !== id);
                    const cortado = c.x - l / 2 < v.x1 || c.x + l / 2 > v.x2 || c.y - 9 < v.y1 || c.y + 9 > v.y2, falta = (cortado ? 2 : 0) + (toca.length ? 1 : 0);
                    if (toca.every((o) => o.linha) && (!melhor || falta < melhor.falta)) melhor = { c, falta, breve, cima: toca.length > 0 };
                }
                return melhor;
            };
            const achado = procurar(false) || (textoDa(e, true) && procurar(true));
            if (!achado) return;
            postos.por(achado.c);
            Object.assign(novos.get(id), { calada: false, breve: achado.breve, mx: Math.round(achado.c.x - midX), my: Math.round(achado.c.y - midY), cima: achado.cima });
        });
        if (zoom >= ZOOM_PORTA) linhas.filter(({ e }) => !e.hasClass('tv-resto')).forEach(({ e, regua: { total, em } }) => ['a', 'b'].forEach((lado) => {
            // O texto do cabo comum vai solto; o dos outros, em uma pílula, que é maior que ele (estilo.js).
            const nome = e.data('nome_' + lado), dono = cy.getElementById(e.data(lado));
            if (!nome || !dono.length) return;
            const id = e.id(), solta = e.data('tipo') === 'fisica' && !e.data('tecnologia') && !urge(e), l = mede(e, nome) + (solta ? 4 : 8), a = solta ? 12.5 : 17, caixas = ocupa(dono), onde = (s) => em(lado === 'a' ? s : total - s);
            const dentro = ({ x, y }) => caixas.some((c) => Math.abs(x - c.x) < c.l / 2 && Math.abs(y - c.y) < c.a / 2 + 3);
            let borda = 0;
            while (borda < total && dentro(onde(borda))) borda += 3;
            const teto = Math.min(total, Math.max(total / 2, borda + l + 3)) - l / 2;   // cada ponta procura até o meio da linha
            for (let s = borda + l / 2 + 3; s <= teto; s += 8) {
                const c = { ...onde(s), l, a }, { g } = c;
                if (postos.quem(c).some((o) => o.linha !== id)) continue;
                postos.por(c);
                // Em pixels e em centésimos: o Cytoscape guarda para sempre cada valor de estilo que já leu.
                Object.assign(novos.get(id), { ['em_' + lado]: Math.round(s), ['giro_' + lado]: +(Math.abs(g) > Math.PI / 2 ? g - Math.sign(g) * Math.PI : g).toFixed(2) });
                return;
            }
        }));
    }
    cy.batch(() => todas.forEach((e) => {
        const novo = novos.get(e.id()), d = e.data();
        if (Object.keys(novo).some((k) => (d[k] === undefined ? null : d[k]) !== novo[k])) e.data(novo);
    }));
}
