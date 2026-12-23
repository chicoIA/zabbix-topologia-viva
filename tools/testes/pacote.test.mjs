// SPDX-License-Identifier: AGPL-3.0-or-later
// O ZIP do módulo fica público na web: o que o fork somou na raiz não pode
// entrar nele, e os arquivos da Topologia Viva não podem faltar (CLAUDE.md,
// "Limites que não se negociam"). O tools/check-package.mjs confere o que o
// projeto de base já tinha; aqui a raiz é uma lista fechada.
//
// As exclusões são lidas do deploy.sh, como lá: uma segunda lista de padrões
// conferiria outra coisa. O deploy.sh empacota a pasta de trabalho, não o git,
// e é ela que o teste olha.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const RAIZ = fileURLToPath(new URL('../../', import.meta.url));
const exclusoes = [...readFileSync(RAIZ + 'deploy.sh', 'utf8').matchAll(/--exclude\s+'([^']+)'/g)]
    .map((m) => new RegExp('^' + m[1].replace(/[.+^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*').replace(/\?/g, '.') + '$'));
// rsync: padrão sem barra vale para o nome em qualquer nível.
const fora = (caminho) => caminho.split('/').some((nome) => exclusoes.some((re) => re.test(nome)));

// Tudo o que vai da raiz para dentro de modules/network_topology/.
const NA_RAIZ = [
    'CHANGELOG.md', 'CONTRIBUTING.md', 'LICENSE', 'Module.php', 'README.md', 'SECURITY.md',
    'THIRD-PARTY-LICENSES.md', 'actions', 'assets', 'docs', 'manifest.json', 'topology', 'views',
];

test('pacote: da raiz só entra a lista fechada; agente, specs, compose e notas da bancada ficam de fora', () => {
    assert.deepEqual(readdirSync(RAIZ).filter((nome) => !fora(nome)).sort(), NA_RAIZ,
        'pasta ou arquivo novo na raiz: ponha um --exclude no deploy.sh ou, se é do módulo, some-o a NA_RAIZ');
});

test('pacote: a página, o mapa e a mesa da Topologia Viva estão nele', () => {
    for (const arquivo of [
        'assets/js/dist/nt-viva.js', 'assets/js/dist/nt-mesa.js', 'assets/css/topologia-viva.css',
        'views/topologia.viva.view.php',
    ]) {
        assert.ok(existsSync(RAIZ + arquivo), 'falta ' + arquivo);
        assert.ok(!fora(arquivo), arquivo + ' está excluído no deploy.sh');
    }
});
