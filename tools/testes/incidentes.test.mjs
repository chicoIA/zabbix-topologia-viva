// SPDX-License-Identifier: AGPL-3.0-or-later
// Faixa de incidentes (RF-05, RD-24) e selo de dado velho (RF-10), contra a amostra.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { agrupar, selo } from '../../assets/js/viva/incidentes.js';
import { recorte, resposta } from './amostra.mjs';

const TETA = 'host:111', KAPA = 'host:112', EPICENTRO = 'lig:0f26af6fa189';
const ALFA = 'host:101', LAMBDA = 'host:114', SEGMENTO = 'segmento:101:sfp-sfpplus1';
const ALFA_BETA = 'lig:8899601a18b3', ALFA_SEGMENTO = 'lig:92f9722970b4', LAMBDA_SEGMENTO = 'lig:54d7450f2abe';
const textos = (t) => agrupar(t).map((i) => i.texto);
const no = (t, id) => t.nos.find((n) => n.id === id);
const ligar = (t, id, estado) => Object.assign(t.ligacoes.find((l) => l.id === id), { estado, epicentro: estado === 'queda' });

test('epicentro no meio da rota: um único item, pelo host caído', () => {
    const quedas = agrupar(resposta()).filter((i) => i.tipo === 'queda');
    assert.equal(quedas.length, 1);
    assert.equal(quedas[0].texto, '10.11-SWT-TETA parou · 1 na sombra');
    assert.deepEqual(quedas[0].foco, [TETA, EPICENTRO]);
});

test('RD-24: host caído com várias ligações para vivos continua um item só', () => {
    const t = resposta();
    t.ligacoes.push({ ...t.ligacoes.find((l) => l.id === EPICENTRO), id: 'lig:aaaaaaaaaaaa', a: 'host:103', b: TETA });
    const quedas = agrupar(t).filter((i) => i.tipo === 'queda');
    assert.equal(quedas.length, 1);
    assert.deepEqual(quedas[0].foco, [TETA, EPICENTRO, 'lig:aaaaaaaaaaaa']);
});

test('porta caída entre dois hosts vivos vira item da porta', () => {
    const t = resposta();
    t.nos.find((n) => n.id === 'host:103').portas[0].estado = 'down';
    Object.assign(t.ligacoes.find((l) => l.id === 'lig:c4fa67f05489'), { estado: 'queda', epicentro: true });
    assert.ok(textos(t).includes('10.3-SWT-GAMA: porta Eth-Trunk1 caiu'));
});

// Os três casos de segmento vêm como o agente manda (RD-22, RD-23): o segmento
// repete o dono, ou fica em queda se a porta dona estiver down.
test('segmento com a porta dona caída: o item é da porta e diz de qual host', () => {
    const t = resposta();
    no(t, ALFA).portas.find((p) => p.nome === 'sfp-sfpplus1').estado = 'down';
    no(t, SEGMENTO).estado = 'queda';
    ligar(t, ALFA_SEGMENTO, 'queda');
    ligar(t, LAMBDA_SEGMENTO, 'queda');
    const porta = agrupar(t).filter((i) => i.tipo === 'porta');
    assert.deepEqual(porta.map((i) => i.texto), ['10.1-CRS-POP-ALFA: porta sfp-sfpplus1 caiu']);
    assert.deepEqual(porta[0].foco, [ALFA_SEGMENTO, LAMBDA_SEGMENTO]);
    assert.ok(!textos(t).some((x) => x.includes('Segmento')));

    // Quem caiu atrás do segmento é sombra da porta, não outro incidente.
    no(t, LAMBDA).estado = 'queda';
    ligar(t, LAMBDA_SEGMENTO, 'sombra');
    assert.deepEqual(textos(t).filter((x) => /ALFA|LAMBDA|Segmento/.test(x)),
        ['10.1-CRS-POP-ALFA: porta sfp-sfpplus1 caiu · 1 na sombra']);
});

