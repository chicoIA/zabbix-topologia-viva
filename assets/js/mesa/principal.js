// SPDX-License-Identifier: AGPL-3.0-or-later
// Mesa de investigação (feature 006): o painel ao lado do mapa.
//
// Este arquivo é a entrada do pacote nt-mesa.js, que só chega ao navegador
// quando alguém abre a mesa (assets/js/mesa/carga.js o injeta). O painel pede
// uma superfície ao PHP, entrega os envelopes A2UI 1.0 ao renderizador e
// devolve cada ação pelo mesmo POST. Quem monta a interface é o agente; aqui
// nada é decidido.
//
// Todo texto próprio entra por textContent, e o do agente passa pelo
// renderizador como texto puro: o pacote não tem renderizador de Markdown
// (D-05, RD-27). Contratos: _reversa_forward/006-mesa-a2ui/catalogo.md (com o
// agente e com o mapa) e _reversa_forward/003-mapa-vivo/interface-php-js.md
// (com o PHP).
import { A2uiSurface } from '@a2ui/lit';
import { MessageProcessor } from '@a2ui/web_core';
import { injectBasicCatalogStyles } from '@a2ui/web_core/catalogs/basic/v1';
import { basico, catalogo } from './catalogo.js';
import {
    ATALHOS, abertura, atalho, botaoDaAcao, corpo, decisao, ehLigacao, envelopeDeAcao, lerResposta,
} from './logica.js';

// O PHP espera o agente por até 20 s; o navegador espera um pouco mais.
const PRAZO_MS = 25000;
const ABAS = [['fila', 'Fila'], ['conflito', 'Conflitos'], ['escada', 'Escada'], ['mapas', 'Mapas']];
const VERBO = { a: 'aceita', r: 'rejeita', p: 'pula' };
// As demais frases vêm prontas do PHP, no campo `detalhe`.
const FRASE = {
    sem_resposta: 'O Zabbix não respondeu. Se a sessão expirou, recarregue a página.',
    resposta_invalida: 'A resposta do agente não é uma superfície que a mesa saiba desenhar.',
};

function criar(tag, classe, texto) {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texto !== undefined) e.textContent = texto;
    return e;
}

function botao(classe, texto, aoClicar) {
    const b = criar('button', classe, texto);
    b.type = 'button';
    b.addEventListener('click', aoClicar);
    return b;
}

// O A2UI põe `color-scheme: light dark` na raiz do documento, o que entregaria
// barras de rolagem e campos do Zabbix ao tema do sistema. Esta folha entra
// logo depois da dele e devolve a raiz ao que era; dentro da mesa, quem manda
// é o tema do Zabbix (topologia-viva.css).
function devolverTema() {
    injectBasicCatalogStyles();
    const folha = new window.CSSStyleSheet();
    folha.replaceSync(':where(:root) { color-scheme: normal; }');
    document.adoptedStyleSheets = Array.from(document.adoptedStyleSheets).concat([folha]);
}

