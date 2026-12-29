// SPDX-License-Identifier: AGPL-3.0-or-later
// Feature 018, só Super Admin: salvar o desenho aberto como a posição padrão do mapa (RD-39) e a cópia de segurança do que as
// pessoas definiram (RD-40). Quem confere a posição e a cópia é o agente; aqui só se pergunta, se baixa e se manda.
// Todo texto entra por textContent (RD-27).
const MAX_ARQUIVO = 12 * 1024 * 1024;   // o mesmo do PHP
const DO_NGINX = 1000000;   // acima disto, o servidor web pode recusar o envio antes do Zabbix
const NOMES = { todos: 'Todos os mapas', total: 'Mapa total', livre: 'Mapa livre' };

const conta = (n, um, varios) => n + ' ' + (n === 1 ? um : varios);
const dia = (s) => new Date(s * 1000).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });

/** O que a pessoa lê antes de trocar tudo pela cópia, uma frase por linha. */
export function dizerResumo(r) {
    const traz = [conta(r.correcoes, 'correção valendo', 'correções valendo'), conta(r.definicoes, 'tipo ou item definido', 'tipos e itens definidos'),
        conta(r.mapas, 'mapa criado', 'mapas criados'), conta(r.posicoes, 'posição padrão', 'posições padrão')];
    return [
        'Cópia de ' + dia(r.criada_em) + ': ' + traz.join(', ') + '.',
        ...(r.equipamentos ? [(r.achados === r.equipamentos ? 'Todos os equipamentos citados existem neste Zabbix.'
            : r.achados + ' dos ' + conta(r.equipamentos, 'equipamento citado', 'equipamentos citados') + ' existem neste Zabbix, e o que se disse dos outros fica de fora.')
            + (r.de_fora ? ' Fora da troca: ' + conta(r.de_fora, 'registro que cita', 'registros que citam') + ' equipamento ou mapa que não existe aqui.' : '')] : []),
        'Restaurar troca, para todos, o que há hoje no mapa por esta cópia. Antes, o agente guarda uma cópia do que há agora.',
    ];
}

/**
 * `aberto()` diz o mapa aberto: { id, nome, padrao, lugares }, ou null se não há desenho para salvar. `salvo(mapa, padrao)`
 * recebe o que ficou valendo ({ em, nome, lugares } ou null), e `restaurada()`, o aviso de que tudo pode ter mudado.
 */
