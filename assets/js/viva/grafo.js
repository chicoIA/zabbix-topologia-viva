// SPDX-License-Identifier: AGPL-3.0-or-later
// Da resposta do agente aos elementos do Cytoscape (RF-03, RF-06).
//
// Três níveis pelo zoom, com nós compostos: host → portas → VLANs. O host já
// nasce do tamanho da caixa cheia: abrir as portas preenche a caixa, não
// empurra ninguém. Os filhos só existem acima do zoom 1.2 e só para o que está
// na tela. Atualizar aplica só a diferença: quem já está no mapa não muda de
// lugar.
//
// Sem DOM: recebe o `cy` pronto e roda igual no Node (tools/testes/).

import { causas } from './incidentes.js';

export const ZOOM_PORTAS = 1.2;
export const ZOOM_VLANS = 2.4;

// Medidas em pixels do modelo. As de porta e VLAN valem também no estilo.js.
export const L_PORTA = 120, A_PORTA = 16, L_VLAN = 24, A_VLAN = 8;
export const BORDA = 8, BORDA_PORTA = 4;
const FOLGA = 4, A_ROTULO = 14, POR_COLUNA = 8, POR_LINHA = 4;
const VAO = 70;   // entre ilhas, no leiaute
const MARGEM = 24;   // entre o que foi trazido e a borda da tela

const SEVERIDADE = ['', 'informação', 'atenção', 'média', 'alta', 'desastre'];
const porId = (x, y) => (x.data.id < y.data.id ? -1 : 1);
const assinatura = (d) => JSON.stringify(d);
const HOSTS = 'node[nivel = "no"]';
const BAIRROS = 'node[nivel = "bairro"]';
// Provas que são da rede lógica (RD-14): a ligação física que as tem é também virtual.
const LOGICAS = ['roteamento', 'rede'];

/** Caixa do host cheia: tamanho e o centro de cada porta, relativo ao centro do host. */
function caixa(portas) {
    const topo = [];
    const blocos = portas.map((p, i) => {
        const c = Math.floor(i / POR_COLUNA);
        const a = p.vlans.length
            ? A_ROTULO + Math.ceil(p.vlans.length / POR_LINHA) * (A_VLAN + 2) + 2
            : A_PORTA;
        const y = topo[c] || 0;
        topo[c] = y + a + FOLGA;
        return { c, y, a };
    });
    const l = Math.ceil(portas.length / POR_COLUNA) * (L_PORTA + FOLGA) - FOLGA;
    const a = Math.max(0, ...topo) - FOLGA;
    return { l: l + 2 * BORDA, a: a + 2 * BORDA, blocos: blocos.map((b) => (
        { x: -l / 2 + b.c * (L_PORTA + FOLGA) + L_PORTA / 2, y: -a / 2 + b.y + b.a / 2, a: b.a })) };
}

/** Estado também no rótulo, não só na cor. O saudável leva só o nome. */
function rotuloNo(n, visual) {
    const estado = {
        problema: '! problema' + (n.severidade ? ': ' + SEVERIDADE[n.severidade] : ''),
        epicentro: '✕ parou',
        sombra: 'na sombra',
        cego: 'sem visão',
        desconhecido: '? sem dado',
    }[visual];
    const fora = n.nao_monitorados ? '+' + n.nao_monitorados + ' fora do Zabbix' : '';
    return [n.nome, fora, estado].filter(Boolean);
}

/**
 * Nós e ligações no nível do host, em ordem de id (a ordem da resposta não
 * muda o desenho). Ligação com ponta ausente fica de fora: o Cytoscape
 * recusaria o lote inteiro.
 */
