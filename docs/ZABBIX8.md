# Zabbix 8.0

A Topologia Viva funciona com um código só no Zabbix 7.0 e no 8.0. Em 2026-12-24 o mesmo roteiro passou em um 7.0.33 e em um 8.0.1 de teste, os dois recém-instalados: página, permissões, mesa, escada, importação dos templates e coleta por SNMP de equipamentos simulados, com o agente lendo pela API. A tela foi vista nos sete temas do 8.0.1.

**Não foi testado:** migração de um banco de verdade, proxy 7.0 ligado a servidor 8.0 e coleta por SSH no 8.0.

## Antes de migrar

1. **PHP e banco.** O 8.0 pede PHP 8.2 ou mais novo; PostgreSQL 15, MySQL 8.4 ou MariaDB 10.11; e TimescaleDB 2.20, se for o caso.
2. **PHP com correção de segurança, já no 7.0.** O manual das duas versões avisa de duas falhas críticas do PHP (CVE-2026-109618 e CVE-2026-109619), que deixam executar código no servidor web sem login. Estão corrigidas a partir do 8.2.35, 8.3.36, 8.4.27 e 8.5.12, ou pela correção da distribuição. Veja com `php -v` no servidor da tela do Zabbix.
3. **Vá direto para o 8.0.1 ou mais novo.** O 8.0.0 tem um defeito que derruba o servidor e põe host no proxy errado quando se muda o host de grupo de proxies ou de nome (ZBX-28376). No 7.0, a correção veio no 7.0.33.
4. **Anote a configuração do agente:** o endereço, em *Topologia Viva → Agente*. O token não aparece nessa tela: é o `AGENTE_TOKEN` do `.env` do agente.

## Na migração

5. **Instalação por pacote: ponha o módulo na pasta nova antes de abrir a tela de módulos.** Do 7.2 em diante o pacote oficial usa `/usr/share/zabbix/ui`, e não mais `/usr/share/zabbix`. O `deploy.sh` acha a pasta sozinho. Se alguém clicar em *Scan directory* com o módulo ainda na pasta antiga, o Zabbix apaga o registro dele, e com ele vão o endereço e o token do agente, os grupos que corrigem e a escolha de quem vê a página: todos os papéis voltam a ver. Se acontecer, refaça os passos 5, 6, 7, 10 e 14 do [guia de instalação](INSTALACAO.md), nessa ordem. Nas imagens Docker oficiais a pasta não mudou.
6. **Atualize os proxies logo depois do servidor.** Um proxy 7.0 ligado a um servidor 8.0 continua entregando dados, mas não recebe configuração nova: template vinculado nesse meio tempo não chega a ele.

## O usuário do agente

Quem migra com o usuário que já existe não precisa mudar nada. Usuário, grupo ou papel **criado no 8.0** nasce mais fechado, e os papéis de fábrica *User role* e *Admin role* também vêm sem acesso à API:

7. **Papel:** em *Access to API*, marque *Enabled*, escolha *Allow list* e ponha os cinco métodos do [guia de instalação](INSTALACAO.md#8-criar-o-usuário-do-agente). No 8.0 o papel novo nasce com o acesso desligado, e a lista vazia nega tudo.
8. **Grupo:** na aba *Proxy access list*, deixe *Proxies* e *Proxy groups* em *Deny list*, sem nada selecionado. O grupo novo nasce em *Allow list* vazia, e o agente não recebe proxy nenhum, sem erro. Se acontecer, o log diz `proxies que medem hosts e não vieram em proxy.get`. Nas duas versões, dê também leitura nos grupos de templates: sem ela o Zabbix esconde o template do host, e a escada não sabe o fabricante.

## O que muda no dia a dia

| No Zabbix 8.0 | Na Topologia Viva |
|---|---|
| O item de walk que não traz nada fica **não suportado**, com `No Such Object` ou `No Such Instance` no erro. No 7.0 ele grava texto vazio | nada: o agente lê os dois do mesmo jeito, item a item, e a escada chega aos mesmos degraus. A tabela que esvazia deixa o valor antigo no item, e o agente não o usa. Como a API não diz a hora dessa coleta, ele conta uma por hora enquanto a interface SNMP do item responde. Vale o que o **proxy** que mede o host faz, e não o servidor |
| Proxy tem permissão, e o Zabbix esconde o nome de quem não a tem | a página mostra `proxy sem acesso` no lugar do nome, com o estado |
| Existe o ping `icmppingretry`, que insiste antes de dar o host por caído | vale como `icmpping` |
| `hostinterface.create`, `update` e `delete` saíram da API | nada: só lemos. Script seu que mude interface passa a usar `host.update` |
| A página de um módulo não serve mais como *URL (after login)* | use um favorito para `zabbix.php?action=topologia.viva.view` |
| Pode aparecer uma faixa de avisos da Zabbix no alto da página | o mapa se ajusta no ciclo seguinte. Para desligar a faixa: `$ZBX_FEATURE_FLAGS['banners_enabled'] = false` no `zabbix.conf.php`, ou `ZBX_BANNERS_ENABLED=false` na imagem Docker |
| A tela *Modules* pode ser desligada | se ela não aparecer, veja `$ZBX_FEATURE_FLAGS['modules_config_enabled']` no `zabbix.conf.php` |

## Conferir em outra versão

O ambiente de teste sobe em qualquer versão com imagem oficial (`agente/tests/docker-compose.teste.yml`, instruções no alto do arquivo). Para uma que não seja a 7.0 nem a 8.0, copie o `zabbix8.env` e troque a versão, o nome do projeto, as portas e o sufixo: na 7.4, `TV_SUFIXO=-74`. Depois do `preparar_zabbix.py`, dois roteiros dizem o que passou:

- `agente/tests/conferir_zabbix.py`: a página, a permissão e quem corrige, como Super Admin e como usuários com menos acesso, e o `/mcp` pelo HTTPS;
- `agente/tests/conferir_coleta.py`: os templates, a coleta de equipamentos SNMP simulados e a escada, com o usuário que o guia de instalação manda criar.

## Fontes

- [Requisitos do 8.0](https://www.zabbix.com/documentation/8.0/en/manual/installation/requirements) e do [7.0](https://www.zabbix.com/documentation/7.0/en/manual/installation/requirements)
- [Pasta nova do pacote, no 7.2](https://www.zabbix.com/documentation/7.2/en/manual/installation/upgrade_notes_720)
- [Walk sem resultado, no 7.4](https://www.zabbix.com/documentation/7.4/en/manual/installation/upgrade_notes)
- [Compatibilidade entre versões](https://www.zabbix.com/documentation/8.0/en/manual/appendix/compatibility)
- [Grupos de usuários no 8.0](https://www.zabbix.com/documentation/8.0/en/manual/config/users_and_usergroups/usergroup)
- [ChangeLog do 8.0](https://raw.githubusercontent.com/zabbix/zabbix/release/8.0/ChangeLog) e do [7.0](https://raw.githubusercontent.com/zabbix/zabbix/release/7.0/ChangeLog)
