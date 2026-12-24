// SPDX-License-Identifier: AGPL-3.0-or-later
// A página inteira (principal.js) rodando no Node: um DOM de mentira, só com o
// que ela usa, o Cytoscape do módulo sem tela e o `fetch` trocado pela amostra.
// Serve para o que só existe na costura: o ciclo de pedidos, a URL da visão, a
// falha do agente, a visão agrupada, o dossiê e os eventos trocados com a mesa
// (006, catalogo.md, seção 7).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { resposta } from './amostra.mjs';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');

class Elemento {
    constructor(tag) {
        Object.assign(this, { tag, filhos: [], texto: '', className: '', hidden: false, style: {}, dataset: {}, ouvintes: {} });
        const classes = new Set();
        this.classList = { toggle: (nome, liga) => (liga ? classes.add(nome) : classes.delete(nome)), contains: (nome) => classes.has(nome) };
    }
    get textContent() { return this.texto + this.filhos.map((f) => f.textContent).join(''); }
    set textContent(valor) { this.texto = String(valor); this.filhos = []; }
    appendChild(filho) { this.filhos.push(filho); return filho; }
    getBoundingClientRect() { return { top: 0 }; }
    closest() { return null; }
    contains() { return false; }
    setAttribute() {}
    setCustomValidity() {}
    reportValidity() {}
    addEventListener(nome, ouvinte) { (this.ouvintes[nome] = this.ouvintes[nome] || []).push(ouvinte); }
    /** O que o navegador faria: `input` ou `change` depois de escolher ou digitar, `click` no botão. */
    emitir(nome, dados) { (this.ouvintes[nome] || []).forEach((ouvinte) => ouvinte({ target: this, ...dados })); }
    focus() { document.activeElement = this; this.emitir('focus'); }
    blur() { document.activeElement = null; this.emitir('blur'); }
    digitar(texto) { this.value = texto; this.emitir('input'); }
}

let vez = 0;

/**
 * Abre a página. `mapas` é a lista que `recurso=mapas` devolve; pode ser mudada
 * entre os ciclos, como `pagina.responder`, que dá a resposta dos outros
 * recursos (se lançar, a rede caiu). `cfg` é o que o PHP leria da URL.
 */
async function abrir(mapas, { cfg, responder = () => resposta() } = {}) {
    const pagina = { criados: [], pedidos: [], consultas: [], cy: null, responder };
    pagina.um = (classe) => pagina.criados.find((e) => e.className.split(' ').includes(classe));
    const fixos = { 'tv-raiz': new Elemento('div'), 'tv-config': new Elemento('script') };
    fixos['tv-config'].textContent = JSON.stringify({
        urls: { dados: 'zabbix.php?action=topologia.viva.dados', mesa: 'zabbix.php?action=topologia.viva.mesa' }, super: false,
        mapa: 'todos', host: '', saltos: 1, intervalo_s: 30, velho_s: 180, ...cfg });

    const eventos = new EventTarget();
    globalThis.document = {
        readyState: 'complete', activeElement: null,
        addEventListener: (nome, ouvinte) => eventos.addEventListener(nome, ouvinte),
        dispatchEvent: (evento) => eventos.dispatchEvent(evento),
        getElementById: (id) => fixos[id] || null,
        createElement: (tag) => {
            const e = new Elemento(tag);
            pagina.criados.push(e);
            return e;
        },
    };
    globalThis.window = {
        innerHeight: 800, AbortController, CustomEvent, location: { href: 'http://localhost/zabbix.php?action=topologia.viva' },
        history: { replaceState: (estado, titulo, url) => { window.location.href = url; } }, addEventListener() {},
        matchMedia: () => ({ matches: true }),   // sem o pulso: nenhum setInterval
        getComputedStyle: () => ({ fontFamily: 'sans-serif', getPropertyValue: () => '#000000' }),
        cytoscape: (opcoes) => (pagina.cy = cytoscape({ ...opcoes, container: undefined, headless: true })),
    };
    Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: () => null, setItem() {} } });
    globalThis.fetch = async (url) => {
        const consulta = new URL(url, 'http://localhost/').searchParams;
        const recurso = consulta.get('recurso');
        consulta.delete('action');
        pagina.pedidos.push(recurso);
        if (recurso !== 'mapas') pagina.consultas.push(consulta.toString());
        return { headers: { get: () => null }, json: async () => (recurso === 'mapas' ? { mapas } : pagina.responder()) };
    };
    // A página começa ao ser importada; cada teste precisa de uma só dele.
    await import('../../assets/js/viva/principal.js?pagina=' + (++vez));
    return pagina;
}