export function elementos(t) {
    const no = new Map(t.nos.map((n) => [n.id, n]));
    const causa = causas(t);
    const portaCaida = (n, porta) => n.portas.some((p) => p.nome === porta && p.estado === 'down');

    const nos = t.nos.map((n) => {
        // A causa é a mesma da faixa (incidentes.js); o resto dos caídos é
        // consequência (sombra). Proxy fora é causa de si mesmo.
        const visual = n.estado !== 'queda' ? n.estado
            : (n.tipo === 'proxy' || causa.has(n.id) ? 'epicentro' : 'sombra');
        const linhas = rotuloNo(n, visual);
        const c = caixa(n.portas);
        return { data: {
            id: n.id, nivel: 'no', tipo: n.tipo, visual, rotulo: linhas.join('\n'),
            l: Math.max(120, c.l, 16 + 6.5 * Math.max(...linhas.map((x) => x.length))),
            a: Math.max(34, c.a, 8 + 13 * linhas.length),
            portas: n.portas,
        } };
    });

    const ligacoes = t.ligacoes.filter((l) => no.has(l.a) && no.has(l.b)).map((l) => {
        const a = no.get(l.a), b = no.get(l.b);
        // O ícone de corte vai na ponta que caiu; sem saber qual, no meio.
        let corte = '';
        if (l.epicentro) {
            corte = (a.estado === 'queda' || portaCaida(a, l.porta_a)) ? 'a'
                : ((b.estado === 'queda' || portaCaida(b, l.porta_b)) ? 'b' : 'meio');
        }
        const selo = l.transporte.filter((x) => x !== 'radio').map((x) => x.toUpperCase()).join('+');
        const rotulo = [
            corte === 'meio' ? '✂' : '',
            l.conflito ? '≠' : '',
            l.transporte.includes('radio') ? '))) (((' : '',
            selo,
            l.estado === 'cego' ? 'sem visão' : '',
            l.estado === 'desconhecido' ? '?' : '',
        ].filter(Boolean).join(' ');
        return { data: {
            id: l.id, source: l.a, target: l.b, a: l.a, b: l.b, porta_a: l.porta_a, porta_b: l.porta_b,
            camada: l.camada, fisica: l.camada === 'fisica',
            virtual: l.camada === 'virtual' || (l.provas || []).some((p) => LOGICAS.includes(p.fonte)),
            estado: l.estado, epicentro: !!l.epicentro, conflito: !!l.conflito,
            presumida: l.veredito === 'presumida', selo: !!selo, rotulo,
            corte_a: corte === 'a' ? '✂' : '', corte_b: corte === 'b' ? '✂' : '',
        } };
    });

    return nos.sort(porId).concat(ligacoes.sort(porId));
}

/**
 * Filhos de um host: as portas (nível 2) e, dentro delas, as VLANs (nível 3).
 * `rel` é a posição relativa ao centro do host. A VLAN é sempre filha da porta,
 * e a porta, do host.
 */
export function filhos(d, nivel) {
    const blocos = caixa(d.portas).blocos;
    const saida = [];
    d.portas.forEach((p, i) => {
        const b = blocos[i];
        const id = d.id + '|p|' + p.nome;
        const marca = p.estado === 'down' ? '✕ ' : (p.estado === 'desconhecido' ? '? ' : '');
        saida.push({ rel: { x: b.x, y: b.y }, data: {
            id, parent: d.id, nivel: 'porta', estado: p.estado, l: L_PORTA, a: b.a,
            rotulo: marca + p.nome + (p.membros && p.membros.length ? ' (LAG)' : ''),
        } });
        if (nivel < 3) return;
        const x0 = b.x - (Math.min(p.vlans.length, POR_LINHA) * (L_VLAN + 2) - 2) / 2 + L_VLAN / 2;
        const y0 = b.y - b.a / 2 + A_ROTULO + A_VLAN / 2;
        p.vlans.forEach((v, k) => saida.push({
            rel: { x: x0 + (k % POR_LINHA) * (L_VLAN + 2), y: y0 + Math.floor(k / POR_LINHA) * (A_VLAN + 2) },
            data: {
                id: id + '|v|' + v.interface, parent: id, nivel: 'vlan', estado: v.estado,
                inferido: v.aninhamento === 'inferido',
                rotulo: (v.estado === 'down' ? '✕' : '') + (v.id === null ? 'vlan' : v.id),
            },
        }));
    });
    return saida;
}

