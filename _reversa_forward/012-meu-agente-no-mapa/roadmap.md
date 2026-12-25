# Roadmap: O meu agente no mapa

> Identificador: `012-meu-agente-no-mapa`
> Data: `2026-12-25`
> Requirements: `_reversa_forward/012-meu-agente-no-mapa/requirements.md`

O contrato das rotas continua no roadmap da 009, seções 5.2 a 5.5, já com o que muda aqui.

## 3. Decisões técnicas

| ID | Decisão | Justificativa | Alternativas descartadas | Confidência |
|---|---|---|---|---|
| D-01 | O agente da pessoa é o cliente MCP, com o login dela. O mapa não guarda login nem token de plano nenhum | é o uso normal de cada agente. Os termos do Claude não deixam um serviço atender outras pessoas com o plano de alguém | o token da assinatura dentro do agente do mapa (já existe em `IA_PROVEDOR=claude`, e continua, para uso próprio) | 🟢 |
| D-02 | O painel mostra o texto pronto de cada agente, em uma tabela (`AGENTES`, em `conversa.js`). As chaves são as mesmas no portão e no agente do mapa, e um teste confere | é o que a pessoa cola; agente novo é uma linha em cada lista | página de ajuda com os passos; instalador que mexe na configuração da pessoa | 🟢 |
| D-03 | Um acesso por pessoa e por agente, no SQLite (`acesso_mcp`), só com o resumo do token. Vale 90 dias | conectar outro agente não derruba o primeiro, e o reinício do agente do mapa não derruba nenhum | token único de 8 h na memória (009, D-07); OAuth, que tiraria o token da tela, mas é um servidor de autorização a mais | 🟡 decisão da bancada, o mantenedor pode vetar |
| D-04 | Com a página do dono fechada há mais de uma hora, o `/mcp` conecta e lista as ações, e só recusa **executar**, com uma frase que diz o que fazer | o agente abre antes da página; com `401` ele desistia da conexão, ou pedia login | `401`, como na 009 | 🟢 |
| D-05 | `explicar_ligacao` sem argumento devolve a tela da pessoa: o assunto selecionado e o rascunho. É o mesmo texto que a IA do painel recebe | "essa ligação" passa a valer fora do painel, sem ação nova na lista fechada | ação nova, `o_que_esta_na_tela` | 🟢 |
| D-06 | `MCP_URL` diz o endereço do `/mcp` visto da máquina da pessoa. Sem ele, vale o que o módulo conhece, o portão marca (`mcp.do_modulo`), e a tela avisa sempre | só quem instala sabe por onde a máquina da pessoa chega, e só o portão sabe de onde o endereço veio | adivinhar pelo endereço da página; julgar pelo texto do endereço: `127.0.0.1` serve no túnel, e sem ele é outra máquina | 🟢 |
| D-07 | As instruções do servidor MCP dizem ao agente para propor quando a pessoa afirma que o mapa está errado | medido: sem isso, o Claude Code defendia o mapa em vez de propor | deixar por conta do modelo | 🟢 |

## 7. Riscos

- **O agente da pessoa pode mais que o mapa.** O servidor MCP só dá as três ações, mas o agente tem na máquina dela o que ela lhe deu: terminal, arquivos, SSH. Pedido para reiniciar um equipamento, um deles procurou outro caminho. As instruções dizem que pelo mapa não dá, e o guia avisa.
- **O token fica na configuração do agente da pessoa**, em texto. Com ele, enquanto a página dela estiver aberta e por até uma hora depois, dá para ler as ligações do mapa e escrever no rascunho dela. Confirmar, não.
