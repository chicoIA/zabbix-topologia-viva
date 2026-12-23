# Regression watch: Escada de coleta

> Identificador: `004-escada-de-coleta`

| ID | Origem (arquivo, seção) | Regra esperada após mudança | Tipo de verificação | Sinal de violação |
|---|---|---|---|---|
| W001 | `_reversa_sdd/domain.md`, RD-14 | itens SSH são achados por `ssh.run[tv.ssh.*` | redação | host com o template SSH vinculado e nenhuma prova `ssh` |
| W002 | `_reversa_sdd/domain.md`, RD-11 | bridge e VLAN não servem de porta-mãe pela regra 1 | redação | segunda ligação entre os mesmos hosts por causa de VLAN |
| W003 | `_reversa_sdd/domain.md`, RD-19 | walk só com aviso do SNMP conta como vazio | presença | host que nunca chega ao degrau `liberar_mib` |

## Histórico de re-extrações

## Arquivadas

## Observações

Sem peso de regressão até uma extração confirmar:

- RF-01 a RF-07 da 004, cobertos por `agente/tests/test_coleta.py`, `test_ssh.py` e `tools/testes/escada.test.mjs`.
- Os formatos de saída SSH vêm dos manuais. Nenhum foi conferido em equipamento; as dúvidas estão em `BANCADA.md` e no fim de `agente/tests/fixtures/ssh/LEIA.md`.
