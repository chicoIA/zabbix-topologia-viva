// SPDX-License-Identifier: AGPL-3.0-or-later
// Página "Topologia Viva" (feature 003). Monta a tela dentro de #tv-raiz, busca
// em urls.dados e mantém mapa, interrupções, dossiê e URL em dia. A
// mesa de investigação (feature 006) conversa com o mapa por eventos em
// `document`: _reversa_forward/006-mesa-a2ui/catalogo.md, seção 7.
//
// O mapa desenha e atualiza; não decide estado: isso vem pronto do agente, já
// filtrado pelo PHP. Todo texto entra por textContent ou por data() do
// Cytoscape (RD-27). O contrato com o PHP está em
// _reversa_forward/003-mapa-vivo/interface-php-js.md.
import { agrupar, causas, hosts, selo, visualDe } from './incidentes.js';
import { aplicar, arrumar, contornar, demarcar, detalhar, medirCom, mostrar, posicoes, soltar, trazer } from './grafo.js';
import { estilo } from './estilo.js';
import { duasLetras, linhaPrimeiro } from './letras.js';
import { montarEscada } from './escada.js';
import { montarCriarMapa } from './mapa-novo.js';
import { montarGuardar } from './guardar.js';
import { montarConversa } from './conversa.js';
import { montarPuxador } from './puxador.js';
import { montarSobre } from './sobre.js';
import { montarTrafego } from './trafego.js';
import { DA_PORTA, montarEquipamento, quando } from './equipamento.js';
import { desenhoDe, icone } from './icones.js';
import { montarInterrupcoes } from './interrupcoes.js';
import { montarLegenda } from './legenda.js';
import { desenharLigacao } from './ligacao.js';
import { amostra, dizer, equipamentoDe, ESTADO_DA_LIGACAO, FAIXA, FILTROS, naFaixa, nomeDa, ondeLiga, origemDa, TIPOS, tipoDa, tracoDa } from './tipos.js';
import { ligarMesa } from '../mesa/carga.js';

// Acima disto, 'todos' abre agrupado por mapa: o novelo não ajuda ninguém. Quem quer a rede inteira pede o 'total' (RF-13).
const LIMITE_TODOS = 400;
const PRAZO_MS = 20000;
// Pedido com corpo vai às rotas em que o PHP espera o agente por até 20 s, a da conversa e a da mesa: o navegador
// espera um pouco mais, como a mesa (interface-php-js.md).
const PRAZO_COM_CORPO_MS = 25000;
const CORES = ['fundo', 'sup', 'texto', 'fraco', 'moldura', 'ambar', 'vermelho', 'sombra', 'cego', 'destaque'];
const ORDEM_ESTADO = { queda: 0, cego: 1, problema: 2, desconhecido: 3, vivo: 4 };
const ERRO = {
    nao_configurado: 'O agente ainda não foi configurado.',
    agente_fora: 'O agente não respondeu.',
    sem_dados: 'O agente ainda não completou a primeira leitura.',
    nao_encontrado: 'Este mapa ou host não existe, ou está fora da sua permissão.',
    pedido_invalido: 'Pedido inválido.',
    sem_resposta: 'O Zabbix não respondeu. Se a sessão expirou, recarregue a página.',
};

function criar(tag, classe, texto) {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texto !== undefined) e.textContent = texto;
    return e;
}

function botao(classe, texto, aoClicar) {
    const b = criar('button', classe, texto);
    b.type = 'button';
    b.addEventListener('click', aoClicar);
    return b;
}

/** Faz da caixa um balão do botão, por cima da página: o navegador cuida do Esc, do clique fora e de devolver o foco. */
function pendurar(b, caixa, id, largura) {
    const lugar = () => {
        const { bottom, right } = b.getBoundingClientRect(), janela = document.documentElement.clientWidth, l = Math.min(largura, janela - 16);
        caixa.style.width = l + 'px';
        caixa.style.top = bottom + 8 + 'px';
        caixa.style.left = Math.max(8, right - l) + 'px';
        caixa.style.maxHeight = Math.max(160, window.innerHeight - bottom - 32) + 'px';
    };
    caixa.id = id;
    caixa.setAttribute('popover', 'auto');
    b.setAttribute('popovertarget', id);
    caixa.addEventListener('beforetoggle', lugar);
    window.addEventListener('resize', lugar);
}

// Todas as palavras procuradas estão no texto, em qualquer ordem, sem ligar para acento nem maiúscula.
const simples = (texto) => texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const tem = (texto, procurado) => simples(procurado).split(/\s+/).every((palavra) => simples(texto).includes(palavra));

function campo(rotulo, controle) {
    const l = criar('label', 'tv-campo');
    l.appendChild(criar('span', '', rotulo));
    l.appendChild(controle);
    return l;
}

