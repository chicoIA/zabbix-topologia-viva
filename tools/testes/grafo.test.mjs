// SPDX-License-Identifier: AGPL-3.0-or-later
// Elementos, níveis de zoom e atualização pela diferença (RF-03, RF-06), com o
// Cytoscape do módulo rodando sem tela.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { aplicar, arrumar, BORDA, contornar, crescer, demarcar, detalhar, diferenca, elementos, filhos, ilhas, medirCom, mostrar, porEtapas, porQuadras, posicoes, soltar, trazer } from '../../assets/js/viva/grafo.js';
import { agrupar } from '../../assets/js/viva/incidentes.js';
import { recorte, resposta } from './amostra.mjs';
import { comEstilo, tracado } from './tracado.mjs';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');
const TUDO = { x1: -1e6, y1: -1e6, x2: 1e6, y2: 1e6 };
const novo = (t, salvas) => {
    const cy = cytoscape({ headless: true });
    aplicar(cy, t, salvas);
    return cy;
};
const dado = (t, id) => elementos(t).find((e) => e.data.id === id).data;

test('elementos: o nome em maiúsculas pede mais lugar, e cabe na ficha', () => {
    const [caixa, miudo] = ['PAINEL-MWM-GQWOM', 'painel-mwm-gqwom'].map((nome) => elementos({ nos: [{ id: 'host:1', tipo: 'host', nome: nome.repeat(2), estado: 'vivo', portas: [] }], ligacoes: [] })[0].data);
    assert.ok(caixa.l > miudo.l + 30 && caixa.lc <= caixa.l, [caixa.l, miudo.l].join());
    // A letra da página pode ser mais larga que a conta: a ficha para no lugar dela.
    medirCom((texto) => 40 * texto.length);
    const [larga] = elementos({ nos: [{ id: 'host:1', tipo: 'host', nome: 'FICTICIO', estado: 'vivo', portas: [] }], ligacoes: [] });
    assert.equal(larga.data.lc, larga.data.l);
    medirCom();
});

test('elementos: estado visível de cada nó e traço de cada ligação', () => {
    const t = resposta();
    assert.equal(elementos(t).length, 17 + 11);
    assert.equal(dado(t, 'host:111').visual, 'epicentro');   // TETA: caiu ao lado de um vivo
    assert.equal(dado(t, 'host:112').visual, 'sombra');      // KAPA: atrás de TETA
    assert.equal(dado(t, 'host:110').visual, 'cego');
    assert.equal(dado(t, 'host:113').rotulo, '10.13-SWT-IOTA\n! problema: média');
    assert.equal(dado(t, 'host:101').rotulo, '10.1-CRS-POP-ALFA');   // o saudável não grita
    assert.match(dado(t, 'segmento:101:sfp-sfpplus1').rotulo, /\+2 fora do Zabbix/);

    const epicentro = dado(t, 'lig:0f26af6fa189');           // DELTA (a) vivo, TETA (b) caído
    assert.deepEqual([epicentro.corte_a, epicentro.corte_b, epicentro.rotulo], ['', '✂', '≠']);
    assert.equal(dado(t, 'lig:0623b814416b').rotulo, '))) (((');
    assert.equal(dado(t, 'lig:5feb5922f087').rotulo, 'TCP');
    assert.equal(dado(t, 'lig:f7aa0abd6330').rotulo, 'UDP sem visão');
    assert.equal(dado(t, 'lig:ca6ca71d72ed').presumida, true);
});

test('elementos: o desenho aponta a mesma causa da faixa, também em recorte', () => {
    // A 1 salto da KAPA o vizinho vivo da TETA fica de fora: sem epicentro na resposta.
    const t = recorte('vizinhanca:112', ['host:111', 'host:112']);
    assert.deepEqual(agrupar(t).map((i) => i.chave), ['host:111']);
    assert.equal(dado(t, 'host:111').rotulo, '10.11-SWT-TETA\n✕ parou');
    assert.equal(dado(t, 'host:112').rotulo, '10.12-RB-KAPA\nna sombra');

    // Dono do segmento caído: a causa é o host; o segmento é consequência.
    const u = resposta();
    u.nos.find((n) => n.id === 'host:101').estado = 'queda';
    u.nos.find((n) => n.id === 'segmento:101:sfp-sfpplus1').estado = 'queda';
    assert.equal(dado(u, 'host:101').visual, 'epicentro');
    assert.equal(dado(u, 'segmento:101:sfp-sfpplus1').visual, 'sombra');
});

test('elementos: ligação com ponta fora da resposta não entra', () => {
    const t = resposta();
    t.nos = t.nos.filter((n) => n.id !== 'host:111');
    const ids = elementos(t).map((e) => e.data.id);
    assert.ok(!ids.includes('lig:0f26af6fa189') && !ids.includes('lig:9c588e07c3a9'));
});

test('RF-03: VLAN dentro da porta, porta dentro do host', () => {
    const alfa = dado(resposta(), 'host:101');
    assert.deepEqual(filhos(alfa, 2).map((f) => f.data.nivel), ['porta', 'porta']);
    const tres = filhos(alfa, 3).map((f) => f.data);
    const vlan = tres.find((d) => d.nivel === 'vlan');
    assert.deepEqual([vlan.rotulo, vlan.parent, vlan.inferido], ['803', 'host:101|p|sfp-sfpplus2', false]);
    assert.equal(tres.find((d) => d.id === vlan.parent).parent, 'host:101');
});

test('RF-03: filhos só acima do zoom 1.2 e só do que está na tela', () => {
    const t = resposta();
    const cy = novo(t, Object.fromEntries(t.nos.map((n, i) => [n.id, [i * 1000, 0]])));   // um longe do outro
    detalhar(cy, TUDO);
    assert.equal(cy.nodes('[nivel = "porta"]').length, 0);
    // Com o mapa inteiro na tela o nome do host cresce na mesma medida, senão a letra some.
    cy.zoom(0.35);
    detalhar(cy, TUDO);
    assert.equal(cy.getElementById('host:101').data('longe'), 2);

    const alfa = cy.getElementById('host:101').position();
    cy.zoom(1.5);
    detalhar(cy, { x1: alfa.x - 1, y1: alfa.y - 1, x2: alfa.x + 1, y2: alfa.y + 1 });
    assert.deepEqual(cy.nodes('[nivel = "porta"]').map((p) => p.data('parent')), ['host:101', 'host:101']);
    assert.equal(cy.nodes('[nivel = "vlan"]').length, 0);
    assert.equal(cy.getElementById('lig:8899601a18b3').source().id(), 'host:101|p|sfp-sfpplus2');
    assert.equal(cy.getElementById('lig:8899601a18b3').target().id(), 'host:102');   // BETA está fora da tela

    cy.zoom(3);
    detalhar(cy, TUDO);
    assert.equal(cy.getElementById('host:101|p|sfp-sfpplus2|v|VLAN803-PTP-BETA').parent().id(), 'host:101|p|sfp-sfpplus2');
    // VLAN sem porta-mãe (RD-12) fica na porta 'sem porta', nunca solta.
    assert.equal(cy.getElementById('host:102|p|sem porta|v|vlan803').parent().parent().id(), 'host:102');

    const antes = posicoes(cy);
    cy.zoom(1);
    detalhar(cy, TUDO);
    assert.equal(cy.nodes('[nivel != "no"]').length, 0);
    assert.equal(cy.edges().length, 11);
    assert.equal(cy.getElementById('lig:8899601a18b3').source().id(), 'host:101');
    assert.deepEqual(posicoes(cy), antes);
    cy.destroy();
});

test('RF-06: só o estado mudou → nada entra, nada sai, ninguém muda de lugar', () => {
    const t = resposta();
    const cy = novo(t);
    cy.zoom(0.8);
    cy.pan({ x: 37, y: -12 });
    const antes = posicoes(cy);

    const depois = resposta();
    depois.nos.find((n) => n.id === 'host:113').estado = 'vivo';
    const atuais = new Map(elementos(t).map((e) => [e.data.id, JSON.stringify(e.data)]));
    const dif = diferenca(atuais, elementos(depois));
    assert.deepEqual([dif.entram.length, dif.saem.length, dif.mudam.map((e) => e.data.id)], [0, 0, ['host:113']]);

    assert.equal(aplicar(cy, depois, {}), 0);
    assert.equal(cy.getElementById('host:113').data('visual'), 'vivo');
    assert.deepEqual(posicoes(cy), antes);
    assert.deepEqual([cy.zoom(), cy.pan()], [0.8, { x: 37, y: -12 }]);
    cy.destroy();
});

test('RF-06: nó que some sai com as ligações; nó novo vai para perto do vizinho e os outros ficam', () => {
    const cheio = resposta();
    const semTeta = resposta();
    semTeta.nos = semTeta.nos.filter((n) => n.id !== 'host:111');
    semTeta.ligacoes = semTeta.ligacoes.filter((l) => l.a !== 'host:111' && l.b !== 'host:111');

    const cy = novo(semTeta);
    const antes = posicoes(cy);
    assert.equal(aplicar(cy, cheio, {}), 1);
    const depois = posicoes(cy);
    const longe = ['host:111', 'host:104'].map((id) => depois[id]).reduce(([x, y], [a, b]) => Math.hypot(x - a, y - b));
    assert.ok(longe < 400, String(longe));   // perto de DELTA, o vizinho
    assert.deepEqual(quemMoveu(antes, depois), []);

    aplicar(cy, semTeta, {});
    assert.equal(cy.getElementById('host:111').length, 0);
    assert.equal(cy.edges().length, 9);
    cy.destroy();
});

test('RF-06: em um mapa já desenhado, quem chega não cai em cima de ninguém, nem o host que a pessoa solta em cima de outro', () => {
    const chegam = ['host:111', 'host:112', 'host:113'], menos = resposta();
    menos.nos = menos.nos.filter((n) => !chegam.includes(n.id));
    menos.ligacoes = menos.ligacoes.filter((l) => !chegam.includes(l.a) && !chegam.includes(l.b));
    const cy = novo(menos), antes = posicoes(cy);
    // Os três pendem de DELTA, e à direita dele já há gente: a Torre ETA.
    assert.equal(aplicar(cy, resposta(), {}), 3);
    assert.deepEqual(quemMoveu(antes, posicoes(cy)), []);
    assert.deepEqual(sobrepostos(cy), [0, 0]);
    // A pessoa solta o 112 quase em cima do 101: ele vai para o lugar livre mais perto, e só ele se move. Solto em lugar livre, fica.
    const alvo = cy.getElementById('host:112'), onde = cy.getElementById('host:101').position();
    alvo.position({ x: onde.x + 10, y: onde.y + 5 });
    const solto = posicoes(cy);
    soltar(cy, alvo);
    assert.deepEqual(quemMoveu(solto, posicoes(cy)), ['host:112']);
    assert.deepEqual(sobrepostos(cy), [0, 0]);
    assert.ok(Math.hypot(alvo.position('x') - onde.x, alvo.position('y') - onde.y) < 400);
    // Solto em lugar livre, fica, mesmo encostado em outro: só a sobreposição o tira de onde a pessoa o pôs.
    const vizinho = cy.getElementById('host:101');
    alvo.position({ x: vizinho.position('x'), y: Math.floor(vizinho.position('y') - (vizinho.data('a') + alvo.data('a')) / 2 - 1) });
    const encostado = { ...alvo.position() };
    soltar(cy, alvo);
    assert.deepEqual(alvo.position(), encostado);
    cy.destroy();
});

test('RF-18: o host que ganha portas procura lugar, e só ele; o que adoece não muda de tamanho', () => {
    const porta = (k, estado = 'down') => ({ nome: 'ether' + k, estado, vlans: [] }), modelo = resposta().ligacoes.find((l) => l.camada === 'fisica');
    const rede = (portas, estado = 'vivo') => ({ ...resposta(),
        nos: Array.from({ length: 24 }, (_, i) => ({ id: 'host:' + (100 + i), tipo: 'host', nome: 'FICTICIO-' + i, estado: i === 7 ? estado : 'vivo', severidade: 1,
            portas: Array.from({ length: i === 7 ? portas : 1 }, (__, k) => porta(k)) })),
        ligacoes: Array.from({ length: 23 }, (_, i) => ({ ...modelo, id: 'lig:' + String(i).padStart(12, '0'), a: 'host:' + (100 + Math.floor(i / 3)), b: 'host:' + (101 + i), porta_a: null, porta_b: null })) });
    const [MAPA, OUTRO] = [0, 12].map((de) => ({ id: 'zabbix:' + de, nome: 'POP-' + de, hosts: Array.from({ length: 12 }, (_, i) => String(100 + de + i)) }));
    [[], [MAPA, OUTRO]].forEach((mapas) => {
        const cy = cytoscape({ headless: true });
        aplicar(cy, rede(1), {}, mapas);
        const eu = cy.getElementById('host:107'), antes = () => posicoes(cy), de = (m) => cy.nodes('[nivel = "no"]').filter((h) => m.hosts.includes(h.id().slice(5)));
        if (!mapas.length) {   // encostado no vizinho de baixo, onde a pessoa o pôs
            const vizinho = cy.getElementById('host:108');
            eu.position({ x: vizinho.position('x'), y: Math.floor(vizinho.position('y') - (vizinho.data('a') + eu.data('a')) / 2 - 2) });
        } else {   // o mais de baixo do bairro dele, com o outro bairro logo abaixo, a uma rua
            eu.position({ x: eu.position('x'), y: Math.max(...de(MAPA).difference(eu).map((h) => borda(h).y2)) + 200 });
            demarcar(cy, mapas);
            const [m, o] = ['POP-0', 'POP-12'].map((nome) => cy.nodes(`[rotulo = "${nome}"]`)[0]);
            de(OUTRO).shift({ x: Math.round(m.position('x') - o.position('x')), y: Math.ceil(m.position('y') + (m.data('a') + o.data('a')) / 2 + 17 - o.position('y')) });
            demarcar(cy, mapas);
        }
        assert.deepEqual(sobrepostos(cy), [0, 0]);
        const era = antes(), tamanho = () => [eu.data('l'), eu.data('a')], sao = tamanho();
        ['problema', 'queda', 'cego', 'desconhecido'].forEach((estado) => {
            assert.deepEqual([aplicar(cy, rede(1, estado), {}, mapas), tamanho()], [0, sao], estado);
            assert.ok(eu.data('lc') < sao[0] || eu.data('rotulo').length < 24, estado);   // e o texto cabe: a ficha não foi cortada
        });
        const andaram = aplicar(cy, rede(8), {}, mapas), moveram = quemMoveu(era, antes());
        assert.ok(tamanho()[1] > sao[1]);
        assert.deepEqual([andaram, sobrepostos(cy), passagens(cy)], [moveram.length, [0, 0], 0]);
        assert.ok(cy.nodes('[nivel = "no"]').every((h) => Number.isInteger(h.position('x')) && Number.isInteger(h.position('y'))));   // o empurrão é meio a meio
        // Em um mapa só ele anda; no mapa total, também os bairros inteiros que o dele, maior, empurrou.
        assert.deepEqual(mapas.length ? OUTRO.hosts.every((h) => moveram.includes('host:' + h)) : moveram, mapas.length ? true : ['host:107'], String(moveram));
        assert.equal(aplicar(cy, rede(8), {}, mapas), 0);
        // Com oito portas, mais duas só o alargam: por cima de quem está ao lado, sai ele também.
        const lado = cy.getElementById('host:122');
        lado.position({ x: eu.position('x') + (eu.data('l') + lado.data('l')) / 2 + 20, y: eu.position('y') });
        demarcar(cy, mapas);
        const [altura, casa] = [eu.data('a'), { ...eu.position() }];
        aplicar(cy, rede(10), {}, mapas);
        assert.deepEqual([eu.data('a'), sobrepostos(cy)[0]], [altura, 0]);
        assert.notDeepEqual(eu.position(), casa);
        cy.destroy();
    });
});

