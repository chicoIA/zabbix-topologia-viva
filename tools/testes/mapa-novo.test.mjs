// SPDX-License-Identifier: AGPL-3.0-or-later
// Criar mapa escolhendo os hosts (feature 010): o pedido que vai ao portão da mesa e a busca na lista de hosts.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { MAX_HOSTS, MAX_NOME, filtrar, pedidoDeMapa } from '../../assets/js/viva/mapa-novo.js';

test('010: o pedido de criar mapa é a ação salvar_mapa, com o nome e os hostids sem repetição', () => {
    assert.deepEqual(pedidoDeMapa('  Anel ALFA ', ['101', 102, '101'], null, '2026-12-24T00:00:00.000Z'), { mensagem: { version: '1.0', action: {
        name: 'salvar_mapa', surfaceId: 'mesa', sourceComponentId: 'criar-mapa', timestamp: '2026-12-24T00:00:00.000Z',
        context: { nome: 'Anel ALFA', hosts: ['101', '102'] },
    } } });
    // Editar leva o id do mapa criado: o agente troca o nome e os hosts, e o id continua o mesmo.
    assert.equal(pedidoDeMapa('Anel', ['101'], 'manual:0123456789ab', '').mensagem.action.context.id, 'manual:0123456789ab');
    assert.deepEqual([MAX_NOME, MAX_HOSTS], [40, 500]);
});

test('010: a lista procura por qualquer palavra do nome ou pelo IP, e os escolhidos vêm primeiro', () => {
    const rede = [{ id: '1', nome: '10.2-RB-POP-BETA', ip: '192.0.2.2' }, { id: '2', nome: '10.1-CRS-POP-ALFA', ip: '192.0.2.1' },
        { id: '3', nome: 'TORRE ÉPSILON', ip: '' }];
    const nomes = (texto, escolhidos = new Set()) => filtrar(rede, texto, escolhidos).map((h) => h.id);
    assert.deepEqual(nomes(''), ['2', '1', '3']);
    assert.deepEqual(nomes('pop alfa'), ['2']);
    assert.deepEqual(nomes('epsilon'), ['3']);
    assert.deepEqual(nomes('192.0.2.2'), ['1']);
    assert.deepEqual(nomes('', new Set(['3'])), ['3', '2', '1']);
    assert.deepEqual(nomes('nada'), []);
});
