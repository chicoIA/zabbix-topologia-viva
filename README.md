# Topologia Viva para Zabbix

O Zabbix sabe quem está vivo. Este projeto descobre **quem é vizinho de quem**, prova por quê e mostra **onde a corrente arrebentou**.

**Estado: as seis features estão codificadas e esperam o teste de bancada. Ainda não há versão publicada; a primeira será a `v6.0.0`.** [Comece aqui](COMECE-AQUI.md) · [Produto](_reversa_sdd/prd.md) · [Arquitetura](_reversa_sdd/architecture.md) · [Regras](_reversa_sdd/domain.md)

## Duas peças

- **Agente** ([`agente/`](agente/README.md)): um container que lê o Zabbix com token **somente leitura**, junta as provas de vizinhança (LLDP, CDP, SSH, rádio, descrição de porta, tag), dá um veredito a cada ligação e calcula o estado de cada host. Um investigador de IA, opcional, propõe o que as regras não fecharam, e uma pessoa decide.
- **Módulo** (este repositório, instalado como `network_topology`): soma ao menu a página **Monitoramento → Topologia Viva**, com o mapa vivo, a faixa de incidentes, a escada de coleta e a mesa de investigação. O PHP busca no agente e entrega a cada usuário só o que ele enxerga no Zabbix.

## Instalar

1. **Módulo.** O ZIP (`network_topology.zip`) sai nas [releases deste fork](https://github.com/chicoIA/zabbix-topologia-viva/releases); antes da primeira, monte-o com `./deploy.sh package <pasta>`. Descompacte-o na pasta `modules/` da tela do Zabbix: a pasta do módulo tem de se chamar `network_topology`. Depois ative o módulo em *Administração → Geral → Módulos*. Vai para o Zabbix 8.0? Leia antes [docs/ZABBIX8.md](docs/ZABBIX8.md).
2. **Agente.** Em uma máquina que alcance a API do Zabbix e seja alcançada pelo servidor web dele:

   ```bash
   cp .env.exemplo .env                  # ZABBIX_URL, ZABBIX_TOKEN (usuário somente leitura) e AGENTE_TOKEN
   docker compose up -d                  # imagem do GHCR; com --build, monta a local
   curl -s http://127.0.0.1:8090/saude
   ```

   Variáveis, rotas e o investigador de IA estão em [agente/README.md](agente/README.md).
3. **Ligue um ao outro.** Como Super Admin, abra *Monitoramento → Topologia Viva*, clique em **Agente** e informe a URL do agente e o `AGENTE_TOKEN`.
4. **Complete a vizinhança.** O botão **Escada de coleta** diz, host a host, qual é o próximo passo para medir o vizinho. O passo a passo por fabricante está em [docs/COLETA.md](docs/COLETA.md), e os templates, em `templates/tv_vizinhanca_snmp.yaml` (um por fabricante) e `templates/tv_vizinhanca_ssh.yaml`.

## Atualizar

O módulo e o agente andam juntos. **Atualize primeiro o módulo e, em seguida, o agente.** Guarde antes uma cópia do `agente.sqlite`, que fica no volume `dados` do agente.

- **Módulo novo com agente antigo é o lado fechado.** Os submapas automáticos do agente antigo não passam pelo filtro novo: ficam o mapa total e os mapas do Zabbix. Criar mapa responde que o agente recusou o pedido, e a conversa avisa que o agente ainda não a tem. Ninguém recebe o que não devia.
- **Agente novo com módulo antigo, não.** O filtro de permissão antigo não conhece o que o agente novo manda só para ele (`tag_em`, `ausentes`, `grafias`): o usuário restrito pode receber o nome de um mapa de tag, ou de um mapa criado na página, que tem host que ele não enxerga. E a mesa antiga responde "Seu perfil não pode fazer isso" ao botão **Apagar** de um mapa, até para o Super Admin.
- **Voltar o agente para a versão anterior pede o banco de antes.** O agente novo acrescenta uma coluna aos mapas guardados, e o anterior falha ao aceitar mapa com esse banco. Restaure a cópia do `agente.sqlite` junto com a imagem anterior: o que foi decidido e corrigido depois da cópia se perde.

## Mapas e submapas

O **mapa total** tenta juntar todos os hosts da rede. Fora dele, um submapa só existe com motivo, e há três jeitos de criar um:

1. **Mapa do Zabbix.** Todo mapa do Zabbix com hosts vira um submapa, com o mesmo nome.
2. **Tag no host.** No Zabbix, no cadastro do host, aba **Tags**, crie a tag `tv:mapa` com o nome do mapa no valor. Os hosts com o mesmo nome na tag formam um submapa.
3. **Criar na página.** Como Super Admin, crie o mapa na Topologia Viva e escolha os hosts que entram nele.

> **A tag `tv:mapa` é uma tag do host: ela é posta no próprio host, na aba Tags do cadastro dele.** Tag de item, de trigger ou herdada de template não vale.

Nenhum submapa é criado sozinho. O host que não está em nenhum continua no mapa total e é achado pela busca. Os detalhes estão em [agente/README.md](agente/README.md#mapas).

Para ver funcionando sem Zabbix de produção, o [ambiente de teste](agente/tests/docker-compose.teste.yml) sobe um Zabbix 7.0, ou um 8.0, com 14 hosts fictícios.

## Autoria e licença

A Topologia Viva é um fork de [Network Topology for Zabbix](https://github.com/linuser/zabbix-network-topology), © 2026 PlaNet Fox / Alexander Fox, modificado desde 2026-12-22. O módulo original tem página própria: [zabfox.de](https://zabfox.de).

Licença **AGPL-3.0-or-later**, sem garantia: [LICENSE](LICENSE). O módulo estende classes da tela do Zabbix, que também é AGPL-3.0, e roda no mesmo processo. Você pode usar, repassar e mudar. Quem o oferece a outros, mesmo só pela rede, tem de dar o código-fonte, com as mudanças que fez, sob a mesma licença.

As bibliotecas que vão no pacote (Cytoscape.js, A2UI, Lit, Zod e outras) estão em [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md). O que mudou até a versão 5.6.50, a última do original neste fork, está em [CHANGELOG.md](CHANGELOG.md).
