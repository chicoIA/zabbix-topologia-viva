// SPDX-License-Identifier: AGPL-3.0-or-later
// Os ícones dos equipamentos (013, D-17): desenhados por nós, em SVG embutido, com cor fixa em cada tema, para saírem iguais também na
// impressão. Uma família só, em azul de dois tons com o sinal em branco. A cor de estado vem no lugar do azul, e o selo no canto diz o
// mesmo estado sem depender da cor. Vermelho é só de quem parou.

const svg = (corpo, l, a) => 'data:image/svg+xml;utf8,' + encodeURIComponent(
    `<svg xmlns='http://www.w3.org/2000/svg' width='${l * 4}' height='${a * 4}' viewBox='0 0 ${l} ${a}'>${corpo}</svg>`);
const sinal = (d, w = 1.9) => `<path d='${d}' fill='none' stroke='#fff' stroke-width='${w}' stroke-linecap='round' stroke-linejoin='round'/>`;

/** Desenho → o corpo dele, em 63 × 42 (a rede, em 30 × 18). `c`, `e` e `s`: o tom claro, o escuro e o do lado. */
const CORPO = new Map([
    // Caixa baixa e larga, com as duas setas.
    ['switch', (c, e, s) => `<path d='M4 17L16 8H59L47 17Z' fill='${c}'/><path d='M47 17L59 8V27L47 36Z' fill='${s}'/><path d='M4 17H47V36H4Z' fill='${e}'/>`
        + sinal('M10 23.5H26M23 20.5l3 3-3 3M41 29.5H25M28 26.5l-3 3 3 3')],
    // Chassi alto, com as placas em pé.
    ['olt', (c, e, s) => `<path d='M9 10L16 3H54L47 10Z' fill='${c}'/><path d='M47 10L54 3V32L47 39Z' fill='${s}'/><path d='M9 10H47V39H9Z' fill='${e}'/>`
        + sinal('M15.5 15.5V27M22 15.5V27M28.5 15.5V27M35 15.5V27M41 15.5V27', 2.2) + "<path d='M13.5 33.5H43' stroke='#fff' stroke-width='2.4' stroke-dasharray='2.4 2.7'/>"],
    // Cilindro com as quatro setas.
    ['roteador', (c, e) => `<path d='M8 14V28A23.5 9 0 0 0 55 28V14Z' fill='${e}'/><ellipse cx='31.5' cy='14' rx='23.5' ry='9.5' fill='${c}'/>`
        + sinal('M18 14H27M24.3 11.5l2.7 2.5-2.7 2.5M45 14H36M38.7 11.5L36 14l2.7 2.5M31.5 6.5V11M31.5 21.5V17')],
    // Muro de tijolos.
    ['firewall', (c, e) => `<rect x='12' y='4' width='39' height='34' rx='2' fill='${e}'/><path d='M12 6A2 2 0 0 1 14 4H49A2 2 0 0 1 51 6V12.5H12Z' fill='${c}'/>`
        + "<path d='M12 12.5H51M12 21H51M12 29.5H51M25 4V12.5M38 4V12.5M18.5 12.5V21M31.5 12.5V21M44.5 12.5V21M25 21V29.5M38 21V29.5M18.5 29.5V38M31.5 29.5V38M44.5 29.5V38' stroke='#fff' stroke-width='1.9'/>"],
    // Torre com as ondas dos dois lados.
    ['radio', (c, e) => `<path d='M31.5 13L22 39M31.5 13L41 39M25.5 29.5H37.5M28 22.5H35' fill='none' stroke='${e}' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/>`
        + `<circle cx='31.5' cy='11.5' r='4.5' fill='${c}'/><path d='M22.5 19A11.5 11.5 0 0 1 22.5 4M40.5 19A11.5 11.5 0 0 0 40.5 4M16.5 22.5A18 18 0 0 1 16.5 1.5M46.5 22.5A18 18 0 0 0 46.5 1.5' fill='none' stroke='${c}' stroke-width='2.6' stroke-linecap='round'/>`],
    // Torre estreita com duas gavetas.
    ['servidor', (c, e) => `<rect x='18' y='2' width='27' height='38' rx='3' fill='${e}'/><rect x='21.5' y='6' width='20' height='8' rx='1.5' fill='${c}'/><rect x='21.5' y='17' width='20' height='8' rx='1.5' fill='${c}'/>`
        + sinal('M25 10H31M25 21H31M25 32H38') + "<circle cx='37.5' cy='10' r='1.7' fill='#fff'/><circle cx='37.5' cy='21' r='1.7' fill='#fff'/>"],
    // Sextavado, com o pulso de quem mede.
    ['proxy', (c, e) => `<path d='M21 3H42L53 21L42 39H21L10 21Z' fill='${e}'/><path d='M21 3H42L53 21H10Z' fill='${c}'/>` + sinal('M16.5 21H24L28 12.5L34.5 30L38.5 21H46.5', 2.2)],
    ['nuvem', (c, e) => `<path d='M17 36A10.5 10.5 0 0 1 14.5 15.3 14 14 0 0 1 40 10.5 11 11 0 0 1 51 21.5 7.6 7.6 0 0 1 48 36Z' fill='${c}'/><path d='M17 36A10.5 10.5 0 0 1 7 28.5 60 60 0 0 0 55.4 29.5 7.6 7.6 0 0 1 48 36Z' fill='${e}'/>`],
    // O barramento da rede IP: barra baixa, com três pontos.
    ['segmento', (c, e) => `<rect x='1' y='4' width='28' height='10' rx='5' fill='${e}'/>` + [8, 15, 22].map((x) => `<circle cx='${x}' cy='9' r='1.9' fill='#fff'/>`).join('')],
    // Sem tipo (RF-02): um disco cinza, sem sinal nenhum dentro.
    ['generico', (c, e) => `<circle cx='31.5' cy='21' r='16' fill='${c}' stroke='${e}' stroke-width='2'/>`],
]);

