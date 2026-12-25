// SPDX-License-Identifier: AGPL-3.0-or-later
// Contraste do traço (RNF de acessibilidade): a folha de estilo promete 3:1 ou
// mais sobre o fundo. Aqui a conta é feita com os tokens de topologia-viva.css
// e com o estilo que o Cytoscape de fato aplica a cada ligação, nos dois temas.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { estilo } from '../../assets/js/viva/estilo.js';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');
const css = readFileSync(new URL('../../assets/css/topologia-viva.css', import.meta.url), 'utf8');

/** Os tokens --tv-* de um bloco da folha, como o principal.js os entrega ao estilo.js. */
function tokens(seletor) {
    const bloco = css.slice(css.indexOf(seletor + ' {'));
    const cores = { fonte: 'sans-serif' };
    for (const m of bloco.slice(0, bloco.indexOf('}')).matchAll(/--tv-([a-z0-9]+):\s*(#[0-9a-f]{6})/g)) cores[m[1]] = m[2];
    return cores;
}

const SEM_TEXTO = { rotulo: '', corte_a: '', corte_b: '' };   // os textos que toda ligação leva: sem eles o Cytoscape avisa a cada estilo
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
function luminancia(cor) {
    const [r, g, b] = cor.map((v) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contraste(x, y) {
    const [claro, escuro] = [luminancia(x), luminancia(y)].sort((p, q) => q - p);
    return (claro + 0.05) / (escuro + 0.05);
}

// O "Dark blue" do Zabbix 8.0 é o escuro com outros fundos.
for (const [tema, ...seletores] of [['claro', '#tv-raiz'], ['escuro', '#tv-raiz.tv-escuro'],
    ['azul-escuro', '#tv-raiz.tv-escuro', 'html[theme="dark-blue-theme"] #tv-raiz']]) {
    test('traço com 3:1 ou mais sobre o fundo e sobre o bairro, em todo estado, presumida ou não: tema ' + tema, () => {
        const cores = Object.assign({}, ...seletores.map(tokens));
        assert.equal(Object.keys(cores).length, 13);   // os 12 tokens e a fonte
        const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(cores) });
        const sobre = (cor, opacidade, fundo) => cor.map((v, i) => Math.round(opacidade * v + (1 - opacidade) * fundo[i]));
        try {
            cy.add([{ data: { id: 'a' } }, { data: { id: 'b' } }]);
            const bairro = cy.add({ data: { nivel: 'bairro', rotulo: 'POP', l: 400, a: 300 } });
            const fundos = [rgb(cores.fundo), sobre(rgb(cores.sup2), bairro.pstyle('background-opacity').value, rgb(cores.fundo))];
            for (const estado of ['vivo', 'queda', 'sombra', 'cego', 'desconhecido']) {
                for (const presumida of [false, true]) {
                    const e = cy.add({ data: { source: 'a', target: 'b', estado, presumida, epicentro: estado === 'queda', ...SEM_TEXTO } });
                    // A ligação que sai no rascunho (009) fica rala, mas com a mesma cor: o contraste é o do estado.
                    for (const classe of ['', 'tv-sai']) {
                        e.classes(classe);
                        const opacidade = e.pstyle('line-opacity').value;
                        // Cor inteira, como a tela pinta.
                        const c = Math.min(...fundos.map((fundo) => contraste(sobre(e.pstyle('line-color').value, opacidade, fundo), fundo)));
                        assert.ok(c >= 3, [estado, presumida ? 'presumida' : '', classe].join(' ') + ': ' + c.toFixed(2) + ':1');
                    }
                    assert.equal(e.pstyle('line-style').value, 'dashed');
                }
            }
            // 009: a ligação proposta e a que outra pessoa está criando. Traço com 3:1, rótulo com 4,5:1 sobre o fundo que ele leva,
            // e nenhuma das duas atende ao clique: ainda não existem.
            for (const classes of ['tv-entra', 'tv-marca']) {
                const e = cy.add({ classes, data: { source: 'a', target: 'b', rascunho: true, ...SEM_TEXTO, rotulo: 'sfp1' } });
                const c = Math.min(...fundos.map((fundo) => contraste(sobre(e.pstyle('line-color').value, e.pstyle('line-opacity').value, fundo), fundo)));
                assert.ok(c >= 3, classes + ': ' + c.toFixed(2) + ':1');
                assert.ok(contraste(e.pstyle('color').value, e.pstyle('text-background-color').value) >= 4.5, classes + ': rótulo');
                assert.deepEqual([e.pstyle('events').value, e.pstyle('line-style').value], ['no', classes === 'tv-marca' ? 'dotted' : 'dashed']);
            }
            // A ligação que outra pessoa está editando diz quem, sem perder o rótulo que já tinha.
            const marcada = cy.add({ classes: 'tv-marca', data: { source: 'a', target: 'b', estado: 'vivo', ...SEM_TEXTO, rotulo: 'TCP', marca: 'em edição: Bruno' } });
            assert.equal(marcada.pstyle('label').strValue, 'TCP · em edição: Bruno');
        } finally {
            cy.destroy();   // com estilo ligado, o Cytoscape segura o processo
        }
    });
}

// Leiaute não roda no Node; isto só impede a volta do `auto 1fr`, com que um
// nome de host longo no termo "Porta em <nome>" deixava o valor com uma letra
// por linha. A medida de verdade é no navegador (BANCADA.md, feature 003).
test('dossiê: a coluna dos termos tem teto e o termo quebra', () => {
    const regra = (seletor) => css.slice(css.indexOf(seletor + ' {')).split('}')[0];
    assert.match(regra('#tv-raiz .tv-dossie dl'), /grid-template-columns:\s*fit-content\(\d+%\) 1fr/);
    assert.match(regra('#tv-raiz .tv-dossie dt'), /overflow-wrap:\s*anywhere/);
});

// Medido com a rede real em 2026-12-24: 131 itens na faixa ocupavam duas telas e o mapa saía da vista.
test('faixa de incidentes: tem teto de altura e rola por dentro', () => {
    const regra = css.slice(css.indexOf('#tv-raiz .tv-faixa {')).split('}')[0];
    assert.match(regra, /max-height:\s*\d+vh/);
    assert.match(regra, /overflow-y:\s*auto/);
});

// O tema do Zabbix fixa `button { height: 24px }`. Medido na página real: os 243 cartões de mapa ficavam com
// 24 px e o texto de um caía sobre o de baixo. Item da faixa e cartão são botões sem altura própria.
test('item da faixa e cartão de mapa não herdam a altura fixa de botão do tema', () => {
    assert.match(css, /#tv-raiz \.tv-item,\s*#tv-raiz \.tv-grupo \{ height: auto; \}/);
});

test('011: de longe a ficha cresce até um ponto e volta ao tamanho dela; aberto, o host ocupa o lugar reservado menos o do nome; o cego do organograma tem traço próprio', (t) => {
    const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(tokens('#tv-raiz')) });
    t.after(() => cy.destroy());
    const host = cy.add({ data: { id: 'host:1', nivel: 'no', tipo: 'host', visual: 'vivo', rotulo: 'FICTICIO', l: 200, a: 90, lc: 100, ac: 24, titulo: 29, portas: [] } });
    const larga = (longe) => { host.data('longe', longe); return Math.round(host.width()); };
    // `longe` é 0,7 dividido pelo zoom: a 0,35 a ficha dobra, a 0,2 está no máximo, e abaixo disso o nome já não se lê.
    assert.deepEqual([1, 2, 3.5, 3.6, 10].map(larga), [100, 200, 280, 100, 100]);
    host.data('longe', 1);
    assert.equal(host.style('text-events'), 'no');
    cy.add({ data: { id: 'p', parent: 'host:1', nivel: 'porta', estado: 'up', l: 60, a: 16, rotulo: 'e1' } });
    assert.deepEqual([host.outerWidth(), host.outerHeight()].map(Math.round), [201, 62]);   // com o traço de 1 px; 29 ficam para o nome, em cima
    const linha = (estado) => cy.add({ data: { source: 'host:1', target: 'host:1', camada: 'internet', barra: 'leftward', rotulo: 'TCP', corte_a: '', corte_b: '', estado } });
    // Aberto, o nome fica fora da caixa: clicar nele é clicar no host. O selo da ligação também vale por ela.
    assert.deepEqual([host, linha('vivo')].map((e) => e.style('text-events')), ['yes', 'yes']);
    const [vivo, cego, semDado] = ['vivo', 'cego', 'desconhecido'].map(linha).map((e) => e.style('line-style') + ' ' + e.style('line-dash-pattern'));
    assert.ok(vivo !== cego && cego === semDado, [vivo, cego, semDado].join(' | '));
});

test('011: o ícone de corte fica a 16 px da borda da ficha, o epicentro do organograma diz o que é, e o conflito leva o losango', (t) => {
    const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(tokens('#tv-raiz')) });
    t.after(() => cy.destroy());
    const no = (id, x, mais = {}) => cy.add({ data: { id, nivel: 'no', tipo: 'host', visual: 'vivo', rotulo: id, l: 200, a: 60, lc: 100, ac: 24, titulo: 29, portas: [], ...mais }, position: { x, y: 0 } });
    const [a, b] = [no('a', 0), no('b', 900, { visual: 'epicentro' })];
    const liga = (mais) => cy.add({ data: { source: 'a', target: 'b', camada: 'internet', estado: 'queda', rotulo: 'TCP', corte_a: '', corte_b: '✂', ...mais } });
    // Sai para o lado: até a borda da ficha são 50 px, e mais metade do traço grosso de quem parou.
    const icones = (e) => ['source-text-offset', 'target-text-offset'].map((k) => Math.round(e.numericStyle(k)));
    const [torta, leque, reta] = [liga({ rota: [[300, 0], [600, 0]] }), liga({ leque: '40' }), liga({})];
    assert.deepEqual([torta, leque, reta].map(icones), [[66, 68], [66, 68], [16, 16]]);
    // De longe a ficha dobra, e o traço de quem parou também.
    cy.elements().data('longe', 2);
    assert.deepEqual(icones(liga({ rota: [[300, 0], [600, 0]] })), [116, 120]);
    // Aberto, a linha começa na borda da caixa.
    cy.add({ data: { id: 'p', parent: 'a', nivel: 'porta', estado: 'up', l: 60, a: 16, rotulo: 'e1' } });
    assert.equal(icones(liga({ rota: [[300, 0], [600, 0]] }))[0], 16);
    assert.ok(a.isParent() && !b.isParent());
    // No organograma o rótulo repetido some, menos o do epicentro. O traço do cego não é o das virtuais.
    assert.deepEqual([liga({ barra: 'leftward', epicentro: false }), liga({ barra: 'leftward', epicentro: true })].map((e) => e.style('label')), ['', 'TCP']);
    const traco = (mais) => liga(mais).style('line-dash-pattern');
    assert.notEqual(String(traco({ barra: 'leftward', estado: 'cego' })), String(traco({ camada: 'virtual', estado: 'vivo' })));
    assert.deepEqual([liga({ conflito: true }), liga({ conflito: false })].map((e) => e.style('mid-target-arrow-shape')), ['diamond', 'none']);
    // O leque se mede entre os meios das fichas, e não entre as bordas, que mudam de lugar com o zoom.
    assert.equal(leque.style('edge-distances'), 'node-position');
});
