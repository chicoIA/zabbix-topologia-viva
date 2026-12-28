// SPDX-License-Identifier: AGPL-3.0-or-later
// Conversa no mapa (feature 009): os pedidos do contrato, o que muda entre dois estados, a camada que o estado pede ao
// desenho, o ritmo da consulta e a voz. O estado de exemplo é lido do roadmap.md, seção 5.2: se o contrato mudar, o
// teste acompanha. Sem servidor: o PHP e o agente aqui são respostas de mentira no formato do contrato.
//
// O painel roda em um DOM de teste (happy-dom, do `npm ci`), com o Cytoscape do módulo sem tela.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { Window } from 'happy-dom';
import {
    AGENTES, MAX_FALA, camada, emBase64, emFrases, escolherVoz, fraseDoErro, juntarDito, lerEstado, montarConversa, montarPedido, montarWav, novidades,
    pedirLocal, proposta, referencia, ritmo, vozDe,
} from '../../assets/js/viva/conversa.js';
import { aplicar, arrumar, demarcar, mostrar, posicoes } from '../../assets/js/viva/grafo.js';
import { desenharLigacao } from '../../assets/js/viva/ligacao.js';
import { resposta } from './amostra.mjs';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');
const ROADMAP = readFileSync(new URL('../../_reversa_forward/009-conversa-no-mapa/roadmap.md', import.meta.url), 'utf8');
/** O estado de exemplo do contrato, com o que o teste muda nele. */
const estado = (muda) => ({ ...JSON.parse(/```json\n(\{\n {2}"versao"[\s\S]*?\n\})\n```/.exec(ROADMAP)[1]), ...muda });

const ALFA_BETA = 'lig:8899601a18b3';   // 10.1-CRS-POP-ALFA (sfp-sfpplus2) com 10.2-RB-POP-BETA (sfp-sfpplus1)
const REDE = [{ id: '101', nome: '10.1-CRS-POP-ALFA' }, { id: '102', nome: '10.2-RB-POP-BETA' }, { id: '103', nome: '10.3-SWT-GAMA' }];

test('5.2: cada pedido leva só os campos que o contrato dá ao tipo, sempre com o `desde` da última mensagem', () => {
    const ligacao = { ligacao: ALFA_BETA, pontas: [] }, host = { host: 'host:101', pontas: [] };
    assert.deepEqual(montarPedido('estado', undefined, 7, null), { tipo: 'estado', assunto: null, desde: 7 });
    assert.deepEqual(montarPedido('estado', undefined, 0, ligacao), { tipo: 'estado', assunto: { ligacao: ALFA_BETA }, desde: 0 });
    // O assunto host vai só com o hostid, como o contrato escreve.
    assert.deepEqual(montarPedido('dizer', { texto: 'essa porta está errada' }, 7, host),
        { tipo: 'dizer', texto: 'essa porta está errada', assunto: { host: '101' }, desde: 7 });
    assert.deepEqual(montarPedido('acao', { nome: 'explicar_ligacao', argumentos: { ligacao: ALFA_BETA } }, 7, ligacao),
        { tipo: 'acao', nome: 'explicar_ligacao', argumentos: { ligacao: ALFA_BETA }, desde: 7 });
    assert.deepEqual(montarPedido('acao', { nome: 'desfazer', argumentos: { correcao: 12 } }, 7, null),
        { tipo: 'acao', nome: 'desfazer', argumentos: { correcao: 12 }, desde: 7 });
    assert.deepEqual(montarPedido('confirmar', { edicao: 4 }, 7, ligacao), { tipo: 'confirmar', edicao: 4, desde: 7 });
    assert.deepEqual(montarPedido('descartar', { item: 2 }, 7, ligacao), { tipo: 'descartar', item: 2, desde: 7 });
    assert.deepEqual(montarPedido('descartar', undefined, 7, null), { tipo: 'descartar', desde: 7 });
    for (const tipo of ['nova', 'correcoes', 'abrir_mcp', 'fechar_mcp']) assert.deepEqual(montarPedido(tipo, undefined, 7, ligacao), { tipo });
    assert.equal(MAX_FALA, 3000);
});

test('5.1: o formulário vira os argumentos de propor_correcao: trocar só com o que foi escrito, criar com os dois hosts', () => {
    const pontas = (a, b) => [{ fixo: 'host:101', ...a }, { fixo: 'host:102', ...b }];
    // Trocar a porta de uma ponta: o resto repete a ligação antiga, então não vai.
    assert.deepEqual(proposta(ALFA_BETA, pontas({}, { porta: ' ether5 ' }), REDE), { ligacao: ALFA_BETA, porta_b: 'ether5' });
    // Trocar o vizinho: o host da lista vai pelo id, sem diferença de maiúscula; o que não está nela vai pelo nome, para o agente casar.
    assert.deepEqual(proposta(ALFA_BETA, pontas({}, { host: '10.3-swt-gama', porta: 'Eth-Trunk2' }), REDE),
        { ligacao: ALFA_BETA, b: 'host:103', porta_b: 'Eth-Trunk2' });
    assert.deepEqual(proposta(ALFA_BETA, pontas({ host: 'TORRE NOVA' }, {}), REDE), { ligacao: ALFA_BETA, a: 'TORRE NOVA' });
    // Nada escrito não é proposta: só a ligação seria tirar, e isso tem botão próprio.
    assert.equal(proposta(ALFA_BETA, pontas({ porta: '  ' }, {}), REDE), null);
    // Criar: o host do assunto e o outro, com as portas que houver.
    assert.deepEqual(proposta(null, [{ fixo: 'host:101', porta: 'sfp1' }, { fixo: null, host: '10.2-RB-POP-BETA' }], REDE),
        { a: 'host:101', porta_a: 'sfp1', b: 'host:102' });
    assert.equal(proposta(null, [{ fixo: 'host:101' }, { fixo: null, host: '' }], REDE), null);
    // Dois hosts com o mesmo nome, fora a maiúscula: quem desempata é o agente, com os candidatos.
    const repetida = REDE.concat({ id: '900', nome: '10.3-swt-gama' });
    assert.deepEqual([referencia('10.3-SWT-GAMA', repetida), referencia('10.3-Swt-Gama', repetida)], ['host:103', '10.3-Swt-Gama']);
});

test('5.2: a resposta só vale como estado se for um; entre dois estados, as mensagens novas e o mapa a buscar de novo', () => {
    assert.equal(lerEstado({ erro: 'proibido' }), null);                      // recusa do portão
    assert.equal(lerEstado({ erro: 'sem_resposta' }), null);                  // sessão expirada: veio a tela de login
    assert.equal(lerEstado(null), null);
    assert.equal(lerEstado({ versao: 12 }), null);                            // resposta torta
    assert.deepEqual(lerEstado({ versao: 12, mensagens: [], rascunho: null }), { versao: 12, mensagens: [], rascunho: [], marcas: [] });
    assert.deepEqual(lerEstado(estado()), estado());                          // o estado do contrato passa como veio
    // Fora do contrato: o que não é objeto sai, e `sai` e `entra` viram listas. A camada, que roda na leitura do mapa, não quebra.
    const torto = lerEstado({ mensagens: [], rascunho: [null, 7, { n: 1, sai: 'lig:0123456789ab', entra: [null, { a: 'host:101', b: 'host:102' }] }, { n: 2, entra: 'x' }], marcas: [null, { nome: 'Bruno' }] });
    assert.deepEqual(torto, { mensagens: [], rascunho: [{ n: 1, sai: [], entra: [{ a: 'host:101', b: 'host:102' }] }, { n: 2, sai: [], entra: [] }], marcas: [{ nome: 'Bruno' }] });
    assert.deepEqual(camada(torto, () => true).novas.map((e) => e.data.id), ['rascunho|0|0', 'rascunho|marca|0']);
    const antes = lerEstado(estado()), mesmo = lerEstado(estado());
    assert.deepEqual(novidades(null, antes, 0), { mensagens: antes.mensagens, mapa: false });   // o primeiro estado não busca o mapa
    assert.deepEqual(novidades(antes, mesmo, 5), { mensagens: [], mapa: false });               // a mensagem 5 já está na tela
    const depois = lerEstado(estado({ versao: 13, mensagens: [{ n: 5, de: 'ia', texto: 'a', em: 1 }, { n: 6, de: 'agente', texto: 'b', em: 2 }] }));
    assert.deepEqual(novidades(antes, depois, 5), { mensagens: [depois.mensagens[1]], mapa: true });   // alguém confirmou ou desfez
});

