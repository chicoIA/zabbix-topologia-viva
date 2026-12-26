// SPDX-License-Identifier: AGPL-3.0-or-later
// As interrupções (013, RF-07) e o selo de dado velho (RF-10). Só funções puras:
// recebem a resposta de topologia.schema.json e devolvem o texto pronto. O
// estado já vem decidido pelo agente (RD-22 a RD-24); aqui só se agrupa.

import { abreviar } from './portas.js';
import { nomeDa, tipoDa } from './tipos.js';

export const hosts = (n) => n + (n === 1 ? ' host' : ' hosts');

/** "agora", "há 4 min", "há 1 h", "há 3 dias": o tempo desde `desde`, em segundos. O relógio do agente pode estar um pouco à frente. */
export function faz(agora, desde) {
    const min = Math.max(0, Math.floor((agora - desde) / 60)), dias = Math.floor(min / 1440);
    if (!min) return 'agora';
    return 'há ' + (min < 60 ? min + ' min' : (dias ? dias + (dias === 1 ? ' dia' : ' dias') : Math.floor(min / 60) + ' h'));
}

// "Menor id" como no agente (provas.ordem): o hostid é número, e o 9 vem antes
// do 10. Id sem número (ligação) compara como texto.
const ordem = (x, y) => (parseInt(x.split(':')[1], 10) - parseInt(y.split(':')[1], 10)) || (x < y ? -1 : Number(x > y));

/** Saltos a partir do centro, como o agente conta no recorte: o segmento não conta salto. */
function distancias(centro, aoLado) {
    const dist = new Map([[centro, 0]]);
    let fronteira = [centro];
    for (let d = 1; fronteira.length; d++) {
        const nova = [];
        const marcar = (id) => {
            if (dist.has(id)) return;
            dist.set(id, d);
            nova.push(id);
            if (id.startsWith('segmento:')) aoLado(id).forEach((v) => marcar(v.para));
        };
        fronteira.forEach((id) => aoLado(id).forEach((v) => marcar(v.para)));
        fronteira = nova;
    }
    return dist;
}

/**
 * Quem responde por cada queda (RD-24). A lista e o desenho leem daqui, para
 * dizerem o mesmo:
 * - `quedas`: host caído que é causa → as ligações epicentro dele;
 * - `portas`: os itens de porta caída, por chave;
 * - `naSombra`: causa (id do host, ou chave da porta) → quantos caídos ficam
 *   atrás dela, cada um contado uma vez.
 */