test('RF-06: quem volta para o lugar guardado não cai em cima de quem chegou enquanto isso', () => {
    const POP = { id: 'zabbix:1', nome: 'POP', hosts: ['101', '102'] };
    [undefined, [POP]].forEach((mapas) => {
        const cy = cytoscape({ headless: true }), sem = resposta();
        aplicar(cy, resposta(), {}, mapas);
        const guardadas = posicoes(cy);
        // O 111 some por uma leitura, e a pessoa põe o 113 no lugar dele. Quando ele volta, procura outro lugar, e o 113 fica.
        sem.nos = sem.nos.filter((n) => n.id !== 'host:111');
        sem.ligacoes = sem.ligacoes.filter((l) => l.a !== 'host:111' && l.b !== 'host:111');
        aplicar(cy, sem, guardadas, mapas);
        cy.getElementById('host:113').position({ x: guardadas['host:111'][0] + 3, y: guardadas['host:111'][1] });
        const antes = posicoes(cy);
        assert.ok(aplicar(cy, resposta(), { ...guardadas, ...antes }, mapas) >= 1);
        assert.deepEqual([sobrepostos(cy)[0], quemMoveu(antes, posicoes(cy)).includes('host:113')], [0, false]);
        // Com o lugar livre, ele volta para onde estava.
        const outro = cytoscape({ headless: true });
        aplicar(outro, sem, guardadas, mapas);
        assert.equal(aplicar(outro, resposta(), guardadas, mapas), 0);
        assert.deepEqual(posicoes(outro)['host:111'], guardadas['host:111']);
        [cy, outro].forEach((c) => c.destroy());
    });
});

test('leiaute determinístico: mesma entrada, mesmas posições; posição salva vence', () => {
    const a = novo(resposta()), b = novo(resposta());
    const embaralhada = resposta();
    embaralhada.nos.reverse();
    embaralhada.ligacoes.reverse();
    const c = novo(embaralhada);
    assert.deepEqual(posicoes(a), posicoes(b));
    assert.deepEqual(posicoes(a), posicoes(c));   // a ordem da resposta não muda o desenho
    // Em pixels inteiros, como o navegador os guarda: a página recarregada parte dos mesmos números.
    const inteiros = (cy) => cy.nodes().every((n) => Number.isInteger(n.position('x')) && Number.isInteger(n.position('y')));
    const mais = resposta();
    mais.nos.push(...[1, 2, 3].map((n) => ({ id: 'host:90' + n, tipo: 'host', nome: 'FICTICIO-NOVO', estado: 'vivo', portas: [] })));
    mais.ligacoes.push(...[1, 2].map((n) => ({ ...mais.ligacoes.find((l) => l.camada === 'fisica'), id: 'lig:90' + n, a: 'host:90' + n, b: 'host:90' + (n + 1), porta_a: null, porta_b: null })));
    assert.ok(inteiros(b));
    aplicar(b, mais, {});
    assert.ok(inteiros(b));
    assert.ok(new Set(Object.values(posicoes(a)).map(String)).size > 10);   // espalhou

    const salvas = posicoes(a);
    salvas['host:101'].splice(0, 2, -500, 321);
    const d = novo(resposta(), salvas);
    assert.deepEqual(posicoes(d), salvas);
    [a, b, c, d].forEach((cy) => cy.destroy());
});

test('RF-08: a ligação aberta atrás do dossiê vem para a parte livre; a que já se vê não mexe no mapa', () => {
    const t = resposta();
    const cy = novo(t, Object.fromEntries(t.nos.map((n, i) => [n.id, [i * 100, i * 300]])));
    const alvo = (id) => cy.getElementById(id).union(cy.getElementById(id).connectedNodes());
    const longe = alvo('lig:0f26af6fa189');   // DELTA em x=300, TETA em x=1000
    const perto = alvo('lig:8899601a18b3');   // ALFA em x=0, BETA em x=100
    cy.pan({ x: 50, y: 7 });

    trazer(cy, perto, 1000);
    assert.deepEqual(cy.pan(), { x: 50, y: 7 });

    assert.ok(longe.renderedBoundingBox().x2 > 1000);
    trazer(cy, longe, 1000);
    const caixa = longe.renderedBoundingBox();
    assert.ok(caixa.x1 >= 0 && caixa.x2 <= 1000, JSON.stringify(caixa));
    assert.deepEqual([cy.pan().y, cy.zoom()], [7, 1]);

    // Mais larga que a parte livre: fica a ponta esquerda, e não some tudo.
    trazer(cy, longe, 400);
    assert.ok(longe.renderedBoundingBox().x1 >= 0);
    cy.destroy();
});

test('RF-12: só físicas ou só virtuais; a física com sessão de roteamento aparece nas duas, e ninguém muda de lugar', () => {
    const t = resposta();
    const [comSessao, outra] = t.ligacoes.filter((l) => l.camada === 'fisica' && l.a.startsWith('host:') && l.b.startsWith('host:'));
    comSessao.provas.push({ fonte: 'roteamento', de: comSessao.a, texto: 'sessão OSPF de pé' });
    outra.camada = 'virtual';
    const cy = novo(t);
    const antes = posicoes(cy);
    const aVista = (camada) => {
        mostrar(cy, camada);
        return cy.edges().filter((e) => !e.hasClass('tv-fora')).map((e) => e.data('camada')).sort();
    };
    const fisicas = t.ligacoes.filter((l) => l.camada === 'fisica').length;
    assert.deepEqual(aVista('fisica'), Array(fisicas).fill('fisica'));
    assert.ok(cy.getElementById('proxy:1').hasClass('tv-fora') || cy.getElementById('servidor').hasClass('tv-fora'));   // só tinham a gerência
    assert.deepEqual(aVista('virtual'), ['fisica', 'virtual']);
    assert.ok(!cy.getElementById(comSessao.id).hasClass('tv-fora'));
    assert.ok(cy.getElementById('segmento:101:sfp-sfpplus1').hasClass('tv-fora'));   // o ponto só existe pelas ligações dele
    assert.equal(cy.nodes('.tv-fora[tipo = "host"]').length, 0);
    // Por protocolo: só a gerência tem um, e quem a mede fica à vista com ela.
    const com = (protocolo) => t.ligacoes.filter((l) => l.transporte.includes(protocolo)).map((l) => l.id).sort();
    for (const protocolo of ['udp', 'tcp']) {
        mostrar(cy, protocolo);
        const aVistaAgora = cy.edges().filter((e) => !e.hasClass('tv-fora'));
        assert.deepEqual(aVistaAgora.map((e) => e.id()).sort(), com(protocolo));
        assert.ok(com(protocolo).length > 0, protocolo);
        assert.ok(aVistaAgora.connectedNodes().every((n) => !n.hasClass('tv-fora')), protocolo);
    }
    assert.equal(aVista('todas').length, t.ligacoes.length);
    assert.equal(cy.elements('.tv-fora, .tv-logica').length, 0);
    assert.deepEqual(posicoes(cy), antes);
    cy.destroy();
});

test('RF-13: no mapa total cada mapa é um bairro com o nome, nenhum por cima do outro, e cada host dentro do seu', () => {
    const mapas = [['TORRE', '101', '102', '103'], ['POP', '103', '104', '111', '112'], ['VAZIO', '999']].map(([nome, ...hosts], i) => ({ id: 'zabbix:' + i, nome, hosts }));
    const total = (t, salvas) => {
        const cy = cytoscape({ headless: true });
        aplicar(cy, t, salvas, mapas);
        return cy;
    };
    // A amostra, mais um host que ninguém lê: sem mapa, sem cabo e sem gerência.
    const rede = () => {
        const t = resposta();
        t.nos.push({ id: 'host:950', tipo: 'host', nome: 'FICTICIO-SEM-NADA', estado: 'vivo', portas: [] });
        return t;
    };
    const canto = (n) => ({ x1: n.position('x') - n.data('l') / 2, x2: n.position('x') + n.data('l') / 2, y1: n.position('y') - n.data('a') / 2, y2: n.position('y') + n.data('a') / 2 });
    const bairros = (cy) => cy.nodes('[nivel = "bairro"]').map((n) => ({ nome: n.data('rotulo'), ...canto(n) }));
    const cy = total(rede());
    const b = bairros(cy);
    assert.deepEqual(b.map((x) => x.nome), ['TORRE', 'POP', 'Sem mapa e sem ligação']);
    b.forEach((p, i) => b.slice(i + 1).forEach((q) => assert.ok(p.x2 <= q.x1 || q.x2 <= p.x1 || p.y2 <= q.y1 || q.y2 <= p.y1, p.nome + ' e ' + q.nome)));
    const dentro = (id) => {
        const n = canto(cy.getElementById(id));
        return b.filter((x) => n.x1 >= x.x1 && n.x2 <= x.x2 && n.y1 >= x.y1 && n.y2 <= x.y2).map((x) => x.nome);
    };
    assert.deepEqual(['host:103', 'host:111', 'segmento:101:sfp-sfpplus1'].map(dentro), [['TORRE'], ['POP'], ['TORRE']]);
    // RD-30: o bairro de um mapa só tem os hosts dele. Quem não está em mapa nenhum fica fora de toda moldura, com quem se liga:
    // o 105 com o 106, o 113 pendurado no POP, e quem só tem a gerência com o proxy que o lê. A única moldura sem nome de mapa é a
    // de quem não tem nem isso.
    const emMapa = new Set(mapas.flatMap((m) => m.hosts.map((h) => 'host:' + h)));
    const semMapa = cy.nodes('[tipo = "host"]').map((n) => n.id()).filter((id) => !emMapa.has(id));
    assert.deepEqual(semMapa, ['host:105', 'host:106', 'host:107', 'host:108', 'host:109', 'host:110', 'host:113', 'host:114', 'host:950']);
    semMapa.forEach((id) => assert.deepEqual(dentro(id), id === 'host:950' ? ['Sem mapa e sem ligação'] : [], id));
    const grupo = (id) => posicoes(cy)[id][2];
    assert.deepEqual(['host:105', 'host:106', 'host:113', 'host:109', 'proxy:1', 'host:110', 'host:950'].map(grupo),
        ['ilha:host:105', 'ilha:host:105', 'ilha:host:113', 'ilha:proxy:1', 'ilha:proxy:1', 'ilha:proxy:2', '']);
    // O proxy fica em cima de quem ele lê, e a linha da gerência não cruza o mapa.
    const [proxy, lido] = ['proxy:1', 'host:109'].map((id) => cy.getElementById(id).position());
    assert.ok(proxy.y < lido.y && Math.abs(proxy.x - lido.x) < 200 && lido.y - proxy.y < 200);
    assert.equal(cy.nodes('[nivel = "no"]').length, 18);
    assert.equal(cy.edges().length, 11);   // as ruas que arrumam os bairros não ficam

    const embaralhada = rede();
    embaralhada.nos.reverse();
    embaralhada.ligacoes.reverse();
    assert.deepEqual(posicoes(total(embaralhada)), posicoes(cy));
    // Com as posições guardadas não há o que arrumar, e os bairros saem no mesmo lugar, também no ciclo seguinte.
    const outra = total(rede(), posicoes(cy));
    assert.deepEqual(posicoes(outra), posicoes(cy));
    assert.equal(aplicar(outra, rede(), {}, mapas), 0);
    bairros(outra).forEach((x, i) => assert.ok(Math.abs(x.x1 - b[i].x1) < 2 && Math.abs(x.y1 - b[i].y1) < 2, x.nome));
    cy.destroy();
    outra.destroy();
});