test('dono do segmento caído: uma causa, um item, e o segmento não conta na sombra', () => {
    const t = resposta();
    no(t, ALFA).estado = 'queda';
    no(t, SEGMENTO).estado = 'queda';
    ligar(t, ALFA_BETA, 'queda');
    ligar(t, ALFA_SEGMENTO, 'sombra');
    ligar(t, LAMBDA_SEGMENTO, 'queda');
    const doAlfa = (u) => agrupar(u).filter((i) => /ALFA|LAMBDA|Segmento/.test(i.texto));
    assert.deepEqual(doAlfa(t).map((i) => i.texto), ['10.1-CRS-POP-ALFA parou']);
    assert.deepEqual(doAlfa(t)[0].foco, [ALFA, ALFA_BETA, LAMBDA_SEGMENTO]);

    no(t, LAMBDA).estado = 'queda';
    ligar(t, LAMBDA_SEGMENTO, 'sombra');
    assert.deepEqual(doAlfa(t).map((i) => i.texto), ['10.1-CRS-POP-ALFA parou · 1 na sombra']);
});

// A 1 salto da KAPA só vêm ela e a TETA, com a ligação em sombra: DELTA, o
// vizinho vivo, fica fora, e o epicentro some da resposta.
test('recorte sem o vizinho vivo: a causa é quem está na borda, em qualquer ordem de nós e de ids', () => {
    const esperado = ['10.11-SWT-TETA parou · 1 na sombra'];
    const t = recorte('vizinhanca:112', [TETA, KAPA]);
    assert.deepEqual(textos(t), esperado);
    t.nos.reverse();
    assert.deepEqual(textos(t), esperado);

    // Os mesmos dois hosts com os hostids trocados: o centro passa a ser o 111.
    const trocado = (id) => ({ [TETA]: KAPA, [KAPA]: TETA }[id] || id);
    const u = recorte('vizinhanca:111', [TETA, KAPA]);
    u.nos.forEach((n) => { n.id = trocado(n.id); });
    u.ligacoes.forEach((l) => Object.assign(l, { a: trocado(l.a), b: trocado(l.b) }));
    assert.deepEqual(textos(u), esperado);
    u.nos.reverse();
    assert.deepEqual(textos(u), esperado);
});

test('grupo caído sem epicentro e sem centro (mapa, permissão parcial): a ordem da resposta não muda a escolha', () => {
    const t = recorte('5', [TETA, KAPA]);
    const antes = agrupar(t);
    assert.equal(antes.length, 1);
    assert.equal(antes[0].sombra, 1);
    t.nos.reverse();
    assert.deepEqual(agrupar(t), antes);
});

test('host caído sem epicentro e fora de toda sombra também aparece', () => {
    const t = resposta();
    t.nos.find((n) => n.id === 'host:109').estado = 'queda';   // só tem ligação de gerência
    assert.ok(textos(t).includes('SITE-INSTITUCIONAL parou'));
});

test('permissão parcial: sem TETA na resposta, não há item dele', () => {
    const t = resposta();
    t.nos = t.nos.filter((n) => n.id !== TETA);
    t.ligacoes = t.ligacoes.filter((l) => l.a !== TETA && l.b !== TETA);
    assert.ok(!textos(t).some((x) => x.includes('TETA')));
});

// A amostra traz `medido_por` como o agente manda (agente/estado.py): o proxy-um
// mede todos, menos a OLT-KSI, que é do proxy-dois, fora do ar. `cegar` muda
// quem mede e cega o host.
const UM = { id: 'proxy:1', nome: 'proxy-um', estado: 'vivo' };
const DOIS = { id: 'proxy:2', nome: 'proxy-dois', estado: 'queda' };
const cegar = (t, id, medidor) => Object.assign(no(t, id), { estado: 'cego', medido_por: { ...medidor } });
const semVisao = (t) => textos(t).filter((x) => /proxy|visão/i.test(x));

