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
 * `traco` é o desenho da linha, em pixels de risco e de vão, para distinguir sem a cor; vazio é a linha contínua.
 */
export const TIPOS = new Map([
    ['fisica', { nome: 'Física', claro: '#2f8f3e', escuro: '#5cc46d', traco: [] }],
    ['vpn', { nome: 'VPN', claro: '#b0268f', escuro: '#e879c9', traco: [10, 4, 2, 4] }],
    ['l2vpn', { nome: 'L2VPN', claro: '#6b3fa0', escuro: '#b492e6', traco: [10, 4, 2, 4, 2, 4] }],
    ['lan_to_lan', { nome: 'LAN-to-LAN', claro: '#8a5a00', escuro: '#d9a441', traco: [16, 5] }],
    ['nao_identificada', { nome: 'Vizinhança não identificada', claro: '#5b6670', escuro: '#a9b4be', traco: [3, 9] }],
    ['virtual', { nome: 'Outras virtuais', claro: '#4a6f8a', escuro: '#86b0cf', traco: [4, 4] }],
    ['tcp', { nome: 'TCP', claro: '#0b7a86', escuro: '#4cc3cf', traco: [8, 4] }],
    ['udp', { nome: 'UDP', claro: '#2c3fd0', escuro: '#8f9cff', traco: [2, 3] }],
]);
/** A ligação que não é do filtro escolhido: contínua e fina (D-19). */
export const RESTO = { claro: '#848e98', escuro: '#7a848e' };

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

/** Como a ligação se chama na tela: a tecnologia, se há uma; senão, o tipo. */
export const nomeDa = (l) => TECNOLOGIAS.get(l.tecnologia) || TIPOS.get(tipoDa(l)).nome;

/** "Switch Huawei", "Switch", "Huawei", ou vazio: o que se sabe do equipamento (RD-34). */
export const equipamentoDe = (no) => [PAPEIS.get(no.papel), FABRICANTES.get(no.fabricante)].filter(Boolean).join(' ');
