// SPDX-License-Identifier: AGPL-3.0-or-later
// O diálogo "Criar mapa" na tela (feature 010, RF-08 e D-13; por tag do host, 014, RF-02): o que sai do navegador a cada
// botão, e quando a página é avisada. As funções puras de mapa-novo.js têm o teste delas em mapa-novo.test.mjs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Window } from 'happy-dom';
import { montarCriarMapa } from '../../assets/js/viva/mapa-novo.js';

const REDE = Array.from({ length: 510 }, (_, i) => ({ id: String(1000 + i), nome: 'HOST-' + i, ip: '' }));
const tela = (dataModel) => [{ version: '1.0', deleteSurface: { surfaceId: 'mesa' } },
    { version: '1.0', createSurface: { surfaceId: 'mesa', catalogId: 'x', components: [], dataModel } }];

async function montar(t, { aberto = null, resposta, confirma = true, tags = { tags: [] } }) {
    const window = new Window({ url: 'http://localhost/zabbix.php?action=topologia.viva.view' });
    const { document } = window;
    Object.assign(globalThis, { window, document });
    t.after(() => window.happyDOM.close());
    const p = { pedidos: [], perguntas: [], salvos: [], apagados: 0, espera: null };
    window.confirm = (texto) => { p.perguntas.push(texto); return confirma; };
    const criar = (tag, classe, texto) => {
        const e = document.createElement(tag);
        if (classe) e.className = classe;
        if (texto !== undefined) e.textContent = texto;
        return e;
    };
    const botao = (classe, texto, aoClicar) => {
        const b = criar('button', classe, texto);
        b.type = 'button';
        b.addEventListener('click', aoClicar);
        return b;
    };
    const raiz = criar('div'), barra = criar('div');
    document.body.appendChild(raiz);
    raiz.appendChild(barra);
    montarCriarMapa({
        raiz, barra, criar, botao, cfg: { urls: { mesa: 'zabbix.php?action=topologia.viva.mesa' }, csrf: { mesa: 'ficha' } },
        pedir: async (url, parametros, opcoes) => {
            p.pedidos.push(JSON.parse(opcoes.body.get('corpo')).mensagem.action);
            if (p.espera) await p.espera;
            return resposta;
        },
        todos: async () => REDE, lerTags: async () => (typeof tags === 'function' ? tags() : tags), equipamento: (id) => ({ icone: 'data:' + id, texto: '' }), aberto: () => aberto,
        salvo: (id) => p.salvos.push(id), apagado: () => { p.apagados++; },
    });
    p.botao = (texto) => Array.from(raiz.querySelectorAll('button')).find((b) => b.textContent === texto);
    p.janela = raiz.querySelector('dialog');
    p.saida = () => raiz.querySelector('.tv-saida').textContent;
    p.assentar = () => new Promise((feito) => setImmediate(feito));
    [p.tag, p.valor] = p.janela.querySelectorAll('select');
    p.escolher = (tag, valor) => {
        p.tag.value = tag;
        p.tag.dispatchEvent(new window.Event('change'));
        p.valor.value = valor;
    };
    p.dentro = (e, seletor) => (e.querySelector(seletor) || { textContent: '' }).textContent;
    p.textos = (seletor) => Array.from(p.janela.querySelectorAll(seletor)).map((e) => e.textContent);
    p.notas = () => p.textos('.tv-nota');
    /** As linhas marcadas da lista: o nome, se está travada, e o que ela diz da tag. */
    p.marcados = () => Array.from(p.janela.querySelectorAll('.tv-escolha label')).filter((l) => l.querySelector('input').checked)
        .map((l) => [l.querySelector('span').textContent, l.querySelector('input').disabled, p.dentro(l, 'small')]);
    barra.querySelector('button').click();
    await p.assentar();
    return p;
}

const CRIADO = { id: 'manual:0123456789ab', nome: 'POP de teste', origem: 'manual', hosts: ['1000', '1001'] };

test('D-13: apagar pede a confirmação do navegador; sem o sim, nada sai', async (t) => {
    const p = await montar(t, { aberto: CRIADO, resposta: tela({ aviso: 'Mapa apagado: POP de teste.' }), confirma: false });
    p.botao('Apagar mapa').click();
    await p.assentar();
    assert.deepEqual([p.perguntas.length, p.pedidos.length, p.apagados, p.janela.open], [1, 0, 0, true]);
    assert.match(p.perguntas[0], /^Apagar o mapa "POP de teste"\?/);
});