test('proxy fora: os cegos se agrupam pelo medido_por, com ou sem linha até o proxy', () => {
    const t = resposta();
    cegar(t, 'host:110', DOIS);   // o órfão: tem a linha de gerência (RD-21)
    assert.deepEqual(semVisao(t), ['Sem visão de 1 host: proxy proxy-dois fora']);

    cegar(t, 'host:107', DOIS);   // ligados por rádio um ao outro: nenhuma linha até o proxy
    cegar(t, 'host:108', DOIS);
    const item = agrupar(t).find((i) => i.tipo === 'proxy');
    assert.equal(item.texto, 'Sem visão de 3 hosts: proxy proxy-dois fora');
    assert.deepEqual(item.foco, ['proxy:2', 'host:107', 'host:108', 'host:110']);

    // Recorte em que o nó do proxy nem vem: a faixa diz o mesmo.
    const r = { ...t, nos: t.nos.filter((n) => ['host:107', 'host:108'].includes(n.id)), ligacoes: [] };
    assert.deepEqual(textos(r), ['Sem visão de 2 hosts: proxy proxy-dois fora']);
});

test('cego medido por quem está de pé entra na contagem sem causa; proxy caído sem cego à vista continua na faixa', () => {
    const t = resposta();
    cegar(t, 'host:105', UM);
    cegar(t, 'host:106', UM);
    cegar(t, 'host:110', DOIS);
    const cego = agrupar(t).find((i) => i.tipo === 'cego');
    assert.equal(cego.texto, 'Sem visão de 2 hosts');
    assert.deepEqual(cego.foco, ['host:105', 'host:106']);

    t.nos = t.nos.filter((n) => n.estado !== 'cego');   // os cegos ficaram fora da permissão
    assert.deepEqual(semVisao(t), ['Proxy proxy-dois fora']);
    // Resposta sem o campo: o cego não é atribuído ao proxy por palpite.
    const sem = resposta();
    sem.nos.forEach((n) => { delete n.medido_por; });
    assert.deepEqual(semVisao(sem), ['Proxy proxy-dois fora', 'Sem visão de 1 host']);
});

test('amostra: só o host diz quem o mede, com id, nome e estado (topologia.schema.json)', () => {
    const t = resposta();
    t.nos.forEach((n) => assert.equal('medido_por' in n, n.tipo === 'host', n.id));
    t.nos.filter((n) => n.tipo === 'host').forEach((n) => {
        assert.deepEqual(Object.keys(n.medido_por), ['id', 'nome', 'estado'], n.id);
        assert.match(n.medido_por.id, /^(proxy:[0-9]+|servidor)$/, n.id);
    });
    assert.deepEqual(no(t, 'host:101').medido_por, UM);
    assert.deepEqual(no(t, 'host:110').medido_por, DOIS);
    // Sem mexer em nada, a faixa já aponta a causa do host cego.
    assert.deepEqual(semVisao(t), ['Sem visão de 1 host: proxy proxy-dois fora']);
});

test('rede saudável: faixa vazia', () => {
    const t = resposta();
    t.nos.forEach((n) => { n.estado = 'vivo'; });
    t.ligacoes.forEach((l) => { l.estado = 'vivo'; l.epicentro = false; });
    assert.deepEqual(agrupar(t), []);
});

test('ordem: a maior sombra vem primeiro', () => {
    const t = resposta();
    t.nos.find((n) => n.id === 'host:109').estado = 'queda';
    assert.deepEqual(textos(t).slice(0, 2), ['10.11-SWT-TETA parou · 1 na sombra', 'SITE-INSTITUCIONAL parou']);
});

test('selo: dado novo não avisa; dado velho ou duas falhas seguidas avisam', () => {
    const agora = 1800000000;
    assert.equal(selo(agora, agora - 30, 180, 0), '');
    assert.equal(selo(agora, agora - 30, 180, 1), '');
    assert.equal(selo(agora, agora - 250, 180, 0), 'Sem atualização há 4 min');
    assert.equal(selo(agora, agora - 30, 180, 2), 'Sem atualização há 1 min');
    assert.equal(selo(agora, null, 180, 5), '');   // nunca houve mapa bom: quem fala é a mensagem de erro
});
