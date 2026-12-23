// SPDX-License-Identifier: AGPL-3.0-or-later
// Mesa de investigação (feature 006): a porta de entrada.
//
// É a única parte da mesa que viaja com o pacote do mapa (nt-viva.js): o botão
// da barra e a carga sob demanda. O renderizador A2UI, o catálogo e o painel
// ficam no nt-mesa.js, que só é baixado no primeiro clique (requirements,
// seção 6: a página abre sem baixar a mesa).
import { urlDoPacote } from './logica.js';

let carga = null;

function carregar() {
    if (carga) return carga;
    carga = new Promise((ok, falhou) => {
        const mapa = document.querySelector('script[src*="nt-viva.js"]');
        const s = document.createElement('script');
        s.src = urlDoPacote(mapa && mapa.getAttribute('src'));
        s.onload = ok;
        s.onerror = falhou;
        document.head.appendChild(s);
    });
    // Falhou: o próximo clique tenta de novo.
    carga.catch(() => { carga = null; });
    return carga;
}

/**
 * Põe o botão "Mesa" na barra do mapa. Sem `urls.mesa` no tv-config, a mesa
 * não aparece. `cfg` é o tv-config já lido; `barra`, o elemento `.tv-barra`.
 */
export function ligarMesa(cfg, barra) {
    if (!cfg || !cfg.urls || !cfg.urls.mesa || !barra) return;
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'tv-botao tv-abrir-mesa';
    b.textContent = 'Mesa';
    b.setAttribute('aria-expanded', 'false');
    b.setAttribute('aria-controls', 'tv-mesa');
    let esperando = false;
    b.addEventListener('click', () => {
        // Segundo clique durante a carga abriria e fecharia a mesa.
        if (esperando) return;
        esperando = true;
        carregar().then(
            () => { if (window.TVMesa) window.TVMesa.alternar(); },
            () => { b.title = 'A mesa não carregou. Tente de novo.'; }
        ).then(() => { esperando = false; });
    });
    barra.appendChild(b);
}
