# 018: posição padrão do mapa e cópia para trocar de ambiente

Pedido do mantenedor em 2026-12-29, ao instalar na produção: "posição dos equipamentos quando você arrasta deve ter uma opção de salvar como padrão pro mapa; se for salvado, deve ir o estado para o banco também. Isso deve ser perpetuado, e coloque um método pra salvar o backup, pra eventual troca de ambiente."

| RF | O que | Pronto quando |
|---|---|---|
| RF-01 | O Super Admin salva o lugar dos equipamentos como o padrão do mapa aberto (RD-39) | fica no banco do agente, e quem abrir o mapa em outro navegador vê os equipamentos nesses lugares |
| RF-02 | Cada pessoa ainda arrasta no navegador dela, e volta ao padrão quando quiser | "Voltar à posição padrão", no Mais; um padrão novo vale para todos na leitura seguinte |
| RF-03 | Quem não é Super Admin só recebe o lugar do que enxerga | nenhum id de host, proxy ou mapa oculto na resposta |
| RF-04 | O agente guarda sozinho uma cópia por dia do que as pessoas definiram, das últimas 30 (RD-40) | `copias/`, na pasta de dados, sem nada agendado no servidor |
| RF-05 | O Super Admin baixa a cópia pela página e a restaura, com um resumo antes de trocar | restaurada em outro Zabbix, a correção cai no equipamento de mesmo nome, com outro id |
| RF-06 | Restaurar não perde o que havia | o agente guarda uma cópia de antes; arquivo estragado, ou de rede que não tem nenhum daqueles equipamentos, não muda nada |

Decisões:

- **D-01.** O padrão é um por mapa: os três da rede inteira e cada submapa. A vizinhança de um host não tem padrão: é uma consulta.
- **D-02.** Só o Super Admin salva. Quem corrige por grupo (013, D-24) pode não ver o mapa inteiro, e salvaria um padrão com buracos.
- **D-03.** O navegador guarda o lugar dos equipamentos e o carimbo do padrão em que o desenho começou, na mesma entrada. Padrão novo descarta o lugar guardado no navegador de cada um: sem isso quem já abriu o mapa nunca veria o padrão, porque o navegador guarda o lugar de todos desde a primeira visita.
- **D-04.** A cópia é um JSON com o nome técnico e o nome visível de cada host, e não o arquivo do SQLite: hostid, sysmapid e proxyid mudam de um Zabbix para outro. O id da ligação é um hash das pontas (RD-29) e é refeito. Não há tentativa de reconhecer "o mesmo Zabbix": a primeira versão tinha, e errava com host desligado, com cópia pequena e com banco clonado.
- **D-05.** Restaurar troca tudo, e não junta: juntar duas histórias de correção pede decidir caso a caso qual vale.
- **D-06.** Fora da cópia: os acessos dos agentes das pessoas (são credenciais), o cache da IA e a memória de provas (o agente refaz), o endereço e o token do agente e os grupos que corrigem (são do Zabbix de cada ambiente).

Limites conhecidos:

- O ponto desenhado à mão em um mapa do Zabbix (uma imagem ligada a vários hosts) leva no id o menor hostid deles, que muda: em outro Zabbix ele ganha lugar novo.
- A rejeição de uma ligação entre duas portas de segmento, que só a IA propõe, pode não casar em um Zabbix em que a ordem dos ids desses dois hosts é a contrária: a proposta volta, e alguém a rejeita de novo.
- O funil compara cada ligação com cada rejeição. Um arquivo feito à mão com milhares de rejeições o prende por minutos. Só o Super Admin restaura.
- Duas abas do mesmo navegador arrastando no mesmo mapa: vale a última que salva, como sempre foi.
