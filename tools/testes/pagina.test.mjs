// SPDX-License-Identifier: AGPL-3.0-or-later
// A página inteira (principal.js) rodando no Node: um DOM de mentira, só com o
// que ela usa, o Cytoscape do módulo sem tela e o `fetch` trocado pela amostra.
// Serve para o que só existe na costura: o ciclo de pedidos, a URL da visão, a
// falha do agente, a visão agrupada, o dossiê e os eventos trocados com a mesa
// (006, catalogo.md, seção 7).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { dizerResumo } from '../../assets/js/viva/guardar.js';
import { recorte, resposta, respostaTipos } from './amostra.mjs';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');

class Elemento {
    constructor(tag) {
        Object.assign(this, { tag, filhos: [], texto: '', className: '', hidden: false, style: { setProperty(k, v) { this[k] = v; }, removeProperty(k) { delete this[k]; } }, dataset: {}, ouvintes: {}, atributos: {} });
        const classes = new Set();
        this.classList = { toggle: (nome, liga) => (liga ? classes.add(nome) : classes.delete(nome)), contains: (nome) => classes.has(nome) };
    }
    get textContent() { return this.texto + this.filhos.map((f) => f.textContent).join(''); }
    set textContent(valor) { this.texto = String(valor); this.filhos = []; }
    appendChild(filho) { this.filhos.push(filho); return filho; }
    getBoundingClientRect() { return { top: 0, left: 0 }; }
    closest() { return null; }
    querySelector() { return null; }
    contains(e) { return e === this || this.filhos.some((f) => f.contains(e)); }
    setAttribute(nome, valor) { this.atributos[nome] = valor; }
    setCustomValidity() {}
    reportValidity() { return true; }
    showModal() { this.open = true; }
    close() { this.open = false; }
    hidePopover() { this.fechado = true; }
    scrollIntoView() {}
    addEventListener(nome, ouvinte) { (this.ouvintes[nome] = this.ouvintes[nome] || []).push(ouvinte); }
    /** O que o navegador faria: `input` ou `change` depois de escolher ou digitar, `click` no botão. */
    emitir(nome, dados) { (this.ouvintes[nome] || []).forEach((ouvinte) => ouvinte({ target: this, ...dados })); }
    focus() { document.activeElement = this; this.emitir('focus'); }
    blur() { document.activeElement = null; this.emitir('blur'); }
    digitar(texto) { this.value = texto; this.emitir('input'); }
}

let vez = 0;

/**
 * Abre a página. `mapas` é a lista que `recurso=mapas` devolve; pode ser mudada, ou trocada em `pagina.mapas`,
 * entre os ciclos, como `pagina.responder`, que dá a resposta dos outros
 * recursos e recebe o pedido (se lançar, a rede caiu; se for promessa, demora). `cfg` é o que o PHP leria da URL.
 * A conversa (009) vai por POST: `pagina.conversar` recebe o pedido e devolve o estado, e `pagina.falas` guarda os pedidos.
 * `guardado`: o que o navegador já guardava. `tema`: o `color-scheme` que o Zabbix põe no <html>. `endereco`: o que vem na URL, depois da action.
 */
async function abrir(mapas, { cfg, responder = () => resposta(), guardado = {}, tema = 'light', endereco = '' } = {}) {
    const pagina = { criados: [], pedidos: [], consultas: [], acoes: [], mesa: () => ({ erro: 'agente_fora' }), gravados: [], guardados: [], falas: [], cy: null, responder, mapas };
    pagina.um = (classe) => pagina.criados.find((e) => e.className.split(' ').includes(classe));
    const fixos = { 'tv-raiz': new Elemento('div'), 'tv-config': new Elemento('script') };
    pagina.raiz = fixos['tv-raiz'];
    fixos['tv-config'].textContent = JSON.stringify({
        urls: { dados: 'zabbix.php?action=topologia.viva.dados', mesa: 'zabbix.php?action=topologia.viva.mesa' }, super: false,
        mapa: 'todos', host: '', saltos: 1, intervalo_s: 30, velho_s: 180, ...cfg });

    const eventos = new EventTarget();
    globalThis.document = {
        readyState: 'complete', activeElement: null,
        documentElement: { getAttribute: (nome) => (nome === 'color-scheme' ? tema : null) },
        addEventListener: (nome, ouvinte) => eventos.addEventListener(nome, ouvinte),
        dispatchEvent: (evento) => eventos.dispatchEvent(evento),
        getElementById: (id) => fixos[id] || null,
        createElement: (tag) => {
            const e = new Elemento(tag);
            if (tag === 'canvas') e.getContext = undefined;   // sem tela: vale a conta por letra
            pagina.criados.push(e);
            return e;
        },
    };
    globalThis.window = {
        innerHeight: 800, innerWidth: 1600, AbortController, CustomEvent, FormData, location: { href: 'http://localhost/zabbix.php?action=topologia.viva' + endereco },
        history: { replaceState: (estado, titulo, url) => { window.location.href = url; } }, addEventListener() {},
        matchMedia: () => ({ matches: true }),   // sem o pulso: nenhum setInterval
        getComputedStyle: () => ({ fontFamily: 'sans-serif', getPropertyValue: () => '#000000' }),
        cytoscape: (opcoes) => (pagina.cy = cytoscape({ ...opcoes, container: undefined, headless: true })),
    };
    // Como no navegador: cada chave guardada é uma propriedade dele.
    const armario = Object.assign(Object.create({
        getItem(chave) { return this[chave] ?? null; }, setItem(chave, valor) { this[chave] = String(valor); }, removeItem(chave) { delete this[chave]; },
    }), guardado);
    Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: armario });
    globalThis.fetch = async (url, opcoes) => {
        const consulta = new URL(url, 'http://localhost/').searchParams;
        if (consulta.get('action') === 'topologia.viva.mesa') {   // o diálogo Criar mapa: o pedido sai pelo portão da mesa
            pagina.acoes.push(JSON.parse(opcoes.body.get('corpo')).mensagem.action);
            return { headers: { get: () => null }, json: async () => pagina.mesa(pagina.acoes.at(-1)) };
        }
        if (consulta.get('action') === 'topologia.viva.config') {   // o diálogo do agente
            if (opcoes.method === 'POST') pagina.gravados.push(Object.fromEntries(opcoes.body));
            return { headers: { get: () => null }, json: async () => pagina.config(opcoes.method === 'POST') };
        }
        if (consulta.get('action') === 'topologia.viva.guardar') {   // a posição padrão e a cópia (018)
            const pedido = opcoes.method === 'POST' ? Object.fromEntries(opcoes.body) : null;
            pagina.guardados.push(pedido);
            return { headers: { get: () => null }, json: async () => pagina.guardar(pedido) };
        }
        if (consulta.get('action') === 'topologia.viva.conversa') {
            pagina.falas.push({ ...JSON.parse(opcoes.body.get('corpo')), nt_csrf: opcoes.body.get('nt_csrf') });
            pagina.sinal = opcoes.signal;   // o do último pedido da conversa: diz quando o navegador desiste
            return { headers: { get: () => null }, json: async () => pagina.conversar(pagina.falas.at(-1)) };
        }
        const recurso = consulta.get('recurso');
        consulta.delete('action');
        pagina.pedidos.push(recurso);
        if (recurso !== 'mapas') pagina.consultas.push(consulta.toString());
        return { headers: { get: () => null }, json: async () => (recurso === 'mapas' ? { mapas: pagina.mapas } : pagina.responder(consulta)) };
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
/** Clica em um dos filtros de ligação da barra, pelo valor dele na URL. */
const filtrar = (pagina, qual) => pagina.criados.find((e) => e.dataset.filtro === qual).emitir('click');
/** Uma interrupção da lista, pelo texto dela. */
const interrupcao = (pagina, texto) => pagina.um('tv-lista').filhos[1].filhos.map((li) => li.filhos[0]).find((b) => b.textContent.includes(texto));

test('RF-06, RF-07: a lista de mapas é pedida a cada ciclo e o seletor acompanha o estado', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const mapas = [{ id: '5', nome: 'POP-TETA', hosts: ['104', '111', '112'], estado: 'queda' }];
    const pagina = await abrir(mapas);
    const opcoes = () => pagina.criados.find((e) => e.tag === 'datalist').filhos.map((o) => o.value);
    await assentar();
    assert.deepEqual(pagina.pedidos.sort(), ['mapas', 'topologia']);
    assert.deepEqual(opcoes(), ['Todos os mapas', 'Mapa total', 'Mapa livre (total, sem submapas)', 'POP-TETA (3) · queda']);

    mapas[0].estado = 'vivo';   // TETA e KAPA voltaram
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual(pagina.pedidos.sort(), ['mapas', 'mapas', 'topologia', 'topologia']);
    assert.deepEqual(opcoes(), ['Todos os mapas', 'Mapa total', 'Mapa livre (total, sem submapas)', 'POP-TETA (3)']);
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
    interrupcao(pagina, 'TETA parou').emitir('click');
    assert.deepEqual(vistos, [EPICENTRO]);
    assert.deepEqual(pagina.consultas, ['recurso=topologia']);   // o mapa já está na tela: nenhum pedido a mais
    // Em qualquer filtro o clique leva ao mesmo ponto (RF-07), e a mesa acende a linha que não é dele.
    filtrar(pagina, 'udp');
    interrupcao(pagina, 'TETA parou').emitir('click');
    assert.deepEqual(vistos.at(-1), EPICENTRO);
    const cinza = pagina.cy.edges('.tv-resto')[0];
    document.dispatchEvent(new CustomEvent('tv:realcar', { detail: { id: cinza.id() } }));
    assert.ok(cinza.hasClass('tv-realce'));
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
    assert.ok(interrupcao(pagina, 'TETA parou'));   // as interrupções do último mapa bom também ficam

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
        '401 nós não cabem em um mapa legível. Escolha um mapa, busque um host ou abra a rede inteira: Mapa totalMapa livre, sem submapas',
        '393 hosts fora de todos os mapas: aparecem no mapa total e na busca por host.',   // RD-30: nenhum submapa nasce sozinho
        'POP-TETA3 hosts · queda',   // o pior estado primeiro
        'POP-ALFA2 hosts · vivo',
    ]);

    // O epicentro não está desenhado: o item abre o mapa que o contém e centraliza nele.
    const vistos = enquadrados(pagina);
    pagina.responder = () => resposta();
    interrupcao(pagina, 'TETA parou').emitir('click');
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
    grupos.filhos.find((e) => e.textContent.startsWith('POP-ALFA')).emitir('click');
    assert.deepEqual([visao(), pagina.consultas.at(-1)], ['mapa=7', 'recurso=topologia&mapa=7']);

    // Porta caída não traz host no foco: vale o mapa de uma das pontas da ligação.
    const [porta] = resposta().ligacoes.filter((l) => l.a === 'host:101' && l.b === 'host:102');
    pagina.responder = () => {
        const r = com(401), l = r.ligacoes.find((x) => x.id === porta.id);
        Object.assign(l, { estado: 'queda', epicentro: true });
        r.nos.find((n) => n.id === l.a).portas.find((p) => p.nome === l.porta_a).estado = 'down';
        return r;
    };
    seletor.focus();
    seletor.digitar('Todos os mapas');
    await assentar();
    // O ciclo refaz os cartões, e o foco do teclado continua no mesmo.
    grupos.filhos.find((e) => e.textContent.startsWith('POP-ALFA')).focus();
    t.mock.timers.tick(30000);
    await assentar();
    assert.equal(document.activeElement.dataset.chave, '7');
    vistos.length = 0;
    interrupcao(pagina, '10.1-CRS-POP-ALFA: porta').emitir('click');
    await assentar();
    assert.deepEqual([visao(), vistos], ['mapa=7', [[porta.id]]]);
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
    assert.deepEqual(cartoes(), ['2 de 3 mapas. Mapa totalMapa livre, sem submapas', 'TORRE ALFA ÉPSILON1 host · queda', 'POP-ALFA-NORTE1 host · vivo']);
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
    // Só a janela perdeu o foco: o campo continua como estava.
    seletor.emitir('blur');
    seletor.emitir('focus');
    assert.equal(seletor.value, 'gama');
    seletor.blur();
    assert.deepEqual([seletor.value, avisou], ['POP-BETA (1)', '']);
});

test('RF-11: o Enter abre o primeiro cartão que a busca mostra, e só na falta dele as opções que não são um mapa', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const muitos = { ...resposta(), nos: Array.from({ length: 401 }, (_, i) => ({ id: 'host:' + i, tipo: 'host', nome: 'F-' + i, estado: 'vivo', portas: [] })), ligacoes: [] };
    const mapas = [['1', 'POP-ALFA', 5], ['2', 'TORRE VILA DOS CAMPOS', 2], ['3', 'TORRE BETA NORTE', 1], ['4', 'TORRE BETA', 1], ['5', 'POP-5', 1]]
        .map(([id, nome, n]) => ({ id, nome, hosts: Array(n).fill('101'), estado: 'vivo' }));
    const pagina = await abrir(null, { responder: () => muitos });   // a primeira lista de mapas falhou
    await assentar();
    const seletor = pagina.criados.find((e) => e.tag === 'input'), grupos = pagina.um('tv-grupos');
    const procurar = async (texto) => {
        seletor.focus();
        seletor.digitar(texto);
        seletor.emitir('keydown', { key: 'Enter' });
        await assentar();
        return visao();
    };
    let avisou = '';
    seletor.setCustomValidity = (texto) => { avisou = texto; };
    assert.match(grupos.textContent, /^A lista de mapas não veio nesta leitura\. 401 nós/);
    assert.deepEqual([await procurar('beta'), avisou], ['', 'A lista de mapas ainda não chegou.']);
    pagina.mapas = mapas;
    t.mock.timers.tick(30000);
    await assentar();
    mapas[2].estado = 'cego';   // o cartão do NORTE vem antes, e quem digita o nome inteiro quer o do nome
    for (const [texto, id] of [['dos', '2'], ['5', '5'], ['vivo', '5'], ['torre', '3'], ['Torre Beta', '4'], ['total', 'total']]) {
        assert.equal(await procurar(texto), 'mapa=' + id, texto);
        assert.equal(await procurar('Todos os mapas'), '');
    }
});

