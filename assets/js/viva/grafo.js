// SPDX-License-Identifier: AGPL-3.0-or-later
// Da resposta do agente aos elementos do Cytoscape (RF-06).
//
// O desenho tem um nível só, o do host. As portas, as VLANs e as ligações dele ficam no painel do equipamento, ao clicar
// (equipamento.js; 013, D-21). Atualizar aplica só a diferença: quem já está no mapa não muda de lugar.
//
// Sem DOM: recebe o `cy` pronto e roda igual no Node (tools/testes/).

import { acertar } from './arranjo.js';
import { causas, visualDe } from './incidentes.js';
import { desenhoDe, tamanho } from './icones.js';
import { aba, escrever, FINA, NOME } from './letras.js';
import { abreviar, curtos } from './portas.js';
import { ehDupla, equipamentoDe, FILTROS, filtrosDa, rotuloDa, tipoDa } from './tipos.js';

const VAO = 70;   // entre ilhas, no leiaute
const BEIRA = 40;   // entre a moldura de um mapa e quem está nela
const RUA = 8;   // metade do que sobra entre dois hosts, ou dois bairros: por ali passa a linha que contorna
const MARGEM = 24;   // entre o que foi trazido e a borda da tela

// Largura de um texto na letra do nome, em pixels do modelo, contada por letra e com sobra: medido nos nomes de uma rede real, todos
// cabem. O leiaute usa esta conta, igual em toda máquina. De longe, quem decide que nome cabe é a medida de verdade (RF-17).
const letras = (texto) => 1.08 * [...texto].reduce((soma, c) => soma + (/\p{Lu}/u.test(c) ? 8 : (/[\p{L}\d_]/u.test(c) ? 6.3 : 4.4)), 0);
const finas = (texto) => letras(texto) * FINA / NOME;
let largura = letras;
export function medirCom(funcao = letras) {
    largura = funcao;
}

export const SEVERIDADE = ['', 'informação', 'atenção', 'média', 'alta', 'desastre'];
const ESTADO_MAIOR = '! problema: informação';
const par = (v) => 2 * Math.ceil(v / 2);   // metade inteira: os hosts de uma coluna se alinham exatamente, e as linhas deles também
const porId = (x, y) => (x.data.id < y.data.id ? -1 : 1);
const assinatura = (d) => JSON.stringify(d);
const HOSTS = 'node[nivel = "no"]';
const BAIRROS = 'node[nivel = "bairro"]';
// As ligações de verdade. As arestas provisórias da conversa (009, conversa.js: dado `rascunho`) são só desenho: não puxam ninguém
// no arranjo, não escolhem bairro e não entram no filtro de camada. A diferença as tira a cada leitura, e a conversa as refaz.
const LIGACOES = 'edge[!rascunho]';
/** Estado também no rótulo, não só na cor. O saudável não diz nada. */
const estadoNo = (n, visual) => ({
    problema: '! problema' + (n.severidade ? ': ' + SEVERIDADE[n.severidade] : ''),
    epicentro: '✕ parou',
    sombra: 'na sombra',
    cego: 'sem visão',
    desconhecido: '? sem dado',
}[visual]);
const DE_QUEM_MEDE = { proxy: 'Proxy do Zabbix', servidor: 'Servidor do Zabbix' };

/**
 * Nós e ligações no nível do host, em ordem de id (a ordem da resposta não
 * muda o desenho). Ligação com ponta ausente fica de fora: o Cytoscape
 * recusaria o lote inteiro.
 */
