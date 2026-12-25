// SPDX-License-Identifier: AGPL-3.0-or-later
// Procura um lugar melhor para cada peça de um desenho já arrumado (011, RF-06): menos linha por cima de equipamento, menos linha
// cruzando linha, e linha mais curta, nessa ordem. Uma peça é um nó, um nó com as folhas dele, ou um bairro inteiro.
//
// Cada peça que não está bem experimenta os lugares livres em volta do meio dos vizinhos dela, de até três deles e de si mesma, do
// que deixa as linhas mais curtas para o que as deixa mais longas, e fica no melhor. A conta só olha quem está perto: um índice em
// células guarda as fichas e as linhas de cada pedaço do plano. Nada de sorteio nem de relógio: a mesma rede dá o mesmo desenho.
const PASSA = 2000, CRUZA = 600;   // quanto custa, em pixels de linha, passar por cima de um equipamento e cruzar outra linha
const VOLTAS = 2, ANEIS = 6, VIZINHOS = 3, TENTATIVAS = 80;
const CELULA_X = 512, CELULA_Y = 256, MARGEM = 3;

/** O trecho toca a caixa de centro (cx, cy) e meios lados (l, a)? */
function toca(x1, y1, x2, y2, cx, cy, l, a) {
    const ux = x2 - x1, uy = y2 - y1, ex = Math.abs(ux) / 2, ey = Math.abs(uy) / 2, mx = (x1 + x2) / 2 - cx, my = (y1 + y2) / 2 - cy;
    return Math.abs(my) < a + ey && Math.abs(mx) < l + ex && Math.abs(mx * uy - my * ux) < 2 * (l * ey + a * ex);
}

/** O trecho a→b cruza o trecho c→d? */
function cruza(ax, ay, bx, by, cx, cy, dx, dy) {
    const ux = bx - ax, uy = by - ay, vx = dx - cx, vy = dy - cy;
    return (ux * (cy - ay) - uy * (cx - ax)) * (ux * (dy - ay) - uy * (dx - ax)) < 0 && (vx * (ay - cy) - vy * (ax - cx)) * (vx * (by - cy) - vy * (bx - cx)) < 0;
}

/**
 * `nos`: [{ x, y, l, a }], as fichas. `linhas`: [[i, j]], uma por par. `rodadas`: funções que dão as peças de cada rodada, uma depois
 * da outra; a peça é { x, y, l, a, nos: [i…] }, a caixa dela com a folga e os nós que andam juntos, e `limite`, a caixa de onde ela
 * não sai, se houver. Muda `x` e `y` dos nós e das peças. `saldo.conta`
 * é o teto do que se confere, dividido entre as chamadas de um mesmo desenho.
 */
