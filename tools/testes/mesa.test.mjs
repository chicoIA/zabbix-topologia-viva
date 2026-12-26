// SPDX-License-Identifier: AGPL-3.0-or-later
// Mesa de investigação (feature 006): a lógica pura do painel e dos três
// componentes, os exemplos do contrato com o agente e o peso do pacote.
// Roda só com o node. O pacote desenhando de verdade, com o renderizador A2UI,
// está em mesa-tela.test.mjs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { gzipSync } from 'node:zlib';
import {
    A, ATALHOS, BASICO, CATALOGO, L, MAX_NOS, SUPERFICIES, abertura, atalho, botaoDaAcao, corpo, decisao,
    envelopeDeAcao, inclinacao, leitura, lerResposta, ligacao, prato, texto, urlDoPacote, vizinhanca,
} from '../../assets/js/mesa/logica.js';

const ler = (caminho) => readFileSync(new URL('../../' + caminho, import.meta.url), 'utf8');
const MAU = '<img src=x onerror="alert(1)"> [link](javascript:alert(2))';

// ── Pedido e resposta ───────────────────────────────────────────────────────

test('o POST leva nt_csrf e o pedido em JSON no campo corpo', () => {
    assert.deepEqual(corpo({ abrir: 'fila' }, 'abc'), { nt_csrf: 'abc', corpo: '{"abrir":"fila"}' });
    assert.equal(corpo({ abrir: 'fila' }).nt_csrf, '');
});

test('abertura: só as cinco superfícies, e dossiê só com ligação no formato da RD-29', () => {
    assert.deepEqual(SUPERFICIES.map((s) => abertura(s, 'lig:0f26af6fa189').abrir), SUPERFICIES);
    assert.deepEqual(abertura('dossie', 'lig:0f26af6fa189'), { abrir: 'dossie', alvo: 'lig:0f26af6fa189' });
    assert.equal(abertura('dossie'), null);
    assert.equal(abertura('dossie', 'lig:XYZ'), null);
    assert.equal(abertura('config'), null);
    assert.deepEqual(abertura('fila', 'qualquer'), { abrir: 'fila' });
});

test('envelope de ação: os cinco campos do A2UI 1.0, e nada além', () => {
    const e = envelopeDeAcao({
        name: 'aceitar_ligacao', surfaceId: 'mesa', sourceComponentId: 'aceitar',
        timestamp: '2026-12-23T06:00:00.000Z', context: { id: 'lig:0f26af6fa189' },
        usuario: { id: '1', super: true }, metadata: {},
    });
    assert.deepEqual(e, {
        version: '1.0',
        action: {
            name: 'aceitar_ligacao', surfaceId: 'mesa', sourceComponentId: 'aceitar',
            timestamp: '2026-12-23T06:00:00.000Z', context: { id: 'lig:0f26af6fa189' },
        },
    });
});

test('resposta: array de mensagens 1.0 aceitas é sucesso; o resto é falha', () => {
    const boa = [{ version: '1.0', deleteSurface: { surfaceId: 'mesa' } }, { version: '1.0', createSurface: { surfaceId: 'mesa' } }];
    assert.deepEqual(lerResposta(boa), { envelopes: boa });
    assert.deepEqual(lerResposta({ erro: 'proibido', detalhe: 'Seu perfil não pode fazer isso.' }),
        { erro: 'proibido', detalhe: 'Seu perfil não pode fazer isso.' });
    assert.equal(lerResposta(null).erro, 'sem_resposta');
    assert.equal(lerResposta('<html>').erro, 'sem_resposta');
    assert.equal(lerResposta({}).erro, 'sem_resposta');
    assert.equal(lerResposta([]).erro, 'resposta_invalida');
    // Outra versão, outro tipo de mensagem ou chave a mais: a mesa não desenha.
    assert.equal(lerResposta([{ version: 'v0.9', createSurface: {} }]).erro, 'resposta_invalida');
    assert.equal(lerResposta([{ version: '1.0', callRendererFunction: {} }]).erro, 'resposta_invalida');
    assert.equal(lerResposta([{ version: '1.0', createSurface: {}, usuario: {} }]).erro, 'resposta_invalida');
    assert.equal(lerResposta([boa[0], 'texto']).erro, 'resposta_invalida');
});

