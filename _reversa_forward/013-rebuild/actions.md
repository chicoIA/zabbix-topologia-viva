# Actions: Rebuild da Topologia Viva

> Identificador: `013-rebuild`
> Data: `2026-12-25`
> Roadmap: `_reversa_forward/013-rebuild/roadmap.md`

## Como se divide

Branch `codigo/013-rebuild`, a partir da 012. Cada frente da etapa 2 tem um subagente, uma branch local e um diretório de trabalho próprios. Quem codifica escreve antes o teste que falha. Quem revisa não é quem escreveu.

Dono de cada arquivo na etapa 2. Os outros não mexem nele:

| Frente | Arquivos |
|---|---|
| Dados | `agente/{papel,provas,correlacao,estado,zabbix,interfaces,coleta,investigador,validar}.py` e os testes deles |
| Tela | `assets/js/viva/` e `assets/js/mesa/`, menos `conversa.js` e `tipos.js`; `views/`; `assets/css/topologia-viva.css`, menos o bloco da conversa; e os testes deles, com `pagina.test.mjs` |
| Operador | `agente/{conversa,banco,mcp,servidor,mesa,tipos}.py`, `agente/prompts/conversa.md`, `topology/Portao*.php`, `topology/ClienteAgente.php`, `actions/TopologiaViva*.php`, `assets/js/viva/conversa.js`, o bloco `.tv-conversa` do CSS e os testes deles |
| Instalação | `docs/`, `README.md`, `agente/README.md`, `docker-compose.yml`, `.env.exemplo`, `agente/tests/{conferir_zabbix,preparar_zabbix}.py` e `docker-compose.teste.yml` |

`tipos.js`, o esquema, o filtro do PHP e as amostras (`fixtures/`) só mudam na etapa 1. `assets/js/dist/` é refeito uma vez só, na junção.

## Ações