test('RF-07: a busca de host que chega tarde não passa por cima do mapa escolhido depois', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([TETA], { cfg: { mapa: '9' } });
    await assentar();
    const [seletor, busca] = pagina.criados.filter((e) => e.tag === 'input');
    busca.digitar('delta');
    busca.emitir('change');   // vai buscar a rede inteira, que ainda não tem
    seletor.focus();
    seletor.digitar('POP-TETA (3) · queda');
    await assentar();
    assert.equal(visao(), 'mapa=5');
});

test('RF-07: escolher os saltos enquanto a rede inteira não chega não faz esquecer o host procurado', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    let chegar;
    const pagina = await abrir([TETA], { cfg: { mapa: '5', host: '104' },
        responder: (q) => (q.get('recurso') === 'topologia' ? new Promise((feito) => { chegar = () => feito(resposta()); }) : resposta()) });
    await assentar();
    const busca = pagina.criados.filter((e) => e.tag === 'input')[1], saltos = pagina.criados.find((e) => e.tag === 'select');
    busca.digitar('teta');
    busca.emitir('change');
    saltos.value = '2';
    saltos.emitir('change');
    await assentar();   // a vizinhança do 104 chega antes, e não pode escrever por cima do que a pessoa digitou
    assert.equal(busca.value, 'teta');
    chegar();
    await assentar();
    assert.equal(visao(), 'mapa=5&host=111&saltos=2');
});

test('RF-15: o mapa livre desenha a rede inteira pela adjacência, sem a separação por submapas', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const muitos = () => {
        const r = resposta();
        for (let i = r.nos.length; i < 401; i++) r.nos.push({ id: 'host:' + (9000 + i), tipo: 'host', nome: 'F-' + i, estado: 'vivo', portas: [] });
        return r;
    };
    const pagina = await abrir([TETA], { responder: muitos });
    await assentar();
    const seletor = pagina.criados.find((e) => e.tag === 'input'), busca = pagina.criados.filter((e) => e.tag === 'input')[1];
    seletor.focus();
    seletor.digitar('Mapa livre (total, sem submapas)');
    await assentar();
    assert.deepEqual([visao(), pagina.consultas.at(-1), pagina.um('tv-grupos').hidden], ['mapa=livre', 'recurso=topologia&mapa=livre', true]);
    assert.deepEqual([pagina.cy.nodes('[nivel = "no"]').length, pagina.cy.nodes('[nivel = "bairro"]').length], [401, 0]);
    // Ninguém por cima de ninguém, e o ciclo seguinte não muda nada de lugar nem cria moldura.
    const caixas = pagina.cy.nodes('[nivel = "no"]').map((n) => [n.position('x'), n.position('y'), n.data('l'), n.data('a')]);
    caixas.forEach((p, i) => caixas.slice(i + 1).forEach((q) => assert.ok(Math.abs(p[0] - q[0]) >= (p[2] + q[2]) / 2 - 1 || Math.abs(p[1] - q[1]) >= (p[3] + q[3]) / 2 - 1)));
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual(pagina.cy.nodes('[nivel = "no"]').map((n) => [n.position('x'), n.position('y'), n.data('l'), n.data('a')]), caixas);
    assert.equal(pagina.cy.nodes('[nivel = "bairro"]').length, 0);
    // A busca leva até o host, como no mapa total (RF-14).
    busca.digitar('10.4-swt-delta');
    busca.emitir('change');
    await assentar();
    assert.deepEqual([visao(), pagina.cy.nodes('.tv-achado').map((n) => n.id())], ['mapa=livre', ['host:104']]);
});

test('RF-14: no mapa total, a busca de host leva o mapa até ele, sem trocar de tela', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([TETA], { cfg: { mapa: 'total' } });
    await assentar();
    const busca = pagina.criados.filter((e) => e.tag === 'input')[1], vistos = enquadrados(pagina);
    const achados = () => pagina.cy.nodes('.tv-achado').map((n) => n.id());
    const aberta = visao();   // a página veio pela URL do mapa total, e a busca não a troca
    const procurar = async (texto) => {
        busca.digitar(texto);
        busca.emitir('change');
        await assentar();
        return [visao(), pagina.consultas.filter((c) => c.includes('vizinhanca')).length, achados()];
    };
    assert.deepEqual(await procurar('10.4-swt-delta'), [aberta, 0, ['host:104']]);
    assert.deepEqual([vistos.at(-1), busca.value], [['host:104'], '10.4-SWT-DELTA']);
    assert.deepEqual(await procurar('192.0.2.11'), [aberta, 0, ['host:111']]);   // pelo IP, e a marca muda de host
    t.mock.timers.tick(30000);   // o ciclo não tira a marca
    await assentar();
    assert.deepEqual(achados(), ['host:111']);
    assert.deepEqual(await procurar(''), [aberta, 0, []]);
});

test('RF-13: no mapa total, quem volta não cai em cima de quem entrou no lugar dele', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const TORRE = { id: 'zabbix:1', nome: 'TORRE', hosts: ['101', '102', '103', '900', '901'], estado: 'vivo' };
    const pagina = await abrir([TORRE], { cfg: { mapa: 'total' } });
    const ciclo = async (...extras) => {
        pagina.responder = () => {
            const r = resposta();
            extras.forEach((id) => r.nos.push({ id: 'host:' + id, tipo: 'host', nome: 'FICTICIO-' + id, estado: 'vivo', portas: [] }));
            return r;
        };
        t.mock.timers.tick(30000);
        await assentar();
    };
    await assentar();
    for (const extras of [[900], [], [901], [900, 901]]) await ciclo(...extras);
    const [p, q] = ['host:900', 'host:901'].map((id) => pagina.cy.getElementById(id));
    assert.ok(Math.abs(p.position('x') - q.position('x')) >= p.data('l') || Math.abs(p.position('y') - q.position('y')) >= p.data('a'));
});

test('RF-12, RF-13: o mapa total desenha a rede inteira, e a camada escolhida vale em todo mapa e fica na URL', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const muitos = () => {
        const r = resposta();
        for (let i = r.nos.length; i < 401; i++) r.nos.push({ id: 'host:' + (9000 + i), tipo: 'host', nome: 'F-' + i, estado: 'vivo', portas: [] });
        return r;
    };
    // Sem a lista de mapas não há bairro: não desenha, porque as posições erradas ficariam guardadas.
    let pagina = await abrir(null, { responder: muitos, cfg: { mapa: 'total' } });
    await assentar();
    assert.deepEqual([pagina.cy.elements().length, pagina.um('tv-vazio').textContent], [0, 'O agente não respondeu.A lista de mapas não veio.']);
    pagina.mapas = [TETA];
    t.mock.timers.tick(30000);
    await assentar();
    assert.equal(pagina.cy.nodes('[nivel = "bairro"]').length, 2);

    pagina = await abrir([TETA], { responder: muitos });
    await assentar();
    const grupos = pagina.um('tv-grupos');
    const fora = () => pagina.cy.edges('.tv-resto').length;
    grupos.filhos[0].filhos[0].emitir('click');   // o botão "Mapa total", na nota dos cartões
    await assentar();
    assert.deepEqual([visao(), pagina.consultas.at(-1), grupos.hidden], ['mapa=total', 'recurso=topologia&mapa=total', true]);
    assert.deepEqual([pagina.cy.nodes('[nivel = "no"]').length, pagina.cy.nodes('[nivel = "bairro"]').length, fora()], [401, 2, 0]);

    const pedidos = pagina.consultas.length;
    filtrar(pagina, 'fisica');
    assert.deepEqual([visao(), pagina.consultas.length], ['mapa=total&camada=fisica', pedidos]);   // sem pedir nada ao agente
    assert.equal(fora(), pagina.cy.edges('[camada != "fisica"][estado != "queda"]').length);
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
    assert.match(dossie.textContent, /TipoTCP · gerência/);
    assert.match(dossie.textContent, /gerência · vista de SITE-INSTITUCIONAL/);

    pagina.cy.emit('tap');   // clique no fundo fecha
    assert.equal(dossie.hidden, true);
    assert.ok(!corpo.classList.contains('tv-com-dossie'));
});

test('013, RF-11: o dossiê e a mesa desenham a ligação com os mesmos ícones, traço e texto do mapa', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([], { responder: () => respostaTipos() });
    await assentar();
    const partes = (e) => [e, ...e.filhos.flatMap(partes)], imagens = (e) => partes(e).filter((x) => x.tag === 'img').map((x) => decodeURIComponent(x.src));
    for (const l of respostaTipos().ligacoes) {
        pagina.cy.getElementById(l.id).emit('tap');
        const doDossie = partes(pagina.um('tv-dossie')).find((e) => e.className === 'tv-lig'), nome = (id) => respostaTipos().nos.find((n) => n.id === id).nome;
        const daMesa = window.TVMapa.desenhar(l, [{ nome: nome(l.a), porta: l.porta_a }, { nome: nome(l.b), porta: l.porta_b }]);
        assert.deepEqual([daMesa.textContent, imagens(daMesa)], [doDossie.textContent, imagens(doDossie)], l.id);
        const desenhada = pagina.cy.getElementById(l.id), texto = partes(daMesa).find((e) => e.className === 'tv-lig-texto').textContent;
        assert.ok(texto.includes(desenhada.data('rotulo')), l.id + ': ' + texto);
        assert.equal(imagens(daMesa).length, 3);
    }
    // Quem parou é vermelho, e o traço entre dois nós é o da ligação deles. De quem a página não leu, nada.
    assert.deepEqual([window.TVMapa.traco('host:206', 'host:205').dupla.risco > 0, window.TVMapa.traco('host:201', 'host:999'), window.TVMapa.icone('host:999')], [true, null, '']);
    assert.notEqual(window.TVMapa.icone('host:215'), window.TVMapa.icone('host:206'));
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

test('010: o mapa aberto que deixa de existir avisa e volta para todos os mapas; o que nunca abriu fica com a mensagem', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const MAPA = { id: 'manual:3f9a1c0b7e2d', nome: 'Anel norte', origem: 'manual', hosts: ['101', '114'], estado: 'vivo' };
    let existe = true;
    const doMapa = (consulta) => (consulta.get('mapa') !== MAPA.id ? resposta()
        : (existe ? recorte(MAPA.id, ['host:101', 'host:102', 'host:114', 'segmento:101:sfp-sfpplus1']) : { erro: 'nao_encontrado' }));
    const pagina = await abrir([MAPA], { cfg: { mapa: MAPA.id }, responder: doMapa });
    await assentar();
    const seletor = pagina.criados.find((e) => e.tag === 'input'), selo = pagina.um('tv-selo');
    assert.deepEqual([pagina.consultas.at(-1), seletor.value, pagina.cy.nodes('[nivel = "no"]').length], ['recurso=topologia&mapa=manual%3A3f9a1c0b7e2d', 'Anel norte (2)', 4]);

    // A resposta do mapa falha uma vez com a lista ainda dizendo que ele existe: vale o RF-10, o desenho fica.
    existe = false;
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([pagina.consultas.at(-1), pagina.cy.nodes('[nivel = "no"]').length, selo.textContent], ['recurso=topologia&mapa=manual%3A3f9a1c0b7e2d', 4, '']);

    // A mesa apaga o mapa e avisa a página (catálogo, seção 7): a lista vem sem ele.
    pagina.mapas = [];
    document.dispatchEvent(new CustomEvent('tv:mesa-decidiu', { detail: { id: MAPA.id, acao: 'apagar_mapa' } }));
    await assentar();
    await assentar();
    assert.deepEqual([visao(), seletor.value, pagina.consultas.at(-1)], ['', 'Todos os mapas', 'recurso=topologia']);
    assert.equal(selo.textContent, 'O mapa "Anel norte" não existe mais, ou saiu da sua permissão.');
    assert.equal(selo.hidden, false);
    assert.equal(pagina.cy.nodes('[nivel = "no"]').length, 17);
    // O campo Mapa não guarda uma opção com o id cru do mapa que não existe mais.
    const opcoes = () => pagina.criados.find((e) => e.tag === 'datalist').filhos.map((o) => o.value);
    assert.deepEqual(opcoes(), ['Todos os mapas', 'Mapa total', 'Mapa livre (total, sem submapas)']);
    // O aviso fica até a pessoa trocar de visão, e a página não volta a pedir o mapa que sumiu.
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([selo.textContent.startsWith('O mapa "Anel norte"'), pagina.consultas.at(-1)], [true, 'recurso=topologia']);
    seletor.focus();
    seletor.digitar('Mapa total');
    await assentar();
    assert.deepEqual([visao(), selo.textContent], ['mapa=total', '']);

    // O mapa some de novo com a página nele, e depois volta à lista (a tag foi posta de novo): com ele de volta, o aviso sai.
    existe = true;
    const outra = await abrir([MAPA], { cfg: { mapa: MAPA.id }, responder: (consulta) => (consulta.get('mapa') === MAPA.id ? (existe ? recorte(MAPA.id, ['host:101', 'host:114']) : { erro: 'nao_encontrado' }) : resposta()) });
    await assentar();
    existe = false;
    outra.mapas = [];
    t.mock.timers.tick(30000);
    await assentar();
    await assentar();
    assert.ok(outra.um('tv-selo').textContent.startsWith('O mapa "Anel norte" não existe mais'));
    outra.mapas = [MAPA];
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([outra.um('tv-selo').textContent, outra.criados.find((e) => e.tag === 'datalist').filhos.map((o) => o.value).pop()], ['', 'Anel norte (2)']);

    // Endereço guardado de um mapa que não existe (o automático de uma versão anterior): a tela diz, e fica onde está.
    const velha = await abrir([], { cfg: { mapa: 'auto:101' }, responder: () => ({ erro: 'nao_encontrado' }) });
    await assentar();
    await assentar();
    assert.equal(velha.um('tv-vazio').textContent, 'Este mapa ou host não existe, ou está fora da sua permissão.');
    assert.equal(velha.um('tv-selo').textContent, '');
});