test('decisão: avisa o mapa só nas ações que mudam o mapa', () => {
    assert.deepEqual(decisao({ name: 'aceitar_ligacao', context: { id: 'lig:0f26af6fa189' } }),
        { id: 'lig:0f26af6fa189', acao: 'aceitar_ligacao' });
    assert.deepEqual(decisao({ name: 'resolver_conflito', context: { vencedora: 'lig:aaaaaaaaaaaa', perdedora: 'lig:bbbbbbbbbbbb' } }),
        { id: 'lig:aaaaaaaaaaaa', acao: 'resolver_conflito' });
    assert.deepEqual(decisao({ name: 'aceitar_mapa', context: { id: 'ia:1', nome: 'POP' } }), { id: 'ia:1', acao: 'aceitar_mapa' });
    // RD-30: o mapa criado na página e o apagado mudam a lista de mapas. O que nasce ainda não tem id.
    assert.deepEqual(decisao({ name: 'salvar_mapa', context: { nome: 'Anel norte', hosts: ['101', '114'] } }), { id: null, acao: 'salvar_mapa' });
    assert.deepEqual(decisao({ name: 'salvar_mapa', context: { id: 'manual:3f9a1c0b7e2d', nome: 'Anel norte', hosts: ['101'] } }),
        { id: 'manual:3f9a1c0b7e2d', acao: 'salvar_mapa' });
    assert.deepEqual(decisao({ name: 'apagar_mapa', context: { id: 'ia:0123456789ab' } }), { id: 'ia:0123456789ab', acao: 'apagar_mapa' });
    assert.equal(decisao({ name: 'pular_ligacao', context: { id: 'lig:0f26af6fa189' } }), null);
    assert.equal(decisao({ name: 'abrir_dossie', context: { id: 'lig:0f26af6fa189' } }), null);
    assert.equal(decisao(undefined), null);
});

test('o pacote da mesa mora ao lado do pacote do mapa', () => {
    assert.equal(urlDoPacote('modules/topologia_viva/assets/js/dist/nt-viva.js?v=17'),
        'modules/topologia_viva/assets/js/dist/nt-mesa.js?v=17');
    assert.equal(urlDoPacote('outro.js'), '');
    assert.equal(urlDoPacote(null), '');
});

// ── Atalhos ─────────────────────────────────────────────────────────────────

test('atalhos: A aceita, R rejeita, P pula; não vale em campo, com modificador nem com tecla presa', () => {
    const tecla = (key, extra) => atalho(Object.assign({ key, target: { tagName: 'DIV' } }, extra));
    assert.equal(tecla('a'), 'aceitar_ligacao');
    assert.equal(tecla('R'), 'rejeitar_ligacao');
    assert.equal(tecla('p'), 'pular_ligacao');
    assert.equal(tecla('x'), null);
    assert.equal(tecla('constructor'), null);
    assert.equal(tecla('a', { ctrlKey: true }), null);
    assert.equal(tecla('a', { metaKey: true }), null);
    assert.equal(tecla('a', { altKey: true }), null);
    assert.equal(tecla('a', { repeat: true }), null);
    assert.equal(tecla('a', { target: { tagName: 'INPUT' } }), null);
    assert.equal(tecla('a', { target: { tagName: 'TEXTAREA' } }), null);
    assert.equal(tecla('a', { target: { tagName: 'DIV', isContentEditable: true } }), null);
});

test('o atalho aciona o Button que dispara a ação, e só ele', () => {
    const componentes = [
        { id: 'root', type: 'Column', properties: { children: ['aceitar', 'pular'] } },
        { id: 'falso', type: 'Text', properties: { action: { event: { name: 'aceitar_ligacao' } } } },
        { id: 'aceitar', type: 'Button', properties: { action: { event: { name: 'aceitar_ligacao', context: { id: 'x' } } } } },
        { id: 'pular', type: 'Button', properties: { action: { event: { name: 'pular_ligacao' } } } },
    ];
    assert.equal(botaoDaAcao(componentes, 'aceitar_ligacao'), 'aceitar');
    assert.equal(botaoDaAcao(new Set(componentes).values(), 'pular_ligacao'), 'pular');
    assert.equal(botaoDaAcao(componentes, 'rejeitar_ligacao'), null);
    assert.equal(botaoDaAcao(undefined, 'aceitar_ligacao'), null);
});