// Deixa as respostas pendentes chegarem (o setImmediate não está entre os relógios trocados).
const assentar = () => new Promise((feito) => setImmediate(feito));

const TETA = { id: '5', nome: 'POP-TETA', hosts: ['104', '111', '112'], estado: 'queda' };
const EPICENTRO = ['host:111', 'lig:0f26af6fa189'];   // TETA parou; a linha DELTA–TETA é o corte
/** Os parâmetros da visão que estão na URL da página. */
const visao = () => {
    const q = new URL(window.location.href).searchParams;
    q.delete('action');
    return q.toString();
};
/** Anota o que a página manda enquadrar; sem tela, o Cytoscape não tem área para medir. */
function enquadrados(pagina) {
    const vistos = [];
    pagina.cy.fit = (alvo) => vistos.push(alvo ? alvo.map((e) => e.id()).sort() : 'tudo');
    return vistos;
}
const itemDaFaixa = (pagina, texto) => pagina.um('tv-faixa').filhos.map((li) => li.filhos[0]).find((b) => b.textContent.includes(texto));

test('RF-06, RF-07: a lista de mapas é pedida a cada ciclo e o seletor acompanha o estado', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const mapas = [{ id: '5', nome: 'POP-TETA', hosts: ['104', '111', '112'], estado: 'queda' }];
    const pagina = await abrir(mapas);
    const opcoes = () => pagina.criados.find((e) => e.tag === 'datalist').filhos.map((o) => o.value);
    await assentar();
    assert.deepEqual(pagina.pedidos.sort(), ['mapas', 'topologia']);
    assert.deepEqual(opcoes(), ['Todos os mapas', 'Mapa total', 'POP-TETA (3) · queda']);

    mapas[0].estado = 'vivo';   // TETA e KAPA voltaram
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual(pagina.pedidos.sort(), ['mapas', 'mapas', 'topologia', 'topologia']);
    assert.deepEqual(opcoes(), ['Todos os mapas', 'Mapa total', 'POP-TETA (3)']);
});

test('RF-07: a URL reproduz a visão, e a página aberta por ela pede a mesma coisa', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    let pagina = await abrir([TETA]);
    await assentar();
    const saltos = pagina.criados.find((e) => e.tag === 'select');
    const [seletor, busca] = pagina.criados.filter((e) => e.tag === 'input');
    const escolher = async (campo, valor) => {
        campo.digitar(valor);
        campo.emitir('change');
        await assentar();
        return [visao(), pagina.consultas.at(-1)];
    };
    assert.deepEqual([visao(), pagina.consultas.at(-1)], ['', 'recurso=topologia']);
    assert.deepEqual(await escolher(seletor, 'POP-TETA (3) · queda'), ['mapa=5', 'recurso=topologia&mapa=5']);
    assert.deepEqual(await escolher(busca, '10.4-swt-delta'), ['mapa=5&host=104&saltos=1', 'recurso=vizinhanca&host=104&saltos=1']);
    assert.equal(busca.value, '10.4-SWT-DELTA');
    assert.deepEqual(await escolher(saltos, '3'), ['mapa=5&host=104&saltos=3', 'recurso=vizinhanca&host=104&saltos=3']);
    assert.deepEqual(await escolher(busca, ''), ['mapa=5', 'recurso=topologia&mapa=5']);
    assert.deepEqual(await escolher(seletor, 'Todos os mapas'), ['', 'recurso=topologia']);

    // Quem recarrega ou copia o endereço: o PHP lê a URL e entrega a visão no tv-config.
    pagina = await abrir([TETA], { cfg: { mapa: '5', host: '104', saltos: 3 } });
    await assentar();
    assert.deepEqual(pagina.consultas, ['recurso=vizinhanca&host=104&saltos=3']);
    assert.equal(pagina.criados.find((e) => e.tag === 'select').value, '3');
    assert.equal(pagina.criados.filter((e) => e.tag === 'input')[1].value, '10.4-SWT-DELTA');
});