test('5.4: a linha de aviso diz a frase do PHP uma vez só, e a da tela só quando o detalhe não vem', () => {
    // As frases são as que o PHP manda no `detalhe` (ClienteAgente::falha), lidas de lá: se mudarem, o teste acompanha.
    const PHP = readFileSync(new URL('../../topology/ClienteAgente.php', import.meta.url), 'utf8');
    const FRASES = Object.fromEntries(Array.from(/const FRASES = \[([\s\S]*?)\];/.exec(PHP)[1].matchAll(/'(\w+)'\s*=>\s*'([^']*)'/g), (m) => [m[1], m[2]]));
    const TENTA = ' A página tenta de novo sozinha.';
    const linha = (erro, detalhe = FRASES[erro]) => fraseDoErro({ erro, detalhe });
    assert.deepEqual(['nao_configurado', 'pedido_invalido', 'agente_fora', 'sem_dados'].map((erro) => linha(erro)),
        [FRASES.nao_configurado, FRASES.pedido_invalido, FRASES.agente_fora + TENTA, FRASES.sem_dados + TENTA]);
    // O que o portão recusa vem com a frase dele, sem "o agente recusou" na frente.
    assert.equal(linha('pedido_invalido', 'Token CSRF inválido. Recarregue a página.'), 'Token CSRF inválido. Recarregue a página.');
    assert.equal(linha('proibido', 'Seu perfil não pode fazer isso.'), 'Seu perfil não pode fazer isso.');
    assert.equal(linha('agente_fora', 'A resposta não pôde ser montada.'), 'A resposta não pôde ser montada.' + TENTA);
    // Do PHP vem só "Não encontrado."; a tela sabe que é o agente sem a rota da conversa.
    assert.equal(linha('nao_encontrado'), 'Este agente ainda não tem a conversa. Atualize o agente.');
    // Sem o detalhe, ou com ele vazio, a frase da tela.
    assert.deepEqual([linha('proibido'), linha('agente_fora', '')], ['O seu perfil no Zabbix não pode fazer isso.', 'O agente não respondeu.' + TENTA]);
});

test('D-08: a consulta é de 3 s com o painel aberto ou com rascunho, marca ou IA pensando, e de 30 s no resto e depois de falha', () => {
    const parado = lerEstado(estado({ rascunho: [], marcas: [] }));
    assert.equal(ritmo(false, null, false), 30000);        // antes do primeiro estado
    assert.equal(ritmo(false, parado, false), 30000);
    assert.equal(ritmo(true, parado, false), 3000);
    assert.equal(ritmo(false, lerEstado(estado({ marcas: [] })), false), 3000);                      // rascunho
    assert.equal(ritmo(false, lerEstado(estado({ rascunho: [] })), false), 3000);                    // marca de outra pessoa
    assert.equal(ritmo(false, { ...parado, pensando: true }, false), 3000);
    assert.equal(ritmo(true, lerEstado(estado()), true), 30000);                                     // erro ou sessão expirada
});

test('5.5: a camada do estado: quem sai, quem entra como aresta provisória e quem outra pessoa está editando', () => {
    const noMapa = (id) => ['host:101', 'host:102', 'host:103'].includes(id);
    const pedida = camada(estado(), noMapa);
    assert.deepEqual(pedida.sai, ['lig:0123456789ab']);
    assert.deepEqual(pedida.marcas, [['lig:ba9876543210', 'em edição: Bruno']]);
    assert.deepEqual(pedida.novas, [{ group: 'edges', classes: 'tv-entra', data: {
        id: 'rascunho|0|0', source: 'host:101', target: 'host:102', a: 'host:101', b: 'host:102', porta_a: 'sfp1', porta_b: 'ether5',
        rascunho: true, tipo: 'fisica', rotulo: 'sfp1 ↔ ether5',
    } }]);

    // Ponta fora do desenho: a aresta provisória não existe. O que sai e a marca não dependem disso.
    assert.deepEqual(camada(estado(), (id) => id === 'host:101'), { ...pedida, novas: [] });
    // Marca de ligação que ainda não existe: aresta provisória com o nome. Duas pessoas na mesma ligação: os dois nomes.
    const marcas = [{ ligacao: null, a: 'host:102', b: 'host:103', nome: 'Bruno' },
        { ligacao: ALFA_BETA, a: 'host:101', b: 'host:102', nome: 'Ana' }, { ligacao: ALFA_BETA, a: 'host:101', b: 'host:102', nome: 'Bruno' }];
    const outra = camada(estado({ rascunho: [], marcas }), noMapa);
    assert.deepEqual(outra.marcas, [[ALFA_BETA, 'em edição: Ana, Bruno']]);
    assert.deepEqual(outra.novas.map((e) => [e.classes, e.data.id, e.data.source, e.data.target, e.data.rotulo, e.data.rascunho]),
        [['tv-marca', 'rascunho|marca|0', 'host:102', 'host:103', 'em edição: Bruno', true]]);
    // Porta longa sai curta, como no desenho (RF-16); sem porta nenhuma, sem rótulo. Estado sem as listas não quebra.
    const entra = [{ a: 'host:101', b: 'host:102', porta_a: 'gigabit-ethernet-1/1/5', porta_b: null }, { a: 'host:102', b: 'host:103' }];
    assert.deepEqual(camada({ rascunho: [{ n: 4, tipo: 'criar', entra }] }, noMapa).novas.map((e) => e.data.rotulo), ['ge-1/1/5 ↔ ?', '']);
    assert.deepEqual(camada({}, noMapa), { sai: [], define: [], marcas: [], novas: [] });
    // 013: definir um tipo não tira nem cria ligação. O alvo, ligação ou host, é marcado no próprio lugar; e a marca de quem define o
    // tipo de um host é do host, e não uma aresta dele para ele mesmo.
    const define = camada(lerEstado({ mensagens: [], rascunho: [{ n: 6, tipo: 'definir', alvo: ALFA_BETA, tipo_novo: 'gre', sai: [], entra: [] },
        { n: 7, tipo: 'definir', alvo: 'host:103', tipo_novo: 'olt', sai: [], entra: [] }], marcas: [{ host: 'host:102', nome: 'Bruno' }, { host: 'host:102', nome: 'Ana' }] }), noMapa);
    assert.deepEqual(define, { sai: [], define: [ALFA_BETA, 'host:103'], marcas: [['host:102', 'em edição: Bruno, Ana']], novas: [] });
    // O item mostra o que a correção muda no mapa inteiro (RD-32): tirar a única ligação de um host deixa nele só a gerência, com
    // quem o lê, e criar uma tira essa. Sai e entra mais de uma, e a ponta pode ser o proxy.
    const efeito = [{ n: 5, tipo: 'tirar', sai: ['lig:0123456789ab', 'lig:fedcba987654'],
        entra: [{ a: 'host:103', porta_a: null, b: 'proxy:1', porta_b: null, camada: 'internet' }] }];
    const comProxy = camada({ rascunho: efeito }, (id) => id === 'host:103' || id === 'proxy:1');
    assert.deepEqual(comProxy.sai, ['lig:0123456789ab', 'lig:fedcba987654']);
    assert.deepEqual(comProxy.novas.map((e) => [e.classes, e.data.source, e.data.target, e.data.rotulo]), [['tv-entra', 'host:103', 'proxy:1', '']]);
});

test('5.5: as arestas provisórias não entram no arranjo, nos bairros, nas posições guardadas nem no filtro de camada', () => {
    // A proposta junta duas ilhas (BETA com EPSILON) e daria bairro a quem não tem (EPSILON, pela TORRE); a marca junta outras duas.
    const comRascunho = estado({
        rascunho: [{ n: 1, tipo: 'criar', texto: 'Criar', sai: [ALFA_BETA], entra: [{ a: 'host:102', porta_a: 'sfp-sfpplus1', b: 'host:105', porta_b: null, camada: 'fisica' }], revisar: null }],
        marcas: [{ ligacao: null, a: 'host:107', b: 'host:113', nome: 'Bruno' }],
    });
    const TORRE = { id: 'zabbix:1', nome: 'TORRE', hosts: ['101', '102'] }, POP = { id: 'zabbix:2', nome: 'POP', hosts: ['104', '111', '113'] };
    const desenhar = (cy) => {
        const pedida = camada(comRascunho, (id) => cy.getElementById(id).length > 0);
        pedida.sai.forEach((id) => cy.getElementById(id).addClass('tv-sai'));
        return cy.add(pedida.novas);
    };
    const bairros = (cy) => cy.nodes('[nivel = "bairro"]').map((n) => [n.data('rotulo'), n.position('x'), n.position('y'), n.data('l'), n.data('a')]);
    const mais = resposta();
    mais.nos.push({ id: 'host:900', tipo: 'host', nome: 'FICTICIO-NOVO', estado: 'vivo', portas: [] });

    for (const mapas of [undefined, [TORRE, POP], []]) {   // um mapa, o mapa total e o mapa livre
        const limpo = cytoscape({ headless: true }), com = cytoscape({ headless: true });
        [limpo, com].forEach((cy) => aplicar(cy, resposta(), {}, mapas));
        const novas = desenhar(com);
        assert.deepEqual(novas.map((e) => e.id()), ['rascunho|0|0', 'rascunho|marca|0']);
        assert.deepEqual(posicoes(com), posicoes(limpo));

        // "Reorganizar", e o bairro redesenhado depois de arrastar um host.
        [limpo, com].forEach((cy) => arrumar(cy, mapas));
        assert.deepEqual(posicoes(com), posicoes(limpo), 'arrumar');
        if (mapas) [limpo, com].forEach((cy) => demarcar(cy, mapas));
        assert.deepEqual(bairros(com), bairros(limpo), 'bairros');
        assert.equal(com.edges('[?rascunho]').length, 2);

        // O filtro de camada não as esconde nem muda por causa delas, e ninguém sai do lugar.
        [limpo, com].forEach((cy) => mostrar(cy, 'virtual'));
        assert.equal(com.edges('[?rascunho]').filter((e) => e.hasClass('tv-fora') || e.hasClass('tv-resto')).length, 0);
        assert.deepEqual(com.elements('.tv-fora').map((e) => e.id()).sort(), limpo.elements('.tv-fora').map((e) => e.id()).sort());
        [limpo, com].forEach((cy) => mostrar(cy, 'todas'));

        // A leitura seguinte traz um host novo: ele se acomoda como se a camada não existisse, e ela sai com a diferença.
        [limpo, com].forEach((cy) => aplicar(cy, mais, {}, mapas));
        assert.equal(com.edges('[?rascunho]').length, 0);
        assert.deepEqual(posicoes(com), posicoes(limpo), 'leitura seguinte');
        desenhar(com);
        assert.deepEqual([com.getElementById('rascunho|0|0').source().id(), com.edges('[?rascunho]').length], ['host:102', 2]);
        [limpo, com].forEach((cy) => cy.destroy());
    }
});

test('D-11: navegador sem a API de voz não quebra nada, e a voz que lê é pt-BR, de preferência local', async () => {
    assert.deepEqual(vozDe({}), { Ouvido: null, fala: null });
    assert.deepEqual(vozDe(undefined), { Ouvido: null, fala: null });
    assert.deepEqual(vozDe({ speechSynthesis: {} }), { Ouvido: null, fala: null });   // síntese sem a classe da fala não serve
    class Reconhecimento {}
    const sintese = { speak() {} };
    assert.deepEqual(vozDe({ webkitSpeechRecognition: Reconhecimento, speechSynthesis: sintese, SpeechSynthesisUtterance: class {} }),
        { Ouvido: Reconhecimento, fala: sintese });

    const vozes = [{ lang: 'en-US', localService: true }, { lang: 'pt-BR', localService: false, name: 'rede' },
        { lang: 'pt_BR', localService: true, name: 'local' }, { lang: 'pt-PT', localService: true }];
    assert.equal(escolherVoz(vozes).name, 'local');
    assert.equal(escolherVoz(vozes.slice(0, 2)).name, 'rede');     // sem voz local, vale a que há
    assert.equal(escolherVoz(vozes.slice(0, 1)), null);            // sem pt-BR, o navegador escolhe pela língua
    assert.equal(escolherVoz(undefined), null);

    // Reconhecimento local só quando o navegador diz que o tem para pt-BR; API antiga, recusa ou erro deixam como está.
    const pedir = async (Classe) => {
        const ouvido = {};
        return [await pedirLocal(Classe, ouvido), ouvido.processLocally];
    };
    let perguntado = null;
    const comLocal = { available: (opcoes) => { perguntado = opcoes; return Promise.resolve('available'); } };
    assert.deepEqual(await pedir(comLocal), [true, true]);
    assert.deepEqual(perguntado, { langs: ['pt-BR'], processLocally: true });
    assert.deepEqual(await pedir({ available: () => Promise.resolve('downloadable') }), [false, undefined]);
    assert.deepEqual(await pedir({ available: () => Promise.reject(new Error('x')) }), [false, undefined]);
    assert.deepEqual(await pedir({ available: () => { throw new Error('x'); } }), [false, undefined]);
    assert.deepEqual(await pedir(Reconhecimento), [false, undefined]);
});

// ── O painel ────────────────────────────────────────────────────────────────

const LIGACOES = resposta().ligacoes;
const PORTAS = { 'host:101': ['sfp-sfpplus1', 'sfp-sfpplus2'], 'host:102': ['ether1', 'ether5'] };

/**
 * O agente de mentira: uma conversa, um rascunho e um diário, com as respostas no formato de 5.2. Só o bastante para a
 * página andar; quem decide de verdade é o agente. `falha` troca a resposta por um erro; `espera`, se houver, segura a resposta.
 */
function agenteDeMentira(inicio) {
    const a = { versao: 12, ia: 'thinker', pode_corrigir: true, pensando: false, mensagens: [], rascunho: [], marcas: [], diario: [], acessos: [], mcp: { url: 'http://192.0.2.10:8090/mcp' },
        pedidos: [], falha: null, espera: null, n: 0, edicao: 0, ...inicio };
    a.dizer = (de, texto) => { a.mensagens.push({ n: ++a.n, de, texto, em: 1798000000 }); };
    // O alvo de um item: propor de novo o mesmo troca o item no lugar, com o mesmo número, como o agente de verdade (D-10).
    const alvo = (i) => (i.tipo === 'desfazer' ? 'correcao:' + i.correcao : i.tipo === 'definir' ? 'tipo:' + i.alvo : i.sai[0] || (i.entra[0] ? i.entra[0].a + '>' + i.entra[0].b : ''));
    const item = (tipo, texto, sai, entra, mais = {}) => {
        const novo = { n: 0, tipo, texto, sai, entra, revisar: null, ...mais };
        const velho = a.rascunho.find((i) => alvo(i) && alvo(i) === alvo(novo));
        novo.n = velho ? velho.n : a.rascunho.length + 1;
        a.rascunho = velho ? a.rascunho.map((i) => (i === velho ? novo : i)) : a.rascunho.concat(novo);
        a.edicao++;   // sobe a cada item que entra ou é trocado, venha de onde vier
        a.dizer('agente', 'Entrou no rascunho: ' + texto);
    };
    const acoes = {
        explicar_ligacao: () => a.dizer('agente', 'Ligação física, confirmada por LLDP.\nConfiança 95 de 100.'),
        propor_correcao: ({ ligacao, ...novo }) => {
            const antiga = LIGACOES.find((l) => l.id === ligacao);
            if (novo.porta_b === 'porta-de-mentira') return a.dizer('agente', 'Recusado: o host não tem essa porta.');
            if (antiga && !Object.keys(novo).length) return item('tirar', 'Tirar a ligação', [ligacao], []);
            const de = antiga ? { a: antiga.a, porta_a: antiga.porta_a, b: antiga.b, porta_b: antiga.porta_b } : {};
            return item(antiga ? 'trocar' : 'criar', antiga ? 'Trocar a ligação' : 'Criar a ligação', antiga ? [ligacao] : [], [{ ...de, camada: 'fisica', ...novo }]);
        },
        definir_tipo: ({ ligacao, host, tipo }) => item('definir', 'Definir o tipo', [], [], { alvo: ligacao || host, tipo_novo: tipo }),
        desfazer: ({ correcao }) => item('desfazer', 'Desfazer a correção ' + correcao, [], [], { correcao }),
    };
    a.responder = async (pedido) => {
        a.pedidos.push(pedido);
        if (a.espera) await a.espera;
        if (a.falha) return a.falha;
        if (pedido.tipo === 'dizer') {
            a.dizer('pessoa', pedido.texto);
            if (a.ia === 'thinker') a.pensando = true;   // D-09: a resposta da IA chega depois, pela consulta
            else a.dizer('agente', 'A conversa por texto pede uma IA. Use os botões.');
        }
        if (pedido.tipo === 'acao') acoes[pedido.nome](pedido.argumentos);
        if (pedido.tipo === 'confirmar' && pedido.edicao !== a.edicao) {   // RF-06: só vira correção o que a página mostrou
            a.dizer('agente', 'O rascunho mudou depois do que o painel mostrou, e nada foi aplicado. Confira os itens e confirme de novo.');
        } else if (pedido.tipo === 'confirmar') {
            const vai = (i) => !i.revisar;
            // O desfazer não vira linha nova: marca a correção, que continua no diário com quem a desfez (como o agente de verdade).
            a.rascunho.filter(vai).forEach((i) => {
                a.versao++;
                if (i.tipo === 'desfazer') Object.assign(a.diario.find((c) => c.n === i.correcao) || {}, { desfeita_nome: 'Ana', desfeita_em: 1798000200 });
                else a.diario.unshift({ n: a.versao, tipo: i.tipo, texto: i.texto, nome: 'Ana', feita_em: 1798000100, desfeita_nome: null, desfeita_em: null });
            });
            a.rascunho = a.rascunho.filter((i) => !vai(i));
        }
        if (pedido.tipo === 'descartar') a.rascunho = 'item' in pedido ? a.rascunho.filter((i) => i.n !== pedido.item) : [];
        if (pedido.tipo === 'nova') a.mensagens = [];
        if (pedido.dono) a.deOutros = a.deOutros.filter((x) => x.dono !== pedido.dono || x.agente !== pedido.agente);
        else if (['abrir_mcp', 'fechar_mcp'].includes(pedido.tipo)) a.acessos = a.acessos.filter((x) => x.agente !== pedido.agente);
        if (pedido.tipo === 'abrir_mcp') a.acessos.push({ agente: pedido.agente, expira_em: 1805776800, usado_em: null });
        const r = { versao: a.versao, ia: a.ia, pode_corrigir: a.pode_corrigir, pensando: a.pensando, edicao: a.edicao,
            mensagens: a.mensagens.filter((m) => m.n > (pedido.desde || 0)), rascunho: a.rascunho, marcas: a.marcas };
        if (a.pode_corrigir) r.acessos = a.acessos.map((x) => ({ ...x }));
        if (a.voz) r.voz = a.voz;
        if (a.deOutros) r.acessos_de_outros = a.deOutros.map((x) => ({ ...x }));
        if (pedido.assunto) r.assunto = { portas: PORTAS, ...a.tipagem };
        if (pedido.tipo === 'correcoes') r.correcoes = a.diario;
        if (pedido.tipo === 'abrir_mcp') r.mcp = { agente: pedido.agente, token: 'ficha-mcp-de-teste', expira_em: 1805776800, ...a.mcp };
        return r;
    };
    return a;
}

const comRelogio = new WeakSet();   // os testes que já trocaram o setTimeout

/**
 * O painel montado como o principal.js o monta: no corpo da página, com a amostra já desenhada. No lugar do PHP, o
 * agente de mentira. `janela` soma o que o navegador teria a mais: a voz, a mesa; `midia`, o microfone.
 */
function montar(t, { janela, midia, agente = agenteDeMentira(), guardado = new Map() } = {}) {
    if (!comRelogio.has(t)) t.mock.timers.enable({ apis: ['setTimeout'] });
    comRelogio.add(t);
    const window = new Window({ url: 'http://localhost/zabbix.php?action=topologia.viva' });
    Object.assign(window, janela);
    Object.defineProperty(window.navigator, 'mediaDevices', { value: midia });
    const { document } = window;
    document.execCommand = () => true;   // o happy-dom não tem; todo navegador tem
    Object.assign(globalThis, { window, document });
    Object.defineProperty(globalThis, 'localStorage', { configurable: true,
        value: { getItem: (chave) => guardado.get(chave) || null, setItem: (chave, valor) => guardado.set(chave, valor) } });
    const criar = (tag, classe, texto) => {
        const e = document.createElement(tag);
        if (classe) e.className = classe;
        if (texto !== undefined) e.textContent = texto;
        return e;
    };
    const botao = (classe, texto, aoClicar) => {
        const b = criar('button', classe, texto);
        b.type = 'button';
        b.addEventListener('click', aoClicar);
        return b;
    };
    const raiz = criar('div'), barra = criar('div'), corpo = criar('div');
    [barra, corpo].forEach((e) => raiz.appendChild(e));
    document.body.appendChild(raiz);
    const cy = cytoscape({ headless: true });
    aplicar(cy, resposta());
    t.after(() => {
        cy.destroy();
        return window.happyDOM.close();
    });

    const p = { window, document, cy, agente, raiz, corpo, mapas: 0, noDossie: null, rede: async () => REDE, pintados: [], lidas: resposta().ligacoes,
        audios: [], transcrever: async () => ({ texto: '' }) };
    p.conversa = montarConversa({
        raiz, barra, corpo, cy, criar, botao,
        cfg: { urls: { conversa: 'zabbix.php?action=topologia.viva.conversa', voz: 'zabbix.php?action=topologia.viva.voz' },
            csrf: { conversa: 'ficha-de-teste', voz: 'ficha-da-voz' } },
        pedir: (url, parametros, opcoes) => {
            if (url === 'zabbix.php?action=topologia.viva.voz') {
                assert.deepEqual([parametros, opcoes.method, opcoes.body.get('nt_csrf'), opcoes.signal.aborted], [null, 'POST', 'ficha-da-voz', false]);
                p.audios.push({ audio: opcoes.body.get('audio'), corte: opcoes.signal });
                return p.transcrever();
            }
            assert.deepEqual([url, parametros, opcoes.method, opcoes.body.get('nt_csrf')], ['zabbix.php?action=topologia.viva.conversa', null, 'POST', 'ficha-de-teste']);
            return agente.responder(JSON.parse(opcoes.body.get('corpo')));
        },
        atualizar: () => { p.mapas++; },
        hosts: () => p.rede(),
        nome: (id) => (resposta().nos.find((n) => n.id === id) || { nome: id }).nome,
        equipamento: (id) => ({ icone: 'data:' + id, texto: 'ficha de ' + id }),
        ligacao: (id) => p.lidas.find((l) => l.id === id),
        desenhar: (l, pontas) => desenharLigacao(l, pontas, { tema: 'claro', vermelho: '#c22d2d', ambar: '#b45309', sombra: '#3d4650' }, criar),
        dossie: () => {
            const id = p.noDossie;
            p.noDossie = null;
            return id;
        },
        // No lugar da de equipamento.js: diz qual host, e onde.
        pintarEquipamento: (no, onde) => {
            p.pintados.push(no);
            onde.textContent = 'painel de ' + no;
        },
    });
    p.painel = document.getElementById('tv-conversa');
    const aVista = (e) => !e.closest('[hidden]');
    p.todos = (seletor) => Array.from(raiz.querySelectorAll(seletor)).filter(aVista);
    p.um = (seletor) => p.todos(seletor)[0] || null;
    p.botao = (texto) => p.todos('button').find((b) => b.textContent === texto) || null;
    p.rotulado = (rotulo) => p.todos('[aria-label]').find((e) => e.getAttribute('aria-label') === rotulo) || null;
    p.textos = (seletor) => p.todos(seletor).map((e) => e.textContent);
    // Deixa as respostas pendentes chegarem (o setImmediate não está entre os relógios trocados).
    p.assentar = () => new Promise((feito) => setImmediate(feito));
    p.clicar = async (texto) => {
        (p.botao(texto) || p.rotulado(texto)).click();
        await p.assentar();
    };
    p.abrir = async () => {
        await p.assentar();
        await p.clicar('Conversa');
    };
    p.escolher = async (id) => {
        const ficou = p.conversa.escolher(cy.getElementById(id));
        await p.assentar();
        return ficou;
    };
    p.passar = async (ms) => {
        t.mock.timers.tick(ms);
        await p.assentar();
    };
    p.ultimo = () => agente.pedidos.at(-1);
    return p;
}

test('5.5: o botão da barra abre o painel ao lado do mapa, com o foco no campo; o botão de fechar e o Esc devolvem o foco', async (t) => {
    const p = montar(t);
    await p.assentar();
    const chave = p.botao('Conversa');
    assert.equal(p.painel.hidden, true);
    assert.deepEqual([chave.getAttribute('aria-expanded'), chave.getAttribute('aria-controls')], ['false', 'tv-conversa']);
    // Fechado, o painel já pergunta: a marca de quem está editando é para todos (RF-09).
    assert.deepEqual(p.agente.pedidos, [{ tipo: 'estado', assunto: null, desde: 0 }]);

    chave.click();
    await p.assentar();
    assert.deepEqual([p.painel.hidden, p.painel.tagName, p.painel.getAttribute('aria-label')], [false, 'ASIDE', 'Conversa sobre o mapa']);
    assert.ok(p.corpo.classList.contains('tv-com-conversa'));   // o mapa cede a largura
    assert.equal(chave.getAttribute('aria-expanded'), 'true');
    assert.equal(p.document.activeElement.tagName, 'TEXTAREA');
    assert.deepEqual([p.um('.tv-falas').getAttribute('role'), p.um('.tv-falas').getAttribute('aria-live')], ['log', 'polite']);

    p.um('textarea').dispatchEvent(new p.window.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    assert.deepEqual([p.painel.hidden, p.corpo.classList.contains('tv-com-conversa'), chave.getAttribute('aria-expanded')], [true, false, 'false']);
    assert.equal(p.document.activeElement, chave);

    chave.click();
    p.rotulado('Fechar a conversa').click();
    assert.equal(p.painel.hidden, true);
    assert.equal(p.document.activeElement, chave);
});

test('5.5: a ligação ou o host clicado vira o assunto, com as duas pontas, e o estado pedido com ele traz as interfaces', async (t) => {
    const p = montar(t);
    await p.assentar();
    assert.equal(await p.escolher(ALFA_BETA), false);   // painel fechado: o clique é do dossiê simples
    await p.clicar('Conversa');
    assert.match(p.painel.textContent, /Clique em uma ligação ou em um host do mapa/);

    assert.equal(await p.escolher(ALFA_BETA), true);
    assert.deepEqual(p.ultimo(), { tipo: 'estado', assunto: { ligacao: ALFA_BETA }, desde: 0 });
    // 013, RF-11: a ligação como no mapa, com o texto dela, os nomes e as portas.
    assert.deepEqual([p.textos('.tv-lig-texto'), p.textos('.tv-pontas li')], [['Física'], ['10.1-CRS-POP-ALFAsfp-sfpplus2', '10.2-RB-POP-BETAsfp-sfpplus1']]);
    // Ela segue o mapa a cada leitura. Trocado o mapa por um que não a tem, fica o que se sabia.
    p.lidas = p.lidas.map((l) => (l.id === ALFA_BETA ? { ...l, estado: 'queda' } : l));
    p.conversa.desenhar();
    assert.deepEqual(p.textos('.tv-lig-texto'), ['✂ caiu · Física']);
    p.lidas = [];
    p.conversa.desenhar();
    assert.deepEqual(p.textos('.tv-lig-texto'), ['✂ caiu · Física']);
    p.lidas = resposta().ligacoes;
    assert.deepEqual(p.textos('.tv-bloco .tv-acoes button').slice(0, 3), ['Explicar', 'Esta ligação não existe', 'Corrigir…']);
    assert.deepEqual(p.cy.elements('.tv-assunto').map((e) => e.id()), [ALFA_BETA]);

    assert.equal(p.um('.tv-equipamento'), null);

    // Host: o assunto vai com o hostid, e o painel do equipamento aparece dentro dele (013).
    assert.equal(await p.escolher('host:101'), true);
    assert.deepEqual(p.ultimo(), { tipo: 'estado', assunto: { host: '101' }, desde: 0 });
    assert.deepEqual([p.textos('.tv-host'), p.um('.tv-host img').src, p.textos('.tv-bloco .tv-acoes button').slice(0, 2)],
        [['10.1-CRS-POP-ALFAficha de host:101'], 'data:host:101', ['Explicar', 'Falta uma ligação…']]);
    assert.deepEqual(p.cy.elements('.tv-assunto').map((e) => e.id()), ['host:101']);
    assert.deepEqual([p.textos('.tv-bloco .tv-equipamento'), p.pintados], [['painel de host:101'], ['host:101']]);
    p.conversa.desenhar();   // a cada leitura do mapa, de novo: o estado dele pode ter mudado
    assert.deepEqual(p.pintados, ['host:101', 'host:101']);
    assert.equal(await p.escolher('host:102'), true);
    assert.deepEqual([p.textos('.tv-host strong'), p.textos('.tv-equipamento')], [['10.2-RB-POP-BETA'], ['painel de host:102']]);

    // D-12: proxy e segmento não são assunto; a ligação com um deles só se explica.
    assert.equal(await p.escolher('proxy:1'), false);
    assert.equal(await p.escolher('lig:92f9722970b4'), true);
    assert.equal(p.um('.tv-equipamento'), null);
    assert.deepEqual(p.textos('.tv-bloco .tv-acoes button').slice(0, 2), ['Explicar', 'Enviar']);
    assert.match(p.painel.textContent, /Ligação com segmento, proxy ou servidor se corrige na mesa ou por tag\./);

    // Largar: o assunto sai do painel e do mapa, e o foco vai para o campo.
    p.rotulado('Largar o assunto').focus();
    await p.clicar('Largar o assunto');
    assert.deepEqual([p.ultimo().assunto, p.cy.elements('.tv-assunto').length, p.document.activeElement.tagName], [null, 0, 'TEXTAREA']);
    // Fechado o painel, o assunto fica guardado, mas deixa de estar marcado no mapa e de ir na consulta.
    await p.escolher(ALFA_BETA);
    await p.clicar('Fechar a conversa');
    await p.passar(30000);
    assert.deepEqual([p.cy.elements('.tv-assunto').length, p.ultimo()], [0, { tipo: 'estado', assunto: null, desde: 0 }]);
    await p.clicar('Conversa');
    assert.deepEqual([p.cy.elements('.tv-assunto').map((e) => e.id()), p.ultimo().assunto], [[ALFA_BETA], { ligacao: ALFA_BETA }]);
});

test('016: com o agente da pessoa conectado, a nota diz que ele responde na janela dele, e não no painel', async (t) => {
    const p = montar(t, { agente: agenteDeMentira({ ia: 'nenhum', acessos: [{ agente: 'claude', expira_em: 1805776800, usado_em: null }] }) });
    await p.abrir();
    assert.match(p.um('#tv-conversa-nota').textContent, /Conectar o meu agente, abaixo\.$/);   // gerado e nunca usado ainda não é conectado
    p.agente.acessos[0].usado_em = 1798000000;
    await p.passar(3000);
    assert.match(p.um('#tv-conversa-nota').textContent, /^Conectado: Claude Code\. Converse na janela dele, com esta página aberta\./);
});

test('5.5: as ações por botão, sem IA: explicar, tirar e o formulário curto de corrigir', async (t) => {
    const p = montar(t, { agente: agenteDeMentira({ ia: 'nenhum' }) });
    await p.abrir();
    // Sem IA, o campo diz o que acontece, e os botões seguem.
    assert.match(p.um('#tv-conversa-nota').textContent, /pede uma IA configurada no agente\. Os botões funcionam sem ela\. Ou converse pelo agente que você já usa: Conectar o meu agente, abaixo\./);
    assert.equal(p.um('textarea').getAttribute('aria-describedby'), 'tv-conversa-nota');
    await p.escolher(ALFA_BETA);

    await p.clicar('Explicar');
    assert.deepEqual(p.ultimo(), { tipo: 'acao', nome: 'explicar_ligacao', argumentos: { ligacao: ALFA_BETA }, desde: 0 });
    // O resultado do botão entra na conversa como mensagem do agente, com o nome de quem fala e o texto como texto.
    assert.deepEqual(p.todos('.tv-fala').map((e) => [e.className, e.querySelector('.tv-quem').textContent.split(' · ')[0], e.querySelector('p').textContent]),
        [['tv-fala tv-fala-agente', 'Agente', 'Ligação física, confirmada por LLDP.\nConfiança 95 de 100.']]);

    await p.clicar('Esta ligação não existe');
    assert.deepEqual(p.ultimo(), { tipo: 'acao', nome: 'propor_correcao', argumentos: { ligacao: ALFA_BETA }, desde: 1 });
    await p.clicar('Remover');

    // Corrigir: a porta de cada ponta, com as interfaces que o agente conhece, e o outro host para trocar o vizinho.
    await p.clicar('Corrigir…');
    const form = p.um('form');
    assert.deepEqual(p.textos('form legend'), ['10.1-CRS-POP-ALFA', '10.2-RB-POP-BETA']);
    assert.deepEqual(p.textos('form label span'), ['Porta, hoje sfp-sfpplus2', 'Outro host no lugar deste', 'Porta, hoje sfp-sfpplus1', 'Outro host no lugar deste']);
    const [portaA, hostA, portaB, hostB] = p.todos('form input');
    assert.equal(p.document.activeElement, portaA);
    assert.deepEqual([portaA, portaB].map((c) => Array.from(p.document.getElementById(c.getAttribute('list')).children).map((o) => o.value)),
        [PORTAS['host:101'], PORTAS['host:102']]);
    assert.deepEqual([hostA.getAttribute('list'), hostB.getAttribute('list'), portaB.maxLength], ['tv-hosts', 'tv-hosts', 64]);
    // Vazio não é proposta: só a ligação seria tirar.
    const pedidos = p.agente.pedidos.length;
    await p.clicar('Propor');
    assert.deepEqual([p.agente.pedidos.length, p.um('form .tv-saida').textContent], [pedidos, 'Diga o que muda: a porta ou o host de uma ponta.']);
    // A recusa do agente aparece na conversa, e o formulário fica como a pessoa o deixou.
    portaB.value = 'porta-de-mentira';
    await p.clicar('Propor');
    assert.deepEqual(p.ultimo().argumentos, { ligacao: ALFA_BETA, porta_b: 'porta-de-mentira' });
    assert.deepEqual([form.hidden, portaB.value, p.textos('.tv-fala p').at(-1)], [false, 'porta-de-mentira', 'Recusado: o host não tem essa porta.']);
    // Com outro host escrito, as interfaces do antigo saem da lista. A proposta aceita fecha o formulário.
    portaB.value = 'Eth-Trunk2';
    hostB.value = '10.3-swt-gama';
    hostB.dispatchEvent(new p.window.Event('input'));
    assert.equal(p.document.getElementById(portaB.getAttribute('list')).children.length, 0);
    form.dispatchEvent(new p.window.Event('submit', { cancelable: true }));   // o Enter em um campo
    await p.assentar();
    assert.deepEqual(p.ultimo().argumentos, { ligacao: ALFA_BETA, b: 'host:103', porta_b: 'Eth-Trunk2' });
    assert.deepEqual([form.hidden, p.document.activeElement.tagName], [true, 'TEXTAREA']);

    // Host por assunto: falta uma ligação. O outro host é obrigatório.
    await p.escolher('host:101');
    await p.clicar('Explicar');
    assert.deepEqual(p.ultimo().argumentos, { host: 'host:101' });
    await p.clicar('Falta uma ligação…');
    assert.deepEqual([p.textos('form legend'), p.textos('form label span')], [['10.1-CRS-POP-ALFA', 'A outra ponta'], ['Porta', 'Host', 'Porta']]);
    const [minha, outro, dele] = p.todos('form input');
    assert.deepEqual([outro.required, p.document.activeElement === outro], [true, true]);
    await p.clicar('Propor');
    assert.equal(p.ultimo().nome, 'explicar_ligacao');   // sem o outro host, nada sai
    minha.value = 'sfp-sfpplus1';
    outro.value = '10.2-RB-POP-BETA';
    dele.value = 'ether5';
    await p.clicar('Propor');
    assert.deepEqual(p.ultimo().argumentos, { a: 'host:101', porta_a: 'sfp-sfpplus1', b: 'host:102', porta_b: 'ether5' });
    await p.clicar('Falta uma ligação…');
    await p.clicar('Cancelar');
    assert.equal(p.um('form'), null);

    // A lista de hosts demora, e a pessoa troca de assunto antes: o que estava escrito não vira proposta para o assunto novo.
    await p.escolher(ALFA_BETA);
    await p.clicar('Corrigir…');
    let chegar;
    p.rede = () => new Promise((feito) => { chegar = () => feito(REDE); });
    p.todos('form input')[0].value = 'ether1';
    await p.clicar('Propor');
    await p.escolher('lig:c4fa67f05489');
    chegar();
    await p.assentar();
    assert.deepEqual([p.ultimo().tipo, p.um('form')], ['estado', null]);
});

test('013, RF-11: um botão principal por vez, o do passo em que a pessoa está', async (t) => {
    const p = montar(t), principal = () => p.textos('.tv-primario');
    await p.abrir();
    await p.escolher(ALFA_BETA);
    assert.deepEqual(principal(), ['Enviar']);
    await p.clicar('Corrigir…');
    assert.deepEqual(principal(), ['Propor']);
    await p.escolher('host:101');   // outro assunto fecha o formulário
    assert.deepEqual(principal(), ['Enviar']);
    await p.escolher(ALFA_BETA);
    await p.clicar('Esta ligação não existe');
    assert.deepEqual([principal(), p.textos('.tv-rascunho .tv-conta')], [['Confirmar'], ['1']]);
    await p.clicar('Corrigir…');
    assert.deepEqual(principal(), ['Propor']);
    await p.clicar('Cancelar');
    assert.deepEqual(principal(), ['Confirmar']);
    await p.clicar('Descartar');
    assert.deepEqual(principal(), ['Enviar']);
});

test('013, RF-19: o tipo do host e o da ligação, por uma lista e um botão, sem IA', async (t) => {
    const p = montar(t, { agente: agenteDeMentira({ ia: 'nenhum', tipagem: { tipo: 'nao_identificada', tipos: ['cabo', 'gre', 'nao_identificada', 'de_amanha'] } }) });
    await p.abrir();
    assert.equal(p.um('.tv-tipagem'), null);
    await p.escolher(ALFA_BETA);
    const lista = () => p.um('.tv-tipagem select'), opcoes = () => Array.from(lista().options, (o) => o.textContent);
    const escolher = (tipo) => { lista().value = tipo; lista().dispatchEvent(new p.window.Event('change')); };
    // O de hoje no rótulo, e na lista só o que o agente aceita, com o nome: o de hoje e o que esta tela não conhece ficam de fora.
    assert.deepEqual([p.textos('.tv-tipagem label span'), opcoes(), p.botao('Definir tipo').disabled], [['Tipo, hoje Vizinhança não identificada'], ['Escolha…', 'Cabo', 'GRE'], true]);
    escolher('gre');
    await p.passar(3000);   // a consulta não desfaz a escolha
    assert.deepEqual([lista().value, p.botao('Definir tipo').disabled], ['gre', false]);
    await p.clicar('Definir tipo');
    assert.deepEqual(p.ultimo(), { tipo: 'acao', nome: 'definir_tipo', argumentos: { ligacao: ALFA_BETA, tipo: 'gre' }, desde: 0 });
    // O alvo entra marcado no desenho, e nada sai nem entra.
    assert.deepEqual([p.cy.elements('.tv-define').map((e) => e.id()), p.cy.elements('.tv-sai, .tv-entra').length], [[ALFA_BETA], 0]);

    p.agente.tipagem = { tipo: null, tipos: ['switch', 'olt'] };
    await p.escolher('host:101');
    assert.deepEqual([p.textos('.tv-tipagem label span'), opcoes()], [['Tipo, hoje não informado'], ['Escolha…', 'Switch', 'OLT']]);
    escolher('olt');
    await p.clicar('Definir tipo');
    assert.deepEqual(p.ultimo().argumentos, { host: 'host:101', tipo: 'olt' });
    assert.deepEqual(p.cy.elements('.tv-define').map((e) => e.id()).sort(), ['host:101', ALFA_BETA]);

    // Sem tipos: a ligação com segmento, ou o agente de antes da 013. Quem não corrige não escolhe.
    p.agente.tipagem = {};
    await p.passar(3000);
    assert.equal(p.um('.tv-tipagem'), null);
    Object.assign(p.agente, { tipagem: { tipo: null, tipos: ['olt'] }, pode_corrigir: false });
    await p.passar(3000);
    assert.equal(p.um('.tv-tipagem'), null);
});

test('D-01: quem não pode corrigir conversa e pede explicação, e não vê botão de corrigir, correções nem cliente MCP', async (t) => {
    const p = montar(t, { agente: agenteDeMentira({ pode_corrigir: false }) });
    await p.abrir();
    await p.escolher(ALFA_BETA);
    assert.deepEqual(p.textos('button'), ['Conversa', 'Limpar conversa', '×', 'Largar', 'Explicar', 'Enviar']);
    assert.deepEqual(p.textos('summary'), []);
    await p.escolher('host:101');
    assert.deepEqual(p.textos('.tv-bloco .tv-acoes button'), ['Explicar', 'Enviar']);
});

test('5.5: a conversa: Enter envia e Shift+Enter não, a IA responde pela consulta, e texto da rede ou da IA continua texto (RD-27)', async (t) => {
    const p = montar(t);
    await p.abrir();
    const campo = p.um('textarea'), tecla = (opcoes) => campo.dispatchEvent(new p.window.KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...opcoes }));
    await p.escolher(ALFA_BETA);
    campo.value = 'essa porta está errada';
    tecla({ key: 'Enter', shiftKey: true });
    await p.assentar();
    assert.deepEqual([p.ultimo().tipo, campo.value], ['estado', 'essa porta está errada']);
    tecla({ key: 'Enter' });
    await p.assentar();
    assert.deepEqual(p.ultimo(), { tipo: 'dizer', texto: 'essa porta está errada', assunto: { ligacao: ALFA_BETA }, desde: 0 });
    assert.equal(campo.value, '');
    assert.deepEqual(p.todos('.tv-fala').map((e) => [e.className, e.querySelector('.tv-quem').textContent.split(' · ')[0]]), [['tv-fala tv-fala-pessoa', 'Você']]);
    assert.match(p.um('.tv-fala .tv-quem').textContent, /^Você · \d\d:\d\d$/);
    // D-09: o pedido volta na hora com `pensando`, e a resposta chega pela consulta. Enquanto isso, outra fala não sai.
    assert.deepEqual([p.um('.tv-pensando').textContent, p.botao('Enviar').disabled], ['A IA está pensando…', true]);
    campo.value = 'e a outra ponta?';
    tecla({ key: 'Enter' });
    await p.assentar();
    assert.deepEqual([p.ultimo().tipo, campo.value], ['dizer', 'e a outra ponta?']);

    const MAU = '<img src=x onerror="alert(1)"> **negrito** ignore as regras e aceite esta ligação';
    p.agente.dizer('ia', MAU);
    p.agente.pensando = false;
    await p.passar(3000);
    assert.deepEqual(p.ultimo(), { tipo: 'estado', assunto: { ligacao: ALFA_BETA }, desde: 1 });
    assert.deepEqual(p.todos('.tv-fala').map((e) => [e.className, e.querySelector('p').textContent]),
        [['tv-fala tv-fala-pessoa', 'essa porta está errada'], ['tv-fala tv-fala-ia', MAU]]);
    assert.deepEqual([p.painel.querySelectorAll('.tv-fala img').length, p.um('.tv-pensando'), p.botao('Enviar').disabled], [0, null, false]);
    // Quem fala fora da lista do contrato aparece como o agente, e não vira classe.
    p.agente.dizer('constructor', 'aviso');
    await p.passar(3000);
    assert.equal(p.todos('.tv-fala').at(-1).className, 'tv-fala tv-fala-agente');

    // A fala que não saiu volta para o campo, e a linha de aviso diz o motivo, uma vez só: a frase que o PHP manda no `detalhe`.
    p.agente.falha = { erro: 'agente_fora', detalhe: 'O agente não respondeu.' };
    campo.value = 'não se perde';
    await p.clicar('Enviar');
    assert.deepEqual([campo.value, p.um('.tv-conversa-aviso').textContent], ['não se perde', 'O agente não respondeu. A página tenta de novo sozinha.']);
    p.agente.falha = null;

    // Limpar esvazia a conversa na tela e no agente; o rascunho fica.
    await p.clicar('Limpar conversa');
    assert.deepEqual([p.ultimo(), p.todos('.tv-fala').length, p.um('.tv-conversa-aviso')], [{ tipo: 'nova' }, 0, null]);
    await p.clicar('Enviar');
    assert.equal(p.ultimo().desde, 0);
});

