// SPDX-License-Identifier: AGPL-3.0-or-later
// Escada de coleta (feature 004, RF-07): para cada host sem vizinhança medida,
// qual é o próximo meio de descobrir o vizinho. Só Super Admin.
//
// O degrau e o motivo vêm prontos do agente, por urls.coleta; aqui só se
// agrupa e se desenha. Todo texto entra por textContent (RD-27).
import { hosts } from './incidentes.js';

// O que a tela diz em cada degrau: tabela "Os degraus" do roadmap da 004. A
// ordem é a de resolver: com o proxy fora, nenhum outro degrau anda.
export const DEGRAUS = new Map([
    ['cego', 'Resolver o proxy antes de tudo'],
    ['aplicar_snmp', 'Vincular o template TV Vizinhança por SNMP. MikroTik e Datacom têm o deles'],
    ['liberar_mib', 'Ligar o LLDP no equipamento ou liberar a MIB LLDP na visão SNMP'],
    ['outra_ponta', 'Ligar o LLDP na outra ponta do enlace, ou ver se há um switch de terceiro no meio: estes já escutam e não ouvem vizinho'],
    ['roteador', 'Vincular o template de SNMP do fabricante no equipamento da torre: estes rádios não publicam vizinhança'],
    ['ssh', 'Vincular o template TV Vizinhança por SSH e preencher as macros. '
        + 'Teste em um host antes do lote: tentativa de SSH recusada pode bloquear a conta no equipamento'],
    ['formato_desconhecido', 'Aguardar o investigador ou informar o formato da saída SSH'],
    ['aguardar_coleta', 'Aguardar a próxima coleta e conferir o item no Zabbix'],
    ['tag', 'Declarar a ligação com a tag nt:uplink=<host>:<porta>'],
]);

const FABRICANTES = new Map([
    ['huawei', 'Huawei'], ['mikrotik', 'MikroTik'], ['datacom', 'Datacom'],
    ['ubiquiti', 'Ubiquiti'], ['outro', 'Outro fabricante'],
]);

const ERRO = new Map([
    ['nao_encontrado', 'Este agente ainda não tem a escada de coleta. Atualize o agente.'],
    ['sem_resposta', 'O Zabbix não respondeu. Se a sessão expirou, recarregue a página.'],
]);

/**
 * Um grupo por ação e fabricante, na ordem da escada; degrau que esta tela não
 * conhece vai para o fim, com o próprio código como texto. Cada grupo:
 * { degrau, acao, fabricante, template, hosts: [{ id, nome, motivo }], lista }.
 * `lista` é o que o botão copia: um nome de host por linha.
 */
export function agrupar(degraus) {
    const ordem = [...DEGRAUS.keys()];
    const lugar = (d) => (ordem.indexOf(d) + 1) || ordem.length + 1;
    const alfabeto = (x, y) => x.localeCompare(y, 'pt', { numeric: true });
    const grupos = new Map();
    for (const d of Array.isArray(degraus) ? degraus : []) {
        if (!d || !d.degrau) continue;
        const degrau = String(d.degrau);
        const marca = String(d.fabricante || 'outro');
        const chave = degrau + '|' + marca;
        if (!grupos.has(chave)) {
            grupos.set(chave, { degrau, acao: DEGRAUS.get(degrau) || degrau,
                fabricante: FABRICANTES.get(marca) || marca, template: String(d.template || ''), hosts: [] });
        }
        grupos.get(chave).hosts.push({ id: 'host:' + d.host, nome: String(d.nome || d.host || ''), motivo: String(d.motivo || '') });
    }
    return [...grupos.values()]
        .sort((x, y) => (lugar(x.degrau) - lugar(y.degrau)) || alfabeto(x.degrau, y.degrau)
            || alfabeto(x.fabricante, y.fabricante))
        .map((g) => {
            g.hosts.sort((x, y) => alfabeto(x.nome, y.nome));
            g.lista = g.hosts.map((h) => h.nome).join('\n');
            return g;
        });
}