function analisar(t) {
    const no = new Map(t.nos.map((n) => [n.id, n]));
    const nome = (id) => (no.has(id) ? no.get(id).nome : id);
    const lado = new Map();
    for (const l of t.ligacoes) {
        for (const [de, para] of [[l.a, l.b], [l.b, l.a]]) {
            if (!lado.has(de)) lado.set(de, []);
            lado.get(de).push({ para, l });
        }
    }
    const aoLado = (id) => lado.get(id) || [];
    const emQueda = (id, tipo) => no.has(id) && no.get(id).estado === 'queda' && no.get(id).tipo === tipo;
    const caido = (id) => emQueda(id, 'host');
    const portaCaida = (id, porta) => no.has(id)
        && no.get(id).portas.some((p) => p.nome === porta && p.estado === 'down');
    // Segmento não é host: repete o dono, ou a porta dona caída (RD-22), e o
    // id dele diz quem são (RD-18). Dono fora da permissão: sem resposta. O
    // ponto desenhado no mapa não tem dono: o id só diz quem precisa ser visível.
    const dono = (id) => {
        const m = /^segmento:(\d+):(?!desenho)(.+)$/.exec(id);
        return m && no.has('host:' + m[1]) ? ['host:' + m[1], m[2]] : null;
    };
    const desenhado = (id) => /^segmento:\d+:desenho/.test(id);
    const caidosNoPonto = (id) => aoLado(id).map((v) => v.para).filter(caido).sort(ordem);

    // Bolsão sem visão: nós cegos ligados entre si e cercados só por caídos.
    // No mapa, nenhum vivo chega a eles sem passar por quem caiu: a sombra os
    // atravessa (RD-24) em vez de parar neles. Com um vizinho que não caiu,
    // não é bolsão: o que está atrás pode ter outro motivo.
    // Só se decide com a rede inteira à vista ('todos'). Em recorte, o vizinho
    // que não caiu pode ter ficado de fora, e a resposta não diz: o caído
    // atrás do nó cego responde por si, como em 'todos' quando há esse vizinho.
    // ponytail: em recorte a sombra nunca atravessa, nem com o bolsão inteiro
    // à vista, e a lista do mapa pode trazer itens a mais que a de 'todos'.
    // Igualar as duas pede que cada nó diga quantas ligações tem na rede
    // (contrato, e o filtro do PHP refazendo a conta sobre o que o usuário vê).
    const bolsao = new Set();
    const vistos = new Set();
    for (const n of t.mapa === 'todos' ? t.nos : []) {
        if (n.estado !== 'cego' || vistos.has(n.id)) continue;
        const b = [n.id];
        vistos.add(n.id);
        let cercado = true;
        for (let i = 0; i < b.length; i++) {
            for (const { para } of aoLado(b[i])) {
                const estado = no.has(para) ? no.get(para).estado : '';
                if (estado !== 'cego') cercado = cercado && estado === 'queda';
                else if (!vistos.has(para)) {
                    vistos.add(para);
                    b.push(para);
                }
            }
        }
        if (cercado) b.forEach((id) => bolsao.add(id));
    }
    const passa = (de, para, l) => no.has(para)
        && (l.estado === 'sombra' || bolsao.has(de) || bolsao.has(para));

    const grupos = new Map();
    for (const n of t.nos) {
        if (n.estado !== 'queda' || grupos.has(n.id)) continue;
        const g = [n.id];
        grupos.set(n.id, g);
        for (let i = 0; i < g.length; i++) {
            for (const { para, l } of aoLado(g[i])) {
                if (passa(g[i], para, l) && !grupos.has(para)) {
                    grupos.set(para, g);
                    g.push(para);
                }
            }
        }
    }

    // Epicentros: pelo host caído (o dono, se quem caiu foi o segmento); sem
    // host caído, pela porta caída.
    const quedas = new Map();
    const portas = new Map();
    const daPorta = new Map();   // segmento em queda → chave da porta que responde por ele
    const explicados = new Set();
    for (const l of t.ligacoes) {
        if (!l.epicentro) continue;
        const seg = [l.a, l.b].find((id) => emQueda(id, 'segmento'));
        const doSeg = seg ? dono(seg) : null;
        if (seg) explicados.add(grupos.get(seg));
        const ponta = [l.a, l.b].find(caido) || (doSeg && caido(doSeg[0]) ? doSeg[0] : null);
        if (ponta) {
            quedas.set(ponta, (quedas.get(ponta) || []).concat(l.id));
            explicados.add(grupos.get(ponta));
            continue;
        }
        const dona = portaCaida(l.a, l.porta_a) ? [l.a, l.porta_a]
            : (portaCaida(l.b, l.porta_b) ? [l.b, l.porta_b] : doSeg);
        const chave = dona ? dona.join('|') : l.id;
        // Atrás da porta só há sombra quando ela dá em um segmento: é dele
        // que a porta parte na partilha, como causa.
        if (seg && !daPorta.has(seg)) daPorta.set(seg, chave);
        const item = portas.get(chave) || { tipo: 'porta', chave, foco: [], texto: dona
            ? nome(dona[0]) + ': porta ' + abreviar(dona[1]) + ' caiu'
            : 'Ligação ' + nome(l.a) + ' — ' + nome(l.b) + ' caiu',
        detalhe: ({ fisica: 'ligação física', virtual: 'ligação virtual' }[tipoDa(l)] || nomeDa(l)) + (dona ? ' com ' + nome(dona[0] === l.a ? l.b : l.a) : '') };
        if (l.desde) item.desde = Math.min(l.desde, item.desde || l.desde);
        // Ligação com o ponto desenhado: o clique precisa de um host para achar o
        // mapa, e quem está à vista são os caídos do ponto.
        item.foco.push(l.id, ...(seg && desenhado(seg) ? caidosNoPonto(seg) : []));
        portas.set(chave, item);
    }

    // Grupo caído sem epicentro na resposta: o vizinho vivo ficou fora do
    // recorte ou da permissão, ou a ilha caiu inteira. O mapa não esconde
    // queda, então alguém do grupo responde por ela. Em vizinhança, quem está
    // mais longe do centro: é na borda do recorte que a ligação com o vizinho
    // vivo se perde.
    // ponytail: fora da vizinhança (mapa, permissão parcial) responde o de
    // menor id, só para a ordem da resposta não mudar a escolha; pode não ser
    // a causa. Acertar sempre pede que o agente marque a causa no nó (contrato).
    const centro = /^vizinhanca:(\d+)$/.exec(t.mapa || '');
    const dist = centro ? distancias('host:' + centro[1], aoLado) : null;
    const longe = (id) => (dist.has(id) ? dist.get(id) : Infinity);
    for (const g of new Set(grupos.values())) {
        const caidos = g.filter(caido);
        if (!caidos.length || explicados.has(g)) continue;
        // Caíram juntos todos os ligados a um ponto desenhado: o que têm em
        // comum é o ponto (energia, switch, subida), e é ele que responde.
        const ponto = dist ? null : g.filter((id) => desenhado(id) && emQueda(id, 'segmento')).sort(ordem)[0];
        if (ponto) {
            quedas.set(ponto, []);
            continue;
        }
        const borda = dist ? Math.max(...caidos.map(longe)) : 0;
        (dist ? caidos.filter((id) => longe(id) === borda) : [caidos.sort(ordem)[0]])
            .forEach((id) => quedas.set(id, []));
    }

    // Duas causas no mesmo grupo dividem a sombra: cada caído conta para a
    // causa mais próxima (no empate, a de menor id), e não para as duas. A
    // porta caída que dá em segmento é causa como as outras.
    const causaDe = new Map([...daPorta, ...[...quedas.keys()].map((id) => [id, id])]);
    const naSombra = new Map();
    for (let fronteira = [...causaDe.keys()]; fronteira.length;) {
        const nova = new Map();
        for (const de of fronteira) {
            for (const { para, l } of aoLado(de)) {
                if (causaDe.has(para) || !passa(de, para, l)) continue;
                if (!nova.has(para) || ordem(causaDe.get(de), nova.get(para)) < 0) nova.set(para, causaDe.get(de));
            }
        }
        nova.forEach((causa, id) => {
            causaDe.set(id, causa);
            if (caido(id)) naSombra.set(causa, (naSombra.get(causa) || 0) + 1);
        });
        fronteira = [...nova.keys()];
    }
    return { nome, quedas, portas, naSombra, noPonto: (id) => (desenhado(id) ? caidosNoPonto(id) : []) };
}