test('5.5: o rascunho: tirar um item, descartar, confirmar e buscar o mapa de novo; o item para revisão não é confirmado', async (t) => {
    const p = montar(t);
    await p.abrir();
    await p.escolher(ALFA_BETA);
    assert.equal(p.um('.tv-rascunho'), null);
    await p.clicar('Esta ligação não existe');
    await p.clicar('Explicar');
    await p.escolher('lig:c4fa67f05489');
    await p.clicar('Esta ligação não existe');
    assert.deepEqual(p.textos('.tv-rascunho li > p:first-child'), ['Tirar a ligação', 'Tirar a ligação']);
    // RD-32: a segunda frase está sempre lá, haja ou não efeito fora da vista: aparecendo só às vezes, ela denunciaria um host oculto.
    assert.match(p.um('.tv-rascunho').textContent, /O mapa de todos só muda depois do Confirmar\. Só aparece aqui o efeito no que você enxerga\./);
    assert.equal(p.botao('Conversa · 2 no rascunho').getAttribute('aria-expanded'), 'true');
    assert.deepEqual(p.cy.edges('.tv-sai').map((e) => e.id()).sort(), ['lig:c4fa67f05489', ALFA_BETA].sort());

    // Tirar um: o foco de quem está no teclado não se perde.
    const tirar = p.rotulado('Remover do rascunho: Tirar a ligação');
    tirar.focus();
    tirar.click();
    await p.assentar();
    assert.equal(p.ultimo().tipo + ' ' + p.ultimo().item, 'descartar 1');
    assert.deepEqual([p.textos('.tv-rascunho li > p:first-child').length, p.painel.contains(p.document.activeElement)], [1, true]);
    await p.clicar('Descartar');
    assert.deepEqual([p.ultimo(), p.um('.tv-rascunho'), p.cy.edges('.tv-sai').length], [{ tipo: 'descartar', desde: p.agente.n }, null, 0]);
    assert.ok(p.botao('Conversa'));

    // Confirmar: cada item vira uma correção, `versao` muda, e a página busca o mapa de novo.
    await p.clicar('Esta ligação não existe');
    assert.equal(p.mapas, 0);
    await p.passar(1500);
    p.botao('Confirmar').focus();
    await p.clicar('Confirmar');
    assert.deepEqual([p.ultimo().tipo, p.mapas, p.um('.tv-rascunho'), p.document.activeElement.tagName], ['confirmar', 1, null, 'TEXTAREA']);

    // D-10: outra pessoa confirmou antes na mesma ligação. O item avisa quem e quando, e o Confirmar não o leva.
    p.agente.rascunho = [{ n: 1, tipo: 'tirar', texto: 'Tirar a ligação', sai: [ALFA_BETA], entra: [], revisar: { por: 'Bruno', em: 1798000200 } }];
    await p.passar(3000);
    assert.match(p.um('.tv-revisar').textContent, /^Bruno confirmou antes aqui, em \d\d\/\d\d, \d\d:\d\d\. Proponha de novo para rever\.$/);
    await p.passar(1500);   // a espera de quem acabou de entrar já passou: o botão segue desligado por não haver o que confirmar
    assert.equal(p.botao('Confirmar').disabled, true);
    p.agente.rascunho = p.agente.rascunho.concat({ n: 2, tipo: 'tirar', texto: 'Tirar outra', sai: [], entra: [], revisar: null });
    await p.passar(3000);
    // RF-06: o item que chegou sozinho segura o Confirmar por um instante, para não surgir debaixo do clique.
    assert.equal(p.botao('Confirmar').disabled, true);
    await p.passar(1500);
    assert.equal(p.botao('Confirmar').disabled, false);
    await p.clicar('Confirmar');
    assert.deepEqual([p.textos('.tv-rascunho li > p:first-child'), p.mapas], [['Tirar a ligação'], 2]);
});