test('010: sem submapa nenhum, a visão agrupada diz de onde eles nascem; a tag é do host', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const muitos = () => {
        const r = resposta();
        for (let i = r.nos.length; i < 401; i++) r.nos.push({ id: 'host:' + (9000 + i), tipo: 'host', nome: 'F-' + i, estado: 'vivo', portas: [] });
        return r;
    };
    const pagina = await abrir([], { responder: muitos });
    await assentar();
    assert.deepEqual(pagina.um('tv-grupos').filhos.map((e) => e.textContent).slice(1),
        ['Ainda não há submapa. Ele nasce de um mapa do Zabbix, da tag tv:mapa posta no host, na aba Tags do cadastro dele, ou de um mapa criado aqui por um Super Admin.']);
});

test('009: com a conversa aberta, a ligação ou o host clicado vira o assunto dela; a mesa aberta continua ficando com a ligação', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const estado = { versao: 12, ia: 'nenhum', pode_corrigir: true, pensando: false, mensagens: [], rascunho: [], marcas: [] };
    const pagina = await abrir([], { cfg: { csrf: { conversa: 'ficha-de-teste' }, urls: {
        dados: 'zabbix.php?action=topologia.viva.dados', conversa: 'zabbix.php?action=topologia.viva.conversa' } } });
    pagina.conversar = () => ({ ...estado });
    await assentar();
    const dossie = pagina.um('tv-dossie'), painel = pagina.um('tv-conversa'), corpo = pagina.um('tv-corpo'), chave = pagina.um('tv-abrir-conversa');
    const tocar = async (alvo) => {
        alvo.emit('tap');
        await assentar();
        return [dossie.hidden, pagina.falas.at(-1).assunto];
    };
    const [delta, alfa] = ['lig:0f26af6fa189', 'lig:8899601a18b3'].map((id) => pagina.cy.getElementById(id));
    assert.deepEqual(pagina.falas, [{ tipo: 'estado', assunto: null, desde: 0, nt_csrf: 'ficha-de-teste' }]);   // o botão é de todos, e a consulta já anda
    assert.equal(chave.textContent, 'Conversa');

    // Conversa fechada: o dossiê simples abre, como sempre.
    assert.deepEqual(await tocar(delta), [false, null]);
    // Ao abrir, a conversa fica no lugar do dossiê: ele fecha, e a ligação dele entra como assunto.
    chave.emitir('click');
    await assentar();
    assert.deepEqual([painel.hidden, dossie.hidden, corpo.classList.contains('tv-com-conversa'), corpo.classList.contains('tv-com-dossie')], [false, true, true, false]);
    assert.deepEqual(pagina.falas.at(-1).assunto, { ligacao: delta.id() });
    assert.ok(delta.hasClass('tv-assunto') && !delta.hasClass('tv-aberta'));
    // Outra ligação, um host e o fundo do mapa: o assunto acompanha o clique, e o dossiê simples não abre.
    assert.deepEqual(await tocar(alfa), [true, { ligacao: alfa.id() }]);
    assert.deepEqual(await tocar(pagina.cy.getElementById('host:101')), [true, { host: '101' }]);
    assert.deepEqual(await tocar(pagina.cy), [true, { host: '101' }]);
    // O host que a busca acha também, sem clique, esteja ele no desenho (mapa total) ou ainda por vir (a vizinhança dele).
    const [seletor, busca] = pagina.criados.filter((e) => e.tag === 'input');
    const procurar = async (texto) => {
        busca.digitar(texto);
        busca.emitir('change');
        await assentar();
        return [visao(), pagina.falas.at(-1).assunto, painel.filhos.flatMap((e) => e.textContent).join(' ').includes(texto)];
    };
    assert.deepEqual(await procurar('10.4-SWT-DELTA'), ['host=104&saltos=1', { host: '104' }, true]);
    seletor.digitar('Mapa total');
    await assentar();
    assert.deepEqual(await procurar('10.11-SWT-TETA'), ['mapa=total', { host: '111' }, true]);
    seletor.digitar('Todos os mapas');
    await assentar();
    assert.deepEqual(await tocar(pagina.cy.getElementById('host:101')), [true, { host: '101' }]);
    // O rascunho vira camada no desenho, volta depois de cada leitura do mapa e não muda o lugar nem as posições guardadas de ninguém.
    const guardadas = localStorage.getItem('tv-onde:mtodos'), lugares = () => JSON.stringify(pagina.cy.nodes('[nivel = "no"]').map((n) => n.position()));
    const antes = lugares();
    estado.rascunho = [{ n: 1, tipo: 'trocar', texto: 'Trocar o vizinho', sai: [alfa.id()], revisar: null,
        entra: [{ a: 'host:101', porta_a: 'sfp-sfpplus2', b: 'host:103', porta_b: 'Eth-Trunk1', camada: 'fisica' }] }];
    t.mock.timers.tick(3000);
    await assentar();
    const camada = () => [pagina.cy.edges('.tv-sai').map((e) => e.id()), pagina.cy.edges('[?rascunho]').map((e) => e.source().id() + '>' + e.target().id())];
    assert.deepEqual(camada(), [[alfa.id()], ['host:101>host:103']]);
    assert.equal(chave.textContent, 'Conversa · 1 no rascunho');
    const leituras = () => pagina.pedidos.filter((r) => r === 'topologia').length, lidas = leituras();
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([leituras(), camada(), lugares(), localStorage.getItem('tv-onde:mtodos')], [lidas + 1, [[alfa.id()], ['host:101>host:103']], antes, guardadas]);
    // A aresta provisória é só desenho: não vira assunto, não abre dossiê e não é oferecida à mesa. Com a conversa fechada também.
    const escolhidas = [];
    document.addEventListener('tv:ligacao-escolhida', (ev) => escolhidas.push(ev.detail.id));
    assert.deepEqual(await tocar(pagina.cy.edges('[?rascunho]')[0]), [true, { host: '101' }]);
    chave.emitir('click');
    assert.deepEqual([painel.hidden, await tocar(pagina.cy.edges('[?rascunho]')[0]), escolhidas], [true, [true, { host: '101' }], []]);
    assert.deepEqual(camada(), [[alfa.id()], ['host:101>host:103']]);   // fechada a conversa, o rascunho continua no mapa
    chave.emitir('click');
    await assentar();

    // Com a mesa aberta vale a regra dela (006, RF-01): cancela o evento e fica com a ligação.
    document.addEventListener('tv:ligacao-escolhida', (ev) => ev.preventDefault());
    assert.deepEqual([await tocar(delta), escolhidas], [[true, { host: '101' }], [delta.id()]]);

    // Alguém confirmou uma correção: `versao` é outra, e o mapa é buscado de novo na hora.
    estado.versao = 13;
    t.mock.timers.tick(3000);
    await assentar();
    assert.equal(leituras(), lidas + 2);
    // Trocar de mapa apaga o desenho; a camada volta com a leitura do mapa novo, se as pontas estão nele.
    pagina.criados.find((e) => e.tag === 'input').digitar('Mapa total');
    await assentar();
    assert.deepEqual(camada(), [[alfa.id()], ['host:101>host:103']]);

    // Estado fora do contrato (item nulo, `sai` e `entra` que não são lista): a camada fica sem ele, e a leitura do mapa vai até o fim.
    estado.rascunho = [null, { n: 2, tipo: 'tirar', texto: 'Torto', sai: alfa.id(), entra: 'host:101', revisar: null }, { n: 3, tipo: 'tirar', texto: 'Sem as listas' }];
    estado.marcas = [null];
    t.mock.timers.tick(3000);
    await assentar();
    assert.deepEqual([chave.textContent, camada()], ['Conversa · 2 no rascunho', [[], []]]);
    corpo.style.height = '';
    t.mock.timers.tick(30000);
    await assentar();
    assert.match(corpo.style.height, /px$/);   // a última coisa que a leitura faz é medir a tela

    // Em pedido com corpo o PHP espera o agente por até 20 s: o navegador espera mais, 25 s, como a mesa.
    pagina.conversar = () => new Promise(() => {});
    t.mock.timers.tick(3000);
    await assentar();
    const sinal = pagina.sinal;
    t.mock.timers.tick(20000);
    assert.equal(sinal.aborted, false);
    t.mock.timers.tick(5000);
    assert.equal(sinal.aborted, true);
});

test('010: sem a lista de mapas, a visão agrupada não diz quantos hosts estão fora deles', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const muitos = () => {
        const r = resposta();
        for (let i = r.nos.length; i < 401; i++) r.nos.push({ id: 'host:' + (9000 + i), tipo: 'host', nome: 'F-' + i, estado: 'vivo', portas: [] });
        return r;
    };
    const pagina = await abrir(null, { responder: muitos });   // a lista nunca veio: a página não sabe quem está em mapa
    await assentar();
    const notas = pagina.um('tv-grupos').filhos.map((e) => e.textContent);
    assert.match(notas[0], /^A lista de mapas não veio nesta leitura\. /);
    assert.equal(notas.some((n) => /fora de todos os mapas/.test(n)), false);
    // Quando ela vem, a conta aparece, e é a certa.
    pagina.mapas = [TETA];
    t.mock.timers.tick(30000);
    await assentar();
    assert.ok(pagina.um('tv-grupos').filhos.map((e) => e.textContent).includes('395 hosts fora de todos os mapas: aparecem no mapa total e na busca por host.'));
});

test('010: Criar mapa na página: só o mapa criado se edita; salvar busca a lista e abre o mapa; apagar volta para todos', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const tela = (dataModel) => [{ version: '1.0', deleteSurface: { surfaceId: 'mesa' } },
        { version: '1.0', createSurface: { surfaceId: 'mesa', catalogId: 'x', components: [], dataModel } }];
    const CRIADO = { id: 'manual:0123456789ab', nome: 'Anel norte', origem: 'manual', hosts: ['101', '114'], estado: 'vivo' };
    let seletor = null;
    const noPedido = [];   // o que o campo Mapa mostra quando a página pede o mapa criado
    const doMapa = (consulta) => {
        if (consulta.get('mapa') === CRIADO.id) noPedido.push(seletor.value);
        return consulta.get('mapa') ? recorte(consulta.get('mapa'), ['host:101', 'host:114']) : resposta();
    };
    const pagina = await abrir([TETA], { responder: doMapa, cfg: { super: true, criar_mapa: true, csrf: { mesa: 'ficha-de-teste' },
        urls: { dados: 'zabbix.php?action=topologia.viva.dados', mesa: 'zabbix.php?action=topologia.viva.mesa' } } });
    await assentar();
    const botao = (texto) => pagina.criados.find((e) => e.tag === 'button' && e.textContent === texto);
    const dialogo = pagina.um('tv-mapa-novo');
    seletor = pagina.criados.find((e) => e.tag === 'input');
    // No mapa do Zabbix o botão cria um mapa novo: ele não edita o que não foi criado aqui.
    seletor.focus();
    seletor.digitar('POP-TETA (3) · queda');
    await assentar();
    assert.deepEqual([visao(), !!botao('Criar mapa'), !!botao('Editar mapa')], ['mapa=5', true, false]);
    botao('Criar mapa').emitir('click');
    await assentar();
    assert.ok(pagina.consultas.includes('recurso=tags'));   // 014: a cada abertura, as tags dos hosts de agora
    const [nome] = dialogo.filhos[0].filhos.filter((e) => e.className === 'tv-campo').map((campo) => campo.filhos[1]);
    nome.value = 'Anel norte';
    const caixas = pagina.criados.filter((e) => e.tag === 'input' && e.type === 'checkbox');
    caixas.slice(0, 2).forEach((caixa) => { caixa.checked = true; caixa.emitir('change'); });
    // O agente gravou: a página busca a lista, que já traz o mapa, e o abre.
    pagina.mesa = () => { pagina.mapas = [TETA, CRIADO]; return tela({ aviso: 'Mapa criado.', salvo: CRIADO.id }); };
    const pedidos = pagina.pedidos.length;
    botao('Salvar').emitir('click');
    await assentar();
    await assentar();
    assert.deepEqual([pagina.acoes.map((a) => a.name), dialogo.open, visao(), pagina.pedidos.slice(pedidos, pedidos + 1)], [['salvar_mapa'], false, 'mapa=manual%3A0123456789ab', ['mapas']]);
    assert.deepEqual([seletor.value, !!botao('Editar mapa')], ['Anel norte (2)', true]);
    assert.deepEqual(noPedido.slice(0, 1), ['Anel norte (2)']);   // a lista veio antes: o campo não mostra o id cru do mapa
    // Apagar: com o sim da pessoa, sai o pedido, e a página volta para todos os mapas, sem a opção do que foi apagado.
    window.confirm = () => true;
    botao('Editar mapa').emitir('click');
    await assentar();
    pagina.mesa = () => { pagina.mapas = [TETA]; return tela({ aviso: 'Mapa apagado: Anel norte.' }); };
    botao('Apagar mapa').emitir('click');
    await assentar();
    await assentar();
    assert.deepEqual([pagina.acoes.map((a) => a.name), visao(), seletor.value, !!botao('Criar mapa')], [['salvar_mapa', 'apagar_mapa'], '', 'Todos os mapas', true]);
    assert.equal(pagina.criados.find((e) => e.tag === 'datalist').filhos.some((o) => o.value.includes('manual:')), false);
});