/** O que entra, o que sai e o que muda. `atuais`: Map de id → assinatura. */
export function diferenca(atuais, novos) {
    const ids = new Set(novos.map((e) => e.data.id));
    return {
        entram: novos.filter((e) => !atuais.has(e.data.id)),
        mudam: novos.filter((e) => atuais.has(e.data.id) && atuais.get(e.data.id) !== assinatura(e.data)),
        saem: [...atuais.keys()].filter((id) => !ids.has(id)),
    };
}

/** Fecha um host: as ligações voltam das portas para ele e os filhos saem. */
function recolher(h) {
    const dentro = h.descendants();
    if (!dentro.length) return;
    const p = Object.assign({}, h.position());
    dentro.connectedEdges().forEach((e) => {
        const onde = {};
        if (dentro.contains(e.source())) onde.source = e.data('a');
        if (dentro.contains(e.target())) onde.target = e.data('b');
        e.move(onde);
    });
    dentro.remove();
    h.position(p);
}

/** Onde a ligação encosta: na porta, se ela estiver aberta; senão, no host. */
function ponta(cy, id, porta) {
    const h = cy.getElementById(id);
    if (!porta || !h.isParent()) return id;
    const p = h.data('portas').find((x) => x.nome === porta || x.vlans.some((v) => v.interface === porta));
    return p ? id + '|p|' + p.nome : id;
}

/**
 * Ajusta o detalhe ao zoom (RF-03). Chamada a cada mudança de zoom ou de
 * janela, e depois de cada atualização. `tela` existe para o teste; no
 * navegador vale a área visível.
 */
export function detalhar(cy, tela) {
    const zoom = cy.zoom();
    const nivel = zoom >= ZOOM_VLANS ? 3 : (zoom >= ZOOM_PORTAS ? 2 : 1);
    const t = tela || cy.extent();
    cy.batch(() => {
        cy.nodes(HOSTS).forEach((h) => {
            const d = h.data();
            const p = Object.assign({}, h.position());
            const naTela = p.x + d.l / 2 >= t.x1 && p.x - d.l / 2 <= t.x2
                && p.y + d.a / 2 >= t.y1 && p.y - d.a / 2 <= t.y2;
            const quer = naTela && d.portas.length ? nivel : 1;
            if ((h.scratch('_tv_nivel') || 1) === quer && !h.scratch('_tv_sujo')) return;
            recolher(h);
            if (quer > 1) {
                filhos(d, quer).forEach((f) => cy.add({
                    data: f.data, position: { x: p.x + f.rel.x, y: p.y + f.rel.y },
                    grabbable: false, pannable: true,
                }));
            }
            h.scratch('_tv_nivel', quer);
            h.scratch('_tv_sujo', false);
        });
        cy.edges().forEach((e) => {
            const a = ponta(cy, e.data('a'), e.data('porta_a'));
            const b = ponta(cy, e.data('b'), e.data('porta_b'));
            if (a !== e.source().id() || b !== e.target().id()) e.move({ source: a, target: b });
        });
        // O epicentro e o nome dos hosts têm de ser vistos de longe: crescem quando o zoom afasta.
        const longe = Math.max(1, Math.round(7 / zoom) / 10);
        cy.elements('edge[?epicentro], ' + HOSTS + ', ' + BAIRROS)
            .filter((e) => e.data('longe') !== longe).data('longe', longe);
    });
    return nivel;
}

/**
 * Leiaute de um conjunto de nós, pelas ligações dadas (D-07). Determinístico:
 * parte de uma grade em ordem de id e roda o `cose` sem sorteio. Mesma entrada,
 * mesmas posições, em qualquer tamanho de janela: por isso sem gravidade (o
 * `cose` puxa para o centro da janela) e com as ilhas arrumadas aqui, não por
 * ele (que usa a proporção da janela).
 */
