// SPDX-License-Identifier: AGPL-3.0-or-later
// A página inteira (principal.js) rodando no Node: um DOM de mentira, só com o
// que ela usa, o Cytoscape do módulo sem tela e o `fetch` trocado pela amostra.
// Serve para o que só existe na costura: o ciclo de pedidos e o dossiê.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { resposta } from './amostra.mjs';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');

class Elemento {
    constructor(tag) {
        Object.assign(this, { tag, filhos: [], texto: '', className: '', hidden: false, style: {}, dataset: {} });
        const classes = new Set();
        this.classList = { toggle: (nome, liga) => (liga ? classes.add(nome) : classes.delete(nome)), contains: (nome) => classes.has(nome) };
    }
    get textContent() { return this.texto + this.filhos.map((f) => f.textContent).join(''); }
    set textContent(valor) { this.texto = String(valor); this.filhos = []; }
    appendChild(filho) { this.filhos.push(filho); return filho; }
    getBoundingClientRect() { return { top: 0 }; }
    contains() { return false; }
    setAttribute() {}
    addEventListener() {}
}

let vez = 0;

/** Abre a página. `mapas` é a lista que `recurso=mapas` devolve; pode ser mudada entre os ciclos. */
async function abrir(mapas) {
    const pagina = { criados: [], pedidos: [], cy: null };
    pagina.um = (classe) => pagina.criados.find((e) => e.className.split(' ').includes(classe));
    const fixos = { 'tv-raiz': new Elemento('div'), 'tv-config': new Elemento('script') };
    fixos['tv-config'].textContent = JSON.stringify({
        urls: { dados: 'zabbix.php?action=topologia.viva.dados' }, super: false,
        mapa: 'todos', host: '', saltos: 1, intervalo_s: 30, velho_s: 180 });

    globalThis.document = {
        readyState: 'complete', activeElement: null,
        getElementById: (id) => fixos[id] || null,
        createElement: (tag) => {
            const e = new Elemento(tag);
            pagina.criados.push(e);
            return e;
        },
    };
    globalThis.window = {
        innerHeight: 800, AbortController, location: { href: 'http://localhost/zabbix.php' },
        history: { replaceState() {} }, addEventListener() {},
        matchMedia: () => ({ matches: true }),   // sem o pulso: nenhum setInterval
        getComputedStyle: () => ({ fontFamily: 'sans-serif', getPropertyValue: () => '#000000' }),
        cytoscape: (opcoes) => (pagina.cy = cytoscape({ ...opcoes, container: undefined, headless: true })),
    };
    Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: () => null, setItem() {} } });
    globalThis.fetch = async (url) => {
        const recurso = new URL(url, 'http://localhost/').searchParams.get('recurso');
        pagina.pedidos.push(recurso);
        return { headers: { get: () => null }, json: async () => (recurso === 'mapas' ? { mapas } : resposta()) };
    };
    // A página começa ao ser importada; cada teste precisa de uma só dele.
    await import('../../assets/js/viva/principal.js?pagina=' + (++vez));
    return pagina;
}

// Deixa as respostas pendentes chegarem (o setImmediate não está entre os relógios trocados).
const assentar = () => new Promise((feito) => setImmediate(feito));

test('RF-06, RF-07: a lista de mapas é pedida a cada ciclo e o seletor acompanha o estado', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const mapas = [{ id: '5', nome: 'POP-TETA', hosts: ['104', '111', '112'], estado: 'queda' }];
    const pagina = await abrir(mapas);
    const opcoes = () => pagina.criados.find((e) => e.tag === 'select').filhos.map((o) => o.textContent);
    await assentar();
    assert.deepEqual(pagina.pedidos.sort(), ['mapas', 'topologia']);
    assert.deepEqual(opcoes(), ['Todos', 'POP-TETA (3) · queda']);

    mapas[0].estado = 'vivo';   // TETA e KAPA voltaram
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual(pagina.pedidos.sort(), ['mapas', 'mapas', 'topologia', 'topologia']);
    assert.deepEqual(opcoes(), ['Todos', 'POP-TETA (3)']);
});

test('RF-08: o dossiê fala a língua do operador e o mapa cede a largura dele', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([]);
    await assentar();
    const dossie = pagina.um('tv-dossie'), corpo = pagina.um('tv-corpo');
    assert.equal(dossie.hidden, true);

    pagina.cy.getElementById('lig:0f26af6fa189').emit('tap');   // DELTA–TETA, pelo mapa do Zabbix
    assert.equal(dossie.hidden, false);
    assert.ok(corpo.classList.contains('tv-com-dossie'));
    assert.match(dossie.textContent, /Confiança55 de 100 · provável/);

    pagina.cy.getElementById('lig:5feb5922f087').emit('tap');   // SITE-INSTITUCIONAL–proxy-um
    assert.match(dossie.textContent, /Camadainternet · TCP/);
    assert.match(dossie.textContent, /gerência · vista de SITE-INSTITUCIONAL/);

    pagina.cy.emit('tap');   // clique no fundo fecha
    assert.equal(dossie.hidden, true);
    assert.ok(!corpo.classList.contains('tv-com-dossie'));
});
