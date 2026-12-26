// SPDX-License-Identifier: AGPL-3.0-or-later
// Criar mapa escolhendo os hosts, um a um (feature 010, RD-30) ou por tag do host (014). Só Super Admin. O mapa só
// existe porque uma pessoa o montou: o agente guarda o nome, os hosts e as tags, e é ele que resolve as tags a cada
// ciclo. As outras duas formas de ter um submapa, o mapa do Zabbix e a tag tv:mapa, ficam ditas no próprio diálogo.
//
// O pedido vai pelo portão da mesa (urls.mesa), como as ações `salvar_mapa` e `apagar_mapa`: o contrato está em
// _reversa_forward/006-mesa-a2ui/catalogo.md, seção 6. Todo texto entra por textContent (RD-27).
import { hosts as quantos } from './incidentes.js';
import { corpo, envelopeDeAcao, lerResposta } from '../mesa/logica.js';

export const MAX_NOME = 40;      // o mesmo limite do nome de mapa na mesa
export const MAX_HOSTS = 500;    // escolhidos a dedo: o que o portão aceita em um mapa. Os da tag não contam
export const MAX_TAGS = 20;      // o que o portão aceita em um mapa
const MAX_LINHAS = 200;          // mais que isso na lista ninguém lê: o campo de busca resolve