test('RF-05: clicar no incidente centraliza no epicentro', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([TETA]);
    await assentar();
    const vistos = enquadrados(pagina);
    itemDaFaixa(pagina, 'TETA parou').emitir('click');
    assert.deepEqual(vistos, [EPICENTRO]);
    assert.deepEqual(pagina.consultas, ['recurso=topologia']);   // o mapa já está na tela: nenhum pedido a mais
});

test('RF-10: com o agente fora, o último mapa bom continua na tela e ganha o selo', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 1800000000000 });   // a hora da amostra
    const pagina = await abrir([TETA]);
    await assentar();
    const selo = pagina.um('tv-selo'), vazio = pagina.um('tv-vazio');
    const noMapa = pagina.cy.elements().length;
    const ciclo = async (responder) => {
        pagina.responder = responder;
        t.mock.timers.tick(30000);
        await assentar();
        return [pagina.cy.elements().length, vazio.hidden, selo.textContent];
    };
    assert.ok(noMapa > 0);
    assert.equal(selo.hidden, true);

    // Uma falha pode ser só um soluço; duas seguidas avisam. O mapa fica.
    assert.deepEqual(await ciclo(() => ({ erro: 'agente_fora', detalhe: 'conexão recusada' })), [noMapa, true, '']);
    assert.deepEqual(await ciclo(() => { throw new Error('rede fora'); }), [noMapa, true, 'Sem atualização há 1 min']);
    assert.equal(selo.hidden, false);
    assert.ok(itemDaFaixa(pagina, 'TETA parou'));   // a faixa do último mapa bom também fica

    assert.deepEqual(await ciclo(() => resposta(1800000090)), [noMapa, true, '']);
    assert.equal(selo.hidden, true);
});

test('RF-10: sem mapa nenhum, a tela diz o motivo e se recupera sozinha', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([], { responder: () => ({ erro: 'agente_fora', detalhe: 'conexão recusada' }) });
    await assentar();
    const vazio = pagina.um('tv-vazio');
    assert.equal(vazio.hidden, false);
    assert.equal(vazio.textContent, 'O agente não respondeu.conexão recusada');
    assert.equal(pagina.cy.elements().length, 0);
    assert.equal(pagina.um('tv-selo').textContent, '');   // sem mapa, quem fala é a mensagem

    pagina.responder = () => resposta();
    t.mock.timers.tick(30000);
    await assentar();
    assert.equal(vazio.hidden, true);
    assert.ok(pagina.cy.elements().length > 0);
});

