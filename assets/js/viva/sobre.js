// SPDX-License-Identifier: AGPL-3.0-or-later
// O item "Sobre" (013, D-03): autoria, licença e código-fonte, para todo usuário da página, e não só o Super Admin. A
// AGPL-3.0 pede esse aviso na tela, e o código a quem usa o programa pela rede. Mudou de tela? O Sobre vai junto.
const CODIGO = 'https://github.com/chicoIA/zabbix-topologia-viva';

export function montarSobre({ raiz, barra, criar, botao }) {
    const link = (texto, url) => {
        const a = criar('a', '', texto);
        a.href = url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        return a;
    };
    const janela = criar('dialog', 'tv-dialogo tv-sobre');
    janela.setAttribute('aria-label', 'Sobre a Topologia Viva');
    const form = criar('form');
    const acoes = criar('div', 'tv-acoes');
    acoes.appendChild(botao('tv-botao', 'Fechar', () => janela.close()));
    [
        criar('h2', '', 'Sobre a Topologia Viva'),
        criar('p', '', '© 2026 Francisco Cleyson Gonçalves Braz, que desenvolve e mantém este projeto.'),
        criar('p', '', 'Feita a partir de Network Topology for Zabbix, © 2026 PlaNet Fox / Alexander Fox, e modificada desde 2026-12-22.'),
        criar('p', '', 'Software livre, sob a licença AGPL-3.0, sem nenhuma garantia. Você pode usar, copiar, mudar e repassar, nas condições dela.'),
        link('Francisco Cleyson no GitHub', 'https://github.com/chicoIA'),
        link('Código-fonte deste fork', CODIGO),
        link('Licença AGPL-3.0', CODIGO + '/blob/main/LICENSE'),
        link('Projeto original', 'https://github.com/linuser/zabbix-network-topology'),
        acoes,
    ].forEach((e) => form.appendChild(e));
    janela.appendChild(form);
    raiz.appendChild(janela);
    barra.appendChild(botao('tv-botao', 'Sobre', () => janela.showModal()));
}
