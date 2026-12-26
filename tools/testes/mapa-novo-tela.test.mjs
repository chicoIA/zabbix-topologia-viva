// SPDX-License-Identifier: AGPL-3.0-or-later
// O diálogo "Criar mapa" na tela (feature 010, RF-08 e D-13): o que sai do navegador a cada botão, e quando a página é
// avisada. As funções puras de mapa-novo.js têm o teste delas em mapa-novo.test.mjs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Window } from 'happy-dom';
import { montarCriarMapa } from '../../assets/js/viva/mapa-novo.js';

const REDE = Array.from({ length: 510 }, (_, i) => ({ id: String(1000 + i), nome: 'HOST-' + i, ip: '' }));
const tela = (dataModel) => [{ version: '1.0', deleteSurface: { surfaceId: 'mesa' } },
    { version: '1.0', createSurface: { surfaceId: 'mesa', catalogId: 'x', components: [], dataModel } }];

async function montar(t, { aberto = null, resposta, confirma = true }) {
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
        todos: async () => REDE, equipamento: (id) => ({ icone: 'data:' + id, texto: '' }), aberto: () => aberto,
        salvo: (id) => p.salvos.push(id), apagado: () => { p.apagados++; },
    });
    p.botao = (texto) => Array.from(raiz.querySelectorAll('button')).find((b) => b.textContent === texto);
    p.janela = raiz.querySelector('dialog');
    p.saida = () => raiz.querySelector('.tv-saida').textContent;
    p.assentar = () => new Promise((feito) => setImmediate(feito));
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

test('RF-08: mais de 500 hosts não sai do navegador', async (t) => {
    const p = await montar(t, { aberto: { ...CRIADO, hosts: REDE.slice(0, 501).map((h) => h.id) }, resposta: tela({ salvo: CRIADO.id }) });
    p.botao('Salvar').click();
    await p.assentar();
    assert.deepEqual([p.pedidos.length, p.saida(), p.janela.open], [0, 'Um mapa leva até 500 hosts.', true]);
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