function espalhar(nos, ligacoes, esfria) {
    const colunas = Math.ceil(Math.sqrt(nos.length));
    nos.sort((x, y) => (x.id() < y.id() ? -1 : 1)).forEach((h, i) => {
        h.position({ x: (i % colunas) * 220, y: Math.floor(i / colunas) * 110 });
    });
    if (ligacoes.length) puxar(ligacoes.connectedNodes(), ligacoes, esfria);

    // Ilhas (componentes) em prateleiras: a maior primeiro, as soltas no fim.
    const ilhas = nos.union(ligacoes).components().map((c) => {
        const n = c.nodes();
        return { n, id: n.map((h) => h.id()).sort()[0], ...area(n) };
    }).sort((p, q) => (q.l * q.a - p.l * p.a) || (p.id < q.id ? -1 : 1));
    const largura = 1.6 * Math.sqrt(ilhas.reduce((s, c) => s + (c.l + VAO) * (c.a + VAO), 0));
    let x = 0, y = 0, altura = 0;
    ilhas.forEach((c) => {
        if (x > 0 && x + c.l > largura) {
            x = 0;
            y += altura + VAO;
            altura = 0;
        }
        c.n.shift({ x: x - c.x1, y: y - c.y1 });
        x += c.l + VAO;
        altura = Math.max(altura, c.a);
    });
}

/** As ligações puxam os nós (`cose`), e quem ficou por cima de outro se afasta. */
function puxar(nos, ligacoes, esfria = 0.99) {
    nos.union(ligacoes).layout({
        name: 'cose', animate: false, randomize: false, fit: false, gravity: 0,
        idealEdgeLength: () => 80, edgeElasticity: () => 100, nodeRepulsion: () => 100000, nodeOverlap: 4,
        coolingFactor: esfria,
    }).run();
    // O `cose` do Cytoscape 3.28.1 trata a caixa do nó com largura e altura
    // trocadas. Medido em 300 nós: 95 pares de caixas sobrepostas e um desenho
    // em pé; trocando x por y na saída, nenhuma sobreposição e desenho deitado,
    // como a tela.
    const caixas = nos.map((h) => ({ h, x: h.position('y'), y: h.position('x'), l: h.data('l') + 2 * FOLGA, a: h.data('a') + 2 * FOLGA }));
    // Os bairros, de tamanhos bem diferentes, ainda se sobrepõem (78 pares em 218): cada par se afasta pelo lado em que falta menos.
    for (let volta = 0, mexeu = true; mexeu && volta < 300; volta++) {
        mexeu = false;
        for (let i = 0; i < caixas.length; i++) {
            for (let j = i + 1; j < caixas.length; j++) {
                const p = caixas[i], q = caixas[j];
                const dx = (p.l + q.l) / 2 - Math.abs(p.x - q.x), dy = (p.a + q.a) / 2 - Math.abs(p.y - q.y);
                if (dx <= 0.01 || dy <= 0.01) continue;
                mexeu = true;
                const eixo = dx < dy ? 'x' : 'y', passo = Math.min(dx, dy) / 2 * (p[eixo] < q[eixo] ? 1 : -1);
                p[eixo] -= passo;
                q[eixo] += passo;
            }
        }
    }
    caixas.forEach(({ h, x, y }) => h.position({ x, y }));
}

/** O retângulo que os nós ocupam. */
function area(nos) {
    const lados = nos.map((h) => ({ ...h.position(), l: h.data('l') / 2, a: h.data('a') / 2 }));
    const x1 = Math.min(...lados.map((h) => h.x - h.l)), y1 = Math.min(...lados.map((h) => h.y - h.a));
    return { x1, y1, l: Math.max(...lados.map((h) => h.x + h.l)) - x1, a: Math.max(...lados.map((h) => h.y + h.a)) - y1 };
}

/**
 * Mapa total (RF-13): cada mapa é um bairro. O host fica no primeiro mapa em que está; o ponto, o proxy e quem não tem mapa,
 * com o primeiro vizinho que tiver. Devolve [{ nome, nos }].
 */
