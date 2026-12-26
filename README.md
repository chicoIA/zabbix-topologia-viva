# Topologia Viva para Zabbix

O Zabbix sabe quem está vivo. Este projeto descobre **quem é vizinho de quem**, prova por quê e mostra **onde a corrente arrebentou**.

**Estado: as seis features estão codificadas e esperam o teste de bancada. Ainda não há versão publicada; a primeira será a `v6.0.0`.** [Comece aqui](COMECE-AQUI.md) · [Produto](_reversa_sdd/prd.md) · [Arquitetura](_reversa_sdd/architecture.md) · [Regras](_reversa_sdd/domain.md)

## Duas peças

- **Agente** ([`agente/`](agente/README.md)): um container que lê o Zabbix com token **somente leitura**, junta as provas de vizinhança (LLDP, CDP, SSH, rádio, descrição de porta, tag), dá um veredito a cada ligação e calcula o estado de cada host. Um investigador de IA, opcional, propõe o que as regras não fecharam, e uma pessoa decide.
- **Módulo** (este repositório, instalado como `topologia_viva`): soma ao menu a página **Monitoramento → Topologia Viva**, com o mapa vivo, a lista de interrupções, a escada de coleta e a mesa de investigação. O PHP busca no agente e entrega a cada usuário só o que ele enxerga no Zabbix.

## Instalar

O passo a passo está em **[docs/INSTALACAO.md](docs/INSTALACAO.md)**: módulo, papéis, agente, HTTPS, cópia de segurança e volta atrás, com o que se deve ver em cada passo. Não ligue o módulo antes de negá-lo aos papéis: ele nasce liberado para todos.

Depois, complete a vizinhança. Em **Mais**, a **Escada de coleta** diz, host a host, qual é o próximo passo para medir o vizinho, e [docs/COLETA.md](docs/COLETA.md) traz o passo a passo por fabricante.

## Atualizar

O módulo e o agente andam juntos, na mesma versão: **primeiro o módulo, logo depois o agente**, com uma cópia do banco antes. Os comandos, e como voltar atrás, estão em [docs/INSTALACAO.md](docs/INSTALACAO.md#16-atualizar).

## Mapas e submapas

O **mapa total** tenta juntar todos os hosts da rede. Fora dele, um submapa só existe com motivo, e há três jeitos de criar um:

1. **Mapa do Zabbix.** Todo mapa do Zabbix com hosts vira um submapa, com o mesmo nome.
2. **Tag no host.** No Zabbix, no cadastro do host, aba **Tags**, crie a tag `tv:mapa` com o nome do mapa no valor. Os hosts com o mesmo nome na tag formam um submapa.
3. **Criar na página.** Como Super Admin, crie o mapa na Topologia Viva e escolha os hosts que entram nele, um a um ou por qualquer tag que eles já tenham. O mapa acompanha a tag: em até 15 minutos, o host que a ganhar entra sozinho, e o que a perder sai. O escolhido um a um fica.

> **A tag `tv:mapa` é uma tag do host: ela é posta no próprio host, na aba Tags do cadastro dele.** Tag de item, de trigger ou herdada de template não vale.

No mapa total, cada host aparece uma vez só. Se ele está em mais de um submapa, fica no que você criou, na página ou pela tag, e não no do Zabbix. O submapa cujos hosts foram todos para outro tem o nome escrito na moldura dele, depois de um `+`.

Nenhum submapa é criado sozinho. O host que não está em nenhum continua no mapa total e é achado pela busca. Os detalhes estão em [agente/README.md](agente/README.md#mapas).

Para ver funcionando sem Zabbix de produção, o [ambiente de teste](agente/tests/docker-compose.teste.yml) sobe um Zabbix 7.0, ou um 8.0, com 14 hosts fictícios.

## Autoria e licença

A Topologia Viva é um fork de [Network Topology for Zabbix](https://github.com/linuser/zabbix-network-topology), © 2026 PlaNet Fox / Alexander Fox, modificado desde 2026-12-22. O módulo original tem página própria: [zabfox.de](https://zabfox.de).

Licença **AGPL-3.0-or-later**, sem garantia: [LICENSE](LICENSE). O módulo estende classes da tela do Zabbix, que também é AGPL-3.0, e roda no mesmo processo. Você pode usar, repassar e mudar. Quem o oferece a outros, mesmo só pela rede, tem de dar o código-fonte, com as mudanças que fez, sob a mesma licença.

As bibliotecas que vão no pacote (Cytoscape.js, A2UI, Lit, Zod e outras) estão em [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md). O que mudou até a versão 5.6.50, a última do original neste fork, está em [CHANGELOG.md](CHANGELOG.md).
