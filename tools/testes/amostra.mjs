// SPDX-License-Identifier: AGPL-3.0-or-later
// Resposta de exemplo no formato de topologia.schema.json, montada a partir
// das duas fixtures do agente (dados fictícios). Serve aos testes do mapa e à
// página de conferência local. Não é teste: o nome não termina em .test.mjs.
import { readFileSync } from 'node:fs';

const fixture = (nome) => JSON.parse(
    readFileSync(new URL('../../agente/tests/fixtures/' + nome, import.meta.url), 'utf8'));

export function resposta(geradoEm = 1800000000) {
    const amostra = fixture('zabbix-amostra.json');
    const gabarito = fixture('gabarito.json');

    // RD-06: 'Interface <nome> (<descrição>) (status)' → porta e descrição.
    const descricao = {};
    for (const item of amostra['item.get']) {
        const m = item.name.match(/^Interface (\S+) \((.*)\) \(status\)$/);
        if (m) descricao[item.hostid + '|' + m[1]] = m[2];
    }

    // RD-12: só entram portas com ligação, VLAN ou queda.
    const portas = {};
    const porta = (no, nome) => {
        portas[no] = portas[no] || [];
        let p = portas[no].find((x) => x.nome === nome);
        if (!p) {
            p = { nome, estado: nome === 'sem porta' ? 'desconhecido' : 'up', vlans: [] };
            const d = descricao[no.replace('host:', '') + '|' + nome];
            if (d) p.descricao = d;
            portas[no].push(p);
        }
        return p;
    };
    for (const l of gabarito.ligacoes) {
        if (l.porta_a) porta(l.a, l.porta_a);
        if (l.porta_b) porta(l.b, l.porta_b);
    }
    for (const g of gabarito.lag) porta(g.no, g.porta).membros = g.membros;
    for (const v of gabarito.aninhamento) {
        porta(v.no, v.porta).vlans.push(
            { id: v.vlan, interface: v.interface, estado: 'up', aninhamento: v.aninhamento });
    }
    for (const v of gabarito.vlans_sem_porta) {
        porta(v.no, 'sem porta').vlans.push(
            { id: v.vlan, interface: v.interface, estado: 'up', aninhamento: 'inferido' });
    }

    // RD-22: cada host diz quem o mede, com nome e estado (agente/estado.py).
    // Na amostra todo host é medido por um proxy da lista.
    const medidores = {};
    for (const p of amostra['proxy.get']) {
        const id = 'proxy:' + p.proxyid;
        medidores[p.proxyid] = { id, nome: p.name, estado: gabarito.estado_nos[id] };
    }

    const nos = amostra['host.get'].map((h) => {
        const id = 'host:' + h.hostid;
        const no = { id, tipo: 'host', nome: h.name, ip: h.interfaces[0].ip,
            estado: gabarito.estado_nos[id], medido_por: { ...medidores[h.proxyid] }, portas: portas[id] || [] };
        if (no.estado === 'problema') no.severidade = 3;
        return no;
    });
    for (const p of amostra['proxy.get']) {
        const id = 'proxy:' + p.proxyid;
        nos.push({ id, tipo: 'proxy', nome: p.name, estado: gabarito.estado_nos[id], portas: [] });
    }
    for (const [id, s] of Object.entries(gabarito.segmentos)) {
        nos.push({ id, tipo: 'segmento', nome: 'Segmento em ' + id.split(':')[2],
            estado: gabarito.estado_nos[id], nao_monitorados: s.nao_monitorados, portas: [] });
    }

    const ligacoes = gabarito.ligacoes.map((l) => {
        const { fontes, ...resto } = l;
        return { ...resto, provas: fontes.map((fonte) => (
            { fonte, de: l.a.startsWith('host:') ? l.a : l.b, texto: 'prova fictícia de ' + fonte })) };
    });

    return { versao: 1, gerado_em: geradoEm, mapa: 'todos', cobertura: gabarito.cobertura, nos, ligacoes };
}

/**
 * A segunda amostra (013), com cada tipo de equipamento, tecnologia, sessão e hora, como a página a recebe: o filtro do PHP tira de
 * `sessoes` as que já são ligação com um host à vista e o campo `donos` (topology/FiltroPermissao.php).
 */
export function respostaTipos() {
    const { resposta: r } = fixture('topologia-tipos.json');
    r.nos.forEach((n) => {
        const sessoes = (n.sessoes || []).filter((s) => s.donos.length !== 1).map(({ donos, ...s }) => s);
        delete n.sessoes;
        if (sessoes.length) n.sessoes = sessoes;
    });
    r.ligacoes.forEach((l) => { delete l.vistos; });
    return r;
}

/**
 * A amostra recortada como o agente faz em `vizinhanca` e em `mapa=<id>`: só os
 * nós dados e as ligações entre eles. O vizinho que fica de fora leva junto a
 * ligação, e com ela o epicentro.
 */
export function recorte(mapa, ids) {
    const t = resposta();
    return { ...t, mapa, nos: t.nos.filter((n) => ids.includes(n.id)),
        ligacoes: t.ligacoes.filter((l) => ids.includes(l.a) && ids.includes(l.b)) };
}
