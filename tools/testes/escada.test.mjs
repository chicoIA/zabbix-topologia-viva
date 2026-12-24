// SPDX-License-Identifier: AGPL-3.0-or-later
// Escada de coleta (feature 004, RF-07): agrupamento por ação e fabricante.
// A resposta de exemplo segue GET /api/v1/coleta de _reversa_sdd/contratos/http-agente.md.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DEGRAUS, agrupar } from '../../assets/js/viva/escada.js';

const degrau = (host, nome, fabricante, nomeDegrau, template = null) => (
    { host, nome, fabricante, degrau: nomeDegrau, motivo: 'motivo fictício de ' + nome, template });

const RESPOSTA = [
    degrau('112', '10.12-RB-KAPA', 'mikrotik', 'aplicar_snmp', 'TV Vizinhança por SNMP MikroTik'),
    degrau('103', '10.3-SWT-GAMA', 'huawei', 'liberar_mib'),
    degrau('109', 'SITE-INSTITUCIONAL', 'outro', 'tag'),
    degrau('111', '10.11-SWT-TETA', 'huawei', 'liberar_mib'),
    degrau('104', '10.4-SWT-DELTA', 'datacom', 'liberar_mib'),
    degrau('110', '10.10-OLT-KSI', 'huawei', 'cego'),
];

test('um grupo por ação e fabricante, na ordem da escada', () => {
    assert.deepEqual(agrupar(RESPOSTA).map((g) => [g.degrau, g.fabricante, g.hosts.length]), [
        ['cego', 'Huawei', 1],
        ['aplicar_snmp', 'MikroTik', 1],
        ['liberar_mib', 'Datacom', 1],
        ['liberar_mib', 'Huawei', 2],
        ['tag', 'Outro fabricante', 1],
    ]);
});

test('a lista copiada tem um nome por linha, em ordem natural', () => {
    const huawei = agrupar(RESPOSTA).find((g) => g.degrau === 'liberar_mib' && g.fabricante === 'Huawei');
    assert.equal(huawei.lista, '10.3-SWT-GAMA\n10.11-SWT-TETA');
    assert.equal(huawei.hosts[0].motivo, 'motivo fictício de 10.3-SWT-GAMA');
});

test('cada degrau do roadmap tem o texto da ação', () => {
    assert.deepEqual([...DEGRAUS.keys()].sort(),
        ['aguardar_coleta', 'aplicar_snmp', 'cego', 'formato_desconhecido', 'liberar_mib', 'outra_ponta', 'roteador', 'ssh', 'tag']);
    assert.match(agrupar(RESPOSTA)[1].acao, /TV Vizinhança por SNMP/);
    // Cada fabricante tem o seu template: o nome vem do agente, por grupo.
    assert.deepEqual(agrupar(RESPOSTA).slice(0, 2).map((g) => g.template), ['', 'TV Vizinhança por SNMP MikroTik']);
});

test('degrau ou fabricante que a tela não conhece aparece com o próprio código, no fim', () => {
    const grupos = agrupar(RESPOSTA.concat(degrau('114', '10.14-RB-LAMBDA', 'acme', 'constructor')));
    const ultimo = grupos[grupos.length - 1];
    assert.deepEqual([ultimo.degrau, ultimo.acao, ultimo.fabricante], ['constructor', 'constructor', 'acme']);
});

test('entrada torta não derruba a tela', () => {
    assert.deepEqual(agrupar(null), []);
    assert.deepEqual(agrupar([null, 'x', {}, { degrau: 'tag', host: '109' }]).map((g) => [g.fabricante, g.lista]),
        [['Outro fabricante', '109']]);
});
