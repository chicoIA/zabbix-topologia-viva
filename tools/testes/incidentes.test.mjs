// SPDX-License-Identifier: AGPL-3.0-or-later
// As interrupções (013, RF-07; RD-24) e o selo de dado velho (RF-10), contra a amostra.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { agrupar, causas, faz, selo } from '../../assets/js/viva/incidentes.js';
import { recorte, resposta } from './amostra.mjs';

const TETA = 'host:111', KAPA = 'host:112', EPICENTRO = 'lig:0f26af6fa189';
const ALFA = 'host:101', LAMBDA = 'host:114', SEGMENTO = 'segmento:101:sfp-sfpplus1';
const ALFA_BETA = 'lig:8899601a18b3', ALFA_SEGMENTO = 'lig:92f9722970b4', LAMBDA_SEGMENTO = 'lig:54d7450f2abe';
const comSombra = (i) => i.texto + (i.sombra ? ' · ' + i.sombra + ' na sombra' : '');
const textos = (t) => agrupar(t).map(comSombra);
const no = (t, id) => t.nos.find((n) => n.id === id);
const ligar = (t, id, estado) => Object.assign(t.ligacoes.find((l) => l.id === id), { estado, epicentro: estado === 'queda' });

test('epicentro no meio da rota: um único item, pelo host caído', () => {
    const quedas = agrupar(resposta()).filter((i) => i.tipo === 'queda');
    assert.equal(quedas.length, 1);
    assert.equal(comSombra(quedas[0]), '10.11-SWT-TETA parou · 1 na sombra');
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
    const doAlfa = (u) => agrupar(u).filter((i) => /ALFA|LAMBDA|Segmento/.test(i.texto)).map((i) => ({ ...i, texto: comSombra(i) }));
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
    assert.deepEqual(semVisao(t), ['Sem visão de 1 host: proxy-dois fora']);
    // Zabbix 8.0, sem acesso ao proxy: a frase do PHP já diz que é um.
    const oculto = JSON.parse(JSON.stringify(t).replaceAll('proxy-dois', 'proxy sem acesso'));
    assert.deepEqual(semVisao(oculto), ['Sem visão de 1 host: proxy sem acesso fora']);
    // A palavra só entra se o nome não começa por ela.
    [['prx-2', 'proxy prx-2'], ['proxy4', 'proxy4'], ['proxylab', 'proxy proxylab']].forEach(([nome, dito]) => assert.deepEqual(
        semVisao(JSON.parse(JSON.stringify(t).replaceAll('proxy-dois', nome))), [`Sem visão de 1 host: ${dito} fora`]));
    oculto.nos = oculto.nos.filter((n) => n.tipo === 'proxy');
    assert.deepEqual(semVisao({ ...oculto, ligacoes: [] }), ['Proxy sem acesso fora']);

    cegar(t, 'host:107', DOIS);   // ligados por rádio um ao outro: nenhuma linha até o proxy
    cegar(t, 'host:108', DOIS);
    const item = agrupar(t).find((i) => i.tipo === 'proxy');
    assert.equal(item.texto, 'Sem visão de 3 hosts: proxy-dois fora');
    assert.deepEqual(item.foco, ['proxy:2', 'host:107', 'host:108', 'host:110']);

    // Recorte em que o nó do proxy nem vem: a lista diz o mesmo.
    const r = { ...t, nos: t.nos.filter((n) => ['host:107', 'host:108'].includes(n.id)), ligacoes: [] };
    assert.deepEqual(textos(r), ['Sem visão de 2 hosts: proxy-dois fora']);
});