export function elementos(t) {
    const no = new Map(t.nos.map((n) => [n.id, n]));
    const causa = causas(t);

    const nos = t.nos.map((n) => {
        const visual = visualDe(n, causa);
        // O nome do segmento é o da porta em que ele está: sai curto, como a porta no desenho (RF-16).
        const nome = n.tipo === 'segmento' ? n.nome.split(' ').map(abreviar).join(' ') : n.nome, desenho = desenhoDe(n), ic = tamanho(desenho), doNome = n.tipo === 'segmento' ? FINA / NOME : 1;
        // RF-01: embaixo do ícone, o nome, o IP e o que ele é. Quem não está bem diz isso na última linha, no lugar do tipo.
        const meio = [n.ip, n.nao_monitorados ? '+' + n.nao_monitorados + ' fora do Zabbix' : ''].filter(Boolean), oQueE = DE_QUEM_MEDE[n.tipo] || equipamentoDe(n), ultima = estadoNo(n, visual) || oQueE;
        // A pegada, reservada no leiaute: conta sempre a última linha, com o estado mais comprido. O host que adoece não muda de tamanho,
        // nem de lugar (RF-06).
        const maior = n.tipo === 'host' ? ESTADO_MAIOR : '? sem dado';
        const a = par(ic.a + 3 + 13 + 12 * (meio.length + 1));
        return { data: {
            id: n.id, nivel: 'no', tipo: n.tipo, visual, desenho, ultima, rotulo: [nome, ...meio, ultima].filter(Boolean).join('\n'),
            l: par(8 + Math.max(ic.l, letras(nome) * doNome, ...[maior, oQueE, ...meio].map(finas))), a,
            sobe: (ic.a - a) / 2,   // do meio da pegada ao meio do ícone, que fica no alto dela
            // A largura do nome, e a do texto inteiro: o que se tapa de verdade, e não a pegada.
            largo: Math.ceil(largura(nome) * doNome) + 6, texto: Math.ceil(Math.max(largura(nome) * doNome, ...[ultima, ...meio].map((t) => largura(t) * FINA / NOME))) + 6,
        } };
    });

    // RF-04: o nome curto de cada porta, com os que ficariam iguais no mesmo equipamento por extenso. Do comprido vale o fim, que o distingue.
    const curto = new Map(t.nos.map((n) => {
        const nomes = n.portas.map((p) => p.nome), feitos = curtos(nomes);
        return [n.id, new Map(nomes.map((nome, i) => [nome, feitos[i]]))];
    }));
    const naPonta = (id, porta) => {
        const nome = porta ? curto.get(id).get(porta) || abreviar(porta) : '';
        return nome.length > 16 ? '…' + nome.slice(-15) : nome;
    };
    const ligacoes = t.ligacoes.filter((l) => no.has(l.a) && no.has(l.b)).map((l) => {
        const filtros = filtrosDa(l), tipo = tipoDa(l);
        return { data: {
            id: l.id, source: l.a, target: l.b, a: l.a, b: l.b, porta_a: l.porta_a, porta_b: l.porta_b,
            camada: l.camada, tipo, tecnologia: l.tecnologia || '', dupla: ehDupla(l),
            // Os filtros em que ela entra, um dado para cada um (`mostrar`). Todos vêm escritos: o que faltasse ficaria como estava.
            ...Object.fromEntries([...FILTROS.keys()].map((f) => [f, filtros.includes(f)])),
            estado: l.estado, epicentro: !!l.epicentro, conflito: !!l.conflito,
            presumida: l.veredito === 'presumida', rotulo: rotuloDa(l),
            nome_a: naPonta(l.a, l.porta_a), nome_b: naPonta(l.b, l.porta_b),
        } };
    });

    return nos.sort(porId).concat(ligacoes.sort(porId));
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

/** Põe os nós em pixels inteiros, como o navegador os guarda (`posicoes`): a página recarregada desenha os mesmos caminhos. */
function acertarPixels(nos) {
    nos.forEach((h) => {
        const p = h.position(), x = Math.round(p.x) - p.x, y = Math.round(p.y) - p.y;
        if (x || y) h.shift({ x, y });
    });
}

/** O estilo só é refeito quando alguém o lê, e o `cose` lê o tamanho dos nós nele. */
const refazerEstilo = (nos) => nos.forEach((h) => { h.outerWidth(); });

/** Quanto a linha engrossa de longe, em degraus: o estilo só é refeito quando o degrau muda. */
export const engrossar = (zoom) => [1, 1.4, 2, 2.8, 4, 5.6, 8, 11, 16, 22].reduce((m, g) => (Math.abs(g - 0.75 / zoom) < Math.abs(m - 0.75 / zoom) ? g : m));
/** O ícone fica do tamanho dele. Só de muito longe, quando teria três pixels, cresce até encher a pegada, sem encostar em ninguém (D-23). */
export const crescer = (zoom) => Math.min(1.9, Math.max(1, 0.2 / zoom));
const LEGIVEL = 8.5, DEGRAU_DO_NOME = Math.log(1.15);   // a altura do nome na tela, de longe, em pixels
/**
 * Quanto o nome cresce de longe, para ter o mesmo tamanho na tela, com 7% para mais ou para menos: em degraus, porque o Cytoscape guarda
 * para sempre a medida de cada texto em cada tamanho de letra, e o estilo de todos se refaz a cada tamanho novo.
 */
export const crescerNome = (zoom) => {
    const quanto = Math.log(LEGIVEL / (NOME * zoom)) / DEGRAU_DO_NOME;
    return quanto <= 0 ? 1 : Math.exp((Math.floor(quanto) + 0.5) * DEGRAU_DO_NOME);
};

/** Muda um dado só em quem ele é outro: cada mudança refaz o estilo do elemento. */
const por = (eles, dado, valor) => eles.filter((e) => e.data(dado) !== valor).data(dado, valor);

/**
 * RF-17: de longe o nome cresce para ser lido, e nem todos cabem. Fala quem importa mais: quem a busca achou, o epicentro, quem tem
 * problema e, depois, quem tem mais ligações. O nome não tapa ícone, outro nome nem a aba de um mapa: quem não tem lugar fica calado,
 * e diz quem é ao aproximar ou sob o ponteiro.
 */
function nomear(cy, zoom) {
    const hs = cy.nodes(HOSTS), fator = crescerNome(zoom), cheio = crescer(zoom);
    por(hs, 'fator', fator);
    if (fator <= 1) {
        por(hs, 'calado', false);
        return;
    }
    const LADO = 260 * fator, quadras = new Map(), de = (v) => Math.floor(v / LADO);
    const cada = (c, f) => { for (let i = de(c.x - c.l / 2); i <= de(c.x + c.l / 2); i++) for (let j = de(c.y - c.a / 2); j <= de(c.y + c.a / 2); j++) f(i * 65536 + j); };
    const ocupar = (c) => cada(c, (k) => { if (quadras.has(k)) quadras.get(k).push(c); else quadras.set(k, [c]); });
    const livre = (c) => {
        let sim = true;
        cada(c, (k) => { sim = sim && !(quadras.get(k) || []).some((o) => o.dono !== c.dono && tocam(o, c)); });
        return sim;
    };
    const alto = (h) => h.position('y') - h.data('a') / 2, ic = (h) => tamanho(h.data('desenho'));
    hs.forEach((h) => ocupar({ dono: h.id(), x: h.position('x'), y: alto(h) + ic(h).a * cheio / 2, l: ic(h).l * cheio, a: ic(h).a * cheio }));
    cy.nodes(BAIRROS).forEach((m) => ocupar({ dono: m.id(), ...aba({ ...m.position(), ...m.data() }, m.data('longe')) }));
    const peso = (h) => (h.hasClass('tv-achado') ? 4e6 : 0) + ({ epicentro: 3e6, problema: 2e6, cego: 1e6 }[h.data('visual')] || 0) - (h.data('tipo') === 'segmento' ? 1e3 : 0) + h.degree();
    hs.map((h) => ({ h, peso: peso(h) })).sort((x, y) => y.peso - x.peso || (x.h.id() < y.h.id() ? -1 : 1)).forEach(({ h }) => {
        const c = { dono: h.id(), x: h.position('x'), y: alto(h) + ic(h).a * cheio + 3 + 6.5 * fator, l: h.data('largo') * fator, a: 14 * fator }, cabe = livre(c);
        if (cabe) ocupar(c);
        if (h.data('calado') === cabe || h.data('calado') === undefined) h.data('calado', !cabe);
    });
}

/** Ajusta o desenho ao zoom: o que tem de ser visto de longe cresce quando ele afasta, e só se escreve o que cabe. */
export function detalhar(cy) {
    const zoom = cy.zoom(), longe = Math.max(1, Math.round(7 / zoom) / 10);
    cy.batch(() => {
        por(cy.nodes(BAIRROS + ', node[visual = "epicentro"]'), 'longe', longe);
        por(cy.nodes(HOSTS), 'cheio', crescer(zoom));
        por(cy.edges(), 'grosso', engrossar(zoom));
        nomear(cy, zoom);
    });
    escrever(cy);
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
    // As ligações também em ordem: a que chegou depois está no fim da fila.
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
                if (dx <= 0.01 || dy <= 0.01 || (p.quieto && q.quieto) || (p.cruza && p.cruza.has(q))) continue;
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
 * Mapa total (RF-13): cada mapa é um bairro, só com os hosts dele (RD-30), e o host aparece uma vez só. O mapa feito para a
 * Topologia Viva vem antes do que veio do Zabbix, e entre iguais vence o menor, para o mapa pequeno não sumir dentro do grande; o
 * ponto, o proxy e o servidor ficam com o primeiro vizinho que tiver mapa. Quem não tem mapa não ganha bairro, e fica com quem se liga, em grupos sem nome nem moldura que o leiaute leva para perto do bairro a que se ligam:
 * os ligados entre si, ou que pendem do mesmo nó de um mapa, formam uma ilha; quem só tem a gerência fica em fila com quem o lê,
 * o proxy ou o servidor. Quem não tem nem isso vai para um bloco só, com nome, menos no mapa livre.
 * Devolve [{ id, nome, nos }], e `fila` (com o `chefe`, se houver) no grupo que se arruma em fila, pelo nome.
 */
function bairros(cy, mapas) {
    const de = new Map(), perto = new Map();   // nó → índice do mapa: o dele, e o do primeiro vizinho que tem um
    const doZabbix = (i) => mapas[i].origem === 'zabbix';
    [...mapas.keys()].sort((x, y) => doZabbix(x) - doZabbix(y) || mapas[x].hosts.length - mapas[y].hosts.length)
        .forEach((i) => mapas[i].hosts.forEach((h) => { if (!de.has('host:' + h)) de.set('host:' + h, i); }));
    // Pelo id, para a ordem de chegada não mudar o primeiro vizinho.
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
    // O mapa que ficou sem nenhum host não some calado: o nome dele vai na moldura em que está a maior parte dos hosts dele. O que uma
    // pessoa fez vai antes e por extenso; os do Zabbix, se são muitos, vão contados.
    const juntos = new Map();   // índice do mapa com moldura → os nomes dos do Zabbix que ficaram sem ela
    mapas.forEach(({ nome, hosts }, i) => {
        if (partes[i].nos.length) return;
        const conta = new Map();
        hosts.filter((h) => host.has('host:' + h)).forEach((h) => { const k = de.get('host:' + h); conta.set(k, (conta.get(k) || 0) + 1); });
        const [casa] = [...conta].sort((x, y) => y[1] - x[1] || x[0] - y[0]);
        if (!casa) return;
        if (doZabbix(i)) juntos.set(casa[0], (juntos.get(casa[0]) || []).concat(nome));
        else partes[casa[0]].nome += ' + ' + nome;
    });
    juntos.forEach((nomes, i) => { partes[i].nome += ' + ' + (nomes.length > 3 ? nomes.length + ' mapas' : nomes.join(' + ')); });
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
 * O fundo de um bairro: em cima, a faixa da aba com o nome, que cresce com a largura como a letra dele (letras.js). O grupo sem nome não
 * tem fundo; a caixa dele, com a mesma folga dos lados, só serve para arrumar os grupos entre si.
 */
function fundo(nos, nome) {
    const r = area(nos), l = r.l + 2 * BEIRA, faixa = nome ? Math.max(64, 0.14 * l) : BEIRA;
    return { x: r.x1 + r.l / 2, y: r.y1 + (r.a + BEIRA - faixa) / 2, l, a: r.a + BEIRA + faixa };
}

/**
 * Desenha o fundo de cada bairro, com o nome do mapa, no tamanho do que há nele agora. Só o grupo com nome tem fundo: uma moldura
 * em volta de quem não tem mapa não diz nada. E diz às linhas do organograma por que lado do host elas saem (`barra`, para o
 * `contornar`): o de fora, para longe da vertical de quem os lê. Devolve se algum fundo ou lado mudou.
 */
export function demarcar(cy, mapas, grupos = bairros(cy, mapas)) {
    const chefe = new Map(), x = (id) => cy.getElementById(id).position('x');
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
            cy.add({ data: { id: 'bairro|' + i, nivel: 'bairro', mapa: g.id, rotulo: g.nome, l, a }, position: { x, y }, grabbable: false, pannable: true });
        });
    });
    return virou || fundos() !== eram;
}

