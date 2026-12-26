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
import { dizer } from '../viva/tipos.js';
import { A, BASICO, CATALOGO, inclinacao, L, leitura, ligacao, prato, vizinhanca } from './logica.js';

const dados = (el) => (el.controller ? el.controller.props : null);

// ── CartaoLigacao ───────────────────────────────────────────────────────────
// A ligação como o mapa e o dossiê a desenham (013, RF-11): quem a desenha é a
// página, por `window.TVMapa` (principal.js do mapa). Embaixo, a frase.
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
        return html`<div class="tv-cl" tabindex="-1" role="group" aria-label=${l.nome_a + ' e ' + l.nome_b + ': ' + frase}>
            ${window.TVMapa.desenhar(l, [{ nome: l.nome_a, porta: l.porta_a }, { nome: l.nome_b, porta: l.porta_b }])}
            <p class="tv-nota">${frase}</p>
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
            ${q.provas.length ? html`<ul class="tv-provas">${q.provas.map(({ fonte, peso, texto }) => html`<li>
                <strong>${dizer(fonte)}</strong> <span class="tv-bp-peso">${peso}</span>
                <p>${texto}</p>
            </li>`)}</ul>` : html`<p class="tv-nota">nenhuma prova deste lado</p>`}
            ${q.ocultas ? html`<p class="tv-nota">e mais ${q.ocultas}</p>` : nothing}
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
const ESCALA = 0.75;   // o desenho é menor que o mapa, e o traço também

// Um salto ao redor da ligação, até 12 nós, com os ícones e os traços do mapa.
// A ligação em foco vai ao centro, com a faixa que ela tem no mapa por baixo.
class MiniVizinhanca extends A2uiLitElement {
    render() {
        const p = dados(this);
        if (!p) return nothing;
        const v = vizinhanca(p.nos, p.ligacoes);
        if (!v.nos.length) return html`<p class="tv-nota">Sem vizinhança para mostrar.</p>`;
        const legenda = (v.arestas.some((x) => x.proposta) ? 'Com a faixa: a ligação proposta.' : '')
            + (v.ocultos ? ' Mais ' + v.ocultos + ' fora do desenho.' : '');
        return html`<figure class="tv-mv">
            <svg viewBox=${'0 0 ' + L + ' ' + A} role="img"
                aria-label=${'Vizinhança de um salto: ' + v.nos.map((n) => n.nome).join(', ')}>
                ${v.arestas.map((x) => {
                    const t = window.TVMapa.traco(x.a, x.b) || {}, d = t.dupla, larga = (d ? 4 * d.risco + d.vao : t.largura || 1.7) * ESCALA;
                    const linha = (classe, mais, risco) => svg`<line class=${classe} x1=${x.x1} y1=${x.y1} x2=${x.x2} y2=${x.y2}
                        stroke=${mais.cor || nothing} stroke-width=${mais.largura} stroke-linecap=${risco ? t.ponta : 'butt'} stroke-dasharray=${risco || nothing}></line>`;
                    return [
                        x.foco ? linha(x.proposta ? 'tv-mv-faixa tv-mv-proposta' : 'tv-mv-faixa', { largura: 9 }) : nothing,
                        linha('tv-mv-ligacao', { cor: x.foco ? t.corNaFaixa : t.cor, largura: larga }, (t.traco || []).map((n) => n * ESCALA).join(' ')),
                        d ? linha('tv-mv-vao', { largura: d.vao * ESCALA }) : nothing,
                    ];
                })}
                ${v.nos.map(({ id, nome, rotulo, ponta, x, y, tx, ty, ancora }) => svg`<g class=${ponta ? 'tv-mv-no tv-mv-ponta' : 'tv-mv-no'}>
                    <title>${nome}</title>
                    ${window.TVMapa.icone(id) ? svg`<image href=${window.TVMapa.icone(id)} x=${x - 12} y=${y - 8} width="24" height="16"></image>`
                        : svg`<circle cx=${x} cy=${y} r="6"></circle>`}
                    <text x=${tx} y=${ty} text-anchor=${ancora}>${rotulo}</text>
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