export function acertar(nos, linhas, rodadas, saldo) {
    const X = nos.map((n) => n.x), Y = nos.map((n) => n.y), L = nos.map((n) => n.l / 2 + MARGEM), A = nos.map((n) => n.a / 2 + MARGEM);
    const de = nos.map(() => []), fichas = new Map(), tracos = new Map(), vistoN = nos.map(() => 0), vistoL = linhas.map(() => 0);
    let vez = 0;
    linhas.forEach(([p, q], k) => { de[p].push(k); de[q].push(k); });

    const celulasDaFicha = (n, dx, dy, faz) => {
        const x = X[n] + dx, y = Y[n] + dy, c2 = Math.floor((x + L[n]) / CELULA_X), k2 = Math.floor((y + A[n]) / CELULA_Y);
        for (let k = Math.floor((y - A[n]) / CELULA_Y); k <= k2; k++) for (let c = Math.floor((x - L[n]) / CELULA_X); c <= c2; c++) faz(c * 65536 + k);
    };
    const celulasDoTrecho = (x1, y1, x2, y2, faz) => {
        if (y1 > y2) return celulasDoTrecho(x2, y2, x1, y1, faz);
        const k2 = Math.floor(y2 / CELULA_Y), m = y2 > y1 ? (x2 - x1) / (y2 - y1) : 0;
        for (let k = Math.floor(y1 / CELULA_Y); k <= k2; k++) {
            const xa = k * CELULA_Y <= y1 ? x1 : x1 + (k * CELULA_Y - y1) * m, xb = (k + 1) * CELULA_Y >= y2 ? x2 : x1 + ((k + 1) * CELULA_Y - y1) * m;
            const c2 = Math.floor(Math.max(xa, xb) / CELULA_X);
            for (let c = Math.floor(Math.min(xa, xb) / CELULA_X); c <= c2; c++) faz(c * 65536 + k);
        }
    };
    const por = (mapa, id) => (c) => { const l = mapa.get(c); if (l) l.push(id); else mapa.set(c, [id]); };
    const tirar = (mapa, id) => (c) => { const l = mapa.get(c); l.splice(l.indexOf(id), 1); };
    const indexar = (g, como) => {
        g.nos.forEach((n) => celulasDaFicha(n, 0, 0, como(fichas, n)));
        g.linhas.forEach((k) => celulasDoTrecho(X[linhas[k][0]], Y[linhas[k][0]], X[linhas[k][1]], Y[linhas[k][1]], como(tracos, k)));
    };
    indexar({ nos: nos.map((_, i) => i), linhas: linhas.map((_, k) => k) }, por);

    /** Quanto medem as linhas da peça com ela em outro lugar. A que quase some entre duas fichas encostadas custa mais do que mede. */
    const comprimento = (g, dx, dy) => {
        let s = 0;
        for (let i = 0; i < g.saem.length; i++) {
            const p = g.saem[i][0], q = g.saem[i][1], ux = X[p] + dx - X[q], uy = Y[p] + dy - Y[q];
            const vao = Math.max(Math.abs(ux) - L[p] - L[q], Math.abs(uy) - A[p] - A[q]);
            s += Math.sqrt(ux * ux + uy * uy) + (vao < 40 ? (40 - vao) * 10 : 0);
        }
        return s;
    };
    /** O custo do que muda quando só a peça anda (dx, dy), com ela fora do índice. `s` já traz o comprimento. Para ao passar do teto. */
    const custo = (g, dx, dy, teto, s) => {
        const linha = (x1, y1, x2, y2, q) => {   // uma linha da peça contra o resto; q é a ponta de fora, se houver
            vez++;
            celulasDoTrecho(x1, y1, x2, y2, (c) => {
                if (s >= teto) return;
                const f = q < 0 ? null : fichas.get(c), t = tracos.get(c);
                saldo.conta -= 8 + (f ? f.length : 0) + (t ? t.length : 0);
                if (f) f.forEach((n) => { if (vistoN[n] !== vez) { vistoN[n] = vez; if (n !== q && toca(x1, y1, x2, y2, X[n], Y[n], L[n], A[n])) s += PASSA; } });
                if (t) t.forEach((k) => {
                    if (vistoL[k] === vez) return;
                    vistoL[k] = vez;
                    const [a, b] = linhas[k];
                    if (a !== q && b !== q && cruza(x1, y1, x2, y2, X[a], Y[a], X[b], Y[b])) s += CRUZA;
                });
            });
        };
        for (let i = 0; i < g.saem.length && s < teto; i++) {
            const [p, q] = g.saem[i], x1 = X[p] + dx, y1 = Y[p] + dy, x2 = X[q], y2 = Y[q];
            linha(x1, y1, x2, y2, q);
            if (g.nos.length === 1) continue;
            g.nos.forEach((n) => { if (n !== p && toca(x1, y1, x2, y2, X[n] + dx, Y[n] + dy, L[n], A[n])) s += PASSA; });
            g.dentro.forEach((k) => { const [a, b] = linhas[k]; if (a !== p && b !== p && cruza(x1, y1, x2, y2, X[a] + dx, Y[a] + dy, X[b] + dx, Y[b] + dy)) s += CRUZA; });
            for (let j = 0; j < i; j++) { const [a, b] = g.saem[j]; if (a !== p && b !== q && cruza(x1, y1, x2, y2, X[a] + dx, Y[a] + dy, X[b], Y[b])) s += CRUZA; }
        }
        for (let i = 0; i < g.nos.length && s < teto; i++) {
            const n = g.nos[i], x = X[n] + dx, y = Y[n] + dy;
            vez++;
            celulasDaFicha(n, dx, dy, (c) => {
                const t = tracos.get(c);
                saldo.conta -= 8 + (t ? t.length : 0);
                if (t) t.forEach((k) => { if (vistoL[k] !== vez) { vistoL[k] = vez; const [a, b] = linhas[k]; if (toca(X[a], Y[a], X[b], Y[b], x, y, L[n], A[n])) s += PASSA; } });
            });
        }
        for (let i = 0; i < g.dentro.length && s < teto; i++) { const [a, b] = linhas[g.dentro[i]]; linha(X[a] + dx, Y[a] + dy, X[b] + dx, Y[b] + dy, -1); }
        return s;
    };
    /** Os lugares em volta de uma caixa, encostados nela e em anéis cada vez mais longe. */
    const emVolta = (bx, by, bl, ba, { l, a }, faz) => {
        for (let k = 0; k <= ANEIS; k++) {
            const hx = (bl + l) / 2 + k * l / 2, hy = (ba + a) / 2 + k * a, nx = Math.ceil(2 * hx / l), ny = Math.ceil(hy / a);
            for (let i = -nx; i <= nx; i++) { const x = bx + hx * i / (nx || 1); faz(x, by - hy); faz(x, by + hy); }
            for (let i = 1 - ny; i < ny; i++) { const y = by + hy * i / ny; faz(bx - hx, y); faz(bx + hx, y); }
        }
    };

    rodadas.forEach((fazPecas) => {
        const pecas = fazPecas(), dona = new Map(pecas.flatMap((g) => g.nos.map((n) => [n, g])));
        pecas.forEach((g) => {
            const minha = new Set(g.nos);
            g.linhas = [...new Set(g.nos.flatMap((n) => de[n]))];
            g.dentro = g.linhas.filter((k) => linhas[k].every((n) => minha.has(n)));
            g.saem = g.linhas.map((k) => linhas[k]).filter(([p, q]) => minha.has(p) !== minha.has(q)).map(([p, q]) => (minha.has(p) ? [p, q] : [q, p]));
        });
        const cabe = ({ l, a, limite: o }, x, y) => !o || (Math.abs(x - o.x) <= (o.l - l) / 2 + 0.01 && Math.abs(y - o.y) <= (o.a - a) / 2 + 0.01);
        const livre = (g, x, y) => {
            for (let i = 0; i < pecas.length; i++) {
                const o = pecas[i];
                if (o !== g && Math.abs(o.y - y) < (g.a + o.a) / 2 && Math.abs(o.x - x) < (g.l + o.l) / 2) return false;
            }
            return true;
        };
        for (let volta = 0, mexeu = true; mexeu && volta < VOLTAS; volta++) {
            mexeu = false;
            pecas.forEach((g) => {
                if (!g.saem.length || saldo.conta <= 0) return;
                indexar(g, tirar);
                const mede = comprimento(g, 0, 0), lugares = [];
                let melhor = custo(g, 0, 0, Infinity, mede), dx = 0, dy = 0;
                if (melhor !== g.era) {   // nada mudou para ela desde a última volta: nem procura
                    const faz = (x, y) => {
                        const c = cabe(g, x, y) ? comprimento(g, x - g.x, y - g.y) : Infinity;
                        if (c < melhor - 1) lugares.push([c, x, y]);
                    };
                    const meio = (eixo) => g.saem.reduce((s, [p, q]) => s + eixo[q] - eixo[p], 0) / g.saem.length;
                    emVolta(g.x, g.y, -g.l, -g.a, g, faz);
                    if (g.saem.length > 1) emVolta(g.x + meio(X), g.y + meio(Y), -g.l, -g.a, g, faz);
                    [...new Set(g.saem.map(([, q]) => dona.get(q)))].filter(Boolean).slice(0, VIZINHOS).forEach((v) => emVolta(v.x, v.y, v.l, v.a, g, faz));
                    lugares.sort((p, q) => p[0] - q[0] || p[1] - q[1] || p[2] - q[2]);
                    for (let i = 0, tentou = 0; i < lugares.length && lugares[i][0] < melhor - 1; i += tentou > TENTATIVAS ? 5 : 1) {
                        const [c, x, y] = lugares[i];
                        if (!livre(g, x, y)) continue;
                        tentou++;
                        const k = custo(g, x - g.x, y - g.y, melhor - 1, c);
                        if (k < melhor - 1) { melhor = k; dx = x - g.x; dy = y - g.y; }
                    }
                    g.era = melhor;
                }
                if (dx || dy) {
                    g.x += dx;
                    g.y += dy;
                    g.nos.forEach((n) => { nos[n].x = X[n] += dx; nos[n].y = Y[n] += dy; });
                    mexeu = true;
                }
                indexar(g, por);
            });
        }
    });
}