test('NFR: acima de 400 nós, "todos" abre agrupado por mapa, e o incidente leva ao mapa do epicentro', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const ALFA = { id: '7', nome: 'POP-ALFA', hosts: ['101', '102'], estado: 'vivo' };
    const com = (total) => {
        const r = resposta();
        for (let i = r.nos.length; i < total; i++) {
            r.nos.push({ id: 'host:' + (9000 + i), tipo: 'host', nome: 'FICTICIO-' + i, estado: 'vivo', portas: [] });
        }
        return r;
    };
    const pagina = await abrir([ALFA, TETA], { responder: () => com(400) });
    await assentar();
    const grupos = pagina.um('tv-grupos');
    assert.equal(grupos.hidden, true);   // 400 ainda cabem
    assert.equal(pagina.cy.nodes('[tipo = "host"]').length, 397);

    pagina.responder = () => com(401);
    t.mock.timers.tick(30000);
    await assentar();
    assert.equal(grupos.hidden, false);
    assert.equal(pagina.cy.elements().length, 0);
    assert.deepEqual(grupos.filhos.map((e) => e.textContent), [
        '401 nós não cabem em um mapa legível. Escolha um mapa, busque um host ou abra a rede inteira: Mapa total',
        'POP-TETA3 hosts · queda',   // o pior estado primeiro
        'POP-ALFA2 hosts · vivo',
    ]);

    // O epicentro não está desenhado: o item abre o mapa que o contém e centraliza nele.
    const vistos = enquadrados(pagina);
    pagina.responder = () => resposta();
    itemDaFaixa(pagina, 'TETA parou').emitir('click');
    await assentar();
    assert.deepEqual([visao(), pagina.consultas.at(-1)], ['mapa=5', 'recurso=topologia&mapa=5']);
    assert.equal(grupos.hidden, true);
    assert.deepEqual(vistos, [EPICENTRO]);

    // De volta a "todos", o botão do grupo abre o mapa dele.
    pagina.responder = () => com(401);
    const seletor = pagina.criados.find((e) => e.tag === 'input');
    assert.equal(seletor.value, 'POP-TETA (3) · queda');
    seletor.digitar('Todos os mapas');
    await assentar();
    pagina.responder = () => resposta();
    grupos.filhos[2].emitir('click');
    assert.deepEqual([visao(), pagina.consultas.at(-1)], ['mapa=7', 'recurso=topologia&mapa=7']);
});

test('RF-11: o campo Mapa procura por qualquer parte do nome, na lista e nos cartões', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const muitos = { ...resposta(), nos: Array.from({ length: 401 }, (_, i) => ({ id: 'host:' + i, tipo: 'host', nome: 'F-' + i, estado: 'vivo', portas: [] })), ligacoes: [] };
    const mapas = [['7', 'POP-ALFA-NORTE', 'vivo'], ['8', 'TORRE ALFA ÉPSILON', 'queda'], ['9', 'POP-BETA', 'queda']]
        .map(([id, nome, estado]) => ({ id, nome, hosts: ['101'], estado }));
    const pagina = await abrir(mapas, { responder: () => muitos });
    await assentar();
    const seletor = pagina.criados.find((e) => e.tag === 'input'), grupos = pagina.um('tv-grupos');
    const cartoes = () => grupos.filhos.map((e) => e.textContent);
    seletor.focus();
    assert.deepEqual([seletor.value, seletor.placeholder], ['', 'Todos os mapas']);   // vazio, a lista do navegador vem inteira
    seletor.digitar('alfa');
    assert.deepEqual(cartoes(), ['2 de 3 mapas. Mapa total', 'TORRE ALFA ÉPSILON1 host · queda', 'POP-ALFA-NORTE1 host · vivo']);
    seletor.digitar('epsilon alfa');   // em qualquer ordem e sem acento
    assert.equal(cartoes().length, 2);

    // O clique no cartão tira o foco do campo antes: o filtro fica, senão o cartão sairia de baixo do ponteiro. E o ciclo não o apaga.
    seletor.blur();
    mapas[2].estado = 'vivo';
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([seletor.value, cartoes().length], ['epsilon alfa', 2]);
    grupos.filhos[1].emitir('click');
    await assentar();
    assert.deepEqual([visao(), seletor.value], ['mapa=8', 'TORRE ALFA ÉPSILON (1) · queda']);

    // Enter abre o primeiro que serve; o que não existe avisa; e largar o campo devolve o nome do mapa aberto.
    pagina.responder = () => resposta();
    seletor.focus();
    seletor.digitar('beta');
    seletor.emitir('keydown', { key: 'Enter' });
    await assentar();
    assert.deepEqual([visao(), seletor.value], ['mapa=9', 'POP-BETA (1)']);
    let avisou = '';
    seletor.setCustomValidity = (texto) => { avisou = texto; };
    seletor.focus();
    seletor.digitar('gama');
    seletor.emitir('keydown', { key: 'Enter' });
    assert.deepEqual([avisou, visao()], ['Mapa não encontrado.', 'mapa=9']);
    seletor.blur();
    assert.equal(seletor.value, 'POP-BETA (1)');
});

