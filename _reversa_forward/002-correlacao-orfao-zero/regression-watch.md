# Regression watch: Correlação e órfão zero

> Identificador: `002-correlacao-orfao-zero`

| ID | Origem (arquivo, seção) | Regra esperada após mudança | Tipo de verificação | Sinal de violação |
|---|---|---|---|---|
| W001 | `_reversa_sdd/domain.md`, RD-17 | a ligação da porta com o próprio segmento não gera conflito | presença | `conflito: true` em ligação de host com `segmento:*` |
| W002 | `_reversa_sdd/domain.md`, RD-18 | interface VLAN com vários vizinhos não vira segmento nem uma ligação para cada um | presença | nó `segmento:<host>:<vlan>` na resposta, ou ligação `lldp` ou `ssh` virtual com cada um dos que dividem a VLAN |
| W003 | `_reversa_sdd/domain.md`, RD-20 | anúncio de hoje na porta descarta a lembrança não vista hoje | redação | ligação antiga e nova na mesma porta por até 7 dias |
| W004 | `_reversa_sdd/domain.md`, RD-26 | porta remota anunciada só entra com forma de porta | redação | texto livre de vizinho em `porta_b` ou em `prova.texto` |
| W005 | `_reversa_sdd/domain.md`, RD-02 | nome exato e IP casam com menos de 4 letras | redação | host de nome curto sem nenhuma ligação por nome |

## Histórico de re-extrações

## Arquivadas

## Observações

Sem peso de regressão até uma extração confirmar:

- RF-01 a RF-11 da 002, cobertos por `agente/tests/test_gabarito.py` e `test_correlacao.py`.
- O gabarito: 14 hosts fictícios viram exatamente 11 ligações, com cobertura 14 / 12 / 2.
