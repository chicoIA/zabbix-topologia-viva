// SPDX-License-Identifier: AGPL-3.0-or-later
// De que tipo é cada ligação (013, D-18): a cor, o traço e o nome dela, e os filtros em que entra. Uma regra só, para o traço, o
// filtro, a legenda, o dossiê, a conversa e a mesa. Os sinais de estado (queda, sombra, sem visão…) vêm por cima do tipo, e não
// estão aqui. As regras são a RD-34 e a RD-35; as chaves, as de topologia.schema.json; os nomes, os de agente/tipos.py.

/** RD-34: o tipo do equipamento → o nome dele. */
export const PAPEIS = new Map([
    ['roteador', 'Roteador'], ['switch', 'Switch'], ['radio', 'Rádio'], ['olt', 'OLT'], ['firewall', 'Firewall'],
    ['servidor', 'Servidor'], ['proxy', 'Proxy'], ['nuvem', 'Nuvem'], ['outro', 'Outro'],
]);
export const FABRICANTES = new Map([['huawei', 'Huawei'], ['mikrotik', 'MikroTik'], ['datacom', 'Datacom'], ['ubiquiti', 'Ubiquiti']]);

/** RD-35: a tecnologia da ligação → o nome dela. */
export const TECNOLOGIAS = new Map([
    ['cabo', 'Cabo'], ['dwdm', 'DWDM'], ['lan_to_lan', 'LAN-to-LAN'], ['l2vpn', 'L2VPN'],
    ['wireguard', 'WireGuard'], ['eoip', 'EoIP'], ['gre', 'GRE'], ['ipip', 'IPIP'], ['l2tp', 'L2TP'], ['pptp', 'PPTP'],
    ['sstp', 'SSTP'], ['openvpn', 'OpenVPN'], ['ipsec', 'IPsec'], ['tunel', 'Túnel'],
    ['nao_identificada', 'Vizinhança não identificada'],
]);

/**
 * Os tipos de ligação, na ordem da legenda. `claro` e `escuro` são a cor em cada tema, com contraste de 3:1 contra o fundo do mapa.
 * `traco` é o desenho da linha, em pixels de risco e de vão na largura `LARGURA.tipo`, para distinguir sem a cor; vazio é a linha
 * contínua. `ponta` redonda faz do risco curto um ponto. Os valores são os do desenho aprovado (T020).
 */
export const TIPOS = new Map([
    ['fisica', { nome: 'Física', claro: '#2a8439', escuro: '#5cc46d', traco: [] }],
    ['vpn', { nome: 'VPN', claro: '#b0268f', escuro: '#e879c9', traco: [11, 4, 2, 4] }],
    ['l2vpn', { nome: 'L2VPN', claro: '#6b3fa0', escuro: '#b492e6', traco: [11, 4, 2, 4, 2, 4] }],
    ['lan_to_lan', { nome: 'LAN-to-LAN', claro: '#8a5a00', escuro: '#d9a441', traco: [20, 5] }],
    ['nao_identificada', { nome: 'Vizinhança não identificada', claro: '#5b6670', escuro: '#a9b4be', traco: [5, 9] }],
    ['virtual', { nome: 'Outra virtual', claro: '#24406e', escuro: '#c3d3ea', traco: [5, 3] }],
    ['tcp', { nome: 'TCP', claro: '#0b7a86', escuro: '#4cc3cf', traco: [10, 5] }],
    ['udp', { nome: 'UDP', claro: '#2c3fd0', escuro: '#8f9cff', traco: [0.1, 4.6], ponta: 'round' }],
]);
/** A ligação que não é do filtro escolhido: contínua e fina (D-19). */
export const RESTO = { claro: '#848e98', escuro: '#7a848e' };
/** Quem o Zabbix não vê, ou de quem não há dado, em qualquer tipo: traço ralo. */
export const SEM_VISAO = [2.5, 7];

/** A largura de cada linha, em pixels. A presumida tem `PRESUMIDA` da largura do tipo dela: só mais clara, quase não se notava. */
export const LARGURA = { fisica: 1.7, tipo: 2.2, escolhida: 4.4, clicada: 3.4, resto: 1, queda: 3.4, quedaEscolhida: 4.8, quedaGerencia: 1.5, sombra: 2.4 };
export const PRESUMIDA = 0.6;
/** O traço na largura dada: na linha fina e na grossa, o desenho é o mesmo. */
export const naLargura = (traco, largura) => traco.map((x) => x * Math.max(1, largura / LARGURA.tipo));