// ── CartaoLigacao ───────────────────────────────────────────────────────────

test('cartão: a ligação do esquema passa inteira, e a frase diz o estado', () => {
    const l = ligacao({
        id: 'lig:0f26af6fa189', nome_a: '10.4-SWT-DELTA', porta_a: 'gigabit-ethernet-1/1/5', nome_b: '10.11-SWT-TETA',
        porta_b: null, camada: 'fisica', transporte: ['radio'], estado: 'queda', epicentro: true,
        confianca: 55, veredito: 'provavel', conflito: true,
    });
    assert.equal(l.id, 'lig:0f26af6fa189');
    assert.equal(l.porta_b, '');
    assert.equal(leitura(l), 'Física · rádio · ✂ caiu · epicentro · confiança 55 de 100 · provável · em conflito');
    assert.equal(leitura(ligacao({ nome_a: 'A', nome_b: 'B', camada: 'internet', transporte: ['udp', 'tcp'], estado: 'vivo' })),
        'UDP · TCP · gerência · UP');
    // 013, RF-11: o cartão diz o tipo com o nome do mapa.
    assert.equal(leitura(ligacao({ camada: 'virtual', transporte: ['udp'], tecnologia: 'wireguard', estado: 'vivo' })), 'WireGuard · UDP · UP');
});

test('cartão: o que não está nas listas fechadas vira o padrão, e texto continua texto (RD-27)', () => {
    const l = ligacao({
        id: MAU, nome_a: MAU, porta_a: { toString: () => MAU }, camada: '" onmouseover="x', transporte: [MAU, 'vpn'],
        tecnologia: MAU, estado: 'explodiu', confianca: '99', veredito: MAU, conflito: 'sim', epicentro: 1,
    });
    assert.deepEqual(l, {
        id: '', nome_a: MAU, nome_b: '?', porta_a: '', porta_b: '', camada: 'fisica', transporte: ['vpn'],
        tecnologia: '', estado: 'desconhecido', epicentro: false, confianca: null, veredito: '', conflito: false,
    });
    assert.equal(ligacao({ confianca: 250 }).confianca, 100);
    assert.equal(ligacao({ confianca: -3 }).confianca, 0);
    assert.deepEqual(Object.keys(ligacao('texto')), Object.keys(l));
    assert.equal(texto('x'.repeat(300)).length, 200);
    assert.equal(texto(7), '7');
    assert.equal(texto(['a']), '');
});

// ── BalancaDeProvas ─────────────────────────────────────────────────────────

test('balança: o prato pesa a prova mais forte e a trave pende para ele', () => {
    const a = prato({ titulo: '10.4-SWT-DELTA', provas: [{ fonte: 'descricao', peso: 65, texto: 'x' }, { fonte: 'ia', peso: 45, texto: 'y' }] });
    const b = prato({ titulo: '10.13-SWT-IOTA', provas: [{ fonte: 'lldp', peso: 90, texto: 'z' }] });
    assert.equal(a.peso, 65);
    assert.equal(b.peso, 90);
    assert.ok(inclinacao(a.peso, b.peso) > 0, 'positivo: desce o prato B');
    assert.ok(inclinacao(b.peso, a.peso) < 0);
    assert.equal(inclinacao(90, 90), 0);
    assert.equal(inclinacao(90, 89), -1, 'diferença pequena ainda pende');
    assert.equal(inclinacao(0, 100), 12);
    assert.equal(inclinacao(100, 0), -12);
});

test('balança: prato torto não quebra nem deixa passar o que não é texto ou número', () => {
    assert.deepEqual(prato(null), { titulo: '?', provas: [], ocultas: 0, peso: 0 });
    const p = prato({ titulo: MAU, provas: [{ fonte: MAU, texto: MAU, peso: '90' }, 'solta', { peso: 400 }] });
    assert.equal(p.titulo, MAU);
    assert.deepEqual(p.provas[0], { fonte: MAU.slice(0, 23) + '…', texto: MAU, peso: 0 });
    assert.deepEqual(p.provas[1], { fonte: '?', texto: '', peso: 0 });
    assert.equal(p.provas[2].peso, 100);
    const cheio = prato({ titulo: 'x', provas: Array.from({ length: 15 }, () => ({ fonte: 'lldp', peso: 90, texto: 't' })) });
    assert.equal(cheio.provas.length, 12);
    assert.equal(cheio.ocultas, 3);
});

