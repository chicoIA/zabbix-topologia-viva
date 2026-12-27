// SPDX-License-Identifier: AGPL-3.0-or-later
// O tráfego de uma porta no dossiê da ligação (015): entrada, saída e erros em um gráfico só, com período, zoom e janela solta. Os
// números vêm prontos de topologia.viva.trafego, com a permissão de quem olha. Nada disto é guardado: o jeito de cada ligação vive em
// `vistas`, na memória, e morre quando o dossiê se fecha (RF-05). Todo texto entra por textContent (RD-27).
import { abreviar } from './portas.js';

const MINUTO = 60, HORA = 3600, DIA = 86400;
export const PERIODOS = [['30 min', 30 * MINUTO], ['1 h', HORA], ['6 h', 6 * HORA], ['24 h', DIA], ['7 d', 7 * DIA], ['30 d', 30 * DIA]];
const PADRAO = PERIODOS[0][1], MENOR = 5 * MINUTO, MAIOR = 366 * DIA;
const RITMO_MS = 30000;   // de quanto em quanto o gráfico que acompanha o agora pede de novo
const PAPEIS = [['entrada', 'Entrada'], ['saida', 'Saída'], ['erros_entrada', 'Erros de entrada'], ['erros_saida', 'Erros de saída']];

// ── Contas, sem tela ────────────────────────────────────────────────────────
/** 549658256 → "550 Mb/s". Como o Zabbix: de mil em mil, porque é bit por segundo. */
export function emBits(v) {
    if (v === null || v === undefined || !isFinite(v)) return '–';
    let i = 0, n = Math.abs(v);
    while (n >= 999.5 && i < 4) {
        n /= 1000;
        i++;
    }
    return n.toLocaleString('pt-BR', { maximumSignificantDigits: 3 }) + ' ' + ['b/s', 'kb/s', 'Mb/s', 'Gb/s', 'Tb/s'][i];
}

/** As linhas do fundo, de zero até passar do maior: poucas, em números redondos. */
export function degraus(v) {
    const maior = Math.max(v, 1), base = Math.pow(10, Math.floor(Math.log10(maior))), passo = [0.2, 0.5, 1, 2, 5].map((k) => k * base).find((p) => maior / p <= 4) || base;
    return Array.from({ length: Math.max(1, Math.ceil(maior / passo - 1e-9)) + 1 }, (_, i) => i * passo);
}

/** Os horários do eixo, em hora cheia de quem olha: [[segundo, texto], …], até `cabem`. */
export function horarios(de, ate, cabem, fuso = (t) => -new Date(t * 1000).getTimezoneOffset() * MINUTO) {
    const passo = [1, 2, 5, 10, 15, 30, 60, 120, 180, 360, 720, 1440, 2880, 7200, 10080, 43200].map((m) => m * MINUTO)
        .find((p) => (ate - de) / p <= Math.max(1, cabem)) || 90 * DIA;
    const sai = [], la0 = fuso(de);   // o fuso é o de cada marca: no dia em que o horário de verão muda, o começo e o fim têm um cada
    for (let u = Math.ceil((de + la0) / passo) * passo; u - la0 <= ate + HORA; u += passo) {
        const t = u - fuso(u - la0), la = u - t;
        if (t < de || t > ate) continue;
        const local = new Date((t + la) * 1000).toISOString();   // o relógio de quem olha, lido como se fosse UTC
        sai.push([t, local.slice(11, 16) === '00:00' ? local.slice(8, 10) + '/' + local.slice(5, 7) : local.slice(11, 16)]);
    }
    return sai;
}

/** Os trechos contínuos de uma coluna: sem leitura por mais que `lacuna` segundos, a linha se parte. */
export function trechos(pontos, coluna, lacuna) {
    const sai = [];
    pontos.forEach((p) => {
        if (p[coluna] === null) return;
        const atual = sai[sai.length - 1];
        if (atual && p[0] - atual[atual.length - 1][0] <= lacuna) atual.push([p[0], p[coluna]]);
        else sai.push([[p[0], p[coluna]]]);
    });
    return sai;
}

