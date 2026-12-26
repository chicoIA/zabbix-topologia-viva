// SPDX-License-Identifier: AGPL-3.0-or-later
// A mesa na tela (feature 006, T011): o pacote nt-mesa.js como vai ao
// navegador, rodando em um DOM de teste (happy-dom), com o `fetch` trocado
// pelos exemplos do contrato (catalogo.md). Confere texto e ação, não só
// presença: é aqui que aparece o `[object Object]` de um A2UI ou de um `zod`
// atualizado sem o desvio (roadmap, D-03 e seção 9), e é aqui que se prova
// que o texto do agente continua texto (RD-27).
//
// Precisa de `npm ci` (happy-dom) e de `npm run build`: o que se testa é o
// arquivo de assets/js/dist/, não os módulos.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Window } from 'happy-dom';
import { desenharLigacao } from '../../assets/js/viva/ligacao.js';

const ler = (caminho) => readFileSync(new URL('../../' + caminho, import.meta.url), 'utf8');
const PACOTE = ler('assets/js/dist/nt-mesa.js');
const CONTRATO = ler('_reversa_forward/006-mesa-a2ui/catalogo.md');
const bloco = (tipo, nome) => JSON.parse(new RegExp('```json ' + tipo + '=' + nome + '\\n([\\s\\S]*?)\\n```').exec(CONTRATO)[1]);
const exemplo = (nome) => bloco('exemplo', nome);
const PROPOSTA = 'lig:ca6ca71d72ed';   // a ligação do exemplo da fila
const MAU = '<img src=x onerror="alert(1)"> [link](javascript:alert(2)) **negrito**';

/**
 * A página do mapa, só com o que a mesa procura nela, e o pacote já carregado.
 * `p.resposta` é o que o PHP devolve ao próximo POST; `p.pedidos` guarda o
 * campo `corpo` de cada um.
 */
function abrirPagina(t, superAdmin) {
    const window = new Window({
        url: 'http://localhost/zabbix.php?action=topologia.viva',
        settings: { enableJavaScriptEvaluation: true, suppressCodeGenerationFromStringsWarning: true },
    });
    t.after(() => window.happyDOM.close());
    const { document } = window;
    const raiz = document.createElement('div');
    raiz.id = 'tv-raiz';
    const chave = document.createElement('button');
    chave.className = 'tv-abrir-mesa';
    const corpo = document.createElement('div');
    corpo.className = 'tv-corpo';
    const config = document.createElement('script');
    config.type = 'application/json';
    config.id = 'tv-config';
    config.textContent = JSON.stringify({
        urls: { mesa: 'zabbix.php?action=topologia.viva.mesa' }, csrf: { mesa: 'ficha-de-teste' }, super: superAdmin });
    [chave, corpo].forEach((e) => raiz.appendChild(e));
    [raiz, config].forEach((e) => document.body.appendChild(e));

    const p = { window, document, pedidos: [], eventos: [], erros: [], resposta: null };
    window.fetch = async (url, opcoes) => {
        assert.equal(opcoes.method, 'POST');
        assert.equal(opcoes.body.get('nt_csrf'), 'ficha-de-teste');
        p.pedidos.push(JSON.parse(opcoes.body.get('corpo')));
        return { json: async () => p.resposta };
    };
    window.console.error = (...partes) => p.erros.push(partes.join(' '));
    ['tv:realcar', 'tv:mesa-decidiu'].forEach((nome) => {
        // O `detail` nasce no mundo da página: a cópia o traz para o do teste.
        document.addEventListener(nome, (ev) => p.eventos.push([nome, JSON.parse(JSON.stringify(ev.detail))]));
    });
    // O que o mapa dá à mesa (catalogo.md, seção 7): o desenho é o de verdade.
    const cores = { tema: 'claro', vermelho: '#c22d2d', ambar: '#b45309', sombra: '#3d4650' };
    window.TVMapa = {
        rede: async () => {}, icone: (id) => (id === 'host:103' ? '' : 'data:image/svg+xml;utf8,' + id),
        traco: (a, b) => (b === 'host:111' ? { cor: '#c22d2d', largura: 3.4, traco: [], ponta: 'butt', dupla: false } : null),
        desenhar: (l, pontas) => desenharLigacao(l, pontas.map((x) => ({ ...x, icone: 'data:image/svg+xml;utf8,icone' })), cores, (tag, classe, texto) => {
            const e = document.createElement(tag);
            if (classe) e.className = classe;
            if (texto !== undefined) e.textContent = texto;
            return e;
        }),
    };
    window.eval(PACOTE);

    p.painel = () => document.getElementById('tv-mesa');
    p.texto = () => p.painel().textContent.replace(/\s+/g, ' ');
    p.botao = (rotulo) => Array.from(p.painel().querySelectorAll('button')).find((b) => b.textContent.trim() === rotulo);
    // Os componentes se desenham em microtarefas, e o foco vem em um setTimeout.
    p.assentar = async () => {
        await new Promise((feito) => setTimeout(feito, 0));
        await window.happyDOM.waitUntilComplete();
    };
    p.abrir = async (resposta) => {
        p.resposta = resposta;
        window.TVMesa.abrir();
        await p.assentar();
    };
    return p;
}