// A que caiu e a que está na sombra vão inteiras, também presumidas: o estado manda.
const fina = ({ estado, presumida }) => (presumida && estado !== 'queda' && estado !== 'sombra' ? PRESUMIDA : 1);
/**
 * A largura da linha, no mapa e fora dele: a do estado ou a do tipo. `w` é a de quem o filtro escolheu ou a de quem é do equipamento
 * clicado. O traço cresce com ela (`naLargura`).
 */
export function larguraDa({ tipo, camada, estado, presumida }, w = tipo === 'fisica' ? LARGURA.fisica : LARGURA.tipo) {
    const escolhida = w === LARGURA.escolhida;
    if (estado === 'queda') return escolhida ? LARGURA.quedaEscolhida : (camada === 'internet' ? LARGURA.quedaGerencia : LARGURA.queda);   // na gerência, quem caiu o equipamento já mostra
    if (estado === 'sombra') return escolhida ? w : LARGURA.sombra;
    return w * fina({ estado, presumida });
}
/** A DWDM são dois riscos, menos quando não se sabe dela: aí o traço ralo, que é o sinal, não caberia neles. */
export const ehDupla = ({ tecnologia, estado }) => tecnologia === 'dwdm' && estado !== 'cego' && estado !== 'desconhecido';
/**
 * A DWDM em pixels: a largura de cada risco e a do vão entre eles. Presumida, o par se estreita, e mais no vão do que nos riscos: na
 * medida dos outros tipos eles teriam menos de meio pixel, e não se veriam.
 */
export function duplaDa(l, escolhida = false) {
    const [risco, vao] = escolhida || l.estado === 'queda' ? [1, 2.2] : [0.8, 1.8], presumida = fina(l) < 1;
    return { risco: risco * (presumida ? 0.75 : 1), vao: vao * (presumida ? 0.55 : 1) };
}

/** A opacidade da faixa azul do rascunho e de quem edita, em cada tema. */
export const FAIXA = { claro: 0.34, escuro: 0.45 };
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const mistura = (x, y, k) => x.map((v, i) => v * (1 - k) + y[i] * k);
const luz = (cor) => cor.map((v) => (v <= 10.31 ? v / 3294.6 : ((v / 255 + 0.055) / 1.055) ** 2.4)).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
/**
 * A cor da linha em cima de uma faixa `destaque`: a dela ou, se não chega a 3:1 contra a faixa, só o bastante mais clara no tema escuro,
 * ou mais escura no claro. `porBaixo`: a faixa é que está em cima, transparente (DWDM).
 */
export function naFaixa(cor, { tema, fundo, destaque }, opacidade, porBaixo = false) {
    const azul = rgb(destaque), faixa = luz(mistura(rgb(fundo), azul, opacidade)), ponta = tema === 'escuro' ? [255, 255, 255] : [0, 0, 0];
    let feita = rgb(cor);
    for (let k = 0.05; k <= 1; k += 0.05) {
        const vista = luz(porBaixo ? mistura(feita, azul, opacidade) : feita);
        if ((Math.max(vista, faixa) + 0.05) / (Math.min(vista, faixa) + 0.05) >= 3.05) break;   // a sobra é do arredondamento
        feita = mistura(rgb(cor), ponta, k).map(Math.round);
    }
    return '#' + feita.map((v) => v.toString(16).padStart(2, '0')).join('');
}

/** O que vai no filtro e em `?camada=` da URL → o nome. `todas`, `fisica`, `virtual`, `udp` e `tcp` são de antes da 013 e seguem valendo (RF-05). */
export const FILTROS = new Map([
    ['todas', 'Todas'], ['fisica', 'Físicas'], ['vpn', 'VPN'], ['l2vpn', 'L2VPN'], ['virtual', 'Virtuais'],
    ['nao_identificada', 'Não identificadas'], ['udp', 'UDP'], ['tcp', 'TCP'],
]);

const DE_CABO = ['cabo', 'dwdm'], PROPRIAS = ['l2vpn', 'lan_to_lan', 'nao_identificada'];
// Túnel que só anda sobre um protocolo. O OpenVPN e o IPsec andam sobre mais de um: aí só o `transporte` diz.
const SOBRE = new Map([['wireguard', 'udp'], ['l2tp', 'udp'], ['sstp', 'tcp']]);
// Provas que são da rede lógica (RD-14): a ligação física que as tem carrega uma sessão, e é também virtual.
const LOGICAS = ['roteamento', 'rede'];

/** O tipo da ligação: uma chave de `TIPOS`. A tecnologia, quando se sabe, vale mais que a camada: o cabo que uma pessoa disse é físico. */
export function tipoDa({ tecnologia, camada, transporte = [] }) {
    if (DE_CABO.includes(tecnologia)) return 'fisica';
    if (PROPRIAS.includes(tecnologia)) return tecnologia;
    if (TECNOLOGIAS.has(tecnologia)) return 'vpn';
    if (camada === 'fisica') return 'fisica';
    return ['vpn', 'udp', 'tcp'].find((t) => transporte.includes(t)) || 'virtual';
}

