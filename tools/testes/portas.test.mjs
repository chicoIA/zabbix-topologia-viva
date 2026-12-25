// SPDX-License-Identifier: AGPL-3.0-or-later
// Nome curto de porta (RF-16): só o tipo encolhe, o número fica, e nome dado por pessoa não é mexido.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { abreviar, curtos } from '../../assets/js/viva/portas.js';

test('RF-16: o tipo da porta sai curto, como o fabricante escreve, e o número fica inteiro', () => {
    for (const [longo, curto] of [
        ['XGigabitEthernet9/0/9', 'XGE9/0/9'], ['GigabitEthernet0/0/12', 'GE0/0/12'], ['GigabitEthernet0/0/1.100', 'GE0/0/1.100'],
        ['TenGigabitEthernet1/1/4', '10GE1/1/4'], ['FortyGigE1/0/49', '40GE1/0/49'], ['HundredGigE1/0/53', '100GE1/0/53'],
        ['FastEthernet0/1', 'FE0/1'], ['Ethernet1/7', 'Eth1/7'], ['Port-channel12', 'Po12'], ['LoopBack0', 'Lo0'],
        ['gigabit-ethernet-1/1/5', 'ge-1/1/5'], ['ten-gigabit-ethernet-1/1/1', '10ge-1/1/1'],
        ['twenty-five-gigabit-ethernet-1/1/3', '25ge-1/1/3'], ['hundred-gigabit-ethernet-1/1/2', '100ge-1/1/2'],
        ['twenty-five-g-ethernet-1/1/9', '25ge-1/1/9'], ['Virtual-Ethernet0/1/0', 'VE0/1/0'],
    ]) assert.equal(abreviar(longo), curto, longo);
    // O que já é curto, o que a pessoa nomeou e o que não é porta ficam como estão.
    for (const igual of ['sfp-sfpplus1', 'ether1', 'Eth-Trunk1', 'lag-1', 'Vlanif9', '100GE0/0/1', 'XGE9/0/9', 'VLAN803-PTP-BETA',
        'Ethernet-UPLINK', 'GigabitEthernet', 'sem porta', '']) assert.equal(abreviar(igual), igual, igual);
});

test('RF-16: sem perder o contexto: dois nomes que ficariam iguais no mesmo equipamento continuam por extenso', () => {
    assert.deepEqual(curtos(['GigabitEthernet9/0/1', 'XGigabitEthernet9/0/1', 'ether1']), ['GE9/0/1', 'XGE9/0/1', 'ether1']);
    assert.deepEqual(curtos(['GigabitEthernet9/0/1', 'GE9/0/1', 'GigabitEthernet9/0/2']), ['GigabitEthernet9/0/1', 'GE9/0/1', 'GE9/0/2']);
});