test('RF-13: a rede e os mapas mudam, e no mapa total nenhum bairro cobre outro nem se desfaz ao recarregar', () => {
    const TORRE = { id: 'zabbix:1', nome: 'TORRE', hosts: ['101', '102', '103', '900'] }, POP = { id: 'zabbix:2', nome: 'POP', hosts: ['104', '111', '112', '113'] };
    const cy = cytoscape({ headless: true });
    const canto = (n) => [n.position('x') - n.data('l') / 2, n.position('x') + n.data('l') / 2, n.position('y') - n.data('a') / 2, n.position('y') + n.data('a') / 2];
    const conferir = (c, quando) => {
        const b = c.nodes('[nivel = "bairro"]').map((n) => [n.data('rotulo'), ...canto(n)]);
        b.forEach((p, i) => b.slice(i + 1).forEach((q) => assert.ok(p[2] <= q[1] || q[2] <= p[1] || p[4] <= q[3] || q[4] <= p[3], quando + ': ' + p[0] + ' e ' + q[0])));
        return (id) => {
            const [x1, x2, y1, y2] = canto(c.getElementById(id));
            return b.filter((p) => x1 >= p[1] && x2 <= p[2] && y1 >= p[3] && y2 <= p[4]).map((p) => p[0]).join();
        };
    };
    aplicar(cy, resposta(), {}, [TORRE, POP]);
    conferir(cy, 'partida');

    // Host novo da TORRE, ligado só a um host do POP: entra no bairro dele, e não estica a TORRE por cima do POP.
    const mais = resposta(), modelo = mais.ligacoes.find((l) => l.camada === 'fisica');
    mais.nos.push({ id: 'host:900', tipo: 'host', nome: 'FICTICIO-NOVO', estado: 'vivo', portas: [] });
    mais.ligacoes.push({ ...modelo, id: 'lig:900', a: 'host:900', b: 'host:111', porta_a: null, porta_b: null });
    const eram = posicoes(cy), andaram = aplicar(cy, mais, {}, [TORRE, POP]), empurrados = quemMoveu(eram, posicoes(cy)).length;
    assert.equal(andaram, 1 + empurrados);   // conta também quem a TORRE maior empurrou: a página guarda o lugar deles
    assert.equal(conferir(cy, 'host novo')('host:900'), 'TORRE');

    // Alguém cria um mapa com hosts dos dois. O host fica no menor em que está, e os três continuam separados.
    const NOVO = { id: 'zabbix:3', nome: 'NOVO', hosts: ['101', '111'] };
    const onde = posicoes(cy);
    assert.equal(aplicar(cy, mais, {}, [TORRE, POP, NOVO]), 3);   // o segmento ligado ao 101 vai com ele
    assert.deepEqual(['host:101', 'host:111', 'host:102'].map(conferir(cy, 'mapa novo')), ['NOVO', 'NOVO', 'TORRE']);
    // O mesmo com a página fechada no dia da mudança: o lugar guardado diz o bairro em que o host estava.
    assert.deepEqual(onde['host:101'].slice(2), ['zabbix:1']);
    const outra = cytoscape({ headless: true });
    assert.equal(aplicar(outra, mais, onde, [TORRE, POP, NOVO]), 3);
    conferir(outra, 'recarregada');

    // Olhar de perto não troca ninguém de bairro nem de lugar, também com o estado mudando a cada ciclo, e o desenho do zero é um só.
    const antes = posicoes(cy);
    cy.zoom(3);
    for (let i = 0; i < 4; i++) {
        mais.nos.forEach((n) => n.portas.forEach((p) => { p.estado = i % 2 ? 'up' : 'down'; }));
        assert.equal(aplicar(cy, mais, {}, [TORRE, POP, NOVO]), 0);
        detalhar(cy, TUDO);
    }
    assert.ok(cy.nodes('[nivel = "vlan"]').length > 0);
    cy.zoom(1);
    detalhar(cy, TUDO);
    assert.deepEqual(posicoes(cy), antes);
    [cy, outra].forEach((c) => arrumar(c, [TORRE, POP, NOVO]));
    assert.deepEqual(posicoes(cy), posicoes(outra));
    cy.destroy();
    outra.destroy();
});

test('RF-13: no mapa total, o que ninguém mexeu fica no lugar: mapa que troca de id, arranjo feito à mão e bairro longe da mudança', () => {
    const cy = cytoscape({ headless: true });
    const A = { id: 'auto:102', nome: 'A', hosts: ['102', '103', '104'] }, B = { id: 'auto:107', nome: 'B', hosts: ['107', '108'] }, C = { id: 'zabbix:9', nome: 'C', hosts: ['105', '106', '900'] };
    const lugar = (...ids) => ids.map((id) => cy.getElementById('host:' + id).position()).map(({ x, y }) => [Math.round(x), Math.round(y)]);
    const formato = (...ids) => { const [p, ...resto] = lugar(...ids); return resto.map(([x, y]) => [x - p[0], y - p[1]]); };
    aplicar(cy, resposta(), {}, [A, B, C]);
    // O mapa de tag muda de id quando a tag muda de nome. Com outro id e os mesmos hosts, é o mesmo bairro.
    const antes = posicoes(cy);
    assert.equal(aplicar(cy, resposta(), {}, [{ ...A, id: 'auto:103' }, B, C]), 0);
    assert.deepEqual(lugar('102', '103', '104', '107'), ['102', '103', '104', '107'].map((id) => antes['host:' + id].slice(0, 2)));
    // Entra no mapa um host que estava fora dele, e o id muda junto: vão para o bairro o 101 e o segmento dele, e quem já estava
    // continua arrumado como estava. O bairro cresceu por cima dos três hosts sem mapa que pendem do 104: eles saem de baixo dele.
    const forma = formato('102', '103', '104');
    assert.equal(aplicar(cy, resposta(), {}, [{ ...A, id: 'auto:101', hosts: ['101', ...A.hosts] }, B, C]), 5);
    assert.deepEqual(formato('102', '103', '104'), forma);
    assert.deepEqual(['host:101', 'host:102', 'host:111', 'host:112', 'host:113'].map((id) => emMolduras(cy, id)), [['A'], ['A'], [], [], []]);

    // A pessoa leva o 107 para perto do 104, e um host novo entra no C, longe dali: o arranjo dela fica como está.
    cy.nodes('#host\\:105, #host\\:106').shift({ x: 9000, y: 0 });
    const perto = cy.getElementById('host:104').position();
    cy.getElementById('host:107').position({ x: perto.x + 180, y: perto.y });
    const arranjo = lugar('101', '102', '103', '104', '107', '108');
    const mais = resposta();
    mais.nos.push({ id: 'host:900', tipo: 'host', nome: 'FICTICIO-NOVO', estado: 'vivo', portas: [] });
    assert.equal(aplicar(cy, mais, {}, [{ ...A, id: 'auto:101', hosts: ['101', ...A.hosts] }, B, C]), 1);
    assert.deepEqual(lugar('101', '102', '103', '104', '107', '108'), arranjo);
    cy.destroy();

    // Com a maioria nova (a pessoa ganhou acesso a mais grupos), o desenho sai como se fosse o primeiro.
    const poucos = resposta(), so = ['host:102', 'host:103', 'host:104'];
    poucos.nos = poucos.nos.filter((n) => so.includes(n.id));
    poucos.ligacoes = poucos.ligacoes.filter((l) => so.includes(l.a) && so.includes(l.b));
    const [cresceu, nova] = [cytoscape({ headless: true }), cytoscape({ headless: true })];
    aplicar(cresceu, poucos, {}, [A]);
    aplicar(cresceu, resposta(), {}, [A, B, C]);
    aplicar(nova, resposta(), {}, [A, B, C]);
    assert.deepEqual(posicoes(cresceu), posicoes(nova));
    cresceu.destroy();
    nova.destroy();
});

test('RD-30: quem não tem mapa se agrupa pela adjacência, e a ilha grande se parte em galhos que o leiaute aguenta', () => {
    const viz = new Map(), liga = (a, b) => [[a, b], [b, a]].forEach(([x, y]) => viz.set(x, (viz.get(x) || []).concat(y)));
    const id = (n) => 'host:' + String(n).padStart(5, '0');
    // Uma espinha de 40 nós, cada um com 12 folhas (520 nós ligados), uma ilha de três e uma de dois.
    for (let e = 0; e < 40; e++) {
        if (e) liga(id(e - 1), id(e));
        for (let f = 0; f < 12; f++) liga(id(e), id(1000 + e * 12 + f));
    }
    liga(id(9001), id(9002));
    liga(id(9002), id(9003));
    liga(id(9101), id(9102));
    viz.forEach((v) => v.sort());
    const grupos = ilhas([...viz.keys()].sort(), viz);
    assert.equal(grupos.reduce((soma, g) => soma + g.length, 0), 525);
    assert.equal(new Set(grupos.flat()).size, 525);   // cada nó em um grupo só
    assert.deepEqual(grupos.filter((g) => g.length < 4).map((g) => g.slice().sort()), [[id(9001), id(9002), id(9003)], [id(9101), id(9102)]]);
    const galhos = grupos.filter((g) => g[0] < id(9000));
    // O `cose` compara todos com todos do mesmo grupo: nenhum passa de TETO + GALHO, e são poucos, não um por nó.
    assert.ok(galhos.length > 3 && galhos.length < 30, String(galhos.length));
    galhos.forEach((g) => assert.ok(g.length <= 130, String(g.length)));
    // Cada galho é um pedaço ligado da rede: a folha vai com a espinha dela.
    galhos.forEach((g) => {
        const dentro = new Set(g), visto = new Set([g[0]]), fila = [g[0]];
        for (const v of fila) viz.get(v).filter((w) => dentro.has(w) && !visto.has(w)).forEach((w) => { visto.add(w); fila.push(w); });
        assert.equal(visto.size, g.length);
    });
    assert.deepEqual(ilhas([...viz.keys()].sort(), viz), grupos);

    // Um nó com 1.499 folhas: as que não cabem no galho dele vão juntas, de cem em cem, e não uma por grupo (eram 1.400 grupos de
    // um nó só, e 20 s de tela parada).
    const leque = new Map([[id(0), []]]);
    for (let f = 1; f < 1500; f++) {
        leque.get(id(0)).push(id(f));
        leque.set(id(f), [id(0)]);
    }
    const raios = ilhas([...leque.keys()].sort(), leque);
    assert.deepEqual([raios.length, Math.max(...raios.map((g) => g.length)), raios.flat().length], [15, 100, 1500]);
});

test('RD-30: no mapa total, quem só trocou de grupo sem nome não sai do lugar', () => {
    const C = { id: 'zabbix:9', nome: 'C', hosts: ['101', '102'] };
    const cy = cytoscape({ headless: true });
    aplicar(cy, resposta(), {}, [C]);
    const antes = posicoes(cy), grupo = (id) => posicoes(cy)[id][2];
    assert.ok(grupo('host:104').startsWith('ilha:'));
    // O 104 sai da rede: a ilha dele se parte e os pedaços mudam de id. Só se move quem ficou sem ligação nenhuma, que vai para o
    // bloco com nome; os outros continuam onde estavam, no grupo que for.
    const menos = resposta();
    menos.nos = menos.nos.filter((n) => n.id !== 'host:104');
    menos.ligacoes = menos.ligacoes.filter((l) => l.a !== 'host:104' && l.b !== 'host:104');
    const moveu = aplicar(cy, menos, {}, [C]), depois = posicoes(cy), ficaram = Object.keys(depois).filter((id) => depois[id][2] !== '');
    assert.deepEqual([moveu, Object.keys(depois).length - ficaram.length], [2, 2]);   // o 103 e o 113 só tinham o 104
    assert.deepEqual(['host:111', 'host:112'].map((id) => [antes[id][2], depois[id][2]]), Array(2).fill(['ilha:host:103', 'ilha:host:111']));
    // O bloco nasce em um lugar livre: ninguém mais sai do lugar, nem os que trocaram de grupo sem nome.
    ficaram.forEach((id) => assert.deepEqual(depois[id].slice(0, 2), antes[id].slice(0, 2), id));
    assert.deepEqual(['host:103', 'host:113', 'host:111'].map((id) => emMolduras(cy, id)), [[SEM_NADA], [SEM_NADA], []]);
    // E quem sai de um mapa sai também da moldura dele.
    assert.equal(aplicar(cy, menos, {}, [{ ...C, hosts: ['101'] }]), 1);
    assert.ok(grupo('host:102').startsWith('ilha:'));
    cy.destroy();
});

const SEM_NADA = 'Sem mapa e sem ligação';
/** O lugar reservado. O do host aberto não é o centro da caixa das portas: sai de um filho, que guarda a distância até lá. */
const borda = (n) => {
    const f = n.data('nivel') === 'no' && n.descendants(':childless')[0], rel = f ? f.scratch('_tv_rel') : { x: 0, y: 0 }, { x, y } = (f || n).position();
    const l = n.data('l') / 2, a = n.data('a') / 2;
    return { x1: x - rel.x - l, x2: x - rel.x + l, y1: y - rel.y - a, y2: y - rel.y + a };
};
const seTocam = (p, q) => p.x1 < q.x2 && q.x1 < p.x2 && p.y1 < q.y2 && q.y1 < p.y2;
/** Os nomes das molduras em que o nó toca. O host de um mapa só toca na dele; quem não tem mapa, em nenhuma. */
const emMolduras = (cy, id) => cy.nodes('[nivel = "bairro"]').filter((m) => seTocam(borda(cy.getElementById(id)), borda(m))).map((m) => m.data('rotulo'));
/** Nó por cima de nó e moldura por cima de moldura: tem de dar zero. */
function sobrepostos(cy) {
    const conta = (lista) => lista.reduce((soma, p, i) => soma + lista.slice(i + 1).filter((q) => seTocam(p, q)).length, 0);
    return [conta(cy.nodes('[nivel = "no"]').map(borda)), conta(cy.nodes('[nivel = "bairro"]').map(borda))];
}
const quemMoveu = (antes, depois) => Object.keys(depois).filter((id) => antes[id] && (antes[id][0] !== depois[id][0] || antes[id][1] !== depois[id][1])).sort();

test('RD-30: o bairro novo vai para um lugar livre: nenhum host alheio dentro, e só muda de lugar quem entrou nele', () => {
    const POP = { id: 'zabbix:1', nome: 'POP', hosts: ['101', '102'] }, TETA = { id: 'manual:aaaaaaaaaaaa', nome: 'TETA', hosts: ['103', '111', '112', '113'] };
    const cy = cytoscape({ headless: true });
    aplicar(cy, resposta(), {}, [POP]);
    const antes = posicoes(cy);
    // Alguém cria o mapa TETA com a maior parte de uma ilha. O 104, que liga os quatro, fica de fora dele.
    assert.equal(aplicar(cy, resposta(), {}, [POP, TETA]), 4);
    assert.deepEqual(quemMoveu(antes, posicoes(cy)), ['host:103', 'host:111', 'host:112', 'host:113']);
    assert.deepEqual(['host:104', 'host:103', 'host:113', 'host:101'].map((id) => emMolduras(cy, id)), [[], ['TETA'], ['TETA'], ['POP']]);
    assert.deepEqual(sobrepostos(cy), [0, 0]);
    // O ciclo seguinte e a página aberta de novo, com as posições guardadas, não mexem em ninguém.
    assert.equal(aplicar(cy, resposta(), {}, [POP, TETA]), 0);
    const outra = cytoscape({ headless: true });
    assert.equal(aplicar(outra, resposta(), posicoes(cy), [POP, TETA]), 0);
    assert.deepEqual(posicoes(outra), posicoes(cy));
    // O mapa é apagado: os hosts dele ficam onde estão, sem moldura, e ninguém mais se move.
    const comTeta = posicoes(cy);
    assert.equal(aplicar(cy, resposta(), {}, [POP]), 0);
    assert.deepEqual(quemMoveu(comTeta, posicoes(cy)), []);
    [cy, outra].forEach((c) => c.destroy());
});