test('D-13: com o sim, sai o apagar_mapa do mapa aberto, e a página é avisada', async (t) => {
    const p = await montar(t, { aberto: CRIADO, resposta: tela({ aviso: 'Mapa apagado: POP de teste.' }) });
    p.botao('Apagar mapa').click();
    await p.assentar();
    assert.deepEqual([p.pedidos.map((a) => [a.name, a.context]), p.apagados, p.janela.open],
        [[['apagar_mapa', { id: CRIADO.id }]], 1, false]);
});

test('RF-08: sem `salvo` na resposta, o diálogo fica aberto com a frase e a página não é avisada', async (t) => {
    const p = await montar(t, { aberto: CRIADO, resposta: { erro: 'pedido_invalido', detalhe: 'Pedido inválido.' } });
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual([p.pedidos.length, p.salvos, p.janela.open, p.saida()], [1, [], true, 'Não foi salvo: Pedido inválido.']);
});

test('RF-08: mais de 500 hosts escolhidos a dedo não sai do navegador', async (t) => {
    const p = await montar(t, { aberto: { ...CRIADO, hosts: REDE.slice(0, 501).map((h) => h.id) }, resposta: tela({ salvo: CRIADO.id }) });
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual([p.pedidos.length, p.saida(), p.janela.open], [0, 'Um mapa leva até 500 hosts escolhidos um a um. Por tag não há limite.', true]);
});

test('RF-08: dois cliques em Salvar mandam um pedido só, e os botões esperam a resposta', async (t) => {
    const p = await montar(t, { aberto: null, resposta: tela({ aviso: 'Mapa criado.', salvo: CRIADO.id }) });
    p.janela.querySelector('input[type=text]').value = 'POP de teste';
    Array.from(p.janela.querySelectorAll('input[type=checkbox]')).slice(0, 2).forEach((caixa) => caixa.click());
    let soltar;
    p.espera = new Promise((feito) => { soltar = feito; });
    p.botao('Salvar').click();
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual([p.pedidos.length, ['Salvar', 'Apagar mapa', 'Fechar'].map((b) => p.botao(b).disabled), p.saida()], [1, [true, true, true], 'Salvando…']);
    soltar();
    await p.assentar();
    assert.deepEqual([p.pedidos.map((a) => [a.name, a.context.nome, a.context.hosts]), p.salvos, p.janela.open, p.botao('Salvar').disabled],
        [[['salvar_mapa', 'POP de teste', ['1000', '1001']]], [CRIADO.id], false, false]);
});

// ── Por tag do host (014) ───────────────────────────────────────────────────
const TAGS = { tags: [{ tag: 'anel', valor: '', hosts: ['1005'] }, { tag: 'pop', valor: 'ALFA', hosts: ['1000', '1001', '1002'] },
    { tag: 'pop', valor: 'BETA', hosts: ['1002', '1003'] }] };

test('014: a tag entra com os hosts dela marcados, e travados se não foram escolhidos a dedo, e o pedido separa os dois', async (t) => {
    const p = await montar(t, { resposta: tela({ aviso: 'Mapa criado.', salvo: CRIADO.id }), tags: TAGS });
    assert.deepEqual([Array.from(p.tag.options).map((o) => o.textContent), p.valor.disabled], [['Escolha a tag…', 'anel', 'pop'], true]);
    p.escolher('anel', '');   // só existe sem valor: entra em "qualquer valor", e não vira uma opção em branco
    assert.deepEqual(Array.from(p.valor.options).map((o) => o.textContent), ['qualquer valor (1 host)']);
    p.escolher('pop', 'ALFA');
    assert.deepEqual(Array.from(p.valor.options).map((o) => o.textContent), ['qualquer valor (4 hosts)', 'ALFA (3 hosts)', 'BETA (2 hosts)']);
    Array.from(p.janela.querySelectorAll('input[type=checkbox]'))[2].click();   // HOST-2, a dedo, que também tem a tag
    Array.from(p.janela.querySelectorAll('input[type=checkbox]'))[7].click();
    p.botao('Adicionar').click();
    assert.deepEqual(p.textos('.tv-etiquetas span'), ['pop: ALFA · 3 hosts']);
    assert.deepEqual(p.marcados(), [['HOST-2', false, 'fica mesmo sem a tag'], ['HOST-7', false, ''], ['HOST-0', true, 'pela tag'], ['HOST-1', true, 'pela tag']]);
    assert.match(p.notas().join('|'), /\|4 hosts no mapa ·/);
    // A outra soma sem repetir, e repetir a mesma não a põe duas vezes.
    ['', '', 'ALFA'].forEach((valor) => { p.escolher('pop', valor); p.botao('Adicionar').click(); });
    assert.deepEqual(p.textos('.tv-etiquetas span'), ['pop: ALFA · 3 hosts', 'pop: qualquer valor · 4 hosts']);
    assert.match(p.notas().join('|'), /\|5 hosts no mapa ·/);
    p.janela.querySelector('input[type=text]').value = 'POP ALFA';
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual([p.pedidos[0].context, p.salvos], [{ nome: 'POP ALFA', hosts: ['1002', '1007'], tags: [{ tag: 'pop', valor: 'ALFA' }, { tag: 'pop', valor: '' }] }, [CRIADO.id]]);
});

