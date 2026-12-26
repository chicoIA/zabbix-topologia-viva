// SPDX-License-Identifier: AGPL-3.0-or-later
// A ligação fora do mapa (013, RF-11), como no mapa: os dois ícones, a linha com a cor e o traço dela, o texto no meio e, embaixo, o
// nome e a porta de cada ponta. É um desenho só, para o dossiê, o Assunto da conversa e o cartão da mesa. Todo texto entra por
// textContent (RD-27).
import { abreviar } from './portas.js';
import { amostraDa, rotuloDa, TIPOS, tipoDa } from './tipos.js';

/** `pontas`: as duas, na ordem a, b, como { nome, porta, icone }, com o endereço da imagem ou vazio. `cores`: as da página, com o `tema`. */
export function desenharLigacao(l, pontas, cores, criar) {
    const caixa = criar('div', 'tv-lig'), desenho = criar('div', 'tv-lig-desenho'), linha = criar('div', 'tv-lig-linha'), nomes = criar('ul', 'tv-pontas');
    const imagem = (endereco, classe) => {
        const i = criar('img', classe);
        i.src = endereco;
        i.alt = '';   // os textos dizem o mesmo
        return i;
    };
    const texto = criar('span', 'tv-lig-texto', rotuloDa(l, true));
    const cor = l.estado === 'queda' ? cores.vermelho : (l.conflito ? cores.ambar : TIPOS.get(tipoDa(l))[cores.tema]);
    texto.style.borderColor = cor;
    if (l.estado === 'queda' || l.conflito) texto.style.color = cor;
    linha.appendChild(imagem(amostraDa(l, cores, 600), ''));   // mais comprida que o lugar: o que sobra não aparece, e o traço não estica
    linha.appendChild(texto);
    [pontas[0].icone && imagem(pontas[0].icone, 'tv-icone'), linha, pontas[1].icone && imagem(pontas[1].icone, 'tv-icone')]
        .filter(Boolean).forEach((e) => desenho.appendChild(e));
    pontas.forEach(({ nome, porta }) => {
        const li = criar('li'), daPorta = criar('span', '', porta ? abreviar(porta) : 'porta não identificada');
        if (porta) daPorta.title = porta;
        li.appendChild(criar('strong', '', nome));
        li.appendChild(daPorta);
        nomes.appendChild(li);
    });
    caixa.appendChild(desenho);
    caixa.appendChild(nomes);
    return caixa;
}