test('RD-30: quem ganha ligação sai do bloco "Sem mapa e sem ligação", e a ligação de internet entre dois hosts também conta', () => {
    const POP = { id: 'zabbix:1', nome: 'POP', hosts: ['101', '102'] };
    const rede = (ligar) => {
        const t = resposta(), modelo = t.ligacoes.find((l) => l.camada === 'fisica');
        ['950', '951', '952', '953'].forEach((n) => t.nos.push({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: [] }));
        ligar.forEach(([a, b, camada], i) => t.ligacoes.push({ ...modelo, id: 'lig:95' + i, a: 'host:' + a, b: 'host:' + b, porta_a: null, porta_b: null, camada }));
        return t;
    };
    const cy = cytoscape({ headless: true });
    aplicar(cy, rede([]), {}, [POP]);
    assert.deepEqual(['950', '951', '952', '953'].map((n) => emMolduras(cy, 'host:' + n)), Array(4).fill([SEM_NADA]));
    // O 950 ganha um cabo com um host sem mapa, e o 951 uma VPN com o 952: os três saem da moldura. O 953 fica.
    aplicar(cy, rede([['950', '105', 'fisica'], ['951', '952', 'internet']]), {}, [POP]);
    assert.deepEqual(['950', '951', '952', '953'].map((n) => emMolduras(cy, 'host:' + n)), [[], [], [], [SEM_NADA]]);
    assert.deepEqual(['950', '951', '952', '953'].map((n) => posicoes(cy)['host:' + n][2]), ['ilha:host:105', 'ilha:host:951', 'ilha:host:951', '']);
    assert.deepEqual(sobrepostos(cy), [0, 0]);
    cy.destroy();
});

/**
 * Quantas vezes uma linha entra no lugar de um host que não é ponta dela, em um bairro que não é o das pontas, ou no nome de um: zero.
 * Com o estilo, vale a linha que o Cytoscape traça, e a que ele não consegue traçar conta também.
 */
function passagens(cy) {
    const linhas = cy.styleEnabled() ? tracado(cy) : null;
    const lugar = cy.nodes('[nivel = "no"], [nivel = "bairro"]').map((n) => ({ id: n.id(), bairro: n.data('nivel') === 'bairro', ...borda(n) }));
    // O trecho p→q entra na caixa? Corta-se a reta em pedaços menores que a menor ficha.
    const entra = ([x1, y1], [x2, y2], c) => {
        const n = Math.ceil(Math.hypot(x2 - x1, y2 - y1) / 5) || 1;
        return Array.from({ length: n + 1 }, (_, i) => [x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n]).some(([x, y]) => x > c.x1 && x < c.x2 && y > c.y1 && y < c.y2);
    };
    return cy.edges('[!rascunho]').reduce((soma, e) => {
        const { a, b, rota } = e.data(), [p, q] = [a, b].map((id) => cy.getElementById(id));
        const { pontos, some } = linhas ? linhas.get(e.id()) : { pontos: [[p.position('x'), p.position('y')], ...(rota || []), [q.position('x'), q.position('y')]] };
        if (some) return soma + 1;
        const daPonta = (c) => c.id === a || c.id === b || (c.bairro && [p, q].some((n) => seTocam(borda(n), c)));
        // Do bairro das pontas conta o nome, no alto: a letra vai até 14 px a cada 160 de largura (estilo.js).
        const nomes = lugar.filter((c) => c.bairro && daPonta(c)).map((c) => {
            const l = c.x2 - c.x1, meio = Math.min(l, 0.6 * 14 * l / 160 * cy.getElementById(c.id).data('rotulo').length) / 2;
            return { x1: (c.x1 + c.x2) / 2 - meio, x2: (c.x1 + c.x2) / 2 + meio, y1: c.y1 + 3 * l / 160, y2: c.y1 + 17 * l / 160 };
        });
        return soma + lugar.filter((c) => !daPonta(c)).concat(nomes).filter((c) => pontos.some((v, i) => i && entra(pontos[i - 1], v, c))).length;
    }, 0);
}

test('RF-18: nenhuma linha passa por cima de um equipamento: ela contorna, e quem é arrastado refaz o caminho', (teste) => {
    const POP = { id: 'zabbix:1', nome: 'POP', hosts: ['101', '104', '111', '112'] }, TORRE = { id: 'zabbix:2', nome: 'TORRE', hosts: ['102', '103'] };
    // Uma malha de 60 hosts, cada um ligado a três outros, e um centro ligado a vinte: sem contorno, as retas se atropelam.
    const malha = () => {
        const t = resposta(), modelo = t.ligacoes.find((l) => l.camada === 'fisica');
        t.nos = Array.from({ length: 60 }, (_, i) => ({ id: 'host:' + (4000 + i), tipo: 'host', nome: 'FICTICIO-' + i, estado: 'vivo', portas: [] }));
        const pares = new Set();
        for (let i = 0; i < 60; i++) [(i + 1) % 60, (i * 7 + 3) % 60, i % 3 ? null : 0].forEach((j) => { if (j !== null && j !== i) pares.add([i, j].sort((x, y) => x - y).join(' ')); });
        // Uma em cada quatro é dobrada: duas ligações entre os mesmos dois.
        t.ligacoes = [...pares].flatMap((par, k) => (k % 4 ? [par] : [par, par])).map((par, k) => {
            const [i, j] = par.split(' ');
            return { ...modelo, id: 'lig:' + String(k).padStart(12, '0'), a: 'host:' + (4000 + Number(i)), b: 'host:' + (4000 + Number(j)), porta_a: null, porta_b: null };
        });
        return t;
    };
    const bairro = (nome, de, ate) => ({ id: 'zabbix:' + de, nome, hosts: Array.from({ length: ate - de }, (_, i) => String(4000 + de + i)) });
    const cy = comEstilo(teste);
    const TRES = [bairro('NORTE', 0, 20), bairro('SUL', 20, 40), bairro('LESTE', 40, 50)];
    [[resposta()], [resposta(), [POP, TORRE]], [resposta(), []], [malha(), TRES], [malha()], [malha(), []]].forEach(([t, mapas], i) => {
        cy.elements().remove();
        aplicar(cy, t, {}, mapas);
        assert.deepEqual([i, passagens(cy), sobrepostos(cy)], [i, 0, [0, 0]]);
        // Entre dois hosts, e entre dois bairros, sobra uma rua por onde a linha passa sem encostar em nenhum.
        const perto = (seletor) => cy.nodes(seletor).map((n) => { const c = borda(n); return { x1: c.x1 - 6, x2: c.x2 + 6, y1: c.y1 - 6, y2: c.y2 + 6 }; });
        ['[nivel = "no"]', '[nivel = "bairro"]'].forEach((qual) => perto(qual).forEach((p, k, lista) => assert.ok(!lista.slice(k + 1).some((q) => seTocam(p, q)), qual)));
    });
    // Na malha, muitas contornam, e o estilo põe as dobras exatamente onde o caminho manda.
    const tortas = cy.edges('[?rota]');
    assert.ok(tortas.length > 10, String(tortas.length));
    tortas.forEach((e) => {
        const p = e.source().position(), q = e.target().position(), dx = q.x - p.x, dy = q.y - p.y, c = Math.hypot(dx, dy);
        const [w, d] = ['segment-weights', 'segment-distances'].map((k) => [].concat(e.pstyle(k).pfValue ?? e.pstyle(k).value));
        assert.equal(e.style('curve-style'), 'segments');
        // Como o Cytoscape faz o ponto: na reta entre as pontas, e dali para o lado.
        w.forEach((peso, i) => {
            const [x, y] = [p.x + dx * peso - dy / c * d[i], p.y + dy * peso + dx / c * d[i]], [rx, ry] = e.data('rota')[i];
            assert.ok(Math.abs(x - rx) < 0.5 && Math.abs(y - ry) < 0.5, `${x},${y} em vez de ${rx},${ry}`);
        });
    });
    // A mesma rede em outra ordem dá os mesmos caminhos; o ciclo sem mudança não refaz nenhum.
    const caminhos = (c) => Object.fromEntries(c.edges().map((e) => [e.id(), e.data('rota') || null]));
    const outra = cytoscape({ headless: true }), igual = cytoscape({ headless: true }), embaralhada = malha();
    embaralhada.nos.reverse();
    embaralhada.ligacoes.reverse();
    aplicar(outra, embaralhada, {}, []);
    aplicar(igual, malha(), {}, []);
    assert.deepEqual(caminhos(outra), caminhos(igual));
    igual.destroy();
    // E a rede que chega aos poucos dá os mesmos caminhos da que se abre de uma vez: as duas do mesmo par não trocam de lado.
    const [poucos, juntos] = [0, 1].map(() => cytoscape({ headless: true })), parte = malha();
    parte.ligacoes = parte.ligacoes.filter((_, k) => k % 5);
    aplicar(poucos, parte, posicoes(outra), []);
    aplicar(poucos, malha(), {}, []);
    aplicar(juntos, malha(), posicoes(outra), []);
    assert.deepEqual(caminhos(poucos), caminhos(juntos));
    [poucos, juntos].forEach((c) => c.destroy());
    const antes = tortas[0].data('rota');
    aplicar(cy, malha(), {}, []);
    assert.equal(tortas[0].data('rota'), antes);
    // De perto a ligação sai da porta, que no último nível tem as VLANs dentro, ou do meio da caixa, se a porta não é conhecida.
    const comPortas = malha(), perto = comEstilo(teste);
    comPortas.nos.forEach((n) => { n.portas = ['ether1', 'ether2'].map((nome, k) => ({ nome, estado: 'up', vlans: [{ interface: nome + '.10', id: 10 + k, estado: 'up' }] })); });
    comPortas.ligacoes.forEach((l, k) => Object.assign(l, k % 3 ? { porta_a: 'ether1', porta_b: 'ether2' } : {}));
    aplicar(perto, comPortas, {}, []);
    const fechadas = caminhos(perto);
    [1.5, 3].forEach((zoom) => {
        perto.zoom(zoom);
        detalhar(perto, TUDO);
        assert.deepEqual([perto.nodes('[nivel = "no"]:parent').length, passagens(perto)], [60, 0], String(zoom));
        // Nem o nome do host de onde ela sai, em cima da caixa das portas.
        const tracos = tracado(perto), riscadas = perto.edges().filter((e) => [e.data('a'), e.data('b')].some((id) => {
            const h = perto.getElementById(id), c = borda(h), meio = (c.x1 + c.x2) / 2, l = h.data('lc') / 2;
            return tracos.get(e.id()).pontos.some(([x, y], k, v) => k && Array.from({ length: 200 }, (_, i) => [v[k - 1][0] + (x - v[k - 1][0]) * i / 199, v[k - 1][1] + (y - v[k - 1][1]) * i / 199])
                .some(([u, w]) => Math.abs(u - meio) < l && w > c.y1 && w < c.y1 + h.data('titulo') - 1));
        }));
        assert.equal(riscadas.length, 0, String(zoom));
        // As portas, que saem e entram com o mesmo id a cada nível, têm todas o tamanho delas.
        assert.deepEqual([...new Set(perto.nodes('[nivel = "porta"]').map((x) => Math.round(x.outerWidth() - x.data('l'))))], [1], String(zoom));
    });
    perto.zoom(1);
    detalhar(perto, TUDO);
    assert.deepEqual(Object.values(fechadas).filter(Boolean).length > 3 && caminhos(perto), fechadas);
    // A pessoa arrasta um host para o meio das linhas dos outros: elas passam a contorná-lo.
    const alvo = outra.getElementById('host:4001'), linha = outra.edges().filter((e) => !e.connectedNodes().contains(alvo) && !e.data('rota'))[0];
    const [p, q] = [linha.source().position(), linha.target().position()];
    alvo.position({ x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 });
    assert.ok(passagens(outra) > 0);
    soltar(outra, alvo);
    contornar(outra);
    assert.deepEqual([passagens(outra), sobrepostos(outra)], [0, [0, 0]]);
    // E a linha que não precisa mais contornar volta a ser reta também no estilo, e não só no dado.
    cy.nodes().forEach((n, i) => n.position({ x: (i % 8) * 4000, y: Math.floor(i / 8) * 3000 + (i % 8) * 370 }));
    contornar(cy);
    assert.ok(tortas.some((e) => !e.data('rota')));
    cy.edges().forEach((e) => assert.equal(e.style('curve-style'), e.data('rota') ? 'segments' : (e.data('leque') ? 'unbundled-bezier' : 'straight'), e.id()));
    outra.destroy();
});

