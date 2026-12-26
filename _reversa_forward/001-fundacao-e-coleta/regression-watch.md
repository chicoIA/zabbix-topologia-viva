# Regression watch: Fundação e coleta

> Identificador: `001-fundacao-e-coleta`

| ID | Origem (arquivo, seção) | Regra esperada após mudança | Tipo de verificação | Sinal de violação |
|---|---|---|---|---|
| W002 | `_reversa_sdd/domain.md`, RD-09 | ignora `lo` e `lo<n>`, não `lo*` | redação | interface de nome livre começada por "lo" sumir da resposta |

## Histórico de re-extrações

## Arquivadas

- W001 (o aviso de versão consulta as releases deste fork): `NetworkTopologyUpdateCheck` saiu na 013, com a tela herdada.

## Observações

Sem peso de regressão, porque ainda não foram confirmados por extração sobre o código novo:

- RF-01 a RF-08 da 001, cobertos por `agente/tests/` (19 testes).
- RF-03 em especial: o cliente recusa qualquer método que não seja `*.get` ou `apiinfo.version` antes da rede.
