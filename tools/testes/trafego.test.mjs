// SPDX-License-Identifier: AGPL-3.0-or-later
// O tráfego da porta no dossiê (015): as contas do gráfico e, na tela, o período, o zoom, a janela solta e o que se esquece.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Window } from 'happy-dom';
import { andar, aproximar, degraus, emBits, horarios, irPara, limites, montarTrafego, resumir, trechos, vistaNova } from '../../assets/js/viva/trafego.js';

const AGORA = 1_800_000_000;

test('os números: de mil em mil, com três algarismos, e o eixo em degraus redondos', () => {
    assert.deepEqual([0, 999, 999.6, 549658256, 1e11, 2.5e15, null, undefined].map(emBits), ['0 b/s', '999 b/s', '1 kb/s', '550 Mb/s', '100 Gb/s', '2.500 Tb/s', '–', '–']);
    assert.deepEqual(degraus(549e6).map(emBits), ['0 b/s', '200 Mb/s', '400 Mb/s', '600 Mb/s']);
    assert.deepEqual([degraus(1), degraus(0), degraus(4), degraus(1000)].map((d) => [d.length <= 6, d[d.length - 1]]), [[true, 1], [true, 1], [true, 4], [true, 1000]]);
});

test('os horários do eixo caem em hora cheia de quem olha, e a meia-noite diz o dia', () => {
    const fuso = () => -3 * 3600, de = Date.UTC(2027, 0, 16, 1, 50) / 1000;   // 22:50 em Brasília
    assert.deepEqual(horarios(de, de + 7200, 4, fuso).map(([, x]) => x), ['23:00', '23:30', '16/01', '00:30']);
    assert.ok(horarios(de, de + 30 * 86400, 5, fuso).length <= 6);
});

test('a linha se parte onde faltou leitura, e o resumo usa a média e o pico do trecho', () => {
    const p = [[0, 10, null, 30, null, null, null], [60, 20, 1, 20, 5, null, null], [2000, 30, 3, 90, 3, null, null]];
    assert.deepEqual(trechos(p, 1, 600), [[[0, 10], [60, 20]], [[2000, 30]]]);
    assert.deepEqual([resumir(p, 1), resumir(p, 2), resumir([], 1)], [{ agora: 30, media: 20, pico: 90 }, { agora: 3, media: 2, pico: 5 }, { agora: null, media: null, pico: null }]);
});

test('RF-03: período, zoom e andar no tempo', () => {
    const v = vistaNova(), vistos = () => limites(v, AGORA).map((t) => t - AGORA);
    assert.deepEqual(vistos(), [-1800, 0]);   // abre nos últimos 30 minutos
    aproximar(v, 2, AGORA);
    assert.deepEqual([vistos(), v.ate], [[-3600, 0], null]);   // afastar acompanhando o agora continua nele
    irPara(v, AGORA - 3000, AGORA - 2400, AGORA);
    assert.deepEqual(vistos(), [-3000, -2400]);
    aproximar(v, 0.5, AGORA);
    assert.deepEqual(vistos(), [-2850, -2550]);   // nunca menos de 5 minutos
    aproximar(v, 0.5, AGORA);
    assert.deepEqual(vistos(), [-2850, -2550]);
    andar(v, -1, AGORA);
    assert.deepEqual(vistos(), [-3000, -2700]);
    for (let i = 0; i < 30; i++) andar(v, 1, AGORA);
    assert.deepEqual([vistos(), v.ate], [[-300, 0], null]);   // chegou ao agora: volta a acompanhá-lo
});

const PONTAS = [{ host: '1', porta: 'GigabitEthernet0/0/1', nome: 'ALFA' }, { host: '2', porta: 'ether5', nome: 'BETA' }];
const serie = (de, ate, mais = {}) => ({ itens: { entrada: { nome: 'In', chave: 'in[x]', associado: false } }, velocidade: 1e9, de, ate, passo: 60, lacuna: ate - de, fonte: 'historico',
    pontos: [0.1, 0.5, 0.9].map((k, i) => [Math.round(de + k * (ate - de)), 1e6 * (i + 1), 2e6, 5e6, 2e6, i === 1 ? 7 : 0, 0]), erros: { entrada: 7, saida: 0 }, ...mais });