test('RF-18: o caminho vale para o organograma arrastado, para as várias ligações do mesmo par e para a porta aberta', (teste) => {
    const novo = () => comEstilo(teste);
    const base = resposta(), cabo = base.ligacoes.find((l) => l.camada === 'fisica'), gerencia = base.ligacoes.find((l) => l.camada === 'internet');
    const host = (n, portas = []) => ({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas });
    const liga = (n, a, b, mais = {}) => ({ ...cabo, id: 'lig:' + String(n).padStart(12, '0'), a: 'host:' + a, b: 'host:' + b, porta_a: null, porta_b: null, ...mais });
    const rede = (nos, ligacoes) => ({ ...base, nos, ligacoes });
    const em = (cy, lugares) => { Object.entries(lugares).forEach(([n, [x, y]]) => cy.getElementById(n.includes(':') ? n : 'host:' + n).position({ x, y })); contornar(cy); };

    // Um host do organograma, levado para longe por cima dos outros: a linha dele, que subiria reta, contorna. De volta, sobe pelo vão.
    const proxy = base.nos.find((n) => n.id === 'proxy:1'), so = Array.from({ length: 24 }, (_, i) => 3000 + i);
    const org = novo();
    aplicar(org, rede([proxy, ...so.map((n) => host(n))], so.map((n) => ({ ...gerencia, id: 'lig:' + String(n).padStart(12, '0'), a: 'host:' + n, b: 'proxy:1' }))), {}, []);
    const solto = org.getElementById('host:3000'), linha = solto.connectedEdges()[0], casa = { ...solto.position() }, longe = org.nodes('[tipo = "host"]').max((h) => h.position('y')).ele;
    solto.position({ x: longe.position('x') + (linha.data('barra') === 'leftward' ? 50 : -50), y: longe.position('y') + 90 });   // o vão dele cai em cima da coluna
    contornar(org);
    const peloVao = () => { const [[x1], [x2]] = linha.data('rota'); return linha.data('rota').length === 2 && x1 === x2; };
    assert.deepEqual([peloVao(), passagens(org)], [false, 0]);
    solto.position(casa);
    contornar(org);
    assert.deepEqual([peloVao(), passagens(org)], [true, 0]);

    // Quatro ligações entre os mesmos dois abrem em leque: quem está perto da reta, sem estar nela, também não fica debaixo.
    const feixe = novo();
    aplicar(feixe, rede([host(1), host(2), host(3)], [1, 2, 3, 4].map((n) => liga(n, 1, 2))));
    em(feixe, { 1: [0, 0], 2: [900, 0], 3: [450, 40] });
    assert.deepEqual([...new Set(feixe.edges().map((e) => e.style('curve-style')))], ['segments']);
    assert.equal(passagens(feixe), 0);
    em(feixe, { 1: [0, 0], 2: [900, 0], 3: [450, 400] });
    const meio = (c) => c.edges().map((e) => [e.id(), tracado(c).get(e.id()).pontos[20].map(Math.round).join()]).sort();
    assert.deepEqual(meio(feixe).map(([, onde]) => onde), ['450,-30', '450,-10', '450,10', '450,30']);   // na ordem dos ids
    // A ordem em que chegam não troca os lados, nem a que vem ao contrário; e o traço grosso do epicentro, de longe, não abre a curva.
    const aosPoucos = novo(), mesmas = [1, 2, 3, 4].map((n) => liga(n, 1, 2)), virada = { ...mesmas[0], a: 'host:2', b: 'host:1', epicentro: true };
    aplicar(aosPoucos, rede([host(1), host(2), host(3)], [mesmas[3], mesmas[1]]));
    aplicar(aosPoucos, rede([host(1), host(2), host(3)], [virada, ...mesmas.slice(1)]));
    em(aosPoucos, { 1: [0, 0], 2: [900, 0], 3: [450, 400] });
    assert.deepEqual(meio(aosPoucos), meio(feixe));
    em(aosPoucos, { 2: [260, 0], 3: [130, 90] });
    aosPoucos.zoom(0.03);
    detalhar(aosPoucos, TUDO);
    assert.equal(passagens(aosPoucos), 0);

    // O rótulo fica no meio da linha: o número de pontos é par, e o trecho do meio é o mais comprido.
    const uma = novo();
    aplicar(uma, rede([host(1), host(2), host(3)], [liga(1, 1, 2)]));
    [[[0, 0], [900, 0], [250, 10]], [[0, 0], [900, 300], [700, 230]]].forEach(([a, b, c]) => {
        em(uma, { 1: a, 2: b, 3: c });
        const rota = uma.edges()[0].data('rota'), pontos = [a, ...rota, b], mede = pontos.slice(1).map(([x, y], i) => Math.hypot(x - pontos[i][0], y - pontos[i][1]));
        assert.ok(rota.length % 2 === 0 && mede[rota.length / 2] >= Math.max(...mede) - 1, JSON.stringify(rota));
        // E a linha vai até o meio da ficha: a dobra que cair dentro dela, de longe, não a faz sumir.
        assert.deepEqual(['source-endpoint', 'target-endpoint'].map((k) => uma.edges()[0].style(k)), ['inside-to-node', 'inside-to-node']);
    });

    // De perto a ligação sai da porta, e o caminho é o dela; de longe, volta o do host. A aresta provisória da conversa não refaz nenhum.
    const porta = (nome) => ({ nome, estado: 'up', vlans: [] }), oito = Array.from({ length: 8 }, (_, i) => porta('ether' + i));
    const t = rede([host(1, oito), host(2, oito), host(3)], [liga(1, 1, 2, { porta_a: 'ether0', porta_b: 'ether7' })]), perto = novo();
    aplicar(perto, t);
    em(perto, { 1: [0, 0], 2: [900, 0], 3: [450, 0] });
    const e = perto.edges()[0], fechada = JSON.stringify(e.data('rota'));
    perto.zoom(1.5);
    detalhar(perto, TUDO);
    assert.notEqual(JSON.stringify(e.data('rota')), fechada);
    perto.zoom(1);
    detalhar(perto, TUDO);
    assert.equal(JSON.stringify(e.data('rota')), fechada);
    const rota = e.data('rota');
    perto.add({ group: 'edges', data: { id: 'rascunho|0|0', source: 'host:1', target: 'host:3', a: 'host:1', b: 'host:3', rascunho: true, rotulo: '' } });
    aplicar(perto, t);
    assert.equal(e.data('rota'), rota);
});

test('RF-18: a linha comprida atravessa mil hosts por etapas, e a de fora dá a volta no organograma', (teste) => {
    const base = resposta(), cabo = base.ligacoes.find((l) => l.camada === 'fisica'), gerencia = base.ligacoes.find((l) => l.camada === 'internet');
    const proxy = base.nos.find((n) => n.id === 'proxy:1'), host = (n) => ({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: [] });
    const liga = (n, a, b, modelo = cabo) => ({ ...modelo, id: 'lig:' + String(n).padStart(12, '0'), a, b: 'host:' + b, porta_a: null, porta_b: null });

    // Uma grade de 40 por 25, com uma rua entre os hosts, e trinta linhas de uma beira à outra.
    const mil = Array.from({ length: 1000 }, (_, i) => host(1000 + i)), cy = comEstilo(teste);
    const cruzam = Array.from({ length: 30 }, (_, i) => liga(i, 'host:' + (1000 + i), 1999 - ((i * 7) % 40)));
    const lugares = Object.fromEntries(mil.map((n, i) => [n.id, [(i % 40) * 200, Math.floor(i / 40) * 60]]));
    aplicar(cy, { ...base, nos: mil, ligacoes: cruzam }, lugares);
    assert.deepEqual([passagens(cy), cy.edges('[?rota]').length], [0, 30]);
    // Onde há pouca gente, as etapas não deixam dobra a mais: duas bastam para passar pelo mesmo lado dos dois que estão no caminho. As
    // caixas ficam na beira das quadras, dos dois lados do zero, e uma marca cai em cima da segunda.
    const poucas = [[-1200, 0], [800, 5], [2400, -400]].map(([x, y]) => ({ x, y, l: 160, a: 36 })), p = { x: -4000, y: 0 }, q = { x: 4000, y: 0 };
    const rota = porEtapas(p, q, porQuadras(poucas), { linha: 1e6 });
    assert.equal(rota.length, 2, JSON.stringify(rota));

    // Um proxy com 40 hosts em colunas, e uma linha que passaria pelo meio delas: a volta é por fora, sem entrar no retângulo.
    const org = comEstilo(teste), so = Array.from({ length: 40 }, (_, i) => host(3000 + i));
    const t = { ...base, nos: [proxy, ...so, host(1), host(2)], ligacoes: [...so.map((n, i) => ({ ...gerencia, id: 'lig:' + String(3000 + i).padStart(12, '0'), a: n.id, b: 'proxy:1' })), liga(1, 'host:1', 2)] };
    aplicar(org, t, {});
    const caixas = org.nodes('[id ^= "host:3"]').map(borda), r = { x1: Math.min(...caixas.map((c) => c.x1)), x2: Math.max(...caixas.map((c) => c.x2)), y1: Math.min(...caixas.map((c) => c.y1)), y2: Math.max(...caixas.map((c) => c.y2)) };
    org.getElementById('host:1').position({ x: r.x1 - 400, y: (r.y1 + r.y2) / 2 });
    org.getElementById('host:2').position({ x: r.x2 + 400, y: (r.y1 + r.y2) / 2 + 30 });
    contornar(org);
    const fora = org.getElementById('lig:000000000001').data('rota');
    assert.ok(fora.length >= 2 && fora.every(([x, y]) => x < r.x1 || x > r.x2 || y < r.y1 || y > r.y2), JSON.stringify(fora));
    assert.equal(passagens(org), 0);
    // De cima para baixo, rente à primeira coluna: passa por fora do tronco dela, e não entre ele e os hosts.
    org.getElementById('host:1').position({ x: r.x1 - 60, y: r.y1 - 300 });
    org.getElementById('host:2').position({ x: r.x1 + 30, y: r.y2 + 300 });
    contornar(org);
    const desce = org.getElementById('lig:000000000001').data('rota');
    assert.ok(desce.length >= 2 && desce.every(([x]) => x < r.x1 - 14), JSON.stringify([desce, r.x1]));
    // A pessoa leva um deles para longe: o retângulo pegaria meio mapa, e a linha que o atravessa não tem o que contornar.
    const longe = org.getElementById('host:3000'), casa = { ...longe.position() };
    longe.position({ x: r.x2 + 4000, y: r.y2 + 3000 });
    [['host:1', r.y1 - 400], ['host:2', r.y2 + 3400]].forEach(([id, y]) => org.getElementById(id).position({ x: r.x2 + 2000, y }));
    contornar(org);
    assert.deepEqual([org.getElementById('lig:000000000001').data('rota') || null, passagens(org)], [null, 0]);
    longe.position(casa);
    contornar(org);

    // Um deles ganha um cabo: fica onde está, e a gerência dele continua subindo pelo vão.
    const quem = org.getElementById('host:3020'), onde = { ...quem.position() };
    aplicar(org, { ...t, ligacoes: [...t.ligacoes, liga(2, 'host:3020', 1)] }, posicoes(org));
    const sobe = quem.connectedEdges('[camada = "internet"]')[0].data('rota');
    assert.deepEqual([quem.position(), sobe.length, sobe[0][0] === sobe[1][0], passagens(org)], [onde, 2, true, 0]);
});

test('RF-03: o proxy que chega com os hosts dele traz o organograma pronto, e quem chega depois não vai atrás de quem a pessoa levou para longe', () => {
    const base = resposta(), gerencia = base.ligacoes.find((l) => l.camada === 'internet'), proxy = base.nos.find((n) => n.id === 'proxy:1');
    const com = (n) => ({ ...base, nos: base.nos.concat({ ...proxy, id: 'proxy:9', nome: 'proxy-novo' }, Array.from({ length: n }, (_, i) => ({ id: 'host:' + (3000 + i), tipo: 'host', nome: 'FICTICIO-' + i, estado: 'vivo', portas: [] }))),
        ligacoes: base.ligacoes.concat(Array.from({ length: n }, (_, i) => ({ ...gerencia, id: 'lig:' + String(3000 + i).padStart(12, '0'), a: 'host:' + (3000 + i), b: 'proxy:9' }))) });
    // A rede já é maior que o lote que chega: só ele ganha lugar.
    const cy = cytoscape({ headless: true }), extra = Array.from({ length: 40 }, (_, i) => ({ id: 'host:' + (7000 + i), tipo: 'host', nome: 'OUTRO-' + i, estado: 'vivo', portas: [] }));
    const rede = (n) => { const t = n ? com(n) : base; return { ...t, nos: t.nos.concat(extra) }; };
    aplicar(cy, rede(0), {});
    const antes = posicoes(cy);
    assert.equal(aplicar(cy, rede(20), {}), 21);
    const dele = () => cy.nodes('[id ^= "host:3"]'), leitor = cy.getElementById('proxy:9');
    assert.deepEqual([quemMoveu(antes, posicoes(cy)), passagens(cy), sobrepostos(cy)], [[], 0, [0, 0]]);
    assert.ok(dele().every((h) => h.position('y') > leitor.position('y')) && cy.edges('[?barra][b = "proxy:9"]').length === 20);
    // A pessoa leva um deles para longe, para cima: os próximos vão para o pé das colunas, e não para baixo dele.
    cy.getElementById('host:3003').position({ x: leitor.position('x') - 4000, y: leitor.position('y') - 900 });
    aplicar(cy, rede(24), posicoes(cy));
    [3020, 3021, 3022, 3023].forEach((n) => assert.ok(Math.abs(cy.getElementById('host:' + n).position('x') - leitor.position('x')) < 1500, String(n)));
    assert.deepEqual([passagens(cy), sobrepostos(cy)], [0, [0, 0]]);
    cy.destroy();
});

test('RF-18: a moldura esticada por cima de outra, o host na beira dela e o mapa apagado não deixam linha velha nem por cima de ninguém', (teste) => {
    const base = resposta(), cabo = base.ligacoes.find((l) => l.camada === 'fisica'), host = (n) => ({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: [] });
    const liga = (n, a, b) => ({ ...cabo, id: 'lig:' + String(n).padStart(12, '0'), a: 'host:' + a, b: 'host:' + b, porta_a: null, porta_b: null });
    const A = { id: 'zabbix:1', nome: 'A', hosts: ['1', '2', '3'] }, B = { id: 'zabbix:2', nome: 'B', hosts: ['5', '6', '7'] };
    const t = { ...base, nos: Array.from({ length: 12 }, (_, i) => host(1 + i)), ligacoes: [liga(1, 5, 12), liga(2, 1, 2), liga(3, 8, 9), liga(4, 4, 11), liga(5, 10, 12)] };
    const lugares = { 1: [0, 0], 2: [0, 100], 3: [0, 200], 5: [700, 0], 6: [700, 100], 7: [700, 200], 8: [1100, 0], 9: [1400, 0], 10: [1700, 0], 12: [2000, 0], 4: [-600, 100], 11: [1300, 100] };
    const grupo = (n) => ([1, 2, 3].includes(n) ? A.id : ([5, 6, 7].includes(n) ? B.id : 'ilha:host:' + { 4: 11, 8: 8, 9: 8, 10: 10, 11: 11, 12: 10 }[n]));
    const cy = comEstilo(teste);
    aplicar(cy, t, Object.fromEntries(Object.entries(lugares).map(([n, p]) => ['host:' + n, [...p, grupo(Number(n))]])), [A, B]);
    assert.equal(passagens(cy), 0);
    const solta = (n, x, y) => { cy.getElementById('host:' + n).position({ x, y }); soltar(cy, cy.getElementById('host:' + n)); demarcar(cy, [A, B]); contornar(cy); };
    // O 1, do A, vai para a direita do B: a moldura do A cobre o B. O 5 fica dentro das duas, e a linha dele ainda acha caminho.
    solta(1, 880, 50);
    assert.equal(passagens(cy), 0);
    solta(1, 0, 0);
    // Um host sem mapa na beira do B, metade para fora: quem contorna o B contorna também a metade dele. E a linha dele, que começa
    // rente à moldura, por fora, acha saída: o 9 está na reta entre ele e o 12.
    const m = cy.nodes('[nivel = "bairro"][rotulo = "B"]')[0], beira = m.position('x') + m.data('l') / 2;
    cy.getElementById('host:9').position({ x: 1400, y: 26 });
    solta(10, beira + 3, 50);
    assert.deepEqual([cy.getElementById('host:10').position('x'), passagens(cy)], [beira + 3, 0]);
    [-20, -3, 3, 20].forEach((d) => {
        solta(10, beira + d, 100);
        assert.equal(passagens(cy), 0, String(d));
        [-1, 1].forEach((lado) => { solta(10, m.position('x') + 60, m.position('y') + lado * m.data('a') / 2 + d); assert.equal(passagens(cy), 0, lado + ' ' + d); });
    });
    // O zoom só muda o traço da moldura: a leitura seguinte, igual, não refaz caminho nenhum.
    const contorna = cy.edges('[?rota]')[0], caminho = contorna.data('rota');
    cy.zoom(0.3);
    detalhar(cy, TUDO);
    aplicar(cy, t, {}, [A, B]);
    assert.equal(contorna.data('rota'), caminho);
    cy.zoom(1);
    detalhar(cy, TUDO);
    // E em cima do nome do A, no alto da moldura, com uma ligação que passaria por cima do 2 e do 3: ele acha por onde sair.
    const a = cy.nodes('[nivel = "bairro"][rotulo = "A"]')[0];
    cy.add({ data: { id: 'extra', source: 'host:10', target: 'host:4', a: 'host:10', b: 'host:4', camada: 'fisica', rotulo: '', corte_a: '', corte_b: '' } });
    cy.getElementById('host:4').position({ x: 0, y: 900 });
    solta(10, a.position('x'), a.position('y') - a.data('a') / 2 + 0.0575 * a.data('l'));
    assert.deepEqual([passagens(cy), cy.getElementById('extra').data('rota').length > 1], [2, true]);   // as duas são o nome em que nascem as linhas do 10
    cy.getElementById('extra').remove();
    cy.getElementById('host:4').position({ x: -600, y: 100 });
    solta(10, 1700, 0);
    // O mapa apagado: ninguém chega, sai nem muda de lugar, e a linha que contornava a moldura dele passa a contornar só os hosts.
    const caminhos = (c) => c.edges().map((e) => [e.id(), e.data('rota') || null]).sort(), antes = [posicoes(cy), caminhos(cy)], recarregada = comEstilo(teste);
    aplicar(cy, t, posicoes(cy), []);
    aplicar(recarregada, t, antes[0], []);
    assert.deepEqual([quemMoveu(antes[0], posicoes(cy)), caminhos(cy)], [[], caminhos(recarregada)]);
    assert.notDeepEqual(caminhos(cy), antes[1]);
});

