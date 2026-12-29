<h1 align="center">Topologia Viva para Zabbix</h1>

<p align="center">
  O Zabbix sabe quem está vivo. Este projeto descobre <b>quem é vizinho de quem</b>, prova por quê<br>
  e mostra <b>onde a corrente arrebentou</b>.
</p>

<p align="center">
  <a href="https://github.com/chicoIA/zabbix-topologia-viva/actions/workflows/gates.yml"><img alt="Testes" src="https://github.com/chicoIA/zabbix-topologia-viva/actions/workflows/gates.yml/badge.svg?branch=main"></a>
  <img alt="Zabbix 7.0 LTS e 8.0" src="https://img.shields.io/badge/Zabbix-7.0%20LTS%20%7C%208.0-d40000">
  <a href="LICENSE"><img alt="Licença: AGPL-3.0-or-later" src="https://img.shields.io/badge/licen%C3%A7a-AGPL--3.0--or--later-blue"></a>
  <a href="#-me-pague-um-café"><img alt="Me pague um café pelo Pix" src="https://img.shields.io/badge/me%20pague%20um%20caf%C3%A9-Pix-32bcad?logo=pix&logoColor=white"></a>
</p>

<p align="center"><a href="README.md">English</a> · <b>Português (Brasil)</b></p>

![A rede inteira em um mapa, separada em submapas, com uma queda em vermelho](docs/telas/mapa.png)

<p align="center"><sub>Todos os equipamentos, endereços e números destas telas são inventados.</sub></p>

## O que faz

- **Acha os vizinhos.** Junta LLDP, CDP, SSH, OSPF, BGP, rádio, descrição de porta, mapas do Zabbix e tags de host, e mostra as provas e a confiança de cada ligação.
- **Aponta onde quebrou.** Quando algo cai, o mapa marca o equipamento que parou e deixa em cinza os que só ficaram sem caminho atrás dele.
- **Mostra o tráfego da ligação.** Clique em uma ligação e veja entrada, saída e erros em um gráfico só, com os itens que o Zabbix já coleta, em qualquer template.
- **Separa os tipos de ligação.** Física, DWDM, VPN (WireGuard, GRE, EoIP, IPsec e outras), L2VPN e LAN-to-LAN têm traço próprio. Dá para filtrar por físicas, VPN, L2VPN, virtuais, UDP e TCP. A L2VPN não é detectada: quem a define é uma pessoa.
- **Deixa a pessoa corrigir.** Tire, crie ou conserte uma ligação, ou defina o tipo de um equipamento. Tudo fica no seu rascunho até você confirmar, e dá para desfazer.
- **Conversa, se você quiser.** Pergunte sobre uma ligação por texto ou por voz, com o seu próprio agente de IA (Claude Code, Codex, OpenCode e outros) por MCP, ou com uma IA configurada no servidor. A IA é opcional e vem desligada.
- **Respeita as permissões do Zabbix.** Cada usuário vê só os hosts que já enxerga nele.

Nada é escrito nos seus equipamentos, e o agente lê o Zabbix com um token **somente leitura**.

## Telas

| Uma queda, e o que ficou atrás dela | Tráfego e erros de uma ligação |
|---|---|
| ![SWITCH-07 parou, e três equipamentos atrás dele estão em cinza](docs/telas/queda.png) | ![O dossiê da ligação, com o gráfico de tráfego da porta](docs/telas/trafego.png) |

![O painel de conversa, com uma correção esperando o Confirmar](docs/telas/conversa.png)

## Como funciona

| Peça | O que é |
|---|---|
| **Agente** ([`agente/`](agente/README.md)) | um container que lê a API do Zabbix, junta as provas, decide cada ligação e calcula o estado de cada host. Python, só com a biblioteca padrão |
| **Módulo** (este repositório, instalado como `topologia_viva`) | um módulo da tela do Zabbix que soma a página **Monitoramento → Topologia Viva**. O navegador nunca fala com o agente: quem fala é o módulo, que filtra a resposta por usuário |

## Do que precisa

- Zabbix **7.0 LTS** (PHP 8.0 ou mais novo) ou **8.0** (PHP 8.2 ou mais novo), e um usuário Super Admin.
- Docker com Docker Compose 2.24.4 ou mais novo, para o agente.
- **Google Chrome.** A página foi validada só no Chrome. Firefox, Safari e leitores de tela ainda não foram testados.

## Instalar

Siga o **[guia de instalação](docs/INSTALACAO.md)**: ele traz cada comando, o que se deve ver depois dele, a cópia de segurança e a volta atrás. Em resumo:

1. Baixe o `topologia_viva.zip` da [página de versões](https://github.com/chicoIA/zabbix-topologia-viva/releases) e descompacte na pasta `modules` do Zabbix.
2. Em *Administração → Geral → Módulos*, clique em **Diretório de digitalização** (*Scan directory*). Não ligue ainda.
3. Em *Usuários → Papéis de utilizador* (*User roles*), negue o módulo a todo papel que não deve vê-lo. **Módulo novo nasce liberado para todos.** Só então ligue.
4. Crie um usuário do Zabbix só de leitura para o agente, e um token de API.
5. Preencha o `.env` e suba o agente com `docker compose up -d`.
6. Na página, abra **Mais → Agente**, ponha o endereço e o token do agente, teste e salve.

Depois, complete a vizinhança. O agente só lê o que o Zabbix já coleta: em **Mais → Escada de coleta** está o próximo passo de cada host, e o [docs/COLETA.md](docs/COLETA.md) traz os templates de LLDP e de SSH a vincular.

Para atualizar, **primeiro o módulo, logo depois o agente**, na mesma versão e com uma cópia do banco antes: [como atualizar](docs/INSTALACAO.md#16-atualizar).

Para ver funcionando sem encostar no seu Zabbix, o [ambiente de teste](agente/tests/docker-compose.teste.yml) sobe um Zabbix 7.0, ou um 8.0, com 14 hosts inventados. Ele pede Docker e Python 3.10 ou mais novo.

```bash
git clone https://github.com/chicoIA/zabbix-topologia-viva.git && cd zabbix-topologia-viva
mkdir -p agente/tests/.amostra-teste/https
docker compose -f agente/tests/docker-compose.teste.yml up -d --build
python3 agente/tests/preparar_zabbix.py
```

Depois, abra `http://127.0.0.1:8085` (usuário `Admin`, senha `zabbix`) e vá em *Monitoring → Topologia Viva*.

## Mapas e submapas

O **mapa total** tenta juntar todos os hosts da rede. Fora dele, um submapa só existe com motivo:

- **um mapa do Zabbix**: todo mapa com hosts que você compartilhar com o usuário do agente vira um submapa, com o mesmo nome. O que tem `DESATIVADO` no nome fica de fora;
- **uma tag no host**: ponha a tag `tv:mapa` no próprio host, na aba **Etiquetas** (*Tags*) do cadastro dele, com o nome do mapa no valor. Tag de item, de trigger ou herdada de template não vale;
- **criado na página**: o Super Admin escolhe os hosts, um a um ou por qualquer tag que eles já tenham. O mapa acompanha a tag: em até 15 minutos, o host que a ganhar entra, e o que a perder sai.

No mapa total, cada host aparece uma vez só. O host que não está em nenhum submapa continua no mapa total e é achado pela busca. Os detalhes estão em [agente/README.md](agente/README.md#mapas).

**Posição dos equipamentos.** Cada pessoa arrasta no navegador dela. O Super Admin salva o desenho dele como o padrão do mapa, em **Mais → Salvar posição como padrão**, e todos passam a vê-lo assim.

**Cópia de segurança.** O agente guarda uma por dia do que as pessoas definiram. Em **Mais → Cópia de segurança**, o Super Admin baixa uma e a restaura, também em outro Zabbix: cada correção acha o equipamento pelo nome.

## Usar a sua assinatura do Claude no servidor

A imagem publicada do agente **não** traz o Claude Code nem o Codex, porque cada um tem a sua licença. Se você quer que o painel responda com a sua assinatura, monte a imagem. Ao montar, você baixa cada programa de quem o faz e aceita os termos dele:

```bash
docker build --target cli agente
```

O passo a passo do Claude Code, com a voz, está em [docs/CONVERSA.md](docs/CONVERSA.md#falar-no-painel-com-a-sua-assinatura). Por este caminho só o Super Admin conversa, porque a assinatura é de uma pessoa. O Codex também entra na imagem, mas ainda não foi testado nela. Para conectar o agente que você já usa no seu computador, nada disso é preciso.

## ☕ Me pague um café

Se a Topologia Viva poupou o seu tempo, você pode me pagar um café pelo **Pix**:

<p align="center">
  <img alt="QR Code do Pix" src="docs/telas/pix.png" width="220"><br>
  Chave Pix (e-mail): <b>f.cleyson.braz@gmail.com</b>
</p>

Pix copia e cola:

```text
00020126460014br.gov.bcb.pix0124f.cleyson.braz@gmail.com5204000053039865802BR5917FRANCISCO CLEYSON6006BRASIL62070503***6304D601
```

O aplicativo do seu banco mostra o nome de quem recebe antes de você pagar. Uma ⭐ no repositório também ajuda, e não custa nada.

## Contribuir

Defeitos e ideias vão nas [issues](https://github.com/chicoIA/zabbix-topologia-viva/issues). Não ponha nome de host, IP nem token: é público. Falha de segurança tem outro caminho, o [SECURITY.md](SECURITY.md). Para escrever código, leia o [CONTRIBUTING.md](CONTRIBUTING.md).

Documentação: [guias](docs/README.md) · [produto](_reversa_sdd/prd.md) · [arquitetura](_reversa_sdd/architecture.md) · [regras](_reversa_sdd/domain.md)

## Autoria e licença

Feita por [Francisco Cleyson](https://github.com/chicoIA), como fork de [Network Topology for Zabbix](https://github.com/linuser/zabbix-network-topology), © 2026 PlaNet Fox / Alexander Fox, modificada desde 2026-12-22. O módulo original tem página própria: [zabfox.de](https://zabfox.de).

Licença **AGPL-3.0-or-later**, sem garantia: [LICENSE](LICENSE). Você pode usar, repassar e mudar. Quem o distribui, ou deixa outros usarem pela rede uma versão modificada, tem de oferecer o código-fonte sob a mesma licença. As bibliotecas que vão no pacote estão em [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md), e o histórico do original, em [CHANGELOG.md](CHANGELOG.md).

Este projeto não é da Zabbix SIA nem tem o aval dela.