function iniciar() {
    const raiz = document.getElementById('tv-raiz');
    const pagina = raiz && raiz.querySelector('.tv-corpo');
    const bruto = document.getElementById('tv-config');
    if (!pagina || !bruto) return null;
    const cfg = JSON.parse(bruto.textContent);
    if (!cfg.urls || !cfg.urls.mesa) return null;
    devolverTema();

    let aberta = false;
    let ocupada = false;
    let atual = '';          // superfície pedida por último, para marcar a aba
    let desenhou = false;

    // ── Tela ────────────────────────────────────────────────────────────────
    const painel = criar('aside', 'tv-mesa');
    painel.id = 'tv-mesa';
    painel.setAttribute('aria-label', 'Mesa de investigação');
    painel.hidden = true;

    const topo = criar('div', 'tv-mesa-topo');
    topo.appendChild(criar('h2', '', 'Mesa de investigação'));
    const fecha = botao('tv-fechar', '×', () => fechar());
    fecha.setAttribute('aria-label', 'Fechar a mesa');
    topo.appendChild(fecha);
    painel.appendChild(topo);

    // Só Super Admin decide (RF-08): os demais abrem o dossiê pelo mapa.
    const abas = {};
    if (cfg.super) {
        const nav = criar('div', 'tv-filtros');
        nav.setAttribute('role', 'group');
        nav.setAttribute('aria-label', 'Superfícies da mesa');
        ABAS.forEach((par) => {
            abas[par[0]] = botao('tv-filtro', par[1], () => pedir(abertura(par[0])));
            abas[par[0]].setAttribute('aria-pressed', 'false');
            nav.appendChild(abas[par[0]]);
        });
        painel.appendChild(nav);
    }

    const aviso = criar('p', 'tv-mesa-aviso');
    aviso.setAttribute('role', 'status');
    aviso.hidden = true;
    const quadro = criar('div', 'tv-mesa-quadro');
    quadro.tabIndex = -1;
    const rodape = criar('p', 'tv-mesa-atalhos');
    rodape.hidden = true;
    [aviso, quadro, rodape].forEach((e) => painel.appendChild(e));
    pagina.appendChild(painel);

    function avisar(texto, erro) {
        aviso.textContent = texto || '';
        aviso.hidden = !texto;
        aviso.classList.toggle('tv-mesa-erro', !!erro);
    }

    // ── Renderizador ────────────────────────────────────────────────────────
    // Validação estrita: componente fora dos dois catálogos, propriedade a
    // mais, referência solta ou superfície sem `root` são recusados inteiros.
    const processador = new MessageProcessor([basico, catalogo], undefined, {
        validationConfig: {
            allowOrphanComponents: false, allowDanglingReferences: false,
            allowMissingRoot: false, allowUnknownElements: false,
        },
    });
    const telas = new Map();   // id da superfície → elemento
    processador.onSurfaceCreated((s) => {
        const tela = new A2uiSurface();
        tela.surface = s;
        telas.set(s.id, tela);
        quadro.appendChild(tela);
        s.onAction.subscribe((acao) => pedir({ mensagem: envelopeDeAcao(acao) }, acao));
    });
    processador.onSurfaceDeleted((id) => {
        if (telas.has(id)) telas.get(id).remove();
        telas.delete(id);
    });

    // Botão da tela que dispara a ação `nome`, ou null.
    function botaoDe(nome) {
        for (const s of processador.getSurfaces().values()) {
            const id = botaoDaAcao(s.componentsModel.values, nome);
            const dono = id && Array.prototype.find.call(telas.get(s.id).querySelectorAll('[data-a2ui-id]'),
                (e) => e.getAttribute('data-a2ui-id') === id);
            const b = dono && dono.querySelector('button');
            if (b) return b;
        }
        return null;
    }

    // Depois de desenhar: os atalhos que valem nesta tela e o foco no cartão
    // seguinte, para a próxima tecla já ser a próxima decisão.
    function arrumar() {
        const valem = Object.keys(ATALHOS).filter((tecla) => {
            const b = botaoDe(ATALHOS[tecla]);
            if (b) b.setAttribute('aria-keyshortcuts', tecla.toUpperCase());
            return b;
        });
        rodape.textContent = 'Atalhos, com o foco na mesa: '
            + valem.map((t) => t.toUpperCase() + ' ' + VERBO[t]).join(' · ');
        rodape.hidden = !valem.length;
        if (aberta) (quadro.querySelector('.tv-cl') || quadro).focus();
    }

    /** Em mapa recortado, a mesa cita quem não está nele: o ícone e o traço vêm quando a rede inteira, com o estado de agora, chegar. */
    const ilustrar = () => window.TVMapa.rede().then(() => quadro.querySelectorAll('tv-cartao-ligacao, tv-mini-vizinhanca').forEach((e) => e.requestUpdate()));

    function desenhar(envelopes) {
        try {
            processador.processMessages(envelopes);
            desenhou = true;
            avisar('');
        } catch (e) {
            console.error('[mesa]', e);
            avisar(FRASE.resposta_invalida, true);
        }
        // Os componentes se desenham em microtarefas; o foco vem depois delas.
        setTimeout(arrumar, 0);
    }

    // ── Rede ────────────────────────────────────────────────────────────────
    // Um pedido por vez: enquanto a resposta não chega, clique e tecla não
    // disparam outra decisão sobre o cartão que ainda está na tela.
    function ocupar(sim) {
        ocupada = sim;
        quadro.setAttribute('aria-busy', String(sim));
        painel.classList.toggle('tv-mesa-ocupada', sim);
    }

    /** Devolve false se o pedido não saiu. `acao` é a ação que o originou, se houver. */
    function pedir(pedido, acao) {
        if (!pedido || ocupada) return false;
        ocupar(true);
        avisar('Carregando…');
        const corte = new window.AbortController();
        const prazo = setTimeout(() => corte.abort(), PRAZO_MS);
        fetch(cfg.urls.mesa, {
            method: 'POST', credentials: 'same-origin', cache: 'no-store', signal: corte.signal,
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            body: new URLSearchParams(corpo(pedido, (cfg.csrf || {}).mesa)),
        // A recusa do portão vem com HTTP 403 e o mesmo JSON: o status não decide nada.
        }).then((r) => r.json()).then(lerResposta, () => lerResposta(null)).then((r) => {
            clearTimeout(prazo);
            ocupar(false);
            if (r.erro) {
                avisar(r.detalhe || FRASE[r.erro] || FRASE.sem_resposta, true);
                return;
            }
            if (pedido.abrir) {
                atual = pedido.abrir;
                Object.keys(abas).forEach((n) => abas[n].setAttribute('aria-pressed', String(n === atual)));
            }
            desenhar(r.envelopes);
            ilustrar();
            // O agente já gravou: o mapa busca os dados de novo.
            const d = decisao(acao);
            if (d) document.dispatchEvent(new window.CustomEvent('tv:mesa-decidiu', { detail: d }));
        });
        return true;
    }

    // ── Abrir e fechar ──────────────────────────────────────────────────────
    const chave = () => document.querySelector('.tv-abrir-mesa');

    function mostrar(sim) {
        aberta = sim;
        painel.hidden = !sim;
        raiz.classList.toggle('tv-com-mesa', sim);
        if (chave()) chave().setAttribute('aria-expanded', String(sim));
        // O mapa mede a própria área no `resize` da janela.
        window.dispatchEvent(new Event('resize'));
    }

    /** Abre a mesa. Sem pedido, Super Admin vê a fila; os demais, a dica. */
    function abrir(pedido) {
        if (!aberta) mostrar(true);
        const p = pedido || (cfg.super ? abertura(atual && atual !== 'dossie' ? atual : 'fila') : null);
        if (!p && !desenhou) avisar('Clique em uma ligação do mapa para ver o dossiê dela aqui.');
        if (!pedir(p)) quadro.focus();
        ilustrar();
    }

    function fechar() {
        if (!aberta) return;
        mostrar(false);
        document.dispatchEvent(new window.CustomEvent('tv:realcar', { detail: { id: null } }));
        if (chave()) chave().focus();
    }

    // ── Teclado ─────────────────────────────────────────────────────────────
    // Atalho de uma letra só vale com o foco dentro da mesa (WCAG 2.1.4).
    painel.addEventListener('keydown', (ev) => {
        if (ev.key === 'Escape') {
            fechar();
            return;
        }
        const nome = atalho(ev);
        const b = nome && !ocupada ? botaoDe(nome) : null;
        if (!b || b.disabled) return;
        ev.preventDefault();
        b.click();
    });

    // ── Mapa ────────────────────────────────────────────────────────────────
    // Com a mesa aberta, a ligação escolhida no mapa abre aqui (RF-01). O
    // preventDefault avisa o mapa de que o dossiê simples não é preciso.
    document.addEventListener('tv:ligacao-escolhida', (ev) => {
        const id = ev.detail && ev.detail.id;
        if (!aberta || !ehLigacao(id)) return;
        if (pedir(abertura('dossie', id))) ev.preventDefault();
    });

    return { abrir, fechar, alternar: () => (aberta ? fechar() : abrir()) };
}

window.TVMesa = window.TVMesa || iniciar();
