// SPDX-License-Identifier: AGPL-3.0-or-later
// Nome curto de porta, só para o desenho (RF-16). O nome de verdade continua sendo a identidade da porta: é ele que o
// agente manda, que a tag do host cita e que o dossiê da ligação mostra; no painel do equipamento, ele está na dica. Aqui só encolhe o tipo, como o próprio fabricante faz na
// linha de comando: o número, que é o que distingue uma porta da outra, fica inteiro.

// O mais comprido antes: `XGigabitEthernet` contém `GigabitEthernet`, e `ten-gigabit-ethernet-` contém `gigabit-ethernet-`.
const TIPOS = [
    // Medido em 2026-12-24: o DmOS escreve `twenty-five-g-ethernet-`, e o VRP, `Virtual-Ethernet`.
    ['hundred-gigabit-ethernet-', '100ge-'], ['twenty-five-gigabit-ethernet-', '25ge-'], ['twenty-five-g-ethernet-', '25ge-'],
    ['forty-gigabit-ethernet-', '40ge-'],
    ['ten-gigabit-ethernet-', '10ge-'], ['gigabit-ethernet-', 'ge-'],
    ['HundredGigabitEthernet', '100GE'], ['TwentyFiveGigabitEthernet', '25GE'], ['FortyGigabitEthernet', '40GE'],
    ['TenGigabitEthernet', '10GE'], ['XGigabitEthernet', 'XGE'], ['GigabitEthernet', 'GE'], ['FastEthernet', 'FE'],
    ['HundredGigE', '100GE'], ['TwentyFiveGigE', '25GE'], ['FortyGigE', '40GE'], ['TenGigE', '10GE'],
    ['Virtual-Ethernet', 'VE'], ['Ethernet', 'Eth'], ['Port-channel', 'Po'], ['Bridge-Aggregation', 'BAGG'], ['LoopBack', 'Lo'],
];

/** `XGigabitEthernet9/0/9` → `XGE9/0/9`. Só o tipo seguido de número: nome que a pessoa deu à interface não é mexido. */
export function abreviar(nome) {
    const tipo = TIPOS.find(([longo]) => nome.startsWith(longo) && /\d/.test(nome.charAt(longo.length)));
    return tipo ? tipo[1] + nome.slice(tipo[0].length) : nome;
}

/** Os nomes curtos das portas de um equipamento. Se dois ficariam iguais, os dois continuam por extenso. */
export function curtos(nomes) {
    const vezes = new Map();
    nomes.map(abreviar).forEach((c) => vezes.set(c, (vezes.get(c) || 0) + 1));
    return nomes.map((n) => (vezes.get(abreviar(n)) > 1 ? n : abreviar(n)));
}