// O organograma de quem só tem a gerência: do lado do host até a linha que sobe, e até quantos cabem em uma linha só.
const DEGRAU = 14;
const UMA_LINHA = 6;

/** O meio do ícone, que é aonde as linhas chegam. */
const centro = (h) => ({ x: h.position('x'), y: h.position('y') + h.data('sobe') });
const caixaDe = (h) => ({ ...h.position(), l: h.data('l'), a: h.data('a') });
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
// outras. O do desenho é só para rede sem saída.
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

/** O triângulo p-v-q toca a caixa? Com os lados p-v e v-q já livres: ou a corda a corta, ou ela está inteira dentro. */
function noTriangulo(p, v, q, c) {
    const lado = (m, n) => (n.x - m.x) * (c.y - m.y) - (n.y - m.y) * (c.x - m.x), lados = [lado(p, v), lado(v, q), lado(q, p)];
    return corta(p, q, c, 1) || lados.every((k) => k >= 0) || lados.every((k) => k <= 0);
}

const RAIO = 90;   // até onde uma dobra se arredonda, em pixels
/**
 * Arredonda cada dobra só até onde ela não toca ninguém. A curva fica dentro do triângulo dos pontos de controle dela: sem caixa no
 * triângulo, não há curva por cima de caixa. Cada dobra vira três pontos de controle, e o Cytoscape passa pelo meio de cada dois.
 */
