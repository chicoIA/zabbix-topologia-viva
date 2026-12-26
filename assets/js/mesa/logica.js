// SPDX-License-Identifier: AGPL-3.0-or-later
// Mesa de investigação (feature 006): o que não precisa de navegador nem de
// biblioteca. O pedido ao PHP, a leitura da resposta, os atalhos e a conta dos
// três componentes próprios ficam aqui, para o teste rodar só com o node
// (tools/testes/mesa.test.mjs).
//
// O que o agente manda para os componentes é dado (RD-27): `ligacao`, `prato`
// e `vizinhanca` devolvem só texto, número e nomes de lista fechada, nunca o
// valor como veio.
import { dizer, ESTADO_DA_LIGACAO, porExtenso, TECNOLOGIAS } from '../viva/tipos.js';

export const BASICO = 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json';
export const CATALOGO = 'urn:topologia-viva:catalogo:v1';
export const SUPERFICIES = ['dossie', 'fila', 'conflito', 'escada', 'mapas'];

// Decisão pelo teclado (requirements, seção 6). Vale só com o foco na mesa.
export const ATALHOS = { a: 'aceitar_ligacao', r: 'rejeitar_ligacao', p: 'pular_ligacao' };

// Ações que mudam o mapa: depois delas o mapa busca os dados de novo. As duas
// últimas mudam a lista de mapas (RD-30): o criado na página e o apagado.
const DECISOES = ['aceitar_ligacao', 'rejeitar_ligacao', 'resolver_conflito', 'aceitar_mapa', 'salvar_mapa', 'apagar_mapa'];
// A mesa não usa função do renderizador nem resposta de função do agente.
const MENSAGENS = ['createSurface', 'updateComponents', 'updateDataModel', 'deleteSurface'];

const CAMADAS = ['fisica', 'virtual', 'internet'];
const TRANSPORTES = ['tcp', 'udp', 'vpn', 'radio'];
const ESTADOS = ['vivo', 'queda', 'sombra', 'cego', 'desconhecido'];
const VEREDITOS = ['confirmada', 'provavel', 'presumida'];
const MAX_PROVAS = 12;
export const MAX_NOS = 12;

const objeto = (v) => (v && typeof v === 'object' && !Array.isArray(v) ? v : {});
const lista = (v) => (Array.isArray(v) ? v : []);
const um = (v, permitidos, padrao) => (permitidos.indexOf(v) >= 0 ? v : padrao);

/** Texto puro e curto, venha o que vier. */
export function texto(v, max) {
    const t = typeof v === 'string' ? v : (typeof v === 'number' ? String(v) : '');
    const limite = max || 200;
    return t.length > limite ? t.slice(0, limite - 1) + '…' : t;
}

// ── Pedido e resposta ───────────────────────────────────────────────────────

/** Endereço do pacote da mesa, ao lado do pacote do mapa (mesmo `?v=`). */
export function urlDoPacote(srcDoMapa) {
    const src = String(srcDoMapa || '');
    return src.indexOf('nt-viva.js') < 0 ? '' : src.replace('nt-viva.js', 'nt-mesa.js');
}

/**
 * Campos do formulário que `topologia.viva.mesa` espera: `nt_csrf` e, em
 * `corpo`, o JSON `{"abrir":…,"alvo":…}` ou `{"mensagem":<envelope de ação>}`.
 * Contrato em _reversa_forward/003-mapa-vivo/interface-php-js.md.
 */
export function corpo(pedido, csrf) {
    return { nt_csrf: String(csrf || ''), corpo: JSON.stringify(pedido) };
}

/** Id de ligação no formato da RD-29, o único que o portão aceita. */
export const ehLigacao = (id) => typeof id === 'string' && /^lig:[0-9a-f]{12}$/.test(id);

/** Pedido de abertura, ou `null` se a superfície não existe ou o dossiê veio sem ligação. */
export function abertura(nome, alvo) {
    if (SUPERFICIES.indexOf(nome) < 0) return null;
    if (nome === 'dossie') return ehLigacao(alvo) ? { abrir: nome, alvo } : null;
    return { abrir: nome };
}

/** Envelope A2UI 1.0 (renderer_to_agent) da ação que `surface.onAction` entregou. */
export function envelopeDeAcao(acao) {
    const a = objeto(acao);
    return {
        version: '1.0',
        action: {
            name: String(a.name || ''),
            surfaceId: String(a.surfaceId || ''),
            sourceComponentId: String(a.sourceComponentId || ''),
            timestamp: String(a.timestamp || ''),
            context: objeto(a.context),
        },
    };
}

/**
 * `{envelopes}` se a resposta é um array de mensagens A2UI 1.0 que a mesa
 * aceita; senão `{erro, detalhe}`. Quem chama decide pelo campo `erro`.
 */