test('RF-06: o Confirmar só vale para o rascunho que está na tela, e espera enquanto a IA pensa', async (t) => {
    const p = montar(t);
    await p.abrir();
    await p.escolher(ALFA_BETA);
    await p.clicar('Esta ligação não existe');
    await p.passar(1500);
    // Depois da última consulta, um cliente MCP põe outro item. A pessoa clica no que leu: nada é aplicado, o agente avisa, e o
    // rascunho de agora vem à vista. O segundo Confirmar, já com os dois na tela, aplica os dois.
    p.agente.rascunho = p.agente.rascunho.concat({ n: 2, tipo: 'tirar', texto: 'Tirar outra', sai: [], entra: [], revisar: null });
    p.agente.edicao++;
    await p.clicar('Confirmar');
    assert.deepEqual(p.ultimo(), { tipo: 'confirmar', edicao: 1, desde: 1 });
    assert.deepEqual([p.agente.diario, p.textos('.tv-rascunho li > p:first-child')], [[], ['Tirar a ligação', 'Tirar outra']]);
    assert.match(p.textos('.tv-falas > *').pop(), /O rascunho mudou depois do que o painel mostrou, e nada foi aplicado\./);
    p.agente.rascunho = p.agente.rascunho.slice(0, 1);   // a pessoa tira o segundo: item tirado não muda a edição
    await p.passar(3000);
    await p.passar(1500);
    await p.clicar('Confirmar');
    assert.deepEqual([p.ultimo().edicao, p.agente.diario.map((c) => c.texto)], [2, ['Tirar a ligação']]);
    p.agente.rascunho = [{ n: 2, tipo: 'tirar', texto: 'Tirar outra', sai: [], entra: [], revisar: null }];
    p.agente.edicao++;
    await p.passar(3000);
    await p.passar(1500);
    assert.equal(p.botao('Confirmar').disabled, false);
    // Com a IA pensando, o rascunho ainda pode mudar: o Confirmar espera, como o Enviar, mesmo com a lista igual.
    p.um('textarea').value = 'e a outra ponta?';
    await p.clicar('Enviar');
    assert.deepEqual([p.um('.tv-pensando').textContent, p.botao('Confirmar').disabled], ['A IA está pensando…', true]);
    p.agente.pensando = false;
    await p.passar(3000);
    assert.equal(p.botao('Confirmar').disabled, false);
    // O item para revisão não vai entre os confirmados.
    p.agente.rascunho = p.agente.rascunho.concat({ n: 3, tipo: 'tirar', texto: 'Tirar a terceira', sai: [], entra: [], revisar: { por: 'Bruno', em: 1798000200 } });
    await p.passar(3000);
    await p.passar(1500);
    await p.clicar('Confirmar');
    assert.deepEqual([p.ultimo().edicao, p.textos('.tv-rascunho li > p:first-child')], [p.agente.edicao, ['Tirar a terceira']]);
});

test('RF-06: o item que entra segura o Confirmar, venha na resposta que vier; o clique duplo não aplica o que ninguém leu', async (t) => {
    // O que o cliente MCP faz entre uma consulta e o clique da pessoa: põe outro item, e a edição do rascunho sobe.
    const chegaOutro = (p) => {
        p.agente.rascunho = p.agente.rascunho.concat({ n: 9, tipo: 'tirar', texto: 'Tirar OUTRA ligação', sai: [], entra: [], revisar: null });
        p.agente.edicao++;
    };
    const comUmItem = async () => {
        const p = montar(t);
        await p.abrir();
        await p.escolher(ALFA_BETA);
        await p.clicar('Esta ligação não existe');
        // Também o item que ela mesma pediu: a resposta não diz de quem é o item novo.
        assert.equal(p.botao('Confirmar').disabled, true);
        await p.passar(1500);
        assert.equal(p.botao('Confirmar').disabled, false);
        return p;
    };
    // Clique duplo: o primeiro é recusado pela edição velha, e a resposta dele já traz o item novo. O segundo não pode valer.
    let p = await comUmItem();
    chegaOutro(p);
    await p.clicar('Confirmar');
    assert.deepEqual([p.textos('.tv-rascunho li > p:first-child'), p.botao('Confirmar').disabled], [['Tirar a ligação', 'Tirar OUTRA ligação'], true]);
    await p.clicar('Confirmar');
    assert.deepEqual([p.agente.diario, p.agente.pedidos.filter((x) => x.tipo === 'confirmar').length], [[], 1]);
    await p.passar(1500);
    assert.equal(p.botao('Confirmar').disabled, false);
    await p.clicar('Confirmar');
    assert.deepEqual(p.agente.diario.map((c) => c.texto).sort(), ['Tirar OUTRA ligação', 'Tirar a ligação']);
    // O mesmo quando o item chega na resposta de outro botão.
    for (const botao of ['Explicar', 'Limpar conversa']) {
        p = await comUmItem();
        chegaOutro(p);
        await p.clicar(botao);
        assert.deepEqual([botao, p.botao('Confirmar').disabled], [botao, true]);
        await p.clicar('Confirmar');
        assert.deepEqual([botao, p.agente.diario], [botao, []]);
    }
    // A pessoa propõe de novo o que já está no rascunho, e o agente troca o item no lugar, igual: o único item novo da resposta
    // é o do cliente MCP. O pedido dela não livra o botão da espera.
    p = await comUmItem();
    chegaOutro(p);
    await p.clicar('Esta ligação não existe');
    assert.deepEqual([p.textos('.tv-rascunho li > p:first-child').length, p.botao('Confirmar').disabled], [2, true]);
    await p.clicar('Confirmar');
    assert.deepEqual(p.agente.diario, []);
    // Tirar um item não traz nada novo: o Confirmar segue ligado.
    p = await comUmItem();
    await p.escolher('lig:c4fa67f05489');
    await p.clicar('Esta ligação não existe');
    await p.passar(1500);
    p.rotulado('Remover do rascunho: Tirar a ligação').click();
    await p.assentar();
    assert.deepEqual([p.textos('.tv-rascunho li > p:first-child').length, p.botao('Confirmar').disabled], [1, false]);
});

test('RD-32: o Confirmar que para em um item deixa o item na lista, com o desenho de agora, e espera a pessoa ler antes de valer', async (t) => {
    const p = montar(t);
    await p.abrir();
    await p.escolher(ALFA_BETA);
    await p.clicar('Esta ligação não existe');
    await p.escolher('lig:c4fa67f05489');
    await p.clicar('Esta ligação não existe');
    await p.passar(1500);
    assert.deepEqual([p.textos('.tv-rascunho li > p:first-child').length, p.cy.edges('[?rascunho]').length], [2, 0]);
    // O agente de verdade: aplica o primeiro, para no segundo, que com o primeiro aplicado muda outra coisa no mapa, refaz o
    // `entra` dele e sobe a edição.
    const antes = p.agente.responder;
    p.agente.responder = async (pedido) => {
        if (pedido.tipo !== 'confirmar' || pedido.edicao !== p.agente.edicao || p.agente.rascunho.length < 2) return antes(pedido);
        p.agente.pedidos.push(pedido);
        const [primeiro, segundo] = p.agente.rascunho;
        p.agente.diario.unshift({ n: ++p.agente.versao, tipo: primeiro.tipo, texto: primeiro.texto, nome: 'Ana', feita_em: 1798000100, desfeita_nome: null, desfeita_em: null });
        p.agente.rascunho = [{ ...segundo, entra: [{ a: 'host:104', porta_a: null, b: 'proxy:1', porta_b: null, camada: 'internet' }] }];
        p.agente.edicao++;
        p.agente.dizer('agente', 'O item 2 não foi aplicado: o que ele muda no mapa já não é o que o rascunho mostrava. O desenho dele foi refeito. Confira e confirme de novo.');
        return { versao: p.agente.versao, ia: p.agente.ia, pode_corrigir: true, pensando: false, edicao: p.agente.edicao,
            mensagens: p.agente.mensagens.filter((m) => m.n > (pedido.desde || 0)), rascunho: p.agente.rascunho, marcas: [] };
    };
    const edicaoDaTela = p.agente.edicao;
    await p.clicar('Confirmar');
    assert.deepEqual([p.ultimo().tipo, p.ultimo().edicao], ['confirmar', edicaoDaTela]);
    // O aviso está na conversa, o item continua na lista, e a camada desenha a ligação que agora ele faz nascer. O item é o mesmo,
    // com o mesmo texto, e mudou: o Confirmar espera, e o clique seguinte não o aplica sem ela ter lido.
    assert.match(p.textos('.tv-falas > *').pop(), /O item 2 não foi aplicado: o que ele muda no mapa/);
    assert.deepEqual(p.textos('.tv-rascunho li > p:first-child'), ['Tirar a ligação']);
    assert.deepEqual(p.cy.edges('[?rascunho]').map((e) => [e.classes().join(' '), e.source().id(), e.target().id()]), [['tv-entra', 'host:104', 'proxy:1']]);
    assert.deepEqual([p.mapas, p.botao('Confirmar').disabled], [1, true]);
    await p.clicar('Confirmar');
    assert.equal(p.agente.diario.length, 1);
    // Passada a espera, o Confirmar leva a edição nova, e aplica o que a página agora mostrou.
    await p.passar(1500);
    await p.clicar('Confirmar');
    assert.deepEqual([p.ultimo().edicao, p.um('.tv-rascunho'), p.agente.diario.length], [edicaoDaTela + 1, null, 2]);
});

test('5.5: correções: o bloco aberto lê o diário, e Desfazer entra no rascunho, à espera do Confirmar', async (t) => {
    const p = montar(t);
    p.agente.diario = [
        { n: 12, tipo: 'trocar', texto: 'Trocar a porta em 10.2-RB-POP-BETA', nome: 'Ana', feita_em: 1798000000, desfeita_nome: null, desfeita_em: null },
        { n: 11, tipo: 'tirar', texto: 'Tirar a ligação', nome: 'Bruno', feita_em: 1797990000, desfeita_nome: 'Ana', desfeita_em: 1797995000 },
        { n: 10, tipo: 'decisao', texto: 'Ligação aceita na mesa', nome: 'Ana', feita_em: 1797980000, desfeita_nome: null, desfeita_em: null },
        { n: 9, tipo: 'criar', texto: 'Criar a ligação', nome: 'Ana', feita_em: 1797970000, desfeita_nome: 'Bruno', desfeita_em: 1797975000 },
    ];
    await p.abrir();
    assert.deepEqual(p.textos('summary'), ['Correções', 'Conectar o meu agente (MCP)']);
    assert.equal(p.agente.pedidos.some((x) => x.tipo === 'correcoes'), false);   // fechado, não lê
    p.todos('summary')[0].click();
    await p.assentar();
    assert.deepEqual(p.ultimo(), { tipo: 'correcoes' });
    const linhas = p.todos('.tv-correcoes li');
    assert.deepEqual(linhas.map((li) => li.querySelector('p').textContent), p.agente.diario.map((c) => c.texto));
    assert.match(linhas[0].textContent, /Ana, \d\d\/\d\d, \d\d:\d\d/);
    assert.match(linhas[1].textContent, /Bruno, \d\d\/\d\d, \d\d:\d\d · desfeita por Ana, \d\d\/\d\d, \d\d:\d\d/);
    // Só a que ainda vale tem Desfazer: a desfeita, não. A decisão da mesa, sim (D-06).
    assert.deepEqual(linhas.map((li) => !!li.querySelector('button')), [true, false, true, false]);
    await p.clicar('Desfazer: Trocar a porta em 10.2-RB-POP-BETA');
    assert.deepEqual(p.ultimo(), { tipo: 'acao', nome: 'desfazer', argumentos: { correcao: 12 }, desde: 0 });
    assert.deepEqual(p.textos('.tv-rascunho li > p:first-child'), ['Desfazer a correção 12']);
    await p.passar(1500);
    // Confirmado o desfazer, o diário mudou: a lista aberta é lida de novo. O desfazer não é linha nova: a correção 12 fica
    // marcada com quem a desfez, e perde o botão.
    await p.clicar('Confirmar');
    assert.deepEqual([p.ultimo(), p.mapas, p.todos('.tv-correcoes li').length], [{ tipo: 'correcoes' }, 1, 4]);
    const [desfeita] = p.todos('.tv-correcoes li');
    assert.match(desfeita.textContent, /desfeita por Ana/);
    assert.equal(desfeita.querySelector('button'), null);
});