/**
 * Todos os filtros em que a ligação entra, em chaves de `FILTROS`. A física que carrega sessão está em Físicas e em Virtuais; a VPN
 * sobre UDP, em VPN e em UDP. A L2VPN só está no filtro dela, e em Todas enquanto estiver em queda (RF-06). A outra exceção da
 * RF-06, a L2VPN que é a única ligação de um equipamento, só se vê com o mapa inteiro, e é de quem filtra.
 */
export function filtrosDa(l) {
    const tipo = tipoDa(l), sobre = (l.transporte || []).concat(SOBRE.get(l.tecnologia) || []);
    if (tipo === 'l2vpn') return l.estado === 'queda' ? ['todas', 'l2vpn'] : ['l2vpn'];
    const logica = l.camada === 'virtual' || (l.provas || []).some((p) => LOGICAS.includes(p.fonte));
    return ['todas', FILTROS.has(tipo) && tipo, logica && 'virtual', sobre.includes('udp') && 'udp', sobre.includes('tcp') && 'tcp']
        .filter((f, i, todos) => f && todos.indexOf(f) === i);
}

/**
 * Um pedaço da linha como ela sai no mapa, para a legenda, o filtro e o dossiê: endereço de imagem. `mais` troca o que for diferente do
 * tipo: `cor`, `traco`, já na largura dele, `ponta`, `largura`, `dupla` (a DWDM, como `duplaDa` a mede), `faixa` (a cor da do
 * rascunho), `losango` (a cor do sinal do conflito) e `l`, o comprimento.
 */
export function amostra(tipo, tema, mais = {}) {
    const t = TIPOS.get(tipo), { cor = t[tema], largura = 2.4, traco = naLargura(t.traco, largura), ponta = t.ponta || 'butt', dupla, faixa, losango, l = 46 } = mais;
    // Neste tamanho os dois riscos da DWDM saem maiores do que no mapa, para se separarem.
    const [grosso, lado] = dupla ? [2 * dupla.risco, dupla.risco + 2 * dupla.vao / 3] : [];
    const linha = (y, w, c, resto = '') => `<path d='M2 ${y}H${l - 2}' stroke='${c}' stroke-width='${w}' ${resto}/>`;
    const risco = traco.length ? `stroke-linecap='${ponta}' stroke-dasharray='${traco.map((x) => +x.toFixed(2)).join(' ')}'` : '';
    return 'data:image/svg+xml;utf8,' + encodeURIComponent(`<svg xmlns='http://www.w3.org/2000/svg' width='${l}' height='12' viewBox='0 0 ${l} 12'>`
        + (faixa ? linha(6, 11, faixa, `stroke-opacity='${FAIXA[tema]}'`) : '') + (dupla ? linha(6 - lado, grosso, cor) + linha(6 + lado, grosso, cor) : linha(6, largura, cor, risco))
        + (losango ? `<path d='M${l / 2 - 6} 6L${l / 2} 0.5L${l / 2 + 6} 6L${l / 2} 11.5Z' fill='${losango}'/>` : '') + '</svg>');
}

/** O traço de quem está neste estado, e a ponta dele: o do tipo, ou o ralo de quem não se vê. */
export const riscoDo = (tipo, estado) => (['cego', 'desconhecido'].includes(estado) ? { traco: SEM_VISAO, ponta: 'butt' } : { traco: TIPOS.get(tipo).traco, ponta: TIPOS.get(tipo).ponta || 'butt' });
/**
 * O que desenha uma ligação, com o estado dela por cima do tipo, como no mapa: { cor, traco, ponta, largura, dupla }, com `dupla` os
 * dois riscos da DWDM, ou null. `cores`: as da página, com o `tema`. Só a gerência em colunas é outra no mapa: mais fina (estilo.js).
 */
export function tracoDa(l, cores) {
    const tipo = tipoDa(l), d = { tipo, camada: l.camada, estado: l.estado, presumida: l.veredito === 'presumida' }, largura = larguraDa(d), { traco, ponta } = riscoDo(tipo, l.estado);
    return { cor: { queda: cores.vermelho, sombra: cores.sombra }[l.estado] || TIPOS.get(tipo)[cores.tema], traco: naLargura(traco, largura), ponta, largura, dupla: ehDupla(l) ? duplaDa(d) : null };
}
/** A `amostra` de uma ligação, com `l` de comprimento. */
export const amostraDa = (ligacao, cores, l = 46) => amostra(tipoDa(ligacao), cores.tema, { ...tracoDa(ligacao, cores), l });

