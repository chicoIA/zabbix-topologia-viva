// SPDX-License-Identifier: AGPL-3.0-or-later
// De que tipo é cada ligação e em que filtros ela entra (013, D-18, D-19, RF-03, RF-05, RF-06), na amostra que tem uma de cada.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
    amostra, duplaDa, ehDupla, equipamentoDe, FABRICANTES, filtrosDa, FILTROS, LARGURA, nomeDa, naFaixa, naLargura, ondeLiga, origemDa, PAPEIS, porExtenso, PRESUMIDA, RESTO, rotuloDa, SEM_VISAO, TECNOLOGIAS, tipoDa, TIPOS, tracoDa,
} from '../../assets/js/viva/tipos.js';
import { aplicar, elementos, mostrar } from '../../assets/js/viva/grafo.js';
import { resposta, respostaTipos } from './amostra.mjs';
import { comEstilo } from './tracado.mjs';

const lig = (mais) => ({ camada: 'virtual', transporte: [], estado: 'vivo', provas: [], ...mais });

test('D-18: o tipo vem da tecnologia e, sem ela, da camada e do transporte', () => {
    const t = respostaTipos(), porTec = Object.fromEntries(t.ligacoes.filter((l) => l.tecnologia).map((l) => [l.tecnologia, tipoDa(l)]));
    assert.deepEqual(Object.keys(porTec).sort(), [...TECNOLOGIAS.keys()].sort());
    const { cabo, dwdm, lan_to_lan: lan, l2vpn, nao_identificada: nao, ...vpns } = porTec;
    assert.deepEqual([cabo, dwdm, lan, l2vpn, nao], ['fisica', 'fisica', 'lan_to_lan', 'l2vpn', 'nao_identificada']);
    assert.deepEqual([...new Set(Object.values(vpns))], ['vpn']);
    // Sem tecnologia, o que o agente já dizia antes da 013.
    assert.deepEqual([lig({ camada: 'fisica', transporte: ['radio'] }), lig({ transporte: ['vpn'] }), lig({ transporte: ['tcp'] }), lig({}),
        lig({ camada: 'internet', transporte: ['udp'] }), lig({ camada: 'internet', transporte: ['tcp'] }), lig({ camada: 'fisica', transporte: ['tcp'] }),
        lig({ tecnologia: 'que-nao-existe' })].map(tipoDa), ['fisica', 'vpn', 'tcp', 'virtual', 'udp', 'tcp', 'fisica', 'virtual']);
});

test('RF-05: os filtros, com os valores que já iam na URL, e cada ligação em todos os que são dela', () => {
    assert.deepEqual([...FILTROS.values()], ['Todas', 'Físicas', 'VPN', 'L2VPN', 'Virtuais', 'Não identificadas', 'UDP', 'TCP']);
    ['todas', 'fisica', 'virtual', 'udp', 'tcp'].forEach((antigo) => assert.ok(FILTROS.has(antigo), antigo));
    const sessao = [{ fonte: 'roteamento' }];
    [
        [lig({ camada: 'fisica' }), ['todas', 'fisica']],
        [lig({ camada: 'fisica', provas: sessao }), ['todas', 'fisica', 'virtual']],   // a física que carrega sessão
        [lig({ camada: 'fisica', tecnologia: 'dwdm' }), ['todas', 'fisica']],
        [lig({ tecnologia: 'cabo', provas: sessao }), ['todas', 'fisica', 'virtual']],   // o cabo que só a sessão mostra
        [lig({ tecnologia: 'gre', transporte: ['vpn'] }), ['todas', 'vpn', 'virtual']],
        [lig({ tecnologia: 'wireguard', transporte: ['vpn'] }), ['todas', 'vpn', 'virtual', 'udp']],
        [lig({ tecnologia: 'sstp' }), ['todas', 'vpn', 'virtual', 'tcp']],
        [lig({ tecnologia: 'openvpn', transporte: ['vpn', 'udp'] }), ['todas', 'vpn', 'virtual', 'udp']],
        [lig({ tecnologia: 'lan_to_lan' }), ['todas', 'virtual']],
        [lig({ tecnologia: 'nao_identificada', provas: sessao }), ['todas', 'nao_identificada', 'virtual']],
        [lig({ transporte: ['tcp'], provas: sessao }), ['todas', 'tcp', 'virtual']],   // BGP
        [lig({ camada: 'internet', transporte: ['udp'] }), ['todas', 'udp']],
        // RF-06: a L2VPN só no filtro dela, e em Todas enquanto estiver caída.
        [lig({ tecnologia: 'l2vpn', transporte: ['udp'], provas: sessao }), ['l2vpn']],
        [lig({ tecnologia: 'l2vpn', estado: 'queda' }), ['todas', 'l2vpn']],
    ].forEach(([l, quer]) => assert.deepEqual(filtrosDa(l), quer, JSON.stringify(l)));
    [...respostaTipos().ligacoes, ...resposta().ligacoes].forEach((l) => assert.ok(filtrosDa(l).every((f) => FILTROS.has(f)), l.id));
});