test('RF-01: o host solto em cima de outro não vai parar em um mapa alheio, e quem sai de um mapa vai para perto do vizinho, também com as portas abertas', (teste) => {
    const base = resposta(), cabo = base.ligacoes.find((l) => l.camada === 'fisica'), porta = [{ nome: 'ether1', estado: 'up', vlans: [] }];
    const host = (n) => ({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: porta });
    const A = { id: 'zabbix:1', nome: 'A', hosts: ['1', '2', '3'] }, coluna = Array.from({ length: 13 }, (_, i) => 20 + i);
    const liga = (a, b) => ({ ...cabo, id: 'lig:' + a, a: 'host:' + a, b: 'host:' + b, porta_a: 'ether1', porta_b: 'ether1' });
    const t = { ...base, nos: [1, 2, 3, 9, 40, ...coluna].map(host), ligacoes: [liga(3, 9), liga(40, 20), ...coluna.slice(1).map((n) => liga(n, n - 1))] };
    const cy = comEstilo(teste), grupo = (n) => (n < 9 ? A.id : (n === 9 ? 'ilha:host:9' : 'ilha:host:20'));
    const lugares = { 1: [0, 0], 2: [0, 100], 3: [0, 200], 9: [5000, 0], 40: [0, 3000] };
    coluna.forEach((n, i) => { lugares[n] = [420, 100 + (i - 6) * 90]; });
    aplicar(cy, t, Object.fromEntries(Object.entries(lugares).map(([n, p]) => ['host:' + n, [...p, grupo(Number(n))]])), [A]);
    // Uma coluna encostada na moldura do A: dos dois lugares livres mais perto, um cairia nela.
    const moldura = () => borda(cy.nodes('[nivel = "bairro"]')[0]), solto = cy.getElementById('host:40');
    assert.ok(!seTocam(borda(cy.getElementById('host:26')), moldura()));
    solto.position({ x: 420, y: 100 });
    soltar(cy, solto);
    assert.deepEqual([seTocam(borda(solto), moldura()), sobrepostos(cy)[0]], [false, 0]);
    // O 3 deixa de ser do A, e a moldura ainda o cobriria: ele vai para perto do 9, com quem se liga pela porta.
    cy.zoom(1.5);
    detalhar(cy, TUDO);
    assert.ok(cy.getElementById('host:3').isParent());
    aplicar(cy, t, {}, [{ ...A, hosts: ['1', '2'] }]);
    const [x, y] = posicoes(cy)['host:3'];
    assert.ok(Math.hypot(x - 5000, y) < 600, x + ',' + y);
});

test('RF-18: toda linha é desenhada, e a página aberta tem os caminhos da recarregada', (teste) => {
    const base = resposta(), cabo = base.ligacoes.find((l) => l.camada === 'fisica'), gerencia = base.ligacoes.find((l) => l.camada === 'internet'), proxy = base.nos.find((n) => n.id === 'proxy:1');
    const host = (n, portas = 0, estado = 'up') => ({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: Array.from({ length: portas }, (_, k) => ({ nome: 'ether' + k, estado, vlans: [] })) });
    const liga = (n, a, b, mais = {}) => ({ ...cabo, id: 'lig:' + n, a: 'host:' + a, b: 'host:' + b, porta_a: null, porta_b: null, ...mais });
    const caminhos = (c) => c.edges().map((e) => [e.id(), e.data('rota') || null, e.data('leque') || null]).sort();
    const igualRecarregada = (c, t, quando) => {
        const outra = comEstilo(teste);
        aplicar(outra, t, posicoes(c));
        outra.zoom(c.zoom());
        detalhar(outra, TUDO);
        detalhar(c, TUDO);
        assert.deepEqual(caminhos(c), caminhos(outra), quando);
    };

    // Um host solto no vão de fora de uma coluna do organograma: as linhas dela saem pelo outro lado, e sobem bem na vertical do proxy.
    [8, 12, 40].forEach((n) => {
        const org = comEstilo(teste), so = Array.from({ length: n }, (_, i) => host(3000 + i));
        aplicar(org, { ...base, nos: [proxy, ...so], ligacoes: so.map((h, i) => ({ ...gerencia, id: 'lig:' + (3000 + i), a: h.id, b: 'proxy:1' })) }, {});
        const coluna = org.edges('[barra = "leftward"]').sources(), x = Math.min(...coluna.map((h) => borda(h).x1)), topo = Math.min(...coluna.map((h) => borda(h).y1));
        const solto = org.edges('[barra = "rightward"]').sources()[0];
        solto.position({ x, y: topo - 30 });
        contornar(org);
        assert.equal(passagens(org), 0, String(n));
    });

    // Duas ligações sem porta conhecida, entre um host cheio de portas e o vizinho pequeno ao lado. Fechado, abrem em leque; aberto, a
    // curva ficaria dentro da caixa: vão lado a lado, da borda dele, sem uma por cima da outra.
    const rede = (portas, mais = [{}, {}]) => ({ ...base, nos: [host(1, portas), host(2), host(3)], ligacoes: mais.map((m, i) => liga(i, 1, 2, m)) });
    [1, 8, 24].forEach((portas) => {
        const cy = comEstilo(teste);
        aplicar(cy, rede(portas), { 'host:1': [0, 0], 'host:2': [elementos(rede(portas))[0].data.l / 2 + 100, 0], 'host:3': [0, 3000] });
        assert.deepEqual([passagens(cy), cy.edges('[?leque]').length], [0, 2]);
        cy.zoom(1.5);
        detalhar(cy, TUDO);
        const [p, q] = [...tracado(cy).values()].map((l) => l.pontos), de = cy.getElementById('host:1');
        assert.deepEqual([passagens(cy), cy.edges('[?rota]').length, de.isParent()], [0, 2, true]);
        assert.ok(Math.hypot(p[1][0] - q[1][0], p[1][1] - q[1][1]) > 3 && Math.abs(p[0][0] - de.data('l') / 2) < 1, JSON.stringify([p, q]));
        // O agente descobre a porta de uma delas: a outra fica sozinha, e volta a ser reta.
        const sabe = rede(portas, [{ porta_a: 'ether0' }, {}]);
        aplicar(cy, sabe, posicoes(cy));
        igualRecarregada(cy, sabe, 'porta conhecida');
        assert.equal(cy.getElementById('lig:1').data('rota') || null, null);
    });

    // Alguém no caminho: oito ligações do mesmo par contornam uma ao lado da outra, também as que vêm ao contrário e a que sai da porta.
    const oito = Array.from({ length: 8 }, (_, i) => (i % 2 ? liga(i, 2, 1) : liga(i, 1, 2, i ? {} : { porta_a: 'ether0' }))), juntas = comEstilo(teste);
    const cheia = (ligacoes) => ({ ...base, nos: [host(1, 3), host(2), host(3)], ligacoes });
    aplicar(juntas, cheia(oito), { 'host:1': [0, 0], 'host:2': [1200, 0], 'host:3': [600, 0] });
    [1, 1.5].forEach((zoom) => {
        juntas.zoom(zoom);
        detalhar(juntas, TUDO);
        const linhas = [...tracado(juntas).values()].map((l) => l.pontos), alto = linhas.map((l) => Math.round(l.map(([, y]) => y).reduce((m, y) => (Math.abs(y) > Math.abs(m) ? y : m)) * 10));
        assert.deepEqual([passagens(juntas), new Set(alto).size, juntas.edges('[?rota]').length], [0, 8, 8], zoom + ': ' + alto);
    });
    // Ficam duas, e depois uma, sem ninguém no caminho: o leque se desfaz.
    juntas.zoom(1);
    juntas.getElementById('host:3').position({ x: 600, y: 900 });
    [[2, 2, 'unbundled-bezier'], [1, 0, 'straight']].forEach(([n, leques, estilo]) => {
        aplicar(juntas, cheia(oito.slice(-n)), posicoes(juntas));
        detalhar(juntas, TUDO);
        assert.deepEqual([juntas.edges('[?leque]').length, juntas.edges()[0].style('curve-style')], [leques, estilo]);
    });

    // O host do meio tem seis portas caídas, e a linha dá a volta nelas; elas voltam, ele encolhe, e a linha volta a ser reta.
    const meio = (portas) => ({ ...base, nos: [host(1), host(2), host(3, portas, 'down')], ligacoes: [liga(1, 1, 2)] }), cy = comEstilo(teste);
    aplicar(cy, meio(6), { 'host:1': [0, 0], 'host:2': [900, 0], 'host:3': [450, 60] });
    assert.ok(cy.edges()[0].data('rota'));
    aplicar(cy, meio(0), posicoes(cy));
    igualRecarregada(cy, meio(0), 'encolheu');
    assert.equal(cy.edges()[0].data('rota') || null, null);
    // E caem de novo: ele cresce por cima da linha, sem tocar em ninguém. E, ao lado de uma linha que desce, crescer só na largura basta.
    assert.equal(aplicar(cy, meio(6), posicoes(cy)), 0);
    assert.deepEqual([!!cy.edges()[0].data('rota'), passagens(cy)], [true, 0]);
    aplicar(cy, meio(8), posicoes(cy));
    ['host:1', 'host:2'].forEach((id, k) => cy.getElementById(id).position({ x: 0, y: 1200 * k }));
    cy.getElementById('host:3').position({ x: cy.getElementById('host:3').data('l') / 2 + 20, y: 600 });
    contornar(cy);
    assert.equal(cy.edges()[0].data('rota') || null, null);
    aplicar(cy, meio(10), posicoes(cy));
    assert.deepEqual([!!cy.edges()[0].data('rota'), passagens(cy)], [true, 0]);
    aplicar(cy, meio(0), { 'host:1': [0, 0], 'host:2': [900, 0], 'host:3': [450, 60] });
    ['host:1', 'host:2', 'host:3'].forEach((id, k) => cy.getElementById(id).position([{ x: 0, y: 0 }, { x: 900, y: 0 }, { x: 450, y: 60 }][k]));
    contornar(cy);

    // A conversa propõe trocar a porta de uma ligação: a proposta vai ao lado, e a de verdade não entorta.
    cy.add({ group: 'edges', data: { id: 'rascunho|0|0', source: 'host:1', target: 'host:2', a: 'host:1', b: 'host:2', rascunho: true, rotulo: '', corte_a: '', corte_b: '' } });
    const [real, proposta] = ['lig:1', 'rascunho|0|0'].map((id) => tracado(cy).get(id).pontos);
    assert.ok(real.every(([, y]) => Math.abs(y) < 0.01) && proposta.some(([, y]) => Math.abs(y) > 5), JSON.stringify([real, proposta[20]]));
});

