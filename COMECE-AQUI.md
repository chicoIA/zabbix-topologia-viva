# Comece aqui

As especificações estão prontas. Uma conta do Claude escreve o código; a outra, ligada ao Zabbix, implanta e testa.

## 1. Conta que escreve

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

O primeiro sinal de que deu certo é o teste do gabarito, na 002: 14 hosts fictícios que precisam virar exatamente 11 ligações.

## 2. Conta que testa

Peça: *"teste a feature 001 conforme o BANCADA.md"*. Antes, uma única vez:

1. **Ligue o GitHub Actions:** aba *Actions* → *I understand my workflows, go ahead and enable them*. Forks nascem sem isso, e a imagem não é publicada.
2. **Preencha o `.env`** (criado a partir de `.env.exemplo`, na 001): token de API de um usuário **somente leitura** do Zabbix e, na 005, URL, chave e modelo do Thinker. Nunca na conversa.
3. Depois da primeira imagem, em *Packages → Package settings*, torne-a pública, ou faça `docker login ghcr.io` no servidor.

## Piloto que já está no Zabbix

O template `TV Piloto Vizinhanca LLDP by SNMP` está vinculado a 5 hosts: dois walks por hora, só leitura. Fica até a 004, quando a bancada o troca pelo definitivo com *Desvincular e limpar*.