/** Estado → o que vai dentro do selo, no canto de cima. */
const SELO = new Map([
    ['problema', "<path d='M54.5 4.5V9M54.5 12V12.1' stroke-width='2.4'/>"],
    ['epicentro', "<path d='M51.8 5.3l5.4 5.4M57.2 5.3l-5.4 5.4'/>"],
    ['sombra', "<path d='M51 8H58'/>"],
    ['cego', "<circle cx='54.5' cy='8' r='3.6' stroke-width='1.5'/><path d='M52 10.5L57 5.5' stroke-width='1.5'/>"],
    ['desconhecido', "<path d='M52.5 6.3a2 2 0 1 1 2.9 1.9q-.9.5-.9 1.3M54.5 12V12.1' stroke-width='1.7'/>"],
]);

/** As cores que não são de estado. `dentro` e `borda` são de quem não tem tipo. */
export const AZUIS = {
    claro: { claro: '#3990c2', escuro: '#1c6f9e', lado: '#15577d', dentro: '#e3e7eb', borda: '#838d97', selo: '#ffffff' },
    escuro: { claro: '#58b2e2', escuro: '#2a82b5', lado: '#1f6690', dentro: '#2b333c', borda: '#7f8a95', selo: '#0f1318' },
};

const mistura = (cor, com, k) => '#' + [1, 3, 5].map((i) => Math.round(parseInt(cor.slice(i, i + 2), 16) * (1 - k) + com * k).toString(16).padStart(2, '0')).join('');

/** Os nomes dos desenhos que há. */
export const DESENHOS = new Set(CORPO.keys());

/** O tamanho do ícone, em pixels do modelo. */
export const tamanho = (desenho) => (desenho === 'segmento' ? { l: 30, a: 18 } : { l: 63, a: 42 });

/** Que ícone o nó leva: o do tipo dele, ou o genérico, que não sugere nada (RD-34). */
export const desenhoDe = ({ tipo, papel }) => (tipo !== 'host' ? tipo : (DESENHOS.has(papel) ? papel : 'generico'));

const prontos = new Map();
/** O ícone, como endereço de imagem. `visual` é o estado como o grafo.js o diz; `c`, as cores da página, com o `tema`. */
export function icone(desenho, visual, c) {
    const chave = [desenho, visual, c.tema, c.fundo].join();
    if (!prontos.has(chave)) {
        const { l, a } = tamanho(desenho), azul = AZUIS[c.tema], rede = desenho === 'segmento';
        const doEstado = { problema: c.ambar, epicentro: c.vermelho, sombra: c.sombra, cego: c.cego, desconhecido: c.cego }[visual];
        let tons = [azul.claro, azul.escuro, azul.lado];
        if (desenho === 'generico') tons = visual === 'epicentro' || visual === 'sombra' ? [doEstado, doEstado] : [azul.dentro, azul.borda];
        else if (doEstado && visual !== 'problema') tons = [mistura(doEstado, 255, 0.22), doEstado, mistura(doEstado, 0, 0.22)];
        const selo = doEstado && !rede ? `<circle cx='54.5' cy='8' r='7.5' fill='${doEstado}' stroke='${c.fundo}' stroke-width='1.8'/>`
            + `<g fill='none' stroke='${visual === 'sombra' ? '#fff' : azul.selo}' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>${SELO.get(visual)}</g>` : '';
        prontos.set(chave, svg(CORPO.get(desenho)(...tons) + selo, l, a));
    }
    return prontos.get(chave);
}
