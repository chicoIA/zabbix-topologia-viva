// SPDX-License-Identifier: AGPL-3.0-or-later
// As linhas como o Cytoscape as desenha, com o estilo da página e sem tela: a conta é a do próprio desenhista dele.
import { createRequire } from 'node:module';
import { estilo } from '../../assets/js/viva/estilo.js';

const cytoscape = createRequire(import.meta.url)('../../assets/js/cytoscape.min.js');
const cores = Object.fromEntries(['fundo', 'sup', 'sup2', 'texto', 'fraco', 'linha', 'ambar', 'vermelho', 'sombra', 'contra', 'cego', 'destaque'].map((c) => [c, '#808080']));

/** Um Cytoscape sem tela, com o estilo da página. Fecha quando o `teste` acaba: aberto, ele prende o processo. */
export function comEstilo(teste) {
    const cy = cytoscape({ headless: true, styleEnabled: true, style: estilo({ ...cores, fonte: 'Arial' }) });
    teste.after(() => cy.destroy());
    return cy;
}

/** id da ligação → { pontos: [[x, y], …], some }. `some`: o Cytoscape não acha por onde ela sai da ficha, e não a desenha. */
export function tracado(cy) {
    const d = Object.create(cytoscape('renderer', 'canvas').prototype);
    Object.assign(d, { cy, options: {}, arrowShapeWidth: 0.3, pathsEnabled: false, bezierProjPcts: [0.05, 0.225, 0.4, 0.5, 0.6, 0.775, 0.95],
        calculateLabelDimensions: (e, texto) => ({ width: 5 * String(texto).length, height: 9 }), calculateLabelAngles() {} });
    d.registerNodeShapes();
    d.registerArrowShapes();
    const linhas = cy.edges().filter((e) => e.takesUpSpace());
    d.findEdgeControlPoints(linhas.toArray());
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
