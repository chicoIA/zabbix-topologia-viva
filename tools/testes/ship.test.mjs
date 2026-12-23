// SPDX-License-Identifier: AGPL-3.0-or-later
// scripts/ship.sh (feature 001, RF-08): o script roda de verdade, em um repositório descartável com origem local.
// `git` e `npm version` são os reais. `gh`, `npm run`, o Python do .venv e `sleep` são dublês que só anotam a chamada.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { chmodSync, copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const RAIZ = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const NPM_REAL = execFileSync('sh', ['-c', 'command -v npm'], { encoding: 'utf8' }).trim();

const DUBLES = {
    gh: '[ "$1 $2" = "run list" ] && echo "concluído"\nexit 0',
    npm: '[ "$1" = version ] && exec "$NPM_REAL" "$@"\n[ "$1 $2" != "run ${SHIP_FALHA:-}" ]',
    sleep: 'exit 0',
};

function dublê(caminho, corpo) {
    writeFileSync(caminho, `#!/bin/sh\necho "$(basename "$0") $*" >>"$SHIP_LOG"\n${corpo}\n`);
    chmodSync(caminho, 0o755);
}

// Monta o repositório descartável na versão herdada (5.6.50), já com um commit na origem.
function bancada(t) {
    const base = mkdtempSync(join(tmpdir(), 'tv-ship-'));
    t.after(() => rmSync(base, { recursive: true, force: true }));
    const repo = join(base, 'repo');
    const origem = join(base, 'origem.git');
    const log = join(base, 'chamadas.log');
    for (const pasta of ['dubles', 'repo/scripts', 'repo/agente', 'repo/.venv/bin', 'repo/node_modules']) {
        mkdirSync(join(base, pasta), { recursive: true });
    }
    for (const [nome, corpo] of Object.entries(DUBLES)) dublê(join(base, 'dubles', nome), corpo);
    dublê(join(repo, '.venv/bin/python'), 'exit 0');
    copyFileSync(join(RAIZ, 'scripts/ship.sh'), join(repo, 'scripts/ship.sh'));
    writeFileSync(join(repo, 'agente/requirements-teste.txt'), '');
    writeFileSync(join(repo, '.gitignore'), '.venv/\n');
    writeFileSync(join(repo, 'manifest.json'), '{\n    "version": "5.6.50"\n}\n');
    const pacote = { name: 'descartavel', version: '5.6.50' };
    writeFileSync(join(repo, 'package.json'), JSON.stringify(pacote, null, 2) + '\n');
    writeFileSync(join(repo, 'package-lock.json'),
        JSON.stringify({ ...pacote, lockfileVersion: 3, requires: true, packages: { '': pacote } }, null, 2) + '\n');
    writeFileSync(log, '');

    // Sem as variáveis `npm_*` e `GIT_*` de quem chamou: o teste roda dentro de `npm run` e, às vezes, de um gancho do git.
    const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^(npm_|GIT_)/i.test(k)));
    Object.assign(env, {
        PATH: join(base, 'dubles') + ':' + process.env.PATH,
        SHIP_LOG: log,
        NPM_REAL,
        GIT_CONFIG_GLOBAL: '/dev/null',
        GIT_CONFIG_NOSYSTEM: '1',
        GIT_AUTHOR_NAME: 'Teste', GIT_AUTHOR_EMAIL: 'teste@example.com',
        GIT_COMMITTER_NAME: 'Teste', GIT_COMMITTER_EMAIL: 'teste@example.com',
    });
    const git = (...args) => execFileSync('git', args, { cwd: repo, env, encoding: 'utf8' }).trim();
    execFileSync('git', ['init', '-q', '--bare', '-b', 'main', origem], { env });
    git('init', '-q', '-b', 'main');
    git('add', '-A');
    git('commit', '-q', '-m', 'chore: início');
    git('remote', 'add', 'origin', origem);
    git('push', '-q', 'origin', 'main');

    return {
        repo,
        git,
        ship: (args, extra = {}) => spawnSync('bash', ['scripts/ship.sh', ...args],
            { cwd: repo, env: { ...env, ...extra }, encoding: 'utf8' }),
        // Só o que interessa da ordem: testes, portões e a release.
        chamadas: () => readFileSync(log, 'utf8').split('\n')
            .filter((l) => /^(python -m unittest|npm run|gh release)/.test(l)),
        versao: (arquivo) => JSON.parse(readFileSync(join(repo, arquivo), 'utf8')).version,
    };
}

test('RF-08: testes do agente e do JS, build e pacote antes de versão, tag e release', (t) => {
    const b = bancada(t);
    const r = b.ship(['feat: primeira versão']);
    assert.equal(r.status, 0, r.stderr);
    assert.deepEqual(b.chamadas(), [
        'python -m unittest discover -s agente/tests -t .',
        'npm run ci:viva',
        'npm run ci:eslint',
        'npm run build',
        'npm run ci:package',
        'gh release create v6.0.0 --verify-tag --latest --title v6.0.0 --notes feat: primeira versão',
    ]);
    // O fork herdou a 5.x: a primeira versão própria é a 6.0.0, nos três arquivos.
    for (const arquivo of ['manifest.json', 'package.json', 'package-lock.json']) {
        assert.equal(b.versao(arquivo), '6.0.0', arquivo);
    }
    assert.equal(b.git('status', '--porcelain'), '');
    assert.equal(b.git('log', '-1', '--format=%s', 'origin/main'), 'feat: primeira versão');
    assert.equal(b.git('ls-remote', '--tags', 'origin', 'v6.0.0').split('\t')[0], b.git('rev-parse', 'origin/main'));

    assert.equal(b.ship(['feat: segunda', 'minor']).status, 0);
    assert.equal(b.versao('manifest.json'), '6.1.0');
    const notas = readFileSync(join(b.repo, 'NOTAS.md'), 'utf8');
    assert.match(notas, /^# Notas de versão\n\n## v6\.1\.0 \(\d{4}-\d\d-\d\d\)\n\n- feat: segunda\n\n## v6\.0\.0 \(\d{4}-\d\d-\d\d\)\n\n- feat: primeira versão\n/);
});

test('RF-08: com os testes de JS vermelhos, nada é publicado', (t) => {
    const b = bancada(t);
    const r = b.ship(['feat: não sai'], { SHIP_FALHA: 'ci:viva' });
    assert.notEqual(r.status, 0);
    assert.equal(b.chamadas().at(-1), 'npm run ci:viva');
    assert.equal(b.versao('manifest.json'), '5.6.50');
    assert.equal(b.git('status', '--porcelain'), '');
    assert.equal(b.git('ls-remote', '--tags', 'origin'), '');
    assert.equal(b.git('log', '-1', '--format=%s', 'origin/main'), 'chore: início');
});
