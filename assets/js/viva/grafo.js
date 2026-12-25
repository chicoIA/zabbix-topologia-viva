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

import { acertar } from './arranjo.js';
import { causas } from './incidentes.js';
import { abreviar, curtos } from './portas.js';

export const ZOOM_PORTAS = 1.2;
export const ZOOM_VLANS = 2.4;

// Medidas em pixels do modelo. As de porta e VLAN valem também no estilo.js.
export const L_PORTA = 120, A_PORTA = 16, L_VLAN = 24, A_VLAN = 8;
export const BORDA = 8, BORDA_PORTA = 4;
const FOLGA = 4, A_ROTULO = 14, POR_COLUNA = 8, POR_LINHA = 4;
const VAO = 70;   // entre ilhas, no leiaute
const RUA = 8;   // metade do que sobra entre dois hosts, ou dois bairros: por ali passa a linha que contorna
const MARGEM = 24;   // entre o que foi trazido e a borda da tela

// Largura de um rótulo de host, em pixels do modelo, contada por letra e com sobra: medido nos 1.493 nomes da rede real, todos cabem.
// O leiaute usa esta conta, igual em toda máquina. A ficha, na página, usa a medida de verdade, para abraçar o nome (RF-17).
const letras = (texto) => [...texto].reduce((soma, c) => soma + (/\p{Lu}/u.test(c) ? 8 : (/[\p{L}\d_]/u.test(c) ? 6.3 : 4.4)), 0);
let largura = letras;
export function medirCom(funcao = letras) {
    largura = funcao;
}