export function montarGuardar({ raiz, barra, cfg, pedir, criar, botao, aberto, salvo, restaurada }) {
    const mandar = (campos) => {
        const corpo = new window.FormData();   // e não a forma de URL, em que cada aspa do JSON vira três letras
        Object.entries({ ...campos, nt_csrf: (cfg.csrf || {}).guardar || '' }).forEach(([k, v]) => corpo.set(k, v));
        return pedir(cfg.urls.guardar, null, { method: 'POST', body: corpo });
    };
    const falhou = (r, tamanho = 0) => 'Falhou: ' + (r.detalhe || (tamanho > DO_NGINX
        ? 'o Zabbix não respondeu. O servidor web pode estar recusando um arquivo deste tamanho: veja client_max_body_size no guia de instalação.'
        : 'o Zabbix não respondeu. Se a sessão expirou, recarregue a página.'));
    const montar = (titulo, partes, acoes) => {
        const janela = criar('dialog', 'tv-dialogo tv-guardar'), form = criar('form'), rodape = criar('div', 'tv-acoes');
        form.method = 'dialog';
        janela.setAttribute('aria-label', titulo);
        [botao('tv-botao', 'Fechar', () => janela.close()), ...acoes].forEach((b) => rodape.appendChild(b));
        [criar('h2', '', titulo), ...partes, rodape].forEach((e) => form.appendChild(e));
        janela.appendChild(form);
        raiz.appendChild(janela);
        return janela;
    };
    const recado = () => {
        const p = criar('p', 'tv-saida');
        p.setAttribute('role', 'status');
        return p;
    };

    // ── A posição padrão ────────────────────────────────────────────────────
    const explica = criar('p'), agora = criar('p', 'tv-nota'), saida = recado();
    let qual = null;   // o mapa que estava aberto quando a janela abriu: é dele que ela fala
    let salvando = false;   // e não `disabled`, que tira o foco de quem usa o teclado
    const nomeDe = (mapa) => '“' + (NOMES[mapa.id] || mapa.nome) + '”';
    const gravar = (lugares, feito) => {
        if (salvando) return;
        const mapa = qual;
        salvando = true;
        saida.textContent = 'Salvando…';
        mandar({ o_que: 'posicao', corpo: JSON.stringify({ mapa: mapa.id, lugares }) }).then((r) => {
            salvando = false;
            if (r.erro || typeof r.em !== 'number') {
                saida.textContent = (mapa.id === qual.id ? '' : 'Mapa ' + nomeDe(mapa) + ': ') + falhou(r);
                return;
            }
            mapa.padrao = r.em ? { em: r.em, nome: 'você', lugares } : null;
            salvo(mapa.id, mapa.padrao);
            if (mapa.id !== qual.id) return;
            qual.padrao = mapa.padrao;   // a janela pode ter sido fechada e aberta de novo enquanto isso
            pintar(feito);
            if (!mapa.padrao) salvar.focus();   // o botão que tinha o foco acabou de sair da tela
        });
    };
    const salvar = botao('tv-botao tv-primario', 'Salvar como padrão', () =>
        gravar(qual.lugares, 'Salvo: ' + conta(Object.keys(qual.lugares).length, 'equipamento', 'equipamentos') + ' no lugar em que estão.'));
    const tirar = botao('tv-botao', 'Remover o padrão', () => gravar(null, 'Removido. Cada pessoa fica com o lugar que o navegador dela guardou.'));
    const doPadrao = montar('Posição padrão do mapa', [explica, agora, saida], [tirar, salvar]);
    function pintar(texto) {
        const p = qual.padrao;
        explica.textContent = 'Todos passam a ver o mapa ' + nomeDe(qual) + ' com os equipamentos onde estão agora no seu desenho, '
            + 'inclusive quem já tinha arrumado o próprio. Depois, cada pessoa ainda pode arrastar, só no navegador dela.';
        agora.textContent = p ? 'O padrão de agora foi salvo por ' + (p.nome || 'outra pessoa') + ' em ' + dia(p.em) + '.' : 'Este mapa ainda não tem posição padrão.';
        tirar.hidden = !p;
        saida.textContent = texto;
    }
    const abrePadrao = botao('tv-botao', 'Salvar posição como padrão', () => {
        qual = aberto();
        if (!qual) return;
        pintar(salvando ? 'Ainda salvando o anterior…' : '');
        doPadrao.showModal();
    });
    abrePadrao.hidden = true;   // até haver um desenho para salvar

    // ── A cópia de segurança ────────────────────────────────────────────────
    const arquivo = criar('input'), resumo = criar('div', 'tv-resumo'), dito = recado(), rotulo = criar('label', 'tv-campo');
    arquivo.type = 'file';
    arquivo.accept = '.json,application/json';
    rotulo.appendChild(criar('span', '', 'Restaurar de um arquivo'));
    rotulo.appendChild(arquivo);
    let texto = '', vez = 0, restaurando = false;
    const limpar = () => {
        vez++;
        texto = '';
        resumo.textContent = '';
        restaurar.hidden = true;
    };
    const baixar = botao('tv-botao', 'Baixar cópia', () => {
        dito.textContent = 'Preparando…';
        pedir(cfg.urls.guardar).then((r) => {
            if (r.erro || typeof r.copia !== 'string') {
                dito.textContent = falhou(r);
                return;
            }
            const a = criar('a'), url = URL.createObjectURL(new Blob([r.copia], { type: 'application/json' }));
            a.href = url;
            a.download = 'topologia-viva-' + new Date(r.criada_em * 1000).toISOString().slice(0, 10) + '.json';
            a.click();
            setTimeout(() => URL.revokeObjectURL(url), 60000);
            dito.textContent = 'Cópia baixada: ' + a.download + '. Guarde em lugar seguro, porque ela traz nomes da sua rede.';
        });
    });
    const restaurar = botao('tv-botao tv-primario', 'Restaurar', () => {
        if (restaurando) return;
        restaurando = arquivo.disabled = true;   // o que se responder agora é desta: ninguém troca o arquivo no meio
        dito.textContent = 'Restaurando…';
        mandar({ o_que: 'copia', corpo: texto, confirmar: '1' }).then((r) => {
            restaurando = arquivo.disabled = false;
            if (r.erro || !r.restaurada) {
                dito.textContent = falhou(r, texto.length);
                return;
            }
            limpar();
            arquivo.value = '';
            dito.textContent = 'Restaurada. O mapa já está com o que a cópia trouxe.';
            arquivo.focus();
            restaurada();
        });
    });
    arquivo.addEventListener('change', () => {
        const [escolhido] = arquivo.files || [];
        limpar();
        const minha = vez;
        // Sem limpar o campo, escolher de novo o mesmo arquivo não avisa ninguém.
        const recusar = (motivo) => { if (minha === vez) { arquivo.value = ''; dito.textContent = motivo; } };
        dito.textContent = '';
        if (!escolhido) return;
        if (escolhido.size > MAX_ARQUIVO) return recusar('O arquivo passa de 12 MB, o máximo que a página aceita.');
        dito.textContent = 'Conferindo…';
        escolhido.text().then((lido) => mandar({ o_que: 'copia', corpo: lido }).then((r) => {
            if (minha !== vez) return;   // já escolheu outro
            if (r.erro || !r.resumo) return recusar(falhou(r, lido.length));
            texto = lido;
            dito.textContent = '';
            dizerResumo(r.resumo).forEach((frase) => resumo.appendChild(criar('p', '', frase)));
            restaurar.hidden = false;
        }), () => recusar('O navegador não conseguiu ler o arquivo.'));
    });
    const daCopia = montar('Cópia de segurança', [
        criar('p', '', 'Leva o que as pessoas definiram no mapa: correções e o histórico delas, tipos, itens de tráfego, mapas criados e posições padrão. '
            + 'Serve para voltar atrás e para levar tudo a outro Zabbix. Não leva tokens nem os acessos dos agentes das pessoas.'),
        criar('p', 'tv-nota', 'O agente também guarda uma por dia, sozinho, na pasta de dados dele, e fica com as 30 últimas.'),
        baixar, rotulo, resumo, dito,
    ], [restaurar]);
    restaurar.hidden = true;

    barra.appendChild(abrePadrao);
    const abreCopia = botao('tv-botao', 'Cópia de segurança', () => {
        if (!restaurando) {   // a resposta de uma restauração em curso ainda vai sair aqui
            limpar();
            arquivo.value = '';
            dito.textContent = '';
        }
        daCopia.showModal();
    });
    return { copia: abreCopia, rotular: () => { abrePadrao.hidden = !aberto(); } };
}
