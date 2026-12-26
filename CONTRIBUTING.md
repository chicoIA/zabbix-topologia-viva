# Como contribuir

Falha de segurança não vai em issue: veja [SECURITY.md](SECURITY.md). Defeito e pedido vão nas [issues deste fork](https://github.com/chicoIA/zabbix-topologia-viva/issues), com a versão do módulo (`manifest.json`), a do Zabbix e a do PHP. O repositório é público: nenhum nome, IP ou dado de rede real em issue, código, teste ou commit.

## Preparar

Node 22, Python 3.12 e, para os testes do módulo, PHP 8.2 ou mais novo.

```bash
npm ci
npm run build        # refaz assets/js/dist/nt-viva.js e nt-mesa.js
```

`./deploy.sh <servidor>` monta o ZIP e instala por SSH em um Zabbix de teste.

## Os portões

Rodam no GitHub em cada pull request (`.github/workflows/gates.yml`). Na sua máquina:

| Comando | O que cobra |
|---|---|
| `python -m unittest discover -s agente/tests -t .` | os testes do agente |
| `npm run ci:viva` | os testes da página, da mesa e do `ship.sh` |
| `npm run ci:lint-php` e `npm run ci:test` | sintaxe e testes do PHP, sem banco e sem Zabbix |
| `npm run ci:php-use` | toda classe do Zabbix usada em arquivo com `namespace` tem o seu `use`. O `php -l` não vê isso, e a página sai em branco |
| `npm run ci:eslint` e `npm run ci:xss` | valor de fora não entra em HTML. Use `textContent`. O `ci:xss` pede bash 4 e grep GNU: no macOS, rode em um container |
| `npm run ci:templates` | os templates importam no Zabbix 7.0 |
| `npm run ci:package` | o que vai no ZIP. Tudo o que está nele fica público na web: pasta nova na raiz pede um `--exclude` no `deploy.sh` |
| `npm run ci:assign-guard` | o conserto que deixa o Cytoscape carregar no Zabbix 8 |
| `npm run ci:bundle-drift` | o pacote de `assets/js/dist` é o que sai do código. Mudou JS? Rode `npm run build` e ponha o resultado no commit |
| `npm run ci:shellcheck` e `npm run ci:audit` | scripts de shell, e dependência com falha conhecida |

### Grupos nos templates

O Zabbix acha o grupo pelo `uuid`, e não pelo nome. Estes são os de fábrica, no 7.0 e no 8.0:

| Grupo | `uuid` |
|---|---|
| `Templates` | `7df96b18c230490a9a0a9e2307226338` |
| `Templates/Network devices` | `36bff6c29af64692839d077febfc7079` |

`uuid` novo se gera com `python3 -c "import uuid; print(uuid.uuid4().hex)"`: o Zabbix recusa o que não é um UUIDv4 de verdade.

## Código

- Português do Brasil, nos comentários, na tela, nos documentos e nos commits. Os arquivos que vieram do projeto original têm comentários em alemão e mantêm o aviso de copyright.
- O mesmo código roda no Zabbix 7.0 e no 8.0, com PHP 8.0 ou mais novo.
- Id que vem do navegador é sempre conferido na API do Zabbix, com a permissão da pessoa.
- Um assunto por pull request.

A contribuição entra sob a AGPL-3.0-or-later, como o resto do módulo.