test('cego medido por quem está de pé entra na contagem sem causa; proxy caído sem cego à vista continua na lista', () => {
    const t = resposta();
    cegar(t, 'host:105', UM);
    cegar(t, 'host:106', UM);
    cegar(t, 'host:110', DOIS);
    const cego = agrupar(t).find((i) => i.tipo === 'cego');
    assert.equal(cego.texto, 'Sem visão de 2 hosts');
    assert.deepEqual(cego.foco, ['host:105', 'host:106']);

    t.nos = t.nos.filter((n) => n.estado !== 'cego');   // os cegos ficaram fora da permissão
    assert.deepEqual(semVisao(t), ['Proxy-dois fora']);
    // Resposta sem o campo: o cego não é atribuído ao proxy por palpite.
    const sem = resposta();
    sem.nos.forEach((n) => { delete n.medido_por; });
    assert.deepEqual(semVisao(sem), ['Proxy-dois fora', 'Sem visão de 1 host']);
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
    // Sem mexer em nada, a lista já aponta a causa do host cego.
    assert.deepEqual(semVisao(t), ['Sem visão de 1 host: proxy-dois fora']);
});

test('rede saudável: lista vazia', () => {
    const t = resposta();
    t.nos.forEach((n) => { n.estado = 'vivo'; });
    t.ligacoes.forEach((l) => { l.estado = 'vivo'; l.epicentro = false; });
    assert.deepEqual(agrupar(t), []);
});

test('ordem: sem hora, a maior sombra vem primeiro, e o proxy fora antes de todos', () => {
    const t = resposta();
    t.nos.find((n) => n.id === 'host:109').estado = 'queda';
    assert.deepEqual(textos(t).slice(0, 3), ['Sem visão de 1 host: proxy-dois fora', '10.11-SWT-TETA parou · 1 na sombra', 'SITE-INSTITUCIONAL parou']);
});

// Rede inventada, com o estado de cada ligação como o agente manda (RD-23):
// alguma ponta cega → cego; duas caídas → sombra; uma caída → queda, que é
// epicentro (RD-24); as duas de pé → vivo; o resto, desconhecido. Os hostids
// seguem a ordem dos nomes, a partir de `primeiro`. Nome que começa por
// `segmento:` já é o id do nó (RD-18).
function rede(estados, pares, medidoPor = {}, primeiro = 201) {
    const nomes = Object.keys(estados);
    const id = (nome) => (nome.startsWith('segmento:') ? nome : 'host:' + (primeiro + nomes.indexOf(nome)));
    const nos = nomes.map((nome) => ({ id: id(nome), tipo: nome.startsWith('segmento:') ? 'segmento' : 'host',
        nome: 'SWT-' + nome, estado: estados[nome],
        portas: [], ...(medidoPor[nome] ? { medido_por: medidoPor[nome] } : {}) }));
    const dePe = (e) => e === 'vivo' || e === 'problema';
    const ligacoes = pares.map(([a, b], i) => {
        const pontas = [estados[a], estados[b]];
        const estado = pontas.includes('cego') ? 'cego'
            : (pontas.every((e) => e === 'queda') ? 'sombra' : (pontas.includes('queda') ? 'queda'
                : (pontas.every(dePe) ? 'vivo' : 'desconhecido')));
        return { id: 'lig:' + i, a: id(a), b: id(b), porta_a: null, porta_b: null, estado, epicentro: estado === 'queda' };
    });
    return { versao: 1, mapa: 'todos', nos, ligacoes };
}
// O recorte que o PHP faz: a mesma rede sem os nós que ficaram de fora.
const semOsNos = (t, mapa, fora) => {
    const fica = (id) => !fora.includes(t.nos.find((n) => n.id === id).nome);
    return { ...t, mapa, nos: t.nos.filter((n) => fica(n.id)), ligacoes: t.ligacoes.filter((l) => fica(l.a) && fica(l.b)) };
};
const emQualquerOrdem = (t, esperado) => {
    assert.deepEqual(textos(t), esperado);
    t.nos.reverse();
    t.ligacoes.reverse();
    assert.deepEqual(textos(t), esperado);
};