const simples = (texto) => String(texto || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

const pedido = (name, context, agora) => ({ mensagem: envelopeDeAcao({ name, surfaceId: 'mesa', sourceComponentId: 'criar_mapa', timestamp: agora, context }) });

/**
 * O corpo do pedido que cria o mapa ou, com `id`, troca o nome, os hosts e as tags de um mapa criado. `hostids` são os
 * escolhidos a dedo: quem só está no mapa pela tag não vai. Sem tag, o campo não vai, e o mapa fica sem nenhuma.
 */
export function pedidoDeMapa(nome, hostids, id, agora, tags = []) {
    const contexto = { nome: String(nome).trim(), hosts: [...new Set(hostids.map(String))] };
    if (tags.length) contexto.tags = tags;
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

/** Os hostids que têm a tag; com o valor vazio, os que a têm com qualquer um. `leitura` são as linhas de recurso=tags. */
export const daTag = (leitura, { tag, valor }) =>
    new Set(leitura.filter((l) => l.tag === tag && (!valor || l.valor === valor)).flatMap((l) => l.hosts.map(String)));

const nomeDaTag = ({ tag, valor }) => tag + ': ' + (valor || 'qualquer valor');

/** Os hosts em que todas as palavras procuradas aparecem, no nome ou no IP. Os escolhidos vêm primeiro, e depois os da tag. */
export function filtrar(lista, texto, escolhidos, pelaTag = new Set()) {
    const palavras = simples(texto).split(/\s+/).filter(Boolean);
    const peso = (h) => (escolhidos.has(h.id) ? 2 : Number(pelaTag.has(h.id)));
    return lista.filter((h) => palavras.every((p) => simples(h.nome + ' ' + (h.ip || '')).includes(p)))
        .sort((x, y) => (peso(y) - peso(x)) || x.nome.localeCompare(y.nome, 'pt', { numeric: true }));
}

/**
 * Põe na barra o botão que abre o diálogo. `todos()` promete os hosts da rede inteira, como { id, nome, ip };
 * `lerTags()` promete a resposta de recurso=tags; `equipamento(id)` dá o ícone de cada um; `aberto()` devolve o mapa criado que está na tela, para editar, ou null; `salvo(id)` e `apagado()` avisam a página,
 * que busca a lista de novo e abre o mapa gravado, ou sai do que deixou de existir.
 */
export function montarCriarMapa({ raiz, barra, cfg, pedir, criar, botao, todos, lerTags, equipamento, aberto, salvo, apagado }) {
    const nome = criar('input');
    nome.type = 'text';
    nome.required = true;
    nome.maxLength = MAX_NOME;
    const busca = criar('input');
    busca.type = 'search';
    busca.placeholder = 'nome ou IP';
    const tag = criar('select'), valor = criar('select');
    tag.setAttribute('aria-label', 'Tag do host');
    valor.setAttribute('aria-label', 'Valor da tag');
    const etiquetas = criar('ul', 'tv-etiquetas');
    etiquetas.setAttribute('aria-label', 'Tags do mapa');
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
    let tags = [], pelaTag = new Set();   // as tags do mapa, e os hosts que entram por elas
    let leitura, vez = 0;                 // o que recurso=tags trouxe: sem valor enquanto não chega, null se falhou
    let motivo = '';                      // a frase do PHP para a falha: com o agente antigo, tentar de novo não resolve

    const rotulo = (texto, controle) => {
        const l = criar('label', 'tv-campo');
        l.appendChild(criar('span', '', texto));
        l.appendChild(controle);
        return l;
    };

    const opcao = (dono, v, texto) => { dono.appendChild(criar('option', '', texto)).value = v; };

    // Quem tem a tag sem valor só entra em "qualquer valor": no pedido, valor vazio quer dizer isso.
    function pintarValores() {
        valor.textContent = '';
        valor.disabled = !tag.value;
        opcao(valor, '', tag.value ? 'qualquer valor (' + quantos(daTag(leitura, { tag: tag.value }).size) + ')' : 'Valor');
        leitura.filter((l) => l.tag === tag.value && l.valor).forEach((l) => opcao(valor, l.valor, l.valor + ' (' + quantos(l.hosts.length) + ')'));
    }

    // As etiquetas das tags do mapa, o que a parte de tag tem a dizer e quem entra por elas. A lista de hosts é com o pintar().
    function pintarTags() {
        pelaTag = new Set(tags.flatMap((t) => [...daTag(leitura || [], t)]));
        par.hidden = !leitura || !leitura.length;
        if (leitura === undefined) sobreATag.textContent = 'Lendo as tags dos hosts…';
        else if (!leitura) {
            sobreATag.textContent = 'Não deu para ler as tags dos hosts. ' + (motivo || 'O Zabbix não respondeu.') + ' '
                + (tags.length ? 'As deste mapa continuam nele.' : 'Escolha os hosts na lista.');
        } else {
            // O agente lê o cadastro a cada 15 minutos (CICLO_ESTRUTURA_S), e a lista não traz as tags que já têm função.
            sobreATag.textContent = leitura.length
                ? 'O mapa acompanha a tag: quem a ganhar entra sozinho, e quem a perder sai. O que mudar no Zabbix chega aqui em até 15 minutos.'
                : 'A última leitura do Zabbix não trouxe tag para escolher. Se você pôs uma agora na aba Tags do host, espere até 15 minutos '
                    + 'e abra esta janela de novo. A tv:mapa não entra nesta lista.';
        }
        etiquetas.hidden = !tags.length;
        etiquetas.textContent = '';
        tags.forEach((t) => {
            const li = criar('li');
            li.appendChild(criar('span', '', nomeDaTag(t) + (leitura ? ' · ' + quantos(daTag(leitura, t).size) : '')));
            const tirar = botao('tv-tirar', '×', () => {
                tags = tags.filter((outra) => outra !== t);
                saida.textContent = '';
                pintarTags();
                pintar();
                (par.hidden ? busca : tag).focus();   // o botão que tinha o foco saiu da tela
            });
            tirar.setAttribute('aria-label', 'Tirar a tag ' + nomeDaTag(t));
            li.appendChild(tirar);
            etiquetas.appendChild(li);
        });
    }

    /** Põe no mapa a tag escolhida nas duas listas. Diz se ela ficou nele. */
    function adicionar() {
        const nova = { tag: tag.value, valor: valor.value };
        const jaTem = tags.some((t) => t.tag === nova.tag && t.valor === nova.valor);
        if (!nova.tag || (!jaTem && tags.length >= MAX_TAGS)) {
            saida.textContent = nova.tag ? 'Um mapa leva até ' + MAX_TAGS + ' tags.' : 'Escolha uma tag na lista.';
            return false;
        }
        if (!jaTem) tags = [...tags, nova];
        saida.textContent = 'Adicionada a tag ' + nomeDaTag(nova) + ', com ' + quantos(daTag(leitura, nova).size) + '.';
        tag.value = '';
        pintarValores();
        pintarTags();
        pintar();
        return true;
    }

    function pintar() {
        const achados = filtrar(rede, busca.value, escolhidos, pelaTag);
        lista.textContent = '';
        achados.slice(0, MAX_LINHAS).forEach((h) => {
            const caixa = criar('input'), marca = criar('small'), tem = pelaTag.has(h.id);
            caixa.type = 'checkbox';
            // Quem está só pela tag sai quando ela sai: a caixa é travada. O escolhido a dedo fica mesmo sem ela, e desmarcar o solta.
            const situar = () => {
                const aDedo = escolhidos.has(h.id);
                caixa.checked = tem || aDedo;
                caixa.disabled = tem && !aDedo;
                marca.textContent = aDedo ? 'fica mesmo sem a tag' : 'pela tag';
            };
            situar();
            caixa.addEventListener('change', () => {
                if (!escolhidos.delete(h.id)) escolhidos.add(h.id);
                situar();
                caixa.disabled = false;   // o clique seguinte desfaz, e quem usa o teclado não perde o lugar
                // A caixa volta a ficar marcada: sem a frase, parece que o clique não pegou.
                if (tem) saida.textContent = h.nome + (escolhidos.has(h.id) ? ' fica no mapa mesmo sem a tag.' : ' agora está no mapa só pela tag: se a perder, sai.');
                contar(achados.length);
            });
            const linha = criar('label'), imagem = criar('img', 'tv-icone');
            imagem.src = equipamento('host:' + h.id).icone;
            imagem.alt = '';
            linha.appendChild(caixa);
            linha.appendChild(imagem);
            linha.appendChild(criar('span', '', h.nome));
            if (tem) linha.appendChild(marca);
            if (h.ip) linha.appendChild(criar('small', '', h.ip));
            const li = criar('li');
            li.appendChild(linha);
            lista.appendChild(li);
        });
        contar(achados.length);
    }

    const total = () => new Set([...escolhidos, ...pelaTag]).size;

    function contar(achados) {
        conta.textContent = quantos(total()) + ' no mapa' + (tags.length && !leitura ? ', mais os da tag' : '')
            + (achados > MAX_LINHAS ? ' · a lista mostra ' + MAX_LINHAS + ' de ' + achados + ': procure pelo nome' : '');
    }

    function salvar() {
        if (ocupado || !form.reportValidity()) return;
        if (tag.value && !adicionar()) return;   // escolheu a tag e esqueceu do Adicionar: a escolha não se perde calada
        if (escolhidos.size > MAX_HOSTS || !(escolhidos.size || tags.length)) {
            saida.textContent = escolhidos.size ? 'Um mapa leva até ' + MAX_HOSTS + ' hosts escolhidos um a um. Por tag não há limite.' : 'Escolha ao menos um host ou uma tag.';
            return;
        }
        saida.textContent = 'Salvando…';
        enviar(pedidoDeMapa(nome.value, [...escolhidos], editando, new Date().toISOString(), tags)).then((r) => {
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
    const regra = criar('p', 'tv-nota', 'Um submapa também nasce de um mapa do Zabbix, ou da tag tv:mapa no cadastro do host, com o nome '
        + 'do mapa no valor. Quem não está em nenhum fica no mapa total.');
    // As duas listas, o botão, as etiquetas das que já entraram e a frase que diz o que esperar delas.
    const par = criar('div', 'tv-par'), sobreATag = criar('p', 'tv-nota'), porTag = criar('fieldset', 'tv-por-tag');
    [tag, valor, botao('tv-botao', 'Adicionar', adicionar)].forEach((e) => par.appendChild(e));
    [criar('legend', '', 'Adicionar por tag do host'), par, etiquetas, sobreATag].forEach((e) => porTag.appendChild(e));
    [titulo, rotulo('Nome do mapa', nome), porTag, rotulo('Procurar host', busca), lista, conta, regra, saida, acoes]
        .forEach((e) => form.appendChild(e));
    janela.appendChild(form);
    raiz.appendChild(janela);
    busca.addEventListener('input', pintar);
    tag.addEventListener('change', pintarValores);

    const abrir = botao('tv-botao', 'Criar mapa', () => {
        const mapa = aberto();
        editando = mapa ? mapa.id : null;
        titulo.textContent = mapa ? 'Editar mapa' : 'Criar mapa';
        lixo.hidden = !mapa;
        nome.value = mapa ? mapa.nome : '';
        busca.value = '';
        escolhidos.clear();
        // `hosts` já vem com os da tag; `fixos`, só com os escolhidos a dedo.
        (mapa ? mapa.fixos || mapa.hosts : []).forEach((h) => escolhidos.add(String(h)));
        tags = ((mapa && mapa.tags) || []).map((t) => ({ tag: t.tag, valor: t.valor || '' }));
        rede = [];
        leitura = undefined;
        tag.textContent = '';
        pintarTags();
        pintar();
        saida.textContent = 'Lendo os hosts…';
        janela.showModal();
        const minha = ++vez;   // a leitura de uma abertura anterior, atrasada, não apaga a desta
        lerTags().then((r) => {
            if (minha !== vez) return;
            leitura = Array.isArray(r.tags) ? r.tags : null;
            motivo = r.detalhe || '';
            opcao(tag, '', 'Escolha a tag…');
            new Set((leitura || []).map((l) => l.tag)).forEach((t) => opcao(tag, t, t));
            if (leitura) pintarValores();
            pintarTags();
            if (tags.length) pintar();   // sem tag nada muda na lista, e refazê-la tiraria o foco de quem já escolhe
        });
        todos().then((hosts) => {
            rede = hosts;
            saida.textContent = '';
            pintar();
        });
    });
    barra.appendChild(abrir);
    return { rotular: () => { abrir.textContent = aberto() ? 'Editar mapa' : 'Criar mapa'; } };
}