export function lerResposta(json) {
    if (Array.isArray(json)) {
        const boa = json.length > 0 && json.every((m) => {
            const chaves = Object.keys(objeto(m));
            return chaves.length === 2 && m.version === '1.0'
                && chaves.some((c) => MENSAGENS.indexOf(c) >= 0);
        });
        return boa ? { envelopes: json } : { erro: 'resposta_invalida', detalhe: '' };
    }
    const o = objeto(json);
    return { erro: typeof o.erro === 'string' && o.erro ? o.erro : 'sem_resposta', detalhe: texto(o.detalhe, 300) };
}

/** `{id, acao}` para o evento `tv:mesa-decidiu`, ou `null` se a ação não muda o mapa. */
export function decisao(acao) {
    const a = objeto(acao);
    if (DECISOES.indexOf(a.name) < 0) return null;
    const c = objeto(a.context);
    return { id: texto(c.id || c.vencedora, 80) || null, acao: a.name };
}

// ── Atalhos ─────────────────────────────────────────────────────────────────

/** Nome da ação que a tecla pede, ou `null`. Não vale em campo de texto nem com tecla presa. */
export function atalho(ev) {
    if (!ev || ev.ctrlKey || ev.metaKey || ev.altKey || ev.repeat) return null;
    const alvo = ev.target || {};
    if (alvo.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(alvo.tagName || '')) return null;
    const tecla = String(ev.key || '').toLowerCase();
    return Object.prototype.hasOwnProperty.call(ATALHOS, tecla) ? ATALHOS[tecla] : null;
}

/** Id do primeiro `Button` da superfície que dispara a ação `nome`, ou `null`. */
export function botaoDaAcao(componentes, nome) {
    for (const c of componentes || []) {
        const evento = objeto(objeto(objeto(c.properties).action).event);
        if (c.type === 'Button' && evento.name === nome) return c.id;
    }
    return null;
}

// ── CartaoLigacao ───────────────────────────────────────────────────────────

/** A ligação do cartão, só com o que o cartão desenha. */
export function ligacao(v) {
    const o = objeto(v);
    const inteiro = Number.isFinite(o.confianca) ? Math.max(0, Math.min(100, Math.round(o.confianca))) : null;
    return {
        id: ehLigacao(o.id) ? o.id : '',
        nome_a: texto(o.nome_a, 80) || '?',
        nome_b: texto(o.nome_b, 80) || '?',
        porta_a: texto(o.porta_a, 80),
        porta_b: texto(o.porta_b, 80),
        camada: um(o.camada, CAMADAS, 'fisica'),
        transporte: TRANSPORTES.filter((t) => lista(o.transporte).indexOf(t) >= 0),
        tecnologia: um(o.tecnologia, [...TECNOLOGIAS.keys()], ''),
        estado: um(o.estado, ESTADOS, 'desconhecido'),
        epicentro: o.epicentro === true,
        confianca: inteiro,
        veredito: um(o.veredito, VEREDITOS, ''),
        conflito: o.conflito === true,
    };
}

/** O cartão em uma frase: o estado vai também em texto, não só na cor e no traço. */
export function leitura(l) {
    const partes = [porExtenso(l), ESTADO_DA_LIGACAO[l.estado]];
    if (l.epicentro) partes.push('epicentro');
    if (l.confianca !== null) partes.push('confiança ' + l.confianca + ' de 100');
    if (l.veredito) partes.push(dizer(l.veredito));
    if (l.conflito) partes.push('em conflito');
    return partes.join(' · ');
}

// ── BalancaDeProvas ─────────────────────────────────────────────────────────

/** Um prato: título, provas com peso de 0 a 100 e o peso do prato. */
export function prato(v) {
    const o = objeto(v);
    const todas = lista(o.provas);
    const provas = todas.slice(0, MAX_PROVAS).map((p) => {
        const q = objeto(p);
        return {
            fonte: texto(q.fonte, 24) || '?',
            texto: texto(q.texto, 400),
            peso: Number.isFinite(q.peso) ? Math.max(0, Math.min(100, Math.round(q.peso))) : 0,
        };
    });
    // ponytail: o prato pesa a prova mais forte, como a base da RD-15; os
    // bônus da conta (duas pontas, fonte adicional) ficam no número de
    // confiança, que o agente calcula. Se a balança tiver de repetir a conta
    // inteira, o agente passa a mandar o peso do prato.
    return {
        titulo: texto(o.titulo, 80) || '?',
        provas,
        ocultas: todas.length - provas.length,
        peso: provas.reduce((m, p) => Math.max(m, p.peso), 0),
    };
}