// ── MiniVizinhanca ──────────────────────────────────────────────────────────

const no = (n) => ({ id: 'host:' + n, nome: 'SWT-' + n });

test('vizinhança: as pontas da proposta no centro, cada vizinho do lado da sua ponta', () => {
    const v = vizinhanca([no(3), no(1), no(2), no(4), no(5)], [
        { a: 'host:1', b: 'host:2', proposta: true },
        { a: 'host:3', b: 'host:1' }, { a: 'host:2', b: 'host:4' },
        { a: 'host:5', b: 'host:1' }, { a: 'host:5', b: 'host:2' },
        { a: 'host:1', b: 'host:99' },
    ]);
    const por = Object.fromEntries(v.nos.map((n) => [n.id, n]));
    assert.deepEqual(v.nos.filter((n) => n.ponta).map((n) => n.id), ['host:1', 'host:2']);
    assert.equal(por['host:1'].y, por['host:2'].y);
    assert.ok(por['host:1'].x < por['host:2'].x);
    assert.ok(por['host:3'].x < por['host:1'].x, 'vizinho só de A fica à esquerda de A');
    assert.ok(por['host:4'].x > por['host:2'].x, 'vizinho só de B fica à direita de B');
    assert.ok(por['host:5'].x > por['host:1'].x && por['host:5'].x < por['host:2'].x, 'vizinho dos dois fica no meio');
    assert.equal(v.arestas.length, 5, 'ligação para nó que não veio é descartada');
    assert.deepEqual(v.arestas.filter((x) => x.proposta).length, 1);
    assert.equal(v.ocultos, 0);
    v.nos.forEach((n) => assert.ok(n.x >= 10 && n.x <= L - 10 && n.y >= 10 && n.y <= 190 && n.ty > 0 && n.ty < 200, n.id + ' cabe no desenho'));
    // O nome do vizinho ao lado da ponta não escreve sobre o nome dela.
    assert.notEqual(por['host:3'].ty, por['host:1'].ty);
});

test('vizinhança: no máximo 12 nós, sem nunca cortar as pontas; `foco` centra sem tracejar', () => {
    const muitos = Array.from({ length: 20 }, (_, i) => no(i));
    const v = vizinhanca(muitos, [{ a: 'host:18', b: 'host:19', foco: true }]);
    assert.equal(v.nos.length, MAX_NOS);
    assert.equal(v.ocultos, 8);
    // Dez vizinhos do mesmo lado: em coluna, com o nome para fora, e nenhum ícone nem nome encosta no seguinte.
    const cheia = vizinhanca(muitos, [{ a: 'host:0', b: 'host:1', foco: true }, ...muitos.slice(2, 12).map((n) => ({ a: 'host:1', b: n.id }))]), lado = cheia.nos.filter((n) => !n.ponta);
    assert.deepEqual([lado.length, new Set(lado.map((n) => n.x)).size, lado[0].ancora, lado[0].tx > lado[0].x], [10, 1, 'start', true]);
    lado.slice(1).forEach((n, i) => assert.ok(n.y - lado[i].y >= 17 && n.y <= A - 16 && lado[0].y >= 16, n.id));
    assert.deepEqual(v.nos.filter((n) => n.ponta).map((n) => n.id), ['host:18', 'host:19']);
    assert.deepEqual(v.arestas.map((x) => [x.foco, x.proposta]), [[true, false]]);
});

test('vizinhança: sem ligação em foco vai em roda; entrada torta dá desenho vazio', () => {
    const v = vizinhanca([no(1), no(2), no(3), no(1), { nome: 'sem id' }], [{ a: 'host:1', b: 'host:2' }, { a: 'host:3', b: 'host:3' }]);
    assert.equal(v.nos.length, 3);
    assert.equal(v.nos.some((n) => n.ponta), false);
    assert.equal(v.arestas.length, 1);
    assert.deepEqual(vizinhanca(null, 'x'), { nos: [], arestas: [], ocultos: 0 });
    assert.equal(vizinhanca([{ id: 'host:1', nome: MAU }], []).nos[0].nome, MAU);
    assert.equal(vizinhanca([{ id: 'constructor', nome: 'x' }, { id: '__proto__', nome: 'y' }], [{ a: 'constructor', b: '__proto__', foco: true }]).arestas.length, 1);
});

