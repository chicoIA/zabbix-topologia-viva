<h1 align="center">Topologia Viva for Zabbix</h1>

<p align="center">
  Zabbix knows who is alive. This project finds out <b>who is next to whom</b>, proves why,<br>
  and shows <b>where the path broke</b>.
</p>

<p align="center">
  <a href="https://github.com/chicoIA/zabbix-topologia-viva/actions/workflows/gates.yml"><img alt="Tests" src="https://github.com/chicoIA/zabbix-topologia-viva/actions/workflows/gates.yml/badge.svg?branch=main"></a>
  <img alt="Zabbix 7.0 LTS and 8.0" src="https://img.shields.io/badge/Zabbix-7.0%20LTS%20%7C%208.0-d40000">
  <a href="LICENSE"><img alt="License: AGPL-3.0-or-later" src="https://img.shields.io/badge/license-AGPL--3.0--or--later-blue"></a>
  <a href="#-buy-me-a-coffee"><img alt="Buy me a coffee with Pix" src="https://img.shields.io/badge/buy%20me%20a%20coffee-Pix-32bcad?logo=pix&logoColor=white"></a>
</p>

<p align="center"><b>English</b> · <a href="README.pt-BR.md">Português (Brasil)</a></p>

![The whole network on one map, split into submaps, with one outage in red](docs/telas/mapa.png)

<p align="center"><sub>Every device, address and number in these screenshots is made up.</sub></p>

## What it does

- **Finds the neighbours.** It joins LLDP, CDP, SSH, OSPF, BGP, radio links, port descriptions, Zabbix maps and host tags, and shows the evidence and a confidence score for each link.
- **Points at the break.** When something goes down, the map marks the device that stopped and greys out what is only unreachable behind it.
- **Shows the traffic of a link.** Click a link to see inbound, outbound and errors in a single chart, from the items Zabbix already collects, whatever template you use.
- **Tells links apart.** Physical, DWDM, VPN (WireGuard, GRE, EoIP, IPsec and others), L2VPN and LAN-to-LAN each have their own line. You can filter by physical, VPN, L2VPN, virtual, UDP and TCP. L2VPN is set by a person, not detected.
- **Lets people fix it.** Remove, add or correct a link, or set a device type. Every change stays in your draft until you confirm it, and can be undone.
- **Talks, if you want it to.** Ask about a link by text or voice, using your own AI agent (Claude Code, Codex, OpenCode and others) through MCP, or an AI configured on the server. AI is optional and off by default.
- **Respects Zabbix permissions.** Each user sees only the hosts they can already see in Zabbix.

Nothing is written to your devices, and the agent reads Zabbix with a **read-only** token.

## Screenshots

| One outage, and what is behind it | Traffic and errors of a link |
|---|---|
| ![SWITCH-07 stopped, and three devices behind it are greyed out](docs/telas/queda.png) | ![The link panel, with the traffic chart of the port](docs/telas/trafego.png) |

![The conversation panel, with a correction waiting to be confirmed](docs/telas/conversa.png)

## How it works

| Part | What it is |
|---|---|
| **Agent** ([`agente/`](agente/README.md)) | a container that reads the Zabbix API, joins the evidence, decides each link and works out the state of each host. Python, standard library only |
| **Module** (this repository, installed as `topologia_viva`) | a Zabbix frontend module that adds the **Monitoring → Topologia Viva** page. The browser never talks to the agent: the module does, and filters the answer by user |

## Requirements

- Zabbix **7.0 LTS** (PHP 8.0 or newer) or **8.0** (PHP 8.2 or newer), and a Super Admin user.
- Docker with Docker Compose 2.24.4 or newer, for the agent.
- **Google Chrome.** The page was validated in Chrome only. Firefox, Safari and screen readers have not been tested yet.

The page and the guides are in Brazilian Portuguese for now.

## Install

Follow the **[installation guide](docs/INSTALACAO.md)** (in Portuguese). It has every command, what you should see after each one, backup and rollback. In short:

1. Download `topologia_viva.zip` from the [releases page](https://github.com/chicoIA/zabbix-topologia-viva/releases) and unzip it into the Zabbix `modules` folder.
2. In *Administration → General → Modules*, click **Scan directory**. Do not enable it yet.
3. In *Users → User roles*, deny the module to every role that should not see it. **New modules start allowed for everyone.** Only then enable it.
4. Create a read-only Zabbix user for the agent and an API token.
5. Fill in the `.env` file and start the agent with `docker compose up -d`.
6. On the page, open **Mais → Agente**, enter the agent URL and token, test and save.

Then complete the neighbours. The agent only reads what Zabbix already collects: **Mais → Escada de coleta** tells you the next step for each host, and [docs/COLETA.md](docs/COLETA.md) (in Portuguese) has the LLDP and SSH templates to link.

To upgrade, **module first, agent right after**, both on the same version, with a backup before: [how to upgrade](docs/INSTALACAO.md#16-atualizar) (in Portuguese).

To see it running without touching your Zabbix, the [test environment](agente/tests/docker-compose.teste.yml) starts a Zabbix 7.0 or 8.0 with 14 made-up hosts. You need Docker and Python 3.10 or newer.

```bash
git clone https://github.com/chicoIA/zabbix-topologia-viva.git && cd zabbix-topologia-viva
mkdir -p agente/tests/.amostra-teste/https
docker compose -f agente/tests/docker-compose.teste.yml up -d --build
python3 agente/tests/preparar_zabbix.py
```

Then open `http://127.0.0.1:8085` (user `Admin`, password `zabbix`) and go to *Monitoring → Topologia Viva*.

## Submaps

The total map tries to join every host in the network. A submap only exists for a reason:

- **a Zabbix map**: every map with hosts that you share with the agent's user becomes a submap with the same name. Maps with `DESATIVADO` in the name are skipped;
- **a host tag**: put the tag `tv:mapa` on the host itself, with the map name as its value;
- **created on the page**: a Super Admin picks the hosts one by one, or by any tag they already have.

**Equipment positions.** Each person drags things around in their own browser. A Super Admin can save their layout as the map's default (**Mais → Salvar posição como padrão**), and everyone then sees it that way.

**Backup.** The agent keeps a daily copy of what people defined. In **Mais → Cópia de segurança**, a Super Admin downloads a copy and restores it, on another Zabbix too: each correction finds its device by name.

## Using your Claude subscription on the server

The published agent image does **not** include Claude Code or Codex, because each has its own license. If you want the panel to answer with your own subscription, build the image yourself. When you do, you download each program from its maker and accept its terms:

```bash
docker build --target cli agente
```

The full steps for Claude Code, including voice, are in [docs/CONVERSA.md](docs/CONVERSA.md#falar-no-painel-com-a-sua-assinatura) (in Portuguese). Only the Super Admin can chat this way, because the subscription belongs to one person. Codex goes into the image too, but it has not been tested there yet. Connecting the agent you already use on your own computer needs none of this.

## ☕ Buy me a coffee

If Topologia Viva saved you some time, you can buy me a coffee with **Pix**, the Brazilian instant payment system. It needs an account at a Brazilian bank.

<p align="center">
  <img alt="Pix QR code" src="docs/telas/pix.png" width="220"><br>
  Pix key (e-mail): <b>f.cleyson.braz@gmail.com</b>
</p>

Pix copy and paste code:

```text
00020126460014br.gov.bcb.pix0124f.cleyson.braz@gmail.com5204000053039865802BR5917FRANCISCO CLEYSON6006BRASIL62070503***6304D601
```

Your bank app shows the recipient's name before you pay. A ⭐ on the repository helps too, and costs nothing.

## Contributing

Bugs and ideas go to the [issues](https://github.com/chicoIA/zabbix-topologia-viva/issues). Please do not post host names, IP addresses or tokens: it is public. Security problems go through [SECURITY.md](SECURITY.md). To write code, read [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits and license

Created by [Francisco Cleyson](https://github.com/chicoIA) as a fork of [Network Topology for Zabbix](https://github.com/linuser/zabbix-network-topology), © 2026 PlaNet Fox / Alexander Fox, modified since 2026-12-22. The original module has its own page: [zabfox.de](https://zabfox.de).

Licensed under **AGPL-3.0-or-later**, with no warranty: [LICENSE](LICENSE). If you distribute it, or let others use a modified version over a network, you must offer the source code under the same license. Bundled libraries are listed in [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md).

This project is not affiliated with or endorsed by Zabbix SIA.