test('014: a escolha da pessoa vale mais que o mapa que ela acabou de salvar ou apagar, e a lista atrasada não a leva de volta', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const CRIADO = { id: 'manual:0123456789ab', nome: 'Anel norte', origem: 'manual', hosts: ['101', '114'], estado: 'vivo' };
    const tela = (dataModel) => [{ version: '1.0', deleteSurface: { surfaceId: 'mesa' } }, { version: '1.0', createSurface: { surfaceId: 'mesa', catalogId: 'x', components: [], dataModel } }];
    const pagina = await abrir([TETA, CRIADO], { responder: (c) => (c.get('mapa') ? recorte(c.get('mapa'), ['host:101', 'host:114']) : resposta()), cfg: { mapa: CRIADO.id, super: true, criar_mapa: true, csrf: { mesa: 'ficha-de-teste' },
        urls: { dados: 'zabbix.php?action=topologia.viva.dados', mesa: 'zabbix.php?action=topologia.viva.mesa' } } });
    await assentar();
    const botao = (texto) => pagina.criados.find((e) => e.tag === 'button' && e.textContent === texto), seletor = pagina.criados.find((e) => e.tag === 'input');
    window.confirm = () => true;
    for (const [acao, dados] of [['Salvar', { aviso: 'Mapa salvo.', salvo: CRIADO.id }], ['Apagar mapa', { aviso: 'Mapa apagado: Anel norte.' }]]) {
        seletor.focus();
        seletor.digitar('Anel norte (2)');
        await assentar();
        botao('Editar mapa').emitir('click');
        await assentar();
        pagina.mesa = () => tela(dados);
        const antes = pagina.pedidos.length;
        botao(acao).emitir('click');
        // A janela fechou, a lista foi pedida e ainda não chegou, e a pessoa já foi para o mapa total.
        for (let i = 0; i < 200 && (pagina.um('tv-mapa-novo').open || pagina.pedidos.length === antes); i++) await Promise.resolve();
        assert.deepEqual([pagina.um('tv-mapa-novo').open, pagina.pedidos.slice(antes), visao()], [false, ['mapas'], 'mapa=manual%3A0123456789ab']);
        seletor.focus();
        seletor.digitar('Mapa total');
        await assentar();
        await assentar();
        assert.deepEqual([visao(), seletor.value], ['mapa=total', 'Mapa total'], acao);
    }
    // Escolher um filtro de ligação não é ir para outra visão: o mapa salvo abre.
    botao('Criar mapa').emitir('click');
    await assentar();
    const dialogo = pagina.um('tv-mapa-novo'), caixa = pagina.criados.find((e) => e.tag === 'input' && e.type === 'checkbox' && dialogo.contains(e)), antes = pagina.pedidos.length;
    dialogo.filhos[0].filhos.filter((e) => e.className === 'tv-campo')[0].filhos[1].value = 'Anel norte';
    caixa.checked = true;
    caixa.emitir('change');
    seletor.blur();
    pagina.mesa = () => tela({ aviso: 'Mapa criado.', salvo: CRIADO.id });
    botao('Salvar').emitir('click');
    for (let i = 0; i < 200 && (dialogo.open || pagina.pedidos.length === antes); i++) await Promise.resolve();
    assert.deepEqual([dialogo.open, pagina.pedidos.slice(antes), visao()], [false, ['mapas'], 'mapa=total']);
    botao('Físicas').emitir('click');
    await assentar();
    await assentar();
    assert.equal(visao(), 'mapa=manual%3A0123456789ab&camada=fisica');
});

test('014: o host retirado do Zabbix sai da tela que mostra a vizinhança dele, com aviso, e da lista da busca', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    let existe = true, hora = 0, fora = false;
    const semEle = (r) => ({ ...r, gerado_em: r.gerado_em + (hora += 30), ...(existe ? {} : { nos: r.nos.filter((n) => n.id !== 'host:101'), ligacoes: r.ligacoes.filter((l) => l.a !== 'host:101' && l.b !== 'host:101') }) });
    const pagina = await abrir([TETA], { cfg: { mapa: TETA.id }, responder: (c) => (fora ? { erro: 'agente_fora' }
        : c.get('host') && !existe ? { erro: 'nao_encontrado' } : semEle(c.get('mapa') || c.get('host') ? recorte('x', ['host:101', 'host:102', 'host:111']) : resposta())) });
    await assentar();
    const busca = pagina.criados.find((e) => e.tag === 'input' && /equipamento/.test(e.placeholder)), nome = resposta().nos.find((n) => n.id === 'host:101').nome;
    const oferecidos = () => pagina.criados.filter((e) => e.tag === 'datalist')[1].filhos.map((o) => o.value);
    busca.focus();
    busca.emitir('focus');
    await assentar();
    assert.ok(oferecidos().some((v) => v.includes(nome)));
    busca.digitar(oferecidos().find((v) => v.includes(nome)));
    await assentar();
    assert.match(visao(), /host=101/);
    // Agente fora do ar não é host retirado: o último desenho bom fica (RF-10).
    fora = true;
    t.mock.timers.tick(30000);
    await assentar();
    assert.equal(pagina.cy.getElementById('host:101').length, 1);
    fora = existe = false;
    t.mock.timers.tick(30000);
    await assentar();
    await assentar();
    assert.deepEqual([pagina.cy.getElementById('host:101').length, visao(), busca.value], [0, 'mapa=5', '']);
    assert.equal(pagina.um('tv-selo').textContent, 'O host "' + nome + '" não existe mais, ou saiu da sua permissão.');
    busca.emitir('focus');
    await assentar();
    assert.ok(!oferecidos().some((v) => v.includes(nome)));
    // Ele volta à rede: o aviso deixou de ser verdade.
    existe = true;
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([pagina.cy.getElementById('host:101').length, pagina.um('tv-selo').textContent], [1, '']);

    // O 101 era o único do mapa de onde a pessoa veio, e os dois somem juntos: a página não fica em branco no mapa que acabou.
    const SO = { ...TETA, id: 'tag:0123456789ab', nome: 'SITIO', origem: 'tag', hosts: ['101'] };
    const outra = await abrir([SO], { cfg: { mapa: SO.id }, responder: (c) => ((c.get('host') || c.get('mapa')) && !existe ? { erro: 'nao_encontrado' } : semEle(c.get('host') || c.get('mapa') ? recorte('x', ['host:101']) : resposta())) });
    await assentar();
    const campo = outra.criados.find((e) => e.tag === 'input' && /equipamento/.test(e.placeholder));
    campo.emitir('focus');
    await assentar();
    campo.digitar(outra.criados.filter((e) => e.tag === 'datalist')[1].filhos.map((o) => o.value).find((v) => v.includes(nome)));
    await assentar();
    assert.match(visao(), /host=101/);
    existe = false;
    outra.mapas = [];
    t.mock.timers.tick(30000);
    for (let i = 0; i < 4; i++) await assentar();
    assert.deepEqual([visao(), outra.cy.nodes('[nivel = "no"]').length, outra.um('tv-selo').textContent], ['', 16, 'O mapa "SITIO" não existe mais, ou saiu da sua permissão.']);
});

test('011: soltar um host e o Reorganizar refazem os caminhos na hora e guardam os lugares; os da versão de antes saem do navegador', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([TETA], { cfg: { mapa: 'total' }, guardado: { 'tv-pos:mtotal': '{"host:101":[1,2]}', 'tv-lugar:mtotal': '{"host:101":[1,2]}', 'tv-voz': '1' } });
    await assentar();
    const { cy } = pagina, no = (id) => cy.getElementById('host:' + id), guardados = () => JSON.parse(localStorage.getItem('tv-onde:mtotal'));
    assert.deepEqual(Object.keys(localStorage).sort(), ['tv-onde:mtotal', 'tv-voz']);

    // A pessoa leva o 102 para longe do 101, e depois um terceiro host para o meio da linha dos dois: ela contorna. O lugar guardado é
    // o de depois de soltar, em pixels inteiros. De volta ao lugar dele, a linha fica reta.
    const solta = (n, x, y) => { n.position({ x, y }); n.emit('dragfree'); }, linha = no('101').edgesWith(no('102'))[0], era = { ...no('107').position() };
    solta(no('102'), no('101').position('x') - 6000, no('101').position('y') - 6000);
    assert.equal(linha.data('rota') || null, null);
    solta(no('107'), no('101').position('x') - 3000.4, no('101').position('y') - 3000);
    assert.ok(linha.data('rota').length);
    assert.deepEqual(guardados()['host:107'].slice(0, 2), [no('101').position('x') - 3000, no('101').position('y') - 3000]);
    assert.equal(no('107').position('x'), no('101').position('x') - 3000);   // e na tela também: recarregada, a página parte do mesmo número
    solta(no('107'), era.x, era.y);
    assert.equal(linha.data('rota') || null, null);

    // Solto em cima de outro, vai para um lugar livre, e é esse que fica guardado. A moldura do mapa dele acompanha.
    const moldura = () => cy.nodes('[nivel = "bairro"]').filter((m) => m.data('rotulo') === TETA.nome)[0], larga = moldura().data('l');
    solta(no('111'), no('104').position('x'), no('104').position('y'));
    assert.ok(Math.abs(no('111').position('x') - no('104').position('x')) >= 100 || Math.abs(no('111').position('y') - no('104').position('y')) >= 34);
    assert.deepEqual(guardados()['host:111'].slice(0, 2), [no('111').position('x'), no('111').position('y')]);
    solta(no('111'), no('104').position('x') + 3000, no('104').position('y'));
    assert.ok(moldura().data('l') > larga + 1000);

    // O Reorganizar volta ao primeiro desenho, com os caminhos dele: a linha que contornava o 107 volta a ser reta.
    solta(no('107'), no('101').position('x') - 3000, no('101').position('y') - 3000);
    assert.ok(linha.data('rota'));
    const desenho = (c) => JSON.stringify([c.nodes('[nivel = "no"]').map((n) => [n.id(), n.position()]), c.edges().map((e) => [e.id(), e.data('rota') || null])]);
    pagina.criados.find((e) => e.tag === 'button' && e.textContent === 'Reorganizar').emitir('click');
    const refeito = desenho(cy), outra = await abrir([TETA], { cfg: { mapa: 'total' } });
    await assentar();
    assert.equal(refeito, desenho(outra.cy));
});

test('011: com o ponteiro na linha do organograma o rótulo dela aparece, e some quando ele sai', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([TETA]);
    await assentar();
    const linha = pagina.cy.edges('[camada = "internet"]')[0];
    linha.emit('mouseover');
    assert.ok(linha.hasClass('tv-perto'));   // é a classe que mostra o rótulo (estilo.js)
    linha.emit('mouseout');
    assert.ok(!linha.hasClass('tv-perto'));
});

test('011: os lugares guardados em cada visão, e o mapa que só aparece depois de uma leitura vazia vem enquadrado', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const ciclo = async () => { t.mock.timers.tick(30000); await assentar(); };
    const sem = (...fora) => { const r = resposta(), f = fora.map((n) => 'host:' + n); return { ...r, nos: r.nos.filter((n) => !f.includes(n.id)), ligacoes: r.ligacoes.filter((l) => !f.includes(l.a) && !f.includes(l.b)) }; };
    // O 113 falta em uma leitura em que chega o 109. Em um mapa o lugar dele espera por ele; no total e no livre os outros andam, e não vale mais.
    for (const [mapa, fica] of [['5', true], ['todos', true], ['total', false], ['livre', false]]) {
        const pagina = await abrir([TETA], { cfg: { mapa }, responder: () => sem('109') }), guardados = () => JSON.parse(localStorage.getItem('tv-onde:m' + mapa));
        await assentar();
        assert.ok(guardados()['host:113'], mapa);
        pagina.responder = () => sem('113');
        await ciclo();
        assert.deepEqual([!!guardados()['host:109'], !!guardados()['host:113']], [true, fica], mapa);
        // O Reorganizar começa do zero também no que está guardado, e mostra o mapa inteiro.
        const vistos = enquadrados(pagina);
        pagina.criados.find((e) => e.tag === 'button' && e.textContent === 'Reorganizar').emitir('click');
        assert.deepEqual([!!guardados()['host:113'], vistos], [false, ['tudo']], mapa);
    }

    // A vizinhança aberta a partir do mapa total não tem moldura.
    const vizinhanca = await abrir([TETA], { cfg: { mapa: 'total', host: '104' } });
    await assentar();
    assert.deepEqual([vizinhanca.cy.nodes('[nivel = "bairro"]').length, vizinhanca.cy.nodes('[nivel = "no"]').length > 5], [0, true]);

    // A primeira leitura vem vazia (o agente acabou de subir): o mapa da seguinte é enquadrado, e só o dela.
    const vazia = await abrir([], { responder: () => ({ ...resposta(), nos: [], ligacoes: [] }) });
    await assentar();
    const vistos = enquadrados(vazia);
    vazia.responder = () => resposta();
    await ciclo();
    await ciclo();
    assert.deepEqual(vistos, ['tudo']);

    // De longe, soltar um host ao lado de outro cala o nome que taparia o dele, na hora.
    const longe = await abrir([]);
    await assentar();
    const [a, b] = longe.cy.nodes('[tipo = "host"]').toArray(), calados = () => [a, b].filter((h) => h.data('calado')).length;
    longe.cy.nodes('[nivel = "no"]').forEach((h, i) => h.position({ x: i * 3000, y: 0 }));
    longe.cy.zoom(0.25);
    longe.cy.emit('viewport');
    t.mock.timers.tick(200);
    assert.equal(calados(), 0);
    a.position({ x: b.position('x') + (a.data('l') + b.data('l')) / 2 + 5, y: 0 });
    a.emit('dragfree');
    assert.equal(calados(), 1);
});