/** De uma coluna de tráfego (1 ou 2): o último valor, a média e o pico, que está duas colunas depois. */
export function resumir(pontos, coluna, desde = -Infinity) {   // `desde`: a leitura mais velha que isso não é "agora", é coleta parada
    const com = pontos.filter((p) => p[coluna] !== null);
    if (!com.length) return { agora: null, media: null, pico: null };
    const fim = com[com.length - 1];
    return { agora: fim[0] >= desde ? fim[coluna] : null, media: com.reduce((s, p) => s + p[coluna], 0) / com.length, pico: Math.max(...com.map((p) => p[coluna + 2])) };
}

export const vistaNova = () => ({ lado: null, periodo: PADRAO, escolhido: PADRAO, de: 0, ate: null, fora: null });
/** O período à vista. `ate` nulo acompanha o agora. */
export const limites = (v, agora) => (v.ate === null ? [agora - v.periodo, agora] : [v.de, v.ate]);
/** Mostra de `de` a `ate`. O que passa do agora volta a acompanhá-lo, com o mesmo tamanho. */
export function irPara(v, de, ate, agora) {
    const largura = Math.min(MAIOR, Math.max(MENOR, ate - de)), meio = (de + ate) / 2;
    if (meio + largura / 2 >= agora) return Object.assign(v, { periodo: Math.round(largura), ate: null });
    return Object.assign(v, { de: Math.round(meio - largura / 2), ate: Math.round(meio + largura / 2) });
}
/** `vezes` menor que 1 aproxima. Quem acompanha o agora continua nele: o que muda é até onde se vê para trás. */
export function aproximar(v, vezes, agora) {
    const [de, ate] = limites(v, agora), meio = (de + ate) / 2, metade = (ate - de) * vezes / 2;
    return v.ate === null ? irPara(v, ate - Math.min(MAIOR, 2 * metade), ate, agora) : irPara(v, meio - metade, meio + metade, agora);
}
export function andar(v, sentido, agora) {
    const [de, ate] = limites(v, agora), passo = sentido * (ate - de) / 2;
    return irPara(v, de + passo, ate + passo, agora);
}

const dois = (n) => String(n).padStart(2, '0');
const hora = (t, comDia) => { const d = new Date(t * 1000); return (comDia ? dois(d.getDate()) + '/' + dois(d.getMonth() + 1) + ' ' : '') + dois(d.getHours()) + ':' + dois(d.getMinutes()); };

// ── Tela ────────────────────────────────────────────────────────────────────
/**
 * `pedir`, `criar` e `botao` são os do principal.js; `corpo`, onde a janela solta flutua; `agora()`, o relógio do servidor, em segundos.
 * `associar(argumentos)` grava os itens de uma porta e promete { feito } | { rascunho } | { erro }; `podeAssociar()` diz se a pessoa corrige.
 * Devolve `mostrar(id, pontas)`, o elemento do dossiê daquela ligação, `ocultar()`, `recarregar()` e `esquecer()`, para quando o dossiê
 * se fecha.
 */
