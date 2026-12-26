// SPDX-License-Identifier: AGPL-3.0-or-later
// As linhas como o Cytoscape as desenha, com o estilo da página e sem tela: a conta é a do próprio desenhista dele.
import { createRequire } from 'node:module';
import { estilo } from '../../assets/js/viva/estilo.js';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');
const cores = Object.fromEntries(['fundo', 'sup', 'sup2', 'texto', 'fraco', 'linha', 'moldura', 'ambar', 'vermelho', 'sombra', 'contra', 'cego', 'destaque'].map((c) => [c, '#808080']));

/** Um Cytoscape sem tela, com o estilo da página. Fecha quando o `teste` acaba: aberto, ele prende o processo. */
export function comEstilo(teste) {
    const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo({ ...cores, tema: 'claro', fonte: 'Arial' }) });
    teste.after(() => cy.destroy());
    return cy;
}

/** O desenhista do Cytoscape sem tela: traça as linhas e mede o texto por letra. */
export function desenhista(cy) {
    const d = Object.create(cytoscape('renderer', 'canvas').prototype);
    Object.assign(d, { cy, options: {}, arrowShapeWidth: 0.3, pathsEnabled: false, bezierProjPcts: [0.05, 0.225, 0.4, 0.5, 0.6, 0.775, 0.95],
        calculateLabelDimensions: (e, texto) => { const linhas = String(texto).split('\n'); return { width: 5 * Math.max(...linhas.map((l) => l.length)), height: 11 * linhas.length }; }, calculateLabelAngles() {} });
    d.registerNodeShapes();
    d.registerArrowShapes();
    return d;
}

/** id da ligação → { pontos: [[x, y], …], some }. `some`: o Cytoscape não acha por onde ela sai da ficha, e não a desenha. */
export function tracado(cy) {
    const linhas = cy.edges().filter((e) => e.takesUpSpace());
    desenhista(cy).findEdgeControlPoints(linhas.toArray());
    return new Map(linhas.map((e) => {
        const { allpts: p = [], edgeType, badLine } = e._private.rscratch, pontos = [];
        if (/bezier/.test(edgeType)) {   // ponta, controle, ponta, controle, …
            for (let i = 0; i + 5 < p.length; i += 4) {
                for (let k = 0; k <= 40; k++) {
                    const t = k / 40, u = 1 - t;
                    pontos.push([0, 1].map((j) => u * u * p[i + j] + 2 * u * t * p[i + 2 + j] + t * t * p[i + 4 + j]));
                }
            }
        } else for (let i = 0; i < p.length; i += 2) pontos.push([p[i], p[i + 1]]);
        return [e.id(), { pontos, some: !!badLine }];
    }));
}
