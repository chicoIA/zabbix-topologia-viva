# Comece aqui

As especificações estão prontas. Falta codificar.

## 1. Preparar (só você pode fazer)

1. **Liberar a escrita do Reversa.** Ele se recusa a codificar enquanto isto não for editado à mão. Em `.reversa/reversa-config.json`:

   ```json
   {"version": 1, "allowLegacyEdits": true, "allowedPaths": []}
   ```

   Lista vazia libera o projeto inteiro. É o adequado aqui: as features tocam a raiz, `actions/`, `assets/`, `views/`, `topology/`, `templates/` e `.github/`.

2. **Ligar o GitHub Actions:** aba *Actions* do repositório → *I understand my workflows, go ahead and enable them*. Forks nascem com isso desligado, e sem isso a imagem não é publicada.

3. **Para rodar com dados reais** (a partir da 002): no Zabbix, um usuário com papel somente leitura e um token de API dele. Vai no `.env`, nunca na conversa.

4. **Para a IA** (na 005): URL, chave e modelo do Thinker, também no `.env`.

## 2. Codificar

Com a outra conta, na pasta do projeto:

```
/reversa-forward-autonomous features 1 a 6, sem parar nas dúvidas
```

Ou uma por vez, começando pela 001: `/reversa-coding`.

A primeira prova de que deu certo é o teste do gabarito, na 002: 14 hosts fictícios que precisam virar exatamente 11 ligações.

## 3. Depois da primeira imagem

O pacote no GHCR nasce privado. Em *Packages → zabbix-topologia-viva → Package settings*, torne público, ou faça `docker login ghcr.io` no servidor.

## Piloto que já está no Zabbix

Existe no seu Zabbix o template `TV Piloto Vizinhanca LLDP by SNMP`, vinculado a 5 hosts: dois walks por hora, só leitura. Pode ficar até a 004. Antes de vincular o template definitivo, use *Desvincular e limpar* nesses hosts e apague o template.