function iniciar() {
    const raiz = document.getElementById('tv-raiz');
    const bruto = document.getElementById('tv-config');
    if (!raiz || !bruto) return;
    const cfg = JSON.parse(bruto.textContent);
    const intervalo = Math.max(5, Number(cfg.intervalo_s) || 30) * 1000;

    const ver = { mapa: cfg.mapa || 'todos', host: String(cfg.host || ''), saltos: Number(cfg.saltos) || 1, camada: 'todas' };
    const naUrl = new URL(window.location.href).searchParams.get('camada');
    if (FILTROS.has(naUrl)) ver.camada = naUrl;
    const inteiro = (no) => redeInteira() || no === 'host:' + ver.host;   // se o mapa aberto traz todas as ligações deste nó
    const redeInteira = () => !ver.host && ['todos', 'total', 'livre'].includes(ver.mapa);
    const desenhoInteiro = () => redeInteira() && ver.mapa !== 'todos';   // o mapa total e o livre: a rede toda em um desenho só
    // O que arruma o desenho: no mapa total, cada mapa é um bairro; nas outras visões, vale só a adjacência.
    const bairros = () => (!ver.host && ver.mapa === 'total' ? mapas : []);
    let topo = null;        // último mapa bom da visão atual
    let geral = null;       // última resposta de 'todos': nomes para a busca e, se não envelheceu, o que está fora do mapa recortado
    let lida = 0;           // a hora da leitura mais nova que já veio, de qualquer visão
    let lendo = null;       // o pedido da rede inteira que está a caminho
    let mapas = [];
    const idDoMapa = new Map();   // texto da lista → id
    let filtro = '';        // o que a pessoa está procurando no campo Mapa
    let agrupado = false;
    let semLista = false;   // a última lista de mapas não veio
    let buscando = false;   // há uma busca de host esperando a rede inteira
    let falhas = 0;
    let vez = 0;            // descarta resposta de uma visão que já foi trocada
    let desvio = 0;         // relógio deste navegador menos o do servidor, em ms
    let aberta = null;      // id da ligação, ou do host, no dossiê
    let acesa = null;       // id da ligação que a mesa mandou acender
    let aFocar = null;      // ids a centralizar quando o mapa pedido chegar
    let aTocar = null;      // id da ligação a abrir, como se fosse clicada, quando ele chegar
    let relogio = null;
    let ultimoDossie = '', ultimosMapas = '';
    const nomeDe = new Map();   // id → nome de todo mapa que já veio na lista: para dizer qual deixou de existir
    let padrao = null;      // a posição padrão do mapa aberto (RD-39): { em, lugares, nome, só para o Super Admin }, ou null
    let marcados = [];      // o host procurado que estava marcado quando o desenho recomeçou
    let guardar = null;     // salvar o padrão e a cópia de segurança (018), só do Super Admin
    let recado = '';        // aviso que fica no selo até a pessoa trocar de visão, ou até o mapa voltar
    let sumido = '';        // o id do mapa, ou do host, de que o aviso fala

    // ── Tela ────────────────────────────────────────────────────────────────
    // O tema segue o Zabbix, que diz no <html> se o tema da pessoa é claro ou escuro (7.0 e 8.0).
    const tema = document.documentElement.getAttribute('color-scheme') === 'dark' ? 'escuro' : 'claro';
    raiz.classList.toggle('tv-escuro', tema === 'escuro');

    const seletor = criar('input');
    seletor.type = 'search';
    seletor.setAttribute('list', 'tv-mapas');
    const lista = criar('datalist');
    lista.id = 'tv-mapas';
    const busca = criar('input');
    busca.type = 'search';
    busca.title = busca.placeholder = 'Buscar equipamento ou IP';   // em barra estreita a ajuda sai cortada
    busca.setAttribute('aria-label', 'Buscar equipamento ou IP');
    busca.className = 'tv-busca';
    busca.setAttribute('list', 'tv-hosts');
    const nomes = criar('datalist');
    nomes.id = 'tv-hosts';
    const saltos = criar('select');
    [1, 2, 3, 4].forEach((n) => saltos.appendChild(criar('option', '', String(n))));
    saltos.value = String(ver.saltos);
    // RF-05: cada filtro com um pedaço da linha como ela sai no mapa. "Todas" e "Virtuais" são de vários tipos, e vão só com o nome.
    const filtros = criar('div', 'tv-filtros');
    filtros.setAttribute('role', 'group');
    filtros.setAttribute('aria-label', 'Ligações');
    const botoes = [...FILTROS].map(([k, nome]) => {
        const b = botao('tv-filtro', undefined, () => filtrar(k));
        b.dataset.filtro = k;
        if (TIPOS.has(k) && k !== 'virtual') {
            const i = criar('img');
            i.src = amostra(k, tema, { l: 34 });
            i.alt = '';
            b.appendChild(i);
        }
        b.appendChild(criar('span', '', nome));
        filtros.appendChild(b);
        return b;
    });

    const cobertura = criar('span', 'tv-cobertura');
    const aviso = criar('span', 'tv-selo');
    aviso.setAttribute('role', 'status');
    aviso.hidden = true;

    // A barra é uma linha só. O que não se usa a toda hora fica no "Mais".
    const barra = criar('div', 'tv-barra'), campoSaltos = campo('Saltos', saltos);
    const mais = criar('div', 'tv-balao tv-mais'), abreMais = botao('tv-botao tv-abre', 'Mais');
    [campo('Mapa', seletor), lista, busca, nomes, campoSaltos, filtros, aviso].forEach((e) => barra.appendChild(e));
    const pintarInterrupcoes = montarInterrupcoes({ barra, criar, botao, pendurar, ir: (item, lista) => irPara(item, lista) });
    // Antes do que ele abre: ao fechar o diálogo, o foco volta ao "Mais", que continua na tela.
    mais.addEventListener('click', (ev) => { if (ev.target.closest('button')) mais.hidePopover(); }, true);
    mais.appendChild(botao('tv-botao', 'Reorganizar', reorganizar));
    const voltar = botao('tv-botao', 'Voltar à posição padrão', voltarAoPadrao);   // RD-39: só no mapa que tem uma
    voltar.hidden = true;
    const dePosicao = criar('div', 'tv-de-posicao');   // o lugar do "Salvar posição como padrão", que entra depois
    [voltar, dePosicao].forEach((e) => mais.appendChild(e));

    const tela = criar('div', 'tv-mapa');
    tela.setAttribute('role', 'img');
    tela.setAttribute('aria-label', 'Mapa da topologia');
    const grupos = criar('div', 'tv-grupos');
    grupos.hidden = true;
    const vazio = criar('div', 'tv-vazio');
    vazio.hidden = true;
    const dossie = criar('aside', 'tv-dossie');
    dossie.hidden = true;
    const corpo = criar('div', 'tv-corpo');
    const porCima = criar('div', 'tv-por-cima');   // o que flutua no mapa
    [tela, porCima, grupos, vazio, dossie].forEach((e) => corpo.appendChild(e));

    [barra, corpo].forEach((e) => raiz.appendChild(e));
    const trabalho = criar('span', 'tv-trabalho');   // o lugar da mesa e da conversa, que entram depois
    [trabalho, abreMais, mais].forEach((e) => barra.appendChild(e));
    pendurar(abreMais, mais, 'tv-mais', 240);
    montarSobre({ raiz, barra, criar, botao });   // antes do mapa: aparece mesmo se ele não puder ser desenhado
    dossie.tabIndex = -1;
    // Aberto com um clique no mapa, o painel não tem o foco, que fica no corpo da página; fechada a lista, está no botão dela. A lista, os outros balões e os diálogos têm o
    // Esc deles; a conversa e a mesa tomam o lugar do painel, ou o foco sai do mapa quando elas se fecham.
    document.addEventListener('keydown', (ev) => {
        const foco = document.activeElement, deCampo = [seletor, busca, saltos].includes(foco);
        if (ev.key !== 'Escape' || dossie.hidden || deCampo || (foco && foco !== document.body && !corpo.contains(foco) && !barra.contains(foco))) return;
        if (!raiz.querySelector(':popover-open, dialog[open]')) fecharDossie();
    });

    if (!window.cytoscape) {
        vazio.textContent = 'O Cytoscape não carregou; o mapa não pode ser desenhado.';
        vazio.hidden = false;
        return;
    }

    const css = window.getComputedStyle(raiz);
    const cores = { tema, fonte: css.fontFamily };
    CORES.forEach((n) => { cores[n] = css.getPropertyValue('--tv-' + n).trim(); });
    // De longe, quem decide se um nome cabe é a letra de verdade, medida uma vez por texto.
    const lapis = document.createElement('canvas').getContext ? document.createElement('canvas').getContext('2d') : null;
    if (lapis) {
        const medidos = new Map();
        lapis.font = 'bold 11px ' + cores.fonte;
        medirCom((texto) => medidos.get(texto) || medidos.set(texto, lapis.measureText(texto).width).get(texto));
    }
    const suave = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    // Um endereço curto para cada desenho, estado e tema: vale enquanto a página estiver aberta.
    const curtos = new Map(), curto = (imagem) => curtos.get(imagem) || curtos.set(imagem, URL.createObjectURL(
        new Blob([decodeURIComponent(imagem.slice(imagem.indexOf(',') + 1))], { type: 'image/svg+xml' }))).get(imagem);
    const cy = window.cytoscape({
        container: tela, style: estilo(cores, curto), minZoom: 0.01, maxZoom: 6,
        boxSelectionEnabled: false, autounselectify: true,
    });
    if (cy.renderer().drawText) {
        duasLetras(cy.renderer(), cores);
        linhaPrimeiro(cy.renderer());
    }

    // ── O que flutua no mapa: o recado do filtro, o zoom e a legenda ────────
    const nota = criar('p', 'tv-flutua tv-nota-do-filtro');
    nota.setAttribute('role', 'status');
    nota.hidden = true;
    const zoom = criar('div', 'tv-zoom tv-flutua');
    const aproximar = (vezes) => cy.zoom({ level: cy.zoom() * vezes, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
    [['+', 'Aproximar', () => aproximar(1.4)], ['–', 'Afastar', () => aproximar(1 / 1.4)], ['⤢', 'Mapa inteiro', () => enquadrar()]].forEach(([sinal, dica, fazer]) => {
        const b = botao('', sinal, fazer);
        b.title = dica;
        b.setAttribute('aria-label', dica);
        zoom.appendChild(b);
    });
    const legenda = montarLegenda({ criar, cores });
    [nota, zoom, legenda.caixa].forEach((e) => porCima.appendChild(e));
    // O dossiê, a conversa e a mesa tomam a largura do mapa, e avisam com um `resize`.
    const comPainel = () => ['tv-com-dossie', 'tv-com-conversa'].some((c) => corpo.classList.contains(c)) || raiz.classList.contains('tv-com-mesa');
    cy.on('resize', () => legenda.recolher(comPainel()));

    // A altura é o que sobra da janela: o cabeçalho do Zabbix muda com a versão.
    // Com a página rolada, o topo do mapa sobe: o quanto rolou entra na conta, senão ele crescia a cada medida.
    function medir() {
        const topoDoMapa = corpo.getBoundingClientRect().top + (raiz.closest('.wrapper') || raiz).scrollTop;
        corpo.style.height = Math.max(420, window.innerHeight - topoDoMapa - 24) + 'px';
        cy.resize();
    }
    window.addEventListener('resize', medir);
    if (window.ResizeObserver) new window.ResizeObserver(medir).observe(barra);   // o selo, ou um botão, pode quebrar a barra em duas linhas

    // ── Rede ────────────────────────────────────────────────────────────────
    // Devolve sempre um objeto; quem chama decide pelo campo `erro`, não pelo
    // código HTTP. Rede fora, prazo estourado e resposta que não é JSON (a
    // tela de login, por exemplo) viram `sem_resposta`.
    function pedir(url, parametros, opcoes) {
        const corte = new window.AbortController();
        const prazo = setTimeout(() => corte.abort(), opcoes && opcoes.body ? PRAZO_COM_CORPO_MS : PRAZO_MS);
        const qs = new URLSearchParams(parametros || {}).toString();
        const destino = qs ? url + (url.indexOf('?') < 0 ? '?' : '&') + qs : url;
        return fetch(destino, Object.assign({
            credentials: 'same-origin', cache: 'no-store', signal: corte.signal,
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
        }, opcoes)).then((r) => {
            // O selo compara `gerado_em` com o relógio do servidor, não com o
            // deste computador, que pode estar errado.
            const data = Date.parse(r.headers.get('Date') || '');
            if (!isNaN(data)) desvio = Date.now() - data;
            return r.json();
        }).then(
            (j) => (j && typeof j === 'object' ? j : { erro: 'sem_resposta' }),
            () => ({ erro: 'sem_resposta' })
        ).finally(() => clearTimeout(prazo));
    }

    function atualizar() {
        clearTimeout(relogio);
        const minha = ++vez;
        const pedido = { recurso: 'topologia' };
        if (ver.host) Object.assign(pedido, { recurso: 'vizinhanca', host: ver.host, saltos: ver.saltos });
        else if (ver.mapa !== 'todos') pedido.mapa = ver.mapa;   // o total e o livre também: cada um tem a posição padrão dele (RD-39)
        // A cada ciclo: a lista e o estado ao lado de cada mapa também envelhecem. O mapa total se arruma por ela: espera, e sem lista
        // nenhuma não desenha, porque a rede sairia toda em um bairro só, e as posições ficariam guardadas.
        const lista = buscarMapas();
        const comLista = (t) => (semLista && !mapas.length && !t.erro ? { erro: 'agente_fora', detalhe: 'A lista de mapas não veio.' } : t);
        // Também espera a lista o mapa que não veio: é ela que diz se ele deixou de existir.
        const comALista = (t) => !ver.host && (ver.mapa === 'total' || t.erro === 'nao_encontrado');
        pedir(cfg.urls.dados, pedido).then((t) => (comALista(t) ? lista.then(() => comLista(t)) : t)).then((t) => {
            if (minha !== vez || (t.erro === 'nao_encontrado' && mapaSumiu())) return;
            try {
                if (t.erro || !Array.isArray(t.nos) || !Array.isArray(t.ligacoes)) falhou(t);
                else recebido(t);
            } finally {
                relogio = setTimeout(atualizar, intervalo);
            }
        });
    }

    function buscarMapas() {
        return pedir(cfg.urls.dados, { recurso: 'mapas' }).then((r) => {
            semLista = !Array.isArray(r.mapas);
            if (!semLista) {
                mapas = r.mapas;
                mapas.forEach((m) => nomeDe.set(m.id, m.nome));
                // O mapa que tinha sumido voltou à lista (a tag foi posta de novo): o aviso deixou de ser verdade.
                if (sumido && mapas.some((m) => m.id === sumido)) {
                    recado = sumido = '';
                    pintarSelo();
                }
                pintarSeletor();
            }
            if (agrupado) pintarGrupos();
        });
    }

    function recebido(t) {
        seguirPadrao(t);
        const primeira = !topo || !cy.nodes().length;   // também a que vem depois dos cartões, ou de uma rede vazia
        falhas = 0;
        topo = t;
        lida = t.gerado_em;
        if (sumido && t.nos.some((n) => n.id === sumido)) recado = sumido = '';   // o host que tinha sumido voltou
        if (redeInteira()) {
            geral = t;
            pintarNomes();
        }
        agrupado = !ver.host && ver.mapa === 'todos' && t.nos.length > LIMITE_TODOS;
        vazio.hidden = true;
        grupos.hidden = !agrupado;
        const c = t.cobertura || {};
        cobertura.textContent = hosts(c.hosts) + ' · ' + c.com_vizinhanca + ' com vizinhança · ' + c.so_gerencia + ' só por gerência';
        interromper();
        pintarSelo();
        if (agrupado) {
            cy.elements().remove();
            marcados = [];
            pintarGrupos();
            if (conversa) conversa.desenhar();   // o painel do host que é o assunto dela também segue esta leitura (013)
        } else {
            const andou = aplicar(cy, t, lerPosicoes(), bairros(), !!padrao) > 0;
            marcados.forEach((id) => cy.getElementById(id).addClass('tv-achado'));
            marcados = [];
            // No mapa total e no livre, quando alguém entra os outros andam: o lugar guardado de quem está fora deixa de valer.
            if (andou && desenhoInteiro()) salvarQuemFicou();
            else if (andou || primeira) salvarPosicoes();
            if (conversa) conversa.desenhar();   // a camada do rascunho volta depois de cada leitura (009)
            pintarDossie();
            realcar();
            if (primeira) enquadrar(aFocar);
            redesenhar();
            if (aTocar) tocar(cy.getElementById(aTocar));
        }
        aFocar = aTocar = null;
        if (agrupado) pintarDossie();
        porCima.hidden = agrupado || !t.nos.length;
        voltar.hidden = agrupado || !padrao;
        if (guardar) guardar.rotular();
        if (!t.nos.length) {
            vazio.textContent = 'Nenhum host para mostrar aqui.';
            vazio.hidden = false;
        }
        // Visão vinda da URL: o campo mostra o host, para dar como sair dela.
        const centro = ver.host && !buscando && document.activeElement !== busca && t.nos.find((n) => n.id === 'host:' + ver.host);
        if (centro) busca.value = centro.nome;
        medir();   // o Zabbix 8.0 pode pôr uma faixa de aviso acima da página depois da carga
    }

    // RF-10: o último mapa bom continua na tela. Sem mapa nenhum, a mensagem.
    function falhou(e) {
        falhas++;
        if (!topo) {
            vazio.textContent = '';
            const dica = e.erro === 'nao_configurado' && cfg.super ? ' Em "Mais", abra "Agente" e informe a URL e o token.' : '';
            vazio.appendChild(criar('p', '', (ERRO[e.erro] || ERRO.sem_resposta) + dica));
            if (e.detalhe) vazio.appendChild(criar('p', 'tv-detalhe', String(e.detalhe)));
            vazio.hidden = false;
            grupos.hidden = true;
        } else interromper();   // as horas continuam andando
        pintarSelo();
    }

    /**
     * O mapa que estava na tela deixou de existir (apagado, ou a tag saiu do último host dele) ou saiu da permissão: em vez de
     * ficar com o desenho velho, como se o agente tivesse parado, a página avisa e volta para todos os mapas. O host retirado do
     * Zabbix, com a vizinhança dele aberta, é o mesmo caso, e a página volta para o mapa de onde a pessoa veio.
     */
    function mapaSumiu() {
        if (topo && ver.host) {
            const id = 'host:' + ver.host, no = topo.nos.find((n) => n.id === id);
            abrirMapa(ver.mapa);
            sumido = id;
            recado = (no ? 'O host "' + no.nome + '"' : 'O host aberto') + ' não existe mais, ou saiu da sua permissão.';
            pintarSelo();
            return true;
        }
        // Sem desenho nenhum, só o mapa que a lista já mostrou aqui: o endereço de um que nunca existiu fica com a mensagem.
        if ((!topo && !nomeDe.has(ver.mapa)) || ver.host || redeInteira() || semLista || mapas.some((m) => m.id === ver.mapa)) return false;
        const id = ver.mapa, nome = nomeDe.get(id);
        abrirMapa('todos');
        sumido = id;
        recado = (nome ? 'O mapa "' + nome + '"' : 'O mapa aberto') + ' não existe mais, ou saiu da sua permissão.';
        pintarSelo();
        return true;
    }

    function pintarSelo() {
        const texto = [recado, selo((Date.now() - desvio) / 1000, topo ? topo.gerado_em : null, Number(cfg.velho_s) || 180, falhas)]
            .filter(Boolean).join(' · ');
        aviso.textContent = texto;
        aviso.hidden = !texto;
    }

    // ── Visão: mapa, host e saltos (RF-07) ──────────────────────────────────
    // A URL reproduz a visão: quem recarrega ou copia o endereço vê o mesmo.
    function escreverUrl() {
        const u = new URL(window.location.href);
        ['mapa', 'host', 'saltos', 'camada'].forEach((k) => u.searchParams.delete(k));
        if (ver.mapa !== 'todos') u.searchParams.set('mapa', ver.mapa);
        if (ver.host) {
            u.searchParams.set('host', ver.host);
            u.searchParams.set('saltos', String(ver.saltos));
        }
        if (ver.camada !== 'todas') u.searchParams.set('camada', ver.camada);
        window.history.replaceState(null, '', u.toString());
    }

    function trocar() {
        escreverUrl();
        recado = sumido = '';
        topo = null;
        aberta = aTocar = null;
        marcados = [];
        voltar.hidden = true;
        if (guardar) guardar.rotular();
        agrupado = false;
        campoSaltos.hidden = !ver.host;
        grupos.hidden = true;
        cy.elements().remove();
        if (document.activeElement !== seletor) filtro = '';   // com o foco nele, a pessoa ainda está procurando
        pintarSeletor();   // a opção do mapa que veio da URL, ou que sumiu, sai da lista quando a visão é outra
        mostrarMapa();
        pintarDossie();
        atualizar();
    }

    function abrirMapa(id) {
        ver.mapa = id;
        ver.host = '';
        busca.value = '';
        seletor.blur();
        trocar();
    }

    // O campo mostra o mapa aberto, menos enquanto a pessoa procura outro.
    function mostrarMapa() {
        if (filtro || document.activeElement === seletor) return;
        const aberto = [...idDoMapa].find(([, id]) => id === ver.mapa);
        seletor.title = seletor.value = aberto ? aberto[0] : ver.mapa;   // o nome comprido não cabe no campo
        if (criarMapa) criarMapa.rotular();
    }

    function pintarSeletor() {
        // Mapa vindo da URL que não está na lista continua selecionável, enquanto for a visão.
        const avulso = !['todos', 'total', 'livre'].includes(ver.mapa) && !mapas.some((m) => m.id === ver.mapa) ? ver.mapa : '';
        const assinatura = JSON.stringify([mapas, avulso]);
        if (assinatura === ultimosMapas) return;
        ultimosMapas = assinatura;
        lista.textContent = '';
        idDoMapa.clear();
        const opcao = (id, nome) => {
            const o = criar('option');
            o.value = idDoMapa.has(nome) ? nome + ' · ' + id : nome;
            idDoMapa.set(o.value, id);
            lista.appendChild(o);
        };
        opcao('todos', 'Todos os mapas');
        opcao('total', 'Mapa total');
        opcao('livre', 'Mapa livre (total, sem submapas)');
        mapas.forEach((m) => opcao(m.id, m.nome + ' (' + m.hosts.length + ')' + (m.estado === 'vivo' ? '' : ' · ' + m.estado)));
        if (avulso) opcao(avulso, avulso);
        mostrarMapa();
    }

    function pintarNomes() {
        nomes.textContent = '';
        geral.nos.filter((n) => n.tipo === 'host').forEach((n) => {
            const o = criar('option', '', n.ip || '');
            o.value = n.nome;
            nomes.appendChild(o);
        });
    }

    // A busca alcança a rede toda, não só o mapa aberto: na primeira vez que
    // o campo ganha foco fora de 'todos', pede a lista geral.
    const carregarNomes = () => (geral ? Promise.resolve() : lerRede());
    /** A rede inteira, para quem mostra o estado de quem não está no mapa aberto: lida de novo se o mapa já tem uma leitura mais nova. */
    const carregarRede = () => (redeEmDia() ? Promise.resolve() : lerRede());
    const redeEmDia = () => !!geral && geral.gerado_em >= lida;
    function lerRede() {
        lendo = lendo || pedir(cfg.urls.dados, { recurso: 'topologia' }).then((t) => {
            lendo = null;
            if (!Array.isArray(t.nos) || (geral && geral.gerado_em > t.gerado_em)) return;
            geral = t;
            pintarNomes();
        });
        return lendo;
    }

    /** RF-14: leva o mapa até um nó, com zoom, e o deixa marcado até a próxima busca. */
    function irAte(id) {
        cy.nodes('.tv-achado').removeClass('tv-achado');
        cy.getElementById(id).addClass('tv-achado');
        enquadrar([id], true);
    }

    function buscarHost() {
        const texto = busca.value.trim().toLowerCase();
        busca.setCustomValidity('');
        if (!texto) {
            cy.nodes('.tv-achado').removeClass('tv-achado');
            if (ver.host) {
                ver.host = '';
                trocar();
            }
            return;
        }
        buscando = true;
        carregarRede().then(() => {
            buscando = false;
            if (busca.value.trim().toLowerCase() !== texto) return;   // enquanto a rede não vinha, a pessoa foi para outro lugar
            const lista = ((geral || topo || {}).nos || []).filter((n) => n.tipo === 'host');
            const achado = lista.find((n) => n.nome.toLowerCase() === texto || n.ip === texto)
                || lista.find((n) => n.nome.toLowerCase().indexOf(texto) >= 0);
            if (!achado) {
                busca.setCustomValidity('Host não encontrado.');
                busca.reportValidity();
                return;
            }
            busca.value = achado.nome;
            if (conversa) conversa.escolherHost(achado);   // o host procurado é o assunto da conversa, como se fosse clicado (009)
            // RF-14: no mapa total o host já está no desenho. O mapa vai até ele, em vez de trocar pela vizinhança dele.
            if (desenhoInteiro() && cy.getElementById(achado.id).length) return irAte(achado.id);
            const id = achado.id.replace('host:', '');
            if (id === ver.host) return;
            ver.host = id;
            trocar();
        });
    }

    // RF-11: o mesmo texto filtra a lista, o que o navegador já faz, e os cartões da visão agrupada.
    seletor.addEventListener('focus', () => {
        if (filtro || !seletor.value) return;   // a janela voltou, e o campo está como a pessoa deixou
        seletor.placeholder = seletor.value;   // com o campo vazio, a lista vem inteira
        seletor.value = '';
    });
    seletor.addEventListener('blur', () => {
        if (document.activeElement === seletor) return;   // quem perdeu o foco foi a janela
        if (!agrupado) filtro = '';   // com os cartões na tela ele fica: o próximo clique é em um deles
        seletor.setCustomValidity('');
        mostrarMapa();
    });
    seletor.addEventListener('input', () => {
        seletor.setCustomValidity('');
        if (idDoMapa.has(seletor.value)) return abrirMapa(idDoMapa.get(seletor.value));
        filtro = seletor.value.trim();
        if (!agrupado) return;
        pintarGrupos();
        grupos.scrollTop = 0;
    });
    seletor.addEventListener('keydown', (e) => {
        if (e.key !== 'Enter' || !filtro) return;
        // Sem mapa que sirva, valem as três primeiras opções, que não são de um mapa: todos, total e livre.
        const servem = procurados(), achado = servem.find((m) => simples(m.nome) === simples(filtro)) || servem[0];
        const fixa = [...idDoMapa].slice(0, 3).find(([texto]) => tem(texto, filtro));
        if (achado || fixa) return abrirMapa(achado ? achado.id : fixa[1]);
        seletor.setCustomValidity(mapas.length ? 'Mapa não encontrado.' : 'A lista de mapas ainda não chegou.');
        seletor.reportValidity();
    });
    busca.addEventListener('focus', carregarRede);   // e não só na primeira vez: o host que saiu da rede sai da lista
    // Escolher um nome da lista, ou limpar o campo, vale na hora, sem Enter.
    busca.addEventListener('input', () => {
        busca.setCustomValidity('');
        const nome = busca.value;
        if (!nome) cy.nodes('.tv-achado').removeClass('tv-achado');
        if (!nome ? ver.host : (geral && geral.nos.some((n) => n.nome === nome))) buscarHost();
    });
    busca.addEventListener('change', buscarHost);
    saltos.addEventListener('change', () => {
        ver.saltos = Number(saltos.value);
        if (ver.host) trocar();
    });

    function filtrar(qual) {
        ver.camada = qual;
        escreverUrl();
        pintarFiltro();
        redesenhar();
    }

    function pintarFiltro() {
        botoes.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.filtro === ver.camada)));
        legenda.filtrar(ver.camada);
    }

    /** O filtro, o que está aberto e o zoom dizem o que cada linha mostra: refeito quando um deles muda, ou depois de uma leitura. */
    function redesenhar() {
        if (agrupado || !topo) return;
        mostrar(cy, ver.camada, inteiro);
        detalhar(cy);
        // RF-06: enquanto não há coleta, as L2VPN que há são as que uma pessoa disse que são.
        const minhas = topo.ligacoes.filter((l) => cy.getElementById(l.id).data(ver.camada));
        nota.textContent = ver.camada === 'l2vpn' && !minhas.some((l) => l.tecnologia === 'l2vpn' && !l.definido)
            ? 'Ainda não há coleta de L2VPN: aqui só aparecem as que uma pessoa definiu.'
            : (minhas.length || ver.camada === 'todas' ? '' : 'Nenhuma ligação deste filtro neste mapa.');
        nota.hidden = !nota.textContent;
    }

    // ── Posições e zoom (D-07, RF-03) ───────────────────────────────────────
    // O prefixo muda quando muda o jeito de arrumar: com o lugar guardado pela versão de antes, o desenho continuaria o dela.
    const chave = () => 'tv-onde:' + (ver.host ? 'h' + ver.host + ':' + ver.saltos : 'm' + ver.mapa);
    try {
        Object.keys(localStorage).filter((k) => /^tv-(pos|lugar):/.test(k)).forEach((k) => localStorage.removeItem(k));
    } catch (e) {
        // Navegação privada: não há o que limpar.
    }

    // Em '' vai o carimbo do padrão em que este desenho começou (RD-39), junto dos lugares: ou se guardam os dois, ou nenhum.
    function lerGuardado() {
        try {
            const { '': em = 0, ...lugares } = JSON.parse(localStorage.getItem(chave())) || {};
            return { em, lugares };
        } catch (e) {
            return { em: 0, lugares: {} };
        }
    }
    const lerPosicoes = () => {
        const { em, lugares } = lerGuardado();
        return padrao && em !== padrao.em ? padrao.lugares : lugares;   // só difere se o navegador não guarda: vale o padrão
    };
    function guardarPosicoes(lugares) {
        const em = seguidos.get(ver.mapa) || lerGuardado().em;   // a leitura pode vir sem o padrão, com o agente voltando
        try {
            localStorage.setItem(chave(), JSON.stringify(em && !ver.host ? { '': em, ...lugares } : lugares));
        } catch (e) {
            // Cota cheia ou navegação privada: segue sem guardar.
        }
    }

    // Quem falta nesta leitura guarda o lugar para quando voltar; só o "Reorganizar" começa do zero.
    const salvarPosicoes = (doZero) => guardarPosicoes({ ...(doZero === true ? {} : lerPosicoes()), ...posicoes(cy) });
    /** Os outros andaram, e o lugar guardado de quem falta deixa de valer, a não ser o que é do padrão (RD-39). */
    const salvarQuemFicou = () => guardarPosicoes({ ...Object.fromEntries(Object.entries(lerPosicoes())
        .filter(([id, lugar]) => padrao && String(padrao.lugares[id]) === String(lugar))), ...posicoes(cy) });

    // RD-39: mapa → o padrão que o desenho desta página já seguiu. Outra aba do mesmo navegador pode ter seguido um mais novo antes.
    const seguidos = new Map();

    /** O padrão que veio nesta leitura. Se é outro, vale no lugar do que havia, uma vez: depois a pessoa arrasta à vontade. */
    function seguirPadrao(t) {
        padrao = !ver.host && t.padrao && t.padrao.em ? t.padrao : null;
        if (!padrao || seguidos.get(ver.mapa) === padrao.em) return;
        const primeira = !seguidos.has(ver.mapa), jaGuardado = lerGuardado().em === padrao.em;
        seguidos.set(ver.mapa, padrao.em);
        if (primeira && jaGuardado && !cy.nodes().length) return;   // a página abriu com o desenho que começou neste padrão
        // Se outra aba já o seguiu, o que ela arrumou depois fica.
        if (!jaGuardado) guardarPosicoes(padrao.lugares);
        recomecar();
    }

    /** Apaga o desenho, para ele sair de novo dos lugares guardados. O host procurado continua marcado (RF-14). */
    function recomecar() {
        marcados = cy.nodes('.tv-achado').map((n) => n.id());
        cy.elements().remove();
    }

    function voltarAoPadrao() {
        if (!padrao || !topo) return;
        const era = falhas;
        guardarPosicoes(padrao.lugares);
        recomecar();
        recebido(topo);
        falhas = era;   // é a leitura que já havia: o aviso de mapa parado continua valendo
        pintarSelo();
    }

    // Centraliza nos elementos dados; sem eles, enquadra tudo. Não chega
    // perto demais: o resto fica para quem aproximar. Com `deslizar`, o mapa vai até lá em vez de pular:
    // quem pediu vê o caminho e não se perde. `larga`: quanto do mapa, a partir da esquerda, está à vista.
    function enquadrar(ids, deslizar, larga = cy.width()) {
        let alvo = cy.collection();
        (ids || []).forEach((id) => {
            const e = cy.getElementById(id);
            // A L2VPN escondida (RF-06) não tem lugar na tela: valem as pontas dela.
            alvo = alvo.union(e.hasClass('tv-fora') ? e.connectedNodes() : e);
        });
        const teto = alvo.length ? 1.6 : 1;
        if (alvo.length && ((deslizar && suave) || larga < cy.width())) {
            const { x1, y1, w, h } = alvo.boundingBox(), alta = cy.height(), zoom = Math.max(cy.minZoom(), Math.min(teto, (larga - 120) / w, (alta - 120) / h));
            const destino = { zoom, pan: { x: larga / 2 - zoom * (x1 + w / 2), y: alta / 2 - zoom * (y1 + h / 2) } };
            if (suave) cy.stop().animate(destino, { duration: 320, easing: 'ease-out-cubic' });
            else cy.viewport(destino);
            return;
        }
        cy.fit(alvo.length ? alvo : undefined, 60);
        if (cy.zoom() > teto) {
            cy.zoom(teto);
            cy.center(alvo.length ? alvo : undefined);
        }
        // O mapa inteiro sai de baixo da legenda e dos botões de zoom: vai para o meio do que eles deixam livre, e só encolhe se não couber.
        if (alvo.length || !legenda.aberta() || cy.width() < 900) return;
        const { x1, x2 } = cy.elements().renderedBoundingBox(), livre = cy.width() - 264 - 80, vezes = Math.min(1, livre / (x2 - x1));
        cy.zoom({ level: cy.zoom() * vezes, renderedPosition: { x: x1, y: cy.height() / 2 } });
        cy.panBy({ x: 60 + (livre - (x2 - x1) * vezes) / 2 - x1, y: 0 });
    }

    function reorganizar() {
        if (agrupado || !topo) return;
        arrumar(cy, bairros());
        contornar(cy);
        salvarPosicoes(true);
        enquadrar();
    }

    let espera = null;
    cy.on('viewport', () => {
        clearTimeout(espera);
        espera = setTimeout(() => {
            if (!agrupado) detalhar(cy);
        }, 120);
    });
    cy.on('dragfree', 'node[nivel = "no"]', (ev) => {
        soltar(cy, ev.target);
        salvarPosicoes();
        demarcar(cy, bairros());   // o fundo acompanha quem mudou de lugar
        contornar(cy);
        detalhar(cy);
    });

    // Sob o ponteiro, o host acende as ligações dele e quem está na outra ponta: no meio de um novelo, é como se lê
    // quem liga em quem. O ponteiro também diz o que se pode fazer: a linha e o host abrem o dossiê, e o host se arrasta.
    cy.on('mouseover', 'node[nivel = "no"]', (ev) => {
        ev.target.closedNeighborhood().addClass('tv-perto');
        tela.style.cursor = 'grab';
    });
    cy.on('mouseover', 'edge', (ev) => {
        ev.target.addClass('tv-perto tv-apontada');   // com o texto que não coube, ou que o organograma cala
        tela.style.cursor = 'pointer';
    });
    const apagar = () => {
        cy.elements('.tv-perto').removeClass('tv-perto tv-apontada');
        tela.style.cursor = '';
    };
    cy.on('mouseout', 'node[nivel = "no"], edge', apagar);
    tela.addEventListener('mouseleave', apagar);   // do equipamento direto para o painel ou a barra: o Cytoscape não avisa

    // Epicentro: pulso lento. Quem pediu menos movimento fica sem o pulso; o
    // vermelho, a espessura e o ícone de corte continuam dizendo o mesmo.
    if (suave) {
        let cheio = false;
        setInterval(() => {
            cheio = !cheio;
            cy.edges('[?epicentro]').toggleClass('tv-pulso', cheio);
        }, 1200);
    }

    // ── Interrupções (013, RF-07) ───────────────────────────────────────────
    const interromper = () => pintarInterrupcoes(agrupar(topo), (Date.now() - desvio) / 1000, redeInteira() ? 'agora' : 'neste mapa');

    /** Leva o mapa até a interrupção. Devolve se a lista fica aberta: o ponto vai para o meio do que ela deixa livre, se for bastante. */
    function irPara(item, lista) {
        if (!agrupado) {
            const livre = lista.getBoundingClientRect().left - tela.getBoundingClientRect().left, cabe = livre >= 400;
            enquadrar(item.foco, true, cabe ? Math.min(livre, cy.width()) : undefined);
            return cabe;
        }
        // Na visão agrupada o epicentro não está desenhado: abre o mapa que o
        // contém ou, sem mapa, a vizinhança do host.
        const hostids = (nos) => nos.filter((id) => id.startsWith('host:')).map((id) => id.slice(5));
        let ids = hostids(item.foco);
        // Porta e proxy podem vir sem host: valem as pontas das ligações deles.
        if (!ids.length) ids = hostids(topo.ligacoes.filter((l) => [l.id, l.a, l.b].some((id) => item.foco.includes(id))).flatMap((l) => [l.a, l.b]));
        const mapa = mapas.find((m) => m.hosts.some((h) => ids.indexOf(String(h)) >= 0));
        if (mapa) ver.mapa = mapa.id;
        else if (ids.length) ver.host = ids[0];
        else return true;
        aFocar = item.foco;
        trocar();
        return false;
    }

    // ── Visão agrupada por mapa ─────────────────────────────────────────────
    /** Os mapas que servem ao que a pessoa procura, o pior estado primeiro: são os cartões, e o Enter abre o primeiro. */
    function procurados() {
        return mapas.filter((m) => tem(m.nome + ' ' + m.estado, filtro))
            .sort((x, y) => (ORDEM_ESTADO[x.estado] - ORDEM_ESTADO[y.estado]) || x.nome.localeCompare(y.nome));
    }

    function pintarGrupos() {
        const focado = grupos.contains(document.activeElement) ? document.activeElement.dataset.chave : null;
        const achados = procurados();
        grupos.textContent = '';
        const nota = criar('p', 'tv-nota', (semLista ? 'A lista de mapas não veio nesta leitura. ' : '')
            + (filtro ? achados.length + ' de ' + mapas.length + ' mapas. '
                : topo.nos.length + ' nós não cabem em um mapa legível. Escolha um mapa, busque um host ou abra a rede inteira: '));
        const cartao = (classe, texto, id, dono) => {
            const b = botao(classe, texto, () => abrirMapa(id));
            b.dataset.chave = id;
            dono.appendChild(b);
            if (id === focado) b.focus();   // como nas interrupções: refazer os cartões não tira o foco do teclado
            return b;
        };
        grupos.appendChild(nota);
        cartao('tv-botao', 'Mapa total', 'total', nota);
        cartao('tv-botao', 'Mapa livre, sem submapas', 'livre', nota);
        // RD-30: só há submapa com motivo. Quem não está em nenhum não some: fica no mapa total, e a página diz isso.
        const emMapa = new Set(mapas.flatMap((m) => m.hosts.map(String)));
        const semMapa = topo.nos.filter((n) => n.tipo === 'host' && !emMapa.has(n.id.slice(5))).length;
        if (!mapas.length && !semLista) {
            grupos.appendChild(criar('p', 'tv-nota', 'Ainda não há submapa. Ele nasce de um mapa do Zabbix, da tag tv:mapa posta no host, na aba '
                + 'Tags do cadastro dele, ou de um mapa criado aqui' + (criarMapa ? ', em "Mais", "Criar mapa".' : ' por um Super Admin.')));
        } else if (semMapa && !filtro && !(semLista && !mapas.length)) {   // sem a lista, a página não sabe quem está em mapa
            grupos.appendChild(criar('p', 'tv-nota', hosts(semMapa) + ' fora de todos os mapas: aparecem no mapa total e na busca por host.'));
        }
        achados.forEach((m) => {
            const b = cartao('tv-grupo' + (m.estado in ORDEM_ESTADO ? ' tv-grupo-' + m.estado : ''), undefined, m.id, grupos);
            b.appendChild(criar('strong', '', m.nome));
            b.appendChild(criar('span', '', hosts(m.hosts.length) + ' · ' + m.estado));
        });
    }

    // ── O equipamento e a ligação fora do mapa, iguais aos dele (013, RF-11) ─
    // No mapa aberto ou, se ele é recortado, na rede inteira já lida: quem mostra estado a põe em dia antes (`carregarRede`).
    const leituraCom = (serve) => [topo, geral].find((t) => t && serve(t));
    const causasDe = new WeakMap();   // leitura → quem é causa de queda nela
    /** O ícone e o que se sabe de um nó, para quem o cita: { icone, texto }. Fora do que já foi lido, os dois vazios. */
    function equipamento(id) {
        const t = leituraCom((x) => x.nos.some((n) => n.id === id));
        if (!t) return { icone: '', texto: '' };
        if (!causasDe.has(t)) causasDe.set(t, causas(t));
        const n = t.nos.find((x) => x.id === id);
        return { icone: icone(desenhoDe(n), visualDe(n, causasDe.get(t)), cores), texto: [n.ip, equipamentoDe(n)].filter(Boolean).join(' · ') };
    }
    const ligacaoEm = (t, id) => (t ? t.ligacoes.find((l) => l.id === id) : undefined);
    /** `pontas`: [{ id, nome, porta }, …], na ordem a, b. */
    const desenhar = (l, pontas) => desenharLigacao(l, pontas.map((p) => ({ ...p, icone: equipamento(p.id).icone })), cores, criar);

    // ── Dossiê da ligação (RF-08) e painel do equipamento (013) ─────────────
    const pintarEquipamento = montarEquipamento({
        criar, botao, cores, topo: () => topo,
        inteiro,
        buscar: (no) => pedir(cfg.urls.dados, { recurso: 'vizinhanca', host: no.slice(5), saltos: 1 }),
        rede: carregarRede, nos: () => geral && geral.nos,
        ir: irParaLigacao,
        vizinhanca: (no) => (no === 'host:' + ver.host ? null : () => {
            ver.host = no.slice(5);
            trocar();
            if (!conversa || !conversa.aberta()) aberta = no;   // o painel dele volta com o mapa novo
        }),
        // Na conversa, a lista de tipos já está em cima do painel.
        ajustar: () => (conversa && conversa.podeCorrigir() && !conversa.aberta() ? () => conversa.abrir(true) : null),
    });
    /** Da lista do equipamento para uma ligação dele: o mapa vai até ela e a abre. Se ela não está desenhada, pela vizinhança do host. */
    function irParaLigacao(id, no) {
        const e = agrupado ? cy.collection() : cy.getElementById(id), daqui = dossie.contains(document.activeElement);
        if (e.length) {
            tocar(e);
            enquadrar([id], true);
            if (daqui && !dossie.hidden) dossie.focus();   // o botão que tinha o foco saiu da tela
            return;
        }
        ver.host = no.slice(5);
        aFocar = [id];
        trocar();
        aTocar = id;
    }
    function fecharDossie() {
        aberta = null;
        pintarDossie();
        redesenhar();
    }
    // Usa o que a resposta do mapa já traz (portas, VLANs, confiança e provas):
    // não depende da mesa da feature 006 nem de outra chamada.
    let painel = null;   // o do equipamento, dentro do dossiê
    const larguraDeAntes = montarPuxador({ corpo, dossie, criar, mudou: () => cy.resize() });
    // O tráfego da porta (015): só com o dossiê aberto. Fechou, a página não lembra período, zoom, janela nem largura.
    const trafego = cfg.urls.trafego ? montarTrafego({
        corpo, raiz, url: cfg.urls.trafego, pedir, criar, botao, agora: () => (Date.now() - desvio) / 1000,
        associar: (argumentos) => conversa.associar(argumentos), podeAssociar: () => !!conversa && conversa.podeCorrigir(),
    }) : null;
    function pintarDossie() {
        const l = aberta && topo ? topo.ligacoes.find((x) => x.id === aberta) : null;
        const n = aberta && topo ? topo.nos.find((x) => x.id === aberta) : null;
        cy.elements('.tv-aberta').removeClass('tv-aberta');
        if (dossie.hidden === !!(l || n)) {
            // O mapa cede a largura do dossiê, que assim não cobre nada.
            dossie.hidden = !(l || n);
            corpo.classList.toggle('tv-com-dossie', !!(l || n));
            cy.resize();
            if (dossie.hidden) {
                larguraDeAntes();
                if (trafego) trafego.esquecer();
            }
        }
        if (!l && !n) {
            aberta = null;
            ultimoDossie = '';
            return;
        }
        cy.getElementById(aberta).addClass('tv-aberta');
        const abrir = (rotulo, titulo) => {
            dossie.textContent = '';
            dossie.setAttribute('aria-label', rotulo);
            const fechar = botao('tv-fechar', '×', fecharDossie);
            fechar.setAttribute('aria-label', 'Fechar o dossiê');
            dossie.appendChild(fechar);
            if (titulo) dossie.appendChild(criar('h2', '', titulo));
        };
        if (n) {
            if (ultimoDossie !== n.id) {
                ultimoDossie = n.id;
                if (trafego) trafego.ocultar();
                abrir('Painel do equipamento');
                painel = criar('div', 'tv-equipamento');
                dossie.appendChild(painel);
                dossie.scrollTop = 0;
            }
            pintarEquipamento(n.id, painel);
            return;
        }
        const no = (id) => topo.nos.find((n) => n.id === id) || { nome: id, portas: [] };
        const a = no(l.a), b = no(l.b);
        // Definir o tipo é da conversa (RD-36), e só existe entre dois hosts.
        const ajusta = !!conversa && conversa.podeCorrigir() && a.tipo === 'host' && b.tipo === 'host';
        const assinatura = JSON.stringify([l, a, b, ajusta]);
        if (assinatura === ultimoDossie) return;
        ultimoDossie = assinatura;

        const porta = (dono, nome) => {
            if (!nome) return 'não identificada';
            const p = dono.portas.find((x) => x.nome === nome) || {};
            return nome + (p.descricao ? ' (' + p.descricao + ')' : '') + (p.estado ? ' · ' + DA_PORTA[p.estado] : '')
                + (p.membros && p.membros.length ? ' · LAG de ' + p.membros.join(', ') : '');
        };
        const dados = criar('dl');
        const linha = (termo, valor, classe) => {
            dados.appendChild(criar('dt', '', termo));
            dados.appendChild(criar('dd', classe, valor));
        };
        linha('Estado', ESTADO_DA_LIGACAO[l.estado] + (l.epicentro ? ' · epicentro' : '') + (l.desde ? ' · desde ' + quando(l.desde) : ''), l.estado === 'queda' ? 'tv-caiu' : '');
        const tipo = TIPOS.get(tipoDa(l)).nome, outros = l.transporte.map(dizer).filter((x) => x !== tipo);
        linha('Tipo', tipo + (outros.length ? ' · ' + outros.join(', ') : '') + (l.camada === 'internet' ? ' · gerência' : ''));
        if (origemDa(l)) linha('Tecnologia', nomeDa(l) + ' · ' + origemDa(l));
        linha('Confiança', l.confianca + ' de 100 · ' + dizer(l.veredito));
        if (l.conflito) linha('Conflito', 'a mesma porta aponta para hosts diferentes');
        linha('Porta em ' + a.nome, porta(a, l.porta_a));
        linha('Porta em ' + b.nome, porta(b, l.porta_b));
        linha('VLANs', (l.vlans || []).join(', ') || 'nenhuma');

        const provas = criar('ul', 'tv-provas');
        l.provas.forEach((p) => {
            const li = criar('li');
            li.appendChild(criar('strong', '', dizer(p.fonte) + ' · vista de ' + no(p.de).nome));
            li.appendChild(criar('p', '', p.texto));
            provas.appendChild(li);
        });

        const foco = dossie.contains(document.activeElement) ? document.activeElement : null;
        abrir('Dossiê da ligação', 'Dossiê da ligação');
        dossie.appendChild(desenhar(l, [{ id: l.a, nome: a.nome, porta: l.porta_a }, { id: l.b, nome: b.nome, porta: l.porta_b }]));
        if (l.tecnologia === 'nao_identificada') {
            dossie.appendChild(criar('p', 'tv-onde-liga', ondeLiga(l, (id) => no(id).nome)));
            dossie.appendChild(criar('p', 'tv-nota', 'O OSPF mostra que os dois são vizinhos, e nada no mapa diz por onde.' + (ajusta ? ' Se você sabe o que ela é, ajuste.' : '')));
        }
        if (ajusta) dossie.appendChild(botao('tv-botao tv-ajustar', 'Ajustar', () => conversa.abrir(true)));
        dossie.appendChild(dados);
        const comPorta = [[a, l.porta_a], [b, l.porta_b]].filter(([dono, nome]) => dono.tipo === 'host' && nome).map(([dono, nome]) => ({ host: dono.id.slice(5), porta: nome, nome: dono.nome }));
        if (trafego && comPorta.length) dossie.appendChild(trafego.mostrar(l.id, comPorta));
        else if (trafego) trafego.ocultar();
        const titulo = criar('h3', '', 'Provas');
        titulo.appendChild(criar('span', 'tv-conta', String(l.provas.length)));
        dossie.appendChild(titulo);
        dossie.appendChild(provas);
        if (foco && foco.isConnected) foco.focus({ preventScroll: true });   // o painel do tráfego é o mesmo de antes
    }

    // A mesa avisa com um `resize` quando abre, e fica no mesmo lugar: o dossiê sai da frente, com a janela do tráfego.
    window.addEventListener('resize', () => { if (aberta && raiz.classList.contains('tv-com-mesa')) fecharDossie(); });
    cy.on('tap', (ev) => tocar(ev.target !== cy ? ev.target : null));
    function tocar(alvo) {
        // A aresta provisória da conversa é só desenho: não tem dossiê.
        const id = alvo && alvo.isEdge() && !alvo.data('rascunho') ? alvo.id() : null;
        // Com a mesa aberta, o dossiê é o dela (006, RF-01): ela cancela o
        // evento, e o dossiê simples não abre.
        const livre = !id || document.dispatchEvent(
            new window.CustomEvent('tv:ligacao-escolhida', { detail: { id }, cancelable: true }));
        // Com a conversa aberta, a ligação ou o host clicado vira o assunto dela, no lugar do dossiê simples (009).
        const daConversa = livre && !!conversa && conversa.escolher(alvo);
        const host = alvo && alvo.isNode() && alvo.data('tipo') === 'host' ? alvo.id() : null;
        aberta = livre && !daConversa ? id || host : null;
        pintarDossie();
        redesenhar();   // RF-06: a L2VPN do equipamento clicado aparece
        // Clicado onde o dossiê abriu, ele vem para a parte livre.
        if (aberta) trazer(cy, id ? alvo.union(alvo.connectedNodes()) : alvo);
    }

    // ── Configuração do agente (RF-09), só Super Admin ──────────────────────
    // O token só sai daqui; nunca volta. Campo vazio mantém o que está salvo.
    if (cfg.super && cfg.urls.config) {
        const url = criar('input');
        url.type = 'url';
        url.required = true;
        url.placeholder = 'http://agente:8090';
        const token = criar('input');
        token.type = 'password';
        token.autocomplete = 'new-password';
        const saida = criar('p', 'tv-saida');
        saida.setAttribute('role', 'status');
        const form = criar('form');
        form.method = 'dialog';
        const janela = criar('dialog', 'tv-dialogo');

        // Quem corrige, além do Super Admin (013, D-24): os grupos de usuários do Zabbix, como o GET os manda. Enquanto a lista não
        // vem, ela não aparece e o Salvar não fala dela: o que está gravado fica.
        const quemCorrige = criar('fieldset', 'tv-quem-corrige');
        quemCorrige.hidden = true;
        let caixas = null;
        const pintarQuemCorrige = (lista) => {
            caixas = Array.isArray(lista) ? lista.map((g) => {
                const caixa = criar('input');
                caixa.type = 'checkbox';
                caixa.value = String(g.id);
                caixa.checked = !!g.marcado;
                return { caixa, nome: String(g.nome) };
            }) : null;
            quemCorrige.textContent = '';
            quemCorrige.hidden = !caixas;
            if (!caixas) return;
            quemCorrige.appendChild(criar('legend', '', 'Quem corrige o mapa, além do Super Admin'));
            quemCorrige.appendChild(criar('p', 'tv-nota', 'Quem está em um dos grupos marcados corrige só o que enxerga no Zabbix, e conecta o próprio agente. '
                + 'Para abrir esta página, a pessoa também precisa do módulo liberado no papel de usuário dela, em Acesso a módulos.'));
            caixas.forEach(({ caixa, nome }) => {
                const l = criar('label', 'tv-caixa');
                l.appendChild(caixa);
                l.appendChild(criar('span', '', nome));
                quemCorrige.appendChild(l);
            });
        };

        const enviar = (testar) => {
            if (!form.reportValidity()) return;
            const corpoPost = new URLSearchParams({ url: url.value, token: token.value, nt_csrf: (cfg.csrf || {}).config || '' });
            if (testar) corpoPost.set('testar', '1');
            if (caixas) corpoPost.set('grupos', caixas.filter(({ caixa }) => caixa.checked).map(({ caixa }) => caixa.value).join(','));
            saida.textContent = testar ? 'Testando…' : 'Salvando…';
            pedir(cfg.urls.config, null, { method: 'POST', body: corpoPost }).then((r) => {
                if (r.erro || !r.ok) {
                    saida.textContent = 'Falhou: ' + (r.detalhe || r.erro || 'resposta inesperada');
                    return;
                }
                const s = r.saude || {};
                saida.textContent = (testar ? 'Conexão ok' : 'Salvo') + ': ' + s.hosts + ' hosts, leitura de ' + s.idade_s + ' s atrás.';
                if (!testar) {
                    token.value = '';
                    token.placeholder = 'em branco mantém o token atual';
                    atualizar();
                }
            });
        };

        const acoes = criar('div', 'tv-acoes');
        acoes.appendChild(botao('tv-botao', 'Fechar', () => janela.close()));
        acoes.appendChild(botao('tv-botao', 'Testar', () => enviar(true)));
        acoes.appendChild(botao('tv-botao tv-primario', 'Salvar', () => enviar(false)));
        form.appendChild(criar('h2', '', 'Agente da Topologia Viva'));
        form.appendChild(campo('URL do agente', url));
        form.appendChild(campo('Token', token));
        form.appendChild(quemCorrige);
        form.appendChild(saida);
        form.appendChild(acoes);
        janela.appendChild(form);
        raiz.appendChild(janela);

        mais.appendChild(botao('tv-botao', 'Agente', () => {
            saida.textContent = '';
            janela.showModal();
            pedir(cfg.urls.config).then((r) => {
                if (r.erro) {
                    saida.textContent = 'Falhou: ' + (r.detalhe || r.erro);
                    return;
                }
                url.value = r.url || '';
                token.placeholder = r.tem_token ? 'em branco mantém o token atual' : 'ainda não há token salvo';
                pintarQuemCorrige(r.grupos);
            });
        }));
    }

    // ── Escada de coleta (feature 004, RF-07), só Super Admin ───────────────
    if (cfg.super && cfg.urls.coleta) montarEscada({ raiz, barra: mais, url: cfg.urls.coleta, pedir, criar, botao, rede: carregarRede, equipamento });

    // Os hosts da rede inteira, para quem escolhe host pelo nome: a conversa e o "Criar mapa", que mostra também o estado de cada um.
    const todosOsHosts = (ler = carregarNomes) => ler().then(() => ((geral || topo || {}).nos || []).filter((n) => n.tipo === 'host')
        .map((n) => ({ id: n.id.replace('host:', ''), nome: n.nome, ip: n.ip || '' })));

    // ── Criar mapa escolhendo os hosts (feature 010), só Super Admin ────────
    let criarMapa = null;
    /** Abre o mapa quando a lista chegar, se a pessoa não foi para outra visão enquanto isso nem está em um dos campos: vale a escolha dela. */
    const abrirSeFicou = (id) => {
        const visao = () => [ver.mapa, ver.host, ver.saltos].join(), era = visao();
        return buscarMapas().then(() => { if (visao() === era && ![seletor, busca].includes(document.activeElement)) abrirMapa(id); });
    };
    if (cfg.criar_mapa && cfg.urls.mesa) {
        criarMapa = montarCriarMapa({
            raiz, barra: mais, cfg, pedir, criar, botao, todos: () => todosOsHosts(carregarRede), equipamento,
            lerTags: () => pedir(cfg.urls.dados, { recurso: 'tags' }),
            // Só o mapa que uma pessoa criou aqui pode ser editado aqui.
            aberto: () => (ver.host ? null : mapas.find((m) => m.id === ver.mapa && m.origem === 'manual')) || null,
            salvo: abrirSeFicou,
            apagado: () => abrirSeFicou('todos'),
        });
    }

    // ── Posição padrão e cópia de segurança (feature 018), só Super Admin ───
    if (cfg.super && cfg.urls.guardar) {
        guardar = montarGuardar({
            raiz, barra: dePosicao, cfg, pedir, criar, botao,
            // Com os lugares de agora: a janela fica aberta por cima, e o desenho pode mudar embaixo dela.
            aberto: () => (ver.host || agrupado || !topo || !topo.nos.length ? null : {
                id: ver.mapa, nome: (mapas.find((m) => m.id === ver.mapa) || { nome: ver.mapa }).nome, padrao, lugares: posicoes(cy) }),
            salvo: (mapa, novo) => {
                if (mapa !== ver.mapa || ver.host || !topo) return;   // já foi para outra visão: lá, o padrão vem na leitura
                topo.padrao = padrao = novo;
                voltar.hidden = !novo;
                if (novo && JSON.stringify(novo.lugares) === JSON.stringify(posicoes(cy))) {   // quem salvou já está com o desenho nele
                    seguidos.set(mapa, novo.em);
                    salvarPosicoes();
                }
                atualizar();   // a leitura que estava a caminho ainda traria o padrão de antes
            },
            restaurada: atualizar,
        });
        mais.appendChild(guardar.copia);
    }

    // ── Mesa de investigação (feature 006) ──────────────────────────────────
    // O cartão da mesa acende a linha dele no mapa (RF-07), sem ir ao agente;
    // depois de uma decisão, o mapa busca os dados de novo.
    function realcar() {
        cy.elements('.tv-realce').removeClass('tv-realce');
        const linha = cy.getElementById(acesa || '');
        linha.addClass('tv-realce');
    }
    document.addEventListener('tv:realcar', (ev) => {
        acesa = (ev.detail && ev.detail.id) || null;
        realcar();
    });
    document.addEventListener('tv:mesa-decidiu', atualizar);
    // O que o pacote da mesa usa do mapa: ela só conhece a ligação pelo id, e a desenha pela mesma função (006, catalogo.md, seção 7).
    window.TVMapa = {
        rede: carregarRede,
        desenhar: (l, pontas) => {
            const { a, b } = ligacaoEm(topo, l.id) || ligacaoEm(geral, l.id) || {};
            return desenhar(l, [{ ...pontas[0], id: a }, { ...pontas[1], id: b }]);
        },
        icone: (id) => equipamento(id).icone,
        /** O traço entre dois nós, ou null. Entre as várias dos mesmos dois, a que caiu. */
        traco: (a, b) => {
            const entre = ((leituraCom((t) => [a, b].every((id) => t.nos.some((n) => n.id === id))) || { ligacoes: [] }).ligacoes)
                .filter((l) => (l.a === a && l.b === b) || (l.a === b && l.b === a));
            const t = entre.length ? tracoDa(entre.find((l) => l.estado === 'queda') || entre[0], cores) : null;
            return t && { ...t, corNaFaixa: naFaixa(t.cor, cores, FAIXA[tema]) };
        },
    };
    ligarMesa(cfg, trabalho);

    // ── Conversa no mapa (feature 009), para todos ──────────────────────────
    // O painel fica no lugar do dossiê simples: ao abrir, fecha o que estiver aberto e leva a ligação dele como assunto.
    let conversa = null;
    if (cfg.urls.conversa) {
        conversa = montarConversa({
            raiz, barra: trabalho, corpo, cfg, cy, pedir, criar, botao, atualizar, hosts: todosOsHosts, redesenhar,
            nome: (id) => ((topo && topo.nos.find((n) => n.id === id)) || { nome: id }).nome, pintarEquipamento, desenhar, equipamento,
            // Fora do mapa aberto, só da rede inteira que não envelheceu: quem a mostra já pode saber coisa mais nova.
            ligacao: (id) => ligacaoEm(topo, id) || (redeEmDia() ? ligacaoEm(geral, id) : undefined),
            dossie: () => {
                const id = aberta;
                aberta = null;
                pintarDossie();
                return id;
            },
        });
    }

    mais.appendChild(cobertura);
    campoSaltos.hidden = !ver.host;
    medir();
    pintarFiltro();
    pintarSeletor();
    atualizar();
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
else iniciar();
