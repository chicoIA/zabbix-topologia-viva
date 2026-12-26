// SPDX-License-Identifier: AGPL-3.0-or-later
// Os textos do desenho (013, D-16 e D-20): as duas letras no rótulo do equipamento, e o lugar do nome da porta e do texto da ligação.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { aplicar, detalhar, mostrar } from '../../assets/js/viva/grafo.js';
import { duasLetras, escrever, linhaPrimeiro, textoApontado, textoDa, textoNo, tocamGiradas } from '../../assets/js/viva/letras.js';
import { resposta, respostaTipos } from './amostra.mjs';
import { comEstilo, desenhista, tracado } from './tracado.mjs';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');

/** Um contexto de tela que anota o que se escreve nele. */
const papel = () => {
    const escrito = [], ctx = { font: '', fillStyle: '', translate() {}, rotate() {}, strokeText() {}, beginPath() {}, moveTo() {}, lineTo() {}, quadraticCurveTo() {}, arcTo() {}, closePath() {}, fill() {}, stroke() {}, fillRect: (...caixa) => escrito.push({ fundo: ctx.fillStyle, caixa }),
        measureText: (t) => ({ width: 6 * t.length, actualBoundingBoxLeft: 3 * t.length, actualBoundingBoxRight: 3 * t.length, actualBoundingBoxAscent: 8, actualBoundingBoxDescent: 2 }) };
    Object.setPrototypeOf(ctx, { fillText: (texto, x, y) => escrito.push({ texto, x, y, letra: ctx.font, tinta: ctx.fillStyle }) });   // no navegador ele é do protótipo
    return { ctx, escrito };
};

test('D-16: o drawText do Cytoscape, que é interno, ainda escreve o rótulo uma linha de cada vez, com a letra e a cor no contexto', (teste) => {
    const cy = comEstilo(teste), d = desenhista(cy), cores = { fonte: 'Arial', fraco: '#55606b', fundo: '#f4f6f8' };
    aplicar(cy, respostaTipos());
    duasLetras(d, cores);
    const escreve = (ele) => {
        const { ctx, escrito } = papel();
        d.recalculateRenderedStyle(ele.union(ele.connectedNodes()), false);
        d.drawText(ctx, ele, null);
        assert.ok(!Object.hasOwn(ctx, 'fillText'), 'o contexto volta a ser o de antes');
        return escrito;
    };
    const tudo = escreve(cy.getElementById('host:206')), linhas = tudo.filter((x) => x.texto);
    assert.deepEqual(linhas.map((x) => x.texto), ['20.6-SWT-SIGMA', '192.0.2.106', 'Switch Huawei']);
    assert.match(linhas[0].letra, /bold 11px Arial$/);
    linhas.slice(1).forEach((x) => assert.deepEqual([x.letra, x.tinta], ['9.5px Arial', cores.fraco]));
    assert.notEqual(linhas[0].tinta, cores.fraco);
    assert.ok(linhas[1].y - linhas[0].y > 10 && linhas[2].y - linhas[1].y > 10 && linhas[0].x === linhas[2].x);
    // Cada linha tem o fundo dela, do tamanho do texto, e não um bloco da largura do nome.
    const fundos = tudo.filter((x) => x.caixa);
    assert.deepEqual([fundos.length, fundos.every((x) => x.fundo === cores.fundo), fundos[1].caixa[2] < fundos[0].caixa[2]], [3, true, true]);
    // O texto da ligação segue como o Cytoscape o escreve.
    const e = cy.edges().filter((x) => x.data('rotulo'))[0];
    assert.deepEqual(escreve(e).filter((x) => x.texto).map((x) => x.texto), [e.data('rotulo')]);
});