| ID | Descrição | Requisitos | Depende de | Status |
|---|---|---|---|---|
| **Etapa 1** | **Base, em sequência** | | | |
| T001 | Remoção das telas herdadas, com portões, build, deploy e CI ajustados (D-01, D-04) | RF-21 | - | `[X]` |
| T002 | Id e namespace do módulo (D-02), o item Sobre e o `SECURITY.md` (D-03) | RF-21 | T001 | `[X]` |
| T003 | Contratos da seção 2 do roadmap: esquema, filtro do PHP, `http-agente.md` e amostra. Regras em `domain.md`: RD-34 tipo do equipamento, RD-35 tecnologia da ligação, RD-36 tipo definido por uma pessoa; RD-14, RD-24, RD-26 e RD-31 a RD-33 atualizadas | todos | T002 | `[X]` |
| T004 | Costuras entre as frentes: `agente/tipos.py` com as listas e `definicoes()`, já chamada no fim de `estruturar`; as tabelas `definicao` e a da hora da queda; `assets/js/viva/tipos.js` com `tipoDa`, `filtrosDa` e os nomes; a assinatura de `pintarEquipamento`; a retirada da abertura do host; e o diálogo do agente com lugar para os grupos | todos | T003 | `[ ]` |
| **Etapa 2** | **Quatro frentes em paralelo** | | T004 | |
| T010 | Dados: tipo e fabricante (D-05, D-06) | RF-01, RF-02 | | `[ ]` |
| T011 | Dados: só prova medida diz que está de pé (D-15) e a hora da queda (D-14) | RF-07 | | `[ ]` |
| T012 | Dados: cabo pela porta que cita o vizinho OSPF (D-07), medido contra o NMS | RF-13 | T011 | `[ ]` |
| T013 | Dados: interface da vizinhança, VPN por tecnologia, LAN-to-LAN, túnel pela descrição, DWDM, BGP, não identificada e sessão sem dono (D-08 a D-13) | RF-12, RF-14 a RF-16 | T012 | `[ ]` |
| T020 | Tela: desenhar primeiro o que o protótipo não provou (filtro, "Todas" nas cores finais e nos dois temas, vista de longe), medir na demonstração e mandar as imagens ao mantenedor | RF-03, RF-05, RF-09 | | `[ ]` |
| T021 | Tela: ícones, nó com três linhas, curvas e nome da porta nas pontas (D-16, D-17, D-20, D-23) | RF-01, RF-02, RF-04, RF-09 | T020 | `[ ]` |
| T022 | Tela: traços, filtros, legenda, sinais por cima do tipo e L2VPN fora de "Todas" (D-18, D-19); no dossiê, a tecnologia, a origem dela e o botão Ajustar | RF-03, RF-05, RF-06, RF-10, RF-12, RF-15, RF-16 | T020 | `[ ]` |
| T023 | Tela: painel do equipamento, também dentro da Conversa, e interrupções em uma linha (D-21, D-22) | RF-07, RF-08, RF-15 | T021 | `[ ]` |
| T024 | Tela: conversa, mesa, dossiê, escada e diálogos no estilo do mapa novo | RF-11 | T021, T022 | `[ ]` |
| T030 | Operador: grupos na configuração, com o aviso de que a pessoa também precisa do módulo no papel; `corrige`; ensaio, correções e avisos pela visão de quem pediu; MCP com os hosts da pessoa (D-24 a D-27) | RF-17, RF-18 | | `[ ]` |
| T031 | Operador: `definir_tipo` no agente, no portão, no MCP e no painel (D-28, D-29) | RF-19 | T030 | `[ ]` |
| T032 | Operador: acessos de todos para o Super Admin, e aviso de endereço sem TLS (D-31) | RF-20, RF-22 | T030 | `[ ]` |
| T040 | Instalação: guia em português no lugar do herdado, com nginx, Apache, papéis, cópia e volta atrás (D-30, D-32, D-33) | RF-22, RF-23 | | `[ ]` |
| T041 | Instalação: escrever o roteiro contra os contratos: papel com o módulo negado, grupo, ajuste de tipo, quatro ferramentas, e o caminho HTTPS (405 no GET, 403 de fora, 404 nas outras rotas) | RF-17 a RF-23 | | `[ ]` |
| **Etapa 3** | **Junção e prova** | | etapa 2 | |
| T050 | Juntar as quatro frentes, refazer o pacote e passar todos os portões | todos | | `[ ]` |
| T051 | Revisão independente em paralelo: vazamento ao operador, regras contra a rede real, tela e acessibilidade, simplicidade. Cada achado passa por um cético antes do conserto | todos | T050 | `[ ]` |
| T052 | Demonstração: sobreposição, desempenho, tipos contra o NMS, ordem das interrupções com alertas fictícios, Chrome e Firefox, dois temas | RF-03 a RF-16 | T051 | `[ ]` |
| T053 | Zabbix 7.0 e 8.0 criados do zero: roteiros completos; Claude Code e OpenCode pelo HTTPS, com certificado de CA interna; e o guia seguido por um subagente que não o escreveu | RF-17 a RF-23 | T051 | `[ ]` |
| **Etapa 4** | **Com o mantenedor** | | etapa 3 | |
| T060 | Ele vê na demonstração e aprova ou pede ajuste | Q9 | | `[ ]` |
| T061 | Com o ok dele: enviar, juntar na `main` e publicar a versão | Q9 | T060 | `[ ]` |
| T062 | A instalação pelo guia, por outra equipe | Q10 | T061 | `[ ]` |
| T063 | Com o ok dele: liberar o módulo no papel de quem vai usar e escolher os grupos | Q10 | T062 | `[ ]` |
| **Etapa 5** | **Coleta (RF-24), com autorização a cada vínculo** | RF-24 | T061 | `[ ]` |

## Notas de execução

- **T001.** Saíram 357 arquivos, e o ZIP caiu de 1,9 MB para 448 KB. O `CHANGELOG.md` fica no repositório como histórico do original, fora do ZIP, e o `CONTRIBUTING.md` foi reescrito para os portões que sobraram. As descrições dos templates `nt_bgp`, `nt_ospf` e `nt_vlan` falavam das telas removidas e passaram a dizer o que o agente lê neles. O CI roda os testes PHP no 8.2 e no 8.5, que é o das imagens do Zabbix. No 8.5, `TopologiaVivaPortoesTest` falhava porque o teste imprimia antes da action responder.
- **T002.** O id, a pasta, o ZIP e o namespace trocaram de uma vez, com um teste que confere se os quatro andam juntos. O gerenciador de módulos do 7.0 e do 8.0 carrega este módulo ao lado do original (v5.6.50) sem conflito. Ao lado de uma cópia deste fork anterior à 013, na pasta `network_topology`, os dois se desligam, porque têm as mesmas rotas: apague a pasta antiga. O Sobre está em `assets/js/viva/sobre.js`: quem refizer a tela o leva junto. O ambiente de teste que já existe monta a pasta antiga e guarda nela o endereço do agente: crie-o de novo. Falta o dono do repositório ligar o aviso privado de falha no GitHub.