function bairros(cy, mapas) {
    const de = new Map();
    mapas.forEach((m, i) => m.hosts.forEach((h) => { if (!de.has('host:' + h)) de.set('host:' + h, i); }));
    const grupos = mapas.map((m) => ({ nome: m.nome, nos: cy.collection() })).concat({ nome: 'Fora dos mapas', nos: cy.collection() });
    const partes = grupos.map(() => []);
    cy.nodes(HOSTS).forEach((n) => {
        const perto = de.has(n.id()) ? n : n.connectedEdges().map((e) => cy.getElementById(e.data('a') === n.id() ? e.data('b') : e.data('a')))
            .find((v) => de.has(v.id()));
        partes[perto ? de.get(perto.id()) : mapas.length].push(n);
    });
    return grupos.map((g, i) => ({ ...g, nos: g.nos.union(partes[i]) })).filter((g) => g.nos.length);
}

/** O fundo de cada bairro, com o nome do mapa, no tamanho do que há nele agora. */
function demarcar(cy, grupos) {
    cy.batch(() => {
        cy.nodes(BAIRROS).remove();
        grupos.forEach((g, i) => {
            const r = area(g.nos);
            // Em cima, uma faixa a mais para o nome.
            cy.add({ data: { id: 'bairro|' + i, nivel: 'bairro', rotulo: g.nome, l: r.l + 2 * VAO, a: r.a + 3 * VAO },
                position: { x: r.x1 + r.l / 2, y: r.y1 + (r.a - VAO) / 2 }, grabbable: false, pannable: true });
        });
    });
}

/**
 * Posições do zero. Com `mapas`, é o mapa total: arruma cada bairro por dentro e depois os bairros entre si, pelas ligações que os
 * cruzam. De uma vez só, o `cose` compara todos com todos: medido em 1.493 nós, 90 s com a tela parada.
 */
export function arrumar(cy, mapas) {
    const nos = cy.nodes(HOSTS);
    nos.forEach((h) => { recolher(h); h.scratch('_tv_nivel', 1); });
    if (!mapas) return espalhar(nos, cy.edges());
    const grupos = bairros(cy, mapas);
    // Sem a gerência: ela faria de cada proxy um leque enorme (3 s para 179 nós) e puxaria todos os bairros para perto dele.
    const vizinhos = cy.edges('[camada != "internet"]');
    grupos.forEach((g) => espalhar(g.nos, g.nos.edgesWith(g.nos).intersection(vizinhos)));
    demarcar(cy, grupos);
    const onde = new Map();
    grupos.forEach((g, i) => g.nos.forEach((n) => onde.set(n.id(), 'bairro|' + i)));
    const cruzam = new Set(vizinhos.map((e) => [onde.get(e.data('a')), onde.get(e.data('b'))].sort().join('>')));
    const ruas = cy.add([...cruzam].map((par) => par.split('>')).filter(([a, b]) => a !== b).map(([source, target]) => ({ data: { source, target } })));
    const antes = grupos.map((g, i) => ({ ...cy.getElementById('bairro|' + i).position() }));
    espalhar(cy.nodes(BAIRROS), ruas, 0.97);   // medido em 218 bairros: um terço das voltas, e as ligações saem até mais curtas
    ruas.remove();
    grupos.forEach((g, i) => {
        const p = cy.getElementById('bairro|' + i).position();
        g.nos.shift({ x: p.x - antes[i].x, y: p.y - antes[i].y });
    });
}