// O id leva o menor hostid só para a permissão (RD-18): sem o cuidado, a lista
// culpava esse host e escondia a porta caída.
test('ponto desenhado não tem dono: a causa é a porta do roteador, e o clique acha os hosts do ponto', () => {
    const PONTO = 'segmento:202:desenho';
    const t = rede({ ALFA: 'vivo', BETA: 'queda', GAMA: 'queda', [PONTO]: 'queda' }, [['ALFA', PONTO], ['BETA', PONTO], ['GAMA', PONTO]]);
    t.nos[0].portas = [{ nome: 'ether5', estado: 'down' }];
    t.ligacoes[0].porta_a = 'ether5';
    assert.deepEqual(agrupar(t)[0].foco, ['lig:0', 'host:202', 'host:203']);
    emQualquerOrdem(t, ['SWT-ALFA: porta ether5 caiu · 2 na sombra']);
    // Sem a porta conhecida, a causa é a ligação com o ponto, e não um dos hosts dele.
    const semPorta = rede({ ALFA: 'vivo', BETA: 'queda', GAMA: 'queda', [PONTO]: 'queda' }, [['ALFA', PONTO], ['BETA', PONTO], ['GAMA', PONTO]]);
    assert.deepEqual(textos(semPorta), ['Ligação SWT-ALFA — SWT-' + PONTO + ' caiu · 2 na sombra']);
});

test('todos os hosts de um ponto desenhado caíram: responde o ponto, com o nome de um deles para dizer onde é', () => {
    const PONTO = 'segmento:201:desenho';
    const t = rede({ ALFA: 'queda', BETA: 'queda', GAMA: 'queda', [PONTO]: 'queda' }, [['ALFA', PONTO], ['BETA', PONTO], ['GAMA', PONTO]]);
    t.nos[3].nome = 'Ponto sem gerência';
    assert.deepEqual(agrupar(t)[0].foco, [PONTO, 'host:201', 'host:202', 'host:203']);
    assert.deepEqual([...causas(t)], [PONTO]);
    emQualquerOrdem(t, ['Ponto sem gerência de SWT-ALFA parou · 3 na sombra']);
    // Com um de pé, o ponto está de pé, e cada caído responde por si.
    const um = rede({ ALFA: 'queda', BETA: 'queda', GAMA: 'vivo', [PONTO]: 'vivo' }, [['ALFA', PONTO], ['BETA', PONTO], ['GAMA', PONTO]]);
    emQualquerOrdem(um, ['SWT-ALFA parou', 'SWT-BETA parou']);
});

test('RD-24: duas causas no mesmo grupo dividem a sombra, e cada caído conta uma vez só', () => {
    // DELTA — ALFA — BETA — EPSILON: as duas do meio pararam juntas. Atrás da
    // ALFA há uma folha; atrás da BETA, duas em fila.
    emQualquerOrdem(rede(
        { DELTA: 'vivo', ALFA: 'queda', BETA: 'queda', EPSILON: 'vivo', GAMA: 'queda', ZETA: 'queda', ETA: 'queda' },
        [['DELTA', 'ALFA'], ['ALFA', 'BETA'], ['BETA', 'EPSILON'], ['ALFA', 'GAMA'], ['BETA', 'ZETA'], ['ZETA', 'ETA']],
    ), ['SWT-BETA parou · 2 na sombra', 'SWT-ALFA parou · 1 na sombra']);

    // DELTA — ALFA — GAMA — BETA — EPSILON: a GAMA só ficou isolada porque as
    // duas pararam. Conta para uma delas (no empate, a de menor id).
    emQualquerOrdem(rede(
        { DELTA: 'vivo', ALFA: 'queda', BETA: 'queda', EPSILON: 'vivo', GAMA: 'queda' },
        [['DELTA', 'ALFA'], ['ALFA', 'GAMA'], ['GAMA', 'BETA'], ['BETA', 'EPSILON']],
    ), ['SWT-ALFA parou · 1 na sombra', 'SWT-BETA parou']);
});