test('RF-05: o arranjo da pessoa em volta das molduras: quem está no vão de uma fica, e na recarga sai quem cresceu, e não o vizinho', (teste) => {
    const base = resposta(), cabo = base.ligacoes.find((l) => l.camada === 'fisica'), gerencia = base.ligacoes.find((l) => l.camada === 'internet'), proxy = base.nos.find((n) => n.id === 'proxy:1');
    const host = (n, portas = 0, estado = 'down') => ({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: Array.from({ length: portas }, (_, k) => ({ nome: 'ether' + k, estado, vlans: [] })) });
    const liga = (n, a, b, mais = {}) => ({ ...cabo, id: 'lig:' + n, a: 'host:' + a, b: 'host:' + b, porta_a: null, porta_b: null, ...mais });
    const A = { id: 'zabbix:1', nome: 'A', hosts: ['1', '2', '3', '4'] };
    // O 9, sem mapa, colocado pela pessoa no vão entre os quatro do A. Uma porta do 4 cai, a moldura cresce, e o 9 não sai de lá.
    const rede = (portas) => ({ ...base, nos: [host(1), host(2), host(3), host(4, portas), host(9), host(10)], ligacoes: [liga(1, 1, 2), liga(2, 9, 10)] });
    const lugares = { 'host:1': [0, 0, A.id], 'host:2': [900, 0, A.id], 'host:3': [0, 600, A.id], 'host:4': [900, 600, A.id], 'host:9': [450, 300, 'ilha:host:10'], 'host:10': [3000, 300, 'ilha:host:10'] };
    const cy = comEstilo(teste);
    aplicar(cy, rede(0), lugares, [A]);
    assert.deepEqual(emMolduras(cy, 'host:9'), ['A']);
    assert.equal(aplicar(cy, rede(3), {}, [A]), 0);
    assert.deepEqual([posicoes(cy)['host:9'].slice(0, 2), emMolduras(cy, 'host:9')], [[450, 300], ['A']]);

    // O 4 ganha seis portas com a página fechada, por cima do 5, que vem depois na ordem: na recarga quem sai é ele.
    ['5', '3x'].forEach((nome) => {
        const n = nome === '5' ? 5 : 35, outra = comEstilo(teste), vizinhos = { 'host:4': [0, 0], ['host:' + n]: [0, 60], 'host:1': [2000, 0] };
        assert.equal(aplicar(outra, { ...base, nos: [host(1), host(4, 6), host(n)], ligacoes: [liga(1, 1, 4)] }, vizinhos), 1);
        assert.deepEqual([posicoes(outra)['host:' + n].slice(0, 2), sobrepostos(outra)[0]], [[0, 60], 0]);
    });

    // Um host sem mapa com a ponta dentro da moldura do A, e o meio fora: a porta de dentro nasce em um lugar fechado, e a linha acha saída.
    const larga = { ...base, nos: [host(1), host(2), host(9, 10, 'up'), host(10), host(11)], ligacoes: [liga(1, 9, 10, { porta_a: 'ether0' })] }, D = { ...A, hosts: ['1', '2'] };
    const perto = comEstilo(teste);
    aplicar(perto, larga, { 'host:1': [0, 0, A.id], 'host:2': [0, 200, A.id], 'host:9': [3000, 100, 'ilha:host:10'], 'host:10': [900, 100, 'ilha:host:10'], 'host:11': [600, 100, ''] }, [D]);
    const direita = borda(perto.nodes('[rotulo = "A"]')[0]).x2;
    perto.getElementById('host:9').position({ x: direita + 40, y: 100 });
    perto.getElementById('host:11').position({ x: direita + 420, y: 76 });   // na reta entre a porta e o 10
    demarcar(perto, [D]);
    contornar(perto);
    perto.zoom(1.5);
    detalhar(perto, TUDO);
    assert.ok(perto.getElementById('host:9').isParent());
    assert.equal(passagens(perto.remove('[nivel = "bairro"]').cy()), 0);   // só hosts: a porta já nasce dentro da moldura

    // Dois organogramas que se encostam, porque a pessoa levou um host de um para junto do outro: a ordem de chegada não muda caminho.
    const dois = [proxy, { ...proxy, id: 'proxy:2', nome: 'proxy-dois' }], de = (q, n) => Array.from({ length: n }, (_, i) => host(q * 1000 + i));
    const t = { ...base, nos: [...dois, ...de(3, 16), ...de(4, 16), host(1), host(2)], ligacoes: [...[3, 4].flatMap((q, k) => de(q, 16).map((h) => ({ ...gerencia, id: `lig:${9 - q}-${h.id}`, a: h.id, b: dois[k].id }))), liga('meio', 1, 2)] };
    const viva = comEstilo(teste), recarregada = comEstilo(teste), caminhos = (c) => c.edges().map((e) => [e.id(), e.data('rota') || null]).sort();
    aplicar(viva, { ...t, ligacoes: t.ligacoes.filter((l) => !l.id.startsWith('lig:5')) }, {});
    aplicar(viva, t, posicoes(viva));
    const [r3, r4] = [3, 4].map((q) => viva.nodes(`[id ^= "host:${q}0"]`).map(borda)), x2 = Math.max(...r3.map((c) => c.x2)), y1 = Math.min(...r3.map((c) => c.y1));
    viva.nodes('[id ^= "host:40"], [id = "proxy:2"]').shift({ x: Math.round(x2 + 10 - Math.min(...r4.map((c) => c.x1))), y: Math.round(y1 - Math.min(...r4.map((c) => c.y1))) });
    viva.getElementById('host:1').position({ x: Math.min(...r3.map((c) => c.x1)) - 300, y: y1 + 100 });
    viva.getElementById('host:2').position({ x: x2 + 2600, y: y1 + 100 });
    demarcar(viva, []);
    contornar(viva);
    aplicar(recarregada, t, posicoes(viva));
    assert.deepEqual([caminhos(viva), passagens(viva)], [caminhos(recarregada), 0]);
});

test('RF-18: dois textos do estilo com o mesmo número no cache do Cytoscape não tiram as dobras da linha', (teste) => {
    const base = resposta(), cabo = base.ligacoes.find((l) => l.camada === 'fisica'), cy = comEstilo(teste);
    const nos = [1, 2, 3].map((n) => ({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: [] }));
    aplicar(cy, { ...base, nos, ligacoes: [{ ...cabo, id: 'lig:1', a: 'host:1', b: 'host:2', porta_a: null, porta_b: null }] }, { 'host:1': [0, 0], 'host:2': [900, 0], 'host:3': [450, 0] });
    const linha = cy.edges()[0], nome = linha.style('label'), meu = linha.pstyle('segment-distances').value.map((v) => v.toFixed(2)).join(' '), guarda = cy.style().propCache, quantas = () => [].concat(linha.pstyle('segment-distances').value).length;
    assert.deepEqual([quantas(), passagens(cy)], [linha.data('rota').length, 0]);
    // Nenhum texto nosso fica no cache, que nunca esvazia. A linha muda de caminho; e quando volta ao primeiro, o número do texto dele
    // já é o do rótulo de um host, ou o das dobras de outra linha: é o que acontece quando dois coincidem.
    const nossos = () => Object.keys(guarda).filter((k) => guarda[k] && guarda[k].name === 'segment-distances' && [].concat(guarda[k].value).length === quantas());
    const passa = (y) => { cy.getElementById('host:3').position({ x: 450, y }); contornar(cy); };
    assert.equal(nossos().length, 0);
    [{ name: 'label', value: 'FICTICIO-3', strValue: 'FICTICIO-3', bypass: false }, null].forEach((outro) => {
        passa(9);
        const certo = cy.style().parse('segment-distances', meu, true), [chave] = nossos();
        guarda[chave] = outro || { ...certo, value: certo.value.map((v) => v - 300), pfValue: certo.pfValue.map((v) => v - 300) };
        passa(0);
        assert.deepEqual([quantas(), linha.style('label'), passagens(cy)], [linha.data('rota').length, nome, 0]);
        const [, , [, y]] = tracado(cy).get('lig:1').pontos, [, [, devia]] = linha.data('rota');
        assert.ok(Math.abs(y - devia) < 0.5, y + ' em vez de ' + devia);
        delete guarda[chave];
    });
});

test('RF-18: o desenho procura lugar: em uma rede de provedor, as linhas quase não se cruzam, com bairros e sem', () => {
    // Seis núcleos em anel, cada um com quatro comutadores de cinco pontas, e seis ligações que cruzam a rede. Os ids não ajudam.
    const de = (i) => String(6000 + (i * 37) % 151), modelo = resposta().ligacoes.find((l) => l.camada === 'fisica');
    const faixa = (n, faz) => Array.from({ length: n }, (_, i) => faz(i));
    const pares = [...faixa(6, (i) => [i, (i + 1) % 6]), ...faixa(24, (i) => [Math.floor(i / 4), 6 + i]), ...faixa(120, (i) => [6 + Math.floor(i / 5), 30 + i]),
        ...faixa(6, (i) => [6 + i * 4, 6 + (i * 4 + 9) % 24])];
    const rede = (nome) => ({ ...resposta(), nos: faixa(150, (i) => ({ id: 'host:' + de(i), tipo: 'host', nome: nome + i, estado: 'vivo', portas: [] })),
        ligacoes: pares.map(([a, b], k) => ({ ...modelo, id: 'lig:' + String((k * 53) % 157).padStart(12, '0'), a: 'host:' + de(a), b: 'host:' + de(b), porta_a: null, porta_b: null })) });
    const pops = faixa(6, (i) => ({ id: 'zabbix:' + i, nome: 'POP-' + i, hosts: [i, ...faixa(4, (s) => [6 + i * 4 + s, ...faixa(5, (p) => 30 + (i * 4 + s) * 5 + p)]).flat()].map(de) }));
    const lado = (p, q, r) => Math.sign((q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x));
    const cruzamentos = (cy) => {
        const l = cy.edges().map((e) => ({ pontas: [e.data('a'), e.data('b')], p: e.source().position(), q: e.target().position() }));
        return l.reduce((soma, e, i) => soma + l.slice(i + 1).filter((f) => !f.pontas.some((x) => e.pontas.includes(x))
            && lado(e.p, e.q, f.p) !== lado(e.p, e.q, f.q) && lado(f.p, f.q, e.p) !== lado(f.p, f.q, e.q)).length, 0);
    };
    // Sem a busca são 35 e 103. Sem cada parte dela, um dos quatro passa do limite, que é justo: o cose muda de desenho com qualquer
    // mudança no tamanho do host, e aí o limite se mede de novo.
    [['FICTICIO-', 19, 20], ['FICTICIO-EQUIPAMENTO-', 16, 24]].forEach(([nome, sem, com]) => [undefined, pops].forEach((mapas) => {
        const cy = cytoscape({ headless: true });
        aplicar(cy, rede(nome), {}, mapas);
        assert.ok(cruzamentos(cy) <= (mapas ? com : sem), `${nome} ${mapas ? 'com' : 'sem'} bairros: ${cruzamentos(cy)}`);
        assert.deepEqual([passagens(cy), sobrepostos(cy)], [0, [0, 0]]);
        cy.destroy();
    }));
});

test('RF-18: quem só tem a gerência fica em colunas debaixo de quem o lê, e nenhuma linha passa por cima de um host', (teste) => {
    const rede = (n) => {
        const t = resposta(), modelo = t.ligacoes.find((l) => l.camada === 'internet');
        t.nos = t.nos.filter((no) => no.id === 'proxy:1');
        t.ligacoes = [];
        for (let i = 0; i < n; i++) {
            // Nomes de tamanhos bem diferentes: a coluna tem hosts largos e estreitos.
            t.nos.push({ id: 'host:' + (3000 + i), tipo: 'host', nome: 'FICTICIO-' + i + '-X'.repeat(i % 9), estado: 'vivo', portas: [] });
            t.ligacoes.push({ ...modelo, id: 'lig:' + String(3000 + i).padStart(12, '0'), a: 'host:' + (3000 + i), b: 'proxy:1' });
        }
        return t;
    };
    const cy = comEstilo(teste);
    aplicar(cy, rede(40), {}, []);
    assert.ok(cy.edges().every((e) => e.data('rota').length === 2));   // sai pelo lado, sobe no vão, corre até o proxy
    assert.deepEqual([passagens(cy), sobrepostos(cy)], [0, [0, 0]]);
    // De longe a ficha cresce até 2,8 vezes, por cima da dobra: a linha continua desenhada.
    [0.45, 0.3, 0.15].forEach((zoom) => { cy.zoom(zoom); detalhar(cy, TUDO); assert.equal(passagens(cy), 0, String(zoom)); });
    cy.zoom(1);
    detalhar(cy, TUDO);
    // Metade de cada lado do proxy, que não fica na vertical de coluna nenhuma.
    const lados = cy.edges().map((e) => e.data('barra'));
    assert.ok(['leftward', 'rightward'].every((lado) => lados.filter((x) => x === lado).length >= 15), String(lados));
    // Quem chega vai para o pé de uma coluna: ninguém se move, e a linha dele sobe pelo mesmo vão.
    const antes = posicoes(cy), colunas = () => new Set(cy.edges().map((e) => e.data('rota')[0][0])).size, eram = colunas();
    assert.equal(aplicar(cy, rede(46), {}, []), 6);
    assert.deepEqual([quemMoveu(antes, posicoes(cy)), passagens(cy), sobrepostos(cy), colunas()], [[], 0, [0, 0], eram]);
    // Um host no alto de uma coluna larga passa de 8 para 10 portas, e fica com o dobro da largura: cresce para dentro, onde há lugar, e
    // ninguém mais se move nem deixa de subir pelo vão.
    const larga = (portas, id) => {
        const t = rede(24);
        t.nos.filter((n) => n.tipo === 'host').forEach((n, i) => {
            n.nome = 'F' + String(i).padStart(2, '0') + (i % 3 ? '' : '-NOME-BEM-COMPRIDO-DE-UMA-COLUNA-LARGA');
            if (n.id === id) n.portas = Array.from({ length: portas }, (_, k) => ({ nome: 'ether' + k, estado: 'down', vlans: [] }));
        });
        return t;
    };
    const molde = comEstilo(teste);
    aplicar(molde, larga(0), {});
    ['leftward', 'rightward'].forEach((lado) => {
        const alto = molde.edges().filter((e) => e.data('barra') === lado).sources().filter((h) => h.data('l') < 200).min((h) => h.position('y')).ele.id();
        const outro = comEstilo(teste);
        aplicar(outro, larga(8, alto), {});
        const h = outro.getElementById(alto), deFora = () => borda(h)[lado === 'leftward' ? 'x1' : 'x2'], onde = posicoes(outro), era = [deFora(), h.data('l')];
        assert.equal(h.connectedEdges().data('barra'), lado);
        assert.equal(aplicar(outro, larga(10, alto), {}), 1);
        assert.deepEqual([quemMoveu(onde, posicoes(outro)), deFora(), h.data('l') > era[1] + 100, passagens(outro), sobrepostos(outro)[0]], [[alto], era[0], true, 0, 0]);
        assert.ok(outro.edges().every((e) => e.data('rota').length === 2));
    });
    // O rótulo da linha, que se repetiria em cada uma, só aparece sob o ponteiro.
    const linha = cy.edges()[0];
    assert.equal(linha.style('label'), '');
    assert.equal(linha.addClass('tv-perto').style('label'), linha.data('rotulo'));
    // Quando cabem em uma linha só, não há por cima de quem passar: a linha vai direto.
    const poucos = cytoscape({ headless: true });
    aplicar(poucos, rede(5), {}, []);
    assert.deepEqual([...new Set(poucos.nodes('[tipo = "host"]').map((n) => Math.round(borda(n).y1)))].length, 1);
    assert.deepEqual(poucos.edges().map((e) => e.data('barra') || null), Array(5).fill(null));
    poucos.destroy();
});

test('RF-06: no mapa total, o mapa apagado dentro de outro leva os hosts dele para o bairro que ficou, e os de lá não se desarrumam', () => {
    // O TRECHO tem a maior parte dos hosts do ANEL. O bairro que fica é o ANEL, com menos gente, e o lugar é dele.
    const ANEL = { id: 'zabbix:1', nome: 'ANEL', hosts: ['102', '103', '104', '111', '112'] }, TRECHO = { id: 'zabbix:2', nome: 'TRECHO', hosts: ['104', '111', '112'] };
    const TORRE = { id: 'zabbix:3', nome: 'TORRE', hosts: ['107', '108'] };
    const cy = cytoscape({ headless: true });
    const forma = (...ids) => { const [p, ...resto] = ids.map((id) => cy.getElementById('host:' + id).position()); return resto.map((q) => [Math.round(q.x - p.x), Math.round(q.y - p.y)]); };
    aplicar(cy, resposta(), {}, [ANEL, TRECHO, TORRE]);
    assert.deepEqual(['host:102', 'host:111'].map((id) => emMolduras(cy, id)), [['ANEL'], ['TRECHO']]);
    const antes = posicoes(cy), deAntes = forma('102', '103');
    // Vão para o ANEL o 104, o 111 e o 112. Quem não mudou de mapa não se desarruma: o 102 e o 103 continuam um ao lado do outro
    // como estavam, e a TORRE, longe dali, não sai do lugar.
    const mexeu = aplicar(cy, resposta(), {}, [ANEL, TORRE]), moveram = quemMoveu(antes, posicoes(cy));
    assert.ok(mexeu >= 3 && ['host:104', 'host:111', 'host:112'].every((id) => moveram.includes(id)), String(mexeu));
    assert.deepEqual(ANEL.hosts.map((h) => emMolduras(cy, 'host:' + h)), Array(5).fill(['ANEL']));
    assert.deepEqual(forma('102', '103'), deAntes);
    assert.deepEqual(moveram.filter((id) => TORRE.hosts.includes(id.slice(5))), []);
    // E nenhum host sem mapa fica debaixo do bairro que cresceu.
    const emMapa = new Set([...ANEL.hosts, ...TORRE.hosts].map((h) => 'host:' + h));
    cy.nodes('[tipo = "host"]').filter((n) => !emMapa.has(n.id())).forEach((n) => assert.deepEqual(emMolduras(cy, n.id()), [], n.id()));
    assert.deepEqual(sobrepostos(cy), [0, 0]);
    cy.destroy();
});

