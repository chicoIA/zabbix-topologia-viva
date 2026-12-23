# Regression watch: Mesa de investigação (A2UI)

> Identificador: `006-mesa-a2ui`

| ID | Origem (arquivo, seção) | Regra esperada após mudança | Tipo de verificação | Sinal de violação |
|---|---|---|---|---|
| W001 | `_reversa_sdd/architecture.md`, §2, Fronteiras | na mesa, o agente só cita host que está em `usuario.hosts`; nas rotas `GET` continua sem recorte | presença | resposta de `POST /api/v1/a2ui` para usuário comum com nome, porta ou prova de host fora da lista |
| W002 | `_reversa_sdd/contratos/http-agente.md`, rota `a2ui` | decisão e superfície que não seja `dossie` exigem `super`; o portão do PHP barra antes, com `403` | presença | decisão gravada com autor que não é Super Admin |
| W003 | `_reversa_sdd/architecture.md`, §2, Mesa | a mesa não é carregada antes de alguém abrir | redação | `nt-mesa.js` citado na view ou dentro do `nt-viva.js` |
| W004 | `_reversa_sdd/domain.md`, RD-27 | texto da rede e da IA entra na mesa só como valor de dado | presença | nome de host, descrição ou motivo da IA escrito como literal de componente, fora do `dataModel` |

## Histórico de re-extrações

## Arquivadas

## Observações

Sem peso de regressão até uma extração confirmar:

- Decisão já gravada não é trocada por pedido repetido (RF-02): a resposta explica e mostra a próxima da fila.
- RF-01 a RF-08 da 006, cobertos por `agente/tests/test_mesa.py`, `tests/PortaoMesaTest.php` e `tools/testes/mesa.test.mjs`, todos sem rede.
- O pacote da mesa cabe em 250 KB comprimido e a página abre sem baixá-lo (dois testes em `tools/testes/mesa.test.mjs`).
- Navegador nos dois temas, usuário restrito e a volta inteira pelo PHP com o agente de verdade ficam para a bancada (`BANCADA.md`).