test('T011: a fila chega com o texto do agente em cada componente, e não com [object Object]', async (t) => {
    const p = abrirPagina(t, true);
    assert.equal(p.painel().hidden, true);   // carregar o pacote não abre nem pede nada
    assert.deepEqual(p.pedidos, []);

    await p.abrir(exemplo('fila'));
    assert.deepEqual(p.pedidos, [{ abrir: 'fila' }]);
    assert.deepEqual(p.erros, []);
    assert.equal(p.painel().hidden, false);
    const texto = p.texto();
    for (const parte of [
        'Proposta 1 de 2',                                                                   // Text com @path
        '≠ · Física10.4-SWT-DELTAge-1/1/510.13-SWT-IOTAporta não identificada',              // CartaoLigacao: o texto da linha, as pontas e a porta curta (RF-16)
        'Física · de pé · confiança 45 de 100 · presumida · em conflito',
        'A descrição da porta cita IOTA, mas o mapa do Zabbix liga a mesma porta a TETA.',   // o motivo da IA
        'Pende para 10.4-SWT-DELTA: 65 contra 0.',                                           // BalancaDeProvas
        'IA 45 O nome citado na descrição só casa com 10.13-SWT-IOTA.',
        'nenhuma prova deste lado',
        'Com a faixa: a ligação proposta.',                                                  // MiniVizinhanca
    ]) assert.ok(texto.includes(parte), 'falta na tela: ' + parte);
    assert.ok(!texto.includes('[object'), texto);
    assert.deepEqual(Array.from(p.painel().querySelectorAll('.tv-mv-no title')).map((e) => e.textContent),
        ['10.4-SWT-DELTA', '10.13-SWT-IOTA', '10.3-SWT-GAMA', '10.11-SWT-TETA']);
    assert.equal(p.painel().querySelectorAll('.tv-mv-proposta').length, 1);
    // 013, RF-11: os ícones e os traços são os do mapa; quem ele não conhece fica com o ponto e a linha neutros.
    assert.deepEqual([p.painel().querySelectorAll('.tv-mv image').length, p.painel().querySelectorAll('.tv-mv circle').length], [3, 1]);
    assert.deepEqual(Array.from(p.painel().querySelectorAll('.tv-mv-ligacao')).map((e) => e.getAttribute('stroke')), [null, null, '#c22d2d']);
    assert.equal(p.painel().querySelectorAll('.tv-lig img').length, 3);   // os dois ícones e a linha
    assert.equal(p.botao('Fila').getAttribute('aria-pressed'), 'true');
    assert.equal(p.botao('Aceitar').getAttribute('aria-keyshortcuts'), 'A');
    assert.ok(p.texto().includes('A aceita · R rejeita · P pula'));
});