/** De onde o agente tirou a tecnologia (RD-35): uma pessoa, a descrição da porta ou a interface. Vazio, se não há o que dizer. */
export function origemDa({ tecnologia, definido }) {
    if (!tecnologia) return '';
    if (definido) return 'definida por uma pessoa';
    if (tecnologia === 'nao_identificada') return '';
    return tecnologia === 'dwdm' ? 'pela descrição da porta' : 'pela interface';
}

// O texto da prova de uma sessão OSPF, que faz parte do contrato (http-agente.md): leva o IP e a interface deste lado, quando conhecidos.
const SESSAO = /^sessão OSPF (?:de (\S+) )?(?:em (.+) )?com (\S+) (?:UP|de pé|fora do ar|sem leitura)$/;
/** RF-15: "Vizinhança não identificada: liga em … e em …", com o IP e a interface que se sabe de cada ponta. `nome(id)` dá o do equipamento. */
export function ondeLiga(l, nome) {
    const sabe = { [l.a]: {}, [l.b]: {} };
    (l.provas || []).forEach((p) => {
        const [, daqui, por, dela] = (p.fonte === 'roteamento' && sabe[p.de] && SESSAO.exec(p.texto)) || [];
        if (!dela) return;
        const outra = sabe[p.de === l.a ? l.b : l.a];
        Object.assign(sabe[p.de], daqui && { ip: daqui }, por && { por });
        if (!outra.ip) outra.ip = dela;
    });
    const ponta = (id) => `${nome(id)} (${[sabe[id].ip || 'IP não conhecido', sabe[id].por ? 'interface ' + sabe[id].por : 'interface não conhecida'].join(', ')})`;
    return `${TECNOLOGIAS.get('nao_identificada')}: liga em ${ponta(l.a)} e em ${ponta(l.b)}.`;
}

/** Como a ligação se chama na tela: a tecnologia, se há uma; senão, o tipo. */
export const nomeDa = (l) => TECNOLOGIAS.get(l.tecnologia) || TIPOS.get(tipoDa(l)).nome;

// Valores do contrato que não servem de texto de tela: sem acento, ou sigla em minúsculas. O que não está aqui já se lê como vem.
const TEXTO = new Map([
    ['provavel', 'provável'], ['gerencia', 'gerência'], ['descricao', 'descrição'], ['radio', 'rádio'], ['par_ptp', 'par PTP'], ['rede', 'mesma rede'],
    ['lldp', 'LLDP'], ['cdp', 'CDP'], ['ssh', 'SSH'], ['ia', 'IA'], ['tcp', 'TCP'], ['udp', 'UDP'], ['vpn', 'VPN'],
]);
/** A fonte da prova, o veredito ou o transporte, como se lê na tela. */
export const dizer = (valor) => TEXTO.get(valor) || valor;

/** Como a ligação está, em palavras. */
export const ESTADO_DA_LIGACAO = { vivo: 'UP', queda: '✂ caiu', sombra: 'na sombra de uma queda', cego: 'sem visão', desconhecido: '? sem dado' };

/**
 * O texto do meio da linha: os sinais e o que ela é. No mapa, o cabo comum e a virtual de que não se sabe mais nada não dizem o nome:
 * seria o mesmo texto no mapa inteiro. Fora dele, com `sempre`, dizem.
 */
export function rotuloDa(l, sempre = false) {
    const comum = l.tecnologia !== 'dwdm' && ['fisica', 'virtual'].includes(tipoDa(l));
    return [
        l.estado === 'queda' && '✂ caiu', l.conflito && '≠', (sempre || !comum) && nomeDa(l), l.transporte.includes('radio') && '))) (((',
        l.estado === 'cego' && 'sem visão', l.estado === 'desconhecido' && '?',
    ].filter(Boolean).join(' · ');
}

/** "Física · rádio", "WireGuard · UDP", "TCP · gerência": o que a ligação é, e sobre o que anda. */
export function porExtenso(l) {
    const nomes = [nomeDa(l), TIPOS.get(tipoDa(l)).nome];
    return [nomes[0], ...l.transporte.map(dizer).filter((x) => !nomes.includes(x)), l.camada === 'internet' && 'gerência'].filter(Boolean).join(' · ');
}

/** "Switch Huawei", "Switch", "Huawei", ou vazio: o que se sabe do equipamento (RD-34). */
export const equipamentoDe = (no) => [PAPEIS.get(no.papel), FABRICANTES.get(no.fabricante)].filter(Boolean).join(' ');
