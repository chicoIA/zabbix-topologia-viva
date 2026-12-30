# Instalar a Topologia Viva

Para quem vai pôr a Topologia Viva em um Zabbix 7.0 que já está em produção. Siga na ordem: cada passo traz o comando e o que você deve ver. **Se não viu, pare ali** e procure em [Quando algo dá errado](#quando-algo-dá-errado).

Vale também para o Zabbix 8.0. O que muda nele está marcado, e quem vai migrar lê antes [ZABBIX8.md](ZABBIX8.md).

Os exemplos são inventados. Troque pelos seus:

| Exemplo | O que é |
|---|---|
| `https://zabbix.exemplo` | o endereço da tela do Zabbix. Se ela abre em `https://zabbix.exemplo/zabbix`, a API é `https://zabbix.exemplo/zabbix/api_jsonrpc.php` |
| `6.1.0` | a versão que você vai instalar: a mais nova da [página de versões](https://github.com/chicoIA/zabbix-topologia-viva/releases) |
| `192.0.2.0/24`, `198.51.100.0/24` | as redes de quem vai usar: a do NOC e a da VPN |
| `zabbix-web` | o serviço da tela, se o seu Zabbix roda em container |

O texto usa os nomes da tela do Zabbix em inglês. Com a tela em português, o lugar é o mesmo.

## 1. O que é, e do que precisa

São duas peças, sempre da mesma versão:

- o **módulo**, uma pasta de arquivos PHP na tela do Zabbix. Ele soma a página *Monitoring → Topologia Viva*;
- o **agente**, um container que lê a API do Zabbix com um usuário só de leitura e monta o mapa.

Nada é escrito nos equipamentos nem nos hosts. No Zabbix ficam só o registro do módulo, a escolha de quem o vê e o usuário do agente.

Você precisa de:

- Zabbix 7.0, com PHP 8.0 ou mais novo, ou 8.0, com PHP 8.2 ou mais novo, e um usuário **Super Admin**;
- `root` no servidor da tela do Zabbix, com `unzip` e `curl`;
- Docker com `docker compose` 2.24.4 ou mais novo (`docker compose version`), para o agente;
- HTTPS na tela do Zabbix, se alguém for ligar o próprio agente de IA (passo 12).

Quem fala com quem:

| De | Para | Porta |
|---|---|---|
| agente | API do Zabbix | a da tela |
| servidor da tela do Zabbix | agente | 8090 |
| pessoa | tela do Zabbix | a de sempre |

O navegador nunca fala com o agente, e a porta 8090 não se abre para a rede.

**Escolha o seu caso agora.** O guia volta a ele:

- **A. Pacote:** Zabbix instalado por pacote, e o agente na mesma máquina da tela. É o mais simples.
- **B. Container:** a tela do Zabbix roda em container, e o agente na mesma máquina, na rede dela.
- **C. Outra máquina:** o agente fica longe da tela. A 8090 passa pela rede sem criptografia: só em rede interna, com firewall.

## 2. Conferir a versão do Zabbix e a do PHP

```bash
curl -s -H 'Content-Type: application/json-rpc' \
  -d '{"jsonrpc":"2.0","method":"apiinfo.version","params":{},"id":1}' \
  https://zabbix.exemplo/api_jsonrpc.php
```

Deve sair `{"jsonrpc":"2.0","result":"7.0.33","id":1}`. O terceiro número pode ser outro.

No servidor da tela:

```bash
php -v                                                             # casos A e C
docker compose exec zabbix-web sh -c '/usr/sbin/php-fpm* -v'       # caso B
```

A primeira linha deve dizer `PHP 8.0` ou mais. No Zabbix 8.0, `PHP 8.2` ou mais.

Ache a pasta de módulos e guarde em `MODULOS`, que os próximos passos usam (casos A e C):

```bash
MODULOS=$(ls -dr /usr/share/zabbix/ui/modules /usr/share/zabbix/modules 2>/dev/null | head -1); echo "$MODULOS"
```

No 7.0 por pacote sai `/usr/share/zabbix/modules`. No 8.0, `/usr/share/zabbix/ui/modules`. Se sair vazio, a tela foi instalada em outra pasta: é a que tem o `index.php` do Zabbix, com `modules` dentro. A variável só vale neste terminal: em outro, rode a linha de novo.

## 3. Baixar e conferir

Tudo o que é do agente fica em uma pasta própria, **fora da pasta da tela do Zabbix**: o que está lá dentro qualquer um lê pela web, e aqui vai haver senha.

No caso C, faça este passo nas duas máquinas: o módulo sai da pasta do servidor da tela, e o agente sobe na outra.

```bash
VERSAO=6.1.0
sudo install -d -m 700 -o "$USER" /opt/topologia-viva && cd /opt/topologia-viva
curl -fsSLO "https://github.com/chicoIA/zabbix-topologia-viva/releases/download/v$VERSAO/topologia_viva.zip"
curl -fsSLO "https://raw.githubusercontent.com/chicoIA/zabbix-topologia-viva/v$VERSAO/docker-compose.yml"
curl -fsSL -o .env "https://raw.githubusercontent.com/chicoIA/zabbix-topologia-viva/v$VERSAO/.env.exemplo"
chmod 600 .env
```

O servidor não sai para a internet? Baixe os três em outra máquina e copie. A imagem do agente vai assim: `docker save` lá, `docker load` aqui.

Confira o pacote:

```bash
sha256sum topologia_viva.zip
unzip -tq topologia_viva.zip
unzip -p topologia_viva.zip topologia_viva/manifest.json | grep -E '"(id|version)"'
```

- O `sha256` deve ser igual ao que a página da versão mostra ao lado do arquivo.
- O teste diz `No errors detected`.
- O manifesto diz `"id": "topologia_viva"` e a versão que você escolheu.

## 4. Copiar o módulo

Antes, veja se há uma cópia antiga deste projeto na pasta `network_topology`. As duas têm as mesmas páginas, e uma desliga a outra.

```bash
grep -ls 'topologia.viva' "${MODULOS:?volte ao passo 2}/network_topology/manifest.json"      # casos A e C
docker compose exec zabbix-web grep -ls 'topologia.viva' /usr/share/zabbix/modules/network_topology/manifest.json    # caso B, na pasta do Zabbix
```

- **Não saiu nada:** siga. Se a pasta existe, é o módulo original, *Network Topology*, que convive com este.
- **Saiu o caminho:** é a cópia antiga. Anote o endereço do agente que está nela e tire-a do lugar: `sudo mv "$MODULOS/network_topology" /root/`. No caso B, tire do `docker-compose.yml` do Zabbix a linha do volume dela.

**Casos A e C:**

```bash
sudo unzip -q topologia_viva.zip -d "${MODULOS:?volte ao passo 2}"
sudo chown -R root:root "$MODULOS/topologia_viva"
command -v restorecon >/dev/null && sudo restorecon -R "$MODULOS/topologia_viva"
```

**Caso B:** a pasta entra no container por um volume. Descompacte ao lado do `docker-compose.yml` do Zabbix, some a linha ao serviço da tela e suba-o de novo. A tela fica fora por alguns segundos.

```bash
unzip -q /opt/topologia-viva/topologia_viva.zip -d modulos
```

```yaml
services:
  zabbix-web:
    volumes:
      - ./modulos/topologia_viva:/usr/share/zabbix/modules/topologia_viva:ro
```

```bash
docker compose up -d zabbix-web
```

**Confira**, nos três casos:

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://zabbix.exemplo/modules/topologia_viva/manifest.json
```

Deve sair `200`. Com `404`, a pasta está no lugar errado. Com `403`, o servidor web não consegue ler os arquivos.

## 5. Registrar, ainda desligado

Como Super Admin: *Administration → General → Modules*, botão **Scan directory**.

Deve aparecer `Modules updated` e, nos detalhes, `Module added: Topologia Viva`. Na lista, ele está como **Disabled**. **Não ligue ainda.**

## 6. Negar o módulo a todos os papéis

Todo papel de usuário nasce com módulo novo liberado. Se você ligar agora, todo mundo vê a página.

Em *Users → User roles*, abra **cada papel**, menos o `Super admin role`, que não se edita e sempre vê:

1. Em *Access to modules*, desmarque **Topologia Viva (Disabled)**.
2. **Update**. Deve aparecer `User role updated`.

Não esqueça o `Guest role` nem os papéis que a sua equipe criou. A lista de papéis mostra o total no rodapé: confira se passou por todos.

> Papel **criado depois** volta a nascer liberado. Desmarque nele também. Há papéis do tipo Super admin criados pela sua equipe? Neles a caixa também se desmarca.

## 7. Ligar o módulo

Em *Administration → General → Modules*, na linha **Topologia Viva**, clique em **Disabled**. Ele passa a **Enabled**.

Confira as duas pontas:

- **Você, Super Admin:** recarregue a tela. Em *Monitoring* há **Topologia Viva**. A página abre e diz `O agente ainda não foi configurado`. É o esperado.
- **Um usuário comum:** entre com ele em uma janela anônima. O menu não tem a página, e o endereço `https://zabbix.exemplo/zabbix.php?action=topologia.viva.view` responde `Page not found`.

Se o usuário comum viu a página, desligue o módulo e volte ao passo 6: faltou o papel dele.

## 8. Criar o usuário do agente

É um usuário só de leitura, que nunca entra na tela. Como Super Admin:

1. **Papel.** *Users → User roles → Create user role*. Nome `Topologia Viva: agente`, tipo *User*.
   - *Access to modules*: desmarque **Topologia Viva**.
   - *Access to API*: *Enabled* marcado, *API methods* em **Allow list**, só com estes cinco:

     `host.get`, `item.get`, `map.get`, `proxy.get`, `trigger.get`
2. **Grupo.** *Users → User groups → Create user group*. Nome `Topologia Viva: agente`, *Frontend access* em **Disabled**.
   - *Host permissions*: **Read** em cada grupo de hosts que o mapa deve mostrar.
   - *Template permissions*: **Read** nos grupos de templates. É pelo nome do template que o mapa sabe o fabricante, e sem isso o Zabbix o esconde sem avisar.
   - **Só no 8.0**, aba *Proxy access list*: deixe *Proxies* e *Proxy groups* em **Deny list**, sem nada selecionado. O grupo nasce sem acesso a proxy nenhum, e a API não avisa.
3. **Usuário.** *Users → Users → Create user*. Nome `topologia-viva`, o grupo e o papel acima, e uma senha longa sorteada, que ninguém precisa guardar.
4. **Token.** *Users → API tokens → Create API token*. Nome `topologia-viva`, *User* `topologia-viva`. Desmarque *Set expiration date and time*, que vem marcado. Se preferir uma data, anote-a: no dia, o mapa para. **Copie o token agora:** o Zabbix só o mostra uma vez.
5. **Mapas.** Os mapas do Zabbix servem de prova e viram submapas, mas só os que o usuário enxerga. Em *Monitoring → Maps*, abra *Properties* de cada um que interessa. Na aba *Sharing*, some o usuário em *List of user shares*, com **Read-only**.

## 9. Subir o agente

Em `/opt/topologia-viva`, abra o `.env` em um editor e preencha:

| Variável | Valor |
|---|---|
| `AGENTE_VERSAO` | a mesma do módulo, sem o `v`: `6.1.0` |
| `ZABBIX_URL` | casos A e C: `https://zabbix.exemplo/api_jsonrpc.php`. Caso B: `http://zabbix-web:8080/api_jsonrpc.php`, pela rede dos containers |
| `ZABBIX_TOKEN` | o token do passo 8 |
| `AGENTE_TOKEN` | um segredo novo, só entre o módulo e o agente. Gere com `openssl rand -hex 32` |

Confira o token antes de subir. Rode em um lugar que alcance a tela:

```bash
( . ./.env
for metodo in host.get user.get; do
  curl -s -H 'Content-Type: application/json-rpc' -H "Authorization: Bearer $ZABBIX_TOKEN" \
    -d "{\"jsonrpc\":\"2.0\",\"method\":\"$metodo\",\"params\":{\"countOutput\":true},\"id\":1}" \
    https://zabbix.exemplo/api_jsonrpc.php; echo
done )
```

- O primeiro deve trazer o **número de hosts** que o mapa vai ter: `"result":"250"`. Com `"0"`, falta a permissão do grupo.
- O segundo **deve falhar**: `No permissions to call "user.get"`. Se ele responder com um número, o papel está aberto demais: volte ao passo 8.

**Só no caso B**, ponha o agente na rede da tela. Descubra o nome dela, na pasta do `docker-compose.yml` do Zabbix:

```bash
docker inspect -f '{{.HostConfig.NetworkMode}}' "$(docker compose ps -q zabbix-web)"
```

e crie `/opt/topologia-viva/docker-compose.override.yml`:

```yaml
services:
  agente:
    container_name: agente           # é por este nome que a tela o acha
    network_mode: zabbix_default     # a rede que saiu no comando
```

**Só no caso C**, crie o mesmo arquivo com o IP interno da máquina do agente:

```yaml
services:
  agente:
    ports: !override
      - "192.0.2.20:8090:8090"
```

e feche a 8090 a todos, menos ao servidor da tela, **antes de subir**. O Docker abre a porta por fora do `ufw` e do `firewalld`: a regra vai na cadeia `DOCKER-USER`. Crie `/etc/systemd/system/topologia-viva-8090.service`, com o IP do agente (`192.0.2.20`) e o da tela (`192.0.2.10`) nas duas linhas do `iptables`:

```ini
[Unit]
Description=Topologia Viva: a 8090 só para o servidor da tela
After=docker.service
PartOf=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/iptables -I DOCKER-USER -p tcp --dport 8090 -m conntrack --ctorigdst 192.0.2.20 ! -s 192.0.2.10 -j DROP
ExecStop=/usr/sbin/iptables -D DOCKER-USER -p tcp --dport 8090 -m conntrack --ctorigdst 192.0.2.20 ! -s 192.0.2.10 -j DROP

[Install]
WantedBy=docker.service
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now topologia-viva-8090
sudo iptables -S DOCKER-USER
```

A regra deve aparecer, com `DROP` no fim. Ela volta sozinha quando a máquina ou o Docker reinicia.

Suba:

```bash
docker compose pull
docker compose up -d
sleep 15; curl -s http://127.0.0.1:8090/saude; echo     # no caso C, o IP que você pôs
```

Deve sair algo como `{"ok": true, "idade_s": 3, "hosts": 250, "ia": "nenhum"}`, com o mesmo número de hosts do teste do token. Enquanto a primeira leitura não termina, sai `nenhuma leitura completa ainda`: em uma rede grande, espere mais um pouco. Se a leitura falhar, o agente tenta de novo em um minuto, e o motivo está no log.

**No caso C**, rode em outra máquina, que não seja a da tela. Deve sair `000`, depois de 5 segundos. Se sair `200`, a regra não está valendo:

```bash
curl -m 5 -s -o /dev/null -w '%{http_code}\n' http://192.0.2.20:8090/saude
```

Veja se o agente reclama de algo:

```bash
docker compose logs agente | grep -E 'WARNING|ERROR'
```

`IA_PROVEDOR=thinker sem IA_URL: o agente segue sem IA` é normal: a IA é opcional e vem desligada. Os outros avisos estão em [Quando algo dá errado](#quando-algo-dá-errado).

**O Zabbix usa certificado de uma CA interna?** O agente precisa dela, e nunca desliga a verificação. Com `ca.crt` na pasta:

```bash
docker compose run --rm -T agente sh -c 'cat > /dados/ca.pem' < ca.crt
echo 'ZABBIX_CA=/dados/ca.pem' >> .env
docker compose up -d
```

## 10. Ligar um ao outro

Primeiro, do servidor da tela, veja se ele alcança o agente:

```bash
curl -s http://127.0.0.1:8090/saude; echo                                   # caso A
docker compose exec zabbix-web curl -s http://agente:8090/saude; echo       # caso B, na pasta do Zabbix
curl -s http://192.0.2.20:8090/saude; echo                                  # caso C
```

Em RHEL, Rocky ou Alma, com SELinux, libere a saída do servidor web: `sudo setsebool -P httpd_can_network_connect on`.

Na página, *Monitoring → Topologia Viva*, abra **Mais** e **Agente**:

1. **URL do agente:** `http://127.0.0.1:8090` (A), `http://agente:8090` (B) ou `http://192.0.2.20:8090` (C).
2. **Token:** o `AGENTE_TOKEN` do `.env`. Não é o token do Zabbix.
3. **Testar.** Deve dizer `Conexão ok: 250 hosts, leitura de 20 s atrás.`
4. **Salvar.** Deve dizer `Salvo`. O que não passa no teste não é gravado.

## 11. Conferir que funciona

| O que olhar | O que se deve ver |
|---|---|
| A página, como Super Admin | o mapa aparece em segundos, com os hosts da rede |
| Um host que você conhece, no campo **Buscar equipamento ou IP** | ele e os vizinhos |
| **Mais**, **Escada de coleta** | os hosts sem vizinho medido, com o próximo passo de cada um. No primeiro dia a lista é grande, e é normal: veja [COLETA.md](COLETA.md) |
| `docker compose ps` | `Up … (healthy)` |
| A página, como usuário comum | não existe (passo 7) |

A instalação básica termina aqui. O resto pode ficar para outro dia. A cópia de segurança do que vocês corrigirem é automática: veja no passo 15 como levá-la para fora desta máquina.

## 12. O caminho HTTPS para o agente de IA de cada pessoa

Quem corrige o mapa pode fazê-lo pelo Claude Code, OpenCode ou outro agente que já usa ([CONVERSA.md](CONVERSA.md#usar-o-seu-agente-com-o-seu-plano)). Ele chega ao mapa pelo HTTPS do Zabbix, em um caminho só: `/topologia-viva/mcp`. Se ninguém vai usar isso, pule.

Nada mais do agente é publicado, e o caminho só atende as redes que você escrever.

### 12.1 Conferir o IP que o servidor vê

A lista de redes só protege se o servidor web vê o IP de cada pessoa. Abra a tela do Zabbix da sua máquina e olhe o fim do log de acesso:

```bash
sudo tail -3 /var/log/nginx/access.log              # casos A e C, nginx. No Apache: /var/log/apache2 ou /var/log/httpd
docker compose logs --tail 3 zabbix-web             # caso B
```

O primeiro campo deve ser o **IP da sua máquina**. Peça a alguém de outra rede para abrir também: o IP tem de mudar.

**Se é sempre o mesmo IP**, há um balanceador, um proxy ou a ponte do Docker no meio. Não siga por aqui: liberar esse IP libera todo mundo. Ponha o bloco em quem recebe a pessoa.

### 12.2 nginx (casos A e C)

No servidor da tela, crie `/etc/zabbix/topologia-viva-mcp.conf`, com as suas redes. No caso C, troque `127.0.0.1` pelo IP do agente, `192.0.2.20`:

```nginx
# Topologia Viva: só o /mcp do agente, só para as redes abaixo.
location = /topologia-viva/mcp {
    allow 192.0.2.0/24;      # NOC
    allow 198.51.100.0/24;   # VPN
    deny  all;
    client_max_body_size  64k;
    client_body_timeout   10s;
    proxy_connect_timeout 5s;
    proxy_pass http://127.0.0.1:8090/mcp;
}
```

No arquivo que atende o Zabbix, ponha uma linha **dentro do `server { }` que tem `listen 443 ssl`**. `sudo nginx -T | grep -nE '# configuration file|listen'` diz qual é.

```nginx
    include /etc/zabbix/topologia-viva-mcp.conf;
```

```bash
sudo nginx -t && sudo systemctl reload nginx
```

O `-t` deve dizer `test is successful`. Dois cuidados:

- **No destino vai um IP, nunca um nome.** Com um nome que não resolve, o nginx não sobe, e a tela do Zabbix cai junto.
- **Só no servidor do HTTPS.** No da porta 80, o token da pessoa passaria aberto.

### 12.3 Apache (casos A e C)

```bash
sudo a2enmod proxy proxy_http     # Debian e Ubuntu; no RHEL já vêm ligados
```

Dentro do `<VirtualHost *:443>` que atende o Zabbix. No caso C, com o IP do agente no lugar de `127.0.0.1`:

```apache
# Topologia Viva: só o /mcp do agente, só para as redes abaixo.
ProxyPassMatch "^/topologia-viva/(mcp)$" "http://127.0.0.1:8090/$1"
<Location "/topologia-viva/mcp">
    Require ip 192.0.2.0/24 198.51.100.0/24
</Location>
```

```bash
sudo apachectl configtest && sudo systemctl reload apache2     # no RHEL: httpd
```

O teste deve dizer `Syntax OK`.

### 12.4 Container (caso B)

Com a imagem oficial `zabbix-web-nginx-*`, já em HTTPS (os certificados em `/etc/ssl/nginx`). Ao lado do `docker-compose.yml` do Zabbix:

```bash
docker compose cp zabbix-web:/etc/zabbix/nginx_ssl.conf nginx_ssl.conf
sed -i '$ s|^}|    include /etc/zabbix/topologia-viva-mcp.conf;\n}|' nginx_ssl.conf
tail -3 nginx_ssl.conf
```

As duas últimas linhas devem ser o `include` e a chave que fecha. Crie ali o `topologia-viva-mcp.conf`. É o do 12.2 com outro fim, porque o IP de um container muda. Com a variável, o nginx sobe mesmo com o agente fora:

```nginx
# Topologia Viva: só o /mcp do agente, só para as redes abaixo.
location = /topologia-viva/mcp {
    allow 192.0.2.0/24;      # NOC
    allow 198.51.100.0/24;   # VPN
    deny  all;
    client_max_body_size  64k;
    client_body_timeout   10s;
    proxy_connect_timeout 5s;
    resolver 127.0.0.11 valid=10s;      # o DNS interno do Docker
    set $mapa http://agente:8090;
    proxy_pass $mapa/mcp;
}
```

Some os dois arquivos ao serviço da tela e suba-o de novo:

```yaml
services:
  zabbix-web:
    volumes:
      - ./modulos/topologia_viva:/usr/share/zabbix/modules/topologia_viva:ro
      - ./nginx_ssl.conf:/etc/zabbix/nginx_ssl.conf:ro
      - ./topologia-viva-mcp.conf:/etc/zabbix/topologia-viva-mcp.conf:ro
```

```bash
docker compose up -d zabbix-web && docker compose exec zabbix-web nginx -t
```

### 12.5 Dizer o endereço ao mapa

No `.env` do agente, sem o `/mcp` no fim. O caminho é sempre este, mesmo que a tela abra em `/zabbix`:

```bash
echo 'MCP_URL=https://zabbix.exemplo/topologia-viva' >> .env
docker compose up -d     # não use restart: ele não relê o .env
```

### 12.6 Conferir

De uma máquina **dentro** das redes liberadas:

```bash
B=https://zabbix.exemplo/topologia-viva
ver() { curl -s -o /dev/null -w "%{http_code}  $*\n" "$@"; }
ver $B/mcp
ver -X POST $B/mcp
ver $B/saude
ver $B/api/v1/mapas
ver --path-as-is $B/mcp/../saude
```

Deve sair, nesta ordem: `405`, porque o agente só aceita POST; `401`, porque falta o token de uma pessoa; e três vezes `404`, porque o resto do agente não está publicado.

De uma máquina **fora** delas, o mesmo endereço deve dar `403`:

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://zabbix.exemplo/topologia-viva/mcp
```

| Saiu | Quer dizer |
|---|---|
| 404 no `/mcp` | o bloco não está no servidor do HTTPS, ou faltou o reload |
| 403 de dentro | a sua rede não está na lista, ou o servidor vê outro IP (12.1) |
| 405 de fora | a lista não está valendo: **tire o bloco** e volte ao 12.1 |
| 502 ou 503 | o agente está parado, ou o destino está errado. No RHEL, veja o SELinux no passo 10 |
| erro de certificado | a CA é interna: some `--cacert ca.crt` ao `curl`, e leia o passo 13 |

## 13. Certificado de CA interna na máquina da pessoa

Se o HTTPS do Zabbix usa uma CA da empresa, o agente de IA da pessoa pode recusar a conexão, mesmo com o navegador aceitando. Ela precisa do arquivo da CA (`ca.crt`, em PEM) e de uma variável, antes de abrir o agente. Ponha a linha também no `~/.zshrc` ou no `~/.bashrc`:

```bash
export NODE_EXTRA_CA_CERTS=/caminho/ca.crt
```

Vale para o Claude Code, o OpenCode e o Gemini CLI. Para conferir, com o acesso já gerado no painel, rode `claude mcp list` ou `opencode mcp list`. O primeiro deve dizer `topologia-viva: … ✔ Connected`.

Nos outros agentes, siga a documentação deles para CA própria. **Nunca desligue a verificação do certificado:** o token da pessoa vai nessa conexão.

## 14. Escolher quem corrige

O Super Admin sempre corrige. Para dar isso à operação, são duas chaves, e a pessoa precisa das duas:

1. **Ver a página, pelo papel.** *Users → User roles*, no papel da pessoa, marque **Topologia Viva** em *Access to modules*. Cada usuário tem um papel só: se o NOC divide o papel com outras equipes, crie um para ele.
2. **Corrigir, pelo grupo.** Na página, em **Mais** e **Agente**, marque os grupos em *Quem corrige o mapa, além do Super Admin* e **Salvar**. O token pode ficar em branco.

Quem está no grupo corrige **só o que enxerga** no Zabbix, e tudo fica no diário, com nome, hora e Desfazer. O convidado nunca corrige. Só o papel, sem o grupo, deixa ver e não corrigir.

Para tirar alguém, tire do grupo: vale na consulta seguinte da página e, com ela fechada, em até uma hora. Para cortar na hora, encerre o acesso do agente dele no painel **Conversa**, em **Acessos de outras pessoas**.

## 15. Cópia de segurança

O que as pessoas definem no mapa (correções, tipos, itens de tráfego, mapas criados e posições padrão) fica no banco do agente, no volume dele. **A cópia do banco do Zabbix não leva nada disso.** O resto o agente refaz lendo o Zabbix.

**Todo dia, sozinho.** O agente guarda uma cópia por dia em `/dados/copias`, no volume, e fica com as 30 últimas. A de hoje acompanha cada mudança, e o dia vira à meia-noite UTC (21 h em Brasília). Não há o que agendar. A pasta nasce com a primeira definição. As cópias estão na mesma máquina: para um defeito de disco não levar as duas coisas, traga a pasta para fora e ponha-a no backup que a sua equipe já faz:

```bash
cd /opt/topologia-viva && docker compose cp agente:/dados/copias . && ls -l copias
```

**Pela página.** Como Super Admin, em **Mais → Cópia de segurança → Baixar cópia**. É um arquivo `.json` com os nomes dos equipamentos citados: guarde-o como se guarda dado da rede.

**Restaurar.** No mesmo lugar, escolha o arquivo em **Restaurar de um arquivo**: pode ser o que você baixou ou um dos diários. A página diz o que ele traz, e só troca quando você clica em **Restaurar**. A troca é de tudo, e vale para todos. Antes dela, o agente guarda o que havia, em `antes-de-restaurar-….json`, na mesma pasta.

**A página diz que o Zabbix não respondeu?** O nginx recusa pedido de mais de 1 MB se ninguém disser outra coisa, e uma cópia passa disso em uma rede grande com muitas correções ou posições. No `server { }` que atende o Zabbix, ponha `client_max_body_size 16m;` e recarregue o nginx. As imagens oficiais já aceitam 8 MB.

Guarde também uma cópia do `.env` onde a sua equipe guarda senhas.

### Trocar de ambiente

Para outra máquina, outro Zabbix ou uma versão nova dele instalada do zero:

1. No ambiente antigo, baixe a cópia pela página.
2. No novo, faça a instalação, do passo 1 ao 11. Os hosts já têm de estar no Zabbix, com o mesmo nome técnico (*Host name*) ou, na falta, o mesmo nome visível: é por eles que cada correção acha o equipamento, porque os números internos mudam de um Zabbix para outro.
3. Restaure a cópia. Se o resumo disser que há registros de fora, eles citam equipamento, ou mapa do Zabbix, que não existe ali com esse nome ou que o usuário do agente não enxerga (passo 8). Cadastre o que falta, espere a leitura seguinte, de até 15 minutos, e restaure de novo, com o mesmo arquivo.
4. Refaça o que é de cada ambiente, e não vai na cópia: os grupos que corrigem (passo 14) e o acesso do agente de IA de cada pessoa.

### Cópia do banco, para voltar de versão

Antes de atualizar (passo 16), copie o banco inteiro: é ele que a versão anterior entende. Crie `/opt/topologia-viva/copiar.sh`:

```bash
#!/bin/sh
# Copia o banco do agente, com ele no ar, e guarda 30 dias.
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p copias
docker compose exec -T agente python -c "
import sqlite3, sys
copia = sqlite3.connect('/dados/copia.sqlite')
sqlite3.connect('/dados/agente.sqlite').backup(copia)
estado = copia.execute('pragma integrity_check').fetchone()[0]
copia.close()
sys.exit(0 if estado == 'ok' else 'cópia com defeito: ' + estado)"
docker compose exec -T agente cat /dados/copia.sqlite > "copias/agente-$(date +%F-%H%M).sqlite"
find copias -name 'agente-*.sqlite' -mtime +30 -delete
echo ok
```

```bash
chmod 700 copiar.sh && ./copiar.sh && ls -l copias
```

Deve dizer `ok` e listar o arquivo. Se o banco ou a cópia tiver defeito, ele sai com erro, diz o motivo e não apaga as cópias antigas.

**Devolver o banco.** O que foi corrigido depois da cópia se perde.

```bash
docker compose stop agente
docker compose run --rm -T agente sh -c 'rm -f /dados/agente.sqlite* && cat > /dados/agente.sqlite' < copias/agente-2026-01-31-0315.sqlite
docker compose up -d
```

Não use `docker cp` para devolver: o arquivo troca de dono, e o agente não sobe. Depois, abra **Conversa → Conectar o meu agente** e confira os acessos: a cópia pode trazer de volta um que já tinha sido encerrado.

## 16. Atualizar

**Primeiro o módulo, logo depois o agente.** Ao contrário, o módulo antigo não conhece o que o agente novo lhe manda esconder, e pode mostrar a um usuário o nome de um mapa que ele não devia ver. A conversa também para: o agente novo recusa os pedidos do módulo antigo.

1. **Cópia do banco:** `cd /opt/topologia-viva && ./copiar.sh`. Não tem esse arquivo? Crie-o como no fim do [passo 15](#cópia-do-banco-para-voltar-de-versão). A cópia diária não serve aqui: a versão anterior não a lê.
2. **Pacote:** `mkdir -p novo && cd novo`, e repita aí o passo 3, sem a linha do `sudo install`. O `.env` que vem é só o modelo da versão nova: o seu fica onde está.

   **Com uma imagem que você montou** (a sua `AGENTE_VERSAO` termina em `-voz`, `-cli` ou `-voz-cli`), monte agora a da versão nova, como em [Ligar a voz no servidor](CONVERSA.md#ligar-a-voz-no-servidor) ou em [Falar no painel com a sua assinatura](CONVERSA.md#falar-no-painel-com-a-sua-assinatura). Ela não é publicada, e sem ela o item 4 para no meio, com o módulo já trocado.
3. **Módulo.** O antigo sai da pasta `modules`: lá dentro, o Zabbix o veria como um segundo módulo. Nos casos A e C:

   ```bash
   MODULOS=$(ls -dr /usr/share/zabbix/ui/modules /usr/share/zabbix/modules 2>/dev/null | head -1)
   ( set -e; cd /opt/topologia-viva
   ls "${MODULOS:?volte ao passo 2}/topologia_viva/manifest.json" novo/topologia_viva.zip
   sudo rm -rf modulo-anterior
   sudo mv "$MODULOS/topologia_viva" modulo-anterior
   sudo unzip -q novo/topologia_viva.zip -d "$MODULOS"
   sudo chown -R root:root "$MODULOS/topologia_viva" )
   command -v restorecon >/dev/null && sudo restorecon -R "$MODULOS/topologia_viva"
   sudo systemctl reload 'php*-fpm.service'
   systemctl list-units --plain --no-legend 'php*-fpm.service'
   ```

   Devem sair os dois caminhos e, no fim, a linha do php-fpm. Se ela não sai, o PHP roda dentro do Apache: `sudo systemctl reload apache2`.

   No caso B, na pasta do `docker-compose.yml` do Zabbix:

   ```bash
   ( set -e
   ls modulos/topologia_viva/manifest.json /opt/topologia-viva/novo/topologia_viva.zip
   rm -rf modulo-anterior
   mv modulos/topologia_viva modulo-anterior
   unzip -q /opt/topologia-viva/novo/topologia_viva.zip -d modulos
   docker compose up -d --force-recreate zabbix-web )
   ```
4. **Agente:** troque o `docker-compose.yml` pelo da versão nova. O que é seu fica no `.env` e no `docker-compose.override.yml`.

   ```bash
   cd /opt/topologia-viva
   cp docker-compose.yml docker-compose.yml.anterior && cp novo/docker-compose.yml .
   diff <(grep -oE '[A-Z_]+=' .env | sort -u) <(grep -oE '[A-Z_]+=' novo/.env | sort -u) | grep '>'
   ```

   O `diff` lista as variáveis que a versão nova trouxe, e o `novo/.env` explica cada uma. Se não sai nada, não há nenhuma. Anote a `AGENTE_VERSAO` de agora, ponha a nova no `.env` e suba:

   ```bash
   docker compose pull && docker compose up -d
   ```

   Com uma imagem que você montou, a versão nova leva o mesmo final, e o comando é só `docker compose up -d`.
5. **Confira:** a versão em *Modules*, o `/saude` do passo 9, a página como Super Admin e como usuário comum.

Não clique em *Scan directory* com a pasta do módulo fora do lugar: o Zabbix apaga o registro, e com ele vão o endereço do agente, os grupos do passo 14 e **a negação do passo 6**. Se acontecer, refaça os passos 5, 6, 7, 10 e 14, nessa ordem.

## 17. Voltar atrás

**Desligar já, sem perder nada:** *Administration → General → Modules*, clique em **Enabled**. A página some para todos na hora. O resto do Zabbix não depende dela.

**Voltar à versão anterior**, as três partes, nesta ordem:

1. **Agente:** pare-o, e ponha a versão anterior em `AGENTE_VERSAO`, no `.env`.

   ```bash
   cd /opt/topologia-viva && docker compose stop agente
   mv docker-compose.yml.anterior docker-compose.yml
   ```
2. **Módulo**, casos A e C:

   ```bash
   MODULOS=$(ls -dr /usr/share/zabbix/ui/modules /usr/share/zabbix/modules 2>/dev/null | head -1)
   ( set -e; cd /opt/topologia-viva
   ls modulo-anterior/manifest.json
   sudo rm -rf "${MODULOS:?volte ao passo 2}/topologia_viva"
   sudo mv modulo-anterior "$MODULOS/topologia_viva" )
   sudo systemctl reload 'php*-fpm.service'
   ```

   No caso B, na pasta do `docker-compose.yml` do Zabbix:

   ```bash
   ( set -e
   ls modulo-anterior/manifest.json
   rm -rf modulos/topologia_viva
   mv modulo-anterior modulos/topologia_viva
   docker compose up -d --force-recreate zabbix-web )
   ```
3. **Banco:** devolva o que o `copiar.sh` guardou antes de atualizar (passo 15), o que também sobe o agente. O antigo pode não entender o banco do novo.

**Desinstalar:**

1. Desligue o módulo, apague a pasta `topologia_viva` de `modules` e clique em **Scan directory**. Deve dizer `Module deleted: modules/topologia_viva`. No caso B, tire a linha do volume e suba a tela antes do *Scan directory*.
2. Tire o bloco do `/topologia-viva/mcp` e recarregue o servidor web.
3. No agente: `docker compose down`. Com `-v`, vão junto as correções e as cópias diárias: baixe antes uma pela página.
4. No Zabbix, apague o usuário `topologia-viva`, o grupo e o papel dele. O token vai com o usuário.

## Quando algo dá errado

O que o agente diz: `docker compose logs --tail 50 agente`. Nenhum token aparece nesse log.

**No agente**

| O que se vê | O que é | O que fazer |
|---|---|---|
| `ponha no .env a versão do módulo instalado` | falta `AGENTE_VERSAO` | passo 9 |
| o container reinicia sem parar, e o log diz `falta definir: …` | falta uma variável no `.env` | preencha e `docker compose up -d` |
| `AGENTE_TOKEN precisa de pelo menos 24 caracteres` | segredo curto | gere com `openssl rand -hex 32` |
| `CERTIFICATE_VERIFY_FAILED` | CA interna | fim do passo 9 |
| `Not authorized.`, `Session terminated, re-login, please` ou `API token expired` | token do Zabbix errado, desligado, apagado ou vencido | crie outro (passo 8) e troque no `.env` |
| `No permissions to call "…"` | falta um dos cinco métodos no papel | passo 8 |
| `nenhum host mostra o template dele` | falta leitura nos grupos de templates | passo 8 |
| `proxies que medem hosts e não vieram em proxy.get` | 8.0: *Proxy access list* | passo 8 |
| `a cópia do dia falhou` | sem espaço ou sem permissão no volume | libere espaço: sem ele, as correções também não são gravadas |
| `attempt to write a readonly database` | o banco voltou com outro dono | devolva como no passo 15 |
| `/saude` com `"hosts": 0` | o grupo não lê nenhum grupo de hosts | passo 8 |

**Na página**

| O que se vê | O que é | O que fazer |
|---|---|---|
| `Scan directory` diz `No new modules discovered` | pasta errada ou sem leitura | a conferência do passo 4 |
| ao ligar, `Cannot enable module`; ou a página some, e *Modules* avisa `Identical actions are used by modules located at …` | a cópia antiga em `network_topology` | passo 4: tire a pasta e clique em *Scan directory* |
| `Page not found` para quem devia ver | o papel da pessoa nega o módulo | passo 14 |
| todos veem a página | o registro foi refeito, ou o papel é novo | passo 6, em todos os papéis |
| `O agente não respondeu.` | a tela não alcança o agente | passo 10, do servidor da tela |
| no **Testar**, `O endereço não respondeu como o agente.` | o agente está parado, ou a URL ou a porta está errada | passo 10, do servidor da tela |
| `O agente recusou o token configurado.` | não é o `AGENTE_TOKEN` | copie do `.env`, sem espaço |
| `O agente recusou o pedido. Se o módulo e o agente são de versões diferentes…` | versões diferentes | passo 16 |
| o mapa aparece com os nomes e sem os ícones | o servidor web manda uma `Content-Security-Policy` própria, que o Zabbix não traz | libere nela `img-src 'self' data: blob:` |
| a página abre em branco | outro módulo ou o navegador | F12, aba *Console*, e o log do PHP |

Não resolveu? Abra um pedido em [Issues](https://github.com/chicoIA/zabbix-topologia-viva/issues) com a versão do Zabbix, a do módulo e a frase do erro. É público: **não ponha nome de host, IP nem token**. Falha de segurança tem outro caminho: [SECURITY.md](../SECURITY.md).

## O que foi provado, e o que não foi

Em dezembro de 2026, em containers criados do zero, com os comandos deste guia:

- **no 7.0.33, o guia seguido por quem não o escreveu:** o caso B inteiro; o caso A quase inteiro, com um container no lugar do servidor; e os passos que mudam no caso C. Entram aí a cópia do banco e a devolução, a troca da 6.0.0 para a 6.0.1 e a volta, e 13 linhas das tabelas de problemas;
- **os comandos que esse teste fez mudar,** em um Debian 12 com systemd 252 e Docker 28, com módulo, tela e php-fpm de mentira: a cópia e a devolução, a troca e a volta do módulo nos casos A e B, o reload do php-fpm, e a regra da 8090 no caso C, que segue valendo depois de reiniciar o Docker e a máquina;
- **no 7.0.33 e no 8.0.1:** registrar desligado, negar aos papéis e ligar, com o usuário comum sem menu e sem página; o usuário do agente, com os cinco métodos e sem acesso à tela; o agente no caso B e a ligação com a página; o conflito com a cópia antiga em `network_topology`; e o `/topologia-viva/mcp` no caso B: 405, 401 e 404 de dentro, 403 de outra rede, 404 sem HTTPS, e 502 com o agente parado e a tela no ar;
- **só no 7.0.33:** os cliques dos passos 5 a 7, no navegador; a perda da negação quando o registro é refeito; e a CA interna no agente;
- o bloco do 12.2, em um nginx 1.30, e o do 12.3, no Apache 2.4 do macOS, com as mesmas respostas;
- Claude Code 2.1.358, OpenCode 1.17.7 e Gemini CLI 0.20.2 pelo HTTPS com CA interna: sem a variável, recusam; com ela, conectam.

**Ainda não foi provado:**

- o guia inteiro baixando do GitHub e do ghcr.io: ele foi testado antes de a primeira versão sair, com um servidor local no lugar dos dois;
- o Zabbix instalado por pacote em um Debian ou RHEL de verdade: os logs, o SELinux, o Apache e o php-fpm do sistema;
- a troca entre versões que guardam o banco de formas diferentes: a 6.0.0 e a 6.0.1 do teste têm o mesmo código;
- a regra da 8090 em uma máquina com `ufw` ou `firewalld` ligado;
- os cliques do passo 8 para o grupo, o usuário e a partilha do mapa: no teste, foram feitos pela API;
- o guia inteiro no 8.0, e o aviso do *Proxy access list*;
- nas tabelas de problemas, módulo e agente de versões diferentes, e a página em branco;
- o Codex, o Antigravity e outros agentes por HTTPS com CA interna;
- Zabbix atrás de balanceador.
