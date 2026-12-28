// SPDX-License-Identifier: AGPL-3.0-or-later
// Conversa no mapa (feature 009): o painel ao lado do mapa, por texto e por voz, e o rascunho desenhado como uma camada
// à parte. A pessoa diz o que está errado; a IA, ou ela mesma pelos botões, monta a correção no rascunho; o mapa de
// todos só muda com o Confirmar. Tudo aqui funciona com a IA desligada.
//
// O pedido vai por urls.conversa, e a resposta é sempre o estado: _reversa_forward/009-conversa-no-mapa/roadmap.md,
// seções 5.2, 5.4 e 5.5. Texto da rede ou da IA é dado, nunca instrução: entra por textContent (RD-27). A linha de
// aviso diz o detalhe do portão, que é frase fixa (RD-26), ou, na falta dele, uma frase fixa desta tela; nada do que a
// pessoa escreveu volta nela, e a página não escreve no console.
import { abreviar } from './portas.js';
import { copiar } from './escada.js';
import { PAPEIS, TECNOLOGIAS, tipoDa } from './tipos.js';

export const MAX_FALA = 3000;   // o que o portão aceita em uma fala: é o que cabe em dois minutos falando
const MAX_VOZ_S = 120, LIMITE = 'Chegou ao limite de 2 minutos.', FECHOU = 'O painel fechou no meio da fala.';
const PRAZO_VOZ_MS = 120000;   // transcrever dois minutos de fala em CPU demora mais que os outros pedidos da página
const MAX_TRECHO = 180;   // em letras de prosa: a voz de rede do Chrome cala perto de 15 s, e isto se lê em uns 12
const PRAZO_LER_MS = 30000;   // a voz que passa disto sem dar sinal calou no meio
const RAPIDO = 3000, LENTO = 30000;
const FOLGA_MS = 1500;   // o Confirmar espera isto depois que um item entra no rascunho, ou muda
const VOZ_ACEITA = 'tv-voz';   // no localStorage: a pessoa já leu o aviso da voz do navegador (D-11). O da voz do servidor não pede aceite
const COM_ASSUNTO = ['estado', 'dizer'], COM_DESDE = COM_ASSUNTO.concat('acao', 'confirmar', 'descartar');
const QUEM = new Map([['pessoa', 'Você'], ['ia', 'IA'], ['agente', 'Agente']]);
const SEM_IA = new Map([
    ['nenhum', 'A conversa por texto pede uma IA configurada no agente. Os botões funcionam sem ela.'],
    ['indisponivel', 'A IA não respondeu agora. Os botões funcionam sem ela.'],
    ['limite', 'A IA chegou ao limite de uso de hoje. Os botões funcionam sem ela.'],
]);
const TENTA = ' A página tenta de novo sozinha.';
// Código do portão ou do agente → o que a linha de aviso diz quando o PHP não manda o `detalhe`. O que não está aqui é a última frase.
const ERRO = new Map([
    ['proibido', 'O seu perfil no Zabbix não pode fazer isso.'],
    ['pedido_invalido', 'O agente recusou o pedido.'],
    ['sem_dados', 'O agente ainda não completou a primeira leitura.' + TENTA],
    ['nao_configurado', 'O agente ainda não foi configurado.'],
    ['agente_fora', 'O agente não respondeu.' + TENTA],
    ['nao_encontrado', 'Este agente ainda não tem a conversa. Atualize o agente.'],
    ['sem_resposta', 'O Zabbix não respondeu. Se a sessão expirou, recarregue a página.'],
    ['', 'A conversa falhou agora.' + TENTA],
]);
// O endereço que manda o token aberto pela rede (013, D-31). O da própria máquina não sai dela: é o do túnel SSH.
const SEM_TLS = /^http:\/\/(?!(?:localhost|127\.0\.0\.1|\[::1\])(?:[:/]|$))/i;
const ESPERA = 'Esperando o navegador liberar o microfone…';
const NAO_DEU = 'Não deu certo agora. Tente de novo.';   // no bloco do agente: a linha de aviso pode estar fora da vista
const ERRO_DE_VOZ = new Map([
    ['not-allowed', 'O navegador não liberou o microfone. Fora de https ele não libera.'],
    ['service-not-allowed', 'O navegador não liberou o microfone. Fora de https ele não libera.'],
    ['NotAllowedError', 'O navegador não liberou o microfone. Fora de https ele não libera.'],
    ['NotFoundError', 'O navegador não achou nenhum microfone.'],
    ['NotReadableError', 'O microfone não abriu. Outro programa pode estar com ele.'],
    ['no-speech', 'Não ouvi nenhuma fala.'],
    ['language-not-supported', 'Este navegador não reconhece português.'],
    ['', 'A voz falhou agora. O texto continua funcionando.'],
]);
const NOME_DO_TIPO = new Map([...PAPEIS, ...TECNOLOGIAS]);   // nenhuma chave se repete nas duas
const DIA_E_HORA = { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }, HORA = { hour: '2-digit', minute: '2-digit' };
const DIA = { day: '2-digit', month: '2-digit', year: 'numeric' };
const quando = (em, formato) => (Number(em) ? new Date(em * 1000).toLocaleString('pt-BR', formato || DIA_E_HORA) : '');

/**
 * Os agentes que a pessoa liga ao mapa por MCP (feature 012), com o plano que ela já tem neles: o nome, onde colar e o texto
 * pronto. As chaves são as do portão e as do agente do mapa. `outro` leva a forma que mais clientes MCP aceitam. No terminal, o
 * endereço vai entre aspas: sem elas o zsh tropeça nos colchetes de um IPv6. O portão já conferiu os caracteres dele e do token.
 */
const emJson = (campo, valor) => JSON.stringify({ mcpServers: { 'topologia-viva': Object.assign(campo, valor) } }, null, 2);
export const AGENTES = new Map([
    ['claude', { nome: 'Claude Code', onde: 'Cole no terminal e abra uma conversa nova no Claude Code. Se ele disser que topologia-viva já existe, '
        + 'rode antes: claude mcp remove --scope user topologia-viva',
    texto: (url, token) => `claude mcp add --transport http --scope user topologia-viva "${url}" --header "Authorization: Bearer ${token}"` }],
    ['codex', { nome: 'Codex', onde: 'Cole no fim do arquivo ~/.codex/config.toml, no lugar do bloco topologia-viva se já houver um, e abra o Codex de novo.',
        texto: (url, token) => `[mcp_servers.topologia-viva]\nurl = "${url}"\nhttp_headers = { "Authorization" = "Bearer ${token}" }` }],
    ['opencode', { nome: 'OpenCode', onde: 'Cole no terminal e abra o OpenCode de novo.',
        texto: (url, token) => `opencode mcp add topologia-viva --url "${url}" --header "Authorization=Bearer ${token}"` }],
    ['gemini', { nome: 'Gemini CLI', onde: 'Cole no terminal e abra o Gemini de novo.',
        texto: (url, token) => `gemini mcp add --transport http --scope user topologia-viva "${url}" --header "Authorization: Bearer ${token}"` }],
    ['antigravity', { nome: 'Antigravity', onde: 'Cole no arquivo ~/.gemini/config/mcp_config.json. Se já houver outros servidores nele, ponha só o topologia-viva junto deles.',
        texto: (url, token) => emJson({ serverUrl: url }, { headers: { Authorization: 'Bearer ' + token } }) }],
    ['outro', { nome: 'Outro agente', onde: 'Cole na configuração de MCP do seu agente. Se ela pedir campo por campo, use o endereço e o token.',
        texto: (url, token) => emJson({ type: 'http', url }, { headers: { Authorization: 'Bearer ' + token } }) }],
]);

/**
 * O pedido de 5.2, só com os campos que o contrato dá ao tipo. `desde` é o `n` da última mensagem que a página tem;
 * `assunto`, o que está no painel, vai como { ligacao }, { host: hostid } ou null.
 */
export function montarPedido(tipo, campos, desde, assunto) {
    const pedido = Object.assign({ tipo }, campos);
    if (COM_ASSUNTO.includes(tipo)) {
        pedido.assunto = !assunto ? null : (assunto.ligacao ? { ligacao: assunto.ligacao } : { host: assunto.host.replace('host:', '') });
    }
    if (COM_DESDE.includes(tipo)) pedido.desde = desde || 0;
    return pedido;
}

/**
 * A resposta como estado, com as listas no lugar. `null` se não é um: recusa do portão, sessão expirada ou resposta torta.
 * Item e marca que não são objeto saem, e `sai` e `entra` são sempre listas: quem pinta e quem desenha a camada, que
 * roda dentro da leitura do mapa, não conferem de novo.
 */
export function lerEstado(r) {
    if (!r || typeof r !== 'object' || r.erro || !Array.isArray(r.mensagens)) return null;
    const lista = (x) => (Array.isArray(x) ? x : []);
    const objetos = (x) => lista(x).filter((o) => o && typeof o === 'object');
    return Object.assign({}, r, {
        rascunho: objetos(r.rascunho).map((item) => Object.assign({}, item, { sai: lista(item.sai), entra: objetos(item.entra) })),
        marcas: objetos(r.marcas),
    });
}

/**
 * A frase da linha de aviso. O PHP manda a dele no `detalhe` (ClienteAgente::falha), e é ela que vale, uma vez só; a
 * desta tela fica para quando ele não vem. `nao_encontrado` é a exceção: de lá vem só "Não encontrado.", e aqui se
 * sabe que é o agente sem a rota da conversa.
 */
export function fraseDoErro(r) {
    const codigo = (r && r.erro) || '', detalhe = r && typeof r.detalhe === 'string' ? r.detalhe : '';
    if (!detalhe || codigo === 'nao_encontrado') return ERRO.get(codigo) || ERRO.get('');
    return detalhe + (codigo === 'sem_dados' || codigo === 'agente_fora' ? TENTA : '');
}

/**
 * O que muda de um estado para o seguinte: as mensagens que a página ainda não tem (`ultima` é o `n` da última na tela)
 * e se o mapa tem de ser buscado de novo, porque `versao`, o número da última linha do diário, é outro.
 */
export function novidades(antes, estado, ultima) {
    return { mensagens: estado.mensagens.filter((m) => m.n > ultima), mapa: !!antes && antes.versao !== estado.versao };
}

/** O intervalo da consulta (D-08): 3 s com o painel aberto, ou com rascunho, marca ou IA pensando; 30 s no resto do tempo e depois de uma falha. */
export function ritmo(aberto, estado, falhou) {
    const vivo = aberto || (estado && (estado.rascunho.length || estado.marcas.length || estado.pensando));
    return vivo && !falhou ? RAPIDO : LENTO;
}