const SEVERIDADE = ['', 'informação', 'atenção', 'média', 'alta', 'desastre'];
const ESTADO_MAIOR = '! problema: informação';
const par = (v) => 2 * Math.ceil(v / 2);   // metade inteira: os hosts de uma coluna se alinham exatamente, e as linhas deles também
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
        const linhas = rotuloNo(n, visual), fixas = rotuloNo(n, 'vivo');
        const c = caixa(n.portas);
        // A elipse do segmento e o hexágono de quem mede perdem os cantos: pedem mais folga em volta do nome (estilo.js).
        const folga = n.tipo === 'host' ? 0 : 30;
        // O lugar reservado no leiaute: a caixa cheia, com as portas, e por cima dela o nome, que ao abrir sai de dentro da ficha. É o
        // que garante que abrir um host não cobre o vizinho, e que nenhuma linha passa por cima do nome. A linha do estado cabe sempre,
        // com o texto mais comprido: o host que adoece não muda de tamanho, nem de lugar (RF-06).
        const alto = 13 * (fixas.length + 1), titulo = n.portas.length ? 3 + alto : 0;
        const l = par(Math.max(c.l, 18 + folga + Math.max(...[ESTADO_MAIOR, ...fixas].map(letras))));
        return { data: {
            id: n.id, nivel: 'no', tipo: n.tipo, visual, rotulo: linhas.join('\n'),
            l, a: par(Math.max(c.a + titulo, 10 + (folga && 12) + alto)), titulo,
            // O que se desenha com o host fechado: uma ficha do tamanho do nome, nunca maior que o lugar dela (RF-17).
            // O olho riscado de quem o Zabbix não vê fica à esquerda do nome, e a ficha ganha o lugar dele (estilo.js).
            lc: Math.min(l, Math.max(56, 18 + folga + Math.ceil(Math.max(...linhas.map(largura)))) + (visual === 'cego' ? 22 : 0)),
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
        const b = { ...blocos[i], y: blocos[i].y + d.titulo / 2 };   // a caixa desce meia altura do nome, que fica em cima dela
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

/** O lugar do host. Aberto, o centro que o Cytoscape calcula não é o dele: sai de um filho, que guarda a distância até lá. */
function lugar(h) {
    if (!h.isParent()) return h.position();
    const f = h.descendants(':childless')[0], rel = f.scratch('_tv_rel');
    return { x: f.position('x') - rel.x, y: f.position('y') - rel.y };
}

/** O centro de quem a ligação encosta: o host, que aberto desce meia altura do nome, ou a porta dele, com VLANs dentro ou não. */
function centro(n) {
    const rel = n.scratch('_tv_rel'), { x, y } = lugar(rel ? n.parent() : n);
    return rel ? { x: x + rel.x, y: y + rel.y } : { x, y: y + (n.isParent() ? n.data('titulo') / 2 : 0) };
}

/** Põe os nós em pixels inteiros, como o navegador os guarda (`posicoes`): a página recarregada desenha os mesmos caminhos. */
function acertarPixels(nos) {
    nos.forEach((h) => {
        const p = lugar(h), x = Math.round(p.x) - p.x, y = Math.round(p.y) - p.y;
        if (x || y) h.shift({ x, y });
    });
}

/** Fecha um host: as ligações voltam das portas para ele e os filhos saem. */
function recolher(h) {
    const dentro = h.descendants();
    if (!dentro.length) return;
    const p = lugar(h);
    dentro.connectedEdges().forEach((e) => {
        const onde = {};
        if (dentro.contains(e.source())) onde.source = e.data('a');
        if (dentro.contains(e.target())) onde.target = e.data('b');
        e.move(onde);
    });
    dentro.remove();
    h.position(p);
}

/** Fecha um host para ele mudar de lugar. O `detalhar` seguinte o abre, se for o caso. */
function fechar(h) {
    recolher(h);
    h.scratch('_tv_nivel', 1);
}

/**
 * Deixa os nós como o `cose` precisa: ele lê o tamanho no estilo, e as portas abertas, a borda que cresce de longe e o host calado,
 * que vira ponto, mudariam o desenho com o zoom. O `detalhar` seguinte repõe tudo.
 */
function aoNatural(nos) {
    nos.forEach(fechar);
    nos.data({ longe: null, calado: null });   // nulo, e não removeData, que não refaz o estilo
    nos.forEach((h) => { h.outerWidth(); });   // o estilo só é refeito quando alguém o lê
}

/** Onde a ligação encosta: na porta, se ela estiver aberta; senão, no host. */
function ponta(cy, id, porta) {
    const h = cy.getElementById(id);
    if (!porta || !h.isParent()) return id;
    const p = h.data('portas').find((x) => x.nome === porta || x.vlans.some((v) => v.interface === porta));
    return p ? id + '|p|' + p.nome : id;
}

/** Em quem a ligação encosta agora, e onde: quando muda, o caminho dela é outro. */
const pontas = (e) => [e.source(), e.target()].map((n) => [n.id(), ...Object.values(centro(n)).map(Math.round)].join()).join('>');

/**
 * Quanto a ficha do host cresce quando o zoom afasta, para o nome ser lido. Abaixo do zoom 0,2 ele não se lê mais: a ficha volta ao
 * tamanho dela, e o desenho aparece inteiro, sem ficha por cima de ficha, de moldura ou de nome de bairro.
 */
export const crescer = (longe) => (longe > 3.5 ? 1 : Math.min(2.8, longe || 1));

/**
 * RF-17: de longe o nome cresce para ser lido (`crescer`), e nem todos cabem. Fala quem importa mais: quem a busca achou,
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
        const cobre = postos.some((q) => Math.abs(q.x - x) < q.l + l + 4 * fator && Math.abs(q.y - y) < q.a + a + 2 * fator);   // com um respiro entre as fichas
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
    const t = tela || cy.extent(), postos = cy.collection();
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
                filhos(d, quer).forEach((f) => postos.merge(cy.add({
                    data: f.data, position: { x: p.x + f.rel.x, y: p.y + f.rel.y },
                    scratch: { _tv_rel: f.rel }, grabbable: false, pannable: true,
                    classes: suave && (f.data.nivel === 'vlan' ? tinha < 3 : tinha < 2) ? 'tv-nasce' : '',
                })));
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
        nomear(cy, crescer(longe));
    });
    // Quem sai e entra com o mesmo id na mesma leva fica sem estilo: o Cytoscape acha que ele já está na lista. A porta sairia encolhida.
    postos.updateStyle();
    // A ligação que passou a sair da porta, ou voltou para o host, tem outro caminho; e a da porta que desceu porque entrou outra.
    const outras = cy.edges(LIGACOES).filter((e) => e.scratch('_tv_pontas') && e.scratch('_tv_pontas') !== pontas(e));
    if (outras.length) contornar(cy, outras);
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
        if (n.length > 2 && n[0].data('nivel') === 'no') acertarNos(n, c.edges());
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

// Quanto a busca de lugares ainda pode conferir neste desenho (arranjo.js): `aplicar` e `arrumar` o enchem de novo.
const saldo = { conta: 0 }, CONTA_DOS_LUGARES = 6e7;

/** Os nós e as ligações em números, para a busca: { nos, linhas, donos }, em ordem de id, com cada par de pontas uma vez. */
function numeros(nos, ligacoes) {
    const donos = nos.toArray().sort((x, y) => (x.id() < y.id() ? -1 : 1)), i = new Map(donos.map((h, k) => [h.id(), k])), pares = new Map();
    ligacoes.forEach((e) => {
        const par = [i.get(e.data('a')), i.get(e.data('b'))].sort((x, y) => x - y);
        if (par[0] !== undefined && par[1] !== undefined && par[0] !== par[1]) pares.set(par.join(' '), par);
    });
    return { donos, nos: donos.map(caixaDe), linhas: [...pares.values()].sort((p, q) => p[0] - q[0] || p[1] - q[1]) };
}

/** Uma peça da busca: a caixa em volta dos nós `ids`, com a rua, e eles. */
function peca(nos, ids) {
    const lado = (eixo, tam, s) => ids.map((i) => nos[i][eixo] + s * nos[i][tam] / 2);
    const x1 = Math.min(...lado('x', 'l', -1)), x2 = Math.max(...lado('x', 'l', 1)), y1 = Math.min(...lado('y', 'a', -1)), y2 = Math.max(...lado('y', 'a', 1));
    return { x: (x1 + x2) / 2, y: (y1 + y2) / 2, l: x2 - x1 + 2 * RUA, a: y2 - y1 + 2 * RUA, nos: ids };
}

/** As duas rodadas de um conjunto de nós: cada um com as folhas dele, e depois cada um sozinho. Com `limite`, ninguém sai dele. */
function rodadasDe(nos, linhas, ids, limite) {
    const grau = nos.map(() => 0), pai = nos.map((_, i) => i), meus = new Set(ids);
    linhas.flat().forEach((i) => { grau[i]++; });
    linhas.filter((par) => par.every((i) => meus.has(i))).forEach(([p, q]) => { if (grau[p] === 1) pai[p] = q; else if (grau[q] === 1) pai[q] = p; });
    const juntos = new Map();
    ids.forEach((i) => juntos.set(pai[i], (juntos.get(pai[i]) || []).concat(i)));
    const fazer = (grupos) => () => grupos.map((g) => ({ ...peca(nos, g), limite }));
    return [fazer([...juntos.values()]), fazer(ids.map((i) => [i]))];
}

/** Procura lugar melhor para cada nó de um conjunto ligado, quatro vezes: com mais, quase nada muda (medido na rede real). */
function acertarNos(eles, ligacoes) {
    const { donos, nos, linhas } = numeros(eles, ligacoes), duas = rodadasDe(nos, linhas, nos.map((_, i) => i));
    acertar(nos, linhas, [...duas, ...duas, ...duas, ...duas], saldo);
    donos.forEach((h, i) => h.position({ x: nos[i].x, y: nos[i].y }));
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
    const caixas = nos.map((h) => ({ h, x: h.position('y'), y: h.position('x'), l: h.data('l') + 2 * RUA, a: h.data('a') + 2 * RUA }));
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
    const lados = nos.map((h) => ({ ...lugar(h), l: h.data('l') / 2, a: h.data('a') / 2 }));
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
 * reparte em galhos, das pontas para o nó de mais ligações: um galho é um ramo inteiro, ou os filhos que não couberam no galho do
 * pai. `ids` e as listas de `viz` vêm em ordem: mesma rede, mesmos grupos.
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
        // peso: o ramo de cada nó. cabeca: nó → quem puxa o galho dele, quando não é o do pai. sobra: pai → [cabeça, peso] do galho
        // em que vão os filhos que não couberam nele.
        const peso = new Map(ordem.map((v) => [v, 1])), cabeca = new Map([[centro, centro]]), sobra = new Map();
        for (let i = ordem.length - 1; i > 0; i--) {   // os filhos vêm depois do pai: de trás para a frente, o ramo já está somado
            const v = ordem[i], p = pai.get(v), ramo = peso.get(v);
            if (ramo >= GALHO) cabeca.set(v, v);
            else if (peso.get(p) + ramo <= TETO) peso.set(p, peso.get(p) + ramo);
            else {
                // O pai encheu. Os filhos que sobram vão juntos, até TETO, e não um galho por folha: um nó com 1.499 folhas dava
                // 1.400 grupos de um nó só, e 20 s de tela parada.
                const [chefe, quanto] = sobra.get(p) || [v, 0], cabe = quanto + ramo <= TETO;
                cabeca.set(v, cabe ? chefe : v);
                sobra.set(p, cabe ? [chefe, quanto + ramo] : [v, ramo]);
            }
        }
        const galhos = new Map();
        ordem.forEach((v) => {
            if (!cabeca.has(v)) cabeca.set(v, cabeca.get(pai.get(v)));
            if (!galhos.has(cabeca.get(v))) galhos.set(cabeca.get(v), []);
            galhos.get(cabeca.get(v)).push(v);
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
    // A gerência (a ligação de internet com o proxy ou o servidor) não faz ilha: ela juntaria a rede inteira em volta de cada proxy.
    // A de internet entre dois hosts, uma VPN, é adjacência como o cabo. E quem só tem a gerência fica com quem o lê: o leque de
    // linhas do proxy fica curto, dentro do grupo dele, em vez de cruzar o mapa.
    const cabos = ligas.filter((l) => l.camada !== 'internet' || (host.has(l.a) && host.has(l.b))), comCabo = new Set(cabos.flatMap((l) => [l.a, l.b]));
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
    // Sem mapa nenhum o bloco não tem nome nem moldura, e é um grupo sem mapa como os outros, com id de ilha: quando nasce o primeiro
    // mapa, os membros dele trocam de grupo e vão juntos para a moldura nova, em lugar livre, em vez de ela nascer onde estiverem.
    partes.push({ id: mapas.length ? '' : 'ilha:', nome: mapas.length ? SEM_NADA : '', nos: [...viz.keys()].filter((id) => !comCabo.has(id)).map((id) => soltos.get(id)), fila: true });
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
 * em volta de quem não tem mapa não diz nada. E diz às linhas do organograma por que lado do host elas saem (`barra`, para o
 * `contornar`): o de fora, para longe da vertical de quem os lê. Devolve se algum fundo ou lado mudou.
 */
export function demarcar(cy, mapas, grupos = bairros(cy, mapas)) {
    const chefe = new Map(), x = (id) => lugar(cy.getElementById(id)).x;
    const fundos = () => cy.nodes(BAIRROS).map((m) => [m.data('rotulo'), m.data('l'), m.data('a'), m.position('x'), m.position('y')]).join(), eram = fundos();
    let virou = false;
    grupos.filter((g) => g.chefe && g.nos.length > UMA_LINHA + 1).forEach((g) => g.nos.forEach((n) => { chefe.set(n.id(), g.chefe); }));
    cy.batch(() => {
        cy.edges(LIGACOES).forEach((e) => {
            const { a, b, barra = null } = e.data(), lado = b === chefe.get(a) ? (x(a) < x(b) ? 'leftward' : 'rightward') : null;
            if (lado === barra) return;
            e.data('barra', lado);
            virou = true;
        });
        cy.nodes(BAIRROS).remove();
        grupos.forEach((g, i) => {
            if (!g.nome) return;
            const { x, y, l, a } = fundo(g.nos, g.nome);
            cy.add({ data: { id: 'bairro|' + i, nivel: 'bairro', rotulo: g.nome, l, a }, position: { x, y }, grabbable: false, pannable: true });
        });
    });
    return virou || fundos() !== eram;
}

// O organograma de quem só tem a gerência: do lado do host até a linha que sobe, e até quantos cabem em uma linha só.
const DEGRAU = 14;
const UMA_LINHA = 6;

const caixaDe = (h) => ({ ...lugar(h), l: h.data('l'), a: h.data('a') });
const dentro = (v, c) => Math.abs(v.x - c.x) < c.l / 2 && Math.abs(v.y - c.y) < c.a / 2;
const tocam = (p, q, folga = 0) => Math.abs(p.x - q.x) < (p.l + q.l) / 2 + folga && Math.abs(p.y - q.y) < (p.a + q.a) / 2 + folga;
// As ligações que arrumam o desenho: todas, menos a gerência, que juntaria a rede em volta de cada proxy (ver `bairros`).
const arruma = (cy) => (e) => e.data('camada') !== 'internet' || [e.data('a'), e.data('b')].every((id) => cy.getElementById(id).data('tipo') === 'host');

/** O lugar livre mais perto de (x, y) para uma caixa de `l` por `a`: em anéis, até não tocar em nenhum obstáculo. */
function lugarLivre(x, y, l, a, obstaculos) {
    const px = l / 2 + 40, py = a / 2 + 25, longe = ([dx, dy]) => (dx * px) ** 2 + (dy * py) ** 2;
    for (let anel = 0; anel < 80; anel++) {
        const lados = anel ? Array.from({ length: 2 * anel + 1 }, (_, k) => k - anel).flatMap((i) => [[i, -anel], [i, anel], [-anel, i], [anel, i]]) : [[0, 0]];
        lados.sort((p, q) => longe(p) - longe(q) || p[0] - q[0] || p[1] - q[1]);
        for (const [dx, dy] of lados) {
            const c = { x: x + dx * px, y: y + dy * py, l, a };
            if (!obstaculos.some((o) => tocam(c, o, 2 * RUA))) return c;
        }
    }
    return { x, y: y + 80 * py, l, a };   // não achou: longe, abaixo. O "Reorganizar" refaz
}

// ── Por onde a linha passa (011) ────────────────────────────────────────────
const DESVIO = 6, DOBRA = 30;   // a folga entre a linha e quem ela contorna, e quanto cada dobra pesa na escolha do caminho, em pixels
const PRESSA = 1.1;   // a busca puxa para o fim um pouco mais do que falta: gasta um décimo, e os caminhos crescem 0,3% (rede real)
const ETAPA = 400;    // de quanto em quanto a linha comprida para, quando de uma vez só sai cara
const LADO = 400;     // o de uma quadra: cada trecho só é conferido contra as caixas das quadras por onde passa
// O teto da conta, para a tela não parar: o de uma linha, de uma vez e por etapas, e o do desenho inteiro. O da linha não depende das
// outras: a que é refeita sozinha, quando um host mostra as portas, acha o mesmo caminho. O do desenho é só para rede sem saída.
const DE_UMA_VEZ = 5e5, POR_ETAPAS = 2e7, DO_DESENHO = 1e9;

/** A linha p→q entra na caixa `c`, aumentada de `folga`? */
function corta(p, q, c, folga) {
    const dx = (q.x - p.x) / 2, dy = (q.y - p.y) / 2, mx = p.x + dx - c.x, my = p.y + dy - c.y, l = c.l / 2 + folga, a = c.a / 2 + folga;
    return Math.abs(mx) < l + Math.abs(dx) && Math.abs(my) < a + Math.abs(dy) && Math.abs(dx * my - dy * mx) < l * Math.abs(dy) + a * Math.abs(dx);
}

/** Devolve quem acha as caixas que podem estar no caminho de um trecho p→q, ou a `folga` dele: as das quadras por onde ele passa. */
export function porQuadras(caixas) {
    const quadras = new Map(), de = (v) => Math.floor(v / LADO);
    const cada = (x1, y1, x2, y2, f) => { for (let i = de(x1); i <= de(x2); i++) for (let j = de(y1); j <= de(y2); j++) f(i * 65536 + j); };
    caixas.forEach((c) => cada(c.x - c.l / 2 - DESVIO, c.y - c.a / 2 - DESVIO, c.x + c.l / 2 + DESVIO, c.y + c.a / 2 + DESVIO, (k) => {
        if (!quadras.has(k)) quadras.set(k, []);
        quadras.get(k).push(c);
    }));
    return (p, q, folga = 0) => {
        const n = Math.ceil(Math.hypot(q.x - p.x, q.y - p.y) / LADO) || 1, dx = (q.x - p.x) / n, dy = (q.y - p.y) / n, achadas = new Set();
        for (let k = 0; k < n; k++) {
            const x = p.x + dx * k, y = p.y + dy * k;
            cada(Math.min(x, x + dx) - folga, Math.min(y, y + dy) - folga, Math.max(x, x + dx) + folga, Math.max(y, y + dy) + folga,
                (qual) => (quadras.get(qual) || []).forEach((c) => achadas.add(c)));
        }
        return [...achadas];
    };
}

/** Os cantos por onde uma linha contorna a caixa. */
const cantos = (c) => [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([i, j]) => ({ x: c.x + i * (c.l / 2 + DESVIO), y: c.y + j * (c.a / 2 + DESVIO), l: 0, a: 0 }));

/**
 * Um caminho curto de p a q, com poucas dobras, pelos cantos das `caixas` e sem entrar em nenhuma. Null se não há, ou se a conta
 * passa do `gasto.linha`: o número de vezes que um trecho é conferido contra uma caixa, e não o relógio, para o desenho ser um só.
 */
function peloCanto(p, q, caixas, gasto) {
    const inicio = { ...p, custo: 0 }, fim = { ...q };
    gasto.linha -= 4 * caixas.length ** 2;
    const abertos = new Set([inicio, fim, ...caixas.flatMap(cantos).filter((v) => !caixas.some((c) => tocam(v, c, DESVIO - 1)))]), falta = (v) => Math.hypot(v.x - q.x, v.y - q.y);
    const livre = (v, w) => {
        gasto.linha -= caixas.length;
        return !caixas.some((c) => corta(v, w, c, DESVIO - 1));
    };
    for (; gasto.linha > 0;) {
        let v = null;
        abertos.forEach((w) => { if (w.custo !== undefined && (!v || w.custo + PRESSA * falta(w) < v.custo + PRESSA * falta(v))) v = w; });
        if (!v) return null;
        if (v === fim) break;
        abertos.delete(v);
        gasto.linha -= abertos.size;
        abertos.forEach((w) => {
            const custo = v.custo + Math.hypot(v.x - w.x, v.y - w.y) + DOBRA;
            if ((w.custo === undefined || custo < w.custo) && livre(v, w)) Object.assign(w, { custo, de: v });
        });
    }
    if (!fim.de) return null;
    const rota = [];
    for (let v = fim.de; v !== inicio; v = v.de) rota.unshift(v);
    return rota;
}

/** Os pontos por onde a linha p→q passa sem entrar em caixa nenhuma, ou null. Só entram na conta as caixas que o caminho encontra. */
function desviar(p, q, perto, gasto) {
    const nCaminho = new Set();
    for (let rota = [];;) {
        const antes = nCaminho.size, pontos = [p, ...rota, q];
        pontos.slice(1).forEach((w, i) => perto(pontos[i], w).forEach((c) => { if (corta(pontos[i], w, c, DESVIO - 1)) nCaminho.add(c); }));
        if (nCaminho.size === antes) return rota;
        rota = peloCanto(p, q, [...nCaminho], gasto);
        if (!rota) return null;   // cercado, ou longe demais no meio de gente demais
    }
}

/**
 * O mesmo, por etapas: de uma vez só, a linha comprida no meio de muita gente sai cara. Cada etapa vai até uma marca da reta; a que
 * cai em cima de um host vai para o canto livre dele mais perto, e a que cai em um bairro não conta. No fim, sai cada dobra em que a
 * anterior e a seguinte se veem.
 */
export function porEtapas(p, q, perto, gasto) {
    const n = Math.ceil(Math.hypot(q.x - p.x, q.y - p.y) / ETAPA), pontos = [p], emCima = (v) => perto(v, v, DESVIO).filter((c) => tocam(v, c, DESVIO - 1));
    const marcas = Array.from({ length: Math.max(0, n - 1) }, (_, k) => {
        const m = { x: p.x + (q.x - p.x) * (k + 1) / n, y: p.y + (q.y - p.y) * (k + 1) / n, l: 0, a: 0 }, longe = (v) => Math.hypot(v.x - m.x, v.y - m.y);
        const donos = emCima(m);
        if (!donos.length || donos.some((c) => c.bairro)) return donos.length ? null : m;
        return cantos(donos[0]).filter((v) => !emCima(v).length).sort((v, w) => longe(v) - longe(w))[0];
    }).filter(Boolean);
    for (const m of [...marcas, q]) {
        const rota = desviar(pontos[pontos.length - 1], m, perto, gasto);
        if (rota) pontos.push(...rota, m);
        else if (m === q) return null;
    }
    for (let i = 1; i < pontos.length - 1;) {
        const [antes, depois] = [pontos[i - 1], pontos[i + 1]];
        if (perto(antes, depois).some((c) => corta(antes, depois, c, DESVIO - 1))) i++;
        else {
            pontos.splice(i, 1);
            i = Math.max(1, i - 1);
        }
    }
    return pontos.slice(1, -1);
}

/**
 * O rótulo vai no meio da linha, contado em trechos, e com um número ímpar de dobras cairia em uma delas, encostado na ficha que a
 * linha contorna. Pontos a mais, em cima da própria linha e perto de uma ponta, levam esse meio para o trecho mais comprido. Fora
 * das caixas `A` e `B`, as das pontas, se a linha começa no meio delas: ali o ícone de corte e o rótulo ficariam escondidos.
 */
function centrar(pontos, A, B) {
    const ultimo = pontos.length - 2, mede = (i) => Math.hypot(pontos[i + 1].x - pontos[i].x, pontos[i + 1].y - pontos[i].y);
    const longo = pontos.slice(1).reduce((m, _, i) => (mede(i) > mede(m) ? i : m), 0), falta = 2 * longo - ultimo, noFim = falta > 0;
    // No último décimo do trecho da ponta que fica fora da caixa dela.
    const [de, ate] = noFim ? pontos.slice(-2) : [pontos[1], pontos[0]], caixa = noFim ? B : A, vai = (t) => ({ x: de.x + (ate.x - de.x) * t, y: de.y + (ate.y - de.y) * t });
    let fora = 1;
    while (caixa && fora > 0.1 && tocam({ ...vai(fora), l: 0, a: 0 }, caixa, 2)) fora -= 0.02;
    const mais = Array.from({ length: Math.abs(falta) }, (_, k) => vai(fora * (0.9 + (k + 1) / (10 * (Math.abs(falta) + 1)))));
    return noFim ? [...pontos.slice(0, -1), ...mais, pontos[pontos.length - 1]] : [pontos[0], ...mais.reverse(), ...pontos.slice(1)];
}

/** O caminho `pontos` a partir da borda da caixa `c`, no meio da qual ele começa. */
function daCaixa(pontos, c) {
    const [v, w] = pontos, dx = w.x - v.x, dy = w.y - v.y, t = Math.min(1, c.l / 2 / Math.abs(dx || 1e-9), c.a / 2 / Math.abs(dy || 1e-9));
    return [{ x: v.x + dx * t, y: v.y + dy * t }, ...pontos.slice(1)];
}

const TRACO = ['segment-weights', 'segment-distances', 'source-endpoint', 'target-endpoint'];

/**
 * Entrega a linha com dobras ao Cytoscape: cada ponto como quanto da reta entre as pontas, e a que distância dela, e por onde ela sai de
 * cada ponta. Da fechada, do meio, que a ficha cobre: se parasse na borda, a dobra que cai dentro da ficha, que cresce de longe, faria o
 * Cytoscape não desenhar a linha. Da aberta, da borda, e a conta é nossa pelo mesmo motivo.
 * Vai direto na linha, e não pela folha de estilo: ele guarda cada texto do estilo por um número de 32 bits, sem conferir o texto, e
 * entre milhares às vezes dois caem no mesmo. A linha sairia com o nome de um host no lugar das dobras, ou daria erro. Conferido
 * aqui, não é lido de novo; se coincidiu, um décimo de pixel a mais dá outro texto, e dez tentativas sobram.
 */
function tracar(l, pontos) {
    const cy = l.cy(), pontas = [l.source(), l.target()], [p, q] = pontas.map(centro), dx = q.x - p.x, dy = q.y - p.y, c = Math.hypot(dx, dy) || 1;
    const emPixels = ({ x, y }, de, mais) => `${(x - de.x + mais).toFixed(1)}px ${(y - de.y + mais).toFixed(1)}px`;
    for (let mais = 0; cy.styleEnabled(); mais += 0.1) {
        const textos = [
            pontos.slice(1, -1).map(({ x, y }) => (((x - p.x) * dx + (y - p.y) * dy) / (c * c) + mais / 1e4).toFixed(6)).join(' '),
            pontos.slice(1, -1).map(({ x, y }) => (((y - p.y) * dx - (x - p.x) * dy) / c + mais).toFixed(2)).join(' '),
            pontas[0].isParent() ? emPixels(pontos[0], p, mais) : 'inside-to-node',
            pontas[1].isParent() ? emPixels(pontos[pontos.length - 1], q, mais) : 'inside-to-node',
        ];
        const certo = TRACO.every((nome, k) => {
            const lido = cy.style().parse(nome, textos[k], true);
            return lido && lido.name === nome && [].concat(lido.value).join() === textos[k].split(' ').map((v) => (/^-?\d/.test(v) ? parseFloat(v) : v)).join();
        });
        if (!certo && mais < 1) continue;
        l.style(Object.fromEntries(TRACO.map((nome, k) => [nome, textos[k]])));
        return;
    }
}

/**
 * Por onde passa cada linha que não vai reta: o dado `rota` dela, [[x, y], …], que o `tracar` entrega ao Cytoscape. A do organograma
 * sai pelo lado do host (`barra`), sobe no vão entre as colunas e corre até quem o lê. A que passaria por cima de alguém contorna: os
 * hosts, com o lugar das portas, os bairros em que nenhuma ponta está, e o nome dos outros. Vale entre as pontas de agora: a porta, se
 * o host está aberto (`detalhar` chama de novo quando a ponta muda). `quais`: só estas ligações, e as outras entre os mesmos dois.
 */
export function contornar(cy, quais = cy.edges(LIGACOES)) {
    const bairro = cy.nodes(BAIRROS).map((m) => ({ ...caixaDe(m), bairro: true, letras: m.data('rotulo').length }));
    // O nome fica no alto, no maior tamanho que ele tem (estilo.js, `nomeDoBairro`): também a linha dali contorna o nome.
    const nomes = bairro.map((m) => ({ x: m.x, y: m.y - m.a / 2 + 0.0575 * m.l, l: Math.min(m.l, 0.053 * m.l * m.letras), a: 0.115 * m.l, nomeDe: m }));
    const nos = new Map(cy.nodes(HOSTS).toArray().sort((x, y) => (x.id() < y.id() ? -1 : 1)).map((h) => [h.id(), caixaDe(h)]));
    // E o do host aberto fica em cima da caixa das portas: a linha que sai dele para cima dá a volta no nome, em vez de o riscar. Medido
    // nos 121 mapas da rede real, com as portas à vista: uma em cada três riscava.
    cy.nodes(HOSTS).filter((h) => h.isParent()).forEach((h) => {
        const dono = nos.get(h.id()), alto = h.data('titulo');
        nomes.push({ x: dono.x, y: dono.y - dono.a / 2 + alto / 2, l: h.data('lc'), a: alto, dono });
    });
    // As colunas de um organograma valem por um bairro: a linha de fora dá a volta nelas, e não passa pelo meio. Menos quando a pessoa
    // levou um host dele para longe: aí o retângulo pegaria o que não é dele.
    const colunas = new Map();
    cy.edges('[?barra]').forEach((e) => { colunas.set(e.data('b'), (colunas.get(e.data('b')) || cy.collection()).union(cy.getElementById(e.data('a')))); });
    colunas.forEach((hosts, chefe) => {
        const r = area(hosts), m = { x: r.x1 + r.l / 2, y: r.y1 + r.a / 2, l: r.l + 2 * DEGRAU, a: r.a, bairro: true, chefe: nos.get(chefe) };   // com os vãos de fora
        if (r.l * r.a < 4 * hosts.reduce((soma, h) => soma + h.data('l') * h.data('a'), 0)) bairro.push(m);
    });
    // O bairro em que está uma das pontas, ou em que ela encosta, fica aberto: contam o nome e os hosts dele. O fechado conta inteiro, e
    // protege quem cabe nele.
    const naBeira = ({ x, y }, m) => tocam({ x, y, l: 0, a: 0 }, m, DESVIO);
    nos.forEach((c) => { c.cabe = bairro.filter((m) => Math.abs(c.x - m.x) + c.l / 2 <= m.l / 2 && Math.abs(c.y - m.y) + c.a / 2 <= m.a / 2); });
    const conta = (c, abertos, pontas) => {
        if (c.bairro) return !abertos.has(c);
        if (c.dono) return pontas.includes(c.dono);
        return c.nomeDe ? abertos.has(c.nomeDe) && !pontas.some((v) => naBeira(v, c)) : c.cabe.every((m) => abertos.has(m));
    };
    const noTrecho = porQuadras([...nos.values(), ...bairro, ...nomes]);
    const gasto = { linha: 0 }, vizinha = arruma(cy);   // a gerência por último: se a conta acabar, é ela que vai direto
    let saldo = DO_DESENHO;
    // Com as irmãs delas: a que passa a sair da porta deixa a outra sozinha, e o caminho das duas muda.
    const par = (e) => [e.data('a'), e.data('b')].sort().join('>'), pares = new Set(quais.map(par)), irmas = new Map();   // o par → os ids delas
    const feixes = new Map();   // as que vão da mesma ponta à mesma ponta
    cy.edges(LIGACOES).filter((e) => pares.has(par(e))).sort((x, y) => (vizinha(y) - vizinha(x)) || (x.id() < y.id() ? -1 : 1)).forEach((e) => {
        const juntas = [e.source().id(), e.target().id()].sort().join('>');
        e.scratch('_tv_pontas', pontas(e));
        irmas.set(par(e), (irmas.get(par(e)) || []).concat(e.id()));
        if (e.data('a') !== e.data('b')) feixes.set(juntas, (feixes.get(juntas) || []).concat(e));
    });
    cy.batch(() => feixes.forEach((linhas) => {
        const [e] = linhas, n = linhas.length, A = nos.get(e.data('a')), B = nos.get(e.data('b')), barra = e.data('barra');
        const p = centro(e.source()), q = centro(e.target()), pontas = [A, B, p, q];   // a porta pode estar em uma moldura em que o host não está
        const abertos = new Set(bairro.filter((m) => pontas.some((v) => naBeira(v, m))));
        const perto = (v, w, folga) => noTrecho(v, w, folga).filter((c) => c !== A && c !== B && conta(c, abertos, pontas));
        const livre = (pontos, folga) => pontos.slice(1).every((w, i) => !perto(pontos[i], w, folga).some((c) => corta(pontos[i], w, c, folga)));
        // Quem está nas colunas de um organograma, mesmo que já tenha achado um vizinho, sai pelo lado, sobe no vão e corre até quem o lê.
        const lado = barra === 'leftward' ? -1 : 1, porFora = (sinal) => [p.y, q.y].map((y) => ({ x: p.x + sinal * (A.l / 2 + DEGRAU), y }));
        const peloVao = (barra || bairro.some((m) => m.chefe === B && dentro(A, m))) && [porFora(lado), porFora(-lado)].find((r) => livre([p, ...r, q], 1));
        // As outras vão direto; se há alguém no caminho, contornam: a curta de uma vez, que dá o caminho melhor; a comprida por etapas, e
        // também a curta que não se resolveu. Sem saída, direto.
        let rota = peloVao || (livre([p, q], DESVIO - 1) ? [] : null);
        [[desviar, Math.hypot(p.x - q.x, p.y - q.y) < 3 * ETAPA ? DE_UMA_VEZ : 0], [porEtapas, POR_ETAPAS]].forEach(([achar, teto]) => {
            if (rota || !teto || saldo <= 0) return;
            gasto.linha = teto;
            rota = achar(p, q, perto, gasto);
            saldo -= teto - gasto.linha;
        });
        // A dobra em cima da ponta não é dobra, e o Cytoscape não desenharia a linha.
        rota = (rota || []).filter((v) => [p, q].every((o) => Math.hypot(v.x - o.x, v.y - o.y) > 1));
        // O que se vê dela: começa na borda de quem está aberto.
        const caixas = [e.source(), e.target()].map((x) => (x.isParent() ? { ...centro(x), l: x.data('l'), a: x.data('a') - (x.data('titulo') || 0) } : null));
        const aVista = (pontos) => {
            const sai = caixas[0] ? daCaixa(pontos, caixas[0]) : pontos;
            return caixas[1] ? daCaixa([...sai].reverse(), caixas[1]).reverse() : sai;
        };
        // As várias ligações das mesmas pontas abrem em leque, na ordem dos ids; se há alguém ali, ou uma das pontas está aberta e a curva
        // ficaria dentro dela, vão uma ao lado da outra, sem sair da folga.
        const emLeque = !rota.length && n > 1 && !caixas.some(Boolean) && livre([p, q], 10 * n);
        if (!rota.length && n > 1 && !emLeque) {
            const [v, w] = aVista([p, q]);
            rota = [0.35, 0.65].map((k) => ({ x: v.x + (w.x - v.x) * k, y: v.y + (w.y - v.y) * k }));
        }
        linhas.forEach((l, i) => {
            const direta = l.source().same(e.source()), passo = i - (n - 1) / 2;
            const leque = emLeque ? String(passo * (l.source().id() < l.target().id() ? 40 : -40)) : null;
            if (leque || l.data('leque')) l.data('leque', leque);   // nulo, e não removeData, que não refaz o estilo
            if (!rota.length) {
                if (l.data('rota')) l.data('rota', null).removeStyle(TRACO.join(' '));
                return;
            }
            // Cada uma no seu lugar entre todas as do par, e não só entre as das mesmas pontas: com as portas à vista, a que sai da porta e a
            // que não sai se juntariam no caminho.
            const todas = irmas.get(par(l)), desloca = (todas.indexOf(l.id()) - (todas.length - 1) / 2) * Math.min(4, 2 * (DESVIO - 1) / todas.length);
            let pontos = aVista([p, ...rota.map(({ x, y }) => ({ x: x + desloca, y: y + desloca })), q]);
            if (pontos.length === 2) pontos.splice(1, 0, { x: (pontos[0].x + pontos[1].x) / 2, y: (pontos[0].y + pontos[1].y) / 2 });
            if (!peloVao) pontos = centrar(pontos, caixas[0] ? null : A, caixas[1] ? null : B);
            if (!direta) pontos.reverse();
            l.data('rota', pontos.slice(1, -1).map(({ x, y }) => [x, y]));
            tracar(l, pontos);
        });
    }));
    if (!cy.styleEnabled()) return;
    // Tira do cache do Cytoscape, que nunca esvazia, os textos que não vão servir de novo: uma tela de parede fica semanas aberta.
    const guarda = cy.style().propCache;
    Object.keys(guarda).filter((k) => guarda[k] && TRACO.includes(guarda[k].name)).forEach((k) => { delete guarda[k]; });
}

/**
 * A pessoa soltou o nó, ou ele cresceu: se está em cima de um dos `nos`, vai para o lugar livre mais perto. Só encostado, fica.
 */
export function soltar(cy, h, nos = cy.nodes(HOSTS)) {
    acertarPixels(h);
    const p = caixaDe(h), outros = nos.difference(h).map(caixaDe);
    if (!outros.some((o) => tocam(p, o))) return;
    const c = lugarLivre(p.x, p.y, p.l, p.a, outros.concat(cy.nodes(BAIRROS).map(caixaDe).filter((m) => !dentro(p, m))));
    h.shift({ x: c.x - p.x, y: c.y - p.y });
}

/**
 * O desenho que mudou, mexendo só em quem mudou (RF-06). No bairro que já existia, quem entrou se arruma logo abaixo dos que já estão,
 * e o bairro que cresceu empurra, inteiros, os que tocar. O bairro novo não empurra ninguém: vai, inteiro, para o lugar livre mais
 * perto de onde a maioria dos hosts dele estava. Quem não tem mapa não anda em grupo, porque o grupo dele não tem moldura e os membros
 * podem estar longe uns dos outros: só ganha lugar quem chegou agora, ou quem uma moldura passou a cobrir, e vai para o lugar livre
 * mais perto de um vizinho. Os outros ficam como a pessoa deixou.
 * `semLugar`: os ids que chegaram sem posição. `trocaram`: os que mudaram de grupo nesta leitura. `cresceram`: os que ficaram maiores,
 * com a porta que caiu e entrou na lista; se passaram a tocar em outro, saem eles, para o lugar livre mais perto.
 */
function acomodar(cy, novos, grupos, semLugar, trocaram, cresceram) {
    aoNatural(novos);
    const ficam = cy.nodes(HOSTS).difference(novos), todos = ficam.length ? area(ficam) : { x1: 0, y1: 0, l: 0, a: 0 };
    const vizinhos = cy.edges(LIGACOES).filter(arruma(cy)), meio = (lista, eixo) => lista.reduce((soma, h) => soma + lugar(h)[eixo], 0) / lista.length;
    const porNo = (p, q) => (p.id() < q.id() ? -1 : 1), abaixo = (r) => ({ x: todos.x1 + r.l / 2, y: todos.y1 + todos.a + 3 * VAO + r.a / 2 });
    const semMapa = grupos.filter((g) => !g.nome).flatMap((g) => g.nos.toArray()).sort(porNo), cresceu = (h) => cresceram.has(h.id());
    const caixas = grupos.filter((g) => g.nome).map((g) => {
        const n = g.nos.intersection(novos), velhos = g.nos.difference(n);
        let nasce = null;
        if (n.length) {
            const tinham = n.filter((h) => !semLugar.has(h.id())), centro = tinham.length ? { x: meio(tinham, 'x'), y: meio(tinham, 'y') } : null;
            arrumarConjunto(cy, n, n.edgesWith(n).intersection(vizinhos));
            const r = area(n), b = velhos.length ? area(velhos) : null;
            if (b) n.shift({ x: b.x1 - r.x1, y: b.y1 + b.a + 2 * RUA - r.y1 });
            else nasce = centro || abaixo(r);
        }
        const maiores = velhos.filter(cresceu);
        maiores.forEach((h) => soltar(cy, h, g.nos));
        const f = fundo(g.nos, g.nome);
        return { ...f, nome: g.nome, nos: g.nos, de: f, l: f.l + 2 * RUA, a: f.a + 2 * RUA, quieto: !n.length && !maiores.length, nasce };
    });
    const so = ({ x, y, l, a }) => ({ x, y, l, a });
    const fixos = caixas.filter((c) => !c.nasce).map(so).concat(semMapa.filter((h) => !semLugar.has(h.id())).map(caixaDe));
    caixas.filter((c) => c.nasce).forEach((c) => {
        Object.assign(c, lugarLivre(c.nasce.x, c.nasce.y, c.l, c.a, fixos));
        fixos.push(so(c));
    });
    afastar(caixas);
    caixas.forEach((c) => c.nos.shift({ x: c.x - c.de.x, y: c.y - c.de.y }));

    // Só sai de baixo de uma moldura quem ela passou a cobrir agora: a que se mexeu nesta leitura, ou qualquer uma, para quem acabou
    // de mudar de grupo. O host que a pessoa arrastou para dentro de um bairro, ou o bairro que ela esticou, ficam como ela deixou.
    const molduras = caixas.map(so), obstaculos = molduras.slice(), chegam = [], cobertos = [], eram = cy.nodes(BAIRROS).map((m) => ({ ...caixaDe(m), nome: m.data('rotulo') }));
    const mexidas = (h) => caixas.filter((c) => !c.quieto && !eram.some((m) => m.nome === c.nome && tocam(caixaDe(h), m))).map(so);
    semMapa.forEach((h) => {
        if (semLugar.has(h.id())) chegam.push(h);
        else if ((trocaram.has(h.id()) || cresceu(h) ? molduras : mexidas(h)).some((m) => tocam(caixaDe(h), m))
            || (cresceu(h) && semMapa.some((o) => o !== h && !semLugar.has(o.id()) && tocam(caixaDe(h), caixaDe(o))))) cobertos.push(h);
        else obstaculos.push(caixaDe(h));
    });
    const colocados = new Set(cy.nodes(HOSTS).map((h) => h.id()));
    chegam.concat(cobertos).forEach((h) => colocados.delete(h.id()));
    // O vizinho que já tem lugar: primeiro pelas ligações que arrumam, depois pela gerência, que é quem lê o host.
    const ancora = (nos) => {
        const lig = nos.connectedEdges(LIGACOES).sort((p, q) => (arruma(cy)(q) - arruma(cy)(p)) || (p.id() < q.id() ? -1 : 1));
        const id = lig.map((e) => [e.data('a'), e.data('b')]).flat().find((v) => colocados.has(v));
        return id ? lugar(cy.getElementById(id)) : null;
    };
    // Quem só tem a gerência vai para o pé da coluna mais curta do organograma de quem o lê, encostado no mesmo lado: a linha dele
    // sobe pelo vão das outras.
    const chefeDe = new Map(grupos.filter((g) => g.chefe).flatMap((g) => g.nos.map((h) => [h.id(), g])));
    const pe = (h) => {
        const g = chefeDe.get(h.id()), colunas = new Map();   // o lado de fora de cada coluna → até onde ela desce
        if (!g || !colocados.has(g.chefe) || g.nos.length <= UMA_LINHA + 1) return null;
        const dono = lugar(cy.getElementById(g.chefe)).x, fora = (c) => (c.x < dono ? -1 : 1);
        g.nos.filter((n) => n.id() !== g.chefe && colocados.has(n.id())).map(caixaDe).forEach((c) => {
            const lado = Math.round(c.x + fora(c) * c.l / 2);
            colunas.set(lado, (colunas.get(lado) || []).concat(c.y + c.a / 2));
        });
        const { l, a } = h.data();
        return [...colunas].filter(([, fins]) => fins.length > 1)   // um host só é quem a pessoa levou para longe, ou quem perdeu o vizinho onde está
            .map(([x, fins]) => ({ x: x + (x < dono ? 1 : -1) * l / 2, y: Math.max(...fins) + 14 + a / 2, l, a })).sort((p, q) => p.y - q.y || p.x - q.x)
            .find((c) => !obstaculos.some((o) => tocam(c, o, DEGRAU - 1)));
    };
    const por = (nos, de) => {
        const r = area(nos), c = (nos.length === 1 && pe(nos[0])) || lugarLivre(de.x, de.y, r.l, r.a, obstaculos);
        nos.shift({ x: c.x - r.x1 - r.l / 2, y: c.y - r.y1 - r.a / 2 });
        obstaculos.push(c);
        nos.forEach((h) => colocados.add(h.id()));
    };
    // Quem uma moldura cobriu sai para o lugar livre mais perto: de quem se liga, se acabou de mudar de grupo; senão, de onde está.
    cobertos.forEach((h) => {
        fechar(h);   // aberto, as ligações dele saem das portas, e ele não acharia o vizinho
        por(h, (trocaram.has(h.id()) && ancora(h)) || lugar(h));
    });
    // O proxy que chega com os hosts que lê traz o organograma pronto.
    grupos.filter((g) => g.chefe).forEach((g) => {
        const vem = g.nos.intersection(cy.collection().union(chegam));
        if (vem.length < 2 || !vem.some((h) => h.id() === g.chefe)) return;
        enfileirar(vem, g.chefe);
        por(vem, abaixo(area(vem)));
    });
    // Os outros vêm em turmas: os ligados entre si se arrumam por dentro, por galhos se forem muitos, e vão juntos.
    const turma = cy.collection().union(chegam.filter((h) => !colocados.has(h.id())));
    turma.union(turma.edgesWith(turma).intersection(vizinhos)).components().map((c) => c.nodes().sort(porNo))
        .sort((p, q) => (p[0].id() < q[0].id() ? -1 : 1)).forEach((nos) => {
            arrumarConjunto(cy, nos, nos.edgesWith(nos).intersection(vizinhos));
            por(nos, ancora(nos) || abaixo(area(nos)));
        });
}

/**
 * Posições do zero: arruma cada grupo por dentro e depois os grupos entre si, pelas ligações que os cruzam. Com `mapas`, é o mapa
 * total; sem, vale só a adjacência, sem moldura nenhuma: um mapa, a vizinhança, todos ou o mapa livre (RF-15). De uma vez só, o
 * `cose` compara todos com todos: medido em 1.493 nós, 90 s com a tela parada.
 */
export function arrumar(cy, mapas = []) {
    saldo.conta = CONTA_DOS_LUGARES;
    const nos = cy.nodes(HOSTS), fora = cy.elements('.tv-fora');
    fora.removeClass('tv-fora');   // o nó escondido pela camada também mudaria o desenho
    aoNatural(nos);
    const grupos = bairros(cy, mapas);
    // Sem a gerência: ela faria de cada proxy um leque enorme (3 s para 179 nós) e puxaria todos os bairros para perto dele.
    const vizinhos = cy.edges(LIGACOES).filter(arruma(cy));
    grupos.forEach((g) => (g.fila ? enfileirar(g.nos, g.chefe) : arrumarConjunto(cy, g.nos, g.nos.edgesWith(g.nos).intersection(vizinhos))));
    entreSi(cy, grupos.map((g) => g.nos), vizinhos, (n, k) => fundo(n, grupos[k].nome));
    acertarPixels(nos);
    demarcar(cy, mapas, grupos);
    fora.addClass('tv-fora');
}

/**
 * O grupo que não se arruma pelas ligações: em colunas, de cima para baixo pelo nome. Os nomes de um mesmo lugar começam igual, e
 * ficam juntos. O `chefe`, que é quem lê todos eles, vai em cima, no vão do meio, e metade das colunas fica de cada lado. Cada host
 * encosta no lado de fora da coluna dele: é por ali que a linha sai, sobe no vão e corre por cima de todos até o chefe
 * (`demarcar`), sem passar por host nenhum. Quando cabem em uma linha só, a linha vai direto.
 */
function enfileirar(nos, chefe) {
    const fila = nos.filter((h) => h.id() !== chefe).toArray()
        .sort((x, y) => String(x.data('rotulo')).localeCompare(String(y.data('rotulo')), 'pt', { numeric: true }) || (x.id() < y.id() ? -1 : 1));
    const soma = (campo, folga) => fila.reduce((t, h) => t + h.data(campo) + folga, 0), alto = soma('a', 14), VAO_COLUNA = 2 * DEGRAU;
    // Um número par de colunas, o que deixa o conjunto deitado como a tela.
    const n = fila.length, quantas = n <= UMA_LINHA ? n : 2 * Math.max(1, Math.round(Math.sqrt(1.6 * n * alto / soma('l', VAO_COLUNA)) / 2));
    const colunas = Array.from({ length: quantas }, () => ({ hosts: [], l: 0, a: 0 }));
    let c = 0, x = 0, meio = 0;
    fila.forEach((h) => {
        if (c < quantas - 1 && colunas[c].a && colunas[c].a + h.data('a') / 2 > alto / quantas) c++;
        colunas[c].hosts.push(h);
        colunas[c].l = Math.max(colunas[c].l, h.data('l'));
        colunas[c].a += h.data('a') + 14;
    });
    colunas.forEach((coluna, i) => {
        let y = 0;
        coluna.hosts.forEach((h) => {
            const l = h.data('l') / 2, a = h.data('a');
            h.position({ x: i < quantas / 2 ? x + l : x + coluna.l - l, y: y + a / 2 });
            y += a + 14;
        });
        x += coluna.l + VAO_COLUNA;
        if (i + 1 === quantas / 2) meio = x - DEGRAU;
    });
    const dono = nos.filter((h) => h.id() === chefe);
    if (dono.length) dono.position({ x: n <= UMA_LINHA ? (x - VAO_COLUNA) / 2 : meio, y: -dono.data('a') / 2 - 40 });
}

/**
 * Arruma grupos de nós entre si, cada grupo como uma caixa, pelas ligações que cruzam de um para outro. Os nós vão com a caixa
 * deles. As caixas só existem aqui dentro: saem antes de a tela ser pintada.
 */
function entreSi(cy, partes, ligacoes, caixa = (nos) => fundo(nos)) {
    const onde = new Map();
    partes.forEach((nos, i) => nos.forEach((n) => onde.set(n.id(), 'caixa|' + i)));
    const caixas = partes.map((nos, i) => {
        const { x, y, l, a } = caixa(nos, i);
        return cy.add({ data: { id: 'caixa|' + i, nivel: 'bairro', rotulo: '', l, a }, position: { x, y } });
    });
    const cruzam = new Set(ligacoes.map((e) => [onde.get(e.data('a')), onde.get(e.data('b'))]).filter(([a, b]) => a && b && a !== b)
        .map((par) => par.sort().join('>')));
    const ruas = cy.add([...cruzam].map((par) => par.split('>'))
        .map(([source, target]) => ({ data: { id: source + '>' + target, source, target, rotulo: '', corte_a: '', corte_b: '' } })));
    const antes = caixas.map((c) => ({ ...c.position() }));
    espalhar(cy.collection().union(caixas), ruas, 0.97);   // medido em 218 bairros: um terço das voltas, e as ligações saem até mais curtas
    ruas.remove();
    partes.forEach((nos, i) => {
        const p = caixas[i].position();
        nos.shift({ x: p.x - antes[i].x, y: p.y - antes[i].y });
    });
    // Com as linhas de verdade no lugar das ruas, cada grupo procura um lugar melhor, inteiro; depois, quem tem ligação para fora
    // procura um dentro do grupo dele, sem sair da caixa; e os grupos, mais uma vez.
    if (partes.length > 2) {
        const { donos, nos, linhas } = numeros(cy.collection().union(partes.flatMap((p) => p.toArray())), ligacoes);
        const i = new Map(donos.map((h, k) => [h.id(), k]));
        const pecas = partes.map((p, k) => ({ ...caixaDe(caixas[k]), nos: p.map((h) => i.get(h.id())) })).map((g) => ({ ...g, l: g.l + 2 * RUA, a: g.a + 2 * RUA }));
        const dentro = () => pecas.flatMap((g) => rodadasDe(nos, linhas, g.nos, peca(nos, g.nos)));
        acertar(nos, linhas, [() => pecas], saldo);
        acertar(nos, linhas, dentro(), saldo);
        acertar(nos, linhas, [() => pecas], saldo);
        donos.forEach((h, k) => h.position({ x: nos[k].x, y: nos[k].y }));
    }
    caixas.forEach((c) => c.remove());
}

/**
 * Arruma um conjunto de nós pelas ligações dele. O conjunto grande vai por galhos, como a ilha de quem não tem mapa: cada galho
 * por dentro, e depois os galhos entre si. De uma vez só o `cose` compara todos com todos: um mapa com 1.500 hosts levava 14 s.
 */
function arrumarConjunto(cy, nos, ligacoes) {
    if (nos.length <= ILHA_GRANDE) {
        espalhar(nos, ligacoes);
        return;
    }
    const viz = new Map(nos.map((n) => n.id()).sort().map((id) => [id, new Set()]));
    ligacoes.forEach((e) => {
        const { a, b } = e.data();
        if (a === b || !viz.has(a) || !viz.has(b)) return;
        viz.get(a).add(b);
        viz.get(b).add(a);
    });
    viz.forEach((v, id) => viz.set(id, [...v].sort()));
    const juntar = (ids) => cy.collection().union(ids.map((id) => cy.getElementById(id)));
    const ligados = [...viz.keys()].filter((id) => viz.get(id).length), sos = [...viz.keys()].filter((id) => !viz.get(id).length);
    const partes = ilhas(ligados, viz).map(juntar);
    partes.forEach((p) => espalhar(p, p.edgesWith(p).intersection(ligacoes)));
    if (sos.length) {
        partes.push(juntar(sos));
        enfileirar(partes[partes.length - 1]);
    }
    if (partes.length > 1) entreSi(cy, partes, ligacoes);
}

/**
 * Quem trocou de grupo desde o último desenho; anota o de agora. Devolve `saiu`, os ids de quem tem de se arrumar de novo, e
 * `trocaram`, os de quem mudou de grupo. Só se arruma de novo quem foi para um bairro com moldura, que tem de caber nele; quem fica
 * sem mapa só sai do lugar se uma moldura o cobrir (`acomodar`): o grupo dele é do leiaute, e muda de id a cada nó que entra ou sai.
 * O grupo é o mesmo de antes se algum nó já tinha o id dele. O id que sumiu só vale para o grupo que não tinha ninguém: de mapa para
 * mapa (a tag que mudou de nome) e de ilha para ilha (o host que dava o id a ela saiu, e quem ficou não mudou em nada). O mapa novo
 * não herda o lugar da ilha de onde os hosts vieram, nem o mapa que ficou herda o do que foi apagado.
 */
function mudaram(grupos) {
    const vieram = grupos.map((g) => {   // id antigo → quantos nós deste grupo estavam nele
        const conta = new Map();
        g.nos.forEach((n) => { const era = n.scratch('_tv_mapa'); if (era !== undefined) conta.set(era, (conta.get(era) || 0) + 1); });
        return conta;
    });
    const existem = new Set(grupos.map((g) => g.id)), quantos = (i, era) => vieram[i].get(era) || 0;
    const herdeiro = (era) => vieram.reduce((melhor, _, i) => (quantos(i, era) > quantos(melhor, era) ? i : melhor), 0);
    const semMoldura = (id) => String(id).startsWith('ilha:');
    const saiu = [], trocaram = new Set();
    grupos.forEach((g, i) => {
        const mesmo = vieram[i].has(g.id) ? g.id
            : [...vieram[i].keys()].filter((era) => !existem.has(era) && (!semMoldura(era) || !g.nome) && herdeiro(era) === i)
                .sort((x, y) => quantos(i, y) - quantos(i, x))[0];
        g.nos.forEach((n) => {
            const era = n.scratch('_tv_mapa');
            if (era !== undefined && era !== mesmo) {
                trocaram.add(n.id());
                if (g.nome) saiu.push(n.id());
            }
            n.scratch('_tv_mapa', g.id);
        });
    });
    return { saiu, trocaram };
}

// Quantos chegam de uma vez sem estragar o desenho. Medido no mapa total da rede real: com 85, as linhas já se cruzam o dobro.
const DEMAIS = 100;

/**
 * Leva o `cy` ao estado da resposta, mexendo só no que mudou (RF-06). Nó novo
 * usa a posição salva, se houver; se metade do mapa é nova, ou se chegam `DEMAIS`, arruma do zero; senão, só quem chegou ganha
 * lugar, sem cair em cima de ninguém.
 * Devolve quantos nós ganharam ou mudaram de lugar agora (para o chamador salvar).
 */
export function aplicar(cy, t, salvas, mapas = []) {
    const atuais = new Map(cy.elements(HOSTS + ', edge').map((e) => [e.id(), e.scratch('_tv')]));
    const dif = diferenca(atuais, elementos(t)), eram = { ...salvas, ...posicoes(cy) };
    const soltos = [], cresceram = new Set();
    let mediu = false;   // alguém mudou de tamanho
    cy.batch(() => {
        dif.saem.forEach((id) => {
            const e = cy.getElementById(id);
            if (e.isNode()) recolher(e);
            e.remove();
        });
        dif.mudam.forEach((def) => {
            const e = cy.getElementById(def.data.id);
            if (def.data.l > e.data('l') || def.data.a > e.data('a')) cresceram.add(e.id());
            // No organograma ele cresce para dentro: o lado de fora fica alinhado com os da coluna, ou trancaria o vão das linhas deles.
            const lado = e.isNode() && e.connectedEdges('[?barra]').data('barra'), mais = (def.data.l - e.data('l')) / 2;
            if (lado && mais) e.shift({ x: lado === 'leftward' ? mais : -mais, y: 0 });
            if (e.isNode() && (def.data.l !== e.data('l') || def.data.a !== e.data('a'))) mediu = true;
            e.data(def.data);
            e.scratch('_tv', assinatura(def.data));
            if (e.isNode()) e.scratch('_tv_sujo', true);
        });
        // Os nós primeiro: a ligação precisa das duas pontas.
        dif.entram.forEach((def) => {
            const p = salvas && salvas[def.data.id];
            const e = cy.add(p && !def.data.source ? { data: def.data, position: { x: p[0], y: p[1] } } : def);
            e.scratch('_tv', assinatura(def.data));
            if (p && p.length > 2) e.scratch('_tv_mapa', p[2]);
            if (e.isNode() && !p) soltos.push(e);
        });
    });
    // Quem volta para o lugar guardado pode achar outro nele, que chegou enquanto isso: fica quem está, e ele procura um livre.
    const entraram = new Set(dif.entram.map((def) => def.data.id)), onde = cy.nodes(HOSTS).map((h) => ({ h, ...caixaDe(h) }));
    // Se os dois voltam juntos, fica o menor: quem cobre o outro é quem cresceu com a página fechada.
    onde.filter(({ h }) => entraram.has(h.id()) && !soltos.includes(h)).sort((x, y) => x.l * x.a - y.l * y.a || porId({ data: x.h.data() }, { data: y.h.data() })).forEach((c, k, lista) => {
        if (onde.some((o) => o !== c && tocam(c, o) && !soltos.includes(o.h) && (!entraram.has(o.h.id()) || lista.indexOf(o) < k))) soltos.push(c.h);
    });
    const grupos = bairros(cy, mapas), semLugar = new Set(soltos.map((n) => n.id())), { saiu, trocaram } = mudaram(grupos);
    const ids = new Set([...semLugar, ...saiu]), todos = cy.nodes(HOSTS), novos = todos.filter((n) => ids.has(n.id()));
    saldo.conta = CONTA_DOS_LUGARES;
    // Com tantos novos, o que havia não segura mais o desenho: do zero sai melhor.
    if (novos.length && (novos.length >= todos.length / 2 || semLugar.size >= DEMAIS)) arrumar(cy, mapas);
    else if (novos.length || trocaram.size || cresceram.size) {
        acomodar(cy, novos, grupos, semLugar, trocaram, cresceram);
        acertarPixels(todos);
    }
    const andaram = Object.entries(posicoes(cy)).filter(([id, [x, y]]) => semLugar.has(id) || x !== eram[id][0] || y !== eram[id][1]).length;
    // A aresta provisória da conversa sai e volta a cada leitura: não é a rede que mudou.
    if (demarcar(cy, mapas, grupos) || andaram || mediu || dif.entram.length || dif.saem.some((id) => !id.startsWith('rascunho|'))) contornar(cy);
    return andaram;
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
        const p = lugar(h);   // o do host fechado: com o do aberto, ele andaria um pouco a cada vez que a página abrisse
        saida[h.id()] = [Math.round(p.x), Math.round(p.y)].concat(mapa === undefined ? [] : mapa);
    });
    return saida;
}