// ponytail: nó novo encosta no primeiro vizinho já colocado, em fila à direita
// dele; pode cair sobre outro nó. Basta para a rede que muda aos poucos; se
// incomodar, o botão "Reorganizar" refaz tudo.
function encostar(cy, soltos) {
    const falta = new Set(soltos.map((n) => n.id()));
    let andou = true;
    while (andou) {
        andou = false;
        soltos.forEach((n) => {
            if (!falta.has(n.id())) return;
            const v = n.neighborhood('node').filter((x) => !falta.has(x.id()))[0];
            if (!v) return;
            const fila = v.scratch('_tv_fila') || 0;
            v.scratch('_tv_fila', fila + 1);
            n.position({
                x: v.position('x') + (v.data('l') + n.data('l')) / 2 + 60,
                y: v.position('y') + fila * (n.data('a') + 20),
            });
            falta.delete(n.id());
            andou = true;
        });
    }
    // Sem vizinho no mapa: em fila, abaixo de tudo.
    const postos = cy.nodes(HOSTS).filter((n) => !falta.has(n.id()));
    const base = Math.max(...postos.map((n) => n.position('y') + n.data('a') / 2));
    let x = Math.min(...postos.map((n) => n.position('x')));
    soltos.filter((n) => falta.has(n.id())).forEach((n) => {
        n.position({ x: x + n.data('l') / 2, y: base + 60 + n.data('a') / 2 });
        x += n.data('l') + 30;
    });
}

/**
 * Leva o `cy` ao estado da resposta, mexendo só no que mudou (RF-06). Nó novo
 * usa a posição salva, se houver; se tudo é novo, arruma; senão, encosta.
 * Devolve quantos nós ganharam posição agora (para o chamador salvar).
 */
export function aplicar(cy, t, salvas, mapas) {
    const atuais = new Map(cy.elements(HOSTS + ', edge').map((e) => [e.id(), e.scratch('_tv')]));
    const dif = diferenca(atuais, elementos(t));
    const soltos = [];
    cy.batch(() => {
        dif.saem.forEach((id) => {
            const e = cy.getElementById(id);
            if (e.isNode()) recolher(e);
            e.remove();
        });
        dif.mudam.forEach((def) => {
            const e = cy.getElementById(def.data.id);
            e.data(def.data);
            e.scratch('_tv', assinatura(def.data));
            if (e.isNode()) e.scratch('_tv_sujo', true);
        });
        // Os nós primeiro: a ligação precisa das duas pontas.
        dif.entram.forEach((def) => {
            const p = salvas && salvas[def.data.id];
            const e = cy.add(p && !def.data.source ? { data: def.data, position: { x: p[0], y: p[1] } } : def);
            e.scratch('_tv', assinatura(def.data));
            if (e.isNode() && !p) soltos.push(e);
        });
    });
    if (soltos.length && soltos.length === cy.nodes(HOSTS).length) arrumar(cy, mapas);
    else if (soltos.length) encostar(cy, soltos);
    if (mapas) demarcar(cy, bairros(cy, mapas));
    return soltos.length;
}

/**
 * Só as ligações da camada (RF-12): `fisica`, `virtual` ou `todas`. Ninguém muda de lugar. O ponto, o proxy e o servidor só estão no
 * mapa pelas ligações deles: sem nenhuma à vista, saem também.
 */
export function mostrar(cy, camada) {
    cy.batch(() => {
        cy.edges().forEach((e) => {
            e.toggleClass('tv-fora', camada !== 'todas' && !e.data(camada));
            e.toggleClass('tv-logica', camada === 'virtual');
        });
        cy.nodes(HOSTS + '[tipo != "host"]').forEach((n) => n.toggleClass('tv-fora', n.connectedEdges().every((e) => e.hasClass('tv-fora'))));
    });
}

/**
 * Desloca o mapa para `eles` não ficarem além da borda direita. Só o que
 * falta, sem mexer no zoom; se não cabem, vale a ponta esquerda. `largura`
 * existe para o teste; no navegador vale a da tela.
 */
export function trazer(cy, eles, largura) {
    const caixa = eles.renderedBoundingBox();
    const passa = caixa.x2 + MARGEM - (largura || cy.width());
    if (passa > 0) cy.panBy({ x: -Math.min(passa, Math.max(0, caixa.x1 - MARGEM)), y: 0 });
}

/** Posições dos hosts, para guardar por mapa. */
export function posicoes(cy) {
    const saida = {};
    cy.nodes(HOSTS).forEach((h) => { saida[h.id()] = [Math.round(h.position('x')), Math.round(h.position('y'))]; });
    return saida;
}
