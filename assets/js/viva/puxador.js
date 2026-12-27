// SPDX-License-Identifier: AGPL-3.0-or-later
// A borda do dossiê, que se arrasta para dar mais lugar a ele (015, RF-04). A largura vive em `--tv-dossie`, no corpo da página, e o CSS
// a usa para o painel e para o mapa, que cede o lugar. Não é guardada: o dossiê que reabre volta à do CSS.
const MENOR = 300, SOBRA = 240, PASSO = 32;   // o que sempre resta de mapa, e o passo das setas

/** `mudou()` avisa o mapa de que ele tem outra largura. Devolve `esquecer()`. */
export function montarPuxador({ corpo, dossie, criar, mudou }) {
    const barra = criar('div', 'tv-puxador');
    barra.tabIndex = 0;
    barra.title = 'Arraste para alargar o dossiê. Clique duplo volta ao tamanho de antes.';
    [['role', 'separator'], ['aria-orientation', 'vertical'], ['aria-label', 'Largura do dossiê']].forEach(([k, v]) => barra.setAttribute(k, v));
    corpo.appendChild(barra);

    const largura = (px) => {
        const nova = Math.round(Math.max(MENOR, Math.min(corpo.clientWidth - SOBRA, px)));
        corpo.style.setProperty('--tv-dossie', nova + 'px');
        barra.setAttribute('aria-valuenow', String(nova));
        mudou();
    };
    const esquecer = () => {
        corpo.style.removeProperty('--tv-dossie');
        mudou();
    };
    let puxando = false;
    barra.addEventListener('pointerdown', (ev) => {
        if (ev.button) return;
        puxando = true;
        if (barra.setPointerCapture) barra.setPointerCapture(ev.pointerId);
        ev.preventDefault();   // senão o arraste seleciona o texto do dossiê
    });
    barra.addEventListener('pointermove', (ev) => { if (puxando) largura(corpo.getBoundingClientRect().right - ev.clientX); });
    ['pointerup', 'pointercancel'].forEach((nome) => barra.addEventListener(nome, () => { puxando = false; }));
    barra.addEventListener('dblclick', esquecer);
    barra.addEventListener('keydown', (ev) => {
        const sentido = { ArrowLeft: 1, ArrowRight: -1 }[ev.key];
        if (!sentido) return;
        ev.preventDefault();
        largura(dossie.offsetWidth + sentido * PASSO);
    });
    return esquecer;
}
