// SPDX-License-Identifier: AGPL-3.0-or-later
// Catálogos da mesa de investigação (feature 006, RF-06).
//
// `basico` é o catálogo padrão do A2UI 1.0 só com o que a mesa usa: sem
// imagem, vídeo, áudio, ícone nem função (`openUrl`, `formatString`…). O que
// não está aqui o renderizador recusa. `catalogo` traz os três componentes
// próprios, no desenho do roadmap, seção "Desenho dos componentes".
//
// Cada componente próprio recebe os dados por `{"@path": …}` e os passa pelo
// logica.js antes de desenhar. Todo texto entra por ligação de texto do Lit,
// nunca como HTML (RD-27), e as classes vêm de listas fechadas. O `ci:xss` é
// uma busca por linha e toma `${x.texto}` ao lado de uma tag por HTML montado
// à mão: nas listas, os campos chegam ao template já desestruturados. Quem
// prova que o texto continua texto é tools/testes/mesa-tela.test.mjs.
//
// O contrato com o agente está em _reversa_forward/006-mesa-a2ui/catalogo.md.
// A montagem segue a prova (_reversa_forward/006-mesa-a2ui/prova/): `zod`
// chega aqui desviado para o v3 pelo esbuild (D-03).
import { A2uiLitElement } from '@a2ui/lit';
import { Catalog } from '@a2ui/web_core';
import {
    A2uiButton, A2uiCard, A2uiColumn, A2uiDivider, A2uiList, A2uiRow, A2uiText, A2uiTextField,
} from '@a2ui/web_core/catalogs/basic/v1';
import { CommonSchemas } from '@a2ui/web_core/v1_0';
import { html, nothing, svg } from 'lit';
import { z } from 'zod';
import { BASICO, CATALOGO, inclinacao, leitura, ligacao, prato, vizinhanca } from './logica.js';
import { abreviar } from '../viva/portas.js';

const dados = (el) => (el.controller ? el.controller.props : null);

// ── CartaoLigacao ───────────────────────────────────────────────────────────
// As duas pontas como placas, a porta em destaque e, entre elas, a linha no
// traço do mapa (003, "Linguagem visual"): cheia, tracejada ou pontilhada pela
// camada; a 45% se presumida; losango no conflito; ondas no rádio.
//
// Passar o mouse ou o foco pelo cartão acende a linha no mapa (RF-07): é o
// evento `tv:realcar`, local, sem ir ao agente.
class CartaoLigacao extends A2uiLitElement {
    constructor() {
        super();
        this.aceso = '';
        this.idLigacao = '';
        const acender = () => this.realcar(this.idLigacao);
        const apagar = () => this.realcar('');
        this.addEventListener('mouseenter', acender);
        this.addEventListener('focusin', acender);
        this.addEventListener('mouseleave', apagar);
        this.addEventListener('focusout', apagar);
    }

    realcar(id) {
        if (id === this.aceso) return;
        this.aceso = id;
        document.dispatchEvent(new window.CustomEvent('tv:realcar', { detail: { id: id || null } }));
    }

    // O cartão some quando a proposta seguinte chega: a linha não fica acesa.
    disconnectedCallback() {
        super.disconnectedCallback();
        this.realcar('');
    }