function arredondar(pontos, perto) {
    const mede = (p, q) => Math.hypot(q.x - p.x, q.y - p.y) || 1, vai = (p, q, d) => ({ x: p.x + (q.x - p.x) * d / mede(p, q), y: p.y + (q.y - p.y) * d / mede(p, q) });
    const fim = pontos.length - 1;
    return pontos.flatMap((v, i) => {
        if (!i || i === fim) return [v];
        const antes = pontos[i - 1], depois = pontos[i + 1];
        // Cada trecho entre duas dobras se reparte entre as duas; o da ponta é quase todo de uma.
        let r = Math.min(RAIO, mede(antes, v) / (i === 1 ? 2.2 : 4), mede(v, depois) / (i === fim - 1 ? 2.2 : 4));
        for (; r > 1; r *= 0.75) {
            const p = vai(v, antes, r), q = vai(v, depois, r);
            if (![...perto(p, v, 2), ...perto(v, q, 2), ...perto(p, q, 2)].some((c) => noTriangulo(p, v, q, c))) break;
        }
        return [vai(v, antes, 2 * r), v, vai(v, depois, 2 * r)];
    });
}

const TRACO = ['control-point-weights', 'control-point-distances', 'source-endpoint', 'target-endpoint'];

/**
 * Entrega a linha com dobras ao Cytoscape: cada ponto de controle como quanto da reta entre as pontas, e a que distância dela; e as
 * pontas, a partir do meio de cada nó. Elas ficam embaixo do ícone, que as cobre.
 * Vai direto na linha, e não pela folha de estilo: ele guarda cada texto do estilo por um número de 32 bits, sem conferir o texto, e
 * entre milhares às vezes dois caem no mesmo. A linha sairia com o nome de um host no lugar das dobras, ou daria erro. Conferido
 * aqui, não é lido de novo; se coincidiu, um décimo de pixel a mais dá outro texto, e dez tentativas sobram.
 */
