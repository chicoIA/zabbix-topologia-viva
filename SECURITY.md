# Segurança

Este documento é do fork [Topologia Viva](https://github.com/chicoIA/zabbix-topologia-viva).

## Como avisar de uma falha

**Não abra uma issue:** ela é pública, e a falha ficaria conhecida antes do conserto.

Use o aviso privado do GitHub: aba **Security** do repositório, [**Report a vulnerability**](https://github.com/chicoIA/zabbix-topologia-viva/security/advisories/new). Só quem cuida do repositório lê. Se o botão não aparecer, o aviso privado ainda não foi ligado: abra uma issue pedindo um canal privado, sem dizer qual é a falha.

Ajuda contar:

- a versão do módulo (`manifest.json`), a do Zabbix e a do PHP;
- o caminho mais curto para repetir;
- o que um atacante ganha com ela.

Não mande nome, IP nem outro dado da sua rede.

O projeto é de uma pessoa só: não há prazo prometido, mas falha de segurança passa na frente. O conserto sai na versão mais nova, e não nas anteriores.

> **Para o dono do repositório:** o aviso privado nasce desligado. Ligue-o em *Settings → Advanced Security → Private vulnerability reporting*.

## O que este documento cobre

O módulo (`actions/`, `topology/`, `views/` e `assets/`), o agente (`agente/`), os templates e os scripts.

Falha no Zabbix vai para a [Zabbix](https://www.zabbix.com/security), e a de uma biblioteca, para quem a faz ([THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md)). Se ela também existe no [projeto original](https://github.com/linuser/zabbix-network-topology), avise lá também, pelo `SECURITY.md` dele.

## O que o projeto promete

- **O agente só lê o Zabbix.** Ele recusa qualquer método da API que não seja de leitura.
- **Cada pessoa só recebe o que enxerga no Zabbix.** Quem filtra é o PHP, no servidor, com a permissão dela. O que ela não enxerga responde igual ao que não existe.
- **Escrever pede POST, token CSRF do Zabbix e a permissão conferida no servidor.**
- **O token do agente não volta ao navegador.** Ele fica na configuração do módulo, que o Super Admin também alcança pela API do Zabbix.
- **Texto da rede é dado, nunca HTML.** Nome de vizinho, descrição de porta e resposta de IA entram na tela como texto. Dois portões conferem isso (`ci:xss` e `ci:eslint`).

Achou um lugar que quebra uma dessas promessas? É uma falha, mesmo sem um ataque pronto.
