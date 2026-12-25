// SPDX-License-Identifier: AGPL-3.0-or-later
// Criar mapa escolhendo os hosts (feature 010, RD-30). Só Super Admin. O mapa só existe porque uma pessoa o montou:
// o agente guarda o nome e os hosts, e nada aqui é calculado. As outras duas formas de ter um submapa, o mapa do
// Zabbix e a tag do host, ficam ditas no próprio diálogo.
//
// O pedido vai pelo portão da mesa (urls.mesa), como a ação `salvar_mapa`: _reversa_forward/006-mesa-a2ui/catalogo.md.
// Todo texto entra por textContent (RD-27).
import { hosts as quantos } from './incidentes.js';

export const MAX_NOME = 40;      // o mesmo limite do nome de mapa na mesa
export const MAX_HOSTS = 500;    // o que o portão aceita em um mapa
const MAX_LINHAS = 200;          // mais que isso na lista ninguém lê: o campo de busca resolve

const simples = (texto) => String(texto || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

/** O corpo do pedido que cria o mapa ou, com `id`, troca o nome e os hosts de um mapa criado. */
export function pedidoDeMapa(nome, hostids, id, agora) {
    const contexto = { nome: String(nome).trim(), hosts: [...new Set(hostids.map(String))] };
    if (id) contexto.id = id;
    return { mensagem: { version: '1.0', action: {
        name: 'salvar_mapa', surfaceId: 'mesa', sourceComponentId: 'criar-mapa', timestamp: agora, context: contexto,
    } } };
}

/** Os hosts em que todas as palavras procuradas aparecem, no nome ou no IP. Os escolhidos vêm primeiro. */
export function filtrar(lista, texto, escolhidos) {
    const palavras = simples(texto).split(/\s+/).filter(Boolean);
    return lista.filter((h) => palavras.every((p) => simples(h.nome + ' ' + (h.ip || '')).includes(p)))
        .sort((x, y) => (escolhidos.has(y.id) - escolhidos.has(x.id)) || x.nome.localeCompare(y.nome, 'pt', { numeric: true }));
}

/**
 * Põe na barra o botão que abre o diálogo. `todos()` promete os hosts da rede inteira, como { id, nome, ip };
 * `aberto()` devolve o mapa criado que está na tela, para editar, ou null; `salvo(nome)` avisa a página, que
 * confere na lista de mapas se ele entrou e o abre.
 */
export function montarCriarMapa({ raiz, barra, cfg, pedir, criar, botao, todos, aberto, salvo }) {
    const nome = criar('input');
    nome.type = 'text';
    nome.required = true;
    nome.maxLength = MAX_NOME;
    const busca = criar('input');
    busca.type = 'search';
    busca.placeholder = 'nome ou IP';
    const lista = criar('ul', 'tv-escolha');
    const conta = criar('p', 'tv-nota');
    const saida = criar('p', 'tv-saida');
    saida.setAttribute('role', 'status');
    const titulo = criar('h2');
    const form = criar('form');
    form.method = 'dialog';
    const janela = criar('dialog', 'tv-dialogo tv-mapa-novo');
    const escolhidos = new Set();
    let rede = [], editando = null;

    const rotulo = (texto, controle) => {
        const l = criar('label', 'tv-campo');
        l.appendChild(criar('span', '', texto));
        l.appendChild(controle);
        return l;
    };

    function pintar() {
        const achados = filtrar(rede, busca.value, escolhidos);
        lista.textContent = '';
        achados.slice(0, MAX_LINHAS).forEach((h) => {
            const caixa = criar('input');
            caixa.type = 'checkbox';
            caixa.checked = escolhidos.has(h.id);
            caixa.addEventListener('change', () => {
                if (caixa.checked) escolhidos.add(h.id);
                else escolhidos.delete(h.id);
                contar(achados.length);
            });
            const linha = criar('label');
            linha.appendChild(caixa);
            linha.appendChild(criar('span', '', h.nome));
            if (h.ip) linha.appendChild(criar('small', '', h.ip));
            const li = criar('li');
            li.appendChild(linha);
            lista.appendChild(li);
        });
        contar(achados.length);
    }

    function contar(achados) {
        conta.textContent = quantos(escolhidos.size) + ' no mapa'
            + (achados > MAX_LINHAS ? ' · a lista mostra ' + MAX_LINHAS + ' de ' + achados + ': procure pelo nome para ver os outros' : '');
    }

    function salvar() {
        if (!form.reportValidity()) return;
        if (!escolhidos.size || escolhidos.size > MAX_HOSTS) {
            saida.textContent = escolhidos.size ? 'Um mapa leva até ' + MAX_HOSTS + ' hosts.' : 'Escolha ao menos um host.';
            return;
        }
        saida.textContent = 'Salvando…';
        const pedido = pedidoDeMapa(nome.value, [...escolhidos], editando, new Date().toISOString());
        const corpo = new URLSearchParams({ nt_csrf: (cfg.csrf || {}).mesa || '', corpo: JSON.stringify(pedido) });
        pedir(cfg.urls.mesa, null, { method: 'POST', body: corpo }).then((r) => {
            if (!Array.isArray(r)) {
                saida.textContent = 'Não foi salvo: ' + (r.detalhe || r.erro || 'resposta inesperada');
                return null;
            }
            // O agente responde com a tela da mesa; quem diz se o mapa entrou é a lista de mapas.
            return salvo(pedido.mensagem.action.context.nome).then((entrou) => {
                if (entrou) janela.close();
                else saida.textContent = 'O agente não guardou o mapa. Confira o nome e os hosts.';
            });
        });
    }

    const acoes = criar('div', 'tv-acoes');
    acoes.appendChild(botao('tv-botao tv-primario', 'Salvar', salvar));
    acoes.appendChild(botao('tv-botao', 'Fechar', () => janela.close()));
    // A regra inteira no lugar em que a pessoa decide (RD-30): a tag é do host, não de item nem de template.
    const regra = criar('p', 'tv-nota', 'Um submapa também nasce de um mapa do Zabbix, ou da tag tv:mapa posta no host, na aba Tags do '
        + 'cadastro dele, com o nome do mapa no valor. Fora disso, o host fica no mapa total.');
    [titulo, rotulo('Nome do mapa', nome), rotulo('Procurar host', busca), lista, conta, regra, saida, acoes]
        .forEach((e) => form.appendChild(e));
    janela.appendChild(form);
    raiz.appendChild(janela);
    busca.addEventListener('input', pintar);

    const abrir = botao('tv-botao', 'Criar mapa', () => {
        const mapa = aberto();
        editando = mapa ? mapa.id : null;
        titulo.textContent = mapa ? 'Editar mapa' : 'Criar mapa';
        nome.value = mapa ? mapa.nome : '';
        busca.value = '';
        escolhidos.clear();
        (mapa ? mapa.hosts : []).forEach((h) => escolhidos.add(String(h)));
        saida.textContent = 'Lendo os hosts…';
        lista.textContent = '';
        janela.showModal();
        todos().then((hosts) => {
            rede = hosts;
            saida.textContent = '';
            pintar();
        });
    });
    barra.appendChild(abrir);
    return { rotular: () => { abrir.textContent = aberto() ? 'Editar mapa' : 'Criar mapa'; } };
}