test('o clique fora do ícone e do nome é da linha; o Cytoscape, por dentro, ainda devolve o equipamento e a linha', (teste) => {
    const cy = comEstilo(teste), d = desenhista(cy);
    aplicar(cy, respostaTipos());
    // Dois equipamentos lado a lado, com uma linha curta entre os ícones.
    const e = cy.edges().filter((x) => x.data('camada') === 'fisica' && x.connectedNodes().every((n) => n.data('tipo') === 'host'))[0], [um, dois] = [e.source(), e.target()];
    cy.elements().difference(e.union(e.connectedNodes())).remove();
    e.removeData('rota leque em_a em_b').data('calada', true);
    [um, dois].forEach((n, i) => { n.data({ fator: 1, cheio: 1, calado: false }); n.position({ x: 170 * i, y: 0 }); });
    tracado(cy);
    d.getCachedZSortedEles = () => [e[0], um[0], dois[0]];
    const y = um.data('sobe'), beira = um.data('l') / 2 - 4, em = (x, alt = y) => (d.findNearestElements(x, alt, false, false)[0] || { id: () => '' }).id();
    assert.ok(beira > 45, 'a pegada passa do ícone');
    assert.equal(em(beira), um.id(), 'se já vier a linha, o conserto não é mais preciso');
    linhaPrimeiro(d);
    assert.deepEqual([em(beira), em(85), em(170 - dois.data('l') / 2 + 4)], [e.id(), e.id(), e.id()]);
    assert.deepEqual([em(0), em(12, y - 4), em(170), em(8, y + 34), em(beira, y + 34)], [um.id(), um.id(), dois.id(), um.id(), um.id()], 'o ícone, o nome e a pegada sem linha por perto');
    um.data('calado', true);
    assert.equal(em(0), um.id(), 'sem lugar para o nome, o ícone segue dele');
});

/** As caixas do que ficou escrito, na posição que o estilo dá a cada texto: [{ de, x, y, l, a, g }]. */
function textos(cy) {
    const linhas = tracado(cy), d = desenhista(cy), largo = (e, t) => d.calculateLabelDimensions(e, t).width;
    return cy.edges().filter((e) => !e.hasClass('tv-fora')).flatMap((e) => {
        const { pontos } = linhas.get(e.id()), { midX, midY } = e._private.rscratch, r = e.data();
        const em = (s) => {
            for (let i = 1; i < pontos.length; i++) {
                const c = Math.hypot(pontos[i][0] - pontos[i - 1][0], pontos[i][1] - pontos[i - 1][1]);
                if (s <= c || i === pontos.length - 1) return { x: pontos[i - 1][0] + (pontos[i][0] - pontos[i - 1][0]) * s / c, y: pontos[i - 1][1] + (pontos[i][1] - pontos[i - 1][1]) * s / c };
                s -= c;
            }
        };
        const total = pontos.slice(1).reduce((soma, [x, y], i) => soma + Math.hypot(x - pontos[i][0], y - pontos[i][1]), 0);
        return [
            !r.calada && { de: e.id(), meio: true, x: midX + r.mx, y: midY + r.my, l: largo(e, textoDa(e, r.breve)), a: 10, g: 0 },
            r.em_a && { de: e.id(), ...em(r.em_a), l: largo(e, r.nome_a), a: 10, g: r.giro_a },
            r.em_b && { de: e.id(), ...em(total - r.em_b), l: largo(e, r.nome_b), a: 10, g: r.giro_b },
        ].filter(Boolean);
    });
}

