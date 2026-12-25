// SPDX-License-Identifier: AGPL-3.0-or-later
// A busca de lugares (011, RF-06): menos linha por cima de equipamento, menos cruzamento, linha mais curta; ninguém em cima de
// ninguém, e a mesma entrada dá a mesma saída.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { acertar } from '../../assets/js/viva/arranjo.js';

const RUA = 16;
const no = (x, y) => ({ x, y, l: 120, a: 34 });
const so = (nos, ids = nos.map((_, i) => [i]), limite) => () => ids.map((meus) => {
    const xs = meus.map((i) => nos[i].x), ys = meus.map((i) => nos[i].y), x1 = Math.min(...xs), x2 = Math.max(...xs), y1 = Math.min(...ys), y2 = Math.max(...ys);
    return { x: (x1 + x2) / 2, y: (y1 + y2) / 2, l: x2 - x1 + 120 + RUA, a: y2 - y1 + 34 + RUA, nos: meus, limite };
});
const lado = (p, q, r) => Math.sign((q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x));
const cruzamentos = (nos, linhas) => linhas.reduce((soma, [a, b], i) => soma + linhas.slice(i + 1).filter(([c, d]) => ![c, d].includes(a) && ![c, d].includes(b)
    && lado(nos[a], nos[b], nos[c]) !== lado(nos[a], nos[b], nos[d]) && lado(nos[c], nos[d], nos[a]) !== lado(nos[c], nos[d], nos[b])).length, 0);
const passagens = (nos, linhas) => linhas.reduce((soma, [a, b]) => soma + nos.filter((n, i) => i !== a && i !== b && Array.from({ length: 200 }, (_, k) => k / 199)
    .some((t) => Math.abs(nos[a].x + (nos[b].x - nos[a].x) * t - n.x) < n.l / 2 && Math.abs(nos[a].y + (nos[b].y - nos[a].y) * t - n.y) < n.a / 2)).length, 0);
const comprimento = (nos, linhas) => linhas.reduce((soma, [a, b]) => soma + Math.hypot(nos[a].x - nos[b].x, nos[a].y - nos[b].y), 0);
const emCima = (nos) => nos.reduce((soma, p, i) => soma + nos.slice(i + 1).filter((q) => Math.abs(p.x - q.x) < 120 && Math.abs(p.y - q.y) < 34).length, 0);
const conta = () => ({ conta: 1e7 });

test('RF-06: duas linhas em xis se descruzam, e o equipamento no meio de uma linha sai de baixo dela', () => {
    const xis = [no(0, 0), no(600, 400), no(600, 0), no(0, 400)], linhas = [[0, 1], [2, 3]];
    assert.equal(cruzamentos(xis, linhas), 1);
    acertar(xis, linhas, [so(xis)], conta());
    assert.deepEqual([cruzamentos(xis, linhas), emCima(xis)], [0, 0]);

    // O 2 está na reta entre o 0 e o 1, que têm outros a que se ligam; ele pende do 3, longe.
    const fila = [no(0, 0), no(800, 0), no(400, 0), no(400, 300)], cabos = [[0, 1], [2, 3]];
    assert.equal(passagens(fila, cabos), 1);
    acertar(fila, cabos, [so(fila)], conta());
    assert.deepEqual([passagens(fila, cabos), emCima(fila)], [0, 0]);
});

test('RF-06: em uma malha, menos cruzamento, menos passagem e linha mais curta, ninguém em cima de ninguém, e uma saída só', () => {
    const montar = () => {
        const nos = Array.from({ length: 40 }, (_, i) => no((i * 7 % 8) * 260, Math.floor(i / 8) * 160)), linhas = [];
        for (let i = 1; i < 40; i++) linhas.push([Math.floor((i - 1) / 3), i]);   // uma árvore, com os nós fora de ordem
        for (let i = 0; i < 40; i += 9) linhas.push([i, (i + 17) % 40].sort((x, y) => x - y));
        return { nos, linhas };
    };
    const antes = montar(), depois = montar(), igual = montar();
    [depois, igual].forEach(({ nos, linhas }) => acertar(nos, linhas, [so(nos), so(nos)], conta()));
    const [c0, c1] = [antes, depois].map(({ nos, linhas }) => [cruzamentos(nos, linhas), passagens(nos, linhas), comprimento(nos, linhas)]);
    assert.ok(c1[0] < c0[0] / 4 && c1[1] < c0[1] / 4 && c1[2] < c0[2], `${c0} → ${c1}`);
    assert.equal(emCima(depois.nos), 0);
    assert.deepEqual(depois.nos, igual.nos);
    // Sem conta para gastar, ninguém sai do lugar: o desenho continua o que era.
    const parado = montar();
    acertar(parado.nos, parado.linhas, [so(parado.nos)], { conta: 0 });
    assert.deepEqual(parado.nos, antes.nos);
});

test('RF-06: a peça anda inteira, e quem tem limite não sai dele', () => {
    // Dois grupos de três, ligados por uma linha que atravessa um terceiro: um deles muda de lugar sem se desmanchar.
    const nos = [no(0, 0), no(0, 60), no(0, 120), no(500, 0), no(500, 60), no(500, 120), no(1000, 0), no(1000, 60), no(1000, 120)];
    const linhas = [[0, 1], [1, 2], [1, 7], [3, 4], [4, 5], [6, 7], [7, 8]], forma = () => [0, 3, 6].map((i) => [nos[i + 1].x - nos[i].x, nos[i + 1].y - nos[i].y, nos[i + 2].y - nos[i].y]);
    const deAntes = forma();
    assert.equal(passagens(nos, linhas), 1);
    acertar(nos, linhas, [so(nos, [[0, 1, 2], [3, 4, 5], [6, 7, 8]])], conta());
    assert.deepEqual([passagens(nos, linhas), emCima(nos), forma()], [0, 0, deAntes]);

    // O 1 queria ir para junto do 0, que está longe. Com limite, vai até a borda dele.
    const preso = [no(0, 0), no(2000, 0)], limite = { x: 2000, y: 0, l: 700, a: 400 };
    acertar(preso, [[0, 1]], [so(preso, [[1]], limite)], conta());
    assert.ok(preso[1].x < 2000 && preso[1].x - 60 - RUA / 2 >= 2000 - 350 - 1 && Math.abs(preso[1].y) + 17 + RUA / 2 <= 201, JSON.stringify(preso[1]));
    acertar(preso, [[0, 1]], [so(preso)], conta());
    assert.ok(Math.hypot(preso[1].x - preso[0].x, preso[1].y - preso[0].y) < 400 && emCima(preso) === 0, JSON.stringify(preso));
});
