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

// Tudo o que vai da raiz para dentro de modules/topologia_viva/.
const NA_RAIZ = [
    'LICENSE', 'Module.php', 'README.md', 'THIRD-PARTY-LICENSES.md', 'actions', 'assets', 'manifest.json', 'topology', 'views',
];

test('pacote: da raiz só entra a lista fechada; agente, specs, compose e notas da bancada ficam de fora', () => {
    assert.deepEqual(readdirSync(RAIZ).filter((nome) => !fora(nome)).sort(), NA_RAIZ,
        'pasta ou arquivo novo na raiz: ponha um --exclude no deploy.sh ou, se é do módulo, some-o a NA_RAIZ');
});

test('pacote: a licença do módulo e as das bibliotecas vão junto', () => {
    // O build tira os avisos de dentro dos pacotes de JS: estes dois arquivos são o único lugar em que eles chegam a quem instala.
    for (const arquivo of ['LICENSE', 'THIRD-PARTY-LICENSES.md']) {
        assert.ok(readFileSync(RAIZ + arquivo, 'utf8').length > 1000, arquivo + ' está vazio ou incompleto');
        assert.ok(!fora(arquivo), arquivo + ' está excluído no deploy.sh');
    }
});

test('pacote: o módulo tem id e namespace próprios, os mesmos na pasta do ZIP, no manifesto, no PHP e na página', () => {
    // Com o id do projeto original, os dois módulos se desligam um ao outro no mesmo Zabbix (013, D-02).
    const { id, namespace } = JSON.parse(readFileSync(RAIZ + 'manifest.json', 'utf8'));
    assert.deepEqual([id, namespace], ['topologia_viva', 'TopologiaViva']);
    assert.match(readFileSync(RAIZ + 'deploy.sh', 'utf8'), new RegExp(`"\\$STAGE/${id}/"`));
    assert.match(readFileSync(RAIZ + 'topology/ClienteAgente.php', 'utf8'), new RegExp(`MODULE_ID = '${id}'`));
    const pastas = readFileSync(RAIZ + 'views/topologia.viva.view.php', 'utf8').matchAll(/(?:href|src)="modules\/([^/]+)\//g);
    assert.deepEqual([...new Set([...pastas].map((m) => m[1]))], [id]);
    for (const pasta of ['actions/', 'topology/']) {
        for (const nome of readdirSync(RAIZ + pasta)) {
            assert.match(readFileSync(RAIZ + pasta + nome, 'utf8'), new RegExp(`^namespace Modules\\\\${namespace}\\\\`, 'm'), pasta + nome);
        }
    }
});

test('pacote: o manifesto só tem as rotas da Topologia Viva, e cada uma tem a sua classe', () => {
    const { actions } = JSON.parse(readFileSync(RAIZ + 'manifest.json', 'utf8'));
    assert.deepEqual(Object.keys(actions).filter((rota) => !rota.startsWith('topologia.viva.')), []);
    assert.deepEqual(Object.values(actions).map((a) => a.class + '.php').sort(),
        readdirSync(RAIZ + 'actions').filter((nome) => nome !== 'NetworkTopologyController.php').sort());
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