test('RF-04, D-20: nome de porta e texto da ligação não tapam equipamento nem um ao outro, só a partir do zoom deles e só para o que está à vista', (teste) => {
    const cy = comEstilo(teste), d = desenhista(cy), t = respostaTipos();
    // Um feixe apertado: muita linha saindo do mesmo lugar, todas com porta nas duas pontas.
    const modelo = t.ligacoes.find((l) => l.camada === 'fisica');
    for (let i = 0; i < 30; i++) t.nos.push({ id: 'host:' + (900 + i), tipo: 'host', nome: 'FICTICIO-' + i, ip: '192.0.2.' + i, estado: 'vivo', portas: [] });
    for (let i = 0; i < 40; i++) t.ligacoes.push({ ...modelo, id: 'lig:e' + String(i).padStart(2, '0'), a: 'host:' + (i < 29 ? 900 : 901 + (i % 7)), b: 'host:' + (i < 29 ? 901 + i : 910 + i % 19), porta_a: 'GigabitEthernet0/0/' + i, porta_b: 'ether' + i, estado: 'vivo', epicentro: false, transporte: i % 3 ? [] : ['tcp'] });
    aplicar(cy, t);
    const tela = (zoom, x = { x1: -1e6, x2: 1e6, y1: -1e6, y2: 1e6 }) => { cy.zoom(zoom); cy.extent = () => x; detalhar(cy); escrever(cy, d); };
    tela(1);
    const postos = textos(cy), fichas = cy.nodes().toArray().flatMap((n) => {   // o ícone, de 63 × 42, no alto, e o texto embaixo
        const { a, rotulo } = n.data(), { x, y } = n.position(), id = n.id();
        return [{ id, x, y: y - a / 2 + 21, l: 63, a: 42, g: 0 }, { id, x, y: y + 22, l: 5 * Math.max(...rotulo.split('\n').map((t) => t.length)), a: a - 46, g: 0 }];
    });
    const portas = postos.filter((p) => !p.meio);
    assert.ok(portas.length > 30 && postos.length - portas.length > 10, `${portas.length} portas e ${postos.length - portas.length} textos`);
    postos.forEach((p, i) => {
        fichas.forEach((f) => assert.ok(!tocamGiradas(p, f), p.de + ' em cima de ' + f.id));
        postos.slice(i + 1).forEach((q) => assert.ok(!tocamGiradas(p, q), p.de + ' em cima do texto de ' + q.de));
    });
    // Nem a porta em cima de outra linha.
    const linhas = tracado(cy);
    portas.forEach((p) => linhas.forEach(({ pontos }, id) => pontos.forEach(([x, y]) => assert.ok(id === p.de || !tocamGiradas(p, { x, y, l: 1, a: 1, g: 0 }), p.de + ' em cima da linha ' + id))));
    // Quem não achou lugar aparece com o ponteiro na linha.
    const caladas = cy.edges().filter((e) => e.data('nome_b') && !e.data('em_b'));
    assert.ok(caladas.length > 0 && caladas.every((e) => textoApontado(e).endsWith('↔ ' + e.data('nome_b'))));
    const uma = cy.edges().filter((e) => e.data('em_a'))[0], quantas = cy.edges().filter((e) => e.data('em_a')).length;
    // De mais longe some primeiro a porta, depois o texto.
    const conta = () => [cy.edges().filter((e) => !e.data('calada')).length > 0, cy.edges().filter((e) => e.data('em_a')).length > 0];
    assert.deepEqual([0.95, 0.7, 0.4].map((z) => { tela(z); return conta(); }), [[true, true], [true, false], [false, false]]);
    // Só para o que está à vista.
    const so = uma.source().position();
    tela(1, { x1: so.x - 60, x2: so.x + 60, y1: so.y - 60, y2: so.y + 60 });
    const agora = cy.edges().filter((e) => e.data('em_a')).length;
    assert.ok(agora > 0 && agora < quantas, agora + ' de ' + quantas);
});

test('RF-04: sem tela, e com o mapa vazio, escrever não faz nada', () => {
    const cy = cytoscape({ headless: true });
    aplicar(cy, resposta());
    mostrar(cy, 'todas');
    detalhar(cy);
    assert.equal(cy.edges('[?em_a]').length, 0);
    cy.destroy();
});

test('RF-10: na linha curta, em que o texto inteiro não cabe, fica o que pede atenção; e o equipamento diz o que há na conversa sobre ele', (teste) => {
    const cy = comEstilo(teste), t = respostaTipos(), nao = 'lig:25e110609be6';
    t.nos = t.nos.filter((n) => ['host:203', 'host:206', 'host:214'].includes(n.id));
    aplicar(cy, t, { 'host:203': [0, 0], 'host:206': [0, 900], 'host:214': [220, 0] });
    cy.getElementById(nao).addClass('tv-define');
    cy.extent = () => ({ x1: -1e6, x2: 1e6, y1: -1e6, y2: 1e6 });
    detalhar(cy);
    escrever(cy, desenhista(cy));
    const e = cy.getElementById(nao);
    assert.deepEqual([e.data('calada'), e.data('breve'), textoDa(e, e.data('breve'))], [false, true, 'rascunho: novo tipo']);
    // No equipamento, toma a última linha, que é a que o leiaute reserva.
    const n = cy.getElementById('host:206').addClass('tv-marca').data('marca', 'em edição: Ana'), generico = cy.getElementById('host:214').addClass('tv-define');
    assert.deepEqual([n, generico].map(textoNo), ['20.6-SWT-SIGMA\n192.0.2.106\nem edição: Ana', 'CAIXA-DIGAMA\n192.0.2.114\nrascunho: novo tipo']);
});