// ── Contrato com o agente (catalogo.md) ─────────────────────────────────────

const contrato = ler('_reversa_forward/006-mesa-a2ui/catalogo.md');
const blocos = {};
for (const m of contrato.matchAll(/```json (exemplo|documento|pedido)=(\w+)\n([\s\S]*?)\n```/g)) blocos[m[1] + ':' + m[2]] = JSON.parse(m[3]);

const PADRAO = ['Text', 'Row', 'Column', 'List', 'Card', 'Divider', 'Button', 'TextField'];
const PROPRIOS = Object.keys(blocos['documento:catalogo'].components);
const ACOES = ['aceitar_ligacao', 'rejeitar_ligacao', 'pular_ligacao', 'resolver_conflito', 'aceitar_mapa', 'salvar_mapa',
    'apagar_mapa', 'abrir_dossie'];

function visitar(valor, fn) {
    fn(valor);
    if (valor && typeof valor === 'object') Object.values(valor).forEach((v) => visitar(v, fn));
}

test('contrato: há um exemplo para cada superfície, e o catálogo próprio tem os três componentes', () => {
    SUPERFICIES.forEach((s) => assert.ok(blocos['exemplo:' + s], 'falta o exemplo de ' + s));
    assert.deepEqual(PROPRIOS, ['CartaoLigacao', 'BalancaDeProvas', 'MiniVizinhanca']);
    assert.equal(blocos['documento:catalogo'].catalogId, CATALOGO);
});

for (const chave of Object.keys(blocos).filter((c) => c.indexOf('exemplo:') === 0)) {
    test('contrato: ' + chave + ' só usa o que a mesa aceita', () => {
        const envelopes = blocos[chave];
        assert.deepEqual(lerResposta(envelopes), { envelopes });
        assert.deepEqual(envelopes[0], { version: '1.0', deleteSurface: { surfaceId: 'mesa' } });
        const s = envelopes[1].createSurface;
        assert.equal(s.surfaceId, 'mesa');
        assert.equal(s.catalogId, BASICO);

        const ids = s.components.map((c) => c.id);
        assert.equal(new Set(ids).size, ids.length, 'id repetido');
        assert.ok(ids.includes('root'), 'falta o root');
        const citados = new Set(['root']);
        s.components.forEach((c) => {
            assert.match(c.id, /^[\p{XID_Start}_]\p{XID_Continue}*$/u, 'id tem de ser identificador: ' + c.id);
            if (PROPRIOS.includes(c.component)) assert.equal(c['@catalogId'], CATALOGO, c.id + ' sem @catalogId');
            else assert.ok(PADRAO.includes(c.component) && !('@catalogId' in c), c.id + ': ' + c.component + ' não é aceito');
            [].concat(c.child || [], Array.isArray(c.children) ? c.children : (c.children ? [c.children.componentId] : []))
                .forEach((filho) => citados.add(filho));
            const evento = c.action && c.action.event;
            if (c.action) {
                assert.ok(ACOES.includes(evento.name), 'ação fora da lista: ' + JSON.stringify(c.action));
                // O portão do PHP recusa contexto vazio.
                assert.ok(Object.keys(evento.context).length > 0, c.id + ': ação sem contexto');
            }
        });
        assert.deepEqual([...citados].sort(), [...ids].sort(), 'componente solto ou referência sem dono');

        visitar(envelopes, (v) => {
            // O PHP decodifica e reescreve o JSON: `{}` chegaria ao navegador como `[]`.
            if (v && typeof v === 'object' && !Array.isArray(v)) assert.ok(Object.keys(v).length > 0, 'objeto vazio');
            assert.ok(!(v && typeof v === 'object' && '@call' in v), 'a mesa não tem funções');
        });
    });
}

