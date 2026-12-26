// SPDX-License-Identifier: AGPL-3.0-or-later
// O painel do equipamento (013, D-21): tudo o que se sabe de um host, com o que a resposta do mapa já traz. É uma função só,
// `pintarEquipamento(no, onde)`, que serve ao lugar do dossiê (principal.js) e ao Assunto da conversa (conversa.js). O fechar é de
// quem chama. Todo texto entra por textContent (RD-27).
import { SEVERIDADE } from './grafo.js';
import { desenhoDe, icone } from './icones.js';
import { causas, visualDe } from './incidentes.js';
import { abreviar, curtos } from './portas.js';
import { amostraDa, equipamentoDe, ESTADO_DA_LIGACAO, nomeDa, TIPOS, tipoDa } from './tipos.js';

export const quando = (s) => new Date(s * 1000).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

const ESTADO = { vivo: 'Respondendo', problema: '! Com problema', epicentro: '✕ Parou', sombra: '✕ Parou, na sombra de outra queda', cego: '⊘ Sem visão', desconhecido: '? Sem dado' };
export const DA_PORTA = { up: 'ativa', down: '✕ caída', desconhecido: '? sem dado' };
const DA_SESSAO = { vivo: 'de pé', queda: '✕ fora do ar', desconhecido: '? sem leitura' };
const DE_QUEM_MEDE = { vivo: 'no ar', queda: 'fora do ar' };
const LENDO = 'Pode haver ligações fora deste mapa. Lendo…', FALHOU = 'As ligações fora deste mapa não vieram. A página tenta de novo na próxima leitura.';
const NA_CELULA = 8;   // quantas VLANs cabem na linha da porta; todas estão em "VLANs"
const SEM_PORTA = 'sem porta';   // RD-12
const TRACOS = [...TIPOS.keys()];
const porNome = (x, y) => x.localeCompare(y, 'pt-BR', { numeric: true });
const classe = (texto) => (/^[✕✂]/.test(texto) ? 'tv-caiu' : '');

/**
 * `cores`: as da página, com o `tema`. `topo()`: a última resposta do mapa, ou null. `inteiro(no)`: se ela traz todas as ligações do
 * host; se não traz, `buscar(no)` promete a vizinhança dele. `rede()` promete, e `nos()` dá, os nós da rede inteira já lidos.
 * O que os botões fazem: `ir(ligacao, no)`, `vizinhanca(no)`, que devolve o que fazer ou null, e `ajustar()`, idem.
 * Devolve a `pintarEquipamento`.
 */
