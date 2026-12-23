# Prova: A2UI 1.0 com componente próprio, em página comum

`npm install --ignore-scripts && npm run build && python3 -m http.server 18977 --bind 127.0.0.1`, e abra `/prova.html`.

Esperado: o cartão mostra `SWT-A · sfp1 ⇄ SWT-B · 100GE0/0/1`; clicar em **Aceitar** põe em `window.acoes` um item com `name: "aceitar_ligacao"` e `context: {id: "L1"}`.

Sem os dois `--alias` do `package.json`, a mesma página mostra `[object Object]` e o botão lança `is not a function`. Teste repetido com o catálogo oficial, sem componente próprio: mesmo defeito.