function montar(t, { responder = (p) => serie(p.de, p.ate), corrige = false, associar = async () => ({ feito: true }) } = {}) {
    const window = new Window({ url: 'http://localhost/' }), { document } = window;
    Object.assign(globalThis, { window, document });
    t.after(() => window.happyDOM.close());
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const criar = (tag, classe, texto) => { const e = document.createElement(tag); if (classe) e.className = classe; if (texto !== undefined) e.textContent = texto; return e; };
    const botao = (classe, texto, fazer) => { const b = criar('button', classe, texto); b.type = 'button'; b.addEventListener('click', fazer); return b; };
    const raiz = criar('div'), corpo = criar('div'), dossie = criar('aside'), p = { pedidos: [], associados: [], agora: AGORA, corpo, raiz };
    document.body.appendChild(raiz).appendChild(corpo).appendChild(dossie);
    Object.defineProperties(corpo, { clientWidth: { value: 1200 }, clientHeight: { value: 800 } });
    p.trafego = montarTrafego({ corpo, raiz, url: 'u', criar, botao, agora: () => p.agora, podeAssociar: () => corrige,
        pedir: async (url, pedido) => { p.pedidos.push(pedido); return responder(pedido); }, associar: async (a) => { p.associados.push(a); return associar(a); } });
    p.abrir = async (id, pontas = PONTAS) => { dossie.textContent = ''; p.lugar = dossie.appendChild(p.trafego.mostrar(id, pontas)); await p.assentar(); };
    p.assentar = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
    p.botao = (texto) => [...raiz.querySelectorAll('button')].find((b) => b.textContent === texto || b.title === texto);
    p.apertar = async (texto) => { p.botao(texto).click(); await p.assentar(); };
    p.janela = () => corpo.querySelector('.tv-janela');
    p.quadro = () => raiz.querySelector('.tv-tr-quadro');
    p.linhas = () => [...raiz.querySelectorAll('.tv-tr-tabela tr')].map((tr) => [...tr.children].map((c) => c.textContent));
    p.ponteiro = async (tipo, x, buttons = 1) => { const ev = new window.Event(tipo); Object.assign(ev, { clientX: x, button: 0, buttons, pointerId: 1 }); p.quadro().dispatchEvent(ev); await p.assentar(); };
    p.ultimo = () => { const u = p.pedidos[p.pedidos.length - 1]; return [u.host, u.de - p.agora, u.ate - p.agora]; };
    return p;
}

test('RF-01, RF-02: entrada, saída e erros em um gráfico só, que anda sozinho', async (t) => {
    const p = montar(t);
    await p.abrir('lig:1');
    assert.deepEqual([p.ultimo(), p.lugar.hidden], [['1', -1800, 0], false]);
    assert.deepEqual(p.linhas(), [['', 'Agora', 'Média', 'Pico'], ['Entrada', '3 Mb/s', '2 Mb/s', '5 Mb/s'], ['Saída', '2 Mb/s', '2 Mb/s', '2 Mb/s'], ['Erros', '0', '7 no período']]);
    const conta = (classe) => p.quadro().querySelectorAll(classe).length;
    assert.deepEqual([conta('path.tv-tr-entrada'), conta('path.tv-tr-saida'), conta('.tv-tr-area'), conta('.tv-tr-barra')], [1, 1, 1, 1]);
    assert.match(p.raiz.querySelector('.tv-tr-rodape').textContent, /ao vivo · porta de 1 Gb\/s, 0,3% em uso$/);
    p.agora += 30;
    t.mock.timers.tick(30000);
    await p.assentar();
    assert.deepEqual([p.pedidos.length, p.ultimo()], [2, ['1', -1800, 0]]);
    // O ponteiro lê o ponto mais perto, e a tabela diz a hora e os números dele.
    await p.ponteiro('pointermove', 170);
    assert.deepEqual([p.linhas()[0][1].length, p.linhas()[1][1], p.linhas()[3][1]], [5, '2 Mb/s', '7']);
    await p.ponteiro('pointerleave', 0);
    assert.equal(p.linhas()[0][1], 'Agora');
});

test('RF-03: arrastar aproxima o trecho, que não anda mais, e Agora volta ao padrão', async (t) => {
    const p = montar(t);
    await p.abrir('lig:1');
    await p.apertar('6 h');
    assert.deepEqual(p.ultimo(), ['1', -21600, 0]);
    await p.ponteiro('pointerdown', 34);
    await p.ponteiro('pointermove', 136);
    assert.equal(p.quadro().querySelectorAll('.tv-tr-escolha').length, 1);
    await p.ponteiro('pointerup', 136);
    assert.deepEqual(p.ultimo(), ['1', -21600 + 2160, -21600 + 8640]);
    const pedidos = p.pedidos.length;
    t.mock.timers.tick(120000);
    await p.assentar();
    assert.equal(p.pedidos.length, pedidos);
    // Um clique não é um trecho.
    await p.ponteiro('pointerdown', 100);
    await p.ponteiro('pointerup', 102);
    assert.equal(p.pedidos.length, pedidos);
    await p.apertar('Agora');
    assert.deepEqual(p.ultimo(), ['1', -21600, 0]);
});