function tracar(l, pontos) {
    const cy = l.cy(), p = pontos[0], q = pontos[pontos.length - 1], dx = q.x - p.x, dy = q.y - p.y, c = Math.hypot(dx, dy) || 1;
    for (let mais = 0; cy.styleEnabled(); mais += 0.1) {
        const ponta = (v, n) => `${(v.x - n.position('x') + mais).toFixed(1)}px ${(v.y - n.position('y') + mais).toFixed(1)}px`;
        const textos = [
            pontos.slice(1, -1).map(({ x, y }) => (((x - p.x) * dx + (y - p.y) * dy) / (c * c) + mais / 1e4).toFixed(6)).join(' '),
            pontos.slice(1, -1).map(({ x, y }) => (((y - p.y) * dx - (x - p.x) * dy) / c + mais).toFixed(2)).join(' '),
            ponta(p, l.source()), ponta(q, l.target()),
        ];
        const certo = TRACO.every((nome, k) => {
            const lido = cy.style().parse(nome, textos[k], true);
            return lido && lido.name === nome && [].concat(lido.value).join() === textos[k].split(' ').map(parseFloat).join();
        });
        if (!certo && mais < 1) continue;
        l.style(Object.fromEntries(TRACO.map((nome, k) => [nome, textos[k]])));
        return;
    }
}

