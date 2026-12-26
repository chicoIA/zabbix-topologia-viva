// SPDX-License-Identifier: AGPL-3.0-or-later
// A legenda do mapa (013, RF-03): uma caixa que flutua no canto e se recolhe, com a amostra de cada traço igual à do desenho (tipos.js).
import { icone } from './icones.js';
import { amostra, duplaDa, FAIXA, LARGURA, naFaixa, PRESUMIDA, RESTO, SEM_VISAO, TIPOS } from './tipos.js';

const GUARDADA = 'tv-legenda';

/** `cores`: as da página, com o `tema`. Devolve { caixa, aberta(), filtrar(filtro), recolher(sim) }. */
export function montarLegenda({ criar, cores }) {
    const caixa = criar('details', 'tv-legenda tv-flutua'), titulo = criar('summary', '', 'Legenda'), corpo = criar('div');
    caixa.appendChild(titulo);
    caixa.appendChild(corpo);
    const linha = (imagem, texto) => {
        const l = criar('div', 'tv-legenda-linha'), i = criar('img');
        i.src = imagem;
        i.alt = '';   // o texto ao lado diz o mesmo
        l.appendChild(i);
        l.appendChild(criar('span', '', texto));
        corpo.appendChild(l);
        return l;
    };
    const traco = (texto, mais, tipo = 'fisica') => linha(amostra(tipo, cores.tema, mais), texto);

    corpo.appendChild(criar('h3', '', 'Ligações'));
    TIPOS.forEach(({ nome }, tipo) => {
        traco(nome, tipo === 'fisica' ? { largura: 2 } : {}, tipo);
        if (tipo === 'fisica') traco('Física por DWDM', { dupla: duplaDa({}) });
    });
    corpo.appendChild(criar('h3', '', 'Sinais'));
    traco('✂ caiu, no traço do tipo', { cor: cores.vermelho, largura: LARGURA.queda });
    traco('Na sombra de uma queda', { cor: cores.sombra });
    traco('Sem visão ou sem dado', { traco: SEM_VISAO });
    traco('≠ Em conflito', { largura: 2, losango: cores.ambar });
    traco('Presumida, em qualquer tipo', { largura: LARGURA.fisica * PRESUMIDA });
    traco('Rascunho ou em edição', { largura: 2, faixa: cores.destaque, cor: naFaixa(TIPOS.get('fisica')[cores.tema], cores, FAIXA[cores.tema]) });
    const resto = traco('Fora do filtro', { cor: RESTO[cores.tema], largura: LARGURA.resto });
    corpo.appendChild(criar('h3', '', 'Equipamento'));
    linha(icone('generico', 'vivo', cores), 'Sem tipo definido');

    // A escolha da pessoa vale para as próximas vezes. Com um painel aberto o mapa fica estreito: a legenda se recolhe, e volta depois.
    let quer = window.innerWidth >= 1000, recolhida = false;
    try {
        quer = localStorage.getItem(GUARDADA) ? localStorage.getItem(GUARDADA) === 'aberta' : quer;
    } catch (e) {
        // Navegação privada: vale o de sempre.
    }
    caixa.open = quer;
    titulo.addEventListener('click', () => {   // antes de o navegador abrir ou fechar
        if (recolhida) return;
        quer = !caixa.open;
        try {
            localStorage.setItem(GUARDADA, quer ? 'aberta' : 'fechada');
        } catch (e) {
            // Idem.
        }
    });
    return {
        caixa,
        aberta: () => caixa.open,
        filtrar: (filtro) => { resto.hidden = filtro === 'todas'; },
        recolher: (sim) => {
            if (sim === recolhida) return;
            recolhida = sim;
            caixa.open = sim ? false : quer;
        },
    };
}
