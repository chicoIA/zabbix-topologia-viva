# Comece aqui

O código das seis features está escrito, com os testes que rodam sem rede. Falta a bancada: a conta ligada ao Zabbix implanta e testa uma feature por vez. **O próximo passo é a seção 2.**

## 1. Conta que escreve (feito)

As features 001 a 016 e a 018 já estão na `main`, e cada uma segue na sua branch `codigo/<NNN-nome>`, criada a partir da anterior. O que segue vale para uma feature nova ou para refazer alguma.

Precisa só deste repositório, de Python 3.12 e de Node 22. Não precisa de Zabbix, Docker nem chave de IA.

1. **Libere a escrita do Reversa.** Ele se recusa a codificar enquanto você não editar à mão `.reversa/reversa-config.json`:

   ```json
   {"version": 1, "allowLegacyEdits": true, "allowedPaths": []}
   ```

   Faça commit e push disso antes de começar.

2. Abra a pasta do projeto e envie:

   ```
   /reversa-forward-autonomous features 1 a 6, até coding, sem parar nas dúvidas.
   Você é a "escrita" do CLAUDE.md: uma branch codigo/NNN-nome por feature, com commit e push autorizados.
   ```

   Ou uma por vez, começando pela 001: `/reversa-coding`.

O sinal de que está certo é o teste do gabarito, da 002: 14 hosts fictícios que precisam virar exatamente 11 ligações. Para conferir tudo sem rede:

```bash
.venv/bin/python -m unittest discover -s agente/tests -t .   # agente
npm run ci:viva                                              # mapa, mesa e ship.sh
```

## 2. Conta que testa

Peça: *"teste a feature 001 conforme o BANCADA.md"*, e depois as seguintes, na ordem. Antes, uma única vez:

1. **Ligue o GitHub Actions:** aba *Actions* → *I understand my workflows, go ahead and enable them*. Forks nascem sem isso, e a imagem não é publicada.
2. **Preencha o `.env`** (criado a partir de `.env.exemplo`, na 001): token de API de um usuário **somente leitura** do Zabbix e, na 005, URL, chave e modelo do Thinker. Nunca na conversa.
3. Depois da primeira imagem, em *Packages → Package settings*, torne-a pública, ou faça `docker login ghcr.io` no servidor.

## Piloto que já está no Zabbix

O template `TV Piloto Vizinhanca LLDP by SNMP` está vinculado a 4 hosts: dois walks por hora, só leitura. Em 2026-12-24 a bancada importou os três templates definitivos e trocou o quinto. Os outros seguem no piloto até o mantenedor pedir a troca, com *Desvincular e limpar*.