const FAIXA = 8, ENCOSTO = 7;   // entre duas linhas que dobram no mesmo canto, e entre duas que chegam juntas ao mesmo ícone
/** A segunda linha a dobrar em um canto correria em cima da primeira: dobra um pouco mais para fora, se ali não toca ninguém. `dobras` conta as de cada canto. */
function abrirFaixas(p, rota, q, dobras, livre) {
    const pontos = [p, ...rota, q];
    return rota.map((v, i) => {
        const canto = Math.round(v.x) + ' ' + Math.round(v.y), ja = dobras.get(canto) || 0;
        dobras.set(canto, ja + 1);
        const antes = pontos[i], depois = pontos[i + 2], dx = v.x - (antes.x + depois.x) / 2, dy = v.y - (antes.y + depois.y) / 2, c = Math.hypot(dx, dy) || 1;
        for (let d = Math.min(ja, 4) * FAIXA; d > 0; d -= FAIXA / 2) {
            const w = { x: v.x + dx * d / c, y: v.y + dy * d / c };
            if (livre([antes, w, depois], DESVIO - 1)) return w;
        }
        return v;
    });
}
/** Onde a linha que vem de `v` encosta no ícone em `o`: ao lado das que já chegaram pela mesma direção, sem sair de baixo dele. */
function encostar(o, v, chegadas, livre) {
    const g = Math.atan2(v.y - o.y, v.x - o.x), c = Math.hypot(v.x - o.x, v.y - o.y) || 1, iguais = chegadas.filter((m) => Math.abs(Math.sin((m.g - g) / 2)) < 0.035);
    chegadas.push({ g, v });
    if (!iguais.length) return o;
    const [{ v: u }] = iguais, lado = Math.sign((u.x - o.x) * (v.y - o.y) - (u.y - o.y) * (v.x - o.x)) || 1;
    return [ENCOSTO * iguais.length, ENCOSTO / 2].filter((d) => d < 20).map((d) => ({ x: o.x - (v.y - o.y) / c * d * lado, y: o.y + (v.x - o.x) / c * d * lado }))
        .find((w) => livre([w, v], DESVIO - 2)) || o;
}

/**
 * Por onde passa cada linha que não vai reta: o dado `rota` dela, [[x, y], …], que o `tracar` entrega ao Cytoscape. A do organograma
 * sai pelo lado do host (`barra`), sobe no vão entre as colunas e corre até quem o lê. A que passaria por cima de alguém contorna: os
 * hosts, os bairros em que nenhuma ponta está, e o nome dos outros.
 */