/** Os hosts caídos que são causa; os outros caídos são sombra. */
export const causas = (t) => new Set(analisar(t).quedas.keys());

/** O estado como o ícone o mostra: o caído é `epicentro`, se é causa, ou `sombra`. Proxy fora é causa de si mesmo. */
export const visualDe = (n, causa) => (n.estado !== 'queda' ? n.estado : (n.tipo === 'proxy' || causa.has(n.id) ? 'epicentro' : 'sombra'));

/** Entre as que empatam na hora e na sombra. */
const DEPOIS = { proxy: 0, queda: 1, porta: 2, cego: 3 };

/**
 * Um item por causa, não por linha (RD-24). Cada item:
 * { tipo: 'queda'|'porta'|'proxy'|'cego', chave, texto, detalhe (da ligação que caiu), sombra (quantos), desde (quando, se se sabe),
 * foco: [ids a centralizar] }.
 */
export function agrupar(t) {
    const { nome, quedas, portas, naSombra, noPonto } = analisar(t);
    const desde = new Map(t.nos.map((n) => [n.id, n.desde || 0]));
    // O ponto desenhado não diz onde fica: vai com o nome do primeiro host caído nele. Ele parou quando caiu o último.
    const itens = [...quedas].map(([id, epicentros]) => {
        const doPonto = noPonto(id), quando = Math.max(desde.get(id), ...doPonto.map((h) => desde.get(h)));
        return { tipo: 'queda', chave: id, foco: [id].concat(epicentros, doPonto), ...(quando ? { desde: quando } : {}),
            texto: nome(id) + doPonto.slice(0, 1).map((h) => ' de ' + nome(h)).join('') + ' parou' };
    }).concat([...portas.values()]);
    itens.forEach((i) => { i.sombra = naSombra.get(i.chave) || 0; });

    // Proxy fora: cada host cego diz quem o mede (`medido_por`), e é por aí que
    // se agrupa: a linha de gerência só existe para o órfão (RD-21), e o nó do
    // proxy pode nem vir na resposta. Proxy caído sem cego à vista também
    // entra. Cego medido por quem está de pé (dado velho) soma em um item sem
    // causa, em vez de ser atribuído por palpite.
    const fora = new Map();   // id de quem mede → { nome, seus }
    const dele = (m) => fora.get(m.id) || fora.set(m.id, { nome: m.nome, seus: [] }).get(m.id);
    const semCausa = [];
    for (const n of t.nos) {
        if (n.tipo === 'proxy' && n.estado === 'queda') dele(n);
        if (n.tipo !== 'host' || n.estado !== 'cego') continue;
        if (n.medido_por && n.medido_por.estado === 'queda') dele(n.medido_por).seus.push(n.id);
        else semCausa.push(n.id);
    }
    for (const [id, { nome: quem, seus }] of fora) {
        const mede = (id === 'servidor' || /^proxy(?![a-z])/i.test(quem) ? '' : 'proxy ') + quem;   // "proxy sem acesso" e "proxy4" já dizem o que é
        itens.push({ tipo: 'proxy', chave: id, sombra: 0, foco: [id].concat(seus), texto: (seus.length
            ? 'Sem visão de ' + hosts(seus.length) + ': ' + mede
            : 'P' + mede.slice(1)) + ' fora' });
    }
    if (semCausa.length) {
        itens.push({ tipo: 'cego', chave: 'cego', sombra: 0, foco: semCausa, texto: 'Sem visão de ' + hosts(semCausa.length) });
    }
    // O proxy fora primeiro, porque cega os outros; depois, da mais recente para a mais antiga, e as sem hora no fim. No empate, a maior
    // sombra e o menor id: a ordem da resposta não muda a lista.
    return itens.sort((x, y) => (y.tipo === 'proxy') - (x.tipo === 'proxy') || (y.desde || 0) - (x.desde || 0)
        || y.sombra - x.sombra || DEPOIS[x.tipo] - DEPOIS[y.tipo] || ordem(x.chave, y.chave));
}

/**
 * RF-10: texto do selo, ou '' se não há o que avisar. `geradoEm` é o do último
 * mapa bom; sem mapa nenhum quem fala é a mensagem de erro, não o selo.
 */
export function selo(agora, geradoEm, velhoS, falhas) {
    if (geradoEm === null || geradoEm === undefined) return '';
    const idade = agora - geradoEm;
    if (falhas < 2 && idade <= velhoS) return '';
    return 'Sem atualização há ' + Math.max(1, Math.floor(idade / 60)) + ' min';
}
