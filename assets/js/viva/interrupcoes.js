// SPDX-License-Identifier: AGPL-3.0-or-later
// As interrupções na barra (013, D-22): um botão de uma linha, com a contagem e há quanto tempo foi a última. A lista é um balão do
// próprio navegador (popover), por cima do mapa, que não muda de tamanho: o Esc e o clique fora a fecham, e o foco volta ao botão.
// Quem agrupa e ordena é o incidentes.js. Todo texto entra por textContent (RD-27).
import { faz } from './incidentes.js';

const SINAL = { queda: '✕', porta: '✂', proxy: '⊘', cego: '⊘' };

/**
 * `pendurar(botao, caixa, id, largura)` faz da caixa o balão do botão. `ir(item, lista)` leva o mapa até o ponto, e devolve se a lista
 * fica aberta. Devolve { botao, pintar(itens, agora, onde) }, com `agora` em segundos, pelo relógio do servidor, e `onde` em palavras.
 */
export function montarInterrupcoes({ barra, criar, botao, pendurar, ir }) {
    const abre = botao('tv-interrupcoes'), lista = criar('div', 'tv-balao tv-lista'), conta = criar('p', 'tv-nota'), itensNaTela = criar('ul');
    const fala = criar('span', 'tv-so-leitor');   // só a contagem é anunciada: as horas mudam a cada minuto
    fala.setAttribute('role', 'status');
    itensNaTela.setAttribute('aria-label', 'Interrupções');
    abre.hidden = true;   // até a primeira leitura, não se sabe
    lista.appendChild(conta);
    lista.appendChild(itensNaTela);
    [abre, lista, fala].forEach((e) => barra.appendChild(e));
    pendurar(abre, lista, 'tv-interrupcoes', 430);
    let vista = '';

    return function pintar(itens, agora, onde) {
        const hora = (i) => (i.desde ? faz(agora, i.desde) : 'sem hora'), assinatura = JSON.stringify([itens, itens.map(hora), onde]);
        if (assinatura === vista) return;
        vista = assinatura;
        const total = itens.length ? itens.length + (itens.length === 1 ? ' interrupção' : ' interrupções') : 'Sem interrupções', ultima = Math.max(0, ...itens.map((i) => i.desde || 0));
        abre.hidden = false;
        abre.classList.toggle('tv-calma', !itens.length);
        abre.textContent = '';
        abre.appendChild(criar('strong', '', (itens.length ? '✕ ' : '') + total));
        if (ultima) abre.appendChild(criar('span', '', 'a última ' + faz(agora, ultima)));
        if (fala.textContent !== total) fala.textContent = total;

        // Refazer a lista não pode tirar o foco de quem navega pelo teclado, nem o lugar de quem a rolou.
        const focado = lista.contains(document.activeElement) ? document.activeElement.dataset.chave : null;
        conta.textContent = total + ' ' + onde + '.' + (itens.length ? ' Clique em uma para ir até ela.' : '');
        itensNaTela.textContent = '';
        let volta = null;
        itens.forEach((item) => {
            const b = botao('tv-item tv-item-' + item.tipo, undefined, () => { if (!ir(item, lista)) lista.hidePopover(); });
            const sinal = criar('span', 'tv-sinal', SINAL[item.tipo]), texto = criar('span', 'tv-item-texto');
            const detalhe = [item.detalhe, item.sombra ? item.sombra + ' na sombra' : ''].filter(Boolean).join(' · ');
            sinal.setAttribute('aria-hidden', 'true');
            texto.appendChild(criar('strong', '', item.texto));
            if (detalhe) texto.appendChild(criar('span', '', detalhe));
            [sinal, texto, criar('span', 'tv-hora', hora(item))].forEach((e) => b.appendChild(e));
            if (item.desde) b.title = 'Desde ' + new Date(item.desde * 1000).toLocaleString('pt-BR');
            b.dataset.chave = item.chave;
            const li = criar('li');
            li.appendChild(b);
            itensNaTela.appendChild(li);
            if (item.chave === focado) volta = b;
        });
        // Com a lista inteira montada: antes disso o navegador mede a altura do que há, e encurta a rolagem.
        if (volta) volta.focus({ preventScroll: true });
        else if (focado) abre.focus();   // a que tinha o foco acabou
    };
}