test('013, D-03: o Sobre está à vista de todo usuário, com a autoria, a licença, a falta de garantia e o código deste fork', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([]);   // o usuário comum: `super` é falso
    const janela = pagina.um('tv-sobre');
    pagina.um('tv-barra').filhos.find((e) => e.textContent === 'Sobre').emitir('click');
    assert.equal(janela.open, true);
    for (const trecho of ['© 2026 Francisco Cleyson Gonçalves Braz', 'Network Topology for Zabbix', '© 2026 PlaNet Fox / Alexander Fox', 'modificada desde 2026-12-22', 'AGPL-3.0', 'sem nenhuma garantia']) {
        assert.ok(janela.textContent.includes(trecho), trecho);
    }
    assert.deepEqual(pagina.criados.filter((e) => e.tag === 'a' && janela.contains(e)).map((e) => [e.textContent, e.href, e.rel]), [
        ['Francisco Cleyson no GitHub', 'https://github.com/chicoIA', 'noopener noreferrer'],
        ['Código-fonte deste fork', 'https://github.com/chicoIA/zabbix-topologia-viva', 'noopener noreferrer'],
        ['Licença AGPL-3.0', 'https://github.com/chicoIA/zabbix-topologia-viva/blob/main/LICENSE', 'noopener noreferrer'],
        ['Projeto original', 'https://github.com/linuser/zabbix-network-topology', 'noopener noreferrer'],
    ]);
});

test('o tema da página é o que o Zabbix diz no <html>', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    for (const [tema, escuro] of [['light', false], ['dark', true]]) {
        const pagina = await abrir([], { tema });
        assert.equal(pagina.raiz.classList.contains('tv-escuro'), escuro, tema);
    }
});

test('013, RF-08: clicar no equipamento abre o painel dele no lugar do dossiê, e a conversa que se abre fica com ele', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    let topo = respostaTipos();
    const pagina = await abrir([], { responder: () => topo, cfg: { urls: { dados: 'zabbix.php?action=topologia.viva.dados', conversa: 'zabbix.php?action=topologia.viva.conversa' } } });
    pagina.conversar = () => ({ versao: 1, ia: 'nenhum', pode_corrigir: true, pensando: false, mensagens: [], edicao: 0, rascunho: [], marcas: [], acessos: [] });
    await assentar();
    const dossie = pagina.um('tv-dossie'), tocar = (id) => pagina.cy.getElementById(id).emit('tap');
    tocar('host:201');
    assert.equal(dossie.hidden, false);
    // O que o host aberto no mapa mostrava, o tipo dele, as ligações com o nome da tecnologia, e a sessão com quem não é host do mapa.
    ['20.1-RB-POP-MU', '192.0.2.101', 'Roteador MikroTik', 'proxy-tres', 'gre-tunnel1', 'WireGuard', 'LAN-to-LAN', '203.0.113.9', 'ether5']
        .forEach((texto) => assert.ok(dossie.textContent.includes(texto), texto));
    assert.ok(!dossie.textContent.includes('198.51.100.2 '));   // essa já é a ligação com o firewall
    assert.deepEqual(pagina.cy.elements('.tv-aberta').map((e) => e.id()), ['host:201']);
    // Porta caída sem ligação também aparece; quem não tem tipo diz isso, e o que uma pessoa definiu também.
    topo = respostaTipos();
    topo.nos.find((n) => n.id === 'host:214').portas = [{ nome: 'ether9', estado: 'down', vlans: [{ id: 30, interface: 'vlan30', estado: 'down', aninhamento: 'medido' }] }];
    t.mock.timers.tick(30000);
    await assentar();
    tocar('host:214');
    ['ether9✕ caída✕ 30', '30vlan30ether9✕ caída', 'tipo não identificado', 'Não identificada', 'L2VPN'].forEach((texto) => assert.ok(dossie.textContent.includes(texto), texto));
    tocar('host:216');
    assert.ok(dossie.textContent.includes('Switch · tipo definido por uma pessoa'));
    tocar('host:215');
    assert.match(dossie.textContent, /✕ Parou · desde \d\d\/\d\d/);
    // Na leitura seguinte o painel acompanha.
    topo = respostaTipos();
    topo.nos.find((n) => n.id === 'host:215').estado = 'vivo';
    t.mock.timers.tick(30000);
    await assentar();
    assert.ok(dossie.textContent.includes('Respondendo'));
    // Ao abrir a conversa, o host entra como assunto dela, com o mesmo painel lá dentro.
    pagina.criados.find((e) => e.className.includes('tv-abrir-conversa')).emitir('click');
    await assentar();
    const [noAssunto] = pagina.criados.filter((e) => e.className === 'tv-equipamento' && !e.hidden && pagina.um('tv-conversa').contains(e));
    assert.deepEqual([dossie.hidden, noAssunto.textContent.includes('20.6-SWT-SIGMA')], [true, true]);
    // O segmento e o proxy não são equipamento: o clique fecha o que estava aberto.
    pagina.criados.find((e) => e.className.includes('tv-abrir-conversa')).emitir('click');
    tocar('host:201');
    tocar('proxy:3');
    assert.equal(dossie.hidden, true);
});

const COM_CONVERSA = { urls: { dados: 'zabbix.php?action=topologia.viva.dados', conversa: 'zabbix.php?action=topologia.viva.conversa' } };
const SEM_NADA = { versao: 1, ia: 'nenhum', pode_corrigir: true, pensando: false, mensagens: [], edicao: 0, rascunho: [], marcas: [], acessos: [] };

test('013, RF-08: em mapa recortado o painel pede a vizinhança do host a cada leitura, e a ligação de fora leva a ela', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const inteira = respostaTipos(), so = (ids) => ({ ...inteira, nos: inteira.nos.filter((n) => ids.includes(n.id)), ligacoes: inteira.ligacoes.filter((l) => ids.includes(l.a) && ids.includes(l.b)) });
    const daqui = inteira.ligacoes.filter((l) => l.a === 'host:201' || l.b === 'host:201'), perto = so(['host:201', ...daqui.flatMap((l) => [l.a, l.b])]);
    // Outra visão do mesmo equipamento (RD-02): só a rede inteira a mostra.
    inteira.nos.push({ id: 'host:299', tipo: 'host', nome: 'MU-DE-LONGE', ip: '192.0.2.101', estado: 'vivo', portas: [], medido_por: { id: 'proxy:8', nome: 'proxy-oito', estado: 'vivo' } });
    const mapa = so(['host:201', daqui[0].a === 'host:201' ? daqui[0].b : daqui[0].a]), fora = daqui.find((l) => !mapa.ligacoes.includes(l));
    let soltar = [], caiu = false;
    const pagina = await abrir([{ id: 'zabbix:1', nome: 'MU', hosts: ['201'], estado: 'vivo' }], { cfg: { mapa: 'zabbix:1' }, responder: (q) => {
        if (q.get('recurso') === 'vizinhanca') return caiu ? { erro: 'agente_fora' } : new Promise((ok) => { soltar.push(() => ok(perto)); });
        return q.get('mapa') ? { ...mapa } : inteira;
    } });
    await assentar();
    const dossie = pagina.um('tv-dossie'), pedidos = () => pagina.consultas.filter((c) => c.includes('vizinhanca'));
    pagina.cy.getElementById('host:201').emit('tap');
    await assentar();
    assert.match(dossie.textContent, /Pode haver ligações fora deste mapa\. Lendo…/);
    assert.deepEqual(pedidos(), ['recurso=vizinhanca&host=201&saltos=1']);
    soltar.forEach((f) => f());
    await assentar();
    const linhas = () => pagina.criados.filter((e) => e.dataset.chave?.startsWith('lig:') && dossie.contains(e));
    assert.equal(linhas().length, daqui.length);
    assert.doesNotMatch(dossie.textContent, /Lendo/);
    assert.match(linhas().find((e) => e.dataset.chave === fora.id).textContent, /fora deste mapa/);
    assert.match(dossie.textContent, /MU-DE-LONGEproxy-oito, no ar/);
    // A leitura seguinte pede de novo, uma vez; sem resposta, fica o que se sabia, e o painel o diz.
    caiu = true;
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([pedidos().length, linhas().length, /não vieram/.test(dossie.textContent)], [2, daqui.length, true]);
    // A ligação que não está desenhada: a página vai para a vizinhança do host, e a abre.
    caiu = false;
    soltar = [];
    linhas().find((e) => e.dataset.chave === fora.id).emitir('click');
    await assentar();
    soltar.forEach((f) => f());
    await assentar();
    assert.deepEqual([visao(), pagina.cy.elements('.tv-aberta').map((e) => e.id()), dossie.atributos['aria-label']], ['mapa=zabbix%3A1&host=201&saltos=1', [fora.id], 'Dossiê da ligação']);
    // Ali o host está no meio, com todas as ligações: o painel não pede nada, e não oferece ir para onde já se está.
    const antes = pedidos().length;
    pagina.cy.getElementById('host:201').emit('tap');
    assert.deepEqual([pedidos().length, dossie.textContent.includes('Ver vizinhança'), linhas().length], [antes, false, daqui.length]);
});

test('013, RF-08: a ligação da lista abre no lugar do painel, com o foco, e as portas repetidas saem por extenso', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const topo = respostaTipos(), no = topo.nos.find((n) => n.id === 'host:214');
    no.portas = [{ nome: 'sem porta', estado: 'desconhecido', vlans: Array.from({ length: 12 }, (_, i) => ({ id: 40 - i, interface: 'vlan' + (40 - i), estado: i === 3 ? 'down' : 'up', aninhamento: 'inferido' })) },
        ...Array.from({ length: 300 }, (_, i) => ({ nome: 'GigabitEthernet0/0/' + (i + 1), estado: i ? 'up' : 'down', descricao: i ? '' : 'SUBIDA FICTICIA', vlans: [] }))];
    const pagina = await abrir([], { responder: () => topo });
    await assentar();
    const dossie = pagina.um('tv-dossie');
    pagina.cy.getElementById('host:214').emit('tap');
    assert.match(dossie.textContent, /Portas301 · 1 caídaPortaEstadoVLANsGE0\/0\/1SUBIDA FICTICIA✕ caída–GE0\/0\/2ativa–GE0\/0\/3/);   // em ordem de número
    assert.match(dossie.textContent, /sem porta–✕ 37, 40, 39, 38, 36, 35, 34, 33 e mais 4VLANs12 · 1 caída29, 30, 31/);   // a caída não some na conta
    // Refeito por uma leitura, o foco e a lista aberta ficam.
    const botoes = () => pagina.criados.filter((e) => e.dataset.chave?.startsWith('lig:') && dossie.contains(e)), detalhes = () => pagina.criados.findLast((e) => e.tag === 'details' && dossie.contains(e));
    const l = botoes()[0].dataset.chave;
    detalhes().open = true;
    detalhes().emitir('toggle');
    botoes()[0].focus();
    no.portas[1].estado = 'up';
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([document.activeElement === botoes()[0], detalhes().open, /caída/.test(dossie.textContent.split('VLANs12')[0])], [true, true, false]);
    const vistos = enquadrados(pagina);
    botoes()[0].emitir('click');
    assert.deepEqual([pagina.cy.elements('.tv-aberta').map((e) => e.id()), vistos.at(-1), document.activeElement === dossie], [[l], [l], true]);
    // O Esc fecha o painel com o foco nele, no corpo da página, depois de um clique no mapa, ou em um botão da barra, depois de fechar a
    // lista. Com o foco em um campo da barra, ou com um balão ou um diálogo aberto, ele é de outro.
    const esc = () => { document.dispatchEvent(Object.assign(new Event('keydown'), { key: 'Escape' })); return dossie.hidden; };
    pagina.um('tv-busca').focus();
    assert.equal(esc(), false);
    document.activeElement = null;
    pagina.raiz.querySelector = () => pagina.um('tv-lista');
    assert.equal(esc(), false);
    pagina.raiz.querySelector = () => null;
    assert.equal(esc(), true);
    pagina.cy.getElementById(l).emit('tap');
    dossie.focus();
    assert.deepEqual([dossie.hidden, esc()], [false, true]);
    pagina.cy.getElementById(l).emit('tap');
    pagina.um('tv-abre').focus();
    assert.deepEqual([dossie.hidden, esc()], [false, true]);
});

test('013, RF-08: Ajustar tipo só para quem corrige, e a conversa vai para a lista de tipos do host', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    for (const pode of [false, true]) {
        const pagina = await abrir([], { responder: () => respostaTipos(), cfg: COM_CONVERSA });
        pagina.conversar = ({ assunto }) => ({ ...SEM_NADA, pode_corrigir: pode, assunto: assunto ? { ...assunto, tipo: 'roteador', tipos: ['roteador', 'switch'] } : null });
        await assentar();
        t.mock.timers.tick(30000);
        await assentar();
        pagina.cy.getElementById('host:201').emit('tap');
        const ajustar = () => pagina.criados.findLast((e) => e.dataset.chave === 'ajustar' && [pagina.um('tv-dossie'), pagina.um('tv-conversa')].some((x) => !x.hidden && x.contains(e)));
        assert.equal(!!ajustar(), pode);
        if (!pode) continue;
        ajustar().emitir('click');
        await assentar();
        assert.deepEqual([pagina.falas.at(-1).assunto, document.activeElement.tag, ajustar()], [{ host: '201' }, 'select', undefined]);
        assert.ok(pagina.um('tv-conversa').textContent.includes('Sessões OSPF sem ligação no mapa1'));
    }
});

