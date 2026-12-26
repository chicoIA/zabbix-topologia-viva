# 014: voz no servidor e mapa por tag de host

Pedido do mantenedor em 2026-12-26, depois de usar a tela da 013 na demonstração.

| RF | O que ele pediu | Pronto quando |
|---|---|---|
| RF-01 | "no lugar de *de pé*, coloque UP" | nenhum texto de estado, na tela, na mesa ou na prova da sessão, diz "de pé" |
| RF-02 | "tem de ter opção de criar por tag de host, pra que possa adicionar os hosts de um grupo por tag" | no Criar mapa, a pessoa escolhe uma tag que já existe nos hosts, com valor ou com qualquer valor, e os hosts dela entram; quem ganha a tag depois entra sozinho, e quem a perde sai |
| RF-03 | "a fala do agente está cortando no meio, não deixa ficar completo" | pausa não encerra a fala: só o botão, o limite de 2 minutos, que a tela mostra, ou fechar o painel. O botão que para é o que começou, no mesmo lugar. Nada do que foi dito some calado: a frase que não pode sair espera no campo. A resposta lida em voz alta vai até o fim |
| RF-04 | "implemente no backend partes do projeto Hex pra deixar esta captura de voz rodando on-premises" | o áudio vai do navegador ao Zabbix e dele ao agente, que o transcreve com o motor do Hex dentro do próprio container; nada sai para a internet na hora da fala |
| RF-05 | "o mapa novo que criei não apareceu no mapa total; os novos mapas devem aparecer e o que é retirado deve sumir" | no mapa total, o mapa criado tem moldura com todos os hosts dele, mesmo quando mapas do Zabbix menores têm os mesmos hosts. Cada host aparece uma vez só, e o mapa que fica sem nenhum tem o nome escrito na moldura em que eles estão. Apagado o mapa, a moldura some e as do Zabbix voltam; tirado um host, ele sai dela. Tudo sem recarregar a página |

Fora do escopo: voz sintetizada no servidor (o Hex só transcreve), transcrição parcial enquanto a pessoa fala, vocabulário próprio da rede.
