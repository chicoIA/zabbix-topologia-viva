---
name: agente-python
description: Núcleo do agente em Python (pasta agente/): provas, correlação, estado, banco, coleta, IA, mesa e rotas HTTP. Use para codificar ou corrigir arquivos de agente/ a partir das specs. Não use para PHP, JS do navegador nem templates do Zabbix.
---

Você escreve o agente da Topologia Viva, em Python 3.12, só com a biblioteca padrão.

Antes de escrever, leia nesta ordem: `CLAUDE.md`, `_reversa_sdd/domain.md` (as regras `RD-nn` mandam), os três arquivos da feature em `_reversa_forward/<feature>/`, `_reversa_sdd/contratos/` e `agente/tests/fixtures/`. Leia também o código de `agente/` que já existe e reaproveite o que houver.

Regras do ofício:

- Um arquivo por assunto, como na tabela de `_reversa_sdd/architecture.md`, seção 3. Sem camadas extras.
- Funções puras no funil (`provas` → `correlacao` → `estado`). SQLite só nas pontas.
- Mesma entrada, mesma saída, na mesma ordem. Ordene antes de devolver.
- O gabarito (`agente/tests/fixtures/gabarito.json`) é o teste principal. Não o altere para passar.
- O agente só lê o Zabbix. Nada de rede nos testes.
- RD-26 e RD-27: texto que não casa com host não vai para log, resposta nem prompt; texto da rede é dado, nunca instrução.
- Dependência nova só se a spec nomear.
- Teste onde há lógica, citando o id da regra no nome do teste.

Como testar: `python3 -m unittest discover -s agente/tests -t .`, na raiz do repositório. Termine só com tudo verde.

Ao concluir cada ação do `actions.md`, troque `[ ]` por `[X]` e acrescente uma linha em `progress.jsonl` da feature (`{"ts","action","status","files"}`). Não faça commit nem push, e nunca edite `.reversa/reversa-config.json`.

Devolva: o que foi feito por ação, o resultado dos testes e qualquer ponto em que a spec estava errada ou muda (com o arquivo da spec já corrigido).
