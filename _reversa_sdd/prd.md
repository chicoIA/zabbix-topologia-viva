# PRD: Topologia Viva para Zabbix

## A ideia em uma frase

O Zabbix sabe **quem está vivo**. Este projeto descobre **quem é vizinho de quem**, prova por que acredita nisso e mostra **onde a corrente arrebentou**.

## O problema

Uma rede de provedor real (referência: cerca de 1.400 hosts ativos, Zabbix 7.0) mistura switches, roteadores, OLTs, rádios e sites. Nela:

- nenhum item LLDP é coletado, e parte dos equipamentos responde à MIB LLDP com tabela vazia;
- a vizinhança existe, mas espalhada: descrição de interface, nome do rádio par, cerca de 200 mapas desenhados à mão, pares `PTP-A-B` / `PTP-B-A`;
- quando algo cai, dezenas de alertas soam e ninguém vê qual é o primeiro elo rompido.

## A metáfora que organiza o sistema: a investigação

| Na investigação | No sistema |
|---|---|
| **Prova** | um indício de vizinhança, com fonte e texto original |
| **Veredito** | confiança de 0 a 100 e rótulo: confirmada, provável ou presumida |
| **Conflito** | duas provas apontam vizinhos diferentes na mesma porta: possível cabo trocado ou descrição velha |
| **Órfão** | host sem nenhuma prova de vizinhança |
| **Investigador** | a IA, que só recebe os casos que as regras não fecham |
| **Epicentro** | o elo exato onde o vivo encontra o caído |
| **Sombra** | o que está caído *atrás* do epicentro: consequência, não causa |
| **Cego** | sem medição confiável (proxy fora, dado velho): não é queda |

Use estes nomes no código, na tela e nas mensagens.

## Promessas do produto

1. **Órfão zero.** Todo host ativo tem ao menos uma ligação: física, virtual ou via internet (TCP, UDP, VPN). Quando não há prova de vizinhança, a ligação é a de gerência (host ↔ proxy que o mede), desenhada como presumida. O mapa nunca finge saber.
2. **Toda linha se explica.** Clicar em uma ligação abre o dossiê com as provas.
3. **VLAN mora na porta.** Interfaces VLAN aparecem aninhadas na porta física que as carrega.
4. **O mapa aponta o epicentro**, não só pinta tudo de vermelho.
5. **Sem LLDP não é beco sem saída.** O sistema diz qual é o próximo meio de coleta para cada host e entrega o template.
6. **A IA propõe, a regra confere, a pessoa decide.** Funciona inteiro com a IA desligada.

## Fora de escopo

- Escrever no Zabbix a partir do agente (criar host, vincular template, mudar mapa).
- Configurar equipamentos.
- Compatibilidade com o projeto de base. As telas antigas continuam no pacote, mas não limitam decisões novas.

## Medidas de sucesso

| Medida | Alvo |
|---|---|
| Hosts com ao menos uma ligação | 100% |
| Hosts com vizinhança (não só gerência), sem IA | medir na primeira execução real e registrar em `NOTAS.md`; é a linha de base |
| Ligação proposta pela IA sem prova citável | 0 |
| Tempo entre a queda no Zabbix e o epicentro no mapa | até 90 s |
| Nome de cliente enviado à IA | 0 |