test('013, RF-07: as interrupções são uma linha na barra, com a contagem e a última; sem nenhuma, a barra só diz isso', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 1800000000000 });
    const topo = respostaTipos();
    topo.nos.find((n) => n.id === 'host:215').desde = 1800000000 - 240;
    const pagina = await abrir([], { responder: () => topo }), linha = pagina.um('tv-interrupcoes'), lista = pagina.um('tv-lista');
    assert.equal(linha.hidden, true);   // antes da primeira leitura, não se sabe
    await assentar();
    const total = lista.filhos[1].filhos.length, anuncio = pagina.um('tv-so-leitor');
    assert.equal(linha.textContent, `✕ ${total} interrupçõesa última há 4 min`);
    assert.deepEqual([linha.atributos.popovertarget, lista.atributos.popover, anuncio.textContent], [lista.id, 'auto', total + ' interrupções']);
    assert.match(interrupcao(pagina, 'SAMPI').textContent, /parou.*há 4 min$/);
    // As horas andam, também sem leitura nova, e o foco e o anúncio ficam.
    interrupcao(pagina, 'SAMPI').focus();
    pagina.responder = () => ({ erro: 'agente_fora' });
    t.mock.timers.tick(30000);
    await assentar();
    t.mock.timers.tick(30000);
    await assentar();
    assert.match(linha.textContent, /a última há 5 min$/);
    assert.deepEqual([document.activeElement === interrupcao(pagina, 'SAMPI'), anuncio.textContent], [true, total + ' interrupções']);
    // O ponto vai para o meio do que a lista deixa livre. Se sobra pouco, ela fecha, e ele vai para o meio do mapa.
    pagina.cy.width = () => 1260;
    pagina.cy.height = () => 700;
    const meio = () => { const b = pagina.cy.getElementById('host:215').union(pagina.cy.edges('[?epicentro]').filter((e) => e.connectedNodes().some((n) => n.id() === 'host:215'))).renderedBoundingBox(); return Math.round((b.x1 + b.x2) / 2); };
    lista.getBoundingClientRect = () => ({ top: 60, left: 568 });
    interrupcao(pagina, 'SAMPI').emitir('click');
    assert.deepEqual([lista.fechado, meio()], [undefined, 284]);
    const vistos = enquadrados(pagina);
    lista.getBoundingClientRect = () => ({ top: 60, left: 270 });
    interrupcao(pagina, 'SAMPI').emitir('click');
    assert.deepEqual([lista.fechado, vistos.length], [true, 1]);
    pagina.responder = () => ({ ...topo, nos: topo.nos.map((n) => ({ ...n, estado: 'vivo' })), ligacoes: topo.ligacoes.map((l) => ({ ...l, estado: 'vivo', epicentro: false })) });
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([linha.textContent, linha.hidden, linha.classList.contains('tv-calma'), lista.textContent, document.activeElement === linha], ['Sem interrupções', false, true, 'Sem interrupções agora.', true]);
});

test('013, RF-08: na visão agrupada não há desenho, e o painel do equipamento dentro da conversa segue as leituras', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const topo = respostaTipos(), TORRE = { id: 'zabbix:1', nome: 'TORRE', hosts: ['201'], estado: 'vivo' };
    topo.nos.push(...Array.from({ length: 400 }, (_, i) => ({ id: 'host:9' + i, tipo: 'host', nome: 'F-' + i, estado: 'vivo', portas: [] })));
    const pagina = await abrir([TORRE], { responder: () => topo, cfg: { mapa: TORRE.id, urls: { dados: 'zabbix.php?action=topologia.viva.dados', conversa: 'zabbix.php?action=topologia.viva.conversa' } } });
    pagina.conversar = () => ({ versao: 1, ia: 'nenhum', pode_corrigir: true, pensando: false, mensagens: [], edicao: 0, rascunho: [], marcas: [], acessos: [] });
    await assentar();
    pagina.um('tv-abrir-conversa').emitir('click');
    pagina.cy.getElementById('host:201').emit('tap');
    pagina.criados.find((e) => e.tag === 'input').digitar('Todos os mapas');
    await assentar();
    const painel = () => pagina.criados.find((e) => e.className === 'tv-equipamento' && !e.hidden && pagina.um('tv-conversa').contains(e)).textContent;
    assert.deepEqual([pagina.um('tv-grupos').hidden, pagina.cy.nodes().length, painel().includes('Respondendo')], [false, 0, true]);
    topo.nos.find((n) => n.id === 'host:201').estado = 'queda';
    t.mock.timers.tick(30000);
    await assentar();
    assert.ok(painel().includes('✕ Parou'), painel().slice(0, 80));
    assert.deepEqual(pagina.falas.at(-1).assunto, { host: '201' });   // sem desenho, o assunto fica
});

test('013, RF-05: o filtro lista os oito, e cada valor vale na URL, também os de antes', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([], { responder: () => respostaTipos() });
    await assentar();
    const botoes = pagina.um('tv-filtros').filhos, ligado = () => botoes.filter((b) => b.atributos['aria-pressed'] === 'true').map((b) => b.dataset.filtro);
    assert.deepEqual(botoes.map((b) => [b.dataset.filtro, b.textContent]), [['todas', 'Todas'], ['fisica', 'Físicas'], ['vpn', 'VPN'], ['l2vpn', 'L2VPN'],
        ['virtual', 'Virtuais'], ['nao_identificada', 'Não identificadas'], ['udp', 'UDP'], ['tcp', 'TCP']]);
    assert.deepEqual(ligado(), ['todas']);
    filtrar(pagina, 'nao_identificada');
    assert.deepEqual([visao(), ligado(), pagina.cy.edges('.tv-escolhida').length], ['camada=nao_identificada', ['nao_identificada'], 1]);
    filtrar(pagina, 'todas');
    assert.deepEqual([visao(), ligado(), pagina.cy.edges('.tv-escolhida, .tv-resto').length], ['', ['todas'], 0]);
    // O endereço copiado abre no mesmo filtro, também com um valor de antes da 013. O que não é filtro abre em Todas.
    for (const [camada, quer] of [['virtual', 'virtual'], ['l2vpn', 'l2vpn'], ['xx', 'todas'], ['__proto__', 'todas'], ['', 'todas']]) {
        const outra = await abrir([], { responder: () => respostaTipos(), endereco: '&camada=' + camada });
        await assentar();
        const ligados = outra.um('tv-filtros').filhos.filter((b) => b.atributos['aria-pressed'] === 'true').map((b) => b.dataset.filtro);
        assert.deepEqual([ligados, outra.cy.edges('.tv-escolhida').length > 0], [[quer], quer !== 'todas'], camada);
    }
});

test('013, RF-06: em um mapa recortado, a L2VPN que parece a única ligação do vizinho não aparece; a do host aberto na vizinhança, sim', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const topo = respostaTipos(), L2 = topo.ligacoes.find((l) => l.tecnologia === 'l2vpn'), so = { ...topo, nos: topo.nos.filter((n) => [L2.a, L2.b].includes(n.id)), ligacoes: [L2] };
    const some = async (cfg) => { const pagina = await abrir([{ id: '5', nome: 'RECORTE', hosts: [], estado: 'vivo' }], { responder: () => so, cfg }); await assentar(); return pagina.cy.getElementById(L2.id).hasClass('tv-fora'); };
    assert.deepEqual([await some({ mapa: 'livre' }), await some({ mapa: '5' }), await some({ host: L2.a.slice(5) })], [false, true, false]);
});

test('013, RF-11: em mapa recortado, o estado de quem está fora dele é o de agora, e o Assunto não volta ao que a página leu antes', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const base = respostaTipos(), L = base.ligacoes.find((l) => l.tecnologia === 'dwdm'), fora = base.ligacoes.find((l) => ![l.a, l.b].some((id) => [L.a, L.b].includes(id)));
    let agora = 1800000000, caida = false;
    const rede = () => ({ ...base, gerado_em: agora, nos: base.nos.map((n) => (n.id === L.a ? { ...n, estado: caida ? 'queda' : 'vivo' } : n)), ligacoes: base.ligacoes.map((l) => (l.id === L.id ? { ...l, estado: caida ? 'queda' : 'vivo', epicentro: caida } : l)) });
    const so = (ids) => ({ ...rede(), nos: rede().nos.filter((n) => ids.includes(n.id)), ligacoes: rede().ligacoes.filter((l) => ids.includes(l.a) && ids.includes(l.b)) });
    const mapas = [{ id: '1', nome: 'UM', hosts: [], estado: 'vivo' }, { id: '2', nome: 'DOIS', hosts: [], estado: 'vivo' }];
    const responder = (q) => ({ 1: so([L.a, L.b]), 2: so([fora.a, fora.b]) }[q.get('mapa')] || rede());
    const pagina = await abrir(mapas, { responder, cfg: COM_CONVERSA });
    pagina.conversar = () => SEM_NADA;
    await assentar();
    const ir = async (nome) => { pagina.criados.find((e) => e.tag === 'input').digitar(nome + ' (0)'); await assentar(); }, passar = async () => { agora += 30; t.mock.timers.tick(30000); await assentar(); };
    const daRede = () => pagina.consultas.filter((c) => c === 'recurso=topologia').length;
    await ir('UM');
    pagina.um('tv-abrir-conversa').emitir('click');
    pagina.cy.getElementById(L.id).emit('tap');
    const cartao = () => pagina.um('tv-cartao').textContent;
    caida = true;
    await passar();
    assert.match(cartao(), /✂ caiu/);
    await ir('DOIS');   // que não tem a ligação: fica o que se sabia dela, e não o que a rede inteira dizia antes
    await passar();
    assert.match(cartao(), /✂ caiu/);
    // A mesa pede a rede inteira a cada cartão: só vai buscá-la quando o mapa já leu coisa mais nova.
    const antes = daRede();
    await window.TVMapa.rede();
    assert.deepEqual([window.TVMapa.traco(L.a, L.b).largura, daRede()], [3.4, antes + 1]);
    await window.TVMapa.rede();
    assert.equal(daRede(), antes + 1);
    caida = false;
    await passar();
    await window.TVMapa.rede();
    assert.equal(window.TVMapa.traco(L.a, L.b).largura, 1.7);
});

test('013, RF-06: a L2VPN do equipamento clicado aparece, some quando ele fecha, e o filtro dela avisa que ainda não há coleta', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    let topo = respostaTipos();
    const pagina = await abrir([], { responder: () => topo }), L2 = 'lig:7b505869fccc';
    await assentar();
    const some = () => pagina.cy.getElementById(L2).hasClass('tv-fora'), nota = pagina.um('tv-nota-do-filtro');
    assert.deepEqual([some(), nota.hidden], [true, true]);
    pagina.cy.getElementById('host:204').emit('tap');
    assert.equal(some(), false);
    pagina.cy.emit('tap');
    assert.equal(some(), true);
    // A que há foi uma pessoa que disse que é: a coleta continua faltando.
    filtrar(pagina, 'l2vpn');
    assert.deepEqual([some(), nota.hidden, nota.textContent.includes('não há coleta de L2VPN')], [false, false, true]);
    topo = respostaTipos();
    delete topo.ligacoes.find((l) => l.id === L2).definido;   // como virá da coleta
    t.mock.timers.tick(30000);
    await assentar();
    assert.equal(nota.hidden, true);
    // Filtro sem ligação nenhuma também diz isso, em vez de só apagar o mapa.
    topo.ligacoes = topo.ligacoes.filter((l) => l.camada === 'fisica');
    filtrar(pagina, 'vpn');
    t.mock.timers.tick(30000);
    await assentar();
    assert.equal(nota.textContent, 'Nenhuma ligação deste filtro neste mapa.');
});

test('013, RF-12, RF-15: o dossiê diz a tecnologia, de onde ela veio e onde liga a não identificada, e o Ajustar abre a conversa com ela', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const urls = { dados: 'zabbix.php?action=topologia.viva.dados', conversa: 'zabbix.php?action=topologia.viva.conversa' };
    for (const pode of [true, false]) {
        const pagina = await abrir([], { responder: () => respostaTipos(), cfg: { urls } });
        pagina.conversar = () => ({ versao: 1, ia: 'nenhum', pode_corrigir: pode, pensando: false, mensagens: [], edicao: 0, rascunho: [], marcas: [], acessos: [] });
        await assentar();
        t.mock.timers.tick(30000);   // a primeira consulta da conversa saiu antes de haver quem respondesse
        await assentar();
        const dossie = pagina.um('tv-dossie'), tocar = (id) => { pagina.cy.getElementById(id).emit('tap'); return dossie.textContent; };
        const ajustar = () => pagina.criados.filter((e) => e.className.includes('tv-ajustar') && dossie.contains(e))[0];
        assert.match(tocar('lig:45897e38a92d'), /TipoVPNTecnologiaWireGuard · pela interface/);
        assert.match(tocar('lig:d22d97b225c7'), /TipoFísicaTecnologiaDWDM · pela descrição da porta/);
        assert.match(tocar('lig:0f3a49fae16a'), /TipoFísicaTecnologiaCabo · definida por uma pessoa/);
        assert.match(tocar('lig:0aaa347d7621'), /Estado✂ caiu · epicentro · desde \d\d\/\d\d/);
        assert.equal(!!ajustar(), pode);
        tocar('lig:1634004e5019');   // a de gerência não se ajusta: não é ligação entre dois hosts
        assert.equal(ajustar(), undefined);
        assert.match(tocar('lig:25e110609be6'), /Vizinhança não identificada: liga em 20\.3-RB-XI \(198\.51\.100\.13, interface não conhecida\) e em CAIXA-DIGAMA/);
        assert.equal(!!ajustar(), pode);   // quem não corrige não vê o botão
        if (!pode) continue;
        ajustar().emitir('click');
        await assentar();
        assert.deepEqual([dossie.hidden, pagina.falas.at(-1).assunto], [true, { ligacao: 'lig:25e110609be6' }]);
    }
});