/** Graus da trave: positivo desce o prato B. De 1 a 12 para cada lado; 0 só no empate. */
export function inclinacao(pesoA, pesoB) {
    const d = pesoB - pesoA;
    return Math.sign(d) * Math.max(1, Math.min(12, Math.round(Math.abs(d) * 0.12)));
}

// ── MiniVizinhanca ──────────────────────────────────────────────────────────

export const L = 360, A = 200;   // o viewBox do desenho

/**
 * Posição de até 12 nós e das ligações entre eles. As pontas da ligação em
 * foco (`foco` ou `proposta`) ficam no centro; quem é vizinho só de uma ponta
 * fica em uma coluna do lado dela, com o nome para fora: assim nenhum nome cai
 * em cima de um ícone. Sem ligação em foco, os nós vão em roda.
 */
export function vizinhanca(nosBrutos, ligacoesBrutas) {
    const vistos = Object.create(null);   // sem protótipo: um id "constructor" é só um id
    const todos = [];
    lista(nosBrutos).forEach((n) => {
        const o = objeto(n);
        const id = texto(o.id, 80);
        if (!id || vistos[id]) return;
        vistos[id] = true;
        todos.push({ id, nome: texto(o.nome, 80) || id, rotulo: texto(o.nome || id, 15), ponta: false });
    });
    const pares = lista(ligacoesBrutas).map((l) => {
        const o = objeto(l);
        return { a: texto(o.a, 80), b: texto(o.b, 80), proposta: o.proposta === true, foco: o.foco === true || o.proposta === true };
    }).filter((l) => vistos[l.a] && vistos[l.b] && l.a !== l.b);

    const central = pares.find((l) => l.foco);
    // As pontas entram primeiro: o corte em 12 nunca as tira do desenho.
    const ordem = central
        ? todos.filter((n) => n.id === central.a || n.id === central.b)
            .concat(todos.filter((n) => n.id !== central.a && n.id !== central.b))
        : todos;
    const nos = ordem.slice(0, MAX_NOS);
    const por = Object.create(null);
    nos.forEach((n) => { por[n.id] = n; });

    if (central) {
        const liga = (x, y) => pares.some((l) => (l.a === x && l.b === y) || (l.a === y && l.b === x));
        const lados = { a: [], b: [], meio: [] };
        nos.forEach((n) => {
            if (n.id === central.a || n.id === central.b) return;
            const dA = liga(n.id, central.a), dB = liga(n.id, central.b);
            lados[dA && !dB ? 'a' : (dB && !dA ? 'b' : 'meio')].push(n);
        });
        [['a', -1, 'end'], ['b', 1, 'start']].forEach(([lado, para, ancora]) => {
            const x = L / 2 + 77 * para, passo = Math.min(40, 162 / Math.max(1, lados[lado].length - 1));
            // As pontas ficam perto uma da outra: o nome de uma vai em cima, e o da outra, embaixo.
            Object.assign(por[central[lado]], { ponta: true, x: L / 2 + 30 * para, y: A / 2, ty: A / 2 + (para < 0 ? -13 : 19) });
            lados[lado].forEach((n, i) => {
                n.y = Math.round(A / 2 + (i - (lados[lado].length - 1) / 2) * passo);
                Object.assign(n, { x, tx: x + 15 * para, ty: n.y + 3, ancora });
            });
        });
        lados.meio.forEach((n, i) => {
            const coluna = Math.floor(i / 2);
            n.x = L / 2 + (coluna % 2 ? -1 : 1) * Math.ceil(coluna / 2) * 26;
            n.y = i % 2 ? A - 26 : 26;
        });
    } else {
        nos.forEach((n, i) => {
            const rad = 2 * Math.PI * i / Math.max(1, nos.length) - Math.PI / 2;
            n.x = Math.round(L / 2 + (nos.length > 1 ? 110 : 0) * Math.cos(rad));
            n.y = Math.round(A / 2 + (nos.length > 1 ? 68 : 0) * Math.sin(rad));
        });
    }

    // Os outros nomes: na metade de cima, em cima do ícone; na de baixo, embaixo.
    nos.forEach((n) => {
        if (!n.ty) n.ty = n.y > A / 2 ? n.y + 19 : n.y - 11;
        if (!n.ancora) Object.assign(n, { tx: n.x, ancora: 'middle' });
    });

    const arestas = pares.filter((l) => por[l.a] && por[l.b]).map((l) => ({
        a: l.a, b: l.b, x1: por[l.a].x, y1: por[l.a].y, x2: por[l.b].x, y2: por[l.b].y, proposta: l.proposta, foco: l.foco,
    }));
    return { nos, arestas, ocultos: todos.length - nos.length };
}