test('RD-24: a sombra atravessa o nó sem visão cercado só por caídos; se ele alcança um vivo, não', () => {
    // DELTA — ALFA — BETA — GAMA — ZETA: a ALFA parou e a BETA, atrás dela, é
    // medida por um proxy fora do ar.
    const NOVE = { id: 'proxy:9', nome: 'proxy-nove', estado: 'queda' };
    const estados = { DELTA: 'vivo', ALFA: 'queda', BETA: 'cego', GAMA: 'queda', ZETA: 'queda', EPSILON: 'vivo' };
    const pares = [['DELTA', 'ALFA'], ['ALFA', 'BETA'], ['BETA', 'GAMA'], ['GAMA', 'ZETA']];
    emQualquerOrdem(rede(estados, pares, { BETA: NOVE }),
        ['Sem visão de 1 host: proxy-nove fora', 'SWT-ALFA parou · 2 na sombra']);

    // A BETA também se liga a um vivo: o que está atrás dela pode ter caído
    // por outro motivo, e continua respondendo por si.
    emQualquerOrdem(rede(estados, [...pares, ['BETA', 'EPSILON']], { BETA: NOVE }),
        ['Sem visão de 1 host: proxy-nove fora', 'SWT-GAMA parou · 1 na sombra', 'SWT-ALFA parou']);
});

test('RD-24: em recorte o vizinho de pé do nó sem visão pode ter ficado de fora, e a sombra não o atravessa', () => {
    // DELTA — ALFA — BETA — GAMA, e BETA — EPSILON, que está de pé. O mapa
    // aberto não traz a EPSILON: a lista tem de ser a mesma de `todos`.
    const NOVE = { id: 'proxy:9', nome: 'proxy-nove', estado: 'queda' };
    const estados = { DELTA: 'vivo', ALFA: 'queda', BETA: 'cego', GAMA: 'queda', EPSILON: 'vivo' };
    const pares = [['DELTA', 'ALFA'], ['ALFA', 'BETA'], ['BETA', 'GAMA'], ['BETA', 'EPSILON']];
    const esperado = ['Sem visão de 1 host: proxy-nove fora', 'SWT-ALFA parou', 'SWT-GAMA parou'];
    emQualquerOrdem(rede(estados, pares, { BETA: NOVE }), esperado);
    for (const mapa of ['zabbix:2', 'vizinhanca:202']) {
        emQualquerOrdem(semOsNos(rede(estados, pares, { BETA: NOVE }), mapa, ['SWT-EPSILON']), esperado);
    }
    // Sem a EPSILON na rede o bolsão existe, mas só `todos` tem como saber: o
    // recorte fica do lado seguro, com um item a mais.
    const cercada = () => rede(estados, pares.slice(0, 3), { BETA: NOVE });
    assert.equal(textos(cercada())[1], 'SWT-ALFA parou · 1 na sombra');
    assert.deepEqual(textos(semOsNos(cercada(), 'zabbix:2', [])), esperado);
});

test('RD-24: vizinho desconhecido, em problema ou que a resposta não traz também desfaz o bolsão', () => {
    const NOVE = { id: 'proxy:9', nome: 'proxy-nove', estado: 'queda' };
    const esperado = ['Sem visão de 1 host: proxy-nove fora', 'SWT-ALFA parou', 'SWT-GAMA parou'];
    const com = (estado) => rede(
        { DELTA: 'vivo', ALFA: 'queda', BETA: 'cego', GAMA: 'queda', EPSILON: estado },
        [['DELTA', 'ALFA'], ['ALFA', 'BETA'], ['BETA', 'GAMA'], ['BETA', 'EPSILON']], { BETA: NOVE },
    );
    emQualquerOrdem(com('desconhecido'), esperado);
    emQualquerOrdem(com('problema'), esperado);
    // Ligação com a ponta fora da resposta: quem não se vê não conta como caído.
    const semPonta = com('queda');
    semPonta.nos = semPonta.nos.filter((n) => n.nome !== 'SWT-EPSILON');
    emQualquerOrdem(semPonta, esperado);
});

