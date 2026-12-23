# Legacy impact: Investigador de IA

> Identificador: `005-investigador-ia`
> Data: `2026-12-23`
> Política de edição no momento da execução: `allowLegacyEdits: true`, `allowedPaths: []` (projeto inteiro liberado)

## Arquivos afetados

| Arquivo afetado | Componente | Tipo | Severidade | Justificativa |
|---|---|---|---|---|
| `agente/ia.py`, `agente/investigador.py`, `agente/prompts/investigador.md` | Agente (`architecture.md` §3) | componente-novo | HIGH | provedores, laço de ferramentas, higienização, validador, fila e cache; é por aqui que dado sairia da rede |
| `agente/config.py`, `agente/servidor.py`, `agente/correlacao.py`, `agente/provas.py` | Agente | regra-nova | MEDIUM | variáveis `IA_*`, linha de execução própria do investigador e propostas `ia` no funil |
| `agente/Dockerfile`, `.github/workflows/imagem.yml` | Empacotamento | regra-nova | LOW | alvo `cli` e imagem de sufixo `-cli`; a imagem padrão continua sem Node |
| `.env.exemplo`, `agente/README.md` | Documentação | regra-nova | LOW | variáveis da IA |
| `_reversa_sdd/domain.md` | Domínio | regra-alterada | MEDIUM | RD-15, RD-17, RD-26 e RD-28 (ver "Modificadas") |

## Diff conceitual

**Agente.** Depois de cada ciclo de estrutura, em outra linha de execução, o investigador pega só os casos que as regras não fecharam. Tudo que vai para a IA passa antes por uma função de higienização. Cada proposta é conferida: o host existe, foi mostrado no caso, a prova citada existe literalmente no material e a confiança não passa de 60. Com a IA fora, o mapa é o das regras, idêntico ao gabarito.

**Empacotamento.** As CLIs do Claude e do Codex ficam em imagem separada.

## Preservadas

- O gabarito da 002, idêntico com `IA_PROVEDOR=nenhum` (teste).
- A imagem padrão do agente, pequena e sem Node.

## Modificadas

- **RD-15:** a prova `ia` entra com a confiança da proposta, até 60, e não soma ponto nenhum.
- **RD-17:** proposta da `ia` não abre conflito em porta física que as regras já ligaram a outro host. É decisão nova; o mantenedor confirma.
- **RD-26:** número com 6 dígitos ou mais vira `[…]` antes de ir à IA (telefone, documento, circuito), também quando escrito com pontuação.
- **RD-28:** qualquer rejeição no par barra toda proposta da `ia` para aquele par.