test('RF-04, RF-05: cada ligação guarda a sua janela com o dossiê aberto, e fechá-lo esquece tudo', async (t) => {
    const p = montar(t);
    await p.abrir('lig:1');
    await p.apertar('24 h');
    await p.apertar('Soltar em uma janela');
    assert.deepEqual([p.janela().hidden, p.janela().contains(p.quadro()), p.lugar.textContent], [false, true, 'O tráfego está na janela solta.Devolver ao dossiê']);
    // Outro dossiê é outra visão: no padrão, dentro dele.
    await p.abrir('lig:2');
    assert.deepEqual([p.janela().hidden, p.lugar.contains(p.quadro()), p.ultimo()], [true, true, ['1', -1800, 0]]);
    // De volta à primeira, a janela está fora, com o período dela. Um equipamento no dossiê também a tira da tela.
    await p.abrir('lig:1');
    assert.deepEqual([p.janela().hidden, p.ultimo()], [false, ['1', -86400, 0]]);
    p.trafego.ocultar();
    assert.equal(p.janela().hidden, true);
    await p.abrir('lig:1');
    assert.equal(p.janela().hidden, false);
    p.trafego.esquecer();
    assert.equal(p.janela().hidden, true);
    const pedidos = p.pedidos.length;
    t.mock.timers.tick(300000);
    await p.assentar();
    assert.equal(p.pedidos.length, pedidos);   // fechado, não pergunta mais nada
    await p.abrir('lig:1');
    assert.deepEqual([p.janela().hidden, p.lugar.contains(p.quadro()), p.ultimo()], [true, true, ['1', -1800, 0]]);
    assert.equal(window.localStorage.length + window.sessionStorage.length, 0);
});

test('RF-07: sem item o dossiê não fala de tráfego; a outra ponta serve, e só quem corrige vê como associar', async (t) => {
    const so = (host) => (q) => (q.procurar !== undefined ? { achados: [{ nome: 'WAN', chave: 'wan.rx[ether5]', unidade: 'bps' }] } : q.host === host ? serie(q.de, q.ate) : { itens: {} });
    let p = montar(t, { responder: so('nenhum') });
    await p.abrir('lig:1');
    assert.deepEqual([p.pedidos.map((q) => q.host), p.lugar.hidden], [['1', '2'], true]);
    p.trafego.esquecer();

    t.mock.timers.reset();
    p = montar(t, { responder: so('2') });
    await p.abrir('lig:1');
    assert.deepEqual([p.lugar.hidden, p.ultimo()[0], p.botao('BETA, porta ether5').getAttribute('aria-pressed'), p.botao('Trocar itens').hidden], [false, '2', 'true', true]);
    p.trafego.esquecer();

    t.mock.timers.reset();
    p = montar(t, { responder: so('nenhum'), corrige: true });
    await p.abrir('lig:1', [PONTAS[1]]);
    assert.deepEqual([p.lugar.hidden, p.quadro().hidden], [false, true]);
    window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
    await p.apertar('Associar itens');
    const form = p.raiz.querySelector('dialog form'), [entrada] = form.querySelectorAll('input'), salvar = async () => { form.dispatchEvent(new window.Event('submit', { cancelable: true })); await p.assentar(); };
    await salvar();
    assert.equal(form.querySelector('.tv-saida').textContent, 'Escolha ao menos um item.');
    entrada.value = 'inventado';
    await salvar();
    assert.match(form.querySelector('.tv-saida').textContent, /^Escolha o item na lista/);
    entrada.value = 'WAN [wan.rx[ether5]]';
    await salvar();
    assert.deepEqual(p.associados, [{ host: '2', porta: 'ether5', entrada: 'wan.rx[ether5]' }]);
    p.trafego.esquecer();
});

test('sem item nas duas pontas, a segunda pode ser escolhida para associar; e o mapa não insiste em perguntar', async (t) => {
    const p = montar(t, { responder: () => ({ itens: {} }), corrige: true });
    await p.abrir('lig:1');
    await p.apertar('BETA, porta ether5');
    assert.deepEqual([p.ultimo()[0], p.botao('BETA, porta ether5').getAttribute('aria-pressed')], ['2', 'true']);
    const pedidos = p.pedidos.length;
    t.mock.timers.tick(120000);
    await p.assentar();
    assert.equal(p.pedidos.length, pedidos);
    p.trafego.esquecer();
});