test('RD-24: o bolsão junta os nós sem visão ligados entre si, host ou segmento', () => {
    const NOVE = { id: 'proxy:9', nome: 'proxy-nove', estado: 'queda' };
    // DELTA — ALFA — BETA — ETA — GAMA, e BETA — ZETA: dois sem visão em fila,
    // cercados só por caídos.
    const estados = { DELTA: 'vivo', ALFA: 'queda', BETA: 'cego', ETA: 'cego', GAMA: 'queda', ZETA: 'queda', EPSILON: 'vivo' };
    const pares = [['DELTA', 'ALFA'], ['ALFA', 'BETA'], ['BETA', 'ETA'], ['ETA', 'GAMA'], ['BETA', 'ZETA']];
    emQualquerOrdem(rede(estados, pares, { BETA: NOVE, ETA: NOVE }),
        ['Sem visão de 2 hosts: proxy-nove fora', 'SWT-ALFA parou · 2 na sombra']);
    // A ETA alcança um vivo: a BETA, ligada a ela, também deixa de ser bolsão,
    // e cada ilha atrás das duas responde por si.
    emQualquerOrdem(rede(estados, [...pares, ['ETA', 'EPSILON']], { BETA: NOVE, ETA: NOVE }),
        ['Sem visão de 2 hosts: proxy-nove fora', 'SWT-ALFA parou', 'SWT-GAMA parou', 'SWT-ZETA parou']);

    // O segmento repete o dono sem visão (RD-22): a BETA é o host 203.
    const SEG = 'segmento:203:ge9';
    emQualquerOrdem(rede(
        { DELTA: 'vivo', ALFA: 'queda', BETA: 'cego', [SEG]: 'cego', GAMA: 'queda', ZETA: 'queda' },
        [['DELTA', 'ALFA'], ['ALFA', 'BETA'], ['BETA', SEG], [SEG, 'GAMA'], [SEG, 'ZETA']], { BETA: NOVE },
    ), ['Sem visão de 1 host: proxy-nove fora', 'SWT-ALFA parou · 2 na sombra']);
});

test('RD-24: a porta caída que dá em segmento divide a sombra com as outras causas, e cada caído conta uma vez', () => {
    // A porta ge9 da DELTA (host 201) caiu. Atrás do segmento, a ALFA só
    // chegava por ele, e a BETA parou com um vizinho de pé só dela.
    const SEG = 'segmento:201:ge9';
    emQualquerOrdem(rede(
        { DELTA: 'vivo', [SEG]: 'queda', ALFA: 'queda', BETA: 'queda', EPSILON: 'vivo' },
        [['DELTA', SEG], [SEG, 'ALFA'], [SEG, 'BETA'], ['BETA', 'EPSILON']],
    ), ['SWT-DELTA: porta ge9 caiu · 1 na sombra', 'SWT-BETA parou']);
});

test('RD-24: "menor id" compara o hostid como número, no empate da sombra e na ilha sem epicentro', () => {
    // DELTA(8) — ALFA(9) — GAMA(11) — BETA(10) — EPSILON(12): a GAMA está a um
    // salto das duas causas e vai para a 9. Como texto, "host:10" viria antes.
    const estados = { DELTA: 'vivo', ALFA: 'queda', BETA: 'queda', GAMA: 'queda', EPSILON: 'vivo' };
    const pares = [['DELTA', 'ALFA'], ['ALFA', 'GAMA'], ['GAMA', 'BETA'], ['BETA', 'EPSILON']];
    emQualquerOrdem(rede(estados, pares, {}, 8), ['SWT-ALFA parou · 1 na sombra', 'SWT-BETA parou']);
    // Mapa que não traz os dois de pé: sem epicentro, responde a de menor id.
    emQualquerOrdem(semOsNos(rede(estados, pares, {}, 8), 'zabbix:2', ['SWT-DELTA', 'SWT-EPSILON']),
        ['SWT-ALFA parou · 2 na sombra']);
});