test('contrato, RD-30: o pedido de salvar_mapa e de apagar_mapa sai de envelopeDeAcao e de corpo como o catálogo escreve', () => {
    // O diálogo "Criar mapa" da página monta o pedido com as duas funções, a partir do que está no catálogo.
    for (const nome of ['salvar_mapa', 'apagar_mapa']) {
        const pedido = blocos['pedido:' + nome];
        assert.equal(pedido.mensagem.action.name, nome);
        assert.ok(ACOES.includes(nome));
        assert.deepEqual({ mensagem: envelopeDeAcao(pedido.mensagem.action) }, pedido);
        const campos = corpo(pedido, 'ficha');
        assert.deepEqual([Object.keys(campos), campos.nt_csrf, JSON.parse(campos.corpo)], [['nt_csrf', 'corpo'], 'ficha', pedido]);
    }
    // O maior mapa que o contrato aceita, 500 hostids de 20 dígitos e 20 tags de 255 letras de 4 bytes, cabe nos 64 KB de `corpo` que o PHP lê.
    const maior = { mensagem: envelopeDeAcao({ name: 'salvar_mapa', surfaceId: 'mesa', sourceComponentId: 'criar_mapa',
        timestamp: '2026-12-24T18:30:00.000Z', context: { id: 'manual:3f9a1c0b7e2d', nome: 'á'.repeat(40),
            hosts: Array.from({ length: 500 }, (_, n) => '9'.repeat(17) + String(n).padStart(3, '0')),
            tags: Array(20).fill({ tag: '📡'.repeat(255), valor: '📡'.repeat(255) }) } }) };
    assert.ok(new TextEncoder().encode(corpo(maior, 'ficha').corpo).length < 65536);
    // Os exemplos de resposta trazem o que o diálogo lê: `aviso` sempre, e `salvo` só quando gravou.
    const dados = (nome) => blocos['exemplo:' + nome][1].createSurface.dataModel;
    assert.match(dados('mapas_salvo').salvo, /^manual:[0-9a-f]{12}$/);
    assert.equal(typeof dados('mapas_salvo').aviso, 'string');
    assert.equal('salvo' in dados('mapas_apagado'), false);
    assert.equal(typeof dados('mapas_apagado').aviso, 'string');
});

// ── Texto é texto (RD-27) ───────────────────────────────────────────────────
// O `ci:xss` procura HTML montado à mão e o `ci:eslint`, os destinos do DOM;
// nenhum dos dois conhece as diretivas do Lit que aceitam marcação crua.

test('RD-27: nenhum arquivo da mesa usa porta de HTML cru, do Lit ou do DOM', () => {
    const arquivos = readdirSync(new URL('../../assets/js/mesa/', import.meta.url));
    assert.ok(arquivos.includes('catalogo.js'));
    for (const arquivo of arquivos) {
        assert.doesNotMatch(ler('assets/js/mesa/' + arquivo),
            /unsafe(HTML|SVG|MathML|Static)|\.(inner|outer)HTML|insertAdjacentHTML|document\.write/, arquivo);
    }
});

// ── Peso e carga sob demanda (requirements, seção 6) ────────────────────────

test('a mesa comprimida cabe em 250 KB', () => {
    const kb = gzipSync(readFileSync(new URL('../../assets/js/dist/nt-mesa.js', import.meta.url))).length / 1024;
    assert.ok(kb <= 250, 'nt-mesa.js comprimido: ' + kb.toFixed(1) + ' KB');
});

test('a página abre sem baixar a mesa: nem a view nem o pacote do mapa a trazem', () => {
    assert.equal(ler('views/topologia.viva.view.php').includes('nt-mesa'), false);
    const mapa = ler('assets/js/dist/nt-viva.js');
    assert.equal(mapa.includes('a2ui'), false);
    assert.equal(ler('assets/js/dist/nt-mesa.js').includes('a2ui-surface'), true);
    // Sem renderizador de Markdown entre as dependências (D-05).
    assert.equal(ler('package.json').includes('"@a2ui/markdown-it"'), false);
});

test('os atalhos são os três do requisito', () => {
    assert.deepEqual(ATALHOS, { a: 'aceitar_ligacao', r: 'rejeitar_ligacao', p: 'pular_ligacao' });
});
