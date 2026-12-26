# Roadmap da 014

## 1. Decisões

| # | Decisão | Por quê |
|---|---|---|
| D-01 | O mapa por tag é um mapa criado (`manual`), que além de `hosts` guarda `tags`. O agente resolve as tags a cada ciclo | a foto do momento envelheceria calada; o mapa criado já tem nome, edição, exclusão e permissão |
| D-02 | Várias tags no mesmo mapa somam (OU). Valor vazio quer dizer "qualquer valor" | é "juntar os hosts de"; E entre tags fica para quando alguém pedir |
| D-03 | Só a tag do cadastro do host vale, como na RD-30. A `tv:mapa` continua valendo como está | regra do mantenedor de 2026-12-24 |
| D-04 | A lista de tags vem do agente, que conhece as visões (RD-02) e é quem resolve o mapa. Só o Super Admin a recebe | o número que a tela mostra é o que o mapa vai ter |
| D-05 | O motor de voz é o `hex service --embedded` (Hex, MIT), filho do processo do agente: endereço local, porta sorteada e token que só o pai recebe. Entra pelo alvo `voz` do Dockerfile; a imagem padrão não muda | é a parte do Hex feita para ser embutida, e não abre porta nenhuma na rede |
| D-06 | Modelo padrão `parakeet_v3`: 25 línguas, português entre elas, e roda em CPU. `VOZ_MODELO` troca | medido em 2026-12-26: uma fala em pt-BR com pausas de 2,5 s saiu inteira |
| D-07 | O navegador grava com `MediaRecorder`, converte para WAV PCM de 16 bits, mono, 16 kHz, e manda inteiro quando a pessoa para, em `multipart/form-data` | é o formato que o Hex aceita, e a gravação inteira não tem como ser cortada por uma pausa. Em multipart, 2 minutos são sempre 4,9 MiB; no formulário comum, iam de 6 a quase 9, conforme o som |
| D-08 | O agente, o módulo e o motor não gravam áudio nem texto em disco ou em log. O servidor web e o PHP podem pôr o corpo do pedido em arquivo temporário enquanto o atendem, como em todo formulário grande, e o apagam em seguida | é a fala de uma pessoa |
| D-09 | Sem voz no servidor, a do navegador continua, com o aviso de antes e uma linha sempre à vista que diz quem ouve, e passa a ouvir até a pessoa parar | quem não instalou o motor não perde a voz |

## 2. Contrato: mapa por tag

- `GET /api/v1/tags` (agente, token do módulo) → `{"tags":[{"tag":"pop","valor":"Centro","hosts":["101","102"]}]}`: uma linha por par de tag e valor da aba Tags do host, em ordem de tag e valor, com os hostids principais (RD-02) em ordem. `tv:mapa`, `tv:sem-lldp-snmp`, `nt:uplink` e `nt:parent` ficam de fora: já têm função própria.
- `topologia.viva.dados?recurso=tags` (PHP) → o mesmo corpo, só para o Super Admin; para os outros, `nao_encontrado`.
- `salvar_mapa` ganha `tags`, opcional: lista de até 20 `{"tag":"pop","valor":"Centro"}`, sem repetição, tag de 1 a 255 caracteres e valor de 0 a 255. `hosts` passa a aceitar lista vazia **se** houver tag. Host que só está no mapa pela tag não vai em `hosts`.
- Em `/api/v1/mapas`, o mapa criado com tag leva `tags` e, em `hosts`, o resultado (fixos mais os da tag). `fixos` traz só os escolhidos a dedo, para a tela de edição. O PHP repassa `tags` e `fixos` só ao Super Admin.
- Permissão: como todo mapa criado, só aparece para quem enxerga todos os hosts dele (RD-30).
- Mapa cuja tag não está em mais nenhum host fica guardado, aparece na aba Mapas da mesa, onde se apaga, e volta sozinho quando um host ganhar a tag.

## 3. Contrato: voz

- `.env` do agente: `VOZ_PROVEDOR` = `hex` ou `nenhum` (padrão `nenhum`); `VOZ_MODELO` (padrão `parakeet_v3`); `VOZ_COMANDO` (padrão `hex`). Os dados do Hex ficam em `DADOS_DIR/voz` (`HEX_APPLICATION_SUPPORT_DIR`), e o modelo em `DADOS_DIR/voz/models`. Quem não tem internet no servidor copia o arquivo para lá.
- O agente sobe o filho em segundo plano, prepara o modelo (o Hex baixa o que faltar) e só então a voz fica `pronta`. Se o filho morre, sobe de novo sozinho, sem esperar a fala seguinte: com a voz fora, a página usa a do navegador, e essa fala não chegaria. Na terceira morte sem nenhuma fala transcrita, se não subiu, ou se falta o modelo ou o detector de fala (`silero-vad`, sem o qual ruído vira frase), a voz fica `indisponivel` e ele tenta de novo a cada 5 minutos. O motor usa até 4 núcleos, com prioridade baixa. Nada disso derruba o agente.
- O estado da conversa ganha `"voz"`: `"pronta"`, `"preparando"`, `"indisponivel"` ou `"nenhuma"`.
- `POST /api/v1/voz` (agente, token do módulo): `{"audio":"<WAV em base64>"}` → `{"texto":"…"}`; texto vazio quer dizer que não havia fala. 400 fora do formato (`pedido_invalido`) ou acima de 2 min 10 s (`audio_longo`); 503 com voz que não está pronta (`voz_nenhuma`, `voz_preparando`, `voz_indisponivel`), ou ocupada por mais de 20 s com outra fala (`voz_ocupada`). Em 80 s, com a espera, desiste. Não pega a trava da mesa e da conversa: a transcrição não para o mapa dos outros.
- `topologia.viva.voz` (PHP, POST de formulário: `audio`, `nt_csrf`): qualquer usuário logado que não seja convidado → `{"texto":"…"}` ou `{"erro","detalhe"}`, com os códigos do agente e a frase do PHP. O convidado recebe `403 proibido`, e o estado da conversa dele diz sempre `"voz":"nenhuma"`. O PHP espera até 90 s: o prazo do navegador precisa ser maior.
- `cfg.urls.voz` e `cfg.csrf.voz` na página; o token vem vazio para o convidado.
- A fala vai até 3.000 caracteres (era 1.000): é o que cabe em 2 minutos.