/**
 * O que o estado pede ao desenho (5.5). `noMapa(id)` diz se o nó está desenhado: a aresta provisória só existe entre
 * dois que estão. Devolve { sai: as ligações que deixam o mapa, define: as ligações e os hosts que mudam de tipo (013), marcas:
 * [id, rótulo] do que outra pessoa está editando, ligação ou host, novas: as arestas provisórias, prontas para o Cytoscape }.
 */
export function camada(estado, noMapa) {
    const sai = new Set(), define = new Set(), marcas = new Map(), novas = [];
    const nova = (id, classe, x, rotulo) => {
        if (!noMapa(x.a) || !noMapa(x.b)) return;
        // Os mesmos dados de uma ligação. O dado `rascunho` a deixa fora do arranjo, dos bairros e do filtro.
        novas.push({ group: 'edges', classes: classe, data: {
            id, source: x.a, target: x.b, a: x.a, b: x.b, porta_a: x.porta_a || null, porta_b: x.porta_b || null,
            rascunho: true, tipo: tipoDa({ camada: x.camada || 'fisica' }), rotulo,
        } });
    };
    (estado.rascunho || []).forEach((item, k) => {
        (item.sai || []).forEach((id) => sai.add(id));
        if (item.alvo) define.add(String(item.alvo));
        (item.entra || []).forEach((x, i) => {
            const pontas = [x.porta_a, x.porta_b];
            nova('rascunho|' + k + '|' + i, 'tv-entra', x, pontas.some(Boolean) ? pontas.map((p) => (p ? abreviar(String(p)) : '?')).join(' ↔ ') : '');
        });
    });
    (estado.marcas || []).forEach((m, i) => {
        const id = m.ligacao || m.host;
        if (!id) nova('rascunho|marca|' + i, 'tv-marca', m, 'em edição: ' + m.nome);
        else marcas.set(id, marcas.has(id) ? marcas.get(id) + ', ' + m.nome : 'em edição: ' + m.nome);
    });
    return { sai: [...sai], define: [...define], marcas: [...marcas], novas };
}

/** O host como o agente o quer: `host:<id>`, se o texto é o nome de um só host da lista; senão o texto, que ele casa pelo nome. */
export function referencia(texto, hosts) {
    const nome = String(texto || '').trim();
    const exatos = hosts.filter((h) => h.nome === nome);
    const achados = exatos.length ? exatos : hosts.filter((h) => h.nome.toLowerCase() === nome.toLowerCase());
    return achados.length === 1 ? 'host:' + achados[0].id : nome;
}

/**
 * Os argumentos de `propor_correcao` que o formulário pede. `pontas` são as duas, na ordem a, b:
 * { fixo: id do nó que já é a ponta, ou null; host e porta: o que a pessoa escreveu }.
 * Com `ligacao`, é trocar: só vai o que foi escrito, e o resto repete a ligação antiga. Sem ela, é criar entre os dois hosts.
 * `null` quando não há o que propor: só a ligação, sem mais nada, seria tirar.
 */
export function proposta(ligacao, pontas, hosts) {
    const args = ligacao ? { ligacao } : {};
    pontas.forEach((p, i) => {
        const lado = 'ab'[i], host = String(p.host || '').trim(), porta = String(p.porta || '').trim();
        if (host) args[lado] = referencia(host, hosts);
        else if (!ligacao && p.fixo) args[lado] = p.fixo;
        if (porta) args['porta_' + lado] = porta;
    });
    return (ligacao ? Object.keys(args).length > 1 : args.a && args.b) ? args : null;
}

/** O que este navegador tem de voz: a classe do reconhecimento e a síntese, ou null. Sem a API, nada aparece e nada quebra. */
export function vozDe(janela) {
    const j = janela || {};
    return {
        Ouvido: j.SpeechRecognition || j.webkitSpeechRecognition || null,
        fala: j.speechSynthesis && j.SpeechSynthesisUtterance ? j.speechSynthesis : null,
    };
}

/** Pede o reconhecimento neste computador, se o navegador o tem para pt-BR (D-11). Promete se ficou local; sem isso, fica como está. */
export function pedirLocal(Ouvido, ouvido) {
    try {
        if (typeof Ouvido.available !== 'function') return Promise.resolve(false);
        return Promise.resolve(Ouvido.available({ langs: ['pt-BR'], processLocally: true })).then((resposta) => {
            if (resposta === 'available') ouvido.processLocally = true;
            return resposta === 'available';
        }, () => false);
    } catch (e) {
        return Promise.resolve(false);
    }
}

/** A voz que lê as respostas (D-11): pt-BR, de preferência a que fala neste computador. Sem nenhuma, o navegador escolhe pela língua. */
export function escolherVoz(vozes) {
    const br = Array.from(vozes || []).filter((v) => /^pt[-_]br$/i.test(v.lang || ''));
    return br.find((v) => v.localService) || br[0] || null;
}

/**
 * As partes que o reconhecimento já mandou, em uma frase. A que repete a anterior desde o começo e segue adiante é o palpite seguinte
 * dela, e toma o lugar: ouvindo sem parar, há navegador que guarda cada palpite como uma parte. A igual fica: "5, 5" são dois algarismos.
 */
export function juntarDito(partes) {
    return partes.map((p) => p.trim()).filter(Boolean).reduce((dito, p) => {
        const segue = dito.length && p.toLowerCase().startsWith(dito[dito.length - 1].toLowerCase() + ' ');
        return (segue ? dito.slice(0, -1) : dito).concat(p);
    }, []).join(' ');
}

/** A gravação como o servidor a quer (014, D-07): WAV PCM de 16 bits, mono. `canais` são as amostras de cada canal, de -1 a 1. */
export function montarWav(canais, taxa = 16000) {
    const n = canais[0].length, wav = new DataView(new ArrayBuffer(44 + n * 2));
    const texto = (onde, letras) => Array.from(letras).forEach((c, i) => wav.setUint8(onde + i, c.charCodeAt(0)));
    texto(0, 'RIFF');
    wav.setUint32(4, 36 + n * 2, true);
    texto(8, 'WAVEfmt ');
    wav.setUint32(16, 16, true);
    wav.setUint16(20, 1, true);   // PCM
    wav.setUint16(22, 1, true);   // um canal
    wav.setUint32(24, taxa, true);
    wav.setUint32(28, taxa * 2, true);
    wav.setUint16(32, 2, true);
    wav.setUint16(34, 16, true);
    texto(36, 'data');
    wav.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) {
        const media = canais.reduce((soma, c) => soma + c[i], 0) / canais.length, x = Math.max(-1, Math.min(1, media));
        wav.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true);
    }
    return new Uint8Array(wav.buffer);
}

/** Em base64, por partes: dois minutos são quase 4 MB, e de uma vez só estourariam a pilha. */
export function emBase64(bytes) {
    let texto = '';
    for (let i = 0; i < bytes.length; i += 0x8000) texto += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(texto);
}