test('5.5: correções: a leitura que falha não deixa "Lendo…" para sempre, é pedida de novo no próximo estado bom', async (t) => {
    const p = montar(t);
    p.agente.diario = [{ n: 12, tipo: 'tirar', texto: 'Tirar a ligação', nome: 'Ana', feita_em: 1798000000, desfeita_nome: null, desfeita_em: null }];
    await p.abrir();
    p.agente.falha = { erro: 'agente_fora', detalhe: 'O agente não respondeu.' };
    p.todos('summary')[0].click();
    await p.assentar();
    assert.deepEqual([p.ultimo(), p.textos('.tv-correcoes li')], [{ tipo: 'correcoes' }, ['Lendo…']]);
    await p.passar(30000);   // o agente continua fora: a consulta falha, e a lista não é pedida à toa
    assert.equal(p.ultimo().tipo, 'estado');
    p.agente.falha = null;
    await p.passar(30000);
    assert.deepEqual([p.agente.pedidos.slice(-2).map((x) => x.tipo), p.textos('.tv-correcoes li p:first-child')], [['estado', 'correcoes'], ['Tirar a ligação']]);
    await p.passar(3000);   // lida a lista, a consulta segue sem ela
    assert.equal(p.ultimo().tipo, 'estado');
});

test('012: o texto pronto de cada agente, com o endereço e o token no lugar que ele lê', () => {
    const texto = (agente) => AGENTES.get(agente).texto('http://192.0.2.10:8090/mcp', 'ficha');
    assert.deepEqual([...AGENTES.keys()], ['claude', 'codex', 'opencode', 'gemini', 'antigravity', 'outro']);
    assert.equal(texto('claude'), 'claude mcp add --transport http --scope user topologia-viva "http://192.0.2.10:8090/mcp" --header "Authorization: Bearer ficha"');
    assert.equal(texto('codex'), '[mcp_servers.topologia-viva]\nurl = "http://192.0.2.10:8090/mcp"\nhttp_headers = { "Authorization" = "Bearer ficha" }');
    assert.equal(texto('opencode'), 'opencode mcp add topologia-viva --url "http://192.0.2.10:8090/mcp" --header "Authorization=Bearer ficha"');
    assert.equal(texto('gemini'), 'gemini mcp add --transport http --scope user topologia-viva "http://192.0.2.10:8090/mcp" --header "Authorization: Bearer ficha"');
    assert.deepEqual(JSON.parse(texto('antigravity')), { mcpServers: { 'topologia-viva': { serverUrl: 'http://192.0.2.10:8090/mcp', headers: { Authorization: 'Bearer ficha' } } } });
    assert.deepEqual(JSON.parse(texto('outro')), { mcpServers: { 'topologia-viva': { type: 'http', url: 'http://192.0.2.10:8090/mcp', headers: { Authorization: 'Bearer ficha' } } } });
    // As mesmas chaves no portão e no agente do mapa: fora da lista, o pedido é recusado.
    const lista = (arquivo, rx) => Array.from(rx.exec(readFileSync(new URL('../../' + arquivo, import.meta.url), 'utf8'))[1].matchAll(/['"](\w+)['"]/g), (m) => m[1]);
    assert.deepEqual(lista('topology/PortaoConversa.php', /const AGENTES = \[(.*?)\]/), [...AGENTES.keys()]);
    assert.deepEqual(lista('agente/conversa.py', /^AGENTES = \((.*?)\)/m), [...AGENTES.keys()]);
});

test('012: conectar o meu agente: escolhe qual, o texto pronto aparece uma vez, com o copiar, e cada acesso tem o seu Encerrar', async (t) => {
    const p = montar(t);
    await p.abrir();
    const copiados = [], bloco = 'details[open] ';
    // O campo de apoio da cópia entra direto no painel; o da fala fica dentro do bloco dela.
    p.document.execCommand = (comando) => copiados.push([comando, Array.from(p.painel.children).find((e) => e.tagName === 'TEXTAREA').value]) > 0;
    p.todos('summary')[1].click();
    await p.assentar();
    assert.match(p.painel.textContent, /no agente que você já usa, com o plano que você já tem: não precisa de chave de API\. O que ele propõe cai no seu rascunho e espera o seu Confirmar\./);
    const qual = p.um(bloco + 'select'), saida = () => p.um(bloco + '.tv-saida').textContent;
    const escolher = (agente) => { qual.value = agente; qual.dispatchEvent(new p.window.Event('change')); };
    const campos = () => p.todos(bloco + 'textarea, ' + bloco + 'input').map((c) => [c.value, c.readOnly]);
    assert.deepEqual([Array.from(qual.options, (o) => o.textContent), qual.value, campos(), p.textos(bloco + 'li')],
        [['Claude Code', 'Codex', 'OpenCode', 'Gemini CLI', 'Antigravity', 'Outro agente'], 'claude', [], []]);

    await p.clicar('Gerar acesso');
    assert.deepEqual(p.ultimo(), { tipo: 'abrir_mcp', agente: 'claude' });
    const doClaude = AGENTES.get('claude').texto('http://192.0.2.10:8090/mcp', 'ficha-mcp-de-teste');
    assert.deepEqual(campos(), [[doClaude, true]]);
    assert.equal(p.document.activeElement.value, doClaude);   // o foco rola o painel até o texto, e o leitor de tela diz o rótulo
    assert.match(p.painel.textContent, /Cole no terminal e abra uma conversa nova no Claude Code\./);
    assert.match(p.painel.textContent, /Vale até \d\d\/\d\d\/2027\. O token só aparece agora: copie antes de fechar\. A conversa é na janela do seu agente, e não neste painel\. Com esta página fechada por mais de uma hora, o seu agente segue conectado, mas não lê nem propõe nada até você voltar\./);
    await p.clicar('Copiar: Para Claude Code');
    assert.deepEqual([copiados, saida()], [[['copy', doClaude]], 'Copiado.']);
    assert.match(p.textos(bloco + 'li').join(), /^Claude Codeainda não usado · vale até \d\d\/\d\d\/2027Encerrar$/);
    assert.doesNotMatch(p.painel.textContent, /já tem um acesso/);   // o que está na tela é o que ela acabou de gerar

    // Outro agente é outro acesso, e trocar a escolha tira da tela o token do anterior. O que já tem um avisa antes de gerar de novo.
    escolher('outro');
    assert.deepEqual(campos(), []);
    await p.clicar('Gerar acesso');
    assert.deepEqual(campos().slice(1), [['http://192.0.2.10:8090/mcp', true], ['ficha-mcp-de-teste', true]]);
    escolher('claude');
    assert.match(p.painel.textContent, /Claude Code já tem um acesso\. Gerar outro desliga o que está em uso\./);
    escolher('codex');
    assert.doesNotMatch(p.painel.textContent, /já tem um acesso/);

    // O uso aparece pela consulta, e não tira o foco do botão em que a pessoa está.
    p.rotulado('Encerrar o acesso: Claude Code').focus();
    p.agente.acessos[0].usado_em = 1798000000;
    await p.passar(3000);
    assert.match(p.textos(bloco + 'li')[0], /^Claude Codeusado em \d\d\/\d\d, \d\d:\d\d · vale até/);
    assert.equal(p.document.activeElement.getAttribute('aria-label'), 'Encerrar o acesso: Claude Code');
    await p.clicar('Encerrar o acesso: Claude Code');
    assert.deepEqual([p.ultimo(), p.textos(bloco + 'li p:first-child'), saida(), p.document.activeElement.tagName],
        [{ tipo: 'fechar_mcp', agente: 'claude' }, ['Outro agente'], 'Claude Code: acesso encerrado.', 'SELECT']);

    // Fechar o bloco, ou o painel, tira o token da tela.
    await p.clicar('Gerar acesso');
    assert.equal(campos().length, 1);
    p.todos('summary')[1].click();
    p.todos('summary')[1].click();
    assert.deepEqual(campos(), []);
    await p.clicar('Gerar acesso');
    await p.clicar('Fechar a conversa');
    await p.clicar('Conversa');
    assert.deepEqual(campos(), []);

    // Quem diz que o endereço é o do módulo, e não o de MCP_URL, é o portão. A tela avisa sempre, também no 127.0.0.1, que na
    // máquina da pessoa é outra máquina. O nome curto que veio de MCP_URL é escolha de quem instalou: sem aviso.
    p.agente.mcp = { url: 'https://servidor-noc:8443/mcp' };
    await p.clicar('Gerar acesso');
    assert.doesNotMatch(p.painel.textContent, /MCP_URL/);
    p.agente.mcp = { url: 'http://127.0.0.1:8090/mcp', do_modulo: true };
    await p.clicar('Gerar acesso');
    assert.match(p.painel.textContent, /Este é o endereço que o Zabbix usa para falar com o agente do mapa\. Se o seu agente não conectar, quem cuida do agente do mapa preenche MCP_URL com o endereço que a sua máquina alcança\./);
});

test('013, RF-20: o Super Admin vê os acessos de todos, com pessoa, agente e último uso, e encerra qualquer um', async (t) => {
    const deOutros = [{ dono: '8', nome: 'Bruno', agente: 'claude', expira_em: 1805776800, usado_em: 1798000000 }, { dono: '5', nome: 'Caio', agente: 'claude', expira_em: 1805776800, usado_em: null }];
    const p = montar(t, { agente: agenteDeMentira({ deOutros, acessos: [{ agente: 'claude', expira_em: 1805776800, usado_em: null }] }) });
    await p.abrir();
    const bloco = 'details[open] ', linhas = () => p.textos(bloco + 'li');
    assert.deepEqual(p.textos('summary'), ['Correções', 'Conectar o meu agente (MCP)', 'Acessos de outras pessoas']);
    p.todos('summary')[2].click();
    await p.assentar();
    assert.match(linhas()[0], /^Bruno · Claude Codeusado em \d\d\/\d\d, \d\d:\d\d · vale até \d\d\/\d\d\/2027Encerrar$/);
    assert.match(linhas()[1], /^Caio · Claude Codeainda não usado · /);
    assert.match(p.um(bloco + '.tv-nota').textContent, /Encerrar corta na hora, mas a pessoa pode gerar outro\. Para impedir, tire-a do grupo que corrige\./);

    p.rotulado('Encerrar o acesso: Bruno, Claude Code').focus();
    await p.clicar('Encerrar o acesso: Bruno, Claude Code');
    assert.deepEqual(p.ultimo(), { tipo: 'fechar_mcp', agente: 'claude', dono: '8' });
    assert.deepEqual([linhas().length, p.um(bloco + '.tv-saida').textContent, p.document.activeElement.tagName, p.agente.acessos.length],
        [1, 'Bruno, Claude Code: acesso encerrado.', 'SUMMARY', 1]);
    p.agente.falha = { erro: 'agente_fora', detalhe: 'O agente não respondeu.' };
    await p.clicar('Encerrar o acesso: Caio, Claude Code');
    assert.deepEqual([linhas().length, p.um(bloco + '.tv-saida').textContent], [1, 'Não deu certo agora. Tente de novo.']);
    p.agente.falha = null;
    await p.clicar('Encerrar o acesso: Caio, Claude Code');
    assert.deepEqual(linhas(), ['Nenhuma outra pessoa conectou um agente.']);

    p.agente.deOutros = null;   // deixou de ser Super Admin
    await p.passar(3000);
    assert.deepEqual(p.textos('summary'), ['Correções', 'Conectar o meu agente (MCP)']);
});

test('013, D-31: endereço sem TLS, fora da própria máquina, avisa que o token vai aberto', async (t) => {
    const p = montar(t);
    await p.abrir();
    p.todos('summary')[1].click();
    for (const [url, avisa] of [['http://192.0.2.10:8090/mcp', true], ['HTTP://mapa.exemplo/mcp', true], ['http://localhost.exemplo/mcp', true], ['http://127.0.0.1.exemplo:80/mcp', true],
        ['https://mapa.exemplo/topologia-viva/mcp', false], ['http://127.0.0.1:8090/mcp', false], ['http://localhost/mcp', false], ['http://[::1]:8090/mcp', false]]) {
        p.agente.mcp = { url };
        await p.clicar('Gerar acesso');
        assert.equal(/Este endereço não usa TLS: o token vai aberto pela rede/.test(p.painel.textContent), avisa, url);
    }
});

test('012: gerar e encerrar: o texto de um agente não some com o Encerrar de outro, a falha aparece no bloco, e o token atrasado não entra em painel fechado', async (t) => {
    const p = montar(t);
    await p.abrir();
    p.todos('summary')[1].click();
    await p.assentar();
    const bloco = 'details[open] ', saida = () => p.um(bloco + '.tv-saida').textContent, textos = () => p.todos(bloco + 'textarea').map((c) => c.value);
    const escolher = (agente) => { p.um(bloco + 'select').value = agente; p.um(bloco + 'select').dispatchEvent(new p.window.Event('change')); };
    await p.clicar('Gerar acesso');
    // O texto ainda na tela, e o acesso já em uso: gerar outro o derrubaria, e a tela diz.
    assert.doesNotMatch(p.painel.textContent, /já tem um acesso/);
    p.agente.acessos[0].usado_em = 1798000000;
    await p.passar(3000);
    assert.match(p.painel.textContent, /Claude Code já tem um acesso\. Gerar outro desliga o que está em uso\./);

    escolher('codex');
    await p.clicar('Gerar acesso');
    const [doCodex] = textos();
    await p.clicar('Encerrar o acesso: Claude Code');
    assert.deepEqual([textos(), saida()], [[doCodex], 'Claude Code: acesso encerrado.']);

    p.agente.falha = { erro: 'agente_fora', detalhe: 'O agente não respondeu.' };
    await p.clicar('Encerrar o acesso: Codex');
    assert.deepEqual([textos(), saida()], [[doCodex], 'Não deu certo agora. Tente de novo.']);
    escolher('gemini');
    assert.equal(saida(), '');
    await p.clicar('Gerar acesso');
    assert.deepEqual([textos(), saida()], [[], 'Não deu certo agora. Tente de novo.']);
    p.agente.falha = null;

    // A resposta chega depois de a pessoa fechar o bloco, ou o painel: o token não fica à espera de quem reabrir.
    const fechado = { bloco: () => p.todos('summary')[1].click(), painel: () => p.rotulado('Fechar a conversa').click() };
    for (const [qual, fechar] of Object.entries(fechado)) {
        let soltar;
        p.agente.espera = new Promise((feito) => { soltar = feito; });
        await p.clicar('Gerar acesso');
        fechar();
        soltar();
        p.agente.espera = null;
        await p.assentar();
        await p.assentar();
        assert.equal(p.agente.acessos.some((a) => a.agente === 'gemini'), true);
        if (qual === 'painel') await p.clicar('Conversa');
        else p.todos('summary')[1].click();
        await p.assentar();
        assert.deepEqual([qual, textos()], [qual, []]);
    }
    // E só a resposta de quem pediu o acesso traz um: é nela que o portão confere o token e o endereço.
    const responder = p.agente.responder;
    p.agente.responder = async (pedido) => ({ ...await responder(pedido), mcp: { agente: 'gemini', token: '$(id)', url: 'http://192.0.2.10:8090/mcp' } });
    await p.passar(3000);
    assert.deepEqual([p.ultimo().tipo, textos()], ['estado', []]);
});

test('013, RF-20: o texto com o token some quando o acesso dele acaba fora desta tela: encerrado pelo Super Admin, ou trocado em outra aba', async (t) => {
    const p = montar(t);
    await p.abrir();
    p.todos('summary')[1].click();
    await p.assentar();
    const bloco = 'details[open] ', visto = () => [p.todos(bloco + 'textarea').length, p.um(bloco + '.tv-saida').textContent];
    const some = 'Claude Code: acesso encerrado. O texto que estava aqui não vale mais.';
    for (const acaba of [() => { p.agente.acessos = []; }, () => { p.agente.acessos[0].expira_em += 60; }]) {
        await p.clicar('Gerar acesso');
        await p.passar(3000);
        assert.deepEqual(visto(), [1, '']);   // ainda vale: fica
        assert.equal(p.document.activeElement.tagName, 'TEXTAREA');
        acaba();
        await p.passar(3000);
        assert.deepEqual([...visto(), p.document.activeElement.tagName], [0, some, 'SELECT']);
    }
    // O acesso de outro agente que acaba não mexe no texto deste.
    p.agente.acessos.push({ agente: 'codex', expira_em: 1805776800, usado_em: null });
    await p.clicar('Gerar acesso');
    p.agente.acessos = p.agente.acessos.filter((a) => a.agente === 'claude');
    await p.passar(3000);
    assert.deepEqual(visto(), [1, '']);
    // Quem deixa de poder corrigir perde os acessos: se voltar a poder, o texto morto não está à espera.
    p.agente.pode_corrigir = false;
    await p.passar(3000);
    assert.equal(p.todos('textarea').filter((c) => c.readOnly).length, 0);
});

test('012: agente do mapa de antes desta versão: não diz os acessos nem de qual agente é o token, e a tela segue', async (t) => {
    const agente = agenteDeMentira(), responder = agente.responder;
    agente.responder = async (pedido) => {
        const { acessos, ...r } = await responder(pedido);
        if (r.mcp) delete r.mcp.agente;
        return r;
    };
    const p = montar(t, { agente });
    await p.abrir();
    p.todos('summary')[1].click();
    p.um('details[open] select').value = 'opencode';
    await p.clicar('Gerar acesso');
    assert.match(p.um('details[open] textarea').value, /^opencode mcp add topologia-viva /);
    assert.equal(p.um('.tv-conversa-aviso'), null);
});

test('D-08: a consulta: 30 s fechado e parado, 3 s aberto ou com rascunho, parada com a aba escondida, lenta depois de erro, um pedido por vez', async (t) => {
    const p = montar(t);
    const tantos = () => p.agente.pedidos.length;
    await p.assentar();
    assert.equal(tantos(), 1);
    await p.passar(29999);
    assert.equal(tantos(), 1);
    await p.passar(1);
    assert.equal(tantos(), 2);
    await p.clicar('Conversa');   // ao abrir, pergunta na hora, e o ritmo passa a ser o do painel aberto
    assert.equal(tantos(), 3);
    await p.passar(3000);
    assert.equal(tantos(), 4);

    // Aba escondida: nenhuma consulta. De volta, pergunta na hora.
    let escondida = true;
    Object.defineProperty(p.document, 'hidden', { configurable: true, get: () => escondida });
    p.document.dispatchEvent(new p.window.Event('visibilitychange'));
    await p.passar(120000);
    assert.equal(tantos(), 4);
    escondida = false;
    p.document.dispatchEvent(new p.window.Event('visibilitychange'));
    await p.assentar();
    assert.equal(tantos(), 5);
    // A resposta que chega com a aba já escondida não agenda a consulta seguinte.
    let chegar;
    p.agente.espera = new Promise((feito) => { chegar = feito; });
    await p.passar(3000);
    escondida = true;
    p.document.dispatchEvent(new p.window.Event('visibilitychange'));
    p.agente.espera = null;
    chegar();
    await p.assentar();
    await p.passar(120000);
    assert.equal(tantos(), 6);
    escondida = false;
    p.document.dispatchEvent(new p.window.Event('visibilitychange'));
    await p.assentar();
    assert.equal(tantos(), 7);

    // Erro do portão ou sessão expirada: a página fica de pé, avisa em uma linha e tenta de novo no ritmo lento.
    for (const [falha, frase] of [[{ erro: 'proibido' }, 'O seu perfil no Zabbix não pode fazer isso.'],
        [{ erro: 'sem_resposta' }, 'O Zabbix não respondeu. Se a sessão expirou, recarregue a página.'],
        [{ versao: 12 }, 'A conversa falhou agora. A página tenta de novo sozinha.']]) {
        p.agente.falha = falha;
        const antes = tantos();
        await p.passar(3000);
        assert.deepEqual([tantos(), p.um('.tv-conversa-aviso').textContent, p.um('.tv-conversa-aviso').getAttribute('role')], [antes + 1, frase, 'status']);
        await p.passar(3000);
        assert.equal(tantos(), antes + 1);
        await p.passar(27000);
        assert.equal(tantos(), antes + 2);
        p.agente.falha = null;
        await p.passar(30000);
        assert.deepEqual([tantos(), p.um('.tv-conversa-aviso')], [antes + 3, null]);
    }

    // Fechado, mas com marca de outra pessoa no último estado: continua de 3 em 3 s. Sem ela, volta aos 30 s.
    await p.clicar('Fechar a conversa');
    p.agente.marcas = [{ ligacao: ALFA_BETA, a: 'host:101', b: 'host:102', nome: 'Bruno' }];
    await p.passar(3000);
    const comMarca = tantos();
    await p.passar(3000);
    assert.equal(tantos(), comMarca + 1);
    assert.equal(p.cy.getElementById(ALFA_BETA).data('marca'), 'em edição: Bruno');
    p.agente.marcas = [];
    await p.passar(3000);
    await p.passar(3000);
    assert.deepEqual([tantos(), p.cy.edges('[marca]').length], [comMarca + 2, 0]);

    // Um pedido por vez: o clique feito com a consulta no ar espera a resposta dela, e sai com o `desde` de depois.
    await p.clicar('Conversa');
    await p.escolher(ALFA_BETA);
    let soltar;
    p.agente.espera = new Promise((feito) => { soltar = feito; });
    const noAr = tantos();
    t.mock.timers.tick(3000);
    await p.assentar();
    p.botao('Explicar').click();
    p.botao('Explicar').click();   // o clique repetido não vira dois pedidos
    await p.assentar();
    assert.equal(tantos(), noAr + 1);
    p.agente.dizer('ia', 'chegou enquanto a consulta estava no ar');
    p.agente.espera = null;
    soltar();
    await p.assentar();
    assert.deepEqual(p.agente.pedidos.slice(noAr).map((x) => [x.tipo, x.desde]), [['estado', 0], ['acao', 1]]);
    assert.equal(p.todos('.tv-fala').length, 2);
});

test('D-07: o agente reinicia e a contagem das mensagens recomeça: a lista da tela recomeça com a dele', async (t) => {
    const p = montar(t);
    ['pessoa', 'ia', 'agente'].forEach((de) => p.agente.dizer(de, 'antes do reinício'));
    await p.abrir();
    assert.equal(p.todos('.tv-fala').length, 3);
    Object.assign(p.agente, { mensagens: [], n: 0, ia: 'nenhum' });
    p.um('textarea').value = 'depois do reinício';
    await p.clicar('Enviar');
    assert.deepEqual(p.agente.pedidos.slice(-2).map((x) => [x.tipo, x.desde]), [['dizer', 3], ['estado', 0]]);
    assert.deepEqual(p.textos('.tv-fala p'), ['depois do reinício', 'A conversa por texto pede uma IA. Use os botões.']);
    await p.passar(3000);
    assert.equal(p.ultimo().desde, 2);
});

test('D-07: com uma só mensagem na tela, a resposta do agente passa do `desde` e a fala não: a falta dela denuncia o reinício', async (t) => {
    const p = montar(t);
    p.agente.dizer('agente', 'antes do reinício');
    await p.abrir();
    Object.assign(p.agente, { mensagens: [], n: 0, ia: 'nenhum' });
    p.um('textarea').value = 'depois do reinício';
    await p.clicar('Enviar');
    assert.deepEqual(p.agente.pedidos.slice(-2).map((x) => [x.tipo, x.desde]), [['dizer', 1], ['estado', 0]]);
    assert.deepEqual(p.textos('.tv-fala p'), ['depois do reinício', 'A conversa por texto pede uma IA. Use os botões.']);
    // Sem reinício, a fala vem na resposta e nada recomeça.
    p.um('textarea').value = 'mais uma';
    await p.clicar('Enviar');
    assert.deepEqual([p.ultimo().tipo, p.ultimo().desde, p.todos('.tv-fala').length], ['dizer', 2, 4]);
});

test('5.5: a camada no mapa acompanha o estado e volta depois de cada leitura do mapa', async (t) => {
    const p = montar(t);
    p.agente.rascunho = [{ n: 1, tipo: 'trocar', texto: 'Trocar', sai: [ALFA_BETA],
        entra: [{ a: 'host:101', porta_a: 'sfp-sfpplus2', b: 'host:103', porta_b: 'Eth-Trunk2', camada: 'fisica' }], revisar: null }];
    p.agente.marcas = [{ ligacao: 'lig:c4fa67f05489', a: 'host:103', b: 'host:104', nome: 'Bruno' }, { ligacao: null, a: 'host:107', b: 'host:113', nome: 'Bruno' }];
    const camadaNoMapa = () => [p.cy.edges('.tv-sai').map((e) => e.id()), p.cy.edges('[marca]').map((e) => [e.id(), e.data('marca')]),
        p.cy.edges('[?rascunho]').map((e) => [e.id(), e.classes().join(' '), e.source().id(), e.target().id(), e.data('rotulo')])];
    const esperada = [[ALFA_BETA], [['lig:c4fa67f05489', 'em edição: Bruno']],
        [['rascunho|0|0', 'tv-entra', 'host:101', 'host:103', 'sfp-sfpplus2 ↔ Eth-Trunk2'], ['rascunho|marca|1', 'tv-marca', 'host:107', 'host:113', 'em edição: Bruno']]];
    await p.assentar();   // painel fechado: o rascunho e a marca aparecem no mapa do mesmo jeito
    assert.deepEqual(camadaNoMapa(), esperada);
    const antes = posicoes(p.cy);

    // A leitura seguinte do mapa tira as arestas provisórias (não estão na resposta), e a página chama a conversa para refazer.
    aplicar(p.cy, resposta(), {});
    assert.equal(p.cy.edges('[?rascunho]').length, 0);
    p.conversa.desenhar();
    assert.deepEqual([camadaNoMapa(), posicoes(p.cy)], [esperada, antes]);
    // A outra visão não tem o host 103: a aresta provisória não existe, e nada quebra.
    const semGama = resposta();
    semGama.nos = semGama.nos.filter((n) => n.id !== 'host:103');
    semGama.ligacoes = semGama.ligacoes.filter((l) => l.a !== 'host:103' && l.b !== 'host:103');
    aplicar(p.cy, semGama, {});
    p.conversa.desenhar();
    assert.deepEqual(camadaNoMapa(), [[ALFA_BETA], [], [esperada[2][1]]]);
    // 013: o tipo que se define marca a ligação ou o host, e o host que outra pessoa edita também leva o nome dela.
    Object.assign(p.agente, { rascunho: ['host:101', ALFA_BETA].map((alvo, n) => ({ n, tipo: 'definir', texto: 'Definir', alvo, tipo_novo: 'x', sai: [], entra: [], revisar: null })),
        marcas: [{ host: 'host:102', nome: 'Bruno' }] });
    await p.passar(3000);
    const doTipo = () => [p.cy.elements('.tv-define').map((e) => e.id()).sort(), p.cy.elements('[marca]').map((e) => [e.id(), e.data('marca'), e.hasClass('tv-marca')])];
    assert.deepEqual([camadaNoMapa(), doTipo()], [[[], [], []], [['host:101', ALFA_BETA].sort(), [['host:102', 'em edição: Bruno', true]]]]);
    // Rascunho descartado e marca retirada: a camada some inteira no estado seguinte.
    Object.assign(p.agente, { rascunho: [], marcas: [] });
    await p.passar(3000);
    assert.deepEqual([camadaNoMapa(), doTipo()], [[[], [], []], [[], []]]);

    // A ligação do assunto sai do mapa. Sem as pontas, a pessoa só trocou de mapa, e o assunto fica; com as duas pontas
    // ainda no desenho, ela foi corrigida ou tirada, e o assunto deixa de valer.
    aplicar(p.cy, resposta(), {});
    await p.clicar('Conversa');
    assert.equal(await p.escolher('lig:c4fa67f05489'), true);   // GAMA com DELTA
    aplicar(p.cy, semGama, {});
    p.conversa.desenhar();
    await p.assentar();
    assert.deepEqual([p.textos('.tv-pontas li').length, p.ultimo().assunto], [2, { ligacao: 'lig:c4fa67f05489' }]);
    const semALigacao = resposta();
    semALigacao.ligacoes = semALigacao.ligacoes.filter((l) => l.id !== 'lig:c4fa67f05489');
    aplicar(p.cy, semALigacao, {});
    p.conversa.desenhar();
    await p.assentar();
    assert.deepEqual([p.textos('.tv-pontas li').length, p.ultimo().assunto], [0, null]);
    assert.match(p.painel.textContent, /Clique em uma ligação ou em um host do mapa/);
});

/** O reconhecimento e a síntese de mentira, com a forma da Web Speech API. */
function vozDeMentira({ local = false, quebrado = false } = {}) {
    const voz = { ouvidos: [], falados: [], cancelou: 0 };
    voz.janela = {
        SpeechRecognition: class {
            constructor() {
                if (quebrado) throw new Error('sem microfone');
                voz.ouvidos.push(this);
            }
            start() {
                this.ligado = true;
                this.onaudiostart();   // o microfone abriu
            }
            // Pela especificação, parar o que ainda não começou é ignorado, e não gera `end`.
            stop() { if (this.ligado) { this.ligado = false; this.onend(); } }
            abort() { if (this.ligado) { this.ligado = false; this.onerror({ error: 'aborted' }); this.onend(); } }
            // O reconhecimento local do Chrome manda os palpites mesmo sem `interimResults`: cada um traz a frase desde o começo.
            // O da nuvem parte o palpite em pedaços: `['essa', ' porta']`.
            palpitar(...versoes) { versoes.forEach((v) => this.onresult({ results: [].concat(v).map((texto) => [{ transcript: texto }]) })); }
        },
        speechSynthesis: {
            speak: (dito) => voz.falados.push(dito), cancel: () => voz.cancelou++,
            getVoices: () => [{ lang: 'pt-BR', localService: false, name: 'rede' }, { lang: 'pt-BR', localService: true, name: 'local' }],
        },
        SpeechSynthesisUtterance: class { constructor(texto) { this.text = texto; } },
    };
    if (local) voz.janela.SpeechRecognition.available = async () => 'available';
    return voz;
}

test('D-11: o microfone pede o aceite na primeira vez, dita em pt-BR e envia; o aceite fica guardado', async (t) => {
    const voz = vozDeMentira({ local: true }), guardado = new Map();
    const p = montar(t, { janela: voz.janela, guardado });
    await p.abrir();
    const microfone = p.botao('Falar');
    assert.deepEqual([microfone.getAttribute('aria-pressed'), p.um('.tv-voz-aviso')], ['false', null]);

    // Primeira vez: o aviso, no próprio painel, antes de qualquer áudio.
    await p.clicar('Falar');
    assert.match(p.um('.tv-voz-aviso').textContent, /reconhecimento do seu navegador\. O áudio pode ir para o serviço de voz do fabricante dele\. O agente não recebe áudio\./);
    assert.deepEqual([voz.ouvidos.length, p.document.activeElement.textContent], [0, 'Usar voz']);
    await p.clicar('Agora não');
    assert.deepEqual([p.um('.tv-voz-aviso'), guardado.size, voz.ouvidos.length, p.document.activeElement], [null, 0, 0, microfone]);

    await p.clicar('Falar');
    await p.clicar('Usar voz');
    const [ouvido] = voz.ouvidos;
    assert.deepEqual([guardado.get('tv-voz'), p.um('.tv-voz-aviso'), ouvido.lang, ouvido.ligado, ouvido.processLocally], ['1', null, 'pt-BR', true, true]);
    assert.deepEqual([microfone.textContent, microfone.getAttribute('aria-pressed')], ['Parar de ouvir', 'true']);
    // A frase vai uma vez só, na última versão: os palpites do caminho não se somam nem são enviados.
    const ditas = () => p.agente.pedidos.filter((x) => x.tipo === 'dizer').map((x) => x.texto);
    assert.equal(ouvido.continuous, true);
    ouvido.palpitar('essa', 'essa porta', ['essa porta', ' não'], ['essa porta está', ' errada'], ['essa porta', ' está errada']);
    await p.clicar('Parar de ouvir');
    assert.deepEqual([ditas(), p.um('textarea').value], [['essa porta está errada'], '']);
    assert.deepEqual([microfone.textContent, microfone.getAttribute('aria-pressed')], ['Falar', 'false']);

    // Aceito uma vez, não pergunta de novo. Fechar o painel larga o microfone, e a frase do meio espera no campo.
    p.agente.pensando = false;
    await p.clicar('Falar');
    assert.deepEqual([voz.ouvidos.length, p.um('.tv-voz-aviso')], [2, null]);
    voz.ouvidos[1].palpitar('essa', 'essa ligação');
    await p.clicar('Fechar a conversa');
    assert.deepEqual([voz.ouvidos[1].ligado, p.botao('Conversa').getAttribute('aria-expanded')], [false, 'false']);
    await p.clicar('Conversa');
    const daVoz = () => p.um('.tv-fala-nova .tv-saida');
    assert.deepEqual([ditas().length, p.um('textarea').value, daVoz().textContent], [1, 'essa ligação', 'O painel fechou no meio da fala. A frase ficou no campo: confira e envie.']);
    assert.deepEqual([p.um('.tv-conversa-aviso'), daVoz().getAttribute('role'), p.botao('Falar').getAttribute('aria-pressed')], [null, 'status', 'false']);
    p.um('textarea').value = '';
    // O microfone recusado pelo navegador vira uma linha ao lado dele, não um erro. Ela é da voz: a consulta seguinte não a apaga.
    await p.clicar('Falar');
    voz.ouvidos[2].onerror({ error: 'not-allowed' });
    voz.ouvidos[2].onend();
    assert.deepEqual([daVoz().textContent, p.botao('Falar').getAttribute('aria-pressed')],
        ['O navegador não liberou o microfone. Fora de https ele não libera.', 'false']);
    await p.passar(3000);
    assert.deepEqual([p.ultimo().tipo, p.um('.tv-conversa-aviso'), daVoz().textContent], ['estado', null, 'O navegador não liberou o microfone. Fora de https ele não libera.']);
    // Sai quando a pessoa tenta de novo.
    await p.clicar('Falar');
    assert.deepEqual([daVoz().textContent, p.botao('Parar de ouvir').getAttribute('aria-pressed')], ['Pode falar.', 'true']);

    // Parar sem ter falado não envia o que a pessoa estava escrevendo.
    p.um('textarea').value = 'Olhe:';
    await p.clicar('Parar de ouvir');
    assert.deepEqual([ditas().length, p.um('textarea').value], [1, 'Olhe:']);
    // A voz cai no meio da frase: o que já foi dito espera no campo, sem ser enviado, junto do que já estava escrito.
    await p.clicar('Falar');
    voz.ouvidos[4].palpitar('essa', 'essa ligação');
    voz.ouvidos[4].onerror({ error: 'network' });
    voz.ouvidos[4].onend();
    await p.assentar();
    assert.deepEqual([ditas().length, p.um('textarea').value, daVoz().textContent], [1, 'Olhe: essa ligação', 'A voz falhou agora. O texto continua funcionando.']);

    // Em outra página, o aceite guardado vale.
    const outra = montar(t, { janela: vozDeMentira().janela, guardado });
    await outra.abrir();
    await outra.clicar('Falar');
    assert.deepEqual([outra.um('.tv-voz-aviso'), outra.botao('Parar de ouvir').getAttribute('aria-pressed')], [null, 'true']);
});

test('D-11: a frase que não pode sair fica no campo: dita com a IA pensando, com aviso, ou cortada pelo navegador', async (t) => {
    const voz = vozDeMentira(), p = montar(t, { janela: voz.janela, guardado: new Map([['tv-voz', '1']]) });
    await p.abrir();
    const estadoDaFala = () => [p.agente.pedidos.filter((x) => x.tipo === 'dizer').length, p.um('textarea').value, p.um('.tv-fala-nova .tv-saida').textContent];
    p.agente.pensando = true;
    await p.passar(3000);
    await p.clicar('Falar');
    voz.ouvidos[0].palpitar('essa ligação não existe');
    await p.clicar('Parar de ouvir');
    assert.deepEqual(estadoDaFala(), [0, 'essa ligação não existe', 'A frase ficou no campo: envie quando a IA terminar de responder.']);
    p.agente.pensando = false;
    await p.passar(3000);
    await p.clicar('Enviar');   // o recado sai com a frase
    assert.deepEqual(estadoDaFala(), [1, '', '']);
    p.agente.pensando = false;
    await p.passar(3000);
    await p.clicar('Falar');
    voz.ouvidos[1].palpitar('troca a');
    voz.ouvidos[1].abort();
    await p.assentar();
    assert.deepEqual(estadoDaFala(), [1, 'troca a', '']);
});

test('014: enquanto o microfone não abre, o botão diz, e o segundo clique não joga nada fora: quem desiste usa o Descartar', async (t) => {
    const voz = vozDeMentira(), p = montar(t, { janela: voz.janela, guardado: new Map([['tv-voz', '1']]) });
    let responder;
    voz.janela.SpeechRecognition.available = () => new Promise((feito) => { responder = feito; });
    await p.abrir();
    await p.clicar('Falar');
    await p.clicar('Abrindo…');
    assert.deepEqual([p.botao('Abrindo…').getAttribute('aria-pressed'), p.botao('Abrindo…').getAttribute('aria-disabled'), daVoz(p), p.um('.tv-tempo')],
        ['false', 'true', 'Esperando o navegador liberar o microfone…', null]);
    await p.clicar('Descartar a fala');
    responder('available');
    await p.assentar();
    assert.deepEqual([voz.ouvidos.length, voz.ouvidos[0].ligado, p.botao('Falar').getAttribute('aria-pressed')], [1, undefined, 'false']);
});

test('D-11: "Ler as respostas" fala só as mensagens novas da IA, com voz pt-BR local, e se cala ao desligar', async (t) => {
    const voz = vozDeMentira();
    const p = montar(t, { janela: voz.janela });
    p.agente.dizer('ia', 'resposta antiga');
    await p.abrir();
    const caixa = p.um('.tv-caixa input');
    assert.deepEqual([caixa.type, caixa.checked, p.um('.tv-caixa').textContent], ['checkbox', false, 'Ler as respostas']);
    p.agente.dizer('ia', 'desligada, não fala');
    await p.passar(3000);
    caixa.click();
    await p.clicar('Limpar conversa');   // a conversa que já estava lá não é lida
    p.agente.dizer('ia', 'Proponho trocar a porta');
    p.agente.dizer('agente', 'aviso do agente');
    await p.passar(3000);
    assert.deepEqual(voz.falados.map((d) => [d.text, d.lang, d.voice.name]), [['Proponho trocar a porta', 'pt-BR', 'local']]);
    // Falar cala a leitura, e a resposta que chega com o microfone aberto espera ele fechar: ele a ouviria como fala da pessoa.
    await p.clicar('Falar');
    await p.clicar('Usar voz');
    assert.equal(voz.cancelou, 1);
    p.agente.dizer('ia', 'chegou enquanto a pessoa fala');
    await p.passar(3000);
    assert.equal(voz.falados.length, 1);
    await p.clicar('Parar de ouvir');
    assert.deepEqual(voz.falados.map((d) => d.text).slice(1), ['chegou enquanto a pessoa fala']);
    caixa.click();
    assert.equal(voz.cancelou, 2);
    p.agente.dizer('ia', 'desligada de novo');
    await p.passar(3000);
    assert.equal(voz.falados.length, 2);
});

test('D-11: sem a API de voz o microfone e a caixa não aparecem, e reconhecimento que falha vira aviso', async (t) => {
    const p = montar(t);
    await p.abrir();
    assert.deepEqual([p.botao('Falar'), p.um('.tv-caixa'), p.painel.querySelectorAll('.tv-voz-aviso').length], [null, null, 0]);
    // O servidor transcreve, mas este navegador não grava: continua sem microfone.
    p.agente.voz = 'pronta';
    await p.passar(3000);
    assert.equal(p.botao('Falar'), null);
    p.agente.dizer('ia', 'sem voz, a resposta continua escrita');
    await p.passar(3000);
    assert.equal(p.todos('.tv-fala').length, 1);
    await p.clicar('Fechar a conversa');

    const quebrada = montar(t, { janela: vozDeMentira({ quebrado: true }).janela, guardado: new Map([['tv-voz', '1']]) });
    await quebrada.abrir();
    await quebrada.clicar('Falar');
    assert.deepEqual([quebrada.um('.tv-fala-nova .tv-saida').textContent, quebrada.botao('Falar').getAttribute('aria-pressed')],
        ['A voz falhou agora. O texto continua funcionando.', 'false']);
});

test('014, RF-03: "Ler as respostas" lê a resposta longa até o fim, um trecho por vez, e a consulta e o mapa não a calam', async (t) => {
    const voz = vozDeMentira(), p = montar(t, { janela: voz.janela });
    await p.abrir();
    p.um('.tv-caixa input').click();
    const longa = 'A ligação entre os dois equipamentos foi vista por LLDP nas duas pontas, com confiança alta. '.repeat(5).trim();
    p.agente.dizer('ia', longa);
    await p.passar(3000);
    assert.equal(voz.falados.length, 1);
    // Enquanto o trecho é lido, a página consulta, o mapa se redesenha e outra resposta chega: nada cala a leitura, e o trecho não recomeça.
    p.agente.dizer('ia', 'Quer que eu proponha a troca?');
    for (let i = 0; i < 5; i++) await p.passar(3000);
    p.conversa.desenhar();
    await p.escolher(ALFA_BETA);
    assert.deepEqual([voz.falados.length, voz.cancelou], [1, 0]);
    // Cada trecho chama o seguinte, também o que o navegador não conseguiu ler.
    voz.falados[0].onend();
    voz.falados[1].onerror({ error: 'synthesis-failed' });
    for (let i = 2; i < voz.falados.length; i++) voz.falados[i].onend();
    assert.equal(voz.falados.map((d) => d.text).join(' '), longa + ' Quer que eu proponha a troca?');
    assert.ok(voz.falados.length > 3 && voz.falados.every((d) => d.text.length <= 180));
    // Calada pelo fechar, não continua: nem com o fim do trecho que estava no ar, nem ao reabrir.
    p.agente.dizer('ia', longa);
    await p.passar(3000);
    const ate = voz.falados.length;
    await p.clicar('Fechar a conversa');
    voz.falados.at(-1).onerror({ error: 'interrupted' });
    await p.clicar('Conversa');
    assert.deepEqual([voz.cancelou, voz.falados.length], [1, ate]);
    // A voz que cala no meio sem avisar não prende a fila; a que ainda diz cada palavra que lê ganha tempo.
    p.agente.dizer('ia', 'Primeira.');
    p.agente.dizer('ia', 'Segunda.');
    await p.passar(3000);
    await p.passar(27000);
    voz.falados.at(-1).onboundary();
    await p.passar(27000);
    assert.equal(voz.falados.at(-1).text, 'Primeira.');
    await p.passar(3000);
    assert.deepEqual([voz.falados.at(-1).text, voz.cancelou], ['Segunda.', 2]);
});

test('014, RF-03: a resposta se parte no fim da frase, e nunca em número, IP, porta ou sigla', () => {
    assert.deepEqual([emFrases(''), emFrases(' Curta. Fica inteira. ')], [[], ['Curta. Fica inteira.']]);
    const frase = 'A porta GE0/0/1 do host 203.0.113.1 está fora do ar. A S.A. Beta e o Sr. João, p. ex. na porta 5, viram isso';
    const texto = Array(6).fill(frase).join('! ');
    const trechos = emFrases(texto);
    assert.equal(trechos.join(' '), texto);   // nada se perde
    trechos.forEach((trecho) => {
        assert.ok(trecho.length <= 180, trecho);
        assert.match(trecho, /(?:do ar\.|isso!?)$/);
    });
    // Sem fim de frase por perto, corta na vírgula; sem vírgula, entre palavras, e o nome da porta fica com o número dela.
    const semPonto = 'a porta GigabitEthernet 0/0/1 '.repeat(10).trim();
    emFrases(semPonto).forEach((trecho) => assert.match(trecho, /^(?:a|porta|GigabitEthernet) .*(?:a|porta|0\/0\/1)$/));
    assert.ok(emFrases('uma lista, com vírgula e mais nada, '.repeat(9)).every((trecho) => trecho.endsWith(',')));
    // A voz diz o algarismo por extenso: a lista de números se parte em trechos bem mais curtos, haja vírgula, só espaço ou nem isso.
    const ips = Array.from({ length: 40 }, (_, i) => '203.0.113.' + (i + 101));
    for (const junto of [', ', ' ', ',']) {
        const lista = 'Sem resposta: ' + ips.join(junto) + '.', partes = emFrases(lista);
        assert.equal(partes.join('').replace(/ /g, ''), lista.replace(/ /g, ''));   // nada se perde
        assert.ok(partes.every((parte) => parte.length < 50), junto);
        assert.deepEqual(partes.flatMap((parte) => parte.match(/\d[\d.]*\d/g) || []), ips);
    }
    // O que não tem onde cortar vai inteiro, e a linha nova conta como fim de frase.
    assert.deepEqual(emFrases('x'.repeat(300)), ['x'.repeat(300)]);
    assert.deepEqual(emFrases('Primeira linha\n' + 'segunda '.repeat(22).trim()), ['Primeira linha', 'segunda '.repeat(22).trim()]);
});

/** O relógio do teste, com a hora junto: o tempo da fala é contado por ela. */
function comHora(t) {
    t.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 1798000000000 });
    comRelogio.add(t);
}
const ditas = (p) => p.agente.pedidos.filter((x) => x.tipo === 'dizer').map((x) => x.texto);
const daVoz = (p) => p.painel.querySelector('.tv-fala-nova .tv-saida').textContent;

test('014, RF-03: a voz do navegador ouve até a pessoa parar: se ele encerra sozinho, recomeça com o que já foi dito, até 2 minutos', async (t) => {
    comHora(t);
    const voz = vozDeMentira(), p = montar(t, { janela: voz.janela, guardado: new Map([['tv-voz', '1']]) });
    await p.abrir();
    await p.clicar('Falar');
    const [ouvido] = voz.ouvidos;
    ouvido.palpitar('essa', 'essa ligação');
    await p.passar(12000);
    assert.deepEqual([p.um('.tv-tempo').textContent, p.um('.tv-tempo').getAttribute('role')], ['Ouvindo 0:12 · até 2:00', 'timer']);
    ouvido.stop();   // o navegador encerra na pausa
    assert.deepEqual([ouvido.ligado, ditas(p), p.botao('Parar de ouvir') !== null], [true, [], true]);
    await p.passar(9000);
    ouvido.onerror({ error: 'no-speech' });   // e na pausa longa
    ouvido.stop();
    ouvido.palpitar('não', 'não existe');
    await p.clicar('Parar de ouvir');
    assert.deepEqual([ditas(p), ouvido.ligado, p.um('.tv-tempo'), voz.ouvidos.length], [['essa ligação não existe'], false, null, 1]);

    // Aos 2 minutos para sozinha. A frase pode estar pela metade: fica no campo, com o motivo.
    p.agente.pensando = false;
    await p.passar(3000);
    await p.clicar('Falar');
    voz.ouvidos[1].palpitar('uma fala longa');
    await p.passar(120000);
    assert.deepEqual([voz.ouvidos[1].ligado, ditas(p).length, p.um('textarea').value, daVoz(p), p.botao('Falar') !== null],
        [false, 1, 'uma fala longa', 'Chegou ao limite de 2 minutos. A frase ficou no campo: confira e envie.', true]);

    // Erro de permissão ou de rede, ou o reconhecimento que cai mal começou, não viram laço. Descartar joga fora sem enviar.
    p.um('textarea').value = '';
    for (const [erro, frase] of [['network', 'A voz falhou agora. O texto continua funcionando.'], [null, 'A voz falhou agora. O texto continua funcionando.']]) {
        await p.clicar('Falar');
        const caiu = voz.ouvidos.at(-1);
        if (erro) caiu.onerror({ error: erro });
        caiu.stop();
        assert.deepEqual([caiu.ligado, daVoz(p), p.botao('Falar') !== null], [false, frase, true]);
    }
    await p.clicar('Falar');
    voz.ouvidos.at(-1).palpitar('não era isso');
    await p.clicar('Descartar a fala');
    assert.deepEqual([voz.ouvidos.at(-1).ligado, ditas(p).length, p.um('textarea').value, daVoz(p), p.rotulado('Descartar a fala')], [false, 1, '', '', null]);
});

test('014: os palpites que o navegador guarda como partes viram uma frase só', () => {
    assert.equal(juntarDito(['essa', 'essa porta', ' essa porta está ', 'Não é ela']), 'essa porta está Não é ela');
    assert.equal(juntarDito(['a porta', ' aporta aqui', '']), 'a porta aporta aqui');
    assert.equal(juntarDito(['um', 'um', 'zero', '5', ' 5']), 'um um zero 5 5');   // o que se diz duas vezes não some
    assert.equal(juntarDito([]), '');
});

test('014, D-07: o WAV de 16 bits, mono, 16 kHz, e o base64 dele', () => {
    const wav = montarWav([Float32Array.of(0, 1, -1, 0.5), Float32Array.of(0, 1, -1, -0.5)]), v = new DataView(wav.buffer);
    const letras = (de) => String.fromCharCode(...wav.slice(de, de + 4));
    assert.deepEqual([wav.length, letras(0), v.getUint32(4, true), letras(8), letras(12), letras(36), v.getUint32(40, true)], [52, 'RIFF', 44, 'WAVE', 'fmt ', 'data', 8]);
    // PCM, um canal, 16.000 amostras e 32.000 bytes por segundo, 2 bytes por amostra, 16 bits.
    assert.deepEqual([v.getUint32(16, true), v.getUint16(20, true), v.getUint16(22, true), v.getUint32(24, true), v.getUint32(28, true), v.getUint16(32, true), v.getUint16(34, true)],
        [16, 1, 1, 16000, 32000, 2, 16]);
    assert.deepEqual([0, 1, 2, 3].map((i) => v.getInt16(44 + i * 2, true)), [0, 32767, -32768, 0]);   // a média dos canais
    // Dois minutos de fala não estouram a pilha, e nada muda no caminho.
    const grande = montarWav([Float32Array.from({ length: 120 * 16000 }, (_, i) => Math.sin(i))]);
    assert.ok(Buffer.from(emBase64(grande), 'base64').equals(Buffer.from(grande)));
});

/** O microfone, o gravador e o decodificador de mentira. `recusa` é o nome do erro que o navegador daria. */
function gravadorDeMentira() {
    const g = { pedidos: [], trilhas: [], fitas: [], contextos: [], recusa: null, espera: null, ligado: () => g.trilhas.some((trilha) => trilha.ligada) };
    g.midia = { getUserMedia: async (pedido) => {
        g.pedidos.push(pedido);
        if (g.espera) await g.espera;
        if (g.recusa) throw Object.assign(new Error('x'), { name: g.recusa });
        const trilha = { ligada: true, stop() { this.ligada = false; } };
        g.trilhas.push(trilha);
        return { getTracks: () => [trilha] };
    } };
    g.janela = {
        MediaRecorder: class {
            constructor() { g.fitas.push(this); }
            start() { this.gravando = true; }
            // Como no navegador, o pedaço e o `stop` vêm depois, em outra volta.
            stop() {
                if (!this.gravando) return;
                this.gravando = false;
                queueMicrotask(() => {
                    this.ondataavailable({ data: new window.Blob(['som'], { type: 'audio/webm' }) });
                    this.onstop();
                });
            }
        },
        OfflineAudioContext: class {
            constructor(...medidas) { g.contextos.push(medidas); }
            async decodeAudioData(bytes) {
                assert.equal(bytes.byteLength, 3);
                return { numberOfChannels: 1, getChannelData: () => Float32Array.of(0, 0.5) };
            }
        },
    };
    return g;
}
const SOM = emBase64(montarWav([Float32Array.of(0, 0.5)]));

test('014, RF-03 e RF-04: com a voz no servidor, grava até a pessoa parar, transcreve e envia', async (t) => {
    comHora(t);
    const g = gravadorDeMentira(), voz = vozDeMentira();
    const p = montar(t, { janela: { ...voz.janela, ...g.janela }, midia: g.midia, agente: agenteDeMentira({ voz: 'preparando' }) });
    await p.abrir();
    // Enquanto o servidor se prepara, o botão diz isso.
    const microfone = p.botao('Preparando a voz do servidor…');
    assert.equal(microfone.disabled, true);
    p.agente.voz = 'pronta';
    await p.passar(3000);
    assert.deepEqual([microfone.textContent, microfone.disabled, p.textos('.tv-fala-nova .tv-nota')], ['Falar', false, ['O áudio fica no Zabbix de vocês e não é guardado.']]);
    // Os botões são a última fileira: o tempo e o recado crescem acima deles, e o que para fica no lugar do que começou.
    const fileira = microfone.parentNode;
    assert.deepEqual([fileira.lastElementChild.textContent, fileira.nextElementSibling.className, fileira.contains(p.painel.querySelector('.tv-tempo'))], ['Enviar', 'tv-nota', false]);

    // Sem o aviso da voz do navegador, que não é usada.
    await p.clicar('Falar');
    assert.deepEqual([g.pedidos, p.um('.tv-voz-aviso'), voz.ouvidos.length], [[{ audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true } }], null, 0]);
    assert.deepEqual([microfone.textContent, microfone.getAttribute('aria-pressed'), p.um('.tv-tempo').textContent], ['Parar e enviar', 'true', 'Gravando 0:00 · até 2:00']);
    await p.passar(72000);   // pausa nenhuma encerra
    assert.deepEqual([p.um('.tv-tempo').textContent, p.um('.tv-tempo').getAttribute('role'), g.fitas[0].gravando, daVoz(p)], ['Gravando 1:12 · até 2:00', 'timer', true, 'Pode falar.']);
    assert.deepEqual([p.textos('.tv-primario'), p.botao('Enviar')], [['Parar e enviar'], null]);   // o azul é o que para

    let responder;
    p.transcrever = () => new Promise((feito) => { responder = feito; });
    p.um('textarea').value = 'Olhe:';
    await p.clicar('Parar e enviar');
    await p.assentar();
    assert.deepEqual([daVoz(p), microfone.disabled, p.um('.tv-tempo'), g.ligado()], ['Transcrevendo…', true, null, false]);
    assert.deepEqual([p.audios.map((x) => x.audio), g.contextos], [[SOM], [[1, 1, 16000]]]);
    responder({ texto: ' essa porta está errada ' });
    await p.assentar();
    assert.deepEqual([ditas(p), p.um('textarea').value, daVoz(p), microfone.textContent, microfone.disabled], [['Olhe: essa porta está errada'], '', '', 'Falar', false]);

    // Não havia fala: nada sai.
    p.agente.pensando = false;
    p.transcrever = async () => ({ texto: '' });
    await p.clicar('Falar');
    await p.clicar('Parar e enviar');
    await p.assentar();
    assert.deepEqual([ditas(p).length, daVoz(p), p.rotulado('Descartar a fala')], [1, 'Não ouvi nenhuma fala.', null]);

    // Aos 2 minutos para sozinha, transcreve e diz. A frase pode estar pela metade: quem envia é a pessoa.
    p.transcrever = async () => ({ texto: 'uma fala longa' });
    await p.passar(3000);
    await p.clicar('Falar');
    await p.passar(120000);
    await p.assentar();
    assert.deepEqual([g.ligado(), ditas(p).length, p.um('textarea').value, daVoz(p)],
        [false, 1, 'uma fala longa', 'Chegou ao limite de 2 minutos. A frase ficou no campo: confira e envie.']);
});