test('RF-06: a ilha que perde o host que lhe dava o id continua a mesma, e quem a pessoa arrastou para dentro de um bairro fica', () => {
    const C = { id: 'zabbix:9', nome: 'C', hosts: ['101', '102'] };
    const cy = cytoscape({ headless: true });
    aplicar(cy, resposta(), {}, [C]);
    assert.equal(posicoes(cy)['host:111'][2], 'ilha:host:103');
    // A pessoa arrasta o 111, que não tem mapa, para dentro da moldura do C.
    const moldura = cy.nodes('[nivel = "bairro"]').filter((m) => m.data('rotulo') === 'C')[0];
    cy.getElementById('host:111').position({ x: moldura.position('x'), y: moldura.position('y') - moldura.data('a') / 2 + 30 });
    assert.deepEqual(emMolduras(cy, 'host:111'), ['C']);
    const antes = posicoes(cy);
    // O 103 sai da rede, e a ilha do 111 passa a ter o id do 104. Ninguém dela mudou: o 111 fica onde a pessoa o pôs.
    const menos = resposta();
    menos.nos = menos.nos.filter((n) => n.id !== 'host:103');
    menos.ligacoes = menos.ligacoes.filter((l) => l.a !== 'host:103' && l.b !== 'host:103');
    aplicar(cy, menos, {}, [C]);
    assert.equal(posicoes(cy)['host:111'][2], 'ilha:host:104');
    assert.deepEqual(quemMoveu(antes, posicoes(cy)), []);
    cy.destroy();
});

test('RD-30: com o primeiro mapa, quem não tem ligação vai junto para a moldura, e ela não cobre quem não é dela', () => {
    const POP = { id: 'zabbix:1', nome: 'POP', hosts: ['101', '102'] };
    const t = resposta();
    ['950', '951', '952'].forEach((n) => t.nos.push({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: [] }));
    const cy = cytoscape({ headless: true });
    // Sem mapa nenhum, quem não tem ligação é um grupo sem nome nem moldura, como os outros, e nada o mantém junto: o 951 foi parar
    // longe, e o 105, que tem cabo, logo acima do 950.
    aplicar(cy, t, {}, []);
    assert.equal(cy.nodes('[nivel = "bairro"]').length, 0);
    const bloco = cy.getElementById('host:950').position();
    cy.getElementById('host:105').position({ x: bloco.x, y: bloco.y - 80 });
    cy.getElementById('host:951').position({ x: bloco.x + 3000, y: bloco.y + 3000 });
    const antes = posicoes(cy);
    // Nasce o primeiro mapa: a moldura de quem não tem ligação nasce com ele. Os três vão juntos para ela, em lugar livre, em vez
    // de ela nascer em volta de onde cada um estava, por cima do 105. Fora eles e os do mapa novo, ninguém muda de lugar.
    aplicar(cy, t, {}, [POP]);
    const depois = posicoes(cy);
    assert.deepEqual(['host:950', 'host:951', 'host:952', 'host:105'].map((id) => emMolduras(cy, id)), [[SEM_NADA], [SEM_NADA], [SEM_NADA], []]);
    assert.ok(Math.abs(depois['host:950'][0] - depois['host:951'][0]) < 600 && Math.abs(depois['host:950'][1] - depois['host:951'][1]) < 600);
    assert.deepEqual(quemMoveu(antes, depois).filter((id) => !['zabbix:1', ''].includes(depois[id][2])), []);
    assert.deepEqual(sobrepostos(cy), [0, 0]);
    // O ciclo seguinte e a página aberta de novo com essas posições não mexem em ninguém.
    assert.equal(aplicar(cy, t, {}, [POP]), 0);
    const outra = cytoscape({ headless: true });
    assert.equal(aplicar(outra, t, depois, [POP]), 0);
    assert.deepEqual(posicoes(outra), depois);
    [cy, outra].forEach((c) => c.destroy());
});

/** O tamanho de cada conjunto que vai ao `cose`, que compara todos com todos: é ele que faz a tela parar. */
function levasDoCose(cy) {
    const levas = [], fazer = cy.makeLayout.bind(cy);
    cy.makeLayout = (opcoes) => {
        if (opcoes.name === 'cose') levas.push(opcoes.eles.nodes().length);
        return fazer(opcoes);
    };
    return levas;
}


test('RF-03: o host aberto guarda o lugar dele, e não o centro da caixa das portas', (t) => {
    // Com a folha de estilo, como no navegador: o Cytoscape põe o host aberto no centro da caixa dos filhos, que não é o lugar dele.
    const cy = comEstilo(t);
    aplicar(cy, resposta());
    const fechado = posicoes(cy);
    cy.zoom(3);
    detalhar(cy, TUDO);
    assert.ok(cy.nodes('[nivel = "vlan"]').length > 0);
    // A página guarda as posições a cada mudança da rede, também com as portas abertas: com o centro da caixa, o host andaria um
    // pouco a cada vez que a página fosse aberta de novo.
    assert.deepEqual(posicoes(cy), fechado);
    // A caixa das portas e, em cima dela, o nome cabem no lugar reservado: nem o vizinho nem a linha que contorna os alcançam.
    const abertos = cy.nodes(':parent[nivel = "no"]');
    assert.ok(abertos.length > 1, String(abertos.length));
    abertos.forEach((h) => {
        const meio = h.data('a') / 2, portas = h.children().map((f) => ({ y: f.scratch('_tv_rel').y, a: f.data('a') / 2 })), nome = 13 * h.data('rotulo').split('\n').length;
        assert.ok(Math.min(...portas.map((c) => c.y - c.a)) - BORDA - nome >= -meio && Math.max(...portas.map((c) => c.y + c.a)) + BORDA <= meio, h.id());
    });
    // Com a rede mudando de perto, com as portas à vista, os lugares e as molduras saem como sairiam de longe. As linhas é que saem das
    // portas, e também não passam por cima de ninguém.
    const POP = { id: 'zabbix:1', nome: 'POP', hosts: ['102', '104'] }, menos = resposta(), fora = ['host:103', 'host:111'];
    menos.nos = menos.nos.filter((n) => !fora.includes(n.id));
    menos.ligacoes = menos.ligacoes.filter((l) => !fora.includes(l.a) && !fora.includes(l.b));
    const saidas = [1, 3, 0.25].map((zoom) => {
        const c = comEstilo(t);
        aplicar(c, menos, {}, [POP]);
        c.zoom(zoom);
        detalhar(c, TUDO);
        aplicar(c, resposta(), {}, [{ ...POP, hosts: [...POP.hosts, '101'] }]);   // o 101 tem portas, e estava aberto
        return [posicoes(c), c.nodes('[nivel = "bairro"]').map((m) => [m.data('rotulo'), ...Object.values(borda(m)).map(Math.round)]), detalhar(c, TUDO) && passagens(c)];
    });
    assert.deepEqual([saidas[1], saidas[2]], [saidas[0], saidas[0]]);
});

test('RF-13: o Reorganizar de longe repete o primeiro desenho, e o mapa com mais de 300 hosts se arruma por galhos', (teste) => {
    // Com a folha de estilo, como no navegador, o `cose` lê o tamanho do nó nela, e o host calado de longe é um ponto.
    const cy = comEstilo(teste);
    const POP = { id: 'zabbix:1', nome: 'POP', hosts: ['104', '111', '112'] };
    aplicar(cy, resposta(), {}, [POP]);
    const primeiro = posicoes(cy);
    cy.zoom(0.25);
    detalhar(cy, TUDO);
    assert.ok(cy.nodes('[?calado]').length > 0);
    arrumar(cy, [POP]);
    assert.deepEqual(posicoes(cy), primeiro);

    // Uma árvore de 341 hosts em um mapa só: de uma vez o `cose` compara todos com todos (1.500 levavam 14 s). Por galhos, nenhuma
    // leva passa de um galho, e ninguém fica por cima de ninguém.
    const t = { ...resposta(), nos: [], ligacoes: [] }, modelo = resposta().ligacoes.find((l) => l.camada === 'fisica');
    for (let n = 0; n < 341; n++) {
        t.nos.push({ id: 'host:' + (2000 + n), tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: [] });
        if (n) t.ligacoes.push({ ...modelo, id: 'lig:' + String(n).padStart(12, '0'), a: 'host:' + (2000 + Math.floor((n - 1) / 4)), b: 'host:' + (2000 + n), porta_a: null, porta_b: null });
    }
    const grande = cytoscape({ headless: true }), TUDAO = { id: 'zabbix:7', nome: 'TUDO', hosts: t.nos.map((n) => n.id.slice(5)) };
    const levas = levasDoCose(grande);
    aplicar(grande, t, {}, [TUDAO]);
    assert.ok(levas.length > 1 && Math.max(...levas) <= 130, String(levas));
    assert.deepEqual([sobrepostos(grande), grande.nodes('[nivel = "bairro"]').length], [[0, 0], 1]);
    assert.ok(t.nos.every((n) => emMolduras(grande, n.id).length === 1));
    grande.destroy();
});

test('RF-13: o mapa novo com centenas de hosts se arruma por galhos; chegadas demais de uma vez arrumam tudo do zero', () => {
    const POP = { id: 'zabbix:1', nome: 'POP', hosts: ['101', '102'] }, lote = Array.from({ length: 321 }, (_, n) => 5000 + n);
    const rede = (soltos, ligados = []) => {
        const t = resposta(), modelo = t.ligacoes.find((l) => l.camada === 'fisica');
        const host = (n) => t.nos.push({ id: 'host:' + n, tipo: 'host', nome: 'FICTICIO-' + n, estado: 'vivo', portas: [] });
        for (let n = 0; n < soltos; n++) host(3000 + n);
        ligados.forEach(host);
        ligados.slice(1).forEach((n) => t.ligacoes.push({ ...modelo, id: 'lig:' + String(n).padStart(12, '0'), a: 'host:5000', b: 'host:' + n, porta_a: null, porta_b: null }));
        return t;
    };
    const cy = cytoscape({ headless: true });
    aplicar(cy, rede(700, lote), {}, [POP]);
    const antes = posicoes(cy), levas = levasDoCose(cy);
    // Alguém faz um mapa com um concentrador e as 320 folhas dele: de uma vez no `cose`, 1.400 assim levavam 23 s.
    assert.equal(aplicar(cy, rede(700, lote), {}, [POP, { id: 'manual:aaaaaaaaaaaa', nome: 'LOTE', hosts: lote.map(String) }]), 321);
    assert.ok(levas.length > 1 && Math.max(...levas) <= 130, String(levas));
    assert.ok(quemMoveu(antes, posicoes(cy)).every((id) => id.startsWith('host:5')));
    assert.deepEqual(sobrepostos(cy), [0, 0]);
    cy.destroy();

    // Com 99 hosts novos, quem estava fica; com cem, o desenho sai como o primeiro.
    const [poucos, muitos, nova] = [0, 1, 2].map(() => cytoscape({ headless: true })), havia = rede(150);
    [poucos, muitos].forEach((c) => aplicar(c, havia, {}));
    const eram = posicoes(poucos);
    assert.equal(aplicar(poucos, rede(249), {}), 99);
    assert.deepEqual([quemMoveu(eram, posicoes(poucos)), sobrepostos(poucos)], [[], [0, 0]]);
    [muitos, nova].forEach((c) => aplicar(c, rede(250), {}));
    assert.deepEqual(posicoes(muitos), posicoes(nova));
    [poucos, muitos, nova].forEach((c) => c.destroy());
});

test('RF-17: de longe o nome vai para quem importa mais, e quem o cobriria vira ponto até aproximar', () => {
    const t = resposta();
    const cy = novo(t);
    // Três hosts quase no mesmo lugar: o que parou, o de mais ligações e uma folha.
    const [parou, centro, folha] = ['host:111', 'host:104', 'host:109'].map((id) => cy.getElementById(id));
    parou.position({ x: -9000, y: -9000 });   // longe do resto da amostra
    centro.position({ x: -8970, y: -8990 });
    folha.position({ x: -8940, y: -8980 });
    const calados = () => [parou, centro, folha].map((h) => !!h.data('calado'));
    // A ficha de quem o Zabbix não vê leva o olho riscado, e é mais larga: quem ela cobriria conta com isso.
    const comOlho = (estado) => elementos({ nos: [{ id: 'host:1', tipo: 'host', nome: 'FICTICIO-1', estado, portas: [] }], ligacoes: [] })[0].data.lc;
    assert.ok(comOlho('cego') >= comOlho('vivo') + 22);
    detalhar(cy, TUDO);
    assert.deepEqual(calados(), [false, false, false]);   // de perto todos cabem: a ficha não passa do lugar reservado
    cy.zoom(0.3);
    detalhar(cy, TUDO);
    assert.deepEqual(calados(), [false, true, true]);   // o epicentro fala; os dois que ele cobriria, não
    parou.position({ x: -9000, y: 9000 });
    detalhar(cy, TUDO);
    assert.deepEqual(calados(), [false, false, true]);   // sem ele ali, fala quem tem mais ligações
    // De tão longe que o nome não se lê, a ficha volta ao tamanho dela: ninguém cresce, ninguém cobre, e o desenho aparece inteiro.
    cy.zoom(0.1);
    detalhar(cy, TUDO);
    assert.deepEqual([calados(), crescer(centro.data('longe'))], [[false, false, false], 1]);
    cy.zoom(1);
    detalhar(cy, TUDO);
    assert.deepEqual(calados(), [false, false, false]);
    cy.destroy();
});