test('o número de uma porta nunca fica com o nome da outra, e a coleta parada não é "agora"', async (t) => {
    let falha = false;
    const p = montar(t, { responder: (q) => (falha ? { erro: 'sem_resposta', detalhe: 'O tráfego não pôde ser lido.' } : { ...serie(q.de, q.ate), lacuna: 60 }) });
    await p.abrir('lig:1');
    assert.deepEqual([p.linhas()[1], /em uso/.test(p.raiz.querySelector('.tv-tr-rodape').textContent)], [['Entrada', '–', '2 Mb/s', '5 Mb/s'], false]);   // a última leitura é de 3 minutos atrás
    falha = true;
    await p.apertar('BETA, porta ether5');
    assert.deepEqual([p.lugar.hidden, p.quadro().hidden, p.lugar.textContent.includes('O tráfego não pôde ser lido.')], [false, true, true]);
    p.trafego.esquecer();
});

test('período sem leitura não diz zero erros, e o de outro dia diz o dia', async (t) => {
    const p = montar(t, { responder: (q) => serie(q.de, q.ate, { pontos: [], erros: { entrada: 0, saida: 0 } }) });
    await p.abrir('lig:1');
    await p.apertar('Mais para trás');
    for (let i = 0; i < 100; i++) await p.apertar('Mais para trás');
    assert.deepEqual(p.linhas()[3], ['Erros', '–', '–']);
    assert.match(p.raiz.querySelector('.tv-tr-rodape').textContent, /^\d\d\/\d\d \d\d:\d\d a .*nenhuma leitura neste período/);
    p.trafego.esquecer();
});

test('o ciclo do mapa no meio do arraste não deixa a marcação presa, e as setas dizem o ponto ao leitor de tela', async (t) => {
    const p = montar(t);
    await p.abrir('lig:1');
    await p.ponteiro('pointerdown', 34);
    await p.ponteiro('pointermove', 100, 1);
    await p.ponteiro('pointermove', 200, 0);   // voltou sem botão: o soltar se perdeu
    assert.equal(p.quadro().querySelectorAll('.tv-tr-escolha').length, 0);
    const tecla = async (key) => { p.quadro().dispatchEvent(Object.assign(new window.Event('keydown', { cancelable: true }), { key })); await p.assentar(); };
    await p.ponteiro('pointerleave', 0);
    await tecla('ArrowLeft');
    assert.deepEqual(['aria-valuenow', 'aria-valuemax'].map((a) => p.quadro().getAttribute(a)), ['3', '3']);
    await tecla('ArrowLeft');
    assert.match(p.quadro().getAttribute('aria-valuetext'), /^\d\d:\d\d: entrada 2 Mb\/s, saída 2 Mb\/s, 7 erros$/);
    p.trafego.esquecer();
});

test('RF-07: a procura atrasada não troca a lista, e enquanto salva não se cancela', async (t) => {
    const soltar = [];
    let p = null;
    p = montar(t, { corrige: true, responder: (q) => (q.procurar === undefined ? serie(q.de, q.ate) : new Promise((ok) => soltar.push(() => ok({ achados: [{ nome: q.procurar || 'TUDO', chave: 'k[' + q.procurar + ']', unidade: '' }] })))),
        associar: () => new Promise((ok) => { p.fim = ok; }) });
    await p.abrir('lig:1');
    window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
    await p.apertar('Trocar itens');
    const form = p.raiz.querySelector('dialog form'), [entrada] = form.querySelectorAll('input'), ofertas = () => [...form.querySelectorAll('option')].map((o) => o.value);
    for (const texto of ['WAN', 'octets']) {
        entrada.value = texto;
        entrada.dispatchEvent(new window.Event('input'));
        t.mock.timers.tick(300);
        await p.assentar();
    }
    soltar[2]();
    await p.assentar();
    soltar[1]();
    await p.assentar();
    assert.deepEqual(ofertas(), ['octets [k[octets]]']);
    entrada.value = 'octets [k[octets]]';
    form.dispatchEvent(new window.Event('submit', { cancelable: true }));
    await p.assentar();
    assert.deepEqual([...form.querySelectorAll('.tv-acoes button')].map((b) => b.disabled), [true, true]);
    p.trafego.esquecer();   // o dossiê se fecha no meio
    p.fim({ feito: true });
    await p.assentar();
    assert.equal(p.raiz.querySelector('dialog'), null);
});

test('uma falha não apaga o gráfico que já estava, e diz o que houve', async (t) => {
    let falha = false;
    const p = montar(t, { responder: (q) => (falha ? { erro: 'sem_resposta', detalhe: 'O tráfego não pôde ser lido.' } : serie(q.de, q.ate)) });
    await p.abrir('lig:1');
    falha = true;
    await p.apertar('1 h');
    assert.deepEqual([p.quadro().hidden, p.raiz.querySelector('.tv-tr-rodape').textContent], [false, 'O tráfego não pôde ser lido.']);
    p.trafego.esquecer();
});
