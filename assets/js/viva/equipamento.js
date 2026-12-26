// SPDX-License-Identifier: AGPL-3.0-or-later
// O painel do equipamento (013, D-21): o que se sabe de um host, com o que a resposta do mapa já traz. É uma função só,
// `pintarEquipamento(no, onde)`, que serve ao lugar do dossiê (principal.js) e ao Assunto da conversa (conversa.js). O título e os
// botões são de quem chama. Todo texto entra por textContent (RD-27).
import { equipamentoDe, nomeDa } from './tipos.js';

export const quando = (s) => new Date(s * 1000).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

/** `topo()` dá a última resposta do mapa, ou null. Devolve a `pintarEquipamento`. */
export function montarEquipamento({ criar, topo }) {
    const juntar = (dono, filhos) => {
        filhos.forEach((f) => dono.appendChild(f));
        return dono;
    };

    /**
     * Pinta em `onde`, no lugar do que havia ali, o equipamento `no` (o id do nó, `host:101`). Devolve se ele está no mapa aberto.
     * Quem chama repete a cada leitura do mapa.
     */
    return function pintarEquipamento(no, onde) {
        const t = topo(), n = t && t.nos.find((x) => x.id === no);
        onde.textContent = '';
        if (!n) {
            onde.appendChild(criar('p', 'tv-nota', 'Este equipamento não está no mapa aberto.'));
            return false;
        }
        const nome = (id) => (t.nos.find((x) => x.id === id) || { nome: id }).nome;
        const lista = (titulo, linhas, vazia) => juntar(onde, [criar('h3', '', titulo), linhas.length
            ? juntar(criar('ul', 'tv-provas'), linhas.map(([forte, resto]) => juntar(criar('li'), [criar('strong', '', forte), criar('p', '', resto)])))
            : criar('p', 'tv-nota', vazia)]);

        const dados = criar('dl');
        [['Estado', n.estado + (n.desde ? ' · desde ' + quando(n.desde) : '')], ['IP', n.ip],
            ['Tipo', (equipamentoDe(n) || 'não identificado') + (n.definido ? ' · definido por uma pessoa' : '')],
            ['Medido por', n.medido_por && n.medido_por.nome + ' · ' + n.medido_por.estado]]
            .forEach(([termo, valor]) => { if (valor) juntar(dados, [criar('dt', '', termo), criar('dd', '', valor)]); });
        onde.appendChild(dados);

        lista('Portas e VLANs', n.portas.map((p) => [p.nome + ' · ' + p.estado, [p.descricao, p.membros && p.membros.length ? 'LAG de ' + p.membros.join(', ') : '']
            .concat(p.vlans.map((v) => (v.id === null ? v.interface : 'VLAN ' + v.id + ' (' + v.interface + ')') + ' · ' + v.estado)).filter(Boolean).join(' · ')]),
        'Nenhuma porta com ligação, VLAN ou queda.');
        lista('Ligações', t.ligacoes.filter((l) => l.a === no || l.b === no).map((l) => {
            const [outra, porta] = l.a === no ? [l.b, l.porta_a] : [l.a, l.porta_b];
            return [nome(outra), [nomeDa(l), porta ? 'porta ' + porta : 'porta não identificada', l.estado].join(' · ')];
        }), 'Nenhuma ligação neste mapa.');
        if (n.sessoes) {
            lista('Sessões OSPF com quem não é host do mapa', n.sessoes.map((s) => [s.ip, [s.interface, s.estado].filter(Boolean).join(' · ')]));
        }
        return true;
    };
}