test('T011, RF-07: o cartão acende a linha no mapa, e a decisão vai ao PHP e avisa o mapa', async (t) => {
    const p = abrirPagina(t, true);
    await p.abrir(exemplo('fila'));
    const cartao = p.painel().querySelector('tv-cartao-ligacao');

    cartao.dispatchEvent(new p.window.MouseEvent('mouseenter'));
    cartao.dispatchEvent(new p.window.MouseEvent('mouseenter'));   // de novo sobre o mesmo: nada a dizer
    cartao.dispatchEvent(new p.window.MouseEvent('mouseleave'));
    cartao.dispatchEvent(new p.window.FocusEvent('focusin'));
    assert.deepEqual(p.eventos.splice(0), [
        ['tv:realcar', { id: PROPOSTA }], ['tv:realcar', { id: null }], ['tv:realcar', { id: PROPOSTA }],
    ]);

    // Aceitar: a resposta traz a tela seguinte. O cartão some e apaga a linha; o mapa busca de novo.
    p.resposta = exemplo('fila_vazia');
    p.botao('Aceitar').click();
    await p.assentar();
    const acao = p.pedidos[1].mensagem.action;
    assert.deepEqual(p.pedidos[1], { mensagem: { version: '1.0', action: {
        name: 'aceitar_ligacao', surfaceId: 'mesa', sourceComponentId: 'aceitar', timestamp: acao.timestamp, context: { id: PROPOSTA },
    } } });
    assert.ok(!isNaN(Date.parse(acao.timestamp)));
    assert.deepEqual(p.eventos.splice(0), [
        ['tv:realcar', { id: null }], ['tv:mesa-decidiu', { id: PROPOSTA, acao: 'aceitar_ligacao' }],
    ]);
    assert.ok(p.texto().includes('Não há mais propostas na fila.'));
    assert.equal(p.painel().querySelector('tv-cartao-ligacao'), null);
    assert.deepEqual(p.erros, []);
});

test('T011: a tecla R rejeita, P pula sem avisar o mapa, e a recusa do portão aparece sem decisão', async (t) => {
    const p = abrirPagina(t, true);
    await p.abrir(exemplo('fila'));
    const tecla = async (key) => {
        p.painel().querySelector('.tv-cl').dispatchEvent(new p.window.KeyboardEvent('keydown', { key, bubbles: true }));
        await p.assentar();
        return [p.pedidos.at(-1).mensagem.action.name, p.eventos.filter((e) => e[0] === 'tv:mesa-decidiu').map((e) => e[1])];
    };
    p.resposta = exemplo('fila');
    assert.deepEqual(await tecla('p'), ['pular_ligacao', []]);
    assert.deepEqual(await tecla('r'), ['rejeitar_ligacao', [{ id: PROPOSTA, acao: 'rejeitar_ligacao' }]]);

    p.eventos.length = 0;
    p.resposta = { erro: 'proibido', detalhe: 'Seu perfil não pode fazer isso.' };
    assert.deepEqual(await tecla('a'), ['aceitar_ligacao', []]);
    const aviso = p.painel().querySelector('.tv-mesa-aviso');
    assert.deepEqual([aviso.textContent, aviso.hidden, aviso.classList.contains('tv-mesa-erro')],
        ['Seu perfil não pode fazer isso.', false, true]);
    assert.ok(p.painel().querySelector('tv-cartao-ligacao'));   // a proposta continua na tela

    // Resposta que não é superfície: a mesa diz que não sabe desenhar.
    await p.abrir([{ version: '1.0', createSurface: { surfaceId: 'mesa', catalogId: 'urn:outro:catalogo', components: [] } }]);
    assert.ok(aviso.textContent.includes('não é uma superfície'));
});

