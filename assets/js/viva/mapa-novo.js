// SPDX-License-Identifier: AGPL-3.0-or-later
// Criar mapa escolhendo os hosts (feature 010, RD-30). Só Super Admin. O mapa só existe porque uma pessoa o montou:
// o agente guarda o nome e os hosts, e nada aqui é calculado. As outras duas formas de ter um submapa, o mapa do
// Zabbix e a tag do host, ficam ditas no próprio diálogo.
//
// O pedido vai pelo portão da mesa (urls.mesa), como as ações `salvar_mapa` e `apagar_mapa`: o contrato está em
// _reversa_forward/006-mesa-a2ui/catalogo.md, seção 6. Todo texto entra por textContent (RD-27).
import { hosts as quantos } from './incidentes.js';
import { corpo, envelopeDeAcao, lerResposta } from '../mesa/logica.js';

export const MAX_NOME = 40;      // o mesmo limite do nome de mapa na mesa
export const MAX_HOSTS = 500;    // o que o portão aceita em um mapa
const MAX_LINHAS = 200;          // mais que isso na lista ninguém lê: o campo de busca resolve

const simples = (texto) => String(texto || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

const pedido = (name, context, agora) => ({ mensagem: envelopeDeAcao({ name, surfaceId: 'mesa', sourceComponentId: 'criar_mapa', timestamp: agora, context }) });

/** O corpo do pedido que cria o mapa ou, com `id`, troca o nome e os hosts de um mapa criado. */
export function pedidoDeMapa(nome, hostids, id, agora) {
    const contexto = { nome: String(nome).trim(), hosts: [...new Set(hostids.map(String))] };
    if (id) contexto.id = id;
    return pedido('salvar_mapa', contexto, agora);
}

/** O corpo do pedido que apaga um mapa criado. Os hosts dele continuam no mapa total. */
export const pedidoDeApagar = (id, agora) => pedido('apagar_mapa', { id }, agora);

/**
 * O que o agente respondeu. Ele devolve a tela da mesa, e o modelo dela diz o que houve: `salvo` é o id do mapa gravado,
 * e `aviso`, a frase para a pessoa. Sem tela, `erro` é o que falhou no caminho.
 */
export function resultado(json) {
    const r = lerResposta(json);
    if (r.erro) return { erro: r.detalhe || r.erro };
    const modelo = (r.envelopes.map((e) => e.createSurface).find(Boolean) || {}).dataModel || {};
    return { salvo: typeof modelo.salvo === 'string' ? modelo.salvo : '', aviso: typeof modelo.aviso === 'string' ? modelo.aviso : '' };
}

/** Os hosts em que todas as palavras procuradas aparecem, no nome ou no IP. Os escolhidos vêm primeiro. */
export function filtrar(lista, texto, escolhidos) {
    const palavras = simples(texto).split(/\s+/).filter(Boolean);
    return lista.filter((h) => palavras.every((p) => simples(h.nome + ' ' + (h.ip || '')).includes(p)))
        .sort((x, y) => (escolhidos.has(y.id) - escolhidos.has(x.id)) || x.nome.localeCompare(y.nome, 'pt', { numeric: true }));
}

/**
 * Põe na barra o botão que abre o diálogo. `todos()` promete os hosts da rede inteira, como { id, nome, ip };
 * `equipamento(id)` dá o ícone de cada um; `aberto()` devolve o mapa criado que está na tela, para editar, ou null; `salvo(id)` e `apagado()` avisam a página,
 * que busca a lista de novo e abre o mapa gravado, ou sai do que deixou de existir.
 */
export function montarCriarMapa({ raiz, barra, cfg, pedir, criar, botao, todos, equipamento, aberto, salvo, apagado }) {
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
            const linha = criar('label'), imagem = criar('img', 'tv-icone');
            imagem.src = equipamento('host:' + h.id).icone;
            imagem.alt = '';
            linha.appendChild(caixa);
            linha.appendChild(imagem);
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
        if (ocupado || !form.reportValidity()) return;
        if (!escolhidos.size || escolhidos.size > MAX_HOSTS) {
            saida.textContent = escolhidos.size ? 'Um mapa leva até ' + MAX_HOSTS + ' hosts.' : 'Escolha ao menos um host.';
            return;
        }
        saida.textContent = 'Salvando…';
        enviar(pedidoDeMapa(nome.value, [...escolhidos], editando, new Date().toISOString())).then((r) => {
            if (!r.salvo) {
                saida.textContent = 'Não foi salvo: ' + (r.erro || r.aviso || 'resposta inesperada');
                return;
            }
            janela.close();
            salvo(r.salvo);
        });
    }

    // Sem desfazer: a pergunta do navegador é a confirmação. O mapa do Zabbix e o da tag não se apagam aqui.
    function apagar() {
        if (ocupado || !editando || !window.confirm('Apagar o mapa "' + nome.value + '"? Os hosts dele continuam no mapa total.')) return;
        saida.textContent = 'Apagando…';
        enviar(pedidoDeApagar(editando, new Date().toISOString())).then((r) => {
            if (r.erro) {
                saida.textContent = 'Não foi apagado: ' + r.erro;
                return;
            }
            janela.close();
            apagado();
        });
    }

    // Um pedido por vez: o agente dá um id novo a cada mapa criado, e dois cliques em Salvar criavam dois mapas iguais.
    let ocupado = false;
    const travar = (sim) => {
        ocupado = sim;
        botoes.forEach((b) => { b.disabled = sim; });
    };
    const enviar = (p) => {
        travar(true);
        return pedir(cfg.urls.mesa, null, { method: 'POST', body: new URLSearchParams(corpo(p, (cfg.csrf || {}).mesa)) })
            .then(resultado).finally(() => travar(false));
    };

    const acoes = criar('div', 'tv-acoes');
    const lixo = botao('tv-botao tv-a-parte', 'Apagar mapa', apagar);
    const botoes = [lixo, botao('tv-botao', 'Fechar', () => janela.close()), botao('tv-botao tv-primario', 'Salvar', salvar)];
    botoes.forEach((b) => acoes.appendChild(b));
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
        lixo.hidden = !mapa;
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
