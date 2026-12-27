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
import { TIPOS } from '../../assets/js/viva/tipos.js';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');
const css = readFileSync(new URL('../../assets/css/topologia-viva.css', import.meta.url), 'utf8');

/** Os tokens --tv-* de um bloco da folha, como o principal.js os entrega ao estilo.js. */
function tokens(seletor) {
    const bloco = css.slice(css.indexOf(seletor + ' {'));
    const cores = { fonte: 'sans-serif', tema: /escuro|dark/.test(seletor) ? 'escuro' : 'claro' };
    for (const m of bloco.slice(0, bloco.indexOf('}')).matchAll(/--tv-([a-z0-9]+):\s*(#[0-9a-f]{6})/g)) cores[m[1]] = m[2];
    return cores;
}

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
        assert.equal(Object.keys(cores).length, 17);   // os 15 tokens, a fonte e o tema
        // 015: as linhas do tráfego, sobre o painel e a janela solta.
        ['entrada', 'saida'].forEach((papel) => assert.ok(contraste(rgb(cores[papel]), rgb(cores.sup)) >= 3, papel));
        // 013, RF-11: fora do mapa a linha está sobre a placa do painel. E o texto do botão principal e o de quem caiu se leem.
        TIPOS.forEach((t) => assert.ok(contraste(rgb(t[cores.tema]), rgb(cores.sup)) >= 3, t.nome));
        [['sobre', 'destaque'], ['vermelho', 'sup'], ['ambar', 'sup'], ['fraco', 'sup'], ['fraco', 'sup2'], ['vermelho', 'sup2']].forEach(([x, y]) => assert.ok(contraste(rgb(cores[x]), rgb(cores[y])) >= 4.5, x + ' sobre ' + y));
        const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(cores) });
        const sobre = (cor, opacidade, fundo) => cor.map((v, i) => Math.round(opacidade * v + (1 - opacidade) * fundo[i]));
        try {
            cy.add([{ data: { id: 'a' } }, { data: { id: 'b' } }]);
            // A moldura de um mapa não tem fundo: atrás da linha está sempre o do mapa. E a borda dela também se vê.
            const bairro = cy.add({ data: { nivel: 'bairro', rotulo: 'POP', l: 400, a: 300 } }), fundo = rgb(cores.fundo);
            assert.equal(bairro.pstyle('background-opacity').value, 0);
            assert.ok(contraste(bairro.pstyle('border-color').value, fundo) >= 3, 'moldura');
            // Com faixa, o que está atrás da linha é a faixa. Na DWDM ela está por cima dos dois.
            const faixaDe = (e, qual) => sobre(e.pstyle(qual + '-color').value, e.pstyle(qual + '-opacity').value, fundo);
            const visto = (e, cor = 'line-color') => contraste(sobre(e.pstyle(cor).value, cor === 'line-color' ? e.pstyle('line-opacity').value : e.pstyle('underlay-opacity').value, fundo), fundo);
            const liga = (tipo, mais = {}, classes = '') => cy.add({ classes, data: { source: 'a', target: 'b', tipo, tecnologia: '', dupla: mais.tecnologia === 'dwdm', camada: 'virtual', estado: 'vivo', rotulo: '', ...mais } });
            // Todo tipo, em todo estado, com filtro e sem. A ligação que sai no rascunho fica como está, com a faixa por baixo.
            for (const tipo of TIPOS.keys()) for (const estado of ['vivo', 'queda', 'sombra', 'cego', 'desconhecido']) for (const presumida of [false, true]) {
                for (const classe of ['', 'tv-escolhida', 'tv-resto']) {
                    const c = visto(liga(tipo, { estado, presumida }, classe));
                    assert.ok(c >= 3, [tipo, estado, presumida ? 'presumida' : '', classe].join(' ') + ': ' + c.toFixed(2) + ':1');
                }
                for (const classe of ['tv-sai', 'tv-marca', 'tv-aberta', 'tv-perto', 'tv-resto tv-aberta', 'tv-resto tv-perto']) {
                    const e = liga(tipo, { estado, presumida }, classe), c = contraste(e.pstyle('line-color').value, faixaDe(e, 'underlay'));
                    assert.ok(e.pstyle('line-opacity').value === 1 && c >= 3, [tipo, estado, classe].join(' ') + ', na faixa: ' + c.toFixed(2) + ':1');
                }
            }
            // DWDM: quem tem a cor são os dois riscos, que são a faixa de baixo, com a linha da cor do fundo no meio. Também realçada.
            for (const estado of ['vivo', 'queda', 'sombra']) for (const classe of ['', 'tv-escolhida', 'tv-marca', 'tv-perto', 'tv-aberta']) {
                const e = liga('fisica', { tecnologia: 'dwdm', estado }, classe);
                const azul = e.pstyle('overlay-color').value, k = e.pstyle('overlay-opacity').value, c = contraste(sobre(azul, k, e.pstyle('underlay-color').value), faixaDe(e, 'overlay'));
                assert.ok(c >= 3 && e.pstyle('underlay-opacity').value === 1, estado + classe + ': ' + c.toFixed(2));
                assert.deepEqual([...e.pstyle('line-color').value], fundo);
                assert.equal(e.pstyle('overlay-opacity').value > 0, ['tv-marca', 'tv-perto', 'tv-aberta'].includes(classe), classe);
            }
            assert.equal(liga('fisica', { tecnologia: 'dwdm' }, 'tv-resto').pstyle('underlay-opacity').value, 0);
            // 009: a ligação proposta e a que outra pessoa está criando. Texto com 4,5:1 sobre o fundo dele, a faixa por baixo, e nenhuma das
            // duas atende ao clique: ainda não existem.
            for (const classe of ['tv-entra', 'tv-marca']) {
                const e = liga('fisica', { rascunho: true, rotulo: 'sfp1' }, classe);
                assert.ok(contraste(e.pstyle('color').value, e.pstyle('text-background-color').value) >= 4.5, classe + ': texto');
                assert.deepEqual([e.pstyle('events').value, e.pstyle('underlay-opacity').value > 0.3], ['no', true]);
            }
            // Sem depender da cor, o texto diz o que há: a que sai, a que muda de tipo, e quem edita, sem perder o que já dizia.
            const marcada = liga('tcp', { rotulo: 'TCP', marca: 'em edição: Bruno' }, 'tv-marca');
            assert.deepEqual([marcada, liga('fisica', {}, 'tv-sai'), liga('vpn', { rotulo: 'GRE' }, 'tv-define')].map((e) => e.pstyle('label').strValue),
                ['TCP · em edição: Bruno', 'rascunho: sai', 'GRE · rascunho: novo tipo']);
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
test('013, RF-07: a lista de interrupções rola por dentro, e o botão da barra tem o tamanho fixo', () => {
    const regra = (seletor) => css.slice(css.indexOf(seletor + ' {')).split('}')[0];
    assert.match(regra('#tv-raiz .tv-balao'), /position:\s*fixed;[\s\S]*overflow:\s*auto/);
    assert.match(regra('#tv-raiz .tv-interrupcoes'), /width:\s*\d+px;\s*height:\s*\d+px;/);
});

// O tema do Zabbix fixa `button { height: 24px }`. Medido na página real: os 243 cartões de mapa ficavam com
// 24 px e o texto de um caía sobre o de baixo. Item da lista, ligação do painel e cartão são botões sem altura própria.
test('os botões com mais de uma linha não herdam a altura fixa de botão do tema', () => {
    ['#tv-raiz .tv-item', '#tv-raiz .tv-grupo { height: auto; }', '#tv-raiz .tv-eq-ligacoes button', '#tv-raiz .tv-tr-lados button'].forEach((x) => (
        assert.match(css.slice(css.indexOf(x.replace(/ \{.*/, '') + (x.includes('{') ? ' { height' : ' {'))).split('}')[0], /height:\s*auto/, x)));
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
    const e = cy.add({ data: { source: 'a', target: 'b', tipo: 'vpn', estado: 'vivo', rotulo: 'GRE', calada: true, nome_a: 'GE9/0/1', nome_b: 'GE9/0/2', em_a: 60, giro_a: 0.5, em_b: null } });
    const escrito = () => ['source-label', 'label', 'target-label'].map((k) => e.style(k));
    assert.deepEqual([escrito(), e.numericStyle('source-text-offset'), e.pstyle('source-text-rotation').pfValue], [['GE9/0/1', '', ''], 60, 0.5]);
    e.addClass('tv-perto tv-apontada');
    assert.deepEqual(escrito(), ['GE9/0/1', 'GRE · GE9/0/1 ↔ GE9/0/2', '']);
    // Se as duas já estão nas pontas, o texto do meio não as repete.
    e.data({ em_b: 70, giro_b: 0 });
    assert.deepEqual(escrito(), ['GE9/0/1', 'GRE', 'GE9/0/2']);
    // Com um filtro, a que não é dele se cala, menos com o ponteiro.
    e.classes('tv-resto');
    assert.deepEqual(escrito(), ['', '', '']);
    // A linha vai de ícone a ícone, e não do meio da pegada.
    assert.deepEqual(['source-endpoint', 'target-endpoint'].map((k) => e.style(k)), ['0px -20px', '0px -20px']);
});

test('RF-10: no organograma o texto repetido some; quem o Zabbix não vê, ou não sabe, tem traço próprio em qualquer tipo; e a presumida é mais fina', (t) => {
    const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(tokens('#tv-raiz')) });
    t.after(() => cy.destroy());
    ['a', 'b'].forEach((id, i) => cy.add({ data: { id, nivel: 'no', tipo: 'host', visual: 'vivo', desenho: 'olt', rotulo: id, l: 150, a: 82, sobe: -20 }, position: { x: 900 * i, y: 0 } }));
    const linha = (mais, classes = '') => cy.add({ classes, data: { source: 'a', target: 'b', camada: 'internet', tipo: 'tcp', tecnologia: '', estado: 'vivo', rotulo: 'TCP', ...mais } });
    assert.equal(linha({}).style('text-events'), 'yes');   // clicar no texto da ligação é clicar nela
    assert.deepEqual([linha({}), linha({ barra: 'leftward' }), linha({ calada: true })].map((e) => e.style('label')), ['TCP', '', '']);
    assert.equal(linha({ barra: 'leftward' }, 'tv-perto').style('label'), 'TCP');
    const desenho = (mais) => { const e = linha(mais); return e.style('line-style') + ' ' + e.style('line-dash-pattern'); }, dos = (mais) => [...TIPOS.keys()].map((tipo) => desenho({ tipo, ...mais }));
    // Os oito traços são outros, e continuam na queda e na sombra, na proporção da largura. O de quem não se vê é um só, e não é o de tipo nenhum.
    assert.equal(new Set(dos({})).size, TIPOS.size);
    const forma = (mais) => dos(mais).map((d) => { const [estilo, ...n] = d.split(' '); return [estilo, ...n.map((x) => (x / n[0]).toFixed(2))].join(' '); });
    assert.deepEqual([forma({ estado: 'queda' }), forma({ estado: 'sombra' })], [forma({}), forma({})]);
    const [cego] = dos({ estado: 'cego' });
    assert.ok(!dos({}).includes(cego) && [...dos({ estado: 'cego' }), ...dos({ estado: 'desconhecido' })].every((d) => d === cego));
    // A presumida é mais fina que a comum do mesmo tipo, também no filtro; a que caiu, não: a queda manda.
    const largura = (mais, classes) => linha(mais, classes).numericStyle('width');
    TIPOS.forEach((_, tipo) => ['', 'tv-escolhida'].forEach((classe) => assert.ok(largura({ tipo, presumida: true }, classe) < 0.7 * largura({ tipo }, classe), tipo + classe)));
    assert.equal(largura({ presumida: true, estado: 'queda' }), largura({ estado: 'queda' }));
    // D-19: o escolhido engrossa, o resto fica fino, contínuo e da mesma cor, e o traço cresce com a linha, também de longe.
    const [comum, escolhida, resto] = ['', 'tv-escolhida', 'tv-resto'].map((classe) => linha({}, classe));
    assert.ok(escolhida.numericStyle('width') > 1.8 * comum.numericStyle('width') && resto.numericStyle('width') < comum.numericStyle('width'));
    assert.deepEqual([resto.style('line-style'), resto.style('label'), resto.style('line-color')], ['solid', '', linha({ tipo: 'vpn' }, 'tv-resto').style('line-color')]);
    const longe = linha({ grosso: 4 }), risco = (e) => e.pstyle('line-dash-pattern').value[0];
    assert.deepEqual([longe.numericStyle('width'), risco(longe), risco(escolhida)], [4 * comum.numericStyle('width'), 4 * risco(comum), 2 * risco(comum)]);
});

test('RF-10: a ligação que caiu e voltou no meio do pulso volta à largura dela, e o conflito tem um losango onde o "≠" não está escrito', (t) => {
    const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo(tokens('#tv-raiz')) });
    t.after(() => cy.destroy());
    ['a', 'b'].forEach((id) => cy.add({ data: { id } }));
    const e = cy.add({ data: { source: 'a', target: 'b', tipo: 'fisica', estado: 'vivo', epicentro: false, rotulo: '', calada: true } }), largura = () => e.numericStyle('width'), sa = largura();
    e.data({ estado: 'queda', epicentro: true }).addClass('tv-pulso');
    e.data({ estado: 'vivo', epicentro: false });   // o relógio do pulso só mexe em quem é epicentro: a classe fica
    assert.deepEqual([largura(), e.hasClass('tv-pulso')], [sa, true]);
    const sinal = () => e.style('mid-target-arrow-shape');
    assert.equal(sinal(), 'none');
    e.data({ conflito: true });
    assert.equal(sinal(), 'diamond');
    e.data({ calada: false });
    assert.equal(sinal(), 'none');
});

// O tema do Zabbix pinta a ajuda dos campos por `-webkit-text-fill-color`, que vence `color`: medido, 2,71:1 no claro.
test('o texto de ajuda de todo campo da página tem a cor dela', () => {
    assert.match(css, /#tv-raiz ::placeholder \{ color: var\(--tv-fraco\); -webkit-text-fill-color: var\(--tv-fraco\); opacity: 1; \}/);
});