test('T011, RF-01 e RF-08: quem não decide vê só o dossiê da ligação clicada no mapa, e só com a mesa aberta', async (t) => {
    const p = abrirPagina(t, false);
    const clicar = (id) => !p.document.dispatchEvent(
        new p.window.CustomEvent('tv:ligacao-escolhida', { detail: { id }, cancelable: true }));
    assert.equal(clicar(PROPOSTA), false);   // mesa fechada: o dossiê simples do mapa segue
    assert.deepEqual(p.pedidos, []);

    await p.abrir(null);
    assert.deepEqual(p.pedidos, []);   // sem fila para quem não é Super Admin
    assert.equal(p.botao('Fila'), undefined);
    assert.ok(p.texto().includes('Clique em uma ligação do mapa'));

    p.resposta = exemplo('dossie');
    assert.equal(clicar('lig:8899601a18b3'), true);   // a mesa ficou com a ligação
    assert.equal(clicar('host:101'), false);          // o que não é ligação não é com ela
    await p.assentar();
    assert.deepEqual(p.pedidos, [{ abrir: 'dossie', alvo: 'lig:8899601a18b3' }]);
    assert.ok(p.texto().includes('10.1-CRS-POP-ALFAsfp-sfpplus2'));
    assert.ok(p.texto().includes('sfp-sfpplus1 anuncia 10.1-CRS-POP-ALFA em sfp-sfpplus2'));

    p.painel().dispatchEvent(new p.window.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    assert.equal(p.painel().hidden, true);
    assert.equal(clicar('lig:8899601a18b3'), false);
});

test('RD-30: a aba Mapas lista os mapas guardados, e o botão Apagar manda o apagar_mapa do catálogo', async (t) => {
    const p = abrirPagina(t, true);
    await p.abrir(exemplo('fila_vazia'));
    p.resposta = exemplo('mapas');
    p.botao('Mapas').click();
    await p.assentar();
    assert.deepEqual(p.pedidos.at(-1), { abrir: 'mapas' });
    assert.deepEqual(p.erros, []);
    const texto = p.texto();
    for (const parte of [
        'Recortes sugeridos pelo investigador: 1.',                                    // as sugestões, como antes
        'Mapas criados na página ou aceitos: 2.',                                      // e os guardados, embaixo
        'Criado na página · Hosts (2): 10.1-CRS-POP-ALFA, 10.14-RB-LAMBDA',
        'Sugerido pela IA e aceito · Hosts (3): 10.1-CRS-POP-ALFA, 10.2-RB-POP-BETA, 10.14-RB-LAMBDA',
    ]) assert.ok(texto.includes(parte), 'falta na tela: ' + parte);
    assert.ok(!texto.includes('[object'), texto);
    const apagar = () => Array.from(p.painel().querySelectorAll('button')).filter((b) => b.textContent.trim() === 'Apagar');
    assert.equal(apagar().length, 2);

    // Apagar o primeiro: o pedido é o que o catálogo escreve, com o id do item da lista.
    p.resposta = exemplo('mapas_apagado');
    apagar()[0].click();
    await p.assentar();
    const escrito = bloco('pedido', 'apagar_mapa');
    escrito.mensagem.action.timestamp = p.pedidos.at(-1).mensagem.action.timestamp;
    assert.deepEqual(p.pedidos.at(-1), escrito);
    assert.ok(p.texto().includes('Mapa apagado: Anel norte. Os hosts dele continuam no mapa total.'));
    assert.equal(apagar().length, 0);
    assert.deepEqual(p.erros, []);

    // A resposta do salvar_mapa, que o diálogo da página recebe, também é uma tela que a mesa desenha.
    p.resposta = exemplo('mapas_salvo');
    p.botao('Mapas').click();
    await p.assentar();
    assert.ok(p.texto().includes('Mapa criado.'));
    assert.equal(apagar().length, 1);
    assert.deepEqual(p.erros, []);
});

test('RD-27: marcação e Markdown do agente aparecem como texto, em todo componente', async (t) => {
    const p = abrirPagina(t, true);
    const fila = exemplo('fila');
    const dados = fila[1].createSurface.dataModel;
    Object.assign(dados, { posicao: MAU, motivo: MAU });
    Object.assign(dados.ligacao, { nome_a: MAU, nome_b: MAU, porta_a: MAU, porta_b: MAU });
    dados.prato_a = { titulo: MAU, provas: [{ fonte: MAU, peso: 65, texto: MAU }] };
    dados.prato_b.titulo = MAU;
    dados.vizinhanca.nos.forEach((n) => { n.nome = MAU; });
    await p.abrir(fila);

    assert.deepEqual(p.erros, []);
    // Nem a tag vira elemento, nem o Markdown vira link ou negrito (`.a2ui-text` é o `Text` do A2UI).
    assert.equal(p.painel().querySelectorAll('img:not([src^="data:image/svg+xml"]), a, script, iframe, [onerror], .a2ui-text strong').length, 0);
    assert.deepEqual(Array.from(p.painel().querySelectorAll('.tv-pontas strong, .tv-pontas span, .tv-bp-prato li p, .tv-mv-no title'))
        .map((e) => e.textContent), Array(9).fill(MAU));
    // O motivo passa pelo `Text` do A2UI, que não tem renderizador de Markdown (D-05).
    assert.equal(p.texto().split(MAU).length - 1 >= 13, true, p.texto());
});