test('RF-05: o mapa engrossa em cada filtro as ligações que `filtrosDa` diz, também quando o tipo muda entre duas leituras', (teste) => {
    const cy = comEstilo(teste), t = respostaTipos();
    aplicar(cy, t);
    const confere = () => FILTROS.forEach((_, filtro) => {
        mostrar(cy, filtro);
        const minhas = (certas) => t.ligacoes.filter((l) => filtrosDa(l).includes(filtro) === certas).map((l) => l.id).sort(), com = (classe) => cy.edges(classe).map((e) => e.id()).sort();
        assert.deepEqual(filtro === 'todas' ? com('.tv-fora') : com('.tv-escolhida'), minhas(filtro !== 'todas'), filtro);
    });
    confere();
    const nao = t.ligacoes.find((l) => l.tecnologia === 'nao_identificada');
    Object.assign(nao, { tecnologia: 'gre', definido: true });   // uma pessoa disse o que ela é
    aplicar(cy, t);
    confere();
    assert.equal(elementos(t).length, t.nos.length + t.ligacoes.length);
});

test('RF-03: cada tipo tem nome, cor e traço próprios, com 3:1 contra o fundo do mapa nos temas do Zabbix', () => {
    const css = readFileSync(new URL('../../assets/css/topologia-viva.css', import.meta.url), 'utf8');
    const [claro, ...escuros] = [...css.matchAll(/--tv-fundo:\s*(#[0-9a-f]{6})/g)].map((m) => m[1]);
    assert.ok(escuros.length >= 1);
    const luz = (cor) => [1, 3, 5].map((i) => parseInt(cor.slice(i, i + 2), 16) / 255)
        .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
    const contraste = (a, b) => { const [x, y] = [luz(a), luz(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
    [...TIPOS.values(), RESTO].forEach((c) => {
        assert.ok(contraste(c.claro, claro) >= 3, c.claro + ': ' + contraste(c.claro, claro).toFixed(2));
        escuros.forEach((fundo) => assert.ok(contraste(c.escuro, fundo) >= 3, c.escuro + ' em ' + fundo + ': ' + contraste(c.escuro, fundo).toFixed(2)));
    });
    for (const campo of ['nome', 'claro', 'escuro', 'traco']) assert.equal(new Set([...TIPOS.values()].map((c) => String(c[campo]))).size, TIPOS.size, campo);
});

test('os nomes: a tecnologia, quando se sabe, ou o tipo; e "tipo fabricante" do equipamento', () => {
    assert.deepEqual([lig({ tecnologia: 'eoip' }), lig({ tecnologia: 'nao_identificada' }), lig({ camada: 'fisica' }), lig({ transporte: ['vpn'] })].map(nomeDa),
        ['EoIP', 'Vizinhança não identificada', 'Física', 'VPN']);
    assert.deepEqual([{ papel: 'switch', fabricante: 'huawei' }, { papel: 'radio' }, { fabricante: 'mikrotik' }, {}].map(equipamentoDe), ['Switch Huawei', 'Rádio', 'MikroTik', '']);
    respostaTipos().nos.forEach((n) => assert.ok((!n.papel || PAPEIS.has(n.papel)) && (!n.fabricante || FABRICANTES.has(n.fabricante)), n.id));
});

test('RF-12, RF-15: de onde veio a tecnologia, e onde liga a vizinhança que ninguém identificou', () => {
    const t = respostaTipos(), nome = (id) => t.nos.find((n) => n.id === id).nome, de = (tec) => t.ligacoes.find((l) => l.tecnologia === tec);
    assert.deepEqual(['wireguard', 'lan_to_lan', 'dwdm', 'l2vpn', 'cabo', 'nao_identificada'].map((tec) => origemDa(de(tec))),
        ['pela interface', 'pela interface', 'pela descrição da porta', 'definida por uma pessoa', 'definida por uma pessoa', '']);
    assert.equal(origemDa(lig({})), '');
    assert.equal(ondeLiga(de('nao_identificada'), nome),
        'Vizinhança não identificada: liga em 20.3-RB-XI (198.51.100.13, interface não conhecida) e em CAIXA-DIGAMA (198.51.100.14, interface não conhecida).');
    // Com a interface de um lado só, e o IP deste lado que só a outra ponta conta.
    const uma = (texto) => ({ a: 'host:201', b: 'host:206', provas: [{ fonte: 'roteamento', de: 'host:201', texto }, { fonte: 'rede', de: 'host:206', texto: 'x' }] });
    assert.equal(ondeLiga(uma('sessão OSPF em vlan 30 com 198.51.100.6 fora do ar'), nome),
        'Vizinhança não identificada: liga em 20.1-RB-POP-MU (IP não conhecido, interface vlan 30) e em 20.6-SWT-SIGMA (198.51.100.6, interface não conhecida).');
    // Toda sessão da amostra é lida: o texto da prova faz parte do contrato.
    t.ligacoes.flatMap((l) => l.provas.filter((p) => p.texto.startsWith('sessão OSPF')).map((p) => [l, p])).forEach(([l, p]) => assert.ok(!ondeLiga({ ...l, provas: [p] }, nome).includes('IP não conhecido'), p.texto));
});

test('RF-03: a amostra do traço é a do mapa: a cor do tema, o risco e o que a muda', () => {
    const desenho = (...args) => decodeURIComponent(amostra(...args));
    TIPOS.forEach((t, tipo) => ['claro', 'escuro'].forEach((tema) => assert.ok(desenho(tipo, tema).includes(t[tema]) && desenho(tipo, tema).includes('dasharray') === t.traco.length > 0, tipo)));
    assert.equal(desenho('fisica', 'claro', { dupla: duplaDa({}) }).match(/<path/g).length, 2);
    assert.ok(desenho('vpn', 'claro', { cor: '#c22d2d' }).includes('#c22d2d'));
});

test('RF-11: fora do mapa, a ligação tem a largura, o traço e o texto do desenho, com o estado por cima do tipo', () => {
    const cores = { tema: 'claro', vermelho: '#c22d2d', sombra: '#3d4650' }, l = (mais) => ({ camada: 'virtual', tecnologia: 'gre', transporte: [], estado: 'vivo', veredito: 'confirmada', ...mais });
    const gre = TIPOS.get('vpn');
    assert.deepEqual(tracoDa(l(), cores), { cor: gre.claro, traco: gre.traco, ponta: 'butt', largura: LARGURA.tipo, dupla: null });
    assert.deepEqual(tracoDa(l({ estado: 'queda', veredito: 'presumida' }), cores), { cor: '#c22d2d', traco: naLargura(gre.traco, LARGURA.queda), ponta: 'butt', largura: LARGURA.queda, dupla: null });
    assert.equal(tracoDa(l({ veredito: 'presumida' }), cores).largura, LARGURA.tipo * PRESUMIDA);
    assert.deepEqual(tracoDa(l({ camada: 'internet', tecnologia: '', transporte: ['udp'], estado: 'cego' }), cores), { cor: TIPOS.get('udp').claro, traco: SEM_VISAO, ponta: 'butt', largura: LARGURA.tipo, dupla: null });
    assert.deepEqual([tracoDa(l({ tecnologia: 'dwdm', camada: 'fisica' }), cores).dupla.risco > 0, tracoDa(l({ tecnologia: 'cabo' }), cores).largura], [true, LARGURA.fisica]);

    const cabo = l({ camada: 'fisica', tecnologia: 'cabo', transporte: ['radio'], estado: 'queda', conflito: true });
    assert.deepEqual([rotuloDa(cabo), rotuloDa(cabo, true)], ['✂ caiu · ≠ · ))) (((', '✂ caiu · ≠ · Cabo · ))) (((']);
    assert.deepEqual([rotuloDa(l({ estado: 'cego' })), rotuloDa(l({ tecnologia: undefined })), rotuloDa(l({ tecnologia: undefined }), true)], ['GRE · sem visão', '', 'Outra virtual']);
    assert.deepEqual([porExtenso(cabo), porExtenso(l({ transporte: ['vpn', 'udp'] })), porExtenso(l({ camada: 'internet', tecnologia: undefined, transporte: ['tcp'] }))],
        ['Cabo · rádio', 'GRE · UDP', 'TCP · gerência']);
});

test('RF-10, RF-11: a ligação fora do mapa tem a cor, o traço e a largura que o Cytoscape desenha nele, em todo tipo e estado, presumida ou não', (teste) => {
    const cy = comEstilo(teste), base = respostaTipos(), cores = { tema: 'claro', vermelho: '#808080', sombra: '#808080', ambar: '#808080' }, vistos = new Map();
    const [a, b] = base.nos.filter((n) => n.tipo === 'host'), casos = ['cabo', 'dwdm', 'gre', 'l2vpn', 'lan_to_lan', 'nao_identificada'].map((tecnologia) => ({ tecnologia, camada: ['cabo', 'dwdm'].includes(tecnologia) ? 'fisica' : 'virtual', transporte: [] }))
        .concat({ camada: 'virtual', transporte: [] }, { camada: 'internet', transporte: ['tcp'] }, { camada: 'internet', transporte: ['udp'] });
    for (const caso of casos) for (const estado of ['vivo', 'queda', 'sombra', 'cego', 'desconhecido']) for (const veredito of ['confirmada', 'presumida']) {
        const l = { id: 'lig:1', a: a.id, b: b.id, porta_a: null, porta_b: null, ...caso, estado, veredito, provas: [] }, qual = [caso.tecnologia || caso.camada, estado, veredito].join(' ');
        cy.elements().remove();
        aplicar(cy, { ...base, nos: [a, b], ligacoes: [l] });
        const [e] = cy.edges(), t = tracoDa(l, cores), dupla = ehDupla(l), n = (x) => +x.toFixed(2);
        const noMapa = { cor: [...e.pstyle(dupla ? 'underlay-color' : 'line-color').value], largura: dupla ? [n(e.numericStyle('underlay-padding') - e.numericStyle('width') / 2), n(e.numericStyle('width'))] : n(e.numericStyle('width')), traco: e.style('line-style') === 'solid' ? [] : e.pstyle('line-dash-pattern').value.map(n) };
        assert.deepEqual(noMapa, { cor: [1, 3, 5].map((i) => parseInt(t.cor.slice(i, i + 2), 16)), largura: dupla ? [n(t.dupla.risco), n(t.dupla.vao)] : n(t.largura), traco: t.traco.map(n) }, qual);
        // O risco duplo é só de quem se vê: sem visão, a DWDM tem o traço ralo dos outros.
        assert.equal(e.numericStyle('underlay-opacity') > 0, dupla, qual);
        if (dupla) assert.equal(e.style('line-style'), 'solid', qual);
        vistos.set(qual, JSON.stringify(noMapa));
    }
    casos.map((c) => c.tecnologia || c.camada).forEach((c) => {
        assert.notEqual(vistos.get(c + ' vivo presumida'), vistos.get(c + ' vivo confirmada'), c);   // a presumida se distingue em qualquer tipo
        ['queda', 'sombra'].forEach((estado) => assert.equal(vistos.get(`${c} ${estado} presumida`), vistos.get(`${c} ${estado} confirmada`), c));
    });
});

test('RF-10: a cor que já se vê em cima da faixa não muda, e a que não se vê muda só o bastante', () => {
    const escuro = { tema: 'escuro', fundo: '#0f1318', destaque: '#60a5fa' };
    assert.equal(naFaixa('#5cc46d', escuro, 0.45), '#5cc46d');
    assert.notEqual(naFaixa('#66717e', escuro, 0.45), '#66717e');
    assert.notEqual(naFaixa('#66717e', escuro, 0.45), '#ffffff');
});