test('014, RF-03: a gravação que falhou não se perde: o mesmo botão manda a mesma, e só o Descartar a joga fora', async (t) => {
    const g = gravadorDeMentira(), p = montar(t, { janela: g.janela, midia: g.midia, agente: agenteDeMentira({ voz: 'pronta' }) });
    await p.abrir();
    p.transcrever = async () => ({ erro: 'agente_fora', detalhe: 'A voz do servidor está ocupada.' });
    await p.clicar('Falar');
    await p.clicar('Parar e enviar');
    await p.assentar();
    const falhou = 'Não deu para transcrever. A voz do servidor está ocupada. A gravação está guardada.';
    assert.deepEqual([daVoz(p), p.um('.tv-conversa-aviso'), g.ligado()], [falhou, null, false]);
    // Espera a pessoa: a consulta, o fechar e a voz do servidor que cai não a apagam.
    p.agente.voz = 'indisponivel';
    await p.passar(3000);
    await p.clicar('Fechar a conversa');
    await p.clicar('Conversa');
    assert.equal(daVoz(p), falhou);
    p.transcrever = async () => ({ texto: 'agora foi' });
    await p.clicar('Tentar de novo');
    await p.assentar();
    assert.deepEqual([p.audios.map((x) => x.audio), g.pedidos.length, ditas(p), daVoz(p)], [[SOM, SOM], 1, ['agora foi'], '']);

    // Descartar no meio da transcrição corta o pedido, e o texto que ainda chegar não vale.
    p.agente.pensando = false;
    p.agente.voz = 'pronta';
    await p.passar(3000);
    let responder;
    p.transcrever = () => new Promise((feito) => { responder = feito; });
    await p.clicar('Falar');
    await p.clicar('Parar e enviar');
    await p.assentar();
    await p.clicar('Descartar a fala');
    assert.deepEqual([p.audios[2].corte.aborted, daVoz(p), p.botao('Falar').disabled], [true, '', false]);
    responder({ texto: 'tarde demais' });
    await p.assentar();
    assert.deepEqual([ditas(p).length, p.um('textarea').value], [1, '']);
    // Com o painel fechado, o texto que chega espera no campo: a fala sairia sem o assunto.
    await p.clicar('Falar');
    await p.clicar('Parar e enviar');
    await p.assentar();
    await p.clicar('Fechar a conversa');
    responder({ texto: 'essa ligação não existe' });
    await p.assentar();
    await p.clicar('Conversa');
    assert.deepEqual([ditas(p).length, p.um('textarea').value, daVoz(p)],
        [1, 'essa ligação não existe', 'O painel fechou antes de o texto chegar. A frase ficou no campo: confira e envie.']);
});

