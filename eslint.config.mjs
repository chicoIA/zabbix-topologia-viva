// ESLint: guarda contra HTML montado com valor de fora.
//
// O tools/check-xss.sh procura por linha de texto e não segue um valor de uma
// função para outra. O eslint-plugin-no-unsanitized olha a expressão: texto fixo
// passa, valor variável não. Não há lista de exceções: ponha o valor por
// textContent, ou passe-o por esc() antes.

import noUnsanitized from 'eslint-plugin-no-unsanitized';

export default [
    {
        files: ['assets/js/**/*.js'],

        // Nicht pruefen: das gebaute Bundle und die eingebundenen Fremd-Libs.
        ignores: [
            'assets/js/dist/**',
            'assets/js/cytoscape.min.js',
        ],

        languageOptions: {
            ecmaVersion: 2019,
            sourceType: 'module',

            // Ausdrueckliche Liste statt des 'globals'-Pakets: der Build haengt
            // an esbuild und sonst nichts, und eine Abhaengigkeit fuer eine
            // Lint-Regel waere der falsche Tausch. Die Liste ist ausserdem
            // Dokumentation — sie sagt, welche Fremd-Globals dieses Modul
            // ueberhaupt voraussetzt: Browser und Cytoscape.
            globals: {
                window: 'readonly', document: 'readonly', console: 'readonly',
                navigator: 'readonly', localStorage: 'readonly',
                setTimeout: 'readonly', clearTimeout: 'readonly',
                setInterval: 'readonly', clearInterval: 'readonly',
                requestAnimationFrame: 'readonly', cancelAnimationFrame: 'readonly',
                fetch: 'readonly', URL: 'readonly', URLSearchParams: 'readonly',
                Blob: 'readonly', FileReader: 'readonly', Event: 'readonly', CSS: 'readonly',
                ResizeObserver: 'readonly', btoa: 'readonly',
                confirm: 'readonly', prompt: 'readonly',
                cytoscape: 'readonly',
            },
        },

        plugins: {
            'no-unsanitized': noUnsanitized,
        },

        rules: {
            // esc() ist die Escaping-Konvention des Moduls — Aufrufe davon gelten
            // als sicher, alles andere Dynamische nicht.
            'no-unsanitized/property': ['error', { escape: { methods: ['esc'] } }],
            'no-unsanitized/method':   ['error', { escape: { methods: ['esc'] } }],

            // O esbuild empacota sem reclamar um nome que ninguém importou: ele só
            // falha na tela de quem abre aquela parte da página.
            'no-undef': 'error',
        },
    },
];
