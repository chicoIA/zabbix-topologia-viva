// SPDX-License-Identifier: AGPL-3.0-or-later
// Contraste do traço (RNF de acessibilidade): a folha de estilo promete 3:1 ou
// mais sobre o fundo. Aqui a conta é feita com os tokens de topologia-viva.css
// e com o estilo que o Cytoscape de fato aplica a cada ligação, nos dois temas.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { estilo } from '../../assets/js/viva/estilo.js';
import { DESENHOS } from '../../assets/js/viva/icones.js';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');
const css = readFileSync(new URL('../../assets/css/topologia-viva.css', import.meta.url), 'utf8');

/** Os tokens --tv-* de um bloco da folha, como o principal.js os entrega ao estilo.js. */
function tokens(seletor) {
    const bloco = css.slice(css.indexOf(seletor + ' {'));
    const cores = { fonte: 'sans-serif', tema: /escuro|dark/.test(seletor) ? 'escuro' : 'claro' };
    for (const m of bloco.slice(0, bloco.indexOf('}')).matchAll(/--tv-([a-z0-9]+):\s*(#[0-9a-f]{6})/g)) cores[m[1]] = m[2];
    return cores;
}

const SEM_TEXTO = { rotulo: '' };   // o texto que toda ligação leva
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
    test('traço com 3:1 ou mais sobre o fundo, em todo estado, presumida ou não: tema ' + tema, () => {
        const cores = Object.assign({}, ...seletores.map(tokens));
        assert.equal(Object.keys(cores).length, 15);   // os 13 tokens, a fonte e o tema
        const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(cores) });
        const sobre = (cor, opacidade, fundo) => cor.map((v, i) => Math.round(opacidade * v + (1 - opacidade) * fundo[i]));
        try {
            cy.add([{ data: { id: 'a' } }, { data: { id: 'b' } }]);
            // A moldura de um mapa não tem fundo: atrás da linha está sempre o do mapa. E a borda dela também se vê.
            const bairro = cy.add({ data: { nivel: 'bairro', rotulo: 'POP', l: 400, a: 300 } }), fundos = [rgb(cores.fundo)];
            assert.equal(bairro.pstyle('background-opacity').value, 0);
            assert.ok(contraste(bairro.pstyle('border-color').value, fundos[0]) >= 3, 'moldura');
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
    assert.match(css, /#tv-raiz \.tv-dossie dl,\s*#tv-raiz \.tv-equipamento dl \{/);   // o do painel do equipamento é o mesmo
    assert.match(regra('#tv-raiz .tv-equipamento dl'), /grid-template-columns:\s*fit-content\(\d+%\) 1fr/);
    assert.match(regra('#tv-raiz .tv-equipamento dt'), /overflow-wrap:\s*anywhere/);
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

test('RF-01, RF-10: o ícone é o do tipo, o estado se vê na cor, no selo e no texto, e quem parou tem um halo que cresce de longe', (t) => {
    const cores = tokens('#tv-raiz'), cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(cores) });
    t.after(() => cy.destroy());
    const no = (mais) => cy.add({ data: { nivel: 'no', tipo: 'host', visual: 'vivo', desenho: 'switch', rotulo: 'FICTICIO\n192.0.2.1\nSwitch', l: 150, a: 82, sobe: -20, largo: 60, ...mais } });
    const imagens = (n) => n.pstyle('background-image').value.map(decodeURIComponent), todos = [...DESENHOS].map((desenho) => imagens(no({ desenho }))[0]);
    assert.equal(new Set(todos).size, DESENHOS.size);
    // Cada estado muda o desenho do mesmo equipamento, também sem a cor: o selo é outro.
    const estados = ['problema', 'epicentro', 'sombra', 'cego', 'desconhecido'].map((visual) => imagens(no({ visual })).pop().replace(/#[0-9a-f]{3,6}/g, ''));
    assert.equal(new Set([...estados, todos[0].replace(/#[0-9a-f]{3,6}/g, '')]).size, 6);
    // Vermelho é só de quem parou.
    ['vivo', 'problema', 'sombra', 'cego', 'desconhecido'].forEach((visual) => assert.ok(!imagens(no({ visual })).join().includes(cores.vermelho), visual));
    const caido = no({ visual: 'epicentro' }), halo = () => caido.pstyle('background-width').pfValue[0];
    assert.ok(imagens(caido).every((i) => i.includes(cores.vermelho)));
    const perto = halo();
    caido.data('longe', 12);
    assert.ok(halo() > 2 * perto, halo() + ' e ' + perto);
    // De longe só o nome. Quem não tem lugar para ele se cala, e o diz sob o ponteiro.
    const longe = no({ fator: 2 }), calado = no({ fator: 2, calado: true });
    assert.deepEqual([longe, calado].map((n) => n.style('label')), ['FICTICIO', '']);
    assert.equal(calado.addClass('tv-perto').style('label'), 'FICTICIO');
});

test('RF-04: o nome da porta aparece na ponta dele; o que não achou lugar, só com o ponteiro', (t) => {
    const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(tokens('#tv-raiz')) });
    t.after(() => cy.destroy());
    ['a', 'b'].forEach((id, i) => cy.add({ data: { id, nivel: 'no', tipo: 'host', visual: 'vivo', desenho: 'olt', rotulo: id, l: 150, a: 82, sobe: -20 }, position: { x: 900 * i, y: 0 } }));
    const e = cy.add({ data: { source: 'a', target: 'b', estado: 'vivo', rotulo: '', nome_a: 'GE0/0/1', nome_b: 'GE0/0/2', em_a: 60, giro_a: 0, em_b: 70, giro_b: 0.5, cala_b: true } });
    const nomes = () => ['source-label', 'target-label'].map((k) => e.style(k));
    assert.deepEqual([nomes(), e.numericStyle('source-text-offset')], [['GE0/0/1', ''], 60]);
    assert.deepEqual([e.addClass('tv-perto') && nomes(), e.numericStyle('target-text-offset')], [['GE0/0/1', 'GE0/0/2'], 70]);
    // A linha vai de ícone a ícone, e não do meio da pegada.
    assert.deepEqual(['source-endpoint', 'target-endpoint'].map((k) => e.style(k)), ['0px -20px', '0px -20px']);
});

test('011: no organograma o texto repetido some, e quem o Zabbix não vê, ou não sabe, tem traço próprio; o conflito leva o losango', (t) => {
    const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(tokens('#tv-raiz')) });
    t.after(() => cy.destroy());
    ['a', 'b'].forEach((id, i) => cy.add({ data: { id, nivel: 'no', tipo: 'host', visual: 'vivo', desenho: 'olt', rotulo: id, l: 150, a: 82, sobe: -20 }, position: { x: 900 * i, y: 0 } }));
    const linha = (mais) => cy.add({ data: { source: 'a', target: 'b', camada: 'internet', estado: 'vivo', rotulo: 'TCP', ...mais } });
    assert.equal(linha({}).style('text-events'), 'yes');   // clicar no texto da ligação é clicar nela
    const [vivo, cego, semDado] = ['vivo', 'cego', 'desconhecido'].map((estado) => linha({ estado, barra: 'leftward' })).map((e) => e.style('line-style') + ' ' + e.style('line-dash-pattern'));
    assert.ok(vivo !== cego && cego === semDado, [vivo, cego, semDado].join(' | '));
    const traco = (mais) => String(linha(mais).style('line-dash-pattern'));
    assert.notEqual(traco({ barra: 'leftward', estado: 'cego' }), traco({ camada: 'virtual' }));
    assert.deepEqual([linha({}), linha({ barra: 'leftward' }), linha({ calada: true })].map((e) => e.style('label')), ['TCP', '', '']);
    assert.deepEqual([linha({ conflito: true }), linha({})].map((e) => e.style('mid-target-arrow-shape')), ['diamond', 'none']);
    // De longe a linha engrossa, e o traço cresce com ela.
    const longe = linha({ camada: 'virtual', grosso: 4 }), perto = linha({ camada: 'virtual' });
    assert.ok(longe.numericStyle('width') === 4 * perto.numericStyle('width') && longe.pstyle('line-dash-pattern').value[0] === 4 * perto.pstyle('line-dash-pattern').value[0]);
});