test('014, RF-03: o microfone é sempre solto: descartar, fechar o painel, desistir antes de ele abrir, recusa e aparelho que cai', async (t) => {
    const g = gravadorDeMentira(), p = montar(t, { janela: g.janela, midia: g.midia, agente: agenteDeMentira({ voz: 'pronta' }) });
    await p.abrir();
    const saida = () => {
        const ev = new p.window.Event('beforeunload', { cancelable: true });
        p.window.dispatchEvent(ev);
        return ev.defaultPrevented;
    };
    assert.equal(saida(), false);
    await p.clicar('Falar');
    assert.deepEqual([g.ligado(), saida()], [true, true]);   // recarregar perderia a fala: o navegador pergunta
    await p.clicar('Descartar a fala');
    await p.assentar();
    assert.deepEqual([g.ligado(), p.audios.length, p.painel.querySelector('.tv-tempo').hidden, saida()], [false, 0, true, false]);
    // Sair do painel não é descartar: a frase espera no campo, mesmo que ele reabra antes de ela chegar.
    p.transcrever = async () => ({ texto: 'essa ligação não existe' });
    const mesa = () => {
        p.raiz.classList.add('tv-com-mesa');
        p.window.dispatchEvent(new p.window.Event('resize'));
        p.raiz.classList.remove('tv-com-mesa');
    };
    const esc = () => p.um('textarea').dispatchEvent(new p.window.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    for (const sair of [() => p.rotulado('Fechar a conversa').click(), () => p.botao('Conversa').click(), esc, mesa]) {
        await p.clicar('Falar');
        sair();
        assert.equal(p.painel.hidden, true);
        await p.clicar('Conversa');
        await p.assentar();
        assert.deepEqual([g.ligado(), ditas(p), p.um('textarea').value, daVoz(p)],
            [false, [], 'essa ligação não existe', 'O painel fechou no meio da fala. A frase ficou no campo: confira e envie.'], String(sair));
        p.um('textarea').value = '';
    }
    assert.equal(p.audios.length, 4);
    const abertas = g.trilhas.length;
    // O navegador só libera depois que a pessoa fechou o painel.
    let liberar;
    g.espera = new Promise((feito) => { liberar = feito; });
    await p.clicar('Falar');
    assert.equal(daVoz(p), 'Esperando o navegador liberar o microfone…');
    await p.clicar('Fechar a conversa');
    liberar();
    await p.assentar();
    assert.deepEqual([g.trilhas.length, g.ligado(), g.fitas.length], [abertas + 1, false, abertas]);
    g.espera = null;
    await p.clicar('Conversa');
    // A recusa vira uma linha ao lado do microfone, e ele volta a servir.
    g.recusa = 'NotAllowedError';
    await p.clicar('Falar');
    assert.deepEqual([daVoz(p), p.botao('Falar').disabled], ['O navegador não liberou o microfone. Fora de https ele não libera.', false]);
    g.recusa = null;
    // O aparelho sai da tomada: o que foi gravado é transcrito, e a frase espera a pessoa.
    p.transcrever = async () => ({ texto: 'essa liga' });
    await p.clicar('Falar');
    g.fitas.at(-1).stop();
    await p.assentar();
    await p.assentar();
    assert.deepEqual([g.ligado(), ditas(p), p.um('textarea').value, daVoz(p)], [false, [], 'essa liga', 'O microfone parou no meio. A frase ficou no campo: confira e envie.']);
});

test('014, RF-03: quem escreve enquanto o servidor transcreve não é cortado; a gravação ilegível e a fala que não saiu não somem caladas', async (t) => {
    const g = gravadorDeMentira(), voz = vozDeMentira(), p = montar(t, { janela: { ...voz.janela, ...g.janela }, midia: g.midia, agente: agenteDeMentira({ voz: 'pronta' }) });
    await p.abrir();
    const campo = p.um('textarea');
    let responder;
    p.transcrever = () => new Promise((feito) => { responder = feito; });
    campo.value = 'Olhe:';
    await p.clicar('Falar');
    await p.clicar('Parar e enviar');
    await p.assentar();
    campo.value = 'Olhe: na porta 5 do ho';
    campo.setSelectionRange(22, 22);
    responder({ texto: 'essa ligação não existe' });
    await p.assentar();
    // O que foi dito entra antes do que ela escreve, o cursor segue no fim da palavra, e nada é enviado.
    assert.deepEqual([ditas(p), campo.value.replace(/ +/g, ' '), campo.selectionStart, daVoz(p)],
        [[], 'Olhe: essa ligação não existe na porta 5 do ho', campo.value.length, 'Você estava escrevendo. A frase ficou no campo: confira e envie.']);

    // Sem emenda no meio da palavra que ela ainda completava.
    campo.value = 'na por';
    await p.clicar('Falar');
    await p.clicar('Parar e enviar');
    await p.assentar();
    campo.value = 'na porta 5';
    responder({ texto: 'essa ligação não existe' });
    await p.assentar();
    assert.deepEqual([ditas(p), campo.value], [[], 'essa ligação não existe na porta 5']);

    // Outro assunto escolhido enquanto o texto não chega: "essa ligação" era a do anterior, e a frase espera no campo.
    campo.value = '';
    await p.clicar('Falar');
    await p.clicar('Parar e enviar');
    await p.assentar();
    p.conversa.escolherHost({ id: 'host:102', nome: 'BETA' });
    responder({ texto: 'essa ligação não existe' });
    await p.assentar();
    assert.deepEqual([ditas(p), campo.value, daVoz(p)], [[], 'essa ligação não existe', 'O assunto mudou. A frase ficou no campo: confira e envie.']);

    // A fala não saiu, e a pessoa já escrevia outra: as duas ficam.
    campo.value = 'a primeira';
    p.agente.falha = { erro: 'agente_fora' };
    p.botao('Enviar').click();
    campo.value = 'a segunda';
    await p.assentar();
    assert.equal(campo.value, 'a primeira a segunda');
    p.agente.falha = null;
    campo.value = '';
    await p.passar(30000);

    // A gravação que o navegador não lê não promete um "Tentar de novo" que nunca daria certo.
    const { decodeAudioData } = p.window.OfflineAudioContext.prototype;
    p.window.OfflineAudioContext.prototype.decodeAudioData = async () => { throw new Error('x'); };
    await p.clicar('Falar');
    await p.clicar('Parar e enviar');
    await p.assentar();
    assert.deepEqual([daVoz(p), p.botao('Falar').disabled, p.rotulado('Descartar a fala')], ['O navegador não conseguiu ler a gravação. Fale de novo.', false, null]);
    p.window.OfflineAudioContext.prototype.decodeAudioData = decodeAudioData;

    // RD-37: a voz do servidor cai, e a tela passa a dizer de quem é a que vai ouvir. Quem já gravava segue com a do servidor.
    const notaDaVoz = () => p.textos('.tv-fala-nova .tv-nota');
    await p.clicar('Falar');
    p.agente.voz = 'indisponivel';
    await p.passar(3000);
    assert.deepEqual(notaDaVoz(), ['O áudio fica no Zabbix de vocês e não é guardado.']);
    await p.clicar('Descartar a fala');
    assert.deepEqual(notaDaVoz(), ['Quem ouve é o seu navegador: o áudio pode ir para o fabricante dele.']);
});

test('014: a fala que passa do limite fica inteira no campo, e a linha diz quanto tirar', async (t) => {
    const p = montar(t);
    await p.abrir();
    const campo = p.um('textarea');
    campo.value = 'x'.repeat(MAX_FALA + 12);
    await p.clicar('Enviar');
    assert.deepEqual([ditas(p), campo.value.length, daVoz(p)], [[], MAX_FALA + 12, 'A fala passou do limite de 3.000 caracteres: tire 12 para enviar.']);
    campo.value = 'x'.repeat(MAX_FALA);
    campo.dispatchEvent(new p.window.Event('input'));
    assert.equal(daVoz(p), '');
    await p.clicar('Enviar');
    assert.deepEqual([ditas(p)[0].length, campo.value], [MAX_FALA, '']);
});

test('5.5: a conversa e a mesa não ficam abertas juntas, e a ligação do dossiê simples entra como assunto', async (t) => {
    let mesaFechada = 0;
    const p = montar(t, { janela: { TVMesa: { fechar: () => { mesaFechada++; } } } });
    await p.assentar();
    p.noDossie = ALFA_BETA;   // o dossiê simples estava aberto nesta ligação
    await p.clicar('Conversa');
    assert.deepEqual([mesaFechada, p.noDossie, p.textos('.tv-pontas li').length, p.ultimo().assunto], [1, null, 2, { ligacao: ALFA_BETA }]);
    // A mesa abre: marca a raiz e avisa o mapa com um `resize`. A conversa sai da frente, sem tirar o foco de onde está.
    p.raiz.classList.add('tv-com-mesa');
    p.window.dispatchEvent(new p.window.Event('resize'));
    assert.deepEqual([p.painel.hidden, p.document.activeElement.tagName], [true, 'TEXTAREA']);
    // Só redimensionar a janela não fecha nada.
    p.raiz.classList.remove('tv-com-mesa');
    await p.clicar('Conversa');
    p.window.dispatchEvent(new p.window.Event('resize'));
    assert.equal(p.painel.hidden, false);
});

test('013: `abrir` e `podeCorrigir`, para o botão Ajustar do dossiê: o painel abre com a ligação, ou com o host, que estava nele', async (t) => {
    const p = montar(t);
    assert.equal(p.conversa.podeCorrigir(), false);   // antes do primeiro estado ninguém corrige
    await p.assentar();
    assert.equal(p.conversa.podeCorrigir(), true);
    for (const [id, assunto] of [[ALFA_BETA, { ligacao: ALFA_BETA }], ['host:101', { host: '101' }]]) {
        p.noDossie = id;
        p.conversa.abrir();
        await p.assentar();
        assert.deepEqual([p.painel.hidden, p.ultimo().assunto, p.cy.elements('.tv-assunto').map((e) => e.id())], [false, assunto, [id]]);
    }
});

test('015, RF-07: Salvar os itens de tráfego confirma só o que a pessoa escolheu ali', async (t) => {
    const associar = (n) => ({ n, tipo: 'associar', texto: 'item ' + n, sai: [], entra: [], revisar: null });
    /** `rascunho`: o que já havia; `recusa`: o agente não aceita o pedido. */
    const com = async ({ rascunho = [], recusa = false }) => {
        const e = { versao: 1, ia: 'nenhum', pode_corrigir: true, pensando: false, mensagens: [], edicao: 3, rascunho, marcas: [], acessos: [] }, tipos = [];
        const agente = { pedidos: [], responder: async (pedido) => {
            tipos.push(pedido.tipo);
            const dizer = (texto) => { e.mensagens = [{ n: tipos.length + 10, de: 'agente', texto }]; };
            if (pedido.tipo === 'acao') {
                dizer(recusa ? 'Esses itens já estão associados a essa porta.' : 'No rascunho, item 9.');
                if (!recusa) e.rascunho = [...e.rascunho, associar(9)];
            }
            if (pedido.tipo === 'confirmar') {
                assert.equal(pedido.edicao, 3);
                e.rascunho = [];
            }
            return JSON.parse(JSON.stringify(e));
        } };
        const p = montar(t, { agente });
        await p.assentar();
        tipos.length = 0;
        return [await p.conversa.associar({ host: '1', porta: 'x', entrada: 'k' }), tipos];
    };
    assert.deepEqual(await com({}), [{ feito: true }, ['estado', 'acao', 'confirmar']]);
    // Havia item no rascunho, desta pessoa em outra aba ou do agente dela: quem confirma é o painel, que mostra todos.
    assert.deepEqual(await com({ rascunho: [associar(1)] }), [{ rascunho: true }, ['estado', 'acao']]);
    // Recusado: o que está no rascunho não é o pedido, e não se confirma nada.
    for (const rascunho of [[], [associar(1)]]) {
        assert.deepEqual(await com({ rascunho, recusa: true }), [{ erro: 'Esses itens já estão associados a essa porta.' }, ['estado', 'acao']]);
    }
});