test('014: Salvar com a tag escolhida e não adicionada leva a tag, e só ela já faz um mapa', async (t) => {
    const p = await montar(t, { resposta: tela({ salvo: CRIADO.id }), tags: TAGS });
    p.janela.querySelector('input[type=text]').value = 'POP BETA';
    p.botao('Salvar').click();
    assert.equal(p.saida(), 'Escolha ao menos um host ou uma tag.');
    p.escolher('pop', 'BETA');
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual(p.pedidos.map((a) => a.context), [{ nome: 'POP BETA', hosts: [], tags: [{ tag: 'pop', valor: 'BETA' }] }]);
});

test('014: ao editar, as tags e os fixos voltam como estavam; tirar a tag solta os hosts dela', async (t) => {
    const p = await montar(t, { resposta: tela({ salvo: CRIADO.id }), tags: TAGS,
        aberto: { ...CRIADO, hosts: ['1002', '1003', '1009'], fixos: ['1003', '1009'], tags: [{ tag: 'pop', valor: 'BETA' }] } });
    assert.deepEqual(p.marcados(), [['HOST-3', false, 'fica mesmo sem a tag'], ['HOST-9', false, ''], ['HOST-2', true, 'pela tag']]);
    const tirar = p.janela.querySelector('.tv-etiquetas button');
    assert.equal(tirar.getAttribute('aria-label'), 'Tirar a tag pop: BETA');
    tirar.click();
    assert.equal(document.activeElement, p.tag);   // o botão saiu da tela: o foco não se perde
    assert.deepEqual([p.marcados(), p.janela.querySelector('.tv-etiquetas').hidden], [[['HOST-3', false, ''], ['HOST-9', false, '']], true]);
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual(p.pedidos[0].context, { nome: CRIADO.nome, hosts: ['1003', '1009'], id: CRIADO.id });
});

test('014: o mapa feito a dedo que passa a ser por tag deixa soltar cada host, que fica nele só pela tag', async (t) => {
    const p = await montar(t, { resposta: tela({ salvo: CRIADO.id }), tags: TAGS, aberto: { ...CRIADO, hosts: ['1000', '1001', '1002'] } });
    p.escolher('pop', 'ALFA');
    p.botao('Adicionar').click();
    const fica = [false, 'fica mesmo sem a tag'];
    assert.deepEqual(p.marcados(), [['HOST-0', ...fica], ['HOST-1', ...fica], ['HOST-2', ...fica]]);
    const clicar = () => p.janela.querySelector('.tv-escolha input').click();
    clicar();
    clicar();   // o clique seguinte desfaz
    assert.deepEqual([p.marcados()[0], p.saida()], [['HOST-0', ...fica], 'HOST-0 fica no mapa mesmo sem a tag.']);
    clicar();
    assert.deepEqual(p.marcados(), [['HOST-0', false, 'pela tag'], ['HOST-1', ...fica], ['HOST-2', ...fica]]);   // a linha não sai do lugar
    assert.equal(p.saida(), 'HOST-0 agora está no mapa só pela tag: se a perder, sai.');
    assert.match(p.notas().join('|'), /\|3 hosts no mapa ·/);
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual(p.pedidos[0].context, { nome: CRIADO.nome, hosts: ['1001', '1002'], tags: [{ tag: 'pop', valor: 'ALFA' }], id: CRIADO.id });
});