export function montarTrafego({ corpo, raiz, url, pedir, criar, botao, agora, associar, podeAssociar }) {
    const vistas = new Map();   // id da ligação → como a pessoa deixou o gráfico dela
    let ligacao = '', pontas = [], vista = null, dados = null, vez = 0, relogio = null, falha = '';
    let vazias = new Set();     // os lados que já se sabe que não têm item
    let apontado = null, marcando = null;

    const juntar = (dono, ...filhos) => { filhos.filter(Boolean).forEach((e) => dono.appendChild(e)); return dono; };
    const comDica = (b, dica) => { b.title = dica; b.setAttribute('aria-label', dica); return b; };
    const svg = (nome, atributos, texto) => {
        const e = document.createElementNS('http://www.w3.org/2000/svg', nome);
        Object.keys(atributos).forEach((k) => e.setAttribute(k, atributos[k]));
        if (texto) e.textContent = texto;
        return e;
    };

    const lugar = criar('section', 'tv-trafego-lugar');   // o que fica no dossiê: o painel, ou o recado de que ele está solto
    const painel = criar('div', 'tv-trafego');
    const mudar = (fazer) => (ev) => {
        const alvo = ev && ev.currentTarget, focado = alvo && alvo === document.activeElement;
        fazer();
        ler();
        if (focado && (alvo.hidden || alvo.disabled)) quadro.focus();   // o botão cumpriu o pedido e saiu: o teclado não fica sem lugar
    };
    const recuar = comDica(botao('', '‹', mudar(() => andar(vista, -1, agora()))), 'Mais para trás');
    const avancar = comDica(botao('', '›', mudar(() => andar(vista, 1, agora()))), 'Mais para a frente');
    const solta = botao('', '', () => (vista.fora ? devolver() : soltar()));
    const icones = juntar(criar('span', 'tv-tr-icones'), recuar, comDica(botao('', '–', mudar(() => aproximar(vista, 2, agora()))), 'Afastar'),
        comDica(botao('', '+', mudar(() => aproximar(vista, 0.5, agora()))), 'Aproximar'), avancar, solta);
    const lados = criar('div', 'tv-tr-lados'), periodos = criar('div', 'tv-tr-periodos');
    lados.setAttribute('role', 'group');
    lados.setAttribute('aria-label', 'Porta vista');
    periodos.setAttribute('role', 'group');
    periodos.setAttribute('aria-label', 'Período');
    const botoes = PERIODOS.map(([nome, s]) => botao('', nome, mudar(() => Object.assign(vista, { periodo: s, escolhido: s, ate: null }))));
    const aoAgora = botao('tv-tr-agora', 'Agora', mudar(() => Object.assign(vista, { periodo: vista.escolhido, ate: null })));
    juntar(periodos, ...botoes, aoAgora);

    // A tabela é a legenda, e diz em número o que o gráfico desenha: agora, ou na hora em que está o ponteiro.
    const tabela = criar('table', 'tv-tr-tabela'), quandoE = criar('th', '', 'Agora'), celulas = {};
    const cabeca = juntar(criar('tr'), criar('td'), quandoE, criar('th', '', 'Média'), criar('th', '', 'Pico'));
    tabela.appendChild(cabeca);
    [['entrada', 'Entrada'], ['saida', 'Saída'], ['erros', 'Erros']].forEach(([papel, nome]) => {
        const titulo = juntar(criar('th'), criar('span', 'tv-tr-cor tv-tr-' + papel), criar('span', '', nome));
        titulo.setAttribute('scope', 'row');
        celulas[papel] = [criar('td'), criar('td')].concat(papel === 'erros' ? [] : criar('td'));
        if (papel === 'erros') celulas[papel][1].colSpan = 2;
        tabela.appendChild(juntar(criar('tr'), titulo, ...celulas[papel]));
    });

    const quadro = criar('div', 'tv-tr-quadro'), rodape = criar('p', 'tv-nota tv-tr-rodape'), itens = botao('tv-botao tv-leve', 'Trocar itens', () => abrirItens());
    const falta = criar('p', 'tv-nota', 'O mapa não achou no Zabbix o item de tráfego desta porta.');
    juntar(painel, juntar(criar('div', 'tv-tr-topo'), criar('h3', '', 'Tráfego'), icones), lados, periodos, falta, tabela, quadro, rodape, itens);
    const recado = juntar(criar('div', 'tv-tr-recado'), criar('p', 'tv-nota', 'O tráfego está na janela solta.'), botao('tv-botao tv-leve', 'Devolver ao dossiê', () => devolver()));

    // ── Os números ──────────────────────────────────────────────────────────
    const ponta = () => pontas[vista.lado || 0];
    /** `tenta`: o lado a experimentar enquanto a pessoa não escolheu nenhum. */
    function ler(tenta) {
        clearTimeout(relogio);
        marcando = null;
        const minha = ++vez, lado = tenta === undefined ? vista.lado || 0 : tenta, { host, porta } = pontas[lado], [de, ate] = limites(vista, Math.floor(agora()));
        painel.classList.add('tv-tr-lendo');   // o desenho de antes fica, esmaecido, até o novo chegar
        pintarBotoes();
        return pedir(url, { host, porta, de, ate, pontos: Math.min(800, Math.max(150, Math.round((quadro.clientWidth || 340) / 2))) }).then((r) => {
            if (minha !== vez) return;
            painel.classList.remove('tv-tr-lendo');
            falha = r.erro ? r.detalhe || 'Os números não vieram agora.' : '';
            const lendo = apontado === null || !dados ? null : dados.pontos[apontado][0];   // o ponto que a pessoa lê continua lido
            if (r.erro && dados && dados.lado !== lado) dados = apontado = null;   // o número da outra porta não fica com o nome desta
            if (!r.erro) {
                dados = r.pontos ? Object.assign(r, { lado }) : null;
                apontado = lendo === null || !dados ? null : maisPerto(lendo);
                if (dados) vazias.delete(lado);
                else vazias.add(lado);
                // Na primeira vez, se esta ponta não tem item, a outra pode ter.
                if (!dados && vista.lado === null && pontas.length > 1 && lado === 0) {
                    ler(1);
                    return;
                }
                if (vista.lado === null) vista.lado = dados ? lado : 0;
            }
            pintar();
            esperar();
        });
    }
    /** Só acompanha o agora com a página à vista, e não troca o desenho debaixo de quem está marcando um trecho. */
    function esperar() {
        if (vista.ate === null && (dados || falha)) relogio = setTimeout(() => (marcando ? esperar() : document.hidden || ler()), RITMO_MS);
    }
    document.addEventListener('visibilitychange', () => { if (!document.hidden && ligacao && vista.ate === null) ler(); });

    // ── O desenho ───────────────────────────────────────────────────────────
    function pintarBotoes() {
        botoes.forEach((b, i) => b.setAttribute('aria-pressed', String(vista.ate === null && vista.periodo === PERIODOS[i][1])));
        aoAgora.hidden = vista.ate === null && PERIODOS.some(([, s]) => s === vista.periodo);
        avancar.disabled = vista.ate === null;
        comDica(solta, vista.fora ? 'Devolver ao dossiê' : 'Soltar em uma janela').textContent = vista.fora ? '⇲' : '⧉';
        [...lados.children].forEach((b, i) => b.setAttribute('aria-pressed', String(i === (vista.lado || 0))));
    }

    function pintar() {
        const pode = podeAssociar();
        // Sem item, o dossiê não fala de tráfego; quem corrige vê como associar (RF-07).
        lugar.hidden = !dados && !falha && !(vazias.size && pode) && !vista.fora;
        [icones, periodos, tabela, quadro, rodape].forEach((e) => { e.hidden = !dados; });
        falta.hidden = !!dados || !(falha || vazias.size);
        falta.textContent = falha || 'O mapa não achou no Zabbix o item de tráfego desta porta.';
        lados.hidden = pontas.length < 2 || (!dados && !falha && vazias.size < 1);
        itens.hidden = !pode;
        itens.textContent = dados ? 'Trocar itens' : 'Associar itens';
        pintarBotoes();
        if (!dados) return;
        const [de, ate] = [dados.de, dados.ate], total = !dados.erros || !dados.pontos.length ? null : (dados.erros.entrada || 0) + (dados.erros.saida || 0);
        const comDia = ate - de > DIA || new Date(de * 1000).toDateString() !== new Date(agora() * 1000).toDateString(), desde = vista.ate === null ? ate - dados.lacuna : undefined;
        const p = apontado === null ? null : dados.pontos[apontado];
        const agoras = [1, 2].map((c) => resumir(dados.pontos, c, desde).agora).filter((v) => v !== null);
        const uso = dados.velocidade && agoras.length ? Math.max(...agoras) / dados.velocidade * 100 : null;
        quandoE.textContent = p ? hora(p[0], comDia) : (vista.ate === null ? 'Agora' : 'No fim');
        ['entrada', 'saida'].forEach((papel, i) => {
            const r = resumir(dados.pontos, i + 1, desde);
            [p ? p[i + 1] : r.agora, r.media, r.pico].forEach((v, k) => { celulas[papel][k].textContent = emBits(v); });
        });
        const doPonto = (q) => (q ? Math.round((q[5] || 0) + (q[6] || 0)) : 0).toLocaleString('pt-BR');
        celulas.erros[0].textContent = total === null ? '–' : doPonto(p || dados.pontos[dados.pontos.length - 1]);
        celulas.erros[1].textContent = total === null ? (dados.erros ? '–' : 'sem item') : total.toLocaleString('pt-BR') + ' no período';
        tabela.classList.toggle('tv-tr-com-erro', !!total);
        rodape.textContent = falha || [hora(de, comDia) + ' a ' + hora(ate, comDia), dados.pontos.length ? '' : 'nenhuma leitura neste período', vista.ate === null ? 'ao vivo' : '', dados.fonte === 'tendencias' ? 'médias de 1 hora' : '',
            dados.velocidade ? 'porta de ' + emBits(dados.velocidade) + (uso === null ? '' : ', ' + uso.toLocaleString('pt-BR', { maximumFractionDigits: uso < 10 ? 1 : 0 }) + '% em uso') : '']
            .filter(Boolean).join(' · ');
        dizerPonto();
        tracar();
    }

    const PE = 16, FAIXA_ERRO = 18, TOPO = 6;
    let x = null, tempoEm = null, largo = 0, alto = 0;   // segundo → pixel, a volta e a largura, do último desenho
    function tracar() {
        const L = quadro.clientWidth || largo || 340, A = quadro.clientHeight || alto || 180, { de, ate, pontos, lacuna, passo } = dados;
        const base = A - PE - (dados.erros ? FAIXA_ERRO + 4 : 0), marcas = degraus(1.05 * Math.max(1, ...pontos.map((p) => Math.max(p[1] || 0, p[2] || 0)))), teto = marcas[marcas.length - 1];
        largo = L;
        alto = A;
        x = (t) => (t - de) / (ate - de) * L;
        tempoEm = (px) => de + Math.min(1, Math.max(0, px / L)) * (ate - de);
        const y = (v) => base - v / teto * (base - TOPO), n = (v) => Math.round(v * 10) / 10;
        const caixa = svg('svg', { width: L, height: A, viewBox: '0 0 ' + L + ' ' + A, role: 'img', 'aria-label': rotulo() });
        marcas.forEach((v) => {
            caixa.appendChild(svg('line', { class: 'tv-tr-grade', x1: 0, x2: L, y1: n(y(v)), y2: n(y(v)) }));
            if (v) caixa.appendChild(svg('text', { class: 'tv-tr-marca', x: 2, y: n(y(v)) + 11 }, emBits(v)));
        });
        horarios(de, ate, Math.floor(L / 64)).forEach(([t, texto]) => {
            const px = x(t);
            if (px > 16 && px < L - 16) caixa.appendChild(svg('text', { class: 'tv-tr-marca', x: n(px), y: A - 3, 'text-anchor': 'middle' }, texto));
        });
        [[1, 'entrada'], [2, 'saida']].forEach(([coluna, papel]) => trechos(pontos, coluna, lacuna).forEach((t) => {
            const linha = t.map(([c, v], i) => (i ? 'L' : 'M') + n(x(c)) + ' ' + n(y(v))).join('');
            // Uma leitura sozinha não faz linha: vira um ponto.
            if (t.length === 1) return caixa.appendChild(svg('circle', { class: 'tv-tr-ponto tv-tr-' + papel, cx: n(x(t[0][0])), cy: n(y(t[0][1])), r: 2 }));
            if (coluna === 1) caixa.appendChild(svg('path', { class: 'tv-tr-area', d: linha + 'L' + n(x(t[t.length - 1][0])) + ' ' + base + 'L' + n(x(t[0][0])) + ' ' + base + 'Z' }));
            return caixa.appendChild(svg('path', { class: 'tv-tr-linha tv-tr-' + papel, d: linha }));
        }));
        if (dados.erros) {
            const chao = A - PE, maior = Math.max(1, ...pontos.map((p) => (p[5] || 0) + (p[6] || 0))), largura = Math.min(24, Math.max(2, passo / (ate - de) * L - 2));
            caixa.appendChild(svg('line', { class: 'tv-tr-grade', x1: 0, x2: L, y1: chao, y2: chao }));
            pontos.forEach((p) => {
                const e = (p[5] || 0) + (p[6] || 0), a = 3 + e / maior * (FAIXA_ERRO - 3);
                if (e > 0) caixa.appendChild(svg('rect', { class: 'tv-tr-barra', x: n(x(p[0]) - largura / 2), y: n(chao - a), width: n(largura), height: n(a), rx: 1 }));
            });
        }
        if (marcando) caixa.appendChild(svg('rect', { class: 'tv-tr-escolha', x: n(Math.min(...marcando)), y: 0, width: n(Math.abs(marcando[1] - marcando[0])), height: A - PE }));
        if (apontado !== null && !marcando) {
            const p = pontos[apontado], px = n(x(p[0]));
            caixa.appendChild(svg('line', { class: 'tv-tr-prumo', x1: px, x2: px, y1: 0, y2: A - PE }));
            [[1, 'entrada'], [2, 'saida']].forEach(([c, papel]) => { if (p[c] !== null) caixa.appendChild(svg('circle', { class: 'tv-tr-ponto tv-tr-' + papel, cx: px, cy: n(y(p[c])), r: 4 })); });
        }
        quadro.textContent = '';
        quadro.appendChild(caixa);
    }
    /** O que o gráfico mostra, por extenso: os números estão na tabela. */
    const rotulo = () => 'Tráfego de ' + ponta().nome + ', porta ' + ponta().porta + ', de ' + hora(dados.de, true) + ' a ' + hora(dados.ate, true);

    // ── Ponteiro e teclado: ler um ponto, e arrastar para aproximar ─────────
    quadro.tabIndex = 0;
    quadro.setAttribute('aria-label', 'Gráfico do tráfego. Setas leem ponto a ponto; mais e menos aproximam e afastam.');
    quadro.setAttribute('role', 'slider');
    /** O que o leitor de tela diz do ponto lido. O slider é o papel que tem um valor por extenso e anda com as setas. */
    function dizerPonto() {
        const n = dados.pontos.length, i = apontado === null ? n - 1 : apontado, p = dados.pontos[i];
        [['aria-valuemin', n ? 1 : 0], ['aria-valuemax', n], ['aria-valuenow', i + 1], ['aria-valuetext', p ? hora(p[0], dados.ate - dados.de > DIA) + ': entrada ' + emBits(p[1]) + ', saída ' + emBits(p[2])
            + (dados.erros ? ', ' + Math.round((p[5] || 0) + (p[6] || 0)) + ' erros' : '') : 'nenhuma leitura neste período']].forEach(([k, v]) => quadro.setAttribute(k, String(v)));
    }
    const onde = (ev) => ev.clientX - quadro.getBoundingClientRect().left;
    const maisPerto = (t) => (dados.pontos.length ? dados.pontos.reduce((m, p, i) => (Math.abs(p[0] - t) < Math.abs(dados.pontos[m][0] - t) ? i : m), 0) : null);
    const apontar = (t) => { apontado = maisPerto(t); pintar(); };
    quadro.addEventListener('pointerdown', (ev) => {
        if (!dados || ev.button) return;
        marcando = [onde(ev), onde(ev)];
        if (quadro.setPointerCapture) quadro.setPointerCapture(ev.pointerId);
    });
    quadro.addEventListener('pointermove', (ev) => {
        if (!dados || !tempoEm) return;
        if (marcando && ev.buttons === 0) marcando = null;   // o botão foi solto enquanto o dossiê se redesenhava
        if (marcando) marcando[1] = Math.min(largo, Math.max(0, onde(ev)));
        apontar(tempoEm(onde(ev)));
    });
    quadro.addEventListener('pointerup', () => {
        const de = marcando;
        marcando = null;
        if (!de || !dados) return;
        if (Math.abs(de[1] - de[0]) < 8) return pintar();   // um clique, e não um trecho
        irPara(vista, tempoEm(Math.min(...de)), tempoEm(Math.max(...de)), agora());
        ler();
    });
    ['pointercancel', 'pointerleave'].forEach((nome) => quadro.addEventListener(nome, () => {
        if (marcando && nome === 'pointerleave') return;   // com o botão apertado, o ponteiro é dele
        apontado = marcando = null;
        if (dados) pintar();
    }));
    quadro.addEventListener('keydown', (ev) => {
        const passo = { ArrowLeft: -1, ArrowRight: 1 }[ev.key], zoom = { '+': 0.5, '=': 0.5, '-': 2 }[ev.key];
        if (!dados || !dados.pontos.length || !(passo || zoom)) return;
        ev.preventDefault();
        if (zoom) {
            aproximar(vista, zoom, agora());
            ler();
            return;
        }
        apontado = Math.min(dados.pontos.length - 1, Math.max(0, (apontado === null ? dados.pontos.length : apontado) + passo));
        pintar();
    });
    quadro.addEventListener('blur', () => { apontado = null; if (dados) pintar(); });
    window.addEventListener('resize', () => { if (!janela.hidden) mover(janela.offsetLeft, janela.offsetTop); });
    if (window.ResizeObserver) new window.ResizeObserver(() => { if (dados && quadro.clientWidth) tracar(); }).observe(quadro);

    // ── A janela solta ──────────────────────────────────────────────────────
    const janela = criar('div', 'tv-janela'), titulo = criar('div', 'tv-janela-titulo'), nomeDaJanela = criar('strong');
    janela.hidden = true;
    janela.setAttribute('role', 'dialog');
    janela.setAttribute('aria-label', 'Tráfego, em janela solta');
    titulo.tabIndex = 0;
    titulo.setAttribute('role', 'group');
    titulo.setAttribute('aria-label', 'Mover a janela com as setas');
    juntar(titulo, nomeDaJanela, comDica(botao('tv-fechar', '×', () => devolver()), 'Devolver ao dossiê'));
    corpo.appendChild(juntar(janela, titulo));

    const guardarCaixa = () => { if (vista && vista.fora && !janela.hidden) vista.fora = { x: janela.offsetLeft, y: janela.offsetTop, l: janela.offsetWidth, a: janela.offsetHeight }; };
    /** Põe a janela em (x, y) sem deixar o título sair do mapa: fora dele não haveria como trazê-la de volta. */
    function mover(nx, ny) {
        janela.style.left = Math.round(Math.min(corpo.clientWidth - 80, Math.max(80 - janela.offsetWidth, nx))) + 'px';
        janela.style.top = Math.round(Math.min(corpo.clientHeight - 40, Math.max(0, ny))) + 'px';
    }
    function soltar() {
        const l = Math.min(760, corpo.clientWidth - 40), a = Math.min(480, corpo.clientHeight - 40);
        vista.fora = { x: Math.max(20, (corpo.clientWidth - l) / 2), y: Math.max(20, (corpo.clientHeight - a) / 2), l, a };
        arrumar();
        titulo.focus();
    }
    function devolver() {
        vista.fora = null;
        arrumar();
        solta.focus();
    }
    /** O painel no lugar dele, no dossiê ou na janela, como esta ligação pede. */
    function arrumar() {
        janela.hidden = !vista.fora;
        lugar.textContent = '';
        lugar.appendChild(vista.fora ? recado : painel);
        if (vista.fora) {
            janela.appendChild(painel);
            janela.style.width = vista.fora.l + 'px';
            janela.style.height = vista.fora.a + 'px';
            mover(vista.fora.x, vista.fora.y);
            nomeDaJanela.textContent = pontas.map((p) => p.nome + ' · ' + abreviar(p.porta)).join('  ↔  ');
        }
        pintar();
    }
    let pegou = null;
    titulo.addEventListener('pointerdown', (ev) => {
        if (ev.button || (ev.target.closest && ev.target.closest('button'))) return;
        pegou = { dx: ev.clientX - janela.offsetLeft, dy: ev.clientY - janela.offsetTop };
        if (titulo.setPointerCapture) titulo.setPointerCapture(ev.pointerId);
    });
    titulo.addEventListener('pointermove', (ev) => { if (pegou) mover(ev.clientX - pegou.dx, ev.clientY - pegou.dy); });
    ['pointerup', 'pointercancel'].forEach((nome) => titulo.addEventListener(nome, () => { pegou = null; guardarCaixa(); }));
    titulo.addEventListener('keydown', (ev) => {
        const v = { ArrowLeft: [-24, 0], ArrowRight: [24, 0], ArrowUp: [0, -24], ArrowDown: [0, 24] }[ev.key];
        if (!v || ev.target !== titulo) return;
        ev.preventDefault();
        mover(janela.offsetLeft + v[0], janela.offsetTop + v[1]);
        guardarCaixa();
    });

    // ── Associar itens (RF-07), para quem corrige ───────────────────────────
    let dialogo = null;
    function abrirItens() {
        const { host, porta, nome } = ponta(), achados = new Map();
        if (dialogo) dialogo.remove();
        dialogo = criar('dialog', 'tv-dialogo tv-itens');
        dialogo.setAttribute('aria-label', 'Itens de tráfego da porta');
        const form = criar('form'), lista = criar('datalist'), saida = criar('p', 'tv-saida'), campos = {};
        lista.id = 'tv-itens-achados';
        saida.setAttribute('role', 'status');
        const este = dialogo;
        let ultima = 0;
        const procurar = (texto, minha = ++ultima) => pedir(url, { host, porta, procurar: texto }).then((r) => {
            if (minha !== ultima) return;
            saida.textContent = '';
            (r.achados || []).forEach((i) => achados.set(i.nome + ' [' + i.chave + ']', i.chave));
            lista.textContent = '';
            (r.achados || []).forEach((i) => { const o = criar('option'); o.value = i.nome + ' [' + i.chave + ']'; if (i.unidade) o.label = i.unidade; lista.appendChild(o); });
            if (r.erro) saida.textContent = r.detalhe || 'A procura falhou agora.';
        });
        let espera = null;
        PAPEIS.forEach(([papel, texto]) => {
            const campo = criar('input'), hoje = dados && dados.itens[papel];
            campo.type = 'text';
            campo.setAttribute('list', lista.id);
            campo.autocomplete = 'off';
            campo.placeholder = hoje ? hoje.nome : 'Procure pelo nome ou pela chave';
            campo.addEventListener('input', () => {
                clearTimeout(espera);
                if (!achados.has(campo.value)) espera = setTimeout(() => procurar(campo.value), 300);
            });
            campos[papel] = campo;
            form.appendChild(juntar(criar('label', 'tv-campo'), criar('span', '', texto + (hoje && hoje.associado ? ' · associado por uma pessoa' : '')), campo));
        });
        const salvar = botao('tv-botao', 'Salvar', () => {}), acoes = juntar(criar('div', 'tv-acoes'), salvar, botao('tv-botao', 'Cancelar', () => este.close()));
        let salvando = false;   // o pedido já saiu e vale para todos: não há mais o que cancelar
        const travar = (sim) => { salvando = sim; [...acoes.children].forEach((b) => { b.disabled = sim; }); };
        este.addEventListener('cancel', (ev) => { if (salvando) ev.preventDefault(); });
        salvar.type = 'submit';
        form.addEventListener('submit', (ev) => {
            ev.preventDefault();
            const pedido = {};
            for (const [papel] of PAPEIS) {
                const texto = campos[papel].value.trim();
                if (texto && !achados.has(texto)) {
                    saida.textContent = 'Escolha o item na lista que aparece ao digitar.';
                    return campos[papel].focus();
                }
                if (texto) pedido[papel] = achados.get(texto);
            }
            if (!Object.keys(pedido).length) {
                saida.textContent = 'Escolha ao menos um item.';
                return undefined;
            }
            travar(true);
            saida.textContent = 'Salvando…';
            return associar(Object.assign({ host, porta }, pedido)).then((r) => {
                travar(false);
                saida.textContent = r.erro || (r.rascunho ? 'Foi para o rascunho, junto do que já estava nele. Confirme na Conversa.' : '');
                if (r.feito) {
                    este.close();
                    if (!ligacao) return;
                    vazias.delete(vista.lado || 0);
                    ler();
                }
            });
        });
        [criar('h2', '', 'Itens de tráfego'), criar('p', 'tv-nota', nome + ', porta ' + porta + '. O campo vazio fica como está. Vale para todos, e se desfaz em Conversa, Correções. '
            + 'Se a chave do item tem o nome da porta, as outras portas passam a usar a mesma regra.')].forEach((e, i) => form.insertBefore(e, form.children[i] || null));
        juntar(form, lista, saida, acoes);
        raiz.appendChild(juntar(dialogo, form));
        dialogo.showModal();
        procurar('');
    }

    return {
        /** O elemento do tráfego desta ligação. `pontas`: { host, porta, nome } das que têm porta e são host. */
        mostrar(id, novas) {
            if (id !== ligacao || JSON.stringify(novas) !== JSON.stringify(pontas)) {
                guardarCaixa();
                ligacao = id;
                pontas = novas;
                vista = vistas.get(id) || vistas.set(id, vistaNova()).get(id);
                dados = null;
                falha = '';
                vazias = new Set();
                lados.textContent = '';
                pontas.forEach((p, i) => lados.appendChild(juntar(comDica(botao('', '', mudar(() => { vista.lado = i; })), p.nome + ', porta ' + p.porta),
                    criar('span', '', p.nome), criar('span', 'tv-tr-porta', abreviar(p.porta)))));
                apontado = null;
                arrumar();
                ler();
            } else pintar();   // a pessoa pode ter passado a corrigir, ou deixado de
            return lugar;
        },
        /** O dossiê passou para algo sem tráfego: a janela desta ligação sai da tela, e volta com ela. */
        ocultar() {
            guardarCaixa();
            clearTimeout(relogio);
            vez++;
            ligacao = '';
            janela.hidden = true;
        },
        recarregar() { if (ligacao) ler(); },
        esquecer() {
            this.ocultar();
            vistas.clear();
            if (dialogo) dialogo.remove();
            dialogo = null;
        },
    };
}