/**
 * Copia `texto`. Zabbix servido em http:// não tem a API de área de transferência, e o navegador pode recusá-la: aí a
 * cópia sai por um campo de texto, criado dentro de `dono`. Com um diálogo aberto, `dono` é ele: fora dele nada pode
 * ser selecionado.
 */
export function copiar(texto, dono) {
    const peloCampo = () => {
        const foco = document.activeElement;
        const campo = document.createElement('textarea');
        campo.value = texto;
        dono.appendChild(campo);
        campo.select();
        const copiou = document.execCommand('copy');
        campo.remove();
        if (foco) foco.focus();
        return copiou ? Promise.resolve() : Promise.reject(new Error('sem área de transferência'));
    };
    return navigator.clipboard && window.isSecureContext
        ? navigator.clipboard.writeText(texto).catch(peloCampo) : peloCampo();
}

/**
 * Põe na barra o botão que abre a escada. `pedir`, `criar` e `botao` são os do
 * principal.js; `url` é urls.coleta; `rede()` promete a rede inteira lida, e
 * `equipamento(id)` dá o ícone de cada host dela.
 */
export function montarEscada({ raiz, barra, url, pedir, criar, botao, rede, equipamento }) {
    const saida = criar('p', 'tv-saida');
    saida.setAttribute('role', 'status');
    const lista = criar('div', 'tv-degraus');
    const acoes = criar('div', 'tv-acoes');
    const janela = criar('dialog', 'tv-dialogo tv-escada');
    acoes.appendChild(botao('tv-botao', 'Fechar', () => janela.close()));
    [criar('h2', '', 'Escada de coleta'), saida, lista, acoes].forEach((e) => janela.appendChild(e));
    raiz.appendChild(janela);

    function pintar(grupos) {
        let degrau = null;
        grupos.forEach((g) => {
            if (g.degrau !== degrau) {
                degrau = g.degrau;
                lista.appendChild(criar('h3', '', g.acao));
            }
            const nomes = criar('ul');
            g.hosts.forEach((h) => {
                const li = criar('li'), imagem = criar('img', 'tv-icone'), texto = criar('div');
                imagem.src = equipamento(h.id).icone;
                imagem.alt = '';
                texto.appendChild(criar('strong', '', h.nome));
                if (h.motivo) texto.appendChild(criar('span', '', h.motivo));
                li.appendChild(imagem);
                li.appendChild(texto);
                nomes.appendChild(li);
            });
            const grupo = criar('details');
            grupo.appendChild(criar('summary', '', [g.fabricante, hosts(g.hosts.length), g.template].filter(Boolean).join(' · ')));
            grupo.appendChild(nomes);
            const copia = botao('tv-botao', 'Copiar lista', () => copiar(g.lista, janela).then(
                () => { saida.textContent = 'Copiado: ' + hosts(g.hosts.length) + ' de ' + g.fabricante + ', um nome por linha.'; },
                () => { saida.textContent = 'Não deu para copiar. Abra o grupo e selecione os nomes.'; }
            ));
            copia.setAttribute('aria-label', 'Copiar lista de hosts: ' + g.acao + ', ' + g.fabricante);
            const lote = criar('div', 'tv-lote');
            lote.appendChild(grupo);
            lote.appendChild(copia);
            lista.appendChild(lote);
        });
    }

    barra.appendChild(botao('tv-botao', 'Escada de coleta', () => {
        lista.textContent = '';
        saida.textContent = 'Carregando…';
        janela.showModal();
        Promise.all([pedir(url), rede()]).then(([r]) => {
            if (r.erro || !Array.isArray(r.degraus)) {
                saida.textContent = ERRO.get(r.erro) || 'Falhou: ' + (r.detalhe || r.erro || 'resposta inesperada');
                return;
            }
            const grupos = agrupar(r.degraus);
            const total = grupos.reduce((n, g) => n + g.hosts.length, 0);
            saida.textContent = total ? hosts(total) + ' na escada.' : 'Nenhum host na escada: não há coleta pendente.';
            lista.textContent = '';
            pintar(grupos);
        });
    }));
}