test('014: sem tag nos hosts, ou sem a leitura delas, uma linha diz isso, o resto funciona, e o mapa não perde as que tinha', async (t) => {
    const vazio = await montar(t, { resposta: tela({}) });
    assert.deepEqual([vazio.tag.closest('.tv-par').hidden, vazio.notas()[0]], [true, 'A última leitura do Zabbix não trouxe tag para escolher. '
        + 'Se você pôs uma agora na aba Tags do host, espere até 15 minutos e abra esta janela de novo. A tv:mapa não entra nesta lista.']);
    const p = await montar(t, { resposta: tela({ salvo: CRIADO.id }), tags: { erro: 'agente_fora', detalhe: 'O agente não respondeu.' },
        aberto: { ...CRIADO, hosts: ['1002', '1009'], fixos: ['1009'], tags: [{ tag: 'pop', valor: 'BETA' }] } });
    assert.deepEqual([p.tag.closest('.tv-par').hidden, p.notas()[0], p.textos('.tv-etiquetas span')],
        [true, 'Não deu para ler as tags dos hosts. O agente não respondeu. As deste mapa continuam nele.', ['pop: BETA']]);
    assert.match(p.notas().join('|'), /\|1 host no mapa, mais os da tag ·/);
    Array.from(p.janela.querySelectorAll('input[type=checkbox]'))[1].click();
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual(p.pedidos[0].context, { nome: CRIADO.nome, hosts: ['1009', '1000'], tags: [{ tag: 'pop', valor: 'BETA' }], id: CRIADO.id });
});

test('014: por tag o mapa passa de 500 hosts, e o que cresceu sozinho ainda troca de nome', async (t) => {
    const daRede = REDE.slice(0, 505).map((h) => h.id);
    const p = await montar(t, { resposta: tela({ salvo: CRIADO.id }), tags: { tags: [{ tag: 'papel', valor: 'radio', hosts: daRede }] },
        aberto: { ...CRIADO, hosts: daRede, fixos: [], tags: [{ tag: 'papel', valor: 'radio' }] } });
    p.janela.querySelector('input[type=text]').value = 'Rádios';
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual([p.pedidos.map((a) => a.context), p.salvos], [[{ nome: 'Rádios', hosts: [], tags: [{ tag: 'papel', valor: 'radio' }], id: CRIADO.id }], [CRIADO.id]]);
});

test('014: vão até 20 tags', async (t) => {
    const muitas = Array.from({ length: 21 }, (_, i) => ({ tag: 'vlan', valor: String(i), hosts: [REDE[i].id] }));
    const p = await montar(t, { aberto: CRIADO, resposta: tela({ salvo: CRIADO.id }), tags: { tags: muitas } });
    muitas.forEach((l) => { p.escolher('vlan', l.valor); p.botao('Adicionar').click(); });
    assert.deepEqual([p.textos('.tv-etiquetas span').length, p.saida(), p.tag.value], [20, 'Um mapa leva até 20 tags.', 'vlan']);
    p.botao('Salvar').click();   // a que não coube continua escolhida: salvar não a perde calado
    await p.assentar();
    assert.deepEqual([p.pedidos.length, p.saida()], [0, 'Um mapa leva até 20 tags.']);
});

test('014: a leitura de tags que ficou de uma abertura anterior, e falhou tarde, não apaga a da abertura de agora', async (t) => {
    let falhar, vezes = 0;
    const tags = () => (vezes++ ? TAGS : new Promise((feito) => { falhar = () => feito({ erro: 'agente_fora' }); }));
    const p = await montar(t, { resposta: tela({}), tags });
    assert.deepEqual([p.notas()[0], p.marcados().length, p.textos('.tv-escolha label').length], ['Lendo as tags dos hosts…', 0, 200]);   // o resto não espera por ela
    p.botao('Fechar').click();
    p.botao('Criar mapa').click();
    await p.assentar();
    falhar();
    await p.assentar();
    assert.deepEqual([p.tag.closest('.tv-par').hidden, p.tag.options.length], [false, 3]);
});
