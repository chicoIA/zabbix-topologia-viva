# 016: o painel responde com a assinatura

Pedido do mantenedor em 2026-12-27. Ele conectou o Claude Code pelo MCP (012), falou no painel do mapa e recebeu "a conversa por texto pede uma IA". A conexão estava certa: o agente da pessoa só atende na janela dele. "Faça funcionar como se fosse no modo real; quando estiver em um servidor remoto também tem de funcionar."

| RF | O que | Pronto quando |
|---|---|---|
| RF-01 | Falar no painel, por texto e por voz, com o plano do Claude de quem instalou, sem chave de API | uma imagem só traz a voz e o Claude (alvo `voz-cli`), e a resposta sai no painel |
| RF-02 | Servir em servidor remoto | instala-se pelo `docker-compose.yml` com quatro linhas no `.env`; sai por proxy e com a CA da empresa; roda em x64 e arm64, com o disco só de leitura |
| RF-03 | A pessoa lê por que a IA não respondeu, sem abrir o log | código vencido, plano, limite de uso e servidor sem saída têm frase própria, em até 30 s |
| RF-04 | Quem conectou o próprio agente sabe onde ele atende | a nota do painel e a resposta a quem fala nele dizem "na janela dele" |
| RF-05 | A IA sem ferramentas lê antes de propor | o resultado de `explicar_ligacao` e `procurar_itens` volta para ela, até duas vezes por fala |

Decisões:

- **D-01.** A assinatura já era um provedor da 005 (`IA_PROVEDOR=claude`). A 016 não cria outro caminho: junta as imagens e conserta o que faltava para usá-lo.
- **D-02.** Só o Super Admin fala com ela: a assinatura é de uma pessoa. A equipe segue com o agente de cada um (RD-33) ou com uma API por chave.
- **D-03.** Fora, por ora: o painel mandar a fala para o Claude Code aberto na máquina da pessoa. O recurso dele para isso (*channels*) pede servidor local por `stdio`, está em prévia e, no Team, depende de quem administra a conta.
