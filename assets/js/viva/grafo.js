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
import { abreviar, curtos } from './portas.js';

export const ZOOM_PORTAS = 1.2;
export const ZOOM_VLANS = 2.4;

// Medidas em pixels do modelo. As de porta e VLAN valem também no estilo.js.
export const L_PORTA = 120, A_PORTA = 16, L_VLAN = 24, A_VLAN = 8;
export const BORDA = 8, BORDA_PORTA = 4;
const FOLGA = 4, A_ROTULO = 14, POR_COLUNA = 8, POR_LINHA = 4;
const VAO = 70;   // entre ilhas, no leiaute
const MARGEM = 24;   // entre o que foi trazido e a borda da tela

// Largura de um rótulo de host, em pixels do modelo. Sem tela (nos testes) vale a conta por letra; a página troca pela medida
// de verdade, para a ficha do host abraçar o nome (RF-17). Só o desenho usa: o leiaute continua na conta, igual em toda máquina.
let largura = (texto) => 6.5 * texto.length;
export function medirCom(funcao) {
    largura = funcao;
}

const SEVERIDADE = ['', 'informação', 'atenção', 'média', 'alta', 'desastre'];
const porId = (x, y) => (x.data.id < y.data.id ? -1 : 1);
const assinatura = (d) => JSON.stringify(d);
const HOSTS = 'node[nivel = "no"]';
const BAIRROS = 'node[nivel = "bairro"]';
// As ligações de verdade. As arestas provisórias da conversa (009, conversa.js: dado `rascunho`) são só desenho: não puxam ninguém
// no arranjo, não escolhem bairro e não entram no filtro de camada. A diferença as tira a cada leitura, e a conversa as refaz.
const LIGACOES = 'edge[!rascunho]';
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
    // O nome do segmento é o da porta em que ele está: sai curto, como a porta no desenho (RF-16).
    const nome = n.tipo === 'segmento' ? n.nome.split(' ').map(abreviar).join(' ') : n.nome;
    return [nome, fora, estado].filter(Boolean);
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
        // A elipse do segmento e o hexágono de quem mede perdem os cantos: pedem mais folga em volta do nome (estilo.js).
        const folga = n.tipo === 'host' ? 0 : 30;
        // O lugar reservado no leiaute: a caixa cheia, com as portas. É o que garante que abrir um host não cobre o vizinho.
        const l = Math.max(120, c.l, 16 + folga + 6.5 * Math.max(...linhas.map((x) => x.length)));
        return { data: {
            id: n.id, nivel: 'no', tipo: n.tipo, visual, rotulo: linhas.join('\n'),
            l, a: Math.max(34, c.a, 10 + (folga && 12) + 13 * linhas.length),
            // O que se desenha com o host fechado: uma ficha do tamanho do nome, nunca maior que o lugar dela (RF-17).
            lc: Math.min(l, Math.max(56, 18 + folga + Math.ceil(Math.max(...linhas.map(largura))))),
            ac: 10 + (folga && 12) + 13 * linhas.length,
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
            // RF-12: o protocolo da ligação que não é cabo nem sessão, como a de gerência.
            udp: l.transporte.includes('udp'), tcp: l.transporte.includes('tcp'),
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
    const nomes = curtos(d.portas.map((p) => p.nome));
    const saida = [];
    d.portas.forEach((p, i) => {
        const b = blocos[i];
        const id = d.id + '|p|' + p.nome;
        const marca = p.estado === 'down' ? '✕ ' : (p.estado === 'desconhecido' ? '? ' : '');
        saida.push({ rel: { x: b.x, y: b.y }, data: {
            id, parent: d.id, nivel: 'porta', estado: p.estado, l: L_PORTA, a: b.a,
            rotulo: marca + nomes[i] + (p.membros && p.membros.length ? ' (LAG)' : ''),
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
    // O centro que o Cytoscape calcula para o host aberto não é o dele: a posição sai de um filho, que guarda a distância até lá.
    const f = dentro.filter(':childless')[0], rel = f.scratch('_tv_rel');
    const p = { x: f.position('x') - rel.x, y: f.position('y') - rel.y };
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
 * RF-17: de longe o nome cresce para ser lido (estilo.js, `deLonge`), e nem todos cabem. Fala quem importa mais: quem a busca achou,
 * o epicentro, quem tem problema e, depois, quem tem mais ligações. Quem cobriria um desses fica calado: vira um ponto, e o nome
 * volta ao aproximar ou sob o ponteiro. `fator` é o quanto o nome cresceu.
 */
function nomear(cy, fator) {
    const hs = cy.nodes(HOSTS);
    if (fator <= 1) return hs.filter('[?calado]').data('calado', false);
    const peso = (h) => (h.hasClass('tv-achado') ? 4e6 : 0) + ({ epicentro: 3e6, problema: 2e6, cego: 1e6 }[h.data('visual')] || 0) + h.degree();
    const postos = [];
    return hs.map((h) => ({ h, peso: peso(h) })).sort((x, y) => y.peso - x.peso || (x.h.id() < y.h.id() ? -1 : 1)).forEach(({ h }) => {
        const { x, y } = h.position(), l = h.data('lc') * fator / 2, a = h.data('ac') * fator / 2;
        // ponytail: cada um contra os que já falam; com 1.500 nós são poucos milissegundos. Grade, se a rede crescer dez vezes.
        const cobre = postos.some((q) => Math.abs(q.x - x) < q.l + l && Math.abs(q.y - y) < q.a + a);
        if (!cobre) postos.push({ x, y, l, a });
        if (!!h.data('calado') !== cobre) h.data('calado', cobre);
    });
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
        // Quem abre agora entra aos poucos; quem só foi refeito por um dado novo não pisca.
        const suave = typeof requestAnimationFrame === 'function';
        cy.nodes(HOSTS).forEach((h) => {
            const d = h.data();
            const onde = h.position();
            const naTela = onde.x + d.l / 2 >= t.x1 && onde.x - d.l / 2 <= t.x2
                && onde.y + d.a / 2 >= t.y1 && onde.y - d.a / 2 <= t.y2;
            const quer = naTela && d.portas.length ? nivel : 1;
            if ((h.scratch('_tv_nivel') || 1) === quer && !h.scratch('_tv_sujo')) return;
            const tinha = h.scratch('_tv_nivel') || 1;
            recolher(h);
            const p = Object.assign({}, h.position());   // só depois de fechado é o lugar dele
            if (quer > 1) {
                filhos(d, quer).forEach((f) => cy.add({
                    data: f.data, position: { x: p.x + f.rel.x, y: p.y + f.rel.y },
                    scratch: { _tv_rel: f.rel }, grabbable: false, pannable: true,
                    classes: suave && (f.data.nivel === 'vlan' ? tinha < 3 : tinha < 2) ? 'tv-nasce' : '',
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
        nomear(cy, Math.min(2.8, longe));
    });
    if (typeof requestAnimationFrame === 'function' && cy.nodes('.tv-nasce').length) {
        requestAnimationFrame(() => cy.destroyed() || cy.nodes('.tv-nasce').removeClass('tv-nasce'));
    }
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
    const porId = (x, y) => (x.id() < y.id() ? -1 : 1);
    nos.sort(porId).forEach((h, i) => {
        h.position({ x: (i % colunas) * 220, y: Math.floor(i / colunas) * 110 });
    });
    // As ligações também em ordem: a que já esteve em uma porta aberta volta ao host no fim da fila.
    if (ligacoes.length) puxar(ligacoes.connectedNodes().sort(porId), ligacoes.sort(porId), esfria);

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
function puxar(nos, ligacoes, esfria = nos.length > 300 ? 0.97 : 0.99) {   // acima disso a tela pararia: 15 s em 1.400 nós, e cai para 6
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
    // Os bairros, de tamanhos bem diferentes, ainda se sobrepõem: 78 pares em 218. Se não acabar, o desenho apertado demais abre
    // um pouco em volta do meio e tenta de novo.
    for (let vez = 0; !afastar(caixas) && vez < 12; vez++) {
        const meio = (eixo) => caixas.reduce((soma, c) => soma + c[eixo], 0) / caixas.length, mx = meio('x'), my = meio('y');
        caixas.forEach((c) => Object.assign(c, { x: mx + (c.x - mx) * 1.15, y: my + (c.y - my) * 1.15 }));
    }
    caixas.forEach(({ h, x, y }) => h.position({ x, y }));
}

/**
 * Cada par de caixas sobrepostas se afasta pelo lado em que falta menos. Duas quietas ficam como estão, até alguém empurrar uma.
 * Devolve se acabou: em ilha grande e apertada o empurra-empurra passa de 3.000 voltas (medido em uma de 666 nós).
 */
function afastar(caixas) {
    for (let volta = 0; volta < 300; volta++) {
        let mexeu = false;
        for (let i = 0; i < caixas.length; i++) {
            for (let j = i + 1; j < caixas.length; j++) {
                const p = caixas[i], q = caixas[j];
                const dx = (p.l + q.l) / 2 - Math.abs(p.x - q.x), dy = (p.a + q.a) / 2 - Math.abs(p.y - q.y);
                if (dx <= 0.01 || dy <= 0.01 || (p.quieto && q.quieto)) continue;
                mexeu = true;
                p.quieto = q.quieto = false;
                const eixo = dx < dy ? 'x' : 'y', passo = Math.min(dx, dy) / 2 * (p[eixo] < q[eixo] ? 1 : -1);
                p[eixo] -= passo;
                q[eixo] += passo;
            }
        }
        if (!mexeu) return true;
    }
    return false;
}

/** O retângulo que os nós ocupam. */
function area(nos) {
    const lados = nos.map((h) => ({ ...h.position(), l: h.data('l') / 2, a: h.data('a') / 2 }));
    const x1 = Math.min(...lados.map((h) => h.x - h.l)), y1 = Math.min(...lados.map((h) => h.y - h.a));
    return { x1, y1, l: Math.max(...lados.map((h) => h.x + h.l)) - x1, a: Math.max(...lados.map((h) => h.y + h.a)) - y1 };
}

// Acima disto a ilha de quem não tem mapa se arruma por galhos: o `cose` compara todos com todos da mesma ilha (medido em 1.491 nós
// ligados: 12 s com a tela parada). O ramo que junta GALHO nós se solta do pai, e também o que faria o pai passar de TETO.
const ILHA_GRANDE = 300, GALHO = 30, TETO = 100;

/** Visita em largura a partir de `inicio`: devolve a ordem e anota o pai de cada um. */
function emLargura(inicio, viz, visto, pai = new Map()) {
    const ordem = [inicio];
    visto.add(inicio);
    for (let i = 0; i < ordem.length; i++) {
        viz.get(ordem[i]).forEach((v) => {
            if (visto.has(v)) return;
            visto.add(v);
            pai.set(v, ordem[i]);
            ordem.push(v);
        });
    }
    return ordem;
}

/**
 * Quem não está em mapa nenhum se junta pela adjacência (RD-30): cada ilha é um grupo de desenho, sem nome. A ilha grande se
 * reparte em galhos, das pontas para o nó de mais ligações. `ids` e as listas de `viz` vêm em ordem: mesma rede, mesmos grupos.
 */
export function ilhas(ids, viz) {
    const visto = new Set(), grupos = [];
    ids.forEach((id) => {
        if (visto.has(id)) return;
        const ilha = emLargura(id, viz, visto);
        if (ilha.length <= ILHA_GRANDE) {
            grupos.push(ilha);
            return;
        }
        const grau = (v) => viz.get(v).length;
        const centro = ilha.reduce((m, v) => (grau(v) > grau(m) || (grau(v) === grau(m) && v < m) ? v : m));
        const pai = new Map(), ordem = emLargura(centro, viz, new Set(), pai);
        const peso = new Map(ordem.map((v) => [v, 1])), galhos = new Map([[centro, [centro]]]);
        for (let i = ordem.length - 1; i > 0; i--) {   // os filhos vêm depois do pai: de trás para a frente, o ramo já está somado
            const v = ordem[i], p = pai.get(v);
            if (peso.get(v) >= GALHO || peso.get(p) + peso.get(v) > TETO) galhos.set(v, [v]);
            else peso.set(p, peso.get(p) + peso.get(v));
        }
        const cabeca = new Map([[centro, centro]]);
        ordem.slice(1).forEach((v) => {
            cabeca.set(v, galhos.has(v) ? v : cabeca.get(pai.get(v)));
            if (!galhos.has(v)) galhos.get(cabeca.get(v)).push(v);
        });
        grupos.push(...galhos.values());
    });
    return grupos;
}

const SEM_NADA = 'Sem mapa e sem ligação';

/**
 * Mapa total (RF-13): cada mapa é um bairro, só com os hosts dele (RD-30). O host fica no menor mapa em que está, para o mapa
 * pequeno não sumir dentro do grande; o ponto, o proxy e o servidor, com o primeiro vizinho que tiver mapa. Quem não tem mapa não
 * ganha bairro, e fica com quem se liga, em grupos sem nome nem moldura que o leiaute leva para perto do bairro a que se ligam:
 * os ligados entre si, ou que pendem do mesmo nó de um mapa, formam uma ilha; quem só tem a gerência fica em fila com quem o lê,
 * o proxy ou o servidor. Quem não tem nem isso vai para um bloco só, com nome, menos no mapa livre.
 * Devolve [{ id, nome, nos }], e `fila` (com o `chefe`, se houver) no grupo que se arruma em fila, pelo nome.
 */
function bairros(cy, mapas) {
    const de = new Map(), perto = new Map();   // nó → índice do mapa: o dele, e o do primeiro vizinho que tem um
    [...mapas.keys()].sort((x, y) => mapas[x].hosts.length - mapas[y].hosts.length)
        .forEach((i) => mapas[i].hosts.forEach((h) => { if (!de.has('host:' + h)) de.set('host:' + h, i); }));
    // Pelo id, e pelas pontas de verdade: com as portas abertas a ligação sai do host, e o primeiro vizinho seria outro.
    const ligas = cy.edges(LIGACOES).map((e) => e.data()).filter((l) => l.a && l.b && l.a !== l.b).sort((x, y) => (x.id < y.id ? -1 : 1));
    ligas.forEach(({ a, b }) => {
        if (de.has(b) && !perto.has(a)) perto.set(a, de.get(b));
        if (de.has(a) && !perto.has(b)) perto.set(b, de.get(a));
    });
    const todos = cy.nodes(HOSTS), host = new Set(todos.filter('[tipo = "host"]').map((n) => n.id()));
    const cabos = ligas.filter((l) => l.camada !== 'internet'), comCabo = new Set(cabos.flatMap((l) => [l.a, l.b]));
    // A gerência não faz ilha: ela juntaria a rede inteira em volta de cada proxy. Mas quem só tem a gerência fica com quem o lê,
    // e o leque de linhas do proxy fica curto, dentro do grupo dele, em vez de cruzar o mapa.
    const lido = new Map();
    ligas.filter((l) => l.camada === 'internet').forEach(({ a, b }) => [[a, b], [b, a]].forEach(([x, y]) => {
        if (host.has(x) && !host.has(y) && !de.has(x) && !comCabo.has(x) && !lido.has(x)) lido.set(x, y);
    }));
    const partes = mapas.map(({ id, nome }) => ({ id, nome, nos: [] })), filas = new Map(), soltos = new Map();
    new Set(lido.values()).forEach((leitor) => filas.set(leitor, []));
    todos.forEach((n) => {
        const id = n.id(), fila = filas.get(id) || filas.get(lido.get(id));
        if (de.has(id)) partes[de.get(id)].nos.push(n);
        else if (fila) fila.push(n);
        // O vizinho só dá bairro a quem não é host: o host sem mapa não entra no bairro de um mapa que não é o dele.
        else if (!host.has(id) && perto.has(id)) partes[perto.get(id)].nos.push(n);
        else soltos.set(id, n);
    });
    const viz = new Map([...soltos.keys()].sort().map((id) => [id, new Set()])), pendem = new Map();
    cabos.forEach(({ a, b }) => [[a, b], [b, a]].forEach(([x, y]) => {
        if (!viz.has(x)) return;
        if (viz.has(y)) viz.get(x).add(y);
        else pendem.set(y, (pendem.get(y) || []).concat(x));
    }));
    // Os que pendem do mesmo nó de um mapa ficam juntos: ligados em fila, o que basta para a ilha ser uma só.
    pendem.forEach((lista) => [...new Set(lista)].sort().forEach((x, i, fila) => {
        if (!i) return;
        viz.get(x).add(fila[i - 1]);
        viz.get(fila[i - 1]).add(x);
    }));
    viz.forEach((v, id) => viz.set(id, [...v].sort()));
    const menor = (ids) => ids.reduce((m, v) => (v < m ? v : m));
    ilhas([...viz.keys()].filter((id) => comCabo.has(id)), viz)
        .forEach((ids) => partes.push({ id: 'ilha:' + menor(ids), nome: '', nos: ids.map((id) => soltos.get(id)) }));
    [...filas.keys()].sort().forEach((leitor) => partes.push({ id: 'ilha:' + leitor, nome: '', nos: filas.get(leitor), fila: true, chefe: leitor }));
    partes.push({ id: '', nome: mapas.length ? SEM_NADA : '', nos: [...viz.keys()].filter((id) => !comCabo.has(id)).map((id) => soltos.get(id)), fila: true });
    return partes.filter((g) => g.nos.length).map((g) => ({ ...g, nos: cy.collection().union(g.nos) }));
}

/**
 * O fundo de um bairro: em cima, a faixa do nome, que cresce com a largura como a letra dele (estilo.js). O grupo sem nome não tem
 * fundo; a caixa dele, com a mesma folga dos lados, só serve para arrumar os grupos entre si.
 */
function fundo(nos, nome) {
    const r = area(nos), l = r.l + 2 * VAO, faixa = nome ? Math.max(2 * VAO, 0.11 * l) : VAO;
    return { x: r.x1 + r.l / 2, y: r.y1 + (r.a + VAO - faixa) / 2, l, a: r.a + VAO + faixa };
}

/**
 * Desenha o fundo de cada bairro, com o nome do mapa, no tamanho do que há nele agora. Só o grupo com nome tem fundo: uma moldura
 * em volta de quem não tem mapa não diz nada. Com `todos`, cada grupo ganha a caixa dele: é como o leiaute arruma uns entre os outros.
 */
export function demarcar(cy, mapas, grupos = bairros(cy, mapas), todos = false) {
    cy.batch(() => {
        cy.nodes(BAIRROS).remove();
        grupos.forEach((g, i) => {
            if (!todos && !g.nome) return;
            const { x, y, l, a } = fundo(g.nos, g.nome);
            cy.add({ data: { id: 'bairro|' + i, nivel: 'bairro', rotulo: g.nome, l, a }, position: { x, y }, grabbable: false, pannable: true });
        });
    });
}

/**
 * Mapa total que mudou: quem entrou e quem trocou de mapa se arrumam entre si, logo abaixo dos que já estão no bairro. Depois os
 * bairros que receberam alguém empurram, inteiros, os que tocam. Os outros ficam como a pessoa deixou.
 */
function acomodar(cy, novos, grupos) {
    const todos = area(cy.nodes(HOSTS).difference(novos));
    const caixas = grupos.map((g) => {
        const n = g.nos.intersection(novos), velhos = g.nos.difference(n);
        if (n.length) {
            espalhar(n, n.edgesWith(n).filter('[camada != "internet"]'));
            const r = area(n), b = velhos.length ? area(velhos) : { x1: todos.x1, y1: todos.y1 + todos.a + 3 * VAO, a: 0 };
            n.shift({ x: b.x1 - r.x1, y: b.y1 + b.a + FOLGA - r.y1 });
        }
        const f = fundo(g.nos, g.nome);
        return { ...f, nos: g.nos, de: f, l: f.l + 2 * FOLGA, a: f.a + 2 * FOLGA, quieto: !n.length };
    });
    afastar(caixas);
    caixas.forEach((c) => c.nos.shift({ x: c.x - c.de.x, y: c.y - c.de.y }));
}

/**
 * Posições do zero. Com `mapas`, é o mapa total: arruma cada grupo por dentro e depois os grupos entre si, pelas ligações que os
 * cruzam. Com a lista vazia, é o mapa livre (RF-15): os mesmos grupos de adjacência, sem moldura nenhuma. De uma vez só, o `cose`
 * compara todos com todos: medido em 1.493 nós, 90 s com a tela parada.
 */
export function arrumar(cy, mapas) {
    const nos = cy.nodes(HOSTS), fora = cy.elements('.tv-fora');
    nos.forEach((h) => { recolher(h); h.scratch('_tv_nivel', 1); });
    // O `cose` lê o tamanho do nó no estilo: a borda que cresce de longe e o nó escondido pela camada mudariam o desenho.
    nos.removeData('longe');
    fora.removeClass('tv-fora');
    nos.forEach((h) => { h.outerWidth(); });   // quem acabou de fechar ainda teria o tamanho de aberto
    if (mapas) arrumarBairros(cy, mapas);
    else espalhar(nos, cy.edges(LIGACOES));
    fora.addClass('tv-fora');
}

/**
 * O grupo que não se arruma pelas ligações: em linhas, pelo nome, cada um com o lugar inteiro dele. Os nomes de um mesmo lugar
 * começam igual, e ficam juntos. O `chefe`, que é quem lê todos eles, vai em cima, no meio.
 */
function enfileirar(nos, chefe) {
    const fila = nos.filter((h) => h.id() !== chefe)
        .sort((x, y) => String(x.data('rotulo')).localeCompare(String(y.data('rotulo')), 'pt', { numeric: true }) || (x.id() < y.id() ? -1 : 1));
    const largura = 1.6 * Math.sqrt(fila.reduce((soma, h) => soma + (h.data('l') + 24) * (h.data('a') + 14), 0));
    const linhas = [[]];
    let x = 0, y = 0, fim = 0;
    fila.forEach((h) => {
        if (x > 0 && x + h.data('l') > largura) {
            linhas.push([]);
            x = 0;
        }
        linhas[linhas.length - 1].push([h, x + h.data('l') / 2]);
        x += h.data('l') + 24;
        fim = Math.max(fim, x - 24);
    });
    linhas.forEach((linha) => {
        const alta = Math.max(0, ...linha.map(([h]) => h.data('a')));
        linha.forEach(([h, meio]) => h.position({ x: meio, y: y + alta / 2 }));
        y += alta + 14;
    });
    const dono = nos.filter((h) => h.id() === chefe);
    if (dono.length) dono.position({ x: fim / 2, y: -dono.data('a') / 2 - 40 });
}

function arrumarBairros(cy, mapas) {
    const grupos = bairros(cy, mapas);
    // Sem a gerência: ela faria de cada proxy um leque enorme (3 s para 179 nós) e puxaria todos os bairros para perto dele.
    const vizinhos = cy.edges(LIGACOES + '[camada != "internet"]');
    grupos.forEach((g) => (g.fila ? enfileirar(g.nos, g.chefe) : espalhar(g.nos, g.nos.edgesWith(g.nos).intersection(vizinhos))));
    demarcar(cy, mapas, grupos, true);
    const onde = new Map();
    grupos.forEach((g, i) => g.nos.forEach((n) => onde.set(n.id(), 'bairro|' + i)));
    const cruzam = new Set(vizinhos.map((e) => [onde.get(e.data('a')), onde.get(e.data('b'))].sort().join('>')));
    const ruas = cy.add([...cruzam].map((par) => par.split('>')).filter(([a, b]) => a !== b)
        .map(([source, target]) => ({ data: { id: source + '>' + target, source, target, rotulo: '', corte_a: '', corte_b: '' } })));
    const antes = grupos.map((g, i) => ({ ...cy.getElementById('bairro|' + i).position() }));
    espalhar(cy.nodes(BAIRROS), ruas, 0.97);   // medido em 218 bairros: um terço das voltas, e as ligações saem até mais curtas
    ruas.remove();
    grupos.forEach((g, i) => {
        const p = cy.getElementById('bairro|' + i).position();
        g.nos.shift({ x: p.x - antes[i].x, y: p.y - antes[i].y });
    });
    demarcar(cy, mapas, grupos);   // as caixas de quem não tem nome só serviam para arrumar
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
    // Sem vizinho no mapa: arrumados entre si, abaixo de tudo. Em fila, as ligações deles pareceriam uma corrente.
    const resto = cy.nodes(HOSTS).filter((n) => falta.has(n.id()));
    if (!resto.length) return;
    const acima = area(cy.nodes(HOSTS).difference(resto));
    espalhar(resto, resto.edgesWith(resto));
    const r = area(resto);
    resto.shift({ x: acima.x1 - r.x1, y: acima.y1 + acima.a + 60 - r.y1 });
}

/**
 * Os ids de quem trocou de bairro desde o último desenho; anota o de agora. O grupo de quem não tem mapa leva o id do menor nó dele, e
 * muda de id quando esse nó entra ou sai. Se o id antigo sumiu da lista, o grupo que ficou com mais nós dele é o mesmo, e ninguém se
 * move. E quem só passou de um grupo sem nome para outro também fica: esses grupos são do leiaute, não têm moldura que o segure.
 */
function mudaram(grupos) {
    const vieram = grupos.map((g) => {   // id antigo → quantos nós deste bairro estavam nele
        const conta = new Map();
        g.nos.forEach((n) => { const era = n.scratch('_tv_mapa'); if (era !== undefined) conta.set(era, (conta.get(era) || 0) + 1); });
        return conta;
    });
    const existem = new Set(grupos.map((g) => g.id)), quantos = (i, era) => vieram[i].get(era) || 0;
    const herdeiro = (era) => vieram.reduce((melhor, _, i) => (quantos(i, era) > quantos(melhor, era) ? i : melhor), 0);
    const saiu = [], solto = (id) => id === '' || String(id).startsWith('ilha:');
    grupos.forEach((g, i) => {
        const [mesmo] = [...vieram[i].keys()].filter((era) => era === g.id || (!existem.has(era) && herdeiro(era) === i))
            .sort((x, y) => quantos(i, y) - quantos(i, x));
        g.nos.forEach((n) => {
            const era = n.scratch('_tv_mapa');
            if (era !== undefined && era !== mesmo && !(solto(era) && !g.nome)) saiu.push(n.id());
            n.scratch('_tv_mapa', g.id);
        });
    });
    return saiu;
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
            let p = salvas && salvas[def.data.id];
            if (p && mapas && p.length < 3) p = null;   // guardada antes de o bairro ir junto: não serve ao mapa total
            const e = cy.add(p && !def.data.source ? { data: def.data, position: { x: p[0], y: p[1] } } : def);
            e.scratch('_tv', assinatura(def.data));
            if (p && p.length > 2) e.scratch('_tv_mapa', p[2]);
            if (e.isNode() && !p) soltos.push(e);
        });
    });
    const grupos = mapas && bairros(cy, mapas);
    const ids = new Set(soltos.map((n) => n.id()).concat(grupos ? mudaram(grupos) : []));
    const todos = cy.nodes(HOSTS), novos = todos.filter((n) => ids.has(n.id()));
    // No mapa total, se a maioria é nova, o que havia não segura mais o desenho: do zero sai melhor.
    if (novos.length && novos.length >= (grupos ? todos.length / 2 : todos.length)) arrumar(cy, mapas);
    else if (novos.length && grupos) acomodar(cy, novos, grupos);
    else if (novos.length) encostar(cy, soltos);
    if (grupos) demarcar(cy, mapas, grupos);
    return novos.length;
}

/**
 * Só as ligações da camada (RF-12): `fisica`, `virtual`, `udp`, `tcp` ou `todas`. Ninguém muda de lugar. O ponto, o proxy e o servidor só estão no
 * mapa pelas ligações deles: sem nenhuma à vista, saem também.
 */
export function mostrar(cy, camada) {
    cy.batch(() => {
        cy.edges(LIGACOES).forEach((e) => {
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

/** Posições dos hosts, para guardar por mapa; no mapa total, com o bairro de cada um. */
export function posicoes(cy) {
    const saida = {};
    cy.nodes(HOSTS).forEach((h) => {
        const mapa = h.scratch('_tv_mapa');
        saida[h.id()] = [Math.round(h.position('x')), Math.round(h.position('y'))].concat(mapa === undefined ? [] : mapa);
    });
    return saida;
}
