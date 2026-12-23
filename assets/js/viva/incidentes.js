// SPDX-License-Identifier: AGPL-3.0-or-later
// Faixa de incidentes (RF-05) e selo de dado velho (RF-10). Só funções puras:
// recebem a resposta de topologia.schema.json e devolvem o texto pronto. O
// estado já vem decidido pelo agente (RD-22 a RD-24); aqui só se agrupa.

export const hosts = (n) => n + (n === 1 ? ' host' : ' hosts');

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
 * Quem responde por cada queda (RD-24). A faixa e o desenho leem daqui, para
 * dizerem o mesmo:
 * - `quedas`: host caído que é causa → as ligações epicentro dele;
 * - `portas`: os itens de porta caída, por chave;
 * - `grupos`: id → os caídos ligados a ele por ligações em 'sombra', ele incluído.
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
    // id dele diz quem são (RD-18). Dono fora da permissão: sem resposta.
    const dono = (id) => {
        const m = /^segmento:(\d+):(.+)$/.exec(id);
        return m && no.has('host:' + m[1]) ? ['host:' + m[1], m[2]] : null;
    };

    const grupos = new Map();
    for (const n of t.nos) {
        if (n.estado !== 'queda' || grupos.has(n.id)) continue;
        const g = [n.id];
        grupos.set(n.id, g);
        for (let i = 0; i < g.length; i++) {
            for (const { para, l } of aoLado(g[i])) {
                if (l.estado === 'sombra' && no.has(para) && !grupos.has(para)) {
                    grupos.set(para, g);
                    g.push(para);
                }
            }
        }
    }
    const atras = (id) => grupos.get(id).filter(caido);

    // Epicentros: pelo host caído (o dono, se quem caiu foi o segmento); sem
    // host caído, pela porta caída.
    const quedas = new Map();
    const portas = new Map();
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
        // Atrás da porta só há sombra quando ela dá em um segmento.
        const sombra = seg ? atras(seg).length : 0;
        const item = portas.get(chave) || { tipo: 'porta', chave, sombra, foco: [], texto: (dona
            ? nome(dona[0]) + ': porta ' + dona[1] + ' caiu'
            : 'Ligação ' + nome(l.a) + ' — ' + nome(l.b) + ' caiu') + (sombra ? ' · ' + sombra + ' na sombra' : '') };
        item.foco.push(l.id);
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
        const borda = dist ? Math.max(...caidos.map(longe)) : 0;
        (dist ? caidos.filter((id) => longe(id) === borda) : [caidos.sort()[0]])
            .forEach((id) => quedas.set(id, []));
    }
    return { nome, quedas, portas, atras };
}

/** Os hosts caídos que são causa; os outros caídos são sombra. */
export const causas = (t) => new Set(analisar(t).quedas.keys());

/**
 * Um item por causa, não por linha (RD-24). Cada item:
 * { tipo: 'queda'|'porta'|'proxy'|'cego', chave, texto, foco: [ids a centralizar] }.
 */
export function agrupar(t) {
    const { nome, quedas, portas, atras } = analisar(t);
    const itens = [...quedas].map(([id, epicentros]) => {
        const sombra = atras(id).filter((x) => !quedas.has(x)).length;
        return { tipo: 'queda', chave: id, sombra, foco: [id].concat(epicentros),
            texto: nome(id) + ' parou' + (sombra ? ' · ' + sombra + ' na sombra' : '') };
    });
    itens.sort((x, y) => y.sombra - x.sombra);
    itens.push(...portas.values());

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
        itens.push({ tipo: 'proxy', chave: id, foco: [id].concat(seus), texto: seus.length
            ? 'Sem visão de ' + hosts(seus.length) + ': ' + (id === 'servidor' ? '' : 'proxy ') + quem + ' fora'
            : 'Proxy ' + quem + ' fora' });
    }
    if (semCausa.length) {
        itens.push({ tipo: 'cego', chave: 'cego', foco: semCausa, texto: 'Sem visão de ' + hosts(semCausa.length) });
    }
    return itens;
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