test('RF-12, RF-13: o mapa total desenha a rede inteira, e a camada escolhida vale em todo mapa e fica na URL', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const muitos = () => {
        const r = resposta();
        for (let i = r.nos.length; i < 401; i++) r.nos.push({ id: 'host:' + (9000 + i), tipo: 'host', nome: 'F-' + i, estado: 'vivo', portas: [] });
        return r;
    };
    const pagina = await abrir([TETA], { responder: muitos });
    await assentar();
    const grupos = pagina.um('tv-grupos'), camada = pagina.criados.filter((e) => e.tag === 'select')[1];
    const fora = () => pagina.cy.edges('.tv-fora').length;
    grupos.filhos[0].filhos[0].emitir('click');   // o botão "Mapa total", na nota dos cartões
    await assentar();
    assert.deepEqual([visao(), pagina.consultas.at(-1), grupos.hidden], ['mapa=total', 'recurso=topologia', true]);
    assert.deepEqual([pagina.cy.nodes('[nivel = "no"]').length, pagina.cy.nodes('[nivel = "bairro"]').length, fora()], [401, 2, 0]);

    const pedidos = pagina.consultas.length;
    camada.value = 'fisica';
    camada.emitir('change');
    assert.deepEqual([visao(), pagina.consultas.length], ['mapa=total&camada=fisica', pedidos]);   // sem pedir nada ao agente
    assert.equal(fora(), pagina.cy.edges('[camada != "fisica"]').length);
    t.mock.timers.tick(30000);
    await assentar();
    assert.ok(fora() > 0);   // o ciclo não desfaz a escolha
    pagina.criados.find((e) => e.tag === 'input').digitar('POP-TETA (3) · queda');
    await assentar();
    assert.deepEqual([visao(), fora() > 0], ['mapa=5&camada=fisica', true]);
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

test('006, T010: a mesa aberta fica com a ligação clicada, acende a linha e manda buscar de novo', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([]);
    await assentar();
    const dossie = pagina.um('tv-dossie'), linha = pagina.cy.getElementById('lig:0f26af6fa189');
    const emitir = (nome, detail) => document.dispatchEvent(new CustomEvent(nome, { detail }));
    assert.ok(pagina.um('tv-abrir-mesa'));   // o botão da barra

    // Mesa fechada, ou ainda não baixada: ninguém cancela, e o dossiê simples abre.
    const escolhidas = [];
    document.addEventListener('tv:ligacao-escolhida', (ev) => escolhidas.push(ev.detail.id));
    linha.emit('tap');
    assert.deepEqual(escolhidas, [linha.id()]);
    assert.equal(dossie.hidden, false);

    // Mesa aberta: ela cancela o evento, e o dossiê simples sai da frente.
    document.addEventListener('tv:ligacao-escolhida', (ev) => ev.preventDefault());
    linha.emit('tap');
    assert.equal(dossie.hidden, true);
    assert.ok(!linha.hasClass('tv-aberta'));
    pagina.cy.emit('tap');   // o fundo não é ligação: nenhum evento
    assert.equal(escolhidas.length, 2);

    emitir('tv:realcar', { id: linha.id() });
    assert.ok(linha.hasClass('tv-realce'));
    emitir('tv:realcar', { id: 'lig:5feb5922f087' });   // o cartão seguinte: uma linha acesa por vez
    assert.deepEqual(pagina.cy.edges('.tv-realce').map((e) => e.id()), ['lig:5feb5922f087']);
    emitir('tv:realcar', { id: null });
    assert.equal(pagina.cy.edges('.tv-realce').length, 0);

    const antes = pagina.pedidos.length;
    emitir('tv:mesa-decidiu', { id: linha.id(), acao: 'aceitar_ligacao' });
    await assentar();
    assert.deepEqual(pagina.pedidos.slice(antes).sort(), ['mapas', 'topologia']);
});