test('013, RF-03: a legenda se recolhe com um painel aberto e volta depois, e a escolha da pessoa fica guardada', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([], { responder: () => respostaTipos() });
    await assentar();
    const legenda = pagina.um('tv-legenda'), [titulo] = legenda.filhos, linhas = () => pagina.criados.filter((e) => e.className === 'tv-legenda-linha' && !e.hidden).map((e) => e.textContent);
    assert.equal(legenda.open, true);
    assert.deepEqual(['Física', 'Física por DWDM', 'Vizinhança não identificada', 'Outra virtual', '≠ Em conflito', 'Presumida, em qualquer tipo', 'Sem tipo definido'].filter((x) => !linhas().includes(x)), []);
    assert.equal(linhas().includes('Fora do filtro'), false);
    filtrar(pagina, 'udp');
    assert.equal(linhas().includes('Fora do filtro'), true);
    pagina.cy.getElementById('host:204').emit('tap');
    assert.equal(legenda.open, false);
    pagina.cy.emit('tap');
    assert.equal(legenda.open, true);
    titulo.emitir('click');   // o navegador fecha logo depois
    assert.equal(localStorage.getItem('tv-legenda'), 'fechada');
    const outra = await abrir([], { guardado: { 'tv-legenda': 'fechada' } });
    await assentar();
    assert.equal(outra.um('tv-legenda').open, false);
});

test('013, RF-17: o diálogo do agente tem lugar para os grupos que corrigem, e só fala deles quando o módulo os manda', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([], { cfg: { super: true, urls: { dados: 'zabbix.php?action=topologia.viva.dados', config: 'zabbix.php?action=topologia.viva.config' }, csrf: { config: 'ficha' } } });
    await assentar();
    const clicar = async (texto) => { pagina.criados.filter((e) => e.tag === 'button' && e.textContent === texto).at(-1).emitir('click'); await assentar(); };
    const lista = pagina.um('tv-quem-corrige'), salvo = { ok: true, saude: { hosts: 14, idade_s: 2 } }, atual = { url: 'http://agente:8090', tem_token: true };
    // Módulo que ainda não manda a lista: nada aparece, e o Salvar não diz nada sobre ela.
    pagina.config = (gravar) => (gravar ? salvo : atual);
    await clicar('Agente');
    await clicar('Salvar');
    assert.deepEqual([lista.hidden, 'grupos' in pagina.gravados[0]], [true, false]);
    pagina.config = (gravar) => (gravar ? salvo : { ...atual, grupos: [{ id: '7', nome: 'Operação', marcado: true }, { id: '9', nome: 'Plantão', marcado: false }] });
    await clicar('Agente');
    const caixas = () => pagina.criados.filter((e) => e.type === 'checkbox' && lista.contains(e));
    assert.deepEqual([lista.hidden, caixas().map((c) => [c.value, c.checked])], [false, [['7', true], ['9', false]]]);
    assert.match(lista.textContent, /Operação.*Plantão/);
    assert.match(lista.textContent, /papel de usuário/);   // estar no grupo não abre a página
    caixas()[1].checked = true;
    await clicar('Salvar');
    caixas().forEach((c) => { c.checked = false; });
    await clicar('Salvar');
    assert.deepEqual(pagina.gravados.slice(1).map((g) => g.grupos), ['7,9', '']);   // vazio é nenhum
});

const DE_GUARDAR = { super: true, urls: { dados: 'zabbix.php?action=topologia.viva.dados', guardar: 'zabbix.php?action=topologia.viva.guardar' }, csrf: { guardar: 'ficha' } };
/** Os botões da página com este texto que estão à vista. */
const aVista = (pagina, texto) => pagina.criados.filter((e) => e.tag === 'button' && e.textContent === texto && !e.hidden);

test('018, RD-39: o padrão vale para quem abre, mesmo com lugar guardado; depois a pessoa arrasta e volta, e um padrão novo vale de novo', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const ciclo = async () => { t.mock.timers.tick(30000); await assentar(); };
    const ids = resposta().nos.map((n) => n.id), em = (dx) => Object.fromEntries(ids.map((id, i) => [id, [dx + i * 500, i % 2 ? 900 : 0]]));
    let aberto = '';   // como no agente, o padrão é de um mapa só: pedido por outro id, não vem
    const com = (carimbo, dx) => (consulta) => ({ ...resposta(), ...((consulta.get('mapa') || 'todos') === aberto ? { padrao: { em: carimbo, lugares: em(dx) } } : {}) });
    for (const mapa of ['todos', '5', 'total', 'livre']) {
        aberto = mapa;
        const guardado = { ['tv-onde:m' + mapa]: JSON.stringify({ 'host:101': [-7000, -7000] }) };
        const pagina = await abrir([TETA], { cfg: { mapa }, guardado, responder: com(100, 0) }), onde = (id) => { const p = pagina.cy.getElementById(id).position(); return [p.x, p.y]; };
        await assentar();
        ids.forEach((id) => assert.deepEqual(onde(id), em(0)[id], mapa + ' ' + id));

        // Arrastou: vale só neste navegador, e a leitura seguinte, com o mesmo padrão, não desfaz.
        const n = pagina.cy.getElementById('host:101');
        n.position({ x: -9000, y: -9000 });
        n.emit('dragfree');
        await ciclo();
        assert.deepEqual(onde('host:101'), [-9000, -9000], mapa);
        aVista(pagina, 'Voltar à posição padrão')[0].emitir('click');
        assert.deepEqual([onde('host:101'), pagina.cy.nodes('[nivel = "no"]').length], [em(0)['host:101'], ids.length], mapa);

        // Outro padrão, salvo por alguém: vale na leitura seguinte, e o mapa vem enquadrado.
        n.position({ x: -9000, y: -9000 });
        const vistos = enquadrados(pagina);
        pagina.responder = com(200, 40);
        await ciclo();
        ids.forEach((id) => assert.deepEqual(onde(id), em(40)[id], mapa + ' ' + id));
        assert.deepEqual(vistos, ['tudo'], mapa);

        // Recarregada, a página não volta ao padrão que já seguiu: fica o que a pessoa arrastou.
        const de = pagina.cy.getElementById('host:101');
        de.position({ x: -9000, y: -9000 });
        de.emit('dragfree');
        const outra = await abrir([TETA], { cfg: { mapa }, guardado: { ...localStorage }, responder: com(200, 40) });
        await assentar();
        assert.deepEqual(outra.cy.getElementById('host:101').position(), { x: -9000, y: -9000 }, mapa);
        // O padrão removido não mexe em quem está com o desenho aberto.
        outra.responder = () => resposta();
        await ciclo();
        assert.deepEqual([outra.cy.getElementById('host:101').position(), aVista(outra, 'Voltar à posição padrão').length], [{ x: -9000, y: -9000 }, 0], mapa);
    }
    // A vizinhança de um host não tem padrão, nem o anúncio dele.
    const vizinhanca = await abrir([TETA], { cfg: { host: '104', ...DE_GUARDAR }, responder: com(100, 0) });
    await assentar();
    assert.deepEqual([aVista(vizinhanca, 'Voltar à posição padrão').length, aVista(vizinhanca, 'Salvar posição como padrão').length], [0, 0]);
});

test('018, RD-39: o Super Admin salva o desenho como padrão e o remove; os outros nem veem o botão', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const comum = await abrir([TETA], { cfg: { mapa: 'total' } });
    await assentar();
    assert.deepEqual([aVista(comum, 'Salvar posição como padrão').length, aVista(comum, 'Cópia de segurança').length], [0, 0]);

    let carimbo = 0, lugares = null;
    const pagina = await abrir([TETA], { cfg: { mapa: 'total', ...DE_GUARDAR }, responder: () => ({ ...resposta(), ...(carimbo ? { padrao: { em: carimbo, nome: 'Ana <b>', lugares } } : {}) }) });
    const clicar = async (texto) => { aVista(pagina, texto).at(-1).emitir('click'); await assentar(); }, dito = () => pagina.criados.find((e) => e.className === 'tv-dialogo tv-guardar').textContent;
    pagina.guardar = (p) => { const c = JSON.parse(p.corpo); lugares = c.lugares; carimbo = lugares ? carimbo + 7 : 0; return { em: carimbo }; };
    await assentar();
    const n = pagina.cy.getElementById('host:101');
    n.position({ x: -9000, y: -9000 });
    n.emit('dragfree');
    await clicar('Salvar posição como padrão');
    assert.match(dito(), /“Mapa total”.*ainda não tem posição padrão/);
    assert.equal(aVista(pagina, 'Remover o padrão').length, 0);
    await clicar('Salvar como padrão');
    const { corpo, ...resto } = pagina.guardados[0];
    assert.deepEqual([resto, JSON.parse(corpo).mapa, JSON.parse(corpo).lugares['host:101'].slice(0, 2), Object.keys(JSON.parse(corpo).lugares).length],
        [{ o_que: 'posicao', nt_csrf: 'ficha' }, 'total', [-9000, -9000], resposta().nos.length]);
    assert.match(dito(), /salvo por você.*Salvo: 1\d equipamentos/);
    assert.equal(n.removed(), false);   // quem salvou não vê o mapa se refazer
    t.mock.timers.tick(30000);
    await assentar();
    assert.equal(n.removed(), false);
    await clicar('Salvar posição como padrão');
    assert.match(dito(), /salvo por Ana <b> em/);
    await clicar('Remover o padrão');
    assert.equal(JSON.parse(pagina.guardados[1].corpo).lugares, null);
    assert.deepEqual([aVista(pagina, 'Voltar à posição padrão').length, n.removed()], [0, false]);
    pagina.guardar = () => ({ erro: 'pedido_invalido', detalhe: 'O agente é de uma versão anterior à do módulo: atualize o agente.' });
    await clicar('Salvar como padrão');
    assert.match(dito(), /Falhou: O agente é de uma versão anterior/);
    assert.equal(aVista(pagina, 'Voltar à posição padrão').length, 0);
});

test('018, RD-40: a cópia é baixada e, na volta, mostra o que traz antes de trocar tudo', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([TETA], { cfg: DE_GUARDAR });
    await assentar();
    const clicar = async (texto) => { aVista(pagina, texto).at(-1).emitir('click'); await assentar(); }, janela = pagina.criados.filter((e) => e.className === 'tv-dialogo tv-guardar')[1];
    pagina.guardar = () => ({ criada_em: 1798570000, copia: '{"proxies":{}}' });
    await clicar('Cópia de segurança');
    const antes = pagina.criados.length;
    Elemento.prototype.click = function () { pagina.baixou = this.download; };
    await clicar('Baixar cópia');
    delete Elemento.prototype.click;
    assert.deepEqual([pagina.baixou, pagina.guardados, pagina.criados.length], ['topologia-viva-2026-12-29.json', [null], antes + 1]);

    const resumo = { criada_em: 1798570000, equipamentos: 10, achados: 8, de_fora: 3, correcoes: 1, definicoes: 2, mapas: 0, posicoes: 1 };
    const campo = pagina.criados.find((e) => e.type === 'file'), escolher = async (...arquivos) => { campo.files = arquivos; campo.emitir('change'); await assentar(); await assentar(); };
    const arquivo = (texto, size = 10) => ({ size, text: async () => texto });
    pagina.guardar = (p) => (p.confirmar ? { resumo, restaurada: true } : { resumo });
    await escolher(arquivo('{"a":1}'));
    assert.match(janela.textContent, /1 correção valendo, 2 tipos e itens definidos, 0 mapas criados, 1 posição padrão\..*8 dos 10 equipamentos citados.*Fora da troca: 3 registros que citam/);
    assert.deepEqual(pagina.guardados.at(-1), { o_que: 'copia', corpo: '{"a":1}', nt_csrf: 'ficha' });
    const lidos = pagina.pedidos.length;
    await clicar('Restaurar');
    assert.deepEqual(pagina.guardados.at(-1), { o_que: 'copia', corpo: '{"a":1}', confirmar: '1', nt_csrf: 'ficha' });
    assert.match(janela.textContent, /Restaurada\./);
    assert.ok(pagina.pedidos.length > lidos);   // o mapa é buscado de novo
    assert.equal(aVista(pagina, 'Restaurar').length, 0);

    // Arquivo que o agente recusa, grande demais ou trocado no meio: nada para restaurar.
    pagina.guardar = () => ({ erro: 'pedido_invalido', detalhe: 'Este arquivo não é uma cópia da Topologia Viva.' });
    await escolher(arquivo('x'));
    assert.match(janela.textContent, /Falhou: Este arquivo não é uma cópia/);
    const mandados = pagina.guardados.length;
    await escolher(arquivo('x', 13 * 1024 * 1024));
    assert.deepEqual([pagina.guardados.length, aVista(pagina, 'Restaurar').length], [mandados, 0]);
    assert.deepEqual(dizerResumo({ ...resumo, achados: 10, de_fora: 0 })[1], 'Todos os equipamentos citados existem neste Zabbix.');
    assert.match(dizerResumo({ ...resumo, de_fora: 0 })[1], /dos outros fica de fora\.$/);
    assert.equal(dizerResumo({ ...resumo, equipamentos: 0, achados: 0, de_fora: 0 }).length, 2);
});