test('ordem: com a mesma sombra vem primeiro o menor id, em qualquer ordem das ligações', () => {
    // A DELTA, de pé, liga-se à ALFA e à BETA, que pararam e se ligam entre si.
    emQualquerOrdem(rede({ DELTA: 'vivo', ALFA: 'queda', BETA: 'queda' }, [['DELTA', 'ALFA'], ['DELTA', 'BETA'], ['ALFA', 'BETA']]),
        ['SWT-ALFA parou', 'SWT-BETA parou']);
});

test('013, RF-07: o proxy fora primeiro, depois da mais recente para a mais antiga, e as sem hora no fim', () => {
    const DEZ = 1800000000, NOVE = { id: 'proxy:9', nome: 'proxy-nove', estado: 'queda' }, PONTO = 'segmento:208:desenho';
    const t = rede(
        { DELTA: 'vivo', ALFA: 'queda', BETA: 'queda', GAMA: 'queda', ZETA: 'cego', ETA: 'vivo', CSI: 'cego', PI: 'queda', RO: 'queda', [PONTO]: 'queda' },
        [['DELTA', 'ALFA'], ['DELTA', 'BETA'], ['DELTA', 'GAMA'], ['DELTA', 'ETA'], ['PI', PONTO], ['RO', PONTO]], { ZETA: NOVE },
    );
    const desde = (nome, s) => { t.nos.find((n) => n.nome === 'SWT-' + nome).desde = DEZ - s; };
    desde('ALFA', 7200);   // a queda antiga, mesmo com mais gente atrás, fica depois da nova
    desde('BETA', 240);
    desde('PI', 900);   // o ponto parou quando caiu o último dele
    desde('RO', 600);
    Object.assign(t.ligacoes[3], { estado: 'queda', epicentro: true, desde: DEZ - 3600, camada: 'fisica', porta_a: 'ge9' });   // a porta, com os dois de pé
    t.nos[0].portas = [{ nome: 'ge9', estado: 'down', vlans: [] }];
    emQualquerOrdem(t, ['Sem visão de 1 host: proxy-nove fora', 'SWT-BETA parou', 'SWT-' + PONTO + ' de SWT-PI parou · 2 na sombra',
        'SWT-DELTA: porta ge9 caiu', 'SWT-ALFA parou', 'SWT-GAMA parou', 'Sem visão de 1 host']);
    const itens = agrupar(t);
    assert.deepEqual(itens.map((i) => i.desde && faz(DEZ, i.desde)), [undefined, 'há 4 min', 'há 10 min', 'há 1 h', 'há 2 h', undefined, undefined]);
    assert.equal(itens[3].detalhe, 'ligação física com SWT-ETA');
    // A que não é cabo diz a tecnologia, e sem a porta o texto já traz as duas pontas.
    Object.assign(t.ligacoes.find((l) => l.camada === 'fisica'), { camada: 'virtual', tecnologia: 'ipsec', porta_a: null });
    assert.deepEqual(agrupar(t).filter((i) => i.tipo === 'porta').map((i) => [i.texto, i.detalhe]), [['Ligação SWT-DELTA — SWT-ETA caiu', 'IPsec']]);
});

test('013, RF-07: há quanto tempo, em palavras curtas', () => {
    assert.deepEqual([-5, 0, 59, 60, 3599, 3600, 86399, 86400, 3 * 86400].map((s) => faz(1800000000, 1800000000 - s)),
        ['agora', 'agora', 'agora', 'há 1 min', 'há 59 min', 'há 1 h', 'há 23 h', 'há 1 dia', 'há 3 dias']);
});

test('selo: dado novo não avisa; dado velho ou duas falhas seguidas avisam', () => {
    const agora = 1800000000;
    assert.equal(selo(agora, agora - 30, 180, 0), '');
    assert.equal(selo(agora, agora - 30, 180, 1), '');
    assert.equal(selo(agora, agora - 250, 180, 0), 'Sem atualização há 4 min');
    assert.equal(selo(agora, agora - 30, 180, 2), 'Sem atualização há 1 min');
    assert.equal(selo(agora, null, 180, 5), '');   // nunca houve mapa bom: quem fala é a mensagem de erro
});