export function montarEquipamento({ criar, botao, cores, topo, inteiro, buscar, rede, nos, ir, vizinhanca, ajustar }) {
    const pintados = new WeakMap();   // onde → { no, assinatura, vlans: se a lista por interface está aberta }
    let perto = {};   // a vizinhança do host, em mapa recortado: { no, t, de: a leitura do mapa a que ela responde, falhou }

    const juntar = (dono, filhos) => {
        filhos.filter(Boolean).forEach((f) => dono.appendChild(f));
        return dono;
    };
    const titulo = (texto, conta) => juntar(criar('h3', '', texto), [criar('span', 'tv-conta', String(conta))]);
    const celula = (tag, valor) => (typeof valor === 'string' ? criar(tag, classe(valor), valor) : juntar(criar(tag), valor));
    const tabela = (cabeca, linhas, nome) => juntar(criar('table', nome), [
        juntar(criar('thead'), [juntar(criar('tr'), cabeca.map((c) => {
            const th = criar('th', '', c);
            th.setAttribute('scope', 'col');
            return th;
        }))]),
        juntar(criar('tbody'), linhas.map((l) => juntar(criar('tr'), l.map((valor) => celula('td', valor))))),
    ]);

    /** De onde ler o host: o mapa aberto ou, se ele é recortado, a vizinhança, pedida uma vez a cada leitura. */
    function fonte(no, repintar) {
        const t = topo();
        if (!t || inteiro(no)) return { t, falta: '' };
        if (perto.no !== no) {
            perto = { no };
            rede().then(repintar);   // para os outros hosts com o mesmo IP
        }
        if (perto.de !== t) {
            perto.de = t;
            // Quem depende da rede inteira tem de seguir as leituras: os outros hosts com o mesmo IP, e o ícone de quem não está no mapa.
            if (perto.temOutros || !t.nos.some((x) => x.id === no)) rede().then(repintar);
            buscar(no).then((r) => {
                if (perto.no !== no || perto.de !== t) return;
                perto.falhou = !Array.isArray(r.nos) || !Array.isArray(r.ligacoes);
                if (!perto.falhou) perto.t = r;
                repintar();
            });
        }
        return { t: perto.t || t, falta: perto.falhou ? FALHOU : (perto.t ? '' : LENDO) };
    }

    /**
     * Pinta em `onde`, no lugar do que havia ali, o equipamento `no` (o id do nó, `host:101`). Devolve se ele está no mapa aberto.
     * Quem chama repete a cada leitura do mapa: só o que mudou refaz a tela, e quem está lendo não perde o lugar nem o foco.
     */
    return function pintarEquipamento(no, onde) {
        const antes = pintados.get(onde), eu = antes && antes.no === no ? antes : { no };
        pintados.set(onde, eu);
        const { t, falta } = fonte(no, () => { if (pintados.get(onde) === eu) pintarEquipamento(no, onde); });
        const noMapa = !!t && topo().nos.some((x) => x.id === no);
        if (!t && eu.assinatura) return false;   // o mapa está sendo trocado: fica o que se sabia
        const n = t && t.nos.find((x) => x.id === no);
        if (!n) {
            eu.assinatura = '';
            onde.textContent = '';
            onde.appendChild(criar('p', 'tv-nota', !t || falta === LENDO ? 'Lendo…' : 'Este equipamento não está no mapa aberto.'));
            return false;
        }

        const por = new Map(t.nos.map((x) => [x.id, x])), ligacoes = t.ligacoes.filter((l) => l.a === no || l.b === no);
        const base = noMapa ? topo() : t, visual = visualDe(n, causas(base));
        // O mesmo IP em outro host é, em regra, o mesmo equipamento visto de outra origem (RD-02).
        const visoes = !n.ip || /^(0\.0\.0\.0$|127\.)/.test(n.ip) ? [] : (nos() || t.nos).filter((x) => x.tipo === 'host' && x.ip === n.ip && x.id !== no);
        if (perto.no === no) perto.temOutros = visoes.length > 0;
        const verVizinhanca = vizinhanca(no), ajusta = ajustar(), desenhadas = new Set(t === topo() ? [] : topo().ligacoes.map((l) => l.id));
        const assinatura = JSON.stringify([n, ligacoes, ligacoes.map((l) => [l.a, l.b].map((id) => (por.get(id) || {}).nome)), visual, falta, visoes.map((x) => [x.nome, x.medido_por]),
            !!verVizinhanca, !!ajusta, [...desenhadas].filter((id) => ligacoes.some((l) => l.id === id))]);
        if (assinatura === eu.assinatura) return noMapa;
        eu.assinatura = assinatura;
        const focado = onde.contains(document.activeElement) ? document.activeElement.dataset.chave : '';
        const comChave = [], marcar = (chave, e) => {
            e.dataset.chave = chave;
            comChave.push(e);
            return e;
        };
        onde.textContent = '';

        // ── Quem é, e como está ─────────────────────────────────────────────
        const imagem = criar('img');
        imagem.src = icone(desenhoDe(n), visual, cores);
        imagem.alt = '';   // o texto ao lado diz o tipo e o estado
        const mais = visual === 'problema' && SEVERIDADE[n.severidade] ? ': ' + SEVERIDADE[n.severidade]
            : (visual === 'cego' && n.medido_por && n.medido_por.estado === 'queda' ? ': quem o mede está fora do ar' : '');
        const tipo = (equipamentoDe(n) || 'tipo não identificado') + (n.definido ? ' · tipo definido por uma pessoa' : '');
        juntar(onde, [juntar(criar('div', 'tv-eq-topo'), [imagem, juntar(criar('div'), [
            criar('h2', '', n.nome), criar('p', 'tv-nota', [n.ip, tipo].filter(Boolean).join(' · ')),
            criar('p', 'tv-eq-estado tv-eq-' + visual, ESTADO[visual] + mais + (n.desde ? ' · desde ' + quando(n.desde) : '')),
        ])])]);
        if (ajusta || verVizinhanca) {
            juntar(onde, [juntar(criar('div', 'tv-eq-acoes'), [
                ajusta && marcar('ajustar', botao('tv-botao', 'Ajustar tipo', ajusta)),
                verVizinhanca && marcar('vizinhanca', botao('tv-botao', 'Ver vizinhança', verVizinhanca)),
            ])]);
        }

        // ── Ligações: a que caiu primeiro; depois, na ordem da legenda ──────
        // O nome curto é o que está escrito no mapa; o inteiro fica na dica e no dossiê da ligação.
        const curto = (id) => {
            const nomes = ((por.get(id) || {}).portas || []).map((p) => p.nome), feitos = curtos(nomes);
            return (porta) => (porta ? feitos[nomes.indexOf(porta)] || abreviar(porta) : '?');
        };
        const daqui = curto(no), nomeDe = (id) => (por.get(id) || { nome: id }).nome;
        const linhas = ligacoes.map((l) => (l.a === no ? { l, outra: l.b, portas: [l.porta_a, l.porta_b] } : { l, outra: l.a, portas: [l.porta_b, l.porta_a] }))
            .sort((x, y) => (y.l.estado === 'queda') - (x.l.estado === 'queda') || TRACOS.indexOf(tipoDa(x.l)) - TRACOS.indexOf(tipoDa(y.l)) || porNome(nomeDe(x.outra), nomeDe(y.outra)));
        juntar(onde, [titulo('Ligações', linhas.length), falta && criar('p', 'tv-nota', falta), linhas.length
            ? juntar(criar('ul', 'tv-eq-ligacoes'), linhas.map(({ l, outra, portas }) => {
                const b = marcar(l.id, botao('', undefined, () => ir(l.id, no))), traco = criar('img');
                traco.src = amostraDa(l, cores);
                traco.alt = '';
                const resto = [portas.some(Boolean) && daqui(portas[0]) + ' ↔ ' + curto(outra)(portas[1]), l.veredito === 'presumida' && 'presumida',
                    l.conflito && '≠ em conflito', desenhadas.size && !desenhadas.has(l.id) && 'fora deste mapa'].filter(Boolean).join(' · ');
                b.title = portas.some(Boolean) ? portas.map((p) => p || 'porta não identificada').join(' ↔ ') : '';
                return juntar(criar('li'), [juntar(b, [traco, juntar(criar('span', 'tv-eq-quem'), [criar('strong', '', nomeDe(outra)),
                    l.estado !== 'vivo' && criar('span', classe(ESTADO_DA_LIGACAO[l.estado]), ESTADO_DA_LIGACAO[l.estado]), resto && criar('span', '', resto)]),
                criar('span', 'tv-eq-tipo', l.tecnologia === 'nao_identificada' ? 'Não identificada' : nomeDa(l))])]);
            })) : (falta ? null : criar('p', 'tv-nota', 'Nenhuma ligação neste mapa.'))]);

        // ── Portas ──────────────────────────────────────────────────────────
        const portas = n.portas.slice().sort((x, y) => (x.nome === SEM_PORTA) - (y.nome === SEM_PORTA) || porNome(x.nome, y.nome));
        const conta = (total, lista) => {
            const k = lista.filter((x) => x.estado === 'down').length;
            return total + (k ? ' · ' + k + (k === 1 ? ' caída' : ' caídas') : '');
        };
        const daVlan = (v) => (v.estado === 'down' ? '✕ ' : '') + (v.id === null ? v.interface : v.id);
        const naLinha = (vlans) => {
            const ordem = vlans.slice().sort((x, y) => (y.estado === 'down') - (x.estado === 'down'));   // na conta que não cabe, a caída aparece
            return ordem.slice(0, NA_CELULA).map(daVlan).join(', ') + (ordem.length > NA_CELULA ? ' e mais ' + (ordem.length - NA_CELULA) : '') || '–';
        };
        juntar(onde, [titulo('Portas', conta(portas.length, portas)), portas.length ? tabela(['Porta', 'Estado', 'VLANs'], portas.map((p) => {
            const nome = criar('span', '', daqui(p.nome)), detalhe = [p.descricao, p.membros && p.membros.length ? 'LAG de ' + p.membros.map(abreviar).join(', ') : ''].filter(Boolean).join(' · ');
            nome.title = p.nome;
            return [[nome, detalhe && criar('small', '', detalhe)], p.nome === SEM_PORTA ? '–' : DA_PORTA[p.estado], [criar('span', '', naLinha(p.vlans))]];
        }), 'tv-eq-portas') : criar('p', 'tv-nota', 'Nenhuma porta com ligação, VLAN ou queda.')]);

        // ── VLANs: os números à vista, e a lista por interface para quem abrir ──
        const vlans = portas.flatMap((p) => p.vlans.map((v) => ({ ...v, porta: p.nome })))
            .sort((x, y) => (x.id === null) - (y.id === null) || x.id - y.id || porNome(x.interface, y.interface));
        if (vlans.length) {
            const lista = criar('details'), numeros = [...new Set(vlans.map((v) => (v.id === null ? v.interface : String(v.id))))];
            lista.open = !!eu.vlans;
            lista.addEventListener('toggle', () => { eu.vlans = lista.open; });
            juntar(onde, [titulo('VLANs', conta(numeros.length, vlans)), criar('p', 'tv-nota', numeros.join(', ')),
                juntar(lista, [marcar('vlans', criar('summary', '', 'Por interface')), tabela(['VLAN', 'Interface', 'Porta', 'Estado'], vlans.map((v) => [
                    v.id === null ? '–' : String(v.id), [criar('span', '', v.interface), v.descricao && criar('small', '', v.descricao)],
                    v.porta === SEM_PORTA ? '–' : daqui(v.porta) + (v.aninhamento === 'inferido' ? ' (inferida)' : ''), DA_PORTA[v.estado]]))])]);
        }

        // ── Sessões que não são ligação (RF-15), e quem mede ────────────────
        if (n.sessoes && n.sessoes.length) {
            juntar(onde, [titulo('Sessões OSPF sem ligação no mapa', n.sessoes.length),
                tabela(['Vizinho', 'Interface', 'Estado'], n.sessoes.map((s) => [s.ip, s.interface ? abreviar(s.interface) : 'não conhecida', DA_SESSAO[s.estado] || s.estado]))]);
        }
        const mede = (x) => (x.medido_por ? x.medido_por.nome + ', ' + (DE_QUEM_MEDE[x.medido_por.estado] || 'sem dado') : 'não informado');
        if (n.medido_por || visoes.length) {
            juntar(onde, [criar('h3', '', 'Quem mede'), juntar(criar('dl'), [['Este host', n]].concat(visoes.map((x) => [x.nome, x])).flatMap(([nome, x]) => [criar('dt', '', nome), criar('dd', '', mede(x))])),
                visoes.length && criar('p', 'tv-nota', 'Os outros hosts têm o mesmo IP: em regra, são o mesmo equipamento medido de outra origem.')]);
        }

        const volta = focado && comChave.find((e) => e.dataset.chave === focado);
        if (volta) volta.focus({ preventScroll: true });
        return noMapa;
    };
}