// Da revisão da 018: cada um falhava antes do conserto.
const onde = (pagina, id) => { const p = pagina.cy.getElementById(id).position(); return [p.x, p.y]; };
const arrastar = (pagina, id, x, y) => { const n = pagina.cy.getElementById(id); n.position({ x, y }); n.emit('dragfree'); };
const emGrade = (nos, dx = 0) => Object.fromEntries(nos.map((n, i) => [n.id, [dx + (i % 40) * 400, Math.floor(i / 40) * 400]]));

test('018, RD-39: cem equipamentos novos desde que o padrão foi salvo não o desfazem', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const um = resposta().nos.find((n) => n.tipo === 'host'), nos = Array.from({ length: 400 }, (_, i) => ({ ...um, id: 'host:' + (1000 + i), nome: 'SWT-' + i }));
    const lugares = emGrade(nos.slice(0, 280));
    const pagina = await abrir([], { cfg: { mapa: 'total' }, responder: () => ({ ...resposta(), nos, ligacoes: [], padrao: { em: 1, lugares } }) });
    await assentar();
    const fora = Object.keys(lugares).filter((id) => String(onde(pagina, id)) !== String(lugares[id]));
    assert.deepEqual([fora.length, pagina.cy.nodes('[nivel = "no"]').length], [0, 400]);
});

test('018, RD-39: com o mapa em duas abas, as duas seguem o padrão novo, e fica o que se arrumou depois dele', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const { nos } = resposta(), ciclo = async () => { t.mock.timers.tick(30000); await assentar(); };
    let em = 100;
    const responder = () => ({ ...resposta(), padrao: { em, lugares: emGrade(nos, em) } }), a = await abrir([TETA], { cfg: { mapa: 'total' }, responder });
    await assentar();
    const b = await abrir([TETA], { cfg: { mapa: 'total' }, guardado: { ...localStorage }, responder });   // daqui em diante, o mesmo navegador para as duas
    await assentar();
    em = 200;
    await ciclo();
    assert.deepEqual([onde(a, 'host:102'), onde(b, 'host:102')], [emGrade(nos, 200)['host:102'], emGrade(nos, 200)['host:102']]);
    // Outra aba já seguiu o 300 e arrumou um host: esta, ao segui-lo, começa do que ela deixou, e o arrasto daqui não o apaga.
    em = 300;
    localStorage.setItem('tv-onde:mtotal', JSON.stringify({ '': 300, ...emGrade(nos, 300), 'host:101': [-9000, -9000] }));
    await ciclo();
    arrastar(b, 'host:103', -5000, -5000);
    const c = await abrir([TETA], { cfg: { mapa: 'total' }, guardado: { ...localStorage }, responder });
    await assentar();
    assert.deepEqual(['host:101', 'host:102', 'host:103'].map((id) => onde(c, id)), [[-9000, -9000], emGrade(nos, 300)['host:102'], [-5000, -5000]]);
});

test('018, RD-39: a janela salva o desenho que estava à vista quando ela abriu, e não o que entrou embaixo dela', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const { nos } = resposta();
    let padrao;
    const pagina = await abrir([TETA], { cfg: { mapa: 'total', ...DE_GUARDAR }, responder: () => ({ ...resposta(), ...(padrao ? { padrao } : {}) }) });
    await assentar();
    arrastar(pagina, 'host:101', -9000, -9000);
    aVista(pagina, 'Salvar posição como padrão')[0].emitir('click');
    padrao = { em: 50, nome: 'Bia', lugares: emGrade(nos) };   // outro Super Admin salvou o dele com a janela aberta
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual(onde(pagina, 'host:101'), emGrade(nos)['host:101']);
    pagina.guardar = (p) => { padrao = { em: 60, nome: 'Ana', lugares: JSON.parse(p.corpo).lugares }; return { em: 60 }; };
    aVista(pagina, 'Salvar como padrão')[0].emitir('click');
    await assentar();
    await assentar();
    assert.deepEqual([padrao.lugares['host:101'].slice(0, 2), onde(pagina, 'host:101')], [[-9000, -9000], [-9000, -9000]]);   // e a tela fica com o que salvou
});

test('018, RD-39: o Reorganizar esquece também o lugar que o padrão dava a quem está fora', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const { nos } = resposta(), ciclo = async () => { t.mock.timers.tick(30000); await assentar(); };
    const lugares = { ...emGrade(nos), 'host:112': [90000, 90000] };
    const sem = () => { const r = resposta(); return { ...r, nos: r.nos.filter((n) => n.id !== 'host:112'), ligacoes: r.ligacoes.filter((l) => ![l.a, l.b].includes('host:112')), padrao: { em: 1, lugares } }; };
    const pagina = await abrir([TETA], { cfg: { mapa: 'total' }, responder: () => ({ ...resposta(), padrao: { em: 1, lugares } }) });
    await assentar();
    assert.deepEqual(onde(pagina, 'host:112'), [90000, 90000]);
    pagina.responder = sem;
    await ciclo();
    pagina.criados.find((e) => e.tag === 'button' && e.textContent === 'Reorganizar').emitir('click');
    pagina.responder = () => ({ ...resposta(), padrao: { em: 1, lugares } });
    await ciclo();
    assert.ok(onde(pagina, 'host:112')[0] < 20000);
});

test('018, RD-39: sem espaço no navegador, o arrastado não some por o padrão parecer novo; o host procurado e o aviso de parado continuam', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const { nos } = resposta(), responder = () => ({ ...resposta(), padrao: { em: 7, lugares: emGrade(nos) } });
    const pagina = await abrir([TETA], { cfg: { mapa: 'total', velho_s: 1 }, responder });
    await assentar();
    assert.equal(JSON.parse(localStorage.getItem('tv-onde:mtotal'))[''], 7);   // o carimbo e os lugares vão juntos, ou não vai nenhum
    assert.deepEqual(Object.keys(localStorage), ['tv-onde:mtotal']);
    pagina.cy.getElementById('host:101').addClass('tv-achado');
    pagina.responder = () => ({ ...resposta(), padrao: { em: 8, lugares: emGrade(nos, 40) } });
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual([onde(pagina, 'host:101'), pagina.cy.getElementById('host:101').hasClass('tv-achado')], [emGrade(nos, 40)['host:101'], true]);
    pagina.responder = () => ({ erro: 'agente_fora' });
    for (let i = 0; i < 2; i++) { t.mock.timers.tick(30000); await assentar(); }
    const selo = pagina.um('tv-selo').textContent;
    assert.ok(selo);
    aVista(pagina, 'Voltar à posição padrão')[0].emitir('click');
    assert.equal(pagina.um('tv-selo').textContent, selo);
});

test('018: sem desenho não há o que salvar; a falha diz de que mapa é; a restauração em curso não perde a resposta', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const semAgente = await abrir([TETA], { cfg: DE_GUARDAR, responder: () => ({ erro: 'agente_fora' }) });
    await assentar();
    assert.equal(aVista(semAgente, 'Salvar posição como padrão').length, 0);

    const pagina = await abrir([TETA], { cfg: { mapa: 'total', ...DE_GUARDAR } });
    await assentar();
    const clicar = (texto) => aVista(pagina, texto).at(-1).emitir('click'), [dela, copia] = pagina.criados.filter((e) => e.className === 'tv-dialogo tv-guardar');
    let responder;
    pagina.guardar = () => new Promise((feito) => { responder = feito; });
    clicar('Salvar posição como padrão');
    clicar('Salvar como padrão');
    await assentar();
    pagina.criados.find((e) => e.tag === 'input' && e.atributos.list === 'tv-mapas').digitar('POP-TETA (3) · queda');
    await assentar();
    clicar('Salvar posição como padrão');
    responder({ erro: 'agente_fora', detalhe: 'O agente não respondeu.' });
    await assentar();
    assert.match(dela.textContent, /Mapa “Mapa total”: Falhou: O agente não respondeu/);

    const campo = pagina.criados.find((e) => e.type === 'file'), resumo = { criada_em: 1, equipamentos: 0, achados: 0, de_fora: 0, correcoes: 0, definicoes: 0, mapas: 0, posicoes: 0 };
    const escolher = async (tamanho = 1) => { campo.files = [{ size: 9, text: async () => 'x'.repeat(tamanho) }]; campo.value = 'copia.json'; campo.emitir('change'); await assentar(); await assentar(); };
    clicar('Cópia de segurança');
    pagina.guardar = () => ({ erro: 'sem_resposta' });
    await escolher(2000000);
    assert.match(copia.textContent, /client_max_body_size/);
    assert.equal(campo.value, '');   // o mesmo arquivo pode ser escolhido de novo
    pagina.guardar = () => ({ resumo });
    await escolher();
    pagina.guardar = () => new Promise((feito) => { responder = feito; });
    clicar('Restaurar');
    await assentar();
    clicar('Cópia de segurança');   // fechou e abriu enquanto isso
    assert.deepEqual([campo.disabled, /Restaurando/.test(copia.textContent)], [true, true]);
    const pedidos = pagina.pedidos.length;
    responder({ resumo, restaurada: true });
    await assentar();
    assert.deepEqual([/Restaurada\./.test(copia.textContent), campo.disabled, pagina.pedidos.length > pedidos], [true, false, true]);
});

// Dos verificadores dos consertos da 018.
test('018, RD-39: um host novo não empurra as molduras que o padrão deixou cruzadas', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const um = resposta().nos.find((n) => n.tipo === 'host'), mapas = [], nos = [], lugares = {};
    // Dez mapas de seis hosts, cada moldura por cima do começo da seguinte: foi alguém que as deixou assim.
    for (let m = 0; m < 10; m++) {
        const hosts = Array.from({ length: 6 }, (_, i) => String(1000 + m * 10 + i));
        mapas.push({ id: 'zabbix:' + (m + 1), nome: 'MAPA-' + m, origem: 'zabbix', hosts, estado: 'vivo' });
        hosts.forEach((h, i) => { nos.push({ ...um, id: 'host:' + h, nome: 'SWT-' + h }); lugares['host:' + h] = [m * 420 + (i % 3) * 240, Math.floor(i / 3) * 240 + (m % 2) * 120, 'zabbix:' + (m + 1)]; });
    }
    mapas[4].hosts.push('1099');
    nos.push({ ...um, id: 'host:1099', nome: 'SWT-NOVO' });
    const pagina = await abrir(mapas, { cfg: { mapa: 'total' }, responder: () => ({ ...resposta(), nos, ligacoes: [], padrao: { em: 1, lugares } }) });
    await assentar();
    const fora = Object.keys(lugares).filter((id) => String(onde(pagina, id)) !== String(lugares[id].slice(0, 2)));
    assert.deepEqual([fora, pagina.cy.getElementById('host:1099').length], [[], 1]);
});

test('018, RD-39: uma leitura sem o padrão não faz a seguinte apagar o que a pessoa arrumou', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const { nos } = resposta(), com = () => ({ ...resposta(), padrao: { em: 9, lugares: emGrade(nos) } });
    const pagina = await abrir([TETA], { cfg: { mapa: 'total' }, responder: com });
    await assentar();
    arrastar(pagina, 'host:101', -9000, -9000);
    const outra = await abrir([TETA], { cfg: { mapa: 'total' }, guardado: { ...localStorage }, responder: () => resposta() });   // o agente não respondeu a posição
    await assentar();
    arrastar(outra, 'host:103', -5000, -5000);
    outra.responder = com;
    t.mock.timers.tick(30000);
    await assentar();
    assert.deepEqual(['host:101', 'host:103'].map((id) => onde(outra, id)), [[-9000, -9000], [-5000, -5000]]);
});

test('018, RD-39: quem falta na leitura volta ao lugar do padrão, mesmo que alguém novo tenha chegado antes', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const { nos } = resposta(), lugares = emGrade(nos.filter((n) => n.id !== 'host:109')), ciclo = async () => { t.mock.timers.tick(30000); await assentar(); };
    const sem = (id) => { const r = resposta(); return { ...r, nos: r.nos.filter((n) => n.id !== id), ligacoes: r.ligacoes.filter((l) => ![l.a, l.b].includes(id)), padrao: { em: 1, lugares } }; };
    const pagina = await abrir([TETA], { cfg: { mapa: 'total' }, responder: () => sem('host:112') });   // o 109 o padrão não conhece
    await assentar();
    pagina.responder = () => ({ ...resposta(), padrao: { em: 1, lugares } });
    await ciclo();
    assert.deepEqual(onde(pagina, 'host:112'), lugares['host:112']);
});

test('018: a janela reaberta no mesmo mapa recebe a resposta do salvamento em curso', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const pagina = await abrir([TETA], { cfg: { mapa: 'total', ...DE_GUARDAR } });
    await assentar();
    const clicar = (texto) => aVista(pagina, texto).at(-1).emitir('click'), dito = () => pagina.criados.find((e) => e.className === 'tv-dialogo tv-guardar').textContent;
    let responder;
    pagina.guardar = () => new Promise((feito) => { responder = feito; });
    clicar('Salvar posição como padrão');
    clicar('Salvar como padrão');
    await assentar();
    clicar('Salvar posição como padrão');
    assert.match(dito(), /Ainda salvando/);
    responder({ em: 5 });
    await assentar();
    assert.match(dito(), /salvo por você.*Salvo: 1\d equipamentos/);
    assert.equal(aVista(pagina, 'Remover o padrão').length, 1);
});
