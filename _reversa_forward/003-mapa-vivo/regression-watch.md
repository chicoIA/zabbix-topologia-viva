# Regression watch: Mapa vivo

> Identificador: `003-mapa-vivo`

| ID | Origem (arquivo, seção) | Regra esperada após mudança | Tipo de verificação | Sinal de violação |
|---|---|---|---|---|
| W001 | `_reversa_sdd/architecture.md`, §1, Menu | a entrada herdada continua em Monitoring, ao lado de "Topologia Viva" | presença | menu só com uma das duas |
| W002 | `_reversa_sdd/architecture.md`, §1, Exemplo de página | a view nova carrega o Cytoscape entre `NT_ASSIGN_GUARD.on()` e `.off()` | presença | `cytoscape.min.js` fora desse par |
| W003 | `_reversa_sdd/architecture.md`, §1, Portões de CI | `bundle-drift` compara `nt-bundle.js` e `nt-viva.js` | presença | pacote alterado sem falha no portão |
| W004 | `_reversa_sdd/architecture.md`, §2, Fronteiras | o PHP não calcula topologia; só filtra | ausência | regra de vizinhança em `actions/` ou `topology/FiltroPermissao.php` |

## Histórico de re-extrações

## Arquivadas

## Observações

Sem peso de regressão até uma extração confirmar:

- RF-01 a RF-10 da 003. RF-02 (permissão) tem 105 conferências em `tests/FiltroPermissaoTest.php`.
- Conferido no Zabbix 7.0 de teste, com o agente em modo amostra: epicentro DELTA–TETA, KAPA na sombra, faixa com "10.11-SWT-TETA parou · 1 na sombra" e proxy fora.
