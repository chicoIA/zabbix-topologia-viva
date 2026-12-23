# Regression watch: Investigador de IA

> Identificador: `005-investigador-ia`

| ID | Origem (arquivo, seção) | Regra esperada após mudança | Tipo de verificação | Sinal de violação |
|---|---|---|---|---|
| W001 | `_reversa_sdd/domain.md`, RD-26 | todo prompt passa pela função única de higienização | presença | caminho que monta corpo para a IA sem chamar `investigador.higienizar` |
| W002 | `_reversa_sdd/domain.md`, RD-15 | a `ia` sozinha não passa de 60 e não soma pontos | redação | ligação só de `ia` com veredito `confirmada` |
| W003 | `_reversa_sdd/domain.md`, RD-17 | proposta da `ia` não tira pontos de ligação das regras | redação | `conflito: true` em ligação das regras por causa de prova `ia` |
| W004 | `_reversa_sdd/domain.md`, RD-28 | par rejeitado não volta pela `ia` | presença | ligação rejeitada de volta ao mapa com fonte `ia` |

## Histórico de re-extrações

## Arquivadas

## Observações

Sem peso de regressão até uma extração confirmar:

- RF-01 a RF-10 da 005, cobertos por `agente/tests/test_investigador.py` e `test_ia.py`, com servidor falso local e executável falso no lugar das CLIs.
- Nenhuma IA de verdade foi chamada. Thinker, Claude e Codex reais ficam para a bancada (`BANCADA.md`).