    render() {
        const p = dados(this);
        if (!p) return nothing;
        const l = ligacao(p.ligacao);
        this.idLigacao = l.id;
        const frase = leitura(l);
        const selo = l.transporte.filter((t) => t !== 'radio').map((t) => t.toUpperCase()).join('+');
        const placa = (nome, porta) => html`<div class="tv-cl-placa">
            <strong>${nome}</strong>
            <span class=${porta ? 'tv-cl-porta' : 'tv-cl-porta tv-cl-sem-porta'} title=${porta || nothing}>${porta ? abreviar(porta) : 'porta não identificada'}</span>
        </div>`;
        return html`<div
            class="tv-cl tv-cl-${l.camada} tv-cl-${l.estado}${l.veredito === 'presumida' ? ' tv-cl-presumida' : ''}"
            tabindex="-1" role="group" aria-label=${l.nome_a + ' e ' + l.nome_b + ': ' + frase}>
            <div class="tv-cl-pontas">
                ${placa(l.nome_a, l.porta_a)}
                <svg class="tv-cl-linha" viewBox="0 0 96 28" aria-hidden="true" focusable="false">
                    <line class="tv-cl-traco" x1="2" y1="16" x2="94" y2="16"></line>
                    ${l.transporte.indexOf('radio') >= 0 ? svg`<text x="22" y="9" text-anchor="middle">))) (((</text>` : nothing}
                    ${selo ? svg`<text x="74" y="9" text-anchor="middle">${selo}</text>` : nothing}
                    ${l.conflito ? svg`<path class="tv-cl-losango" d="M48 6l10 10-10 10-10-10z"></path>
                        <text x="48" y="19.5" text-anchor="middle">≠</text>` : nothing}
                    ${l.epicentro ? svg`<path class="tv-cl-corte" d="M43 11l10 10M53 11l-10 10"></path>` : nothing}
                </svg>
                ${placa(l.nome_b, l.porta_b)}
            </div>
            <p class="tv-cl-leitura">${frase}</p>
        </div>`;
    }
}

// ── BalancaDeProvas ─────────────────────────────────────────────────────────
// As provas de cada lado em cada prato, com o peso da RD-14. A trave pende
// para o prato mais pesado, e a frase diz o mesmo: quem decide vê por quê.
class BalancaDeProvas extends A2uiLitElement {
    render() {
        const p = dados(this);
        if (!p) return nothing;
        const a = prato(p.prato_a), b = prato(p.prato_b);
        const graus = inclinacao(a.peso, b.peso);
        let frase = 'Em equilíbrio: ' + a.peso + ' de cada lado.';
        if (!a.provas.length && !b.provas.length) frase = 'Nenhuma prova nos pratos.';
        else if (graus) frase = 'Pende para ' + (graus < 0 ? a : b).titulo + ': ' + Math.max(a.peso, b.peso) + ' contra ' + Math.min(a.peso, b.peso) + '.';
        const desenhar = (q, pesado) => html`<section class=${pesado ? 'tv-bp-prato tv-bp-pesado' : 'tv-bp-prato'}>
            <h3>${q.titulo} <span class="tv-bp-peso">${q.peso}</span></h3>
            ${q.provas.length ? html`<ul>${q.provas.map(({ fonte, peso, texto }) => html`<li>
                <strong>${fonte}</strong> <span class="tv-bp-peso">${peso}</span>
                <p>${texto}</p>
            </li>`)}</ul>` : html`<p class="tv-bp-vazio">nenhuma prova deste lado</p>`}
            ${q.ocultas ? html`<p class="tv-bp-vazio">e mais ${q.ocultas}</p>` : nothing}
        </section>`;
        return html`<div class="tv-bp" role="group" aria-label="Balança de provas">
            <svg class="tv-bp-trave" viewBox="0 0 200 46" aria-hidden="true" focusable="false">
                <path d="M100 10v30M84 42h32"></path>
                <g transform="rotate(${graus} 100 10)">
                    <path d="M24 10h152M24 10v10M176 10v10M8 20h32M160 20h32"></path>
                </g>
                <circle cx="100" cy="10" r="3"></circle>
            </svg>
            <p class="tv-bp-frase">${frase}</p>
            <div class="tv-bp-pratos">${desenhar(a, graus < 0)}${desenhar(b, graus > 0)}</div>
        </div>`;
    }
}

// ── MiniVizinhanca ──────────────────────────────────────────────────────────
// Um salto ao redor da ligação, até 12 nós. A ligação em foco vai ao centro;
// se ainda é proposta, tracejada.
class MiniVizinhanca extends A2uiLitElement {
    render() {
        const p = dados(this);
        if (!p) return nothing;
        const v = vizinhanca(p.nos, p.ligacoes);
        if (!v.nos.length) return html`<p class="tv-mv-vazio">Sem vizinhança para mostrar.</p>`;
        const legenda = (v.arestas.some((x) => x.proposta) ? 'Tracejada: a ligação proposta.' : '')
            + (v.ocultos ? ' Mais ' + v.ocultos + ' fora do desenho.' : '');
        return html`<figure class="tv-mv">
            <svg viewBox="0 0 320 200" role="img"
                aria-label=${'Vizinhança de um salto: ' + v.nos.map((n) => n.nome).join(', ')}>
                ${v.arestas.map((x) => svg`<line class=${x.proposta ? 'tv-mv-proposta' : (x.foco ? 'tv-mv-foco' : 'tv-mv-ligacao')}
                    x1=${x.x1} y1=${x.y1} x2=${x.x2} y2=${x.y2}></line>`)}
                ${v.nos.map(({ nome, rotulo, ponta, x, y, ty }) => svg`<g class=${ponta ? 'tv-mv-no tv-mv-ponta' : 'tv-mv-no'}>
                    <title>${nome}</title>
                    <rect x=${x - 10} y=${y - 7} width="20" height="14" rx="3"></rect>
                    <text x=${x} y=${ty} text-anchor="middle">${rotulo}</text>
                </g>`)}
            </svg>
            ${legenda ? html`<figcaption>${legenda.trim()}</figcaption>` : nothing}
        </figure>`;
    }
}

// Propriedades com os tipos comuns do A2UI 1.0 (roadmap, "Regra de montagem").
// O formato do que vai dentro de cada uma está no catalogo.md.
const proprio = (name, tagName, element, propriedades) => ({ name, tagName, element, schema: z.object(propriedades).strict() });

export const catalogo = new Catalog(CATALOGO, '1.0', [
    proprio('CartaoLigacao', 'tv-cartao-ligacao', CartaoLigacao, { ligacao: CommonSchemas.DynamicValue }),
    proprio('BalancaDeProvas', 'tv-balanca-de-provas', BalancaDeProvas, {
        prato_a: CommonSchemas.DynamicValue, prato_b: CommonSchemas.DynamicValue,
    }),
    proprio('MiniVizinhanca', 'tv-mini-vizinhanca', MiniVizinhanca, {
        nos: CommonSchemas.DynamicValue, ligacoes: CommonSchemas.DynamicValue,
    }),
]);

export const basico = new Catalog(BASICO, '1.0',
    [A2uiText, A2uiRow, A2uiColumn, A2uiList, A2uiCard, A2uiDivider, A2uiButton, A2uiTextField]);