// O quanto um ponto do texto serve para a leitura parar: 0, fim de frase; 1, vírgula; 2, entre palavras; 3, antes de número; 4, vírgula
// sem espaço. 1.000, 203.0.113.1 e GE0/0/1 ficam inteiros. "S.A. Beta" e "Sr. João" não acabam a frase, nem "p. ex. a porta".
function corte(antes, espaco, depois) {
    if (/[,;]/.test(espaco)) return 4;   // "100,101,102", mas também "98,7%": só na falta de outro
    if (espaco.includes('\n')) return 0;
    const sigla = /(?:^|[\s(])(?:(?:\p{L}\.)+|(?:sra?|dra?|ex)\.)$/iu.test(antes);
    if (/[.!?…]["'”’)\]]*$/.test(antes) && !sigla && !/^\p{Ll}/u.test(depois)) return 0;
    if (/[,;:–—]$/.test(antes)) return 1;
    return /^\d/.test(depois) ? 3 : 2;   // "porta 5", "GigabitEthernet 0/0/1"
}

// O tempo que a voz leva, em letras de prosa: ela diz o algarismo e o sinal por extenso ("ponto", "barra") e soletra a sigla. Medido com a
// voz Luciana, do Mac.
const peso = (texto) => texto.length + 7 * texto.replace(/\D/g, '').length + 3 * texto.replace(/[^A-Z]/g, '').length
    + 6 * texto.replace(/[\s\p{L}\d,;]/gu, '').length;

/** A resposta em trechos que a voz lê até o fim: corta no fim da frase; na falta dele, na vírgula ou no espaço. */
export function emFrases(texto) {
    const trechos = [];
    let resto = String(texto).trim();
    while (peso(resto) > MAX_TRECHO) {
        const cortes = [0, 0, 0, 0, 0], pontos = /\s+|[,;](?=\S)/g;   // o último de cada qualidade que ainda cabe
        for (let m = pontos.exec(resto); m && (peso(resto.slice(0, m.index)) <= MAX_TRECHO || !cortes.some(Boolean)); m = pontos.exec(resto)) {
            cortes[corte(resto.slice(0, m.index), m[0], resto.slice(pontos.lastIndex))] = m.index + m[0].trim().length;   // a vírgula fica com o que veio antes
        }
        const ate = cortes.find(Boolean) || resto.length;
        trechos.push(resto.slice(0, ate));
        resto = resto.slice(ate).trim();
    }
    return resto ? trechos.concat(resto) : trechos;
}

/**
 * Põe na barra o botão que abre a conversa e, no corpo, o painel dela. `pedir`, `criar` e `botao` são os do
 * principal.js. `atualizar` busca o mapa de novo; `hosts()` promete os hosts da rede, como { id, nome }; `nome(id)` dá
 * o nome de um nó do mapa; `equipamento(id)`, o ícone e o que se sabe dele; `ligacao(id)`, a ligação como o mapa a leu, que
 * `desenhar(ligacao, pontas)` desenha igual (013, RF-11); `dossie()` fecha o dossiê simples e devolve a ligação, ou o host, que estava nele;
 * `pintarEquipamento(no, onde)` é a de equipamento.js.
 * Devolve o que a página chama: `escolher(alvo)`, com o que foi clicado no mapa, `escolherHost({ id, nome })`, com o que a busca
 * achou, `desenhar()`, depois de cada leitura, `abrir(ajustar)`, que abre o painel com o que está no dossiê como assunto e, com
 * `ajustar`, vai para a lista de tipos dele, `aberta()`, `podeCorrigir()`, se a pessoa corrige, e `associar(argumentos)`, os itens de tráfego.
 */
export function montarConversa({ raiz, barra, corpo, cfg, cy, pedir, criar, botao, atualizar, hosts, nome, equipamento, ligacao, desenhar: desenharLigacao, dossie, pintarEquipamento, redesenhar = () => {} }) {
    const { Ouvido, fala } = vozDe(window);
    let aberto = false, ocupado = false, falhou = false;
    let estado = null;               // o último estado bom
    let ultima = 0;                  // `n` da última mensagem na tela
    let assunto = null;              // { ligacao | host, pontas: [{ id, nome, porta }] }
    let portas = {};                 // as interfaces de cada host do assunto, para as listas do formulário
    let tipagem = {};                // o tipo do assunto hoje e os que uma pessoa pode dar a ele (013, RD-36)
    let vista = null;                // a ligação do assunto como o mapa a leu por último: ele pode ser trocado, e o assunto fica
    let campos = [], propor = null;  // o formulário de correção: uma ponta por item, e o botão dele
    let relogio = null, fila = Promise.resolve();
    let folga = null, segura = false;   // RF-06: o rascunho acabou de mudar sem a pessoa pedir
    let desenhada = '', vistoAssunto = '', vistoRascunho = '[]', vistasPortas = '', vistaTipagem = '', vistosAcessos = '', vistosDeOutros = '';
    let aAjustar = false;            // abriram o painel para dizer o tipo: o foco vai para a lista quando ela chegar
    let aLer = false;                // a última leitura das correções falhou: pedir de novo
    let ouvindo = null;              // o reconhecimento de voz do navegador em curso
    let gravacao = null;             // a gravação para a voz do servidor: { fase: gravando, transcrevendo ou falhou, corrente, fita, pedacos, audio, corte, aviso, havia }
    let cronometro = null;           // o relógio de quem está falando
    let leitura = [], lendo = null, vigia = null;   // "Ler as respostas": os trechos à espera, o que está sendo dito e o prazo dele
    let longa = false;               // a linha da voz está dizendo que a fala passou do limite
    let aceitouVoz = false;
    try {
        aceitouVoz = localStorage.getItem(VOZ_ACEITA) === '1';
    } catch (e) {
        // Sem armazenamento, o aviso da voz volta a cada página.
    }

    const juntar = (dono, filhos) => {
        filhos.forEach((e) => dono.appendChild(e));
        return dono;
    };
    const rotulo = (texto, controle) => juntar(criar('label', 'tv-campo'), [criar('span', '', texto), controle]);
    const comRotulo = (b, texto) => {
        b.setAttribute('aria-label', texto);
        return b;
    };

    // ── Tela ────────────────────────────────────────────────────────────────
    const painel = criar('aside', 'tv-conversa');
    painel.id = 'tv-conversa';
    painel.setAttribute('aria-label', 'Conversa sobre o mapa');
    painel.hidden = true;
    const aviso = criar('p', 'tv-conversa-aviso');
    aviso.setAttribute('role', 'status');
    aviso.hidden = true;

    const quadro = criar('div');   // o assunto e os botões dele: refeito quando ele muda
    const cartao = criar('div', 'tv-cartao');   // o desenho do assunto: refeito também a cada leitura do mapa
    // Dizer o que o host ou a ligação é: a lista e o botão, sem IA. O botão existe porque a seta do teclado, na lista, proporia a cada passo.
    const tipo = criar('select');
    tipo.addEventListener('change', () => { define.disabled = !tipo.value; });
    const define = botao('tv-botao', 'Definir tipo', () => pedirJa('acao', {
        nome: 'definir_tipo', argumentos: Object.assign(assunto.ligacao ? { ligacao: assunto.ligacao } : { host: assunto.host }, { tipo: tipo.value }),
    }));
    const tipoDeHoje = criar('span'), escolha = juntar(criar('div', 'tv-acoes tv-conectar tv-tipagem'), [juntar(criar('label', 'tv-campo'), [tipoDeHoje, tipo]), define]);
    escolha.hidden = true;
    const formulario = criar('form', 'tv-corrigir');
    formulario.hidden = true;
    const saida = criar('p', 'tv-saida');
    saida.setAttribute('role', 'status');
    const doHost = criar('div', 'tv-equipamento');   // o painel do host que é o assunto (013, D-21)
    doHost.hidden = true;
    const largar = comRotulo(botao('tv-botao tv-leve', 'Largar', () => assuntar(null)), 'Largar o assunto');
    const blocoAssunto = juntar(criar('section', 'tv-bloco'), [juntar(criar('div', 'tv-assunto'), [criar('h3', '', 'Assunto'), largar]), quadro, escolha, formulario, doHost]);

    const falas = criar('div', 'tv-falas');
    falas.setAttribute('role', 'log');
    falas.setAttribute('aria-live', 'polite');
    falas.setAttribute('aria-label', 'Mensagens');
    // Quem está no fim da lista continua nele quando ela encolhe: o rascunho e o assunto tomam a altura dela.
    let noFim = true, altura = falas.clientHeight;
    falas.addEventListener('scroll', () => {
        if (falas.clientHeight === altura) noFim = falas.scrollHeight - falas.scrollTop - altura < 40;   // com outra altura, não foi a pessoa
    });
    const irAoFim = () => { if (noFim) falas.scrollTop = falas.scrollHeight; };
    if (window.ResizeObserver) {
        new window.ResizeObserver(() => {
            altura = falas.clientHeight;
            irAoFim();
        }).observe(falas);
    }
    const pensando = criar('p', 'tv-pensando', 'A IA está pensando…');
    pensando.setAttribute('role', 'status');
    pensando.hidden = true;

    const itens = criar('ul');
    const confirma = botao('tv-botao', 'Confirmar', () => pedirJa('confirmar', { edicao: Number(estado && estado.edicao) || 0 }));
    const contaDoRascunho = criar('span', 'tv-conta');
    const rascunho = juntar(criar('section', 'tv-rascunho'), [
        juntar(criar('h3', '', 'Rascunho'), [contaDoRascunho]), criar('p', 'tv-nota', 'O mapa de todos só muda depois do Confirmar. Só aparece aqui o efeito no que você enxerga.'), itens,
        juntar(criar('div', 'tv-acoes'), [confirma, botao('tv-botao', 'Descartar', () => pedirJa('descartar'))]),
    ]);
    rascunho.hidden = true;

    const campo = criar('textarea');
    campo.rows = 2;
    campo.placeholder = 'Diga o que está errado no mapa';
    campo.setAttribute('aria-label', 'Mensagem');
    campo.setAttribute('aria-describedby', 'tv-conversa-nota');
    const nota = criar('p', 'tv-nota');
    nota.id = 'tv-conversa-nota';
    nota.hidden = true;
    const envia = botao('tv-botao tv-enviar', 'Enviar', () => dizer());

    // Voz: a do servidor (014, D-05), se ele a tem e este navegador grava; senão a do navegador (D-11). Desligada até a pessoa apertar.
    // O navegador só dá `mediaDevices` em https ou na própria máquina.
    const grava = !!(window.MediaRecorder && window.OfflineAudioContext && window.navigator.mediaDevices);
    const vozNoServidor = () => (grava && estado && ['pronta', 'preparando'].includes(estado.voz) ? estado.voz : '');
    const microfone = botao('tv-botao tv-microfone', 'Falar', (ev) => { if (ev.detail < 2) ouvir(); });   // o clique duplo pararia a fala que ele mesmo começou
    microfone.addEventListener('keydown', (ev) => { if (ev.repeat && (ev.key === 'Enter' || ev.key === ' ')) ev.preventDefault(); });   // e a tecla segura também
    const descarta = comRotulo(botao('tv-botao', 'Descartar', () => descartarFala()), 'Descartar a fala');
    // A falha da voz tem linha própria, junto do microfone: a linha de aviso é dos pedidos, e a consulta seguinte a apaga.
    const saidaVoz = criar('p', 'tv-saida');
    saidaVoz.setAttribute('role', 'status');
    const tempo = criar('p', 'tv-tempo');   // muda a cada segundo: `timer` não é lido em voz alta a cada mudança
    tempo.setAttribute('role', 'timer');
    tempo.hidden = true;
    const notaVoz = criar('p', 'tv-nota');
    let avisoVoz = null, usarVoz = null, ler = null;
    if (Ouvido) {
        usarVoz = botao('tv-botao', 'Usar voz', () => {
            aceitouVoz = true;
            avisoVoz.hidden = true;
            try {
                localStorage.setItem(VOZ_ACEITA, '1');
            } catch (e) {
                // Sem armazenamento, o aceite vale até a página fechar.
            }
            microfone.focus();
            ouvir();
        });
        avisoVoz = juntar(criar('div', 'tv-voz-aviso'), [
            criar('p', '', 'A voz usa o reconhecimento do seu navegador. O áudio pode ir para o serviço de voz do fabricante dele. O agente não recebe áudio.'),
            juntar(criar('div', 'tv-acoes'), [usarVoz, botao('tv-botao', 'Agora não', () => {
                avisoVoz.hidden = true;
                microfone.focus();
            })]),
        ]);
        avisoVoz.hidden = true;
    }
    if (fala) {
        ler = criar('input');
        ler.type = 'checkbox';
        // Ligada, já pede as vozes: há navegador que só as carrega no primeiro pedido, e a local tem de estar lá na hora de falar.
        ler.addEventListener('change', () => (ler.checked ? fala.getVoices() : calar()));
    }
    // O tempo e o recado crescem acima dos botões: o que para a fala fica debaixo do ponteiro que a começou.
    const blocoFala = juntar(criar('div', 'tv-bloco tv-fala-nova'), [avisoVoz, campo, tempo, saidaVoz, juntar(criar('div', 'tv-acoes'), [
        microfone, descarta, ler && juntar(criar('label', 'tv-caixa'), [ler, criar('span', '', 'Ler as respostas')]), envia,
    ].filter(Boolean)), notaVoz].filter(Boolean));

    const feitas = criar('ul', 'tv-correcoes');
    const correcoes = juntar(criar('details', 'tv-bloco'), [
        criar('summary', '', 'Correções'), criar('p', 'tv-nota', 'Desfazer entra no rascunho. Quem aplica é o Confirmar.'), feitas,
    ]);
    // O agente que a pessoa já usa (feature 012): os que estão conectados, a escolha de um e, só depois de gerar, o que colar nele.
    const conectados = criar('ul', 'tv-correcoes'), chave = criar('div'), troca = criar('p', 'tv-nota');
    const saidaMcp = criar('p', 'tv-saida');
    saidaMcp.setAttribute('role', 'status');
    const qual = criar('select');
    AGENTES.forEach((a, k) => { qual.appendChild(criar('option', '', a.nome)).value = k; });
    qual.addEventListener('change', () => { esquecerAcesso(); pintarAcessos(); });
    const acesso = juntar(criar('details', 'tv-bloco'), [
        criar('summary', '', 'Conectar o meu agente (MCP)'),
        criar('p', 'tv-nota', 'Converse sobre este mapa no agente que você já usa, com o plano que você já tem: não precisa de chave de API. '
            + 'O que ele propõe cai no seu rascunho e espera o seu Confirmar.'),
        conectados,
        juntar(criar('div', 'tv-acoes tv-conectar'), [rotulo('Agente', qual), botao('tv-botao', 'Gerar acesso', () => pedirJa('abrir_mcp', { agente: qual.value }).then((r) => {
            if (!r || !r.mcp) saidaMcp.textContent = NAO_DEU;
        }))]),
        troca, chave, saidaMcp,
    ]);
    // Só o Super Admin recebe a lista (013, RF-20).
    const deOutros = criar('ul', 'tv-correcoes'), saidaDeOutros = criar('p', 'tv-saida'), tituloDeOutros = criar('summary', '', 'Acessos de outras pessoas');
    saidaDeOutros.setAttribute('role', 'status');
    const acessoDeOutros = juntar(criar('details', 'tv-bloco'), [
        tituloDeOutros,
        criar('p', 'tv-nota', 'Os agentes que leem o mapa em nome de outras pessoas. Encerrar corta na hora, mas a pessoa pode gerar outro. '
            + 'Para impedir, tire-a do grupo que corrige. Um Super Admin sempre pode gerar.'),
        deOutros, saidaDeOutros,
    ]);
    correcoes.hidden = acesso.hidden = acessoDeOutros.hidden = true;   // só para quem pode corrigir: o primeiro estado diz

    // O bloco que se abre pode estar abaixo da dobra do painel.
    [correcoes, acesso, acessoDeOutros].forEach((b) => b.addEventListener('toggle', () => { if (b.open) b.scrollIntoView({ block: 'nearest' }); }));

    juntar(painel, [
        juntar(criar('div', 'tv-conversa-topo'), [
            criar('h2', '', 'Conversa'), botao('tv-botao tv-leve', 'Limpar conversa', () => pedirJa('nova')),
            comRotulo(botao('tv-fechar', '×', () => fechar()), 'Fechar a conversa'),
        ]),
        aviso, blocoAssunto, falas, pensando, rascunho, nota, blocoFala, correcoes, acesso, acessoDeOutros,
    ]);
    corpo.appendChild(painel);
    const abrir = botao('tv-botao tv-abrir-conversa', 'Conversa', () => (aberto ? fechar() : abrirPainel(false)));
    abrir.setAttribute('aria-expanded', 'false');
    abrir.setAttribute('aria-controls', painel.id);
    barra.appendChild(abrir);

    function avisar(texto) {
        aviso.textContent = texto || '';
        aviso.hidden = !texto;
    }

    // ── Rede ────────────────────────────────────────────────────────────────
    // Um pedido por vez, na ordem em que foram feitos. O `desde` e o assunto são os da hora em que o pedido sai; com o
    // painel fechado o assunto não vai, porque ninguém está olhando as interfaces dele.
    // Promete o estado, ou null se a resposta não foi um.
    function mandar(tipo, dados) {
        fila = fila.then(() => {
            clearTimeout(relogio);
            const pedido = montarPedido(tipo, dados, ultima, aberto ? assunto : null);
            const corpoPost = new URLSearchParams({ corpo: JSON.stringify(pedido), nt_csrf: (cfg.csrf || {}).conversa || '' });
            return pedir(cfg.urls.conversa, null, { method: 'POST', body: corpoPost }).then((r) => receber(r, pedido));
        }).catch(() => {
            // Erro nosso ao desenhar uma resposta não pode parar a consulta.
            falhou = true;
            avisar(ERRO.get(''));
            return null;
        }).then((r) => {
            agendar();
            return r;
        });
        return fila;
    }

    // O que a pessoa pede por botão: um de cada vez, para o clique repetido não virar dois pedidos.
    function pedirJa(tipo, dados) {
        if (ocupado) return Promise.resolve(null);
        ocupar(true);
        return mandar(tipo, dados).then((r) => {
            ocupar(false);
            return r;
        });
    }

    function ocupar(sim) {
        ocupado = sim;
        painel.setAttribute('aria-busy', String(sim));
        painel.classList.toggle('tv-ocupada', sim);
    }

    // D-08: a aba escondida não consulta; ao voltar, pergunta na hora.
    const consultar = () => mandar('estado');
    function agendar() {
        clearTimeout(relogio);
        if (!document.hidden) relogio = setTimeout(consultar, ritmo(aberto, estado, falhou));
    }
    document.addEventListener('visibilitychange', () => (document.hidden ? clearTimeout(relogio) : consultar()));

    function recomecar() {
        falas.textContent = '';
        ultima = 0;
    }

    function receber(r, pedido) {
        const novo = lerEstado(r);
        falhou = !novo;
        if (!novo) {
            avisar(fraseDoErro(r));
            return null;
        }
        avisar('');
        if (pedido.tipo === 'nova') recomecar();
        const muda = novidades(estado, novo, ultima);
        // O agente guarda a conversa na memória (D-07). Se ele reiniciou, a contagem das mensagens recomeça, e a fala ou
        // o resultado do botão não passam do `desde`: a lista da tela recomeça com a dele. Depois de uma fala, a resposta
        // do agente pode passar sem ela: quem denuncia o reinício é a falta da fala da pessoa.
        // ponytail: o reinício só é percebido pela contagem, ao falar ou apertar um botão. Se pesar, o estado passa a
        // trazer um identificador da conversa, que muda no reinício.
        const veio = pedido.tipo === 'dizer' ? muda.mensagens.some((m) => m.de === 'pessoa') : muda.mensagens.length > 0;
        if (!veio && ultima && (pedido.tipo === 'dizer' || pedido.tipo === 'acao')) {
            recomecar();
            consultar();
            muda.mensagens = [];   // o que veio é o fim da conversa nova: a consulta a traz inteira, na ordem
        }
        // RF-06: o item da IA ou de um cliente MCP pode surgir debaixo do clique, já com a edição nova, na resposta que for: a da
        // consulta, a de outro botão ou a da recusa do próprio Confirmar. O Confirmar espera um instante a cada item que entra
        // ou muda, para ela ler. Também o que ela mesma pediu: a resposta não diz de quem é o item, e o pedido dela nem sempre
        // traz um (o agente recusa, ou troca no lugar o que já estava). Item tirado não conta.
        const naTela = new Set((estado ? estado.rascunho : []).map((item) => JSON.stringify(item)));
        if (novo.rascunho.some((item) => !naTela.has(JSON.stringify(item)))) {
            clearTimeout(folga);
            segura = true;
            folga = setTimeout(() => { segura = false; pintar(); }, FOLGA_MS);
        }
        estado = novo;
        // As interfaces só vêm na resposta ao pedido que levou o assunto: as dos outros pedidos não as apagam.
        if ('assunto' in pedido) {
            portas = (novo.assunto && novo.assunto.portas) || {};
            tipagem = novo.assunto || {};
        }
        pintarFalas(muda.mensagens);
        if (Array.isArray(novo.correcoes)) pintarCorrecoes(novo.correcoes);
        // Só na resposta de quem pediu, que é a que o portão confere, e com o bloco à vista: o token não espera em painel fechado.
        if (pedido.tipo === 'abrir_mcp' && aberto && acesso.open && novo.mcp && novo.mcp.token) pintarAcesso(novo.mcp);
        pintar();
        desenhar();
        if (muda.mapa) atualizar();
        // O diário mudou, ou a última leitura dele falhou: a lista aberta é lida de novo. Quem deixou de poder corrigir não pede.
        if (correcoes.open && !correcoes.hidden && (muda.mapa || aLer)) lerCorrecoes();
        return novo;
    }

    // ── Assunto ─────────────────────────────────────────────────────────────
    function assuntar(novo) {
        // "Essa ligação" é a do assunto de quando a pessoa falou: a frase que ainda não chegou não sai sozinha com outro.
        const de = (x) => (x ? x.ligacao || x.host : '');
        if (de(novo) !== de(assunto) && gravacao && gravacao.fase === 'transcrevendo') gravacao.aviso = gravacao.aviso || 'O assunto mudou.';
        assunto = novo;
        portas = {};
        tipagem = {};
        vista = null;
        pintar();
        desenhar();
        consultar();   // o estado pedido com o assunto traz as interfaces de cada ponta, para as listas do formulário
    }

    /** O que foi clicado no mapa vira o assunto, se o painel está aberto. Devolve se ficou com ele: aí o dossiê simples não abre. */
    function escolher(alvo) {
        if (!aberto || !alvo || !alvo.length || alvo.data('rascunho')) return false;   // a aresta provisória não é assunto
        if (alvo.isEdge()) {
            const d = alvo.data();
            assuntar({ ligacao: d.id, pontas: [[d.a, d.porta_a], [d.b, d.porta_b]].map(([id, porta]) => ({ id, nome: nome(id), porta: porta || '' })) });
            return true;
        }
        if (alvo.data('tipo') !== 'host') return false;   // segmento, proxy e servidor não são assunto (D-12)
        escolherHost({ id: alvo.id(), nome: nome(alvo.id()) });
        return true;
    }

    /** O host clicado, ou achado pela busca da barra. A busca vale também com o painel fechado, e antes de ele ser desenhado. */
    const escolherHost = (no) => assuntar({ host: no.id, pontas: [{ id: no.id, nome: no.nome, porta: '' }] });

    function pintarAssunto(pode) {
        const assinatura = JSON.stringify([assunto, pode]);
        if (assinatura === vistoAssunto) return;
        vistoAssunto = assinatura;
        const comFoco = blocoAssunto.contains(document.activeElement);
        quadro.textContent = '';
        largar.hidden = !assunto;
        formulario.hidden = true;   // o formulário era do assunto anterior
        if (!assunto) {
            quadro.appendChild(criar('p', 'tv-nota', 'Clique em uma ligação ou em um host do mapa. Ele vira o assunto da conversa.'));
        } else {
            const acoes = juntar(criar('div', 'tv-acoes'), [botao('tv-botao', 'Explicar', () => pedirJa('acao', {
                nome: 'explicar_ligacao', argumentos: assunto.ligacao ? { ligacao: assunto.ligacao } : { host: assunto.host },
            }))]);
            // D-12: as duas pontas de uma correção são hosts.
            const entreHosts = assunto.pontas.every((p) => p.id.startsWith('host:'));
            if (pode && entreHosts && assunto.ligacao) {
                acoes.appendChild(botao('tv-botao', 'Esta ligação não existe', () => pedirJa('acao', {
                    nome: 'propor_correcao', argumentos: { ligacao: assunto.ligacao },
                })));
                acoes.appendChild(botao('tv-botao', 'Corrigir…', abrirFormulario));
            } else if (pode && entreHosts) {
                acoes.appendChild(botao('tv-botao', 'Falta uma ligação…', abrirFormulario));
            }
            juntar(quadro, [cartao, acoes]);
            pintarCartao();
            if (pode && !entreHosts) quadro.appendChild(criar('p', 'tv-nota', 'Ligação com segmento, proxy ou servidor se corrige na mesa ou por tag.'));
        }
        pintarHost();
        if (comFoco) campo.focus();   // o botão que tinha o foco saiu da tela
    }

    // A ligação, ou o host, como o mapa a mostra agora.
    function pintarCartao() {
        if (!assunto) return;
        cartao.textContent = '';
        if (assunto.ligacao) {
            vista = ligacao(assunto.ligacao) || vista;
            if (vista) cartao.appendChild(desenharLigacao(vista, assunto.pontas));
            return;
        }
        const { icone, texto } = equipamento(assunto.host), imagem = criar('img', 'tv-icone');
        imagem.src = icone;
        imagem.alt = '';   // o texto diz o tipo, e o painel embaixo, o estado
        imagem.hidden = !icone;
        juntar(cartao, [juntar(criar('div', 'tv-host'), [imagem, juntar(criar('div'), [criar('strong', '', assunto.pontas[0].nome), criar('span', '', texto)])])]);
    }

    // As portas, as VLANs e as ligações do host que é o assunto: a cada assunto novo e a cada leitura do mapa.
    function pintarHost() {
        doHost.hidden = !(aberto && assunto && assunto.host);   // fechado, ninguém o lê, e ele pode pedir a vizinhança do host
        if (!doHost.hidden) pintarEquipamento(assunto.host, doHost);
    }

    // Os tipos que o agente aceita para o assunto, menos o de hoje. Ele só os manda para quem corrige, e o que não tem nome aqui é de um mais novo.
    function pintarTipagem(pode) {
        const servem = pode && assunto && Array.isArray(tipagem.tipos) ? tipagem.tipos.filter((t) => NOME_DO_TIPO.has(t) && t !== tipagem.tipo) : [];
        const assinatura = JSON.stringify([assunto && (assunto.ligacao || assunto.host), tipagem.tipo, servem]);
        if (assinatura === vistaTipagem) return;   // refazer a lista tiraria o que a pessoa está escolhendo
        vistaTipagem = assinatura;
        if (!servem.length && escolha.contains(document.activeElement)) campo.focus();
        escolha.hidden = !servem.length;
        tipoDeHoje.textContent = 'Tipo, hoje ' + (NOME_DO_TIPO.get(tipagem.tipo) || 'não informado');
        tipo.textContent = '';
        [''].concat(servem).forEach((t) => { tipo.appendChild(criar('option', '', t ? NOME_DO_TIPO.get(t) : 'Escolha…')).value = t; });
        define.disabled = true;
        if (aAjustar && servem.length) {
            aAjustar = false;
            if (document.activeElement === campo && !campo.value) tipo.focus();   // quem já foi para outro lugar fica lá
        }
    }

    // O formulário curto: em cada ponta, a porta e, para trocar o vizinho ou criar, o host.
    function abrirFormulario() {
        hosts();   // os nomes da rede inteira entram na lista do campo de host, que é a da busca da barra
        const criando = !assunto.ligacao;
        formulario.textContent = '';
        saida.textContent = '';
        campos = (criando ? [assunto.pontas[0], null] : assunto.pontas).map((p, i) => {
            const host = criar('input'), porta = criar('input'), lista = criar('datalist');
            host.type = porta.type = 'text';
            host.maxLength = 128;
            host.required = !p;
            host.setAttribute('list', 'tv-hosts');
            host.addEventListener('input', pintarPortas);
            porta.maxLength = 64;
            lista.id = 'tv-portas-' + i;
            porta.setAttribute('list', lista.id);
            const grupo = juntar(criar('fieldset'), [criar('legend', '', p ? p.nome : 'A outra ponta')]);
            if (!p) grupo.appendChild(rotulo('Host', host));
            grupo.appendChild(rotulo(p && !criando ? 'Porta, hoje ' + (p.porta || 'não identificada') : 'Porta', porta));
            if (p && !criando) grupo.appendChild(rotulo('Outro host no lugar deste', host));
            formulario.appendChild(juntar(grupo, [lista]));
            return { fixo: p ? p.id : null, host, porta, lista };
        });
        propor = criar('button', 'tv-botao', 'Propor');
        propor.type = 'submit';
        if (!criando) formulario.appendChild(criar('p', 'tv-nota', 'Em branco, fica como está.'));
        juntar(formulario, [saida, juntar(criar('div', 'tv-acoes'), [propor, botao('tv-botao', 'Cancelar', () => {
            formulario.hidden = true;
            destacar();
            campo.focus();
        })])]);
        formulario.hidden = false;
        destacar();
        vistasPortas = '';
        pintarPortas();
        (criando ? campos[1].host : campos[0].porta).focus();
    }

    // As interfaces que o agente conhece em cada ponta. Com outro host escrito, as do antigo não servem.
    function pintarPortas() {
        const listas = campos.map((c) => (c.fixo && !c.host.value.trim() && Array.isArray(portas[c.fixo]) ? portas[c.fixo] : []));
        if (JSON.stringify(listas) === vistasPortas) return;   // refazer a lista fecharia a que a pessoa está olhando
        vistasPortas = JSON.stringify(listas);
        campos.forEach((c, i) => {
            c.lista.textContent = '';
            listas[i].forEach((p) => {
                c.lista.appendChild(criar('option')).value = p;
            });
        });
    }

    formulario.addEventListener('submit', (ev) => {
        ev.preventDefault();
        if (!formulario.reportValidity()) return;
        const escrito = campos.map((c) => ({ fixo: c.fixo, host: c.host.value, porta: c.porta.value })), de = assunto;
        hosts().then((rede) => {
            if (assunto !== de) return;   // enquanto a lista de hosts não vinha, a pessoa trocou de assunto
            const argumentos = proposta(assunto.ligacao, escrito, rede);
            if (!argumentos) {
                saida.textContent = 'Diga o que muda: a porta ou o host de uma ponta.';
                return;
            }
            saida.textContent = '';
            const antes = vistoRascunho;
            pedirJa('acao', { nome: 'propor_correcao', argumentos }).then((r) => {
                // Só fecha se a proposta entrou no rascunho. A recusa do agente aparece na conversa, e o que foi escrito fica.
                if (!r || JSON.stringify(r.rascunho) === antes) return;
                formulario.hidden = true;
                destacar();
                campo.focus();
            });
        });
    });

    // ── Conversa ────────────────────────────────────────────────────────────
    function pintarFalas(novas) {
        // ponytail: a lista da tela só cresce. O agente guarda 40 mensagens; se alguém passar o dia aqui, cortar as antigas.
        novas.forEach((m) => {
            const de = QUEM.has(m.de) ? m.de : 'agente';
            falas.appendChild(juntar(criar('div', 'tv-fala tv-fala-' + de), [
                criar('span', 'tv-quem', [QUEM.get(de), quando(m.em, HORA)].filter(Boolean).join(' · ')), criar('p', '', String(m.texto)),
            ]));
            ultima = Math.max(ultima, m.n);
            if (de === 'ia') falar(m.texto);   // só com "Ler as respostas" ligada, que nasce desligada: a conversa antiga não é lida
        });
        if (novas.length) irAoFim();   // quem subiu para reler fica onde está
    }

    function dizer() {
        const texto = campo.value.trim();
        if (!texto || ocupado || (estado && estado.pensando) || passou()) return;
        campo.value = '';
        if (!ouvindo && !gravacao) saidaVoz.textContent = '';   // o recado era da frase que saiu
        pedirJa('dizer', { texto }).then((r) => {
            if (!r) campo.value = (texto + ' ' + campo.value).trim();   // não saiu: o que a pessoa disse volta para o campo, antes do que ela já escreveu depois
        });
    }
    // A fala que passa do limite não é cortada: fica inteira no campo, e a linha diz quanto sobra. Por isso o campo não tem `maxLength`.
    function passou() {
        const sobra = campo.value.trim().length - MAX_FALA;
        if (sobra > 0) saidaVoz.textContent = 'A fala passou do limite de ' + MAX_FALA.toLocaleString('pt-BR') + ' caracteres: tire ' + sobra.toLocaleString('pt-BR') + ' para enviar.';
        else if (longa) saidaVoz.textContent = '';
        longa = sobra > 0;
        return longa;
    }
    campo.addEventListener('input', () => { if (longa && campo.value.trim().length <= MAX_FALA) passou(); });
    campo.addEventListener('keydown', (ev) => {
        if (ev.key !== 'Enter' || ev.shiftKey || ev.isComposing) return;   // Shift+Enter quebra a linha
        ev.preventDefault();
        if (!ev.repeat) dizer();   // o Enter que parou a fala, ainda apertado quando o foco vem para cá, não envia o que já estava escrito
    });

    const mostrarRascunho = () => rascunho.scrollIntoView({ block: 'nearest' });
    function pintarRascunho() {
        const lista = estado ? estado.rascunho : [];
        const assinatura = JSON.stringify(lista);
        if (assinatura === vistoRascunho) return;
        const eram = JSON.parse(vistoRascunho).length;
        vistoRascunho = assinatura;
        const comFoco = rascunho.contains(document.activeElement), focado = comFoco ? document.activeElement.dataset.chave : null;
        itens.textContent = '';
        lista.forEach((item) => {
            const tirar = comRotulo(botao('tv-botao', 'Remover', () => pedirJa('descartar', { item: item.n })), 'Remover do rascunho: ' + item.texto);
            tirar.dataset.chave = String(item.n);
            const li = juntar(criar('li'), [criar('p', '', String(item.texto))]);
            // D-10: outra pessoa confirmou antes na mesma ligação. Este item não é confirmado até ser proposto de novo.
            if (item.revisar) li.appendChild(criar('p', 'tv-revisar', item.revisar.por + ' confirmou antes aqui, em ' + quando(item.revisar.em) + '. Proponha de novo para rever.'));
            itens.appendChild(juntar(li, [tirar]));
            if (tirar.dataset.chave === focado) tirar.focus();
        });
        rascunho.hidden = !lista.length;
        contaDoRascunho.textContent = String(lista.length);
        abrir.textContent = 'Conversa' + (lista.length ? ' · ' + lista.length + ' no rascunho' : '');
        if (comFoco && (rascunho.hidden || !rascunho.contains(document.activeElement))) campo.focus();
        // Em janela baixa o Confirmar ficaria abaixo da dobra. Quem está escrevendo não sai do lugar.
        if (lista.length > eram && !campo.value) mostrarRascunho();
    }

    // RF-06: o Confirmar devolve a `edicao` do rascunho que está na tela. Se a IA ou um cliente MCP pôs ou trocou item depois
    // da última consulta, o agente não aplica nada, e a resposta traz o rascunho de agora, para a pessoa ler. O que está para
    // revisão não é confirmado, e sem outro item o botão fica desligado.
    function confirmaveis() {
        return (estado ? estado.rascunho : []).filter((item) => !item.revisar).map((item) => item.n);
    }

    // Um botão principal por vez, o do passo em que a pessoa está: parar de falar, propor, confirmar o rascunho ou enviar a fala.
    function destacar() {
        const passo = falando() ? microfone : !formulario.hidden ? propor : (rascunho.hidden ? envia : confirma);
        [microfone, propor, confirma, envia].filter(Boolean).forEach((b) => b.classList.toggle('tv-primario', b === passo));
    }

    function pintar() {
        const pode = !!(estado && estado.pode_corrigir);
        pintarAssunto(pode);
        pintarTipagem(pode);
        pintarPortas();
        pintarRascunho();
        nota.textContent = (estado && SEM_IA.get(estado.ia)) || '';
        // Quem já conectou o agente dele tende a falar aqui, e aqui ele não ouve: a nota diz onde.
        const ligados = pode && Array.isArray(estado.acessos) ? estado.acessos.filter((a) => a.usado_em).map((a) => nomeDe(a.agente)) : [];
        if (pode && estado.ia === 'nenhum') {
            nota.textContent = ligados.length
                ? 'Conectado: ' + ligados.join(', ') + '. Converse na janela dele, com esta página aberta. Neste painel, por texto ou por voz, só responde uma IA do agente do mapa.'
                : nota.textContent + ' Ou converse pelo agente que você já usa: Conectar o meu agente, abaixo.';
        }
        nota.hidden = !nota.textContent;
        pensando.hidden = !(estado && estado.pensando);
        envia.disabled = !pensando.hidden;
        // Com a IA pensando, o rascunho ainda pode mudar: o Confirmar espera, como o Enviar. Fica aqui, e não em
        // pintarRascunho, que sai cedo quando a lista é a mesma.
        confirma.disabled = segura || !pensando.hidden || !confirmaveis().length;
        pintarVoz();
        correcoes.hidden = acesso.hidden = !pode;
        pintarAcessos();
        pintarDeOutros();
    }

    // ── Correções e o agente da pessoa, só para quem pode corrigir ──────────
    // A lista do diário. Se a leitura falha, a linha de aviso diz por quê, e a lista é pedida de novo no próximo estado
    // bom (em `receber`): o "Lendo…" não fica para sempre.
    function lerCorrecoes() {
        aLer = false;
        mandar('correcoes').then((r) => { aLer = !r; });
    }
    correcoes.addEventListener('toggle', () => {
        if (!correcoes.open) return;
        feitas.textContent = '';
        feitas.appendChild(criar('li', 'tv-nota', 'Lendo…'));
        lerCorrecoes();
    });

    function pintarCorrecoes(lista) {
        feitas.textContent = '';
        if (!lista.length) feitas.appendChild(criar('li', 'tv-nota', 'Nenhuma correção ainda.'));
        lista.forEach((c) => {
            const li = juntar(criar('li'), [criar('p', '', String(c.texto)), criar('p', 'tv-nota', [c.nome, quando(c.feita_em)].filter(Boolean).join(', ')
                + (c.desfeita_em ? ' · desfeita por ' + c.desfeita_nome + ', ' + quando(c.desfeita_em) : ''))]);
            // A que ainda vale pode ser desfeita. O desfazer não: refazer é propor de novo.
            if (!c.desfeita_em) {
                li.appendChild(comRotulo(botao('tv-botao', 'Desfazer', () => pedirJa('acao', { nome: 'desfazer', argumentos: { correcao: c.n } })), 'Desfazer: ' + c.texto));
            }
            feitas.appendChild(li);
        });
    }

    // Os agentes conectados. Gerar outro acesso para o mesmo desliga o que está em uso: a pessoa vê isso antes de apertar.
    let tokenNaTela = null;   // de qual acesso é o texto com o token: { agente, expira_em }
    const nomeDe = (a) => (AGENTES.get(a) || AGENTES.get('outro')).nome;
    function pintarAcessos() {
        const veio = Boolean(estado) && Array.isArray(estado.acessos), lista = veio ? estado.acessos : [];   // o agente do mapa de antes da 012 não os manda
        // O acesso do texto que está na tela acabou: a pessoa o encerrou, o Super Admin também pode, e gerar em outra aba o troca.
        if (tokenNaTela && (veio || acesso.hidden) && !lista.some((a) => a.agente === tokenNaTela.agente && a.expira_em === tokenNaTela.expira_em)) {
            const nome = nomeDe(tokenNaTela.agente);
            if (chave.contains(document.activeElement)) qual.focus();
            esquecerAcesso();
            saidaMcp.textContent = nome + ': acesso encerrado. O texto que estava aqui não vale mais.';
        }
        // Com o texto recém-gerado na tela, só depois que o agente dela o usou.
        troca.textContent = lista.some((a) => a.agente === qual.value && (a.usado_em || !chave.childNodes.length))
            ? nomeDe(qual.value) + ' já tem um acesso. Gerar outro desliga o que está em uso.' : '';
        troca.hidden = !troca.textContent;
        const assinatura = JSON.stringify(lista);
        if (assinatura === vistosAcessos) return;
        vistosAcessos = assinatura;
        listarAcessos(conectados, lista, qual, (a) => [nomeDe(a.agente)], (a) => pedirJa('fechar_mcp', { agente: a.agente }).then((r) => {
            saidaMcp.textContent = r ? nomeDe(a.agente) + ': acesso encerrado.' : NAO_DEU;
        }));
        conectados.hidden = !lista.length;
    }

    // Uma linha por acesso, com o último uso e o Encerrar. O foco fica no mesmo acesso; se ele saiu da lista, vai para `volta`.
    function listarAcessos(onde, lista, volta, titulo, encerrar) {
        const focado = onde.contains(document.activeElement) ? document.activeElement.dataset.chave : null;
        onde.textContent = '';
        lista.forEach((a) => {
            const encerra = comRotulo(botao('tv-botao', 'Encerrar', () => encerrar(a)), 'Encerrar o acesso: ' + titulo(a).join(', '));
            encerra.dataset.chave = (a.dono || '') + '|' + a.agente;
            onde.appendChild(juntar(criar('li'), [criar('p', '', titulo(a).join(' · ')), criar('p', 'tv-nota',
                (a.usado_em ? 'usado em ' + quando(a.usado_em) : 'ainda não usado') + ' · vale até ' + quando(a.expira_em, DIA)), encerra]));
            if (encerra.dataset.chave === focado) encerra.focus();
        });
        if (focado && !onde.contains(document.activeElement)) volta.focus();
    }

    // Os acessos dos agentes das outras pessoas: só o Super Admin os recebe, e encerra qualquer um.
    function pintarDeOutros() {
        const lista = estado && estado.acessos_de_outros, assinatura = JSON.stringify(lista);
        acessoDeOutros.hidden = !Array.isArray(lista);
        if (acessoDeOutros.hidden || assinatura === vistosDeOutros) return;
        vistosDeOutros = assinatura;
        const titulo = (a) => [String(a.nome), nomeDe(a.agente)];
        listarAcessos(deOutros, lista, tituloDeOutros, titulo, (a) => pedirJa('fechar_mcp', { agente: a.agente, dono: a.dono }).then((r) => {
            saidaDeOutros.textContent = r ? titulo(a).join(', ') + ': acesso encerrado.' : NAO_DEU;
        }));
        if (!lista.length) deOutros.appendChild(criar('li', 'tv-nota', 'Nenhuma outra pessoa conectou um agente.'));
    }

    // O token só vem na resposta de `abrir_mcp`: fica na tela até o bloco ou o painel fechar.
    function pintarAcesso(mcp) {
        const a = AGENTES.get(mcp.agente || qual.value) || AGENTES.get('outro'), url = String(mcp.url || ''), token = String(mcp.token);
        const copiavel = (nomeDele, valor, linhas) => {
            const c = criar(linhas ? 'textarea' : 'input');
            if (linhas) c.rows = linhas;
            else c.type = 'text';
            c.readOnly = true;
            c.value = valor;
            return juntar(criar('div', 'tv-copiavel'), [rotulo(nomeDele, c), comRotulo(botao('tv-botao', 'Copiar', () => copiar(valor, painel).then(
                () => { saidaMcp.textContent = 'Copiado.'; },
                () => { saidaMcp.textContent = 'Não deu para copiar. Selecione o texto do campo.'; }
            )), 'Copiar: ' + nomeDele)]);
        };
        chave.textContent = '';
        juntar(chave, [criar('p', 'tv-nota', a.onde), copiavel('Para ' + a.nome, a.texto(url, token), 5)]
            .concat(a === AGENTES.get('outro') ? [copiavel('Endereço', url), copiavel('Token', token)] : [])
            .concat(mcp.do_modulo ? [criar('p', 'tv-revisar', 'Este é o endereço que o Zabbix usa para falar com o agente do mapa. Se o seu agente não '
                + 'conectar, quem cuida do agente do mapa preenche MCP_URL com o endereço que a sua máquina alcança.')] : [])
            .concat(SEM_TLS.test(url) ? [criar('p', 'tv-revisar', 'Este endereço não usa TLS: o token vai aberto pela rede, e quem o ler entra no mapa como você. '
                + 'Peça a quem cuida do agente do mapa um endereço https em MCP_URL.')] : [])
            // Quem diz ao agente do mapa que a pessoa ainda corrige é a consulta desta página (roadmap da 009, 5.3).
            .concat(criar('p', 'tv-nota', 'Vale até ' + quando(mcp.expira_em, DIA) + '. O token só aparece agora: copie antes de fechar. A conversa é na janela do seu agente, e não neste painel. Com esta página fechada '
                + 'por mais de uma hora, o seu agente segue conectado, mas não lê nem propõe nada até você voltar.')));
        saidaMcp.textContent = '';
        tokenNaTela = { agente: mcp.agente || qual.value, expira_em: mcp.expira_em };
        pintarAcessos();
        chave.querySelector('textarea').focus();   // rola o painel até o texto, e o leitor de tela diz o rótulo
    }
    function esquecerAcesso() {
        tokenNaTela = null;
        chave.textContent = '';
        saidaMcp.textContent = '';
    }
    acesso.addEventListener('toggle', () => { if (!acesso.open) esquecerAcesso(); });

    // ── Voz ─────────────────────────────────────────────────────────────────
    const falando = () => !!ouvindo || (!!gravacao && gravacao.fase === 'gravando');
    const abrindo = () => falando() && !(ouvindo ? ouvindo.abriu : gravacao.fita);   // o navegador ainda não liberou o microfone

    function pintarVoz() {
        const fase = gravacao ? gravacao.fase : '', servidor = vozNoServidor(), livre = !ouvindo && !gravacao, abre = abrindo();
        const focado = [microfone, descarta].includes(document.activeElement) ? document.activeElement : null;
        const prepara = livre && servidor === 'preparando';
        microfone.textContent = abre ? 'Abrindo…' : ouvindo ? 'Parar de ouvir' : prepara ? 'Preparando a voz do servidor…'
            : new Map([['gravando', 'Parar e enviar'], ['falhou', 'Tentar de novo']]).get(fase) || 'Falar';
        microfone.setAttribute('aria-pressed', String(falando() && !abre));
        microfone.disabled = prepara || fase === 'transcrevendo';
        microfone.setAttribute('aria-disabled', String(abre || microfone.disabled));   // abrindo, só diz que espera: desligado, perderia o foco de quem usa o teclado
        microfone.hidden = livre && !Ouvido && !servidor;
        descarta.hidden = livre;
        envia.hidden = falando();   // o botão à vista é o que para a fala
        // De quem ouve agora, ou de quem vai ouvir: a voz do servidor pode cair com a página aberta, e a do navegador toma o lugar (RD-37).
        notaVoz.textContent = gravacao || (!ouvindo && servidor) ? 'O áudio fica no Zabbix de vocês e não é guardado.'
            : 'Quem ouve é o seu navegador: o áudio pode ir para o fabricante dele.';
        notaVoz.hidden = microfone.hidden;
        if (servidor && avisoVoz) avisoVoz.hidden = true;   // o aviso é da voz do navegador
        if (focado && (focado.hidden || focado.disabled)) (microfone.hidden || microfone.disabled ? campo : microfone).focus();
        destacar();
        if (!lendo && !falando()) lerProximo();   // a resposta que chegou com o microfone aberto
    }

    // Com o painel cheio, o que entra acima dos botões os empurraria para baixo: ele rola junto, e o que para a fala fica no lugar.
    function noLugar(mudar) {
        const altura = painel.scrollHeight;
        mudar();
        painel.scrollTop += painel.scrollHeight - altura;
    }

    // Só daqui em diante o que a pessoa diz é ouvido.
    function abriu(verbo) {
        noLugar(() => {
            saidaVoz.textContent = 'Pode falar.';
            contar(verbo, Date.now());
            pintarVoz();
        });
    }

    // O tempo de quem fala, e o fim dele. Conta pelo relógio: em aba escondida o navegador atrasa o `setTimeout`.
    function contar(verbo, desde) {
        const ms = Date.now() - desde, s = Math.min(MAX_VOZ_S, Math.floor(ms / 1000));
        const emMinutos = (x) => Math.floor(x / 60) + ':' + String(x % 60).padStart(2, '0');
        tempo.textContent = verbo + ' ' + emMinutos(s) + ' · até ' + emMinutos(MAX_VOZ_S);
        tempo.hidden = false;
        if (s >= MAX_VOZ_S) interromper(LIMITE);
        else cronometro = setTimeout(() => contar(verbo, desde), 1000 - (ms % 1000));
    }
    function pararDeContar() {
        clearTimeout(cronometro);
        tempo.hidden = true;
    }

    // O que foi dito entra no campo, junto do que já estava escrito, e sai como uma fala. Com `motivo`, ou se ela não pode sair agora,
    // fica no campo, e quem envia é a pessoa. `havia` é o que estava no campo quando ela parou de falar: se mudou, ela está
    // escrevendo, e o que foi dito entra antes disso, sem tirar o cursor do lugar.
    function entregar(dito, motivo, havia) {
        const escreve = campo.value && campo.value !== havia, depois = campo.value.slice(havia.length);
        const onde = campo.value.startsWith(havia) && /^\s/.test(depois) ? havia.length : 0;   // nunca no meio de uma palavra
        if (escreve) campo.setRangeText((onde ? ' ' : '') + dito + ' ', onde, onde, 'preserve');
        else campo.value = (campo.value + ' ' + dito).trim();
        if (passou()) return;
        if (motivo !== null) saidaVoz.textContent = motivo;
        else if (escreve) saidaVoz.textContent = 'Você estava escrevendo.' + CONFIRA;
        // Com o painel fechado o assunto não vai no pedido, e "essa ligação" perderia o sentido.
        else if (!aberto) saidaVoz.textContent = 'O painel fechou antes de o texto chegar.' + CONFIRA;
        else if (estado && estado.pensando) saidaVoz.textContent = 'A frase ficou no campo: envie quando a IA terminar de responder.';
        else if (ocupado) saidaVoz.textContent = 'O pedido anterior ainda não voltou. A frase ficou no campo: envie em seguida.';
        else dizer();
    }
    const CONFIRA = ' A frase ficou no campo: confira e envie.';

    function ouvir() {
        if (abrindo()) return;   // nada foi dito ainda: quem desiste usa o Descartar
        if (ouvindo || gravacao) (ouvindo || gravacao).havia = campo.value;
        if (gravacao) {
            if (gravacao.fase === 'gravando') pararDeGravar();
            else transcrever(gravacao);
            return;
        }
        saidaVoz.textContent = '';   // a falha de antes fica até a pessoa tentar de novo
        if (ouvindo) calarOuvido(false);
        else noLugar(vozNoServidor() ? gravar : ouvirNoNavegador);
    }

    // Quem parou não foi a pessoa: a frase pode estar pela metade, e não sai sozinha.
    function interromper(aviso) {
        if (ouvindo) {
            ouvindo.fim = aviso;
            calarOuvido(false);
        } else pararDeGravar(aviso);
    }

    function descartarFala() {
        const g = gravacao;
        gravacao = null;   // o que ela ainda devolver não vale mais
        saidaVoz.textContent = '';
        pararDeContar();
        if (ouvindo) calarOuvido(true);
        if (g && g.corte) g.corte.abort();
        if (g) soltar(g);
        pintarVoz();
    }

    // ── A voz do servidor (014) ─────────────────────────────────────────────
    // Grava até a pessoa parar: pausa nenhuma encerra. O microfone é solto em todo fim.
    function soltar(g) {
        if (g.corrente) g.corrente.getTracks().forEach((trilha) => trilha.stop());
    }

    function gravar() {
        const g = { fase: 'gravando', corrente: null, fita: null, pedacos: [], audio: '', corte: null, aviso: '', havia: campo.value };
        gravacao = g;
        calar();   // senão o microfone ouve a resposta que está sendo lida
        saidaVoz.textContent = ESPERA;
        pintarVoz();
        Promise.resolve().then(() => window.navigator.mediaDevices.getUserMedia({
            audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true },
        })).then((corrente) => {
            g.corrente = corrente;
            if (gravacao !== g) return soltar(g);   // a pessoa desistiu, ou fechou o painel, antes de o navegador liberar
            g.fita = new window.MediaRecorder(corrente);
            g.fita.ondataavailable = (ev) => { if (ev.data && ev.data.size) g.pedacos.push(ev.data); };
            g.fita.onstop = () => {
                soltar(g);
                if (gravacao !== g) return;
                if (g.fase === 'gravando') g.aviso = 'O microfone parou no meio.';   // desligado da tomada, por exemplo
                transcrever(g);
            };
            g.fita.start();
            abriu('Gravando');
        }).catch((erro) => {
            soltar(g);
            if (gravacao !== g) return;
            descartarFala();
            saidaVoz.textContent = ERRO_DE_VOZ.get(erro && erro.name) || ERRO_DE_VOZ.get('');
        });
    }

    function pararDeGravar(aviso = '') {
        gravacao.aviso = aviso;
        gravacao.fase = 'transcrevendo';
        pintarVoz();
        gravacao.fita.stop();   // o `onstop` manda
    }

    // O `decodeAudioData` já entrega na taxa do contexto, 16 kHz.
    const converter = (pedacos) => new window.Blob(pedacos, { type: pedacos[0].type }).arrayBuffer()
        .then((bytes) => new window.OfflineAudioContext(1, 1, 16000).decodeAudioData(bytes))
        .then((som) => emBase64(montarWav(Array.from({ length: som.numberOfChannels }, (_, i) => som.getChannelData(i)))));

    // Se falha, a gravação fica: o mesmo botão manda a mesma de novo.
    function transcrever(g) {
        pararDeContar();
        g.fase = 'transcrevendo';
        g.corte = new window.AbortController();   // no lugar do prazo comum da página, que é curto para isto
        const prazo = setTimeout(() => g.corte.abort(), PRAZO_VOZ_MS);
        saidaVoz.textContent = (g.aviso + ' Transcrevendo…').trim();
        pintarVoz();
        const audio = g.audio || !g.pedacos.length ? Promise.resolve(g.audio) : converter(g.pedacos);
        audio.then((pronto) => {
            g.audio = pronto;
            if (gravacao !== g) return null;
            if (!pronto) return { texto: '' };   // parou antes de haver som
            const corpoPost = new window.FormData();   // em URLSearchParams, cada "/" e "+" do áudio viraria três letras
            corpoPost.append('audio', pronto);
            corpoPost.append('nt_csrf', (cfg.csrf || {}).voz || '');
            return pedir(cfg.urls.voz, null, { method: 'POST', signal: g.corte.signal, body: corpoPost });
        }, () => {
            if (gravacao !== g) return;
            descartarFala();   // a mesma gravação falharia de novo: guardar seria prometer à toa
            saidaVoz.textContent = 'O navegador não conseguiu ler a gravação. Fale de novo.';
        }).then((r) => {
            clearTimeout(prazo);
            if (gravacao !== g) return;   // descartada
            if (!r || typeof r.texto !== 'string') {
                g.fase = 'falhou';
                saidaVoz.textContent = 'Não deu para transcrever. ' + ((r && r.detalhe) || 'O Zabbix não respondeu.') + ' A gravação está guardada.';
                pintarVoz();
                return;
            }
            gravacao = null;
            saidaVoz.textContent = '';
            pintarVoz();
            const dito = r.texto.trim();
            if (!dito) saidaVoz.textContent = ERRO_DE_VOZ.get('no-speech');
            else entregar(dito, g.aviso ? g.aviso + CONFIRA : null, g.havia);
        });
    }

    // ── A voz do navegador (D-11) ───────────────────────────────────────────
    function escutando(ouvido) {
        ouvindo = ouvido;
        if (!ouvido) pararDeContar();
        pintarVoz();
    }

    // Dita a fala e a envia quando a pessoa para. Na primeira vez, o aviso da D-11 vem antes.
    function ouvirNoNavegador() {
        if (!aceitouVoz) {
            avisoVoz.hidden = false;
            usarVoz.focus();
            return;
        }
        calar();   // senão o microfone ouve a resposta que está sendo lida
        try {
            const ouvido = new Ouvido();
            let antes = '', dito = '', erro = '', inicio = 0;   // `antes` é o que foi dito até a última vez que o navegador encerrou
            const comecar = () => {
                inicio = Date.now();
                ouvido.start();
            };
            ouvido.havia = campo.value;
            ouvido.lang = 'pt-BR';
            ouvido.continuous = true;   // a pausa não encerra
            ouvido.interimResults = false;
            ouvido.onaudiostart = () => {   // o `start` vem antes de o microfone abrir
                if (ouvindo !== ouvido || ouvido.abriu) return;   // recomeçou: o tempo é o da fala inteira
                ouvido.abriu = true;
                abriu('Ouvindo');
            };
            // O reconhecimento local do Chrome manda os palpites assim mesmo, cada um com a frase desde o começo. Vale o último,
            // e a frase só sai quando ele termina de ouvir: somados e enviados um a um, viravam "essa essa porta essa porta está".
            ouvido.onresult = (ev) => { dito = juntarDito(Array.from(ev.results, (r) => (r[0] ? r[0].transcript : ''))); };
            ouvido.onerror = (ev) => { erro = ev.error; };
            ouvido.onend = () => {
                if (ouvindo !== ouvido) return;   // descartada
                // Encerrou sozinho, por tempo ou por silêncio: recomeça de onde estava. O que cai logo ao ligar cairia de novo, sem fim.
                const logo = !dito && Date.now() - inicio < 1000;
                antes = [antes, dito].filter(Boolean).join(' ');
                dito = '';
                if (!ouvido.fim && (!erro || erro === 'no-speech') && !logo) {
                    erro = '';
                    try {
                        comecar();
                        return;
                    } catch (e) {
                        erro = 'parou';
                    }
                }
                escutando(null);
                if (!erro) erro = ouvido.fim ? 'no-speech' : 'parou';
                const falha = erro === 'aborted' ? '' : ERRO_DE_VOZ.get(erro) || ERRO_DE_VOZ.get('');
                // Se quem parou não foi a pessoa, falta ela terminar: a frase fica no campo.
                if (!antes) saidaVoz.textContent = falha;
                else if (ouvido.fim && ouvido.fim !== 'pessoa') entregar(antes, ouvido.fim + CONFIRA, ouvido.havia);
                else entregar(antes, ouvido.fim && erro === 'no-speech' ? null : falha, ouvido.havia);
            };
            saidaVoz.textContent = ESPERA;
            escutando(ouvido);
            pedirLocal(Ouvido, ouvido).then(() => {
                if (ouvindo === ouvido) comecar();
            }).catch(() => {
                escutando(null);
                saidaVoz.textContent = ERRO_DE_VOZ.get('');
            });
        } catch (e) {
            escutando(null);
            saidaVoz.textContent = ERRO_DE_VOZ.get('');
        }
    }

    // Parar fica com o que já foi dito. Descartar joga fora, e o que nem começou não começa depois.
    function calarOuvido(descartar) {
        const ouvido = ouvindo;
        ouvido.fim = ouvido.fim || 'pessoa';   // daqui em diante, o fim não é do navegador
        if (descartar) escutando(null);
        try {
            if (descartar) ouvido.abort();
            else ouvido.stop();   // o `onend` devolve o botão
        } catch (e) {
            escutando(null);
        }
    }

    // ── "Ler as respostas" ──────────────────────────────────────────────────
    // As mensagens novas da IA, com o painel aberto, um trecho por vez até o fim.
    function falar(texto) {
        if (!ler || !ler.checked || !aberto) return;
        leitura.push(...emFrases(texto));
        if (!lendo && !falando()) lerProximo();   // com o microfone aberto, entraria na frase da pessoa: espera em pintarVoz
    }

    // `lendo` segura a fala até ela acabar: sem ninguém com ela na mão, o Chrome a recolhe, e o `end` não vem.
    function lerProximo() {
        clearTimeout(vigia);
        lendo = null;
        if (!leitura.length) return;
        try {
            const dito = new window.SpeechSynthesisUtterance(leitura.shift());
            dito.lang = 'pt-BR';
            const voz = escolherVoz(fala.getVoices());
            if (voz) dito.voice = voz;
            dito.onend = dito.onerror = () => { if (lendo === dito) lerProximo(); };   // a calada não chama a seguinte
            // A voz pode calar sem o `end`, e a fila ficaria presa. A do computador diz cada palavra que lê, e ganha o prazo de novo.
            const vigiar = dito.onstart = dito.onboundary = () => {
                if (lendo !== dito) return;
                clearTimeout(vigia);
                vigia = setTimeout(() => {
                    lendo = null;
                    fala.cancel();
                    lerProximo();
                }, PRAZO_LER_MS);
            };
            lendo = dito;
            vigiar();
            fala.speak(dito);
        } catch (e) {
            calar();   // sem voz, a resposta continua escrita
        }
    }

    function calar() {
        clearTimeout(vigia);
        leitura = [];
        lendo = null;
        try {
            if (fala) fala.cancel();
        } catch (e) {
            // Idem.
        }
    }

    // ── A camada no mapa ────────────────────────────────────────────────────
    // Refeita a cada estado que a muda e, com `sempre`, depois de cada leitura do mapa: a diferença (grafo.js, aplicar)
    // tira as arestas provisórias, que não estão na resposta do agente.
    function desenhar(sempre) {
        const pedida = camada(estado || {}, (id) => cy.getElementById(id).length > 0);
        const marcado = aberto && assunto ? assunto.ligacao || assunto.host : '';
        const assinatura = JSON.stringify([pedida, marcado]);
        if (!sempre && assinatura === desenhada) return;
        desenhada = assinatura;
        cy.batch(() => {
            cy.edges('[?rascunho]').remove();
            cy.elements('.tv-sai, .tv-define, .tv-marca, .tv-assunto').removeClass('tv-sai tv-define tv-marca tv-assunto');
            cy.elements('[marca]').removeData('marca');
            pedida.sai.forEach((id) => cy.getElementById(id).addClass('tv-sai'));
            pedida.define.forEach((id) => cy.getElementById(id).addClass('tv-define'));
            pedida.marcas.forEach(([id, texto]) => cy.getElementById(id).addClass('tv-marca').data('marca', texto));
            cy.add(pedida.novas);
            cy.getElementById(marcado).addClass('tv-assunto');
        });
        if (!sempre) redesenhar();   // depois de uma leitura, quem redesenha é a página
    }

    // Depois de cada leitura do mapa. A ligação do assunto que saiu dele, com as duas pontas ainda lá, foi corrigida ou
    // tirada: o assunto deixa de valer. Se as pontas também saíram, a pessoa só trocou de mapa, e ele fica.
    function aposLeitura() {
        desenhar(true);
        pintarCartao();
        pintarHost();
        const some = assunto && assunto.ligacao && !cy.getElementById(assunto.ligacao).length;
        if (some && assunto.pontas.every((ponta) => cy.getElementById(ponta.id).length)) assuntar(null);
    }

    // ── Abrir e fechar ──────────────────────────────────────────────────────
    function mostrar(sim) {
        aberto = sim;
        painel.hidden = !sim;
        corpo.classList.toggle('tv-com-conversa', sim);   // o mapa cede a largura do painel
        abrir.setAttribute('aria-expanded', String(sim));
        cy.resize();
    }

    function abrirPainel(ajustar) {
        aAjustar = ajustar;
        if (window.TVMesa) window.TVMesa.fechar();   // a mesa e a conversa ocupam o mesmo lugar
        const noDossie = dossie();
        mostrar(true);
        // A ligação, ou o host, que estava no dossiê simples já entra como assunto.
        if (!noDossie || !escolher(cy.getElementById(noDossie))) {
            pintarHost();   // o assunto que a busca trouxe com o painel fechado
            desenhar();
            consultar();
        }
        falas.scrollTop = falas.scrollHeight;
        campo.focus();
        if (!rascunho.hidden) mostrarRascunho();
    }

    function fechar(semFoco) {
        if (!aberto) return;
        mostrar(false);
        calar();
        if (abrindo()) descartarFala();   // nada foi dito ainda
        else if (falando()) interromper(FECHOU);   // o microfone é solto, e o texto, ou o Tentar de novo, espera no painel
        esquecerAcesso();
        desenhar();   // o assunto deixa de estar marcado no mapa
        if (!semFoco) abrir.focus();
    }
    painel.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') fechar(); });
    // Recarregar ou sair da página jogaria fora a fala, ou a frase que espera no campo: o navegador pergunta antes.
    window.addEventListener('beforeunload', (ev) => { if (!abrindo() && (ouvindo || gravacao || campo.value.trim())) ev.preventDefault(); });
    // A mesa avisa o mapa com um `resize` quando abre (mesa/principal.js): a conversa sai da frente, sem tirar o foco dela.
    window.addEventListener('resize', () => { if (aberto && raiz.classList.contains('tv-com-mesa')) fechar(true); });

    /**
     * Os itens de tráfego de uma porta (015, RF-07). O "Salvar" do diálogo é a confirmação da pessoa, do que ela acabou de escolher ali: com o
     * rascunho vazio antes, vai direto. Se já havia item, quem confirma é o painel, que mostra todos.
     */
    function associar(argumentos) {
        const disse = (r) => (r.mensagens.length ? r.mensagens[r.mensagens.length - 1].texto : '');
        const falhou_ = () => ({ erro: aviso.textContent || 'Não foi salvo agora. Tente de novo.' });
        let antes = '';
        return pedirJa('estado').then((e) => {
            if (!e) return null;
            antes = JSON.stringify(e.rascunho);
            return pedirJa('acao', { nome: 'associar_item', argumentos });
        }).then((r) => {
            if (!r) return falhou_();
            if (JSON.stringify(r.rascunho) === antes) return { erro: disse(r) };   // recusado: o que está no rascunho não é daqui
            if (antes !== '[]' || r.rascunho.length > 1) return { rascunho: true };
            return pedirJa('confirmar', { edicao: Number(r.edicao) || 0 }).then((c) => (!c ? falhou_() : c.rascunho.length ? { erro: disse(c) } : { feito: true }));
        });
    }

    pintar();
    consultar();
    return { associar, escolher, escolherHost, desenhar: aposLeitura, abrir: abrirPainel, aberta: () => aberto, podeCorrigir: () => !!(estado && estado.pode_corrigir) };
}