export function contornar(cy) {
    const bairro = cy.nodes(BAIRROS).map((m) => ({ ...caixaDe(m), bairro: true, rotulo: m.data('rotulo') }));
    // Também a linha dali contorna a aba do nome, no maior tamanho que ela tem.
    const nomes = bairro.map((m) => ({ ...aba(m, Infinity), nomeDe: m }));
    const nos = new Map(cy.nodes(HOSTS).toArray().sort((x, y) => (x.id() < y.id() ? -1 : 1)).map((h) => [h.id(), caixaDe(h)]));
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
        return c.nomeDe ? abertos.has(c.nomeDe) && !pontas.some((v) => naBeira(v, c)) : c.cabe.every((m) => abertos.has(m));
    };
    const noTrecho = porQuadras([...nos.values(), ...bairro, ...nomes]);
    const gasto = { linha: 0 }, vizinha = arruma(cy);   // a gerência por último: se a conta acabar, é ela que vai direto
    let saldo = DO_DESENHO;
    const dobras = new Map(), chegadas = new Map([...nos.values()].map((c) => [c, []]));
    const feixes = new Map();   // as várias entre os mesmos dois
    cy.edges(LIGACOES).sort((x, y) => (vizinha(y) - vizinha(x)) || (x.id() < y.id() ? -1 : 1)).forEach((e) => {
        const par = [e.data('a'), e.data('b')].sort().join('>');
        if (e.data('a') !== e.data('b')) feixes.set(par, (feixes.get(par) || []).concat(e));
    });
    cy.batch(() => feixes.forEach((linhas) => {
        const [e] = linhas, n = linhas.length, A = nos.get(e.data('a')), B = nos.get(e.data('b')), barra = e.data('barra');
        const p = centro(e.source()), q = centro(e.target()), pontas = [A, B];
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
        if (!peloVao) rota = abrirFaixas(p, rota, q, dobras, livre);
        // As várias ligações dos mesmos dois abrem em leque, na ordem dos ids; se há alguém ali, vão uma ao lado da outra, sem sair da folga.
        const emLeque = !rota.length && n > 1 && livre([p, q], 10 * n);
        if (!rota.length && n > 1 && !emLeque) rota = [0.35, 0.65].map((k) => ({ x: p.x + (q.x - p.x) * k, y: p.y + (q.y - p.y) * k }));
        linhas.forEach((l, i) => {
            const direta = l.source().same(e.source()), passo = i - (n - 1) / 2;
            const leque = emLeque ? String(passo * (l.source().id() < l.target().id() ? 40 : -40)) : null;
            if (leque || l.data('leque')) l.data('leque', leque);   // nulo, e não removeData, que não refaz o estilo
            if (!rota.length) {
                if (l.data('rota')) l.data('rota', null).removeStyle(TRACO.join(' '));
                return;
            }
            const desloca = passo * Math.min(4, 2 * (DESVIO - 1) / n);
            let pontos = [p, ...rota.map(({ x, y }) => ({ x: x + desloca, y: y + desloca })), q];
            if (!peloVao && n === 1) {
                const fim = pontos.length - 1;
                [pontos[0], pontos[fim]] = [encostar(p, pontos[1], chegadas.get(A), livre), encostar(q, pontos[fim - 1], chegadas.get(B), livre)];
            }
            if (!direta) pontos.reverse();
            l.data('rota', pontos.slice(1, -1).map(({ x, y }) => [x, y]));
            tracar(l, arredondar(pontos, perto));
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
 * com o nome mais comprido; se passaram a tocar em outro, saem eles, para o lugar livre mais perto.
 */
function acomodar(cy, novos, grupos, semLugar, trocaram, cresceram) {
    refazerEstilo(novos);
    const ficam = cy.nodes(HOSTS).difference(novos), todos = ficam.length ? area(ficam) : { x1: 0, y1: 0, l: 0, a: 0 };
    const vizinhos = cy.edges(LIGACOES).filter(arruma(cy)), meio = (lista, eixo) => lista.reduce((soma, h) => soma + h.position(eixo), 0) / lista.length;
    const porNo = (p, q) => (p.id() < q.id() ? -1 : 1), abaixo = (r) => ({ x: todos.x1 + r.l / 2, y: todos.y1 + todos.a + 3 * VAO + r.a / 2 });
    const semMapa = grupos.filter((g) => !g.nome).flatMap((g) => g.nos.toArray()).sort(porNo), cresceu = (h) => cresceram.has(h.id());
    // As molduras de antes desta leitura; na primeira, que começa das posições guardadas, as que elas dariam a quem já estava.
    const desenhadas = new Map(cy.nodes(BAIRROS).map((m) => [m.data('mapa'), caixaDe(m)]));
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
        const f = fundo(g.nos, g.nome), era = desenhadas.size ? desenhadas.get(g.id) : velhos.length && fundo(velhos, g.nome);
        return { ...f, id: g.id, nos: g.nos, de: f, l: f.l + 2 * RUA, a: f.a + 2 * RUA, quieto: !n.length && !maiores.length, nasce,
            era: era && { x: era.x, y: era.y, l: era.l + 2 * RUA, a: era.a + 2 * RUA } };
    });
    // As que já se cruzavam antes de alguém chegar ficam cruzadas: foi uma pessoa que as deixou assim, e o empurrão entre elas
    // passaria de moldura em moldura e desfaria o desenho todo.
    caixas.forEach((p, i) => { p.cruza = new Set(caixas.filter((q, j) => j > i && p.era && q.era && tocam(p.era, q.era))); });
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
    const molduras = caixas.map(so), obstaculos = molduras.slice(), chegam = [], cobertos = [], eram = cy.nodes(BAIRROS).map((m) => ({ ...caixaDe(m), id: m.data('mapa') }));
    const mexidas = (h) => caixas.filter((c) => !c.quieto && !eram.some((m) => m.id === c.id && tocam(caixaDe(h), m))).map(so);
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
        return id ? cy.getElementById(id).position() : null;
    };
    // Quem só tem a gerência vai para o pé da coluna mais curta do organograma de quem o lê, encostado no mesmo lado: a linha dele
    // sobe pelo vão das outras.
    const chefeDe = new Map(grupos.filter((g) => g.chefe).flatMap((g) => g.nos.map((h) => [h.id(), g])));
    const pe = (h) => {
        const g = chefeDe.get(h.id()), colunas = new Map();   // o lado de fora de cada coluna → até onde ela desce
        if (!g || !colocados.has(g.chefe) || g.nos.length <= UMA_LINHA + 1) return null;
        const dono = cy.getElementById(g.chefe).position('x'), fora = (c) => (c.x < dono ? -1 : 1);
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
    cobertos.forEach((h) => por(h, (trocaram.has(h.id()) && ancora(h)) || h.position()));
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
    refazerEstilo(nos);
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
 * lugar, sem cair em cima de ninguém. Com `fixas`, as posições são o padrão que alguém salvou (RD-39): os que chegaram desde então podem
 * ser muitos, e só metade do mapa o desfaz.
 * Devolve quantos nós ganharam ou mudaram de lugar agora (para o chamador salvar).
 */
export function aplicar(cy, t, salvas, mapas = [], fixas = false) {
    const atuais = new Map(cy.elements(HOSTS + ', edge').map((e) => [e.id(), e.scratch('_tv')]));
    const dif = diferenca(atuais, elementos(t)), eram = { ...salvas, ...posicoes(cy) };
    const soltos = [], cresceram = new Set();
    let mediu = false;   // alguém mudou de tamanho
    cy.batch(() => {
        dif.saem.forEach((id) => {
            cy.getElementById(id).remove();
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
    const entraram = new Set(dif.entram.map((def) => def.data.id)), semLugar = new Set(soltos.map((n) => n.id())), onde = cy.nodes(HOSTS).map((h) => ({ h, id: h.id(), ...caixaDe(h) }));
    // Se os dois voltam juntos, fica o menor: quem cobre o outro é quem cresceu com a página fechada.
    onde.filter(({ id }) => entraram.has(id) && !semLugar.has(id)).sort((x, y) => x.l * x.a - y.l * y.a || porId({ data: x.h.data() }, { data: y.h.data() })).forEach((c, k, lista) => {
        if (onde.some((o) => o !== c && tocam(c, o) && !semLugar.has(o.id) && (!entraram.has(o.id) || lista.indexOf(o) < k))) semLugar.add(c.id);
    });
    const grupos = bairros(cy, mapas), { saiu, trocaram } = mudaram(grupos);
    const ids = new Set([...semLugar, ...saiu]), todos = cy.nodes(HOSTS), novos = todos.filter((n) => ids.has(n.id()));
    saldo.conta = CONTA_DOS_LUGARES;
    // Com tantos novos, o que havia não segura mais o desenho: do zero sai melhor.
    if (novos.length && (novos.length >= todos.length / 2 || (semLugar.size >= DEMAIS && !fixas))) arrumar(cy, mapas);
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
 * RF-05: com um dos `FILTROS` de tipos.js, a ligação que é dele engrossa e o resto vira linha fina e cinza, no mesmo lugar. Queda, conflito,
 * rascunho e edição nunca ficam cinza. Só a L2VPN sai do desenho fora do filtro dela, menos a que caiu, a que é a única ligação de um
 * equipamento e a do equipamento clicado (RF-06). `inteiro(no)` diz se todas as ligações dele estão no desenho: no mapa recortado, a que
 * parece a única pode não ser. Ninguém muda de lugar.
 */
export function mostrar(cy, filtro, inteiro = () => true) {
    const clicado = cy.elements('.tv-aberta, .tv-assunto'), daConversa = ['tv-sai', 'tv-define', 'tv-marca'];
    cy.batch(() => cy.edges().forEach((e) => {
        const d = e.data(), minha = filtro !== 'todas' && !!d[filtro], pontas = e.connectedNodes();
        const urge = d.rascunho || d.estado === 'queda' || d.conflito || daConversa.some((c) => e.hasClass(c));
        const doClicado = clicado.anySame(pontas), cabe = d.rascunho || d.todas || minha || urge || doClicado || clicado.contains(e) || pontas.some((n) => inteiro(n.id()) && n.connectedEdges(LIGACOES).length === 1);
        const classes = { 'tv-fora': !cabe, 'tv-escolhida': minha, 'tv-resto': filtro !== 'todas' && !minha && !urge, 'tv-doclicado': doClicado };
        Object.keys(classes).forEach((c) => { if (e.hasClass(c) !== classes[c]) e.toggleClass(c, classes[c]); });
    }));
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
        const p = h.position();
        saida[h.id()] = [Math.round(p.x), Math.round(p.y)].concat(mapa === undefined ? [] : mapa);
    });
    return saida;
}
