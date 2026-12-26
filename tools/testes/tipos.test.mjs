// SPDX-License-Identifier: AGPL-3.0-or-later
// De que tipo é cada ligação e em que filtros ela entra (013, D-18, D-19, RF-03, RF-05, RF-06), na amostra que tem uma de cada.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { equipamentoDe, FABRICANTES, filtrosDa, FILTROS, nomeDa, PAPEIS, RESTO, TECNOLOGIAS, tipoDa, TIPOS } from '../../assets/js/viva/tipos.js';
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

test('RF-05: o mapa mostra em cada filtro as ligações que `filtrosDa` diz, também quando o tipo muda entre duas leituras', (teste) => {
    const cy = comEstilo(teste), t = respostaTipos();
    aplicar(cy, t);
    const confere = () => FILTROS.forEach((_, filtro) => {
        mostrar(cy, filtro);
        assert.deepEqual(cy.edges().filter((e) => !e.hasClass('tv-fora')).map((e) => e.id()).sort(), t.ligacoes.filter((l) => filtrosDa(l).includes(filtro)).map((l) => l.id).sort(), filtro);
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
