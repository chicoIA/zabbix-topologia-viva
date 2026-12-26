# Catálogo da mesa: o contrato entre o agente e o navegador

> Feature `006-mesa-a2ui`. O navegador (`assets/js/mesa/`) e o agente (`agente/mesa.py`) são escritos por subagentes diferentes: este arquivo é o contrato entre os dois, e também entre a mesa e o mapa. Quem precisar mudar algo aqui muda o arquivo e avisa no relato.
>
> Os blocos marcados com `exemplo=` e `documento=` são lidos por máquina: `tools/testes/mesa.test.mjs` confere os exemplos, e os testes do agente podem carregar o documento do catálogo daqui (seção 4). Os de `pedido=` também: o teste do portão (`tests/PortaoMesaTest.php`) e o do agente (`agente/tests/test_mesa.py`) mandam cada um como está escrito aqui.

## 1. A conversa

O navegador nunca fala com o agente. Ele manda um POST ao PHP (`topologia.viva.mesa`, contrato em `_reversa_forward/003-mapa-vivo/interface-php-js.md`), o portão confere perfil e listas fechadas, escreve `usuario` e repassa a `POST /api/v1/a2ui`.

| O agente recebe | Quando |
|---|---|
| `{"abrir":"dossie","alvo":"lig:…","usuario":{…}}` | alguém escolheu uma ligação no mapa com a mesa aberta |
| `{"abrir":"fila"\|"conflito"\|"escada"\|"mapas","usuario":{…}}` | Super Admin abriu a mesa ou trocou de aba. A mesa não manda `alvo` nestas |
| `{"mensagem":<envelope de ação>,"usuario":{…}}` | um botão da superfície foi acionado, por clique ou atalho, ou o diálogo "Criar mapa" da página salvou (seção 6) |

O agente responde com **um array JSON de mensagens A2UI 1.0**. A mesa entrega o array ao renderizador oficial (`@a2ui/lit` 0.17.2), com validação estrita: se uma mensagem do array for recusada, a mesa mostra um aviso de erro no lugar da superfície.

### Regras da resposta

1. **Sempre a tela inteira.** A resposta é `deleteSurface` de `mesa` seguido de `createSurface` de `mesa`, com `components` e `dataModel` dentro do próprio `createSurface`. Não há fluxo nem estado no navegador: cada resposta redesenha tudo. Apagar uma superfície que não existe não é erro.
2. **Só `"version": "1.0"`** e só `createSurface`, `updateComponents`, `updateDataModel` e `deleteSurface`. Qualquer outra mensagem (`callRendererFunction`, por exemplo) faz o painel recusar a resposta inteira.
3. **`catalogId` da superfície é o do catálogo padrão**, `https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json`. Componente próprio leva `"@catalogId": "urn:topologia-viva:catalogo:v1"`.
4. **Ids são identificadores**: letras, dígitos e `_`, sem hífen, ponto nem dois-pontos (`cartao_a`, não `cartao-a`). Não se repetem, existe um `root`, e todo componente é alcançado a partir dele. Componente solto ou referência sem dono é recusa.
5. **Texto da rede e da IA só no `dataModel`**, referido por `{"@path": "/…"}` (RD-27 e requirements, seção 6). Literal só para rótulo fixo, escrito no código do agente ("Aceitar"). Nada é lido como Markdown nem como HTML: `<img onerror=…>` e `[x](javascript:…)` aparecem como texto.
6. **Nunca objeto vazio.** O PHP decodifica a resposta e a escreve de novo: `{}` chega ao navegador como `[]`, e um objeto com chaves `"0"`, `"1"`… chega como lista. Omita a chave (`"dataModel"` sem nada dentro, por exemplo). Lista vazia `[]` pode.
7. **Toda ação tem `context` com pelo menos uma chave**: o portão recusa contexto vazio.
8. **Propriedade que não está nas tabelas abaixo é recusa**, assim como componente fora delas e qualquer função (`{"@call": …}`).

Falha do agente segue o contrato de `http-agente.md` (`{"erro","detalhe"}` com 400, 404 ou 503); o PHP a troca por uma frase e a mesa a mostra. "Ligação já decidida em outra tela" e "fila vazia" **não** são falha: são uma superfície com um `Text` que explica, como no exemplo `fila_vazia`.

## 2. Componentes padrão aceitos

O pacote traz oito componentes do catálogo padrão do A2UI 1.0 e nenhuma função. `Image`, `Icon`, `Video`, `AudioPlayer`, `Tabs`, `Modal`, `CheckBox`, `ChoicePicker`, `Slider` e `DateTimeInput` ficaram de fora e são recusados.

Todo componente tem `id` e `component`. `*` marca propriedade obrigatória. `texto dinâmico` é um literal ou `{"@path": "/…"}`.

| Componente | Propriedades | Como a mesa desenha |
|---|---|---|
| `Text` | `text`\* (texto dinâmico); `variant`: `body` (padrão) ou `caption`; `weight` (número) | texto puro. `caption` é o rótulo pequeno e cinza das seções |
| `Row` | `children`\* (lista de ids, ou modelo); `justify`: `start` (padrão), `center`, `end`, `spaceAround`, `spaceBetween`, `spaceEvenly`, `stretch`; `align`: `start`, `center`, `end`, `stretch` (padrão); `weight` | lado a lado, quebrando a linha se não couber |
| `Column` | as de `Row` | um embaixo do outro |
| `List` | `children`\* (lista de ids, ou modelo); `direction`: `vertical` (padrão) ou `horizontal`; `align`; `weight` | lista sem marcador |
| `Card` | `child`\* (id); `weight` | caixa com borda |
| `Divider` | `axis`: `horizontal` (padrão) ou `vertical`; `weight` | linha fina |
| `Button` | `child`\* (id, em geral um `Text`); `action`\* (seção 6); `variant`: `default` (padrão), `primary` ou `borderless`; `weight` | `primary` é o botão cheio, na cor de destaque, um por tela; `borderless` parece link |
| `TextField` | `label`\*, `value`\* (textos dinâmicos); `placeholder`; `variant`: `shortText` (padrão), `longText`, `number`, `obscured`; `weight` | campo de texto. Com `value` em `{"@path": …}`, o que a pessoa digita vai para o `dataModel` e pode entrar no `context` de uma ação |

**Modelo de lista:** em `children`, `{"componentId": "item", "path": "/lista"}` repete o componente `item` para cada elemento de `/lista`. Dentro do modelo, `{"@path": "nome"}` (sem barra) lê o campo do elemento da vez. Vale também no `context` de uma ação. Os exemplos `escada` e `mapas` usam isso.

`@checks` existe no esquema de `Button` e `TextField`, mas depende de funções: não use.

## 3. Componentes próprios

Catálogo `urn:topologia-viva:catalogo:v1`. Cada propriedade é um **valor dinâmico**: sempre `{"@path": "/…"}` apontando para um objeto ou lista do `dataModel`. O componente lê só os campos das tabelas, corta texto longo e troca valor fora da lista pelo padrão, então dado torto não quebra a tela.

### `CartaoLigacao`

A ligação igual à do mapa e à do dossiê da página (013, RF-11): o ícone de cada ponta, a linha com a cor, o traço e o estado dela, o texto no meio (`✂ caiu`, `≠`, o nome do tipo) e, embaixo, o nome e a porta curta de cada lado. Quem a desenha é a página, por `window.TVMapa.desenhar` (seção 7). Depois, a mesma informação em uma frase.

Passar o mouse ou o foco pelo cartão acende a linha no mapa (seção 7). Depois de cada resposta, o foco vai para o primeiro cartão da superfície.

| Propriedade | Tipo | Obrigatória |
|---|---|---|
| `ligacao` | valor dinâmico: o objeto abaixo | sim |

O objeto é a `ligacao` de `topologia.schema.json` mais `nome_a` e `nome_b`. O que sobrar (`a`, `b`, `vlans`, `provas`) é ignorado.

| Campo | Tipo | Obrigatório | Observação |
|---|---|---|---|
| `id` | texto, `lig:` + 12 hexadecimais | não | sem ele o cartão não acende a linha |
| `nome_a`, `nome_b` | texto | sim | nome do host, segmento ou proxy de cada ponta; se faltar, aparece `?` |
| `porta_a`, `porta_b` | texto ou `null` | não | sem porta, aparece "porta não identificada" |
| `camada` | `fisica`, `virtual` ou `internet` | não | padrão `fisica` |
| `transporte` | lista de `tcp`, `udp`, `vpn`, `radio` | não | |
| `tecnologia` | a do esquema (`wireguard`, `l2vpn`, `dwdm`…) | não | 013: o traço, a cor e o nome são os do mapa (`assets/js/viva/tipos.js`) |
| `estado` | `vivo`, `queda`, `sombra`, `cego` ou `desconhecido` | não | padrão `desconhecido` |
| `epicentro` | booleano | não | |
| `confianca` | número de 0 a 100 | não | |
| `veredito` | `confirmada`, `provavel` ou `presumida` | não | |
| `conflito` | booleano | não | |

### `BalancaDeProvas`

Dois pratos com as provas de cada lado e o peso de cada prova. A trave pende para o prato mais pesado, e uma frase diz o mesmo ("Pende para X: 90 contra 65."). **O prato pesa a prova mais forte dele**, que é a base da conta da RD-15; os bônus ficam no número de confiança do cartão. No dossiê e na fila, cada prato é uma ponta (`prova.de`); no conflito, cada prato é uma versão.

| Propriedade | Tipo | Obrigatória |
|---|---|---|
| `prato_a` | valor dinâmico: o objeto abaixo | sim |
| `prato_b` | valor dinâmico: o objeto abaixo | sim |

| Campo | Tipo | Obrigatório | Observação |
|---|---|---|---|
| `titulo` | texto | sim | nome da ponta ou da versão |
| `provas` | lista de `{"fonte", "texto", "peso"}` | sim, pode ser `[]` | até 12 são desenhadas; o resto vira "e mais N" |
| `provas[].fonte` | texto | sim | a fonte da RD-14 (`lldp`, `descricao`, `ia`…) |
| `provas[].texto` | texto | sim | o `texto` da prova, ou o motivo da IA |
| `provas[].peso` | número de 0 a 100 | sim | a base da fonte na RD-14; o agente é quem sabe a tabela |

### `MiniVizinhanca`

Desenho de um salto ao redor de uma ligação, com os ícones e os traços do mapa, que a mesa pede à página pelo id (seção 7). O nó ou o par que ela não leu sai com o ponto e a linha neutros. As pontas da ligação em foco ficam no centro; quem é vizinho só de uma ponta fica em uma coluna do lado dela, com o nome para fora. O componente desenha o que receber: quem tira os hosts que o usuário não enxerga (`usuario.hosts`) é o agente.

| Propriedade | Tipo | Obrigatória |
|---|---|---|
| `nos` | valor dinâmico: lista de `{"id", "nome"}` | sim |
| `ligacoes` | valor dinâmico: lista de `{"a", "b", "foco", "proposta"}` | sim |

| Campo | Tipo | Obrigatório | Observação |
|---|---|---|---|
| `nos[].id` | texto | sim | o id do nó no esquema (`host:104`, `segmento:…`) |
| `nos[].nome` | texto | sim | até 15 caracteres no desenho; o nome inteiro fica na dica |
| `ligacoes[].a`, `ligacoes[].b` | texto | sim | ids de `nos`; ligação para nó que não veio é descartada |
| `ligacoes[].proposta` | booleano | não | a ligação proposta: vai ao centro, com a faixa por baixo, e a legenda diz isso |
| `ligacoes[].foco` | booleano | não | ligação que já existe e é o assunto da superfície: vai ao centro, com a mesma faixa que ela tem no mapa |

São desenhados até 12 nós, e as pontas da ligação em foco nunca são cortadas; o resto vira "Mais N fora do desenho". Sem `foco` nem `proposta`, os nós vão em roda.

## 4. Documento do catálogo próprio

É o que `catalogo.toJson()` devolve no navegador, sem as descrições e com `additionalProperties: false` em cada componente, para o `a2ui-core` recusar propriedade a mais como o renderizador recusa. Se `assets/js/mesa/catalogo.js` ganhar ou perder propriedade, este bloco muda junto.

```json documento=catalogo
{
 "protocolVersion": "1.0",
 "catalogId": "urn:topologia-viva:catalogo:v1",
 "components": {
  "CartaoLigacao": {
   "type": "object",
   "properties": {
    "component": {
     "const": "CartaoLigacao"
    },
    "ligacao": {
     "$ref": "common_types.json#/$defs/DynamicValue"
    }
   },
   "required": [
    "component",
    "ligacao"
   ],
   "additionalProperties": false
  },
  "BalancaDeProvas": {
   "type": "object",
   "properties": {
    "component": {
     "const": "BalancaDeProvas"
    },
    "prato_a": {
     "$ref": "common_types.json#/$defs/DynamicValue"
    },
    "prato_b": {
     "$ref": "common_types.json#/$defs/DynamicValue"
    }
   },
   "required": [
    "component",
    "prato_a",
    "prato_b"
   ],
   "additionalProperties": false
  },
  "MiniVizinhanca": {
   "type": "object",
   "properties": {
    "component": {
     "const": "MiniVizinhanca"
    },
    "nos": {
     "$ref": "common_types.json#/$defs/DynamicValue"
    },
    "ligacoes": {
     "$ref": "common_types.json#/$defs/DynamicValue"
    }
   },
   "required": [
    "component",
    "nos",
    "ligacoes"
   ],
   "additionalProperties": false
  }
 },
 "$defs": {
  "anyComponent": {
   "oneOf": [
    {
     "$ref": "#/components/CartaoLigacao"
    },
    {
     "$ref": "#/components/BalancaDeProvas"
    },
    {
     "$ref": "#/components/MiniVizinhanca"
    }
   ],
   "discriminator": {
    "propertyName": "component"
   }
  },
  "anyFunction": {
   "not": {}
  }
 }
}
```

Para validar uma resposta do agente com `a2ui-core==0.10.0`, como o navegador valida:

```python
import json, re
from a2ui.core import Catalog, MessageProcessor, MessageProcessorOptions, STRICT_VALIDATION
from a2ui.core.basic_catalog import BasicCatalog

contrato = open("_reversa_forward/006-mesa-a2ui/catalogo.md", encoding="utf-8").read()
blocos = {tipo + ":" + nome: json.loads(texto)
          for tipo, nome, texto in re.findall(r"```json (exemplo|documento)=(\w+)\n(.*?)\n```", contrato, re.S)}

PADRAO = ["Text", "Row", "Column", "List", "Card", "Divider", "Button", "TextField"]
completo = BasicCatalog("1.0")
basico = completo.copy_with(components=[completo.components[n] for n in PADRAO], functions=[])
proprio = Catalog.from_json(blocos["documento:catalogo"])

def validar(envelopes):
    """Levanta a2ui.core.A2uiError se a mesa recusaria a resposta."""
    MessageProcessor([basico, proprio], options=MessageProcessorOptions(
        validation_config=STRICT_VALIDATION)).process_messages(envelopes)
```

O `a2ui-core` não olha dentro do `dataModel`: o formato dos objetos da seção 3 e as regras 5, 6 e 7 da seção 1 são conferidos pelo teste do agente.

## 5. Um exemplo por superfície

Dados fictícios, da amostra. Todos passam no renderizador do navegador e no `a2ui-core` 0.10.0 (seção 8).

### `dossie` (RF-01)

```json exemplo=dossie
[
 {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}},
 {"version": "1.0", "createSurface": {
  "surfaceId": "mesa",
  "catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
  "components": [
   {"id": "root", "component": "Column", "children": ["titulo", "cartao", "rotulo_provas", "balanca", "rotulo_vizinhanca", "vizinhanca"]},
   {"id": "titulo", "component": "Text", "text": "Dossiê da ligação"},
   {"id": "cartao", "component": "CartaoLigacao", "@catalogId": "urn:topologia-viva:catalogo:v1", "ligacao": {"@path": "/ligacao"}},
   {"id": "rotulo_provas", "component": "Text", "variant": "caption", "text": "Provas de cada ponta"},
   {"id": "balanca", "component": "BalancaDeProvas", "@catalogId": "urn:topologia-viva:catalogo:v1", "prato_a": {"@path": "/prato_a"}, "prato_b": {"@path": "/prato_b"}},
   {"id": "rotulo_vizinhanca", "component": "Text", "variant": "caption", "text": "Vizinhança de um salto"},
   {"id": "vizinhanca", "component": "MiniVizinhanca", "@catalogId": "urn:topologia-viva:catalogo:v1", "nos": {"@path": "/vizinhanca/nos"}, "ligacoes": {"@path": "/vizinhanca/ligacoes"}}
  ],
  "dataModel": {
   "ligacao": {"id": "lig:8899601a18b3", "nome_a": "10.1-CRS-POP-ALFA", "porta_a": "sfp-sfpplus2", "nome_b": "10.2-RB-POP-BETA", "porta_b": "sfp-sfpplus1", "camada": "fisica", "transporte": [], "estado": "vivo", "confianca": 95, "veredito": "confirmada", "conflito": false},
   "prato_a": {"titulo": "10.1-CRS-POP-ALFA", "provas": [
    {"fonte": "lldp", "peso": 90, "texto": "sfp-sfpplus2 anuncia 10.2-RB-POP-BETA em sfp-sfpplus1"},
    {"fonte": "descricao", "peso": 65, "texto": "sfp-sfpplus2 (10.2-RB-POP-BETA)"}]},
   "prato_b": {"titulo": "10.2-RB-POP-BETA", "provas": [
    {"fonte": "lldp", "peso": 90, "texto": "sfp-sfpplus1 anuncia 10.1-CRS-POP-ALFA em sfp-sfpplus2"}]},
   "vizinhanca": {
    "nos": [
     {"id": "host:101", "nome": "10.1-CRS-POP-ALFA"},
     {"id": "host:102", "nome": "10.2-RB-POP-BETA"},
     {"id": "segmento:101:sfp-sfpplus1", "nome": "Segmento em sfp-sfpplus1"}],
    "ligacoes": [
     {"a": "host:101", "b": "host:102", "foco": true},
     {"a": "host:101", "b": "segmento:101:sfp-sfpplus1"}]}
  }
 }}
]
```

### `fila` (RF-02)

Uma proposta por vez. Os botões ficam logo abaixo do cartão, para caberem na tela sem rolar. O motivo da IA é um valor do `dataModel`.

```json exemplo=fila
[
 {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}},
 {"version": "1.0", "createSurface": {
  "surfaceId": "mesa",
  "catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
  "components": [
   {"id": "root", "component": "Column", "children": ["posicao", "cartao", "rotulo_motivo", "motivo", "acoes", "balanca", "vizinhanca", "ver_dossie"]},
   {"id": "posicao", "component": "Text", "variant": "caption", "text": {"@path": "/posicao"}},
   {"id": "cartao", "component": "CartaoLigacao", "@catalogId": "urn:topologia-viva:catalogo:v1", "ligacao": {"@path": "/ligacao"}},
   {"id": "rotulo_motivo", "component": "Text", "variant": "caption", "text": "Motivo do investigador"},
   {"id": "motivo", "component": "Text", "text": {"@path": "/motivo"}},
   {"id": "balanca", "component": "BalancaDeProvas", "@catalogId": "urn:topologia-viva:catalogo:v1", "prato_a": {"@path": "/prato_a"}, "prato_b": {"@path": "/prato_b"}},
   {"id": "vizinhanca", "component": "MiniVizinhanca", "@catalogId": "urn:topologia-viva:catalogo:v1", "nos": {"@path": "/vizinhanca/nos"}, "ligacoes": {"@path": "/vizinhanca/ligacoes"}},
   {"id": "acoes", "component": "Row", "children": ["aceitar", "rejeitar", "pular"]},
   {"id": "aceitar", "component": "Button", "variant": "primary", "child": "aceitar_texto", "action": {"event": {"name": "aceitar_ligacao", "context": {"id": "lig:ca6ca71d72ed"}}}},
   {"id": "aceitar_texto", "component": "Text", "text": "Aceitar"},
   {"id": "rejeitar", "component": "Button", "child": "rejeitar_texto", "action": {"event": {"name": "rejeitar_ligacao", "context": {"id": "lig:ca6ca71d72ed"}}}},
   {"id": "rejeitar_texto", "component": "Text", "text": "Rejeitar"},
   {"id": "pular", "component": "Button", "child": "pular_texto", "action": {"event": {"name": "pular_ligacao", "context": {"id": "lig:ca6ca71d72ed"}}}},
   {"id": "pular_texto", "component": "Text", "text": "Pular"},
   {"id": "ver_dossie", "component": "Button", "variant": "borderless", "child": "ver_dossie_texto", "action": {"event": {"name": "abrir_dossie", "context": {"id": "lig:ca6ca71d72ed"}}}},
   {"id": "ver_dossie_texto", "component": "Text", "text": "Ver o dossiê completo"}
  ],
  "dataModel": {
   "posicao": "Proposta 1 de 2",
   "ligacao": {"id": "lig:ca6ca71d72ed", "nome_a": "10.4-SWT-DELTA", "porta_a": "gigabit-ethernet-1/1/5", "nome_b": "10.13-SWT-IOTA", "porta_b": null, "camada": "fisica", "transporte": [], "estado": "vivo", "confianca": 45, "veredito": "presumida", "conflito": true},
   "motivo": "A descrição da porta cita IOTA, mas o mapa do Zabbix liga a mesma porta a TETA.",
   "prato_a": {"titulo": "10.4-SWT-DELTA", "provas": [
    {"fonte": "descricao", "peso": 65, "texto": "gigabit-ethernet-1/1/5 (SWT-IOTA)"},
    {"fonte": "ia", "peso": 45, "texto": "O nome citado na descrição só casa com 10.13-SWT-IOTA."}]},
   "prato_b": {"titulo": "10.13-SWT-IOTA", "provas": []},
   "vizinhanca": {
    "nos": [
     {"id": "host:104", "nome": "10.4-SWT-DELTA"},
     {"id": "host:113", "nome": "10.13-SWT-IOTA"},
     {"id": "host:103", "nome": "10.3-SWT-GAMA"},
     {"id": "host:111", "nome": "10.11-SWT-TETA"}],
    "ligacoes": [
     {"a": "host:104", "b": "host:113", "proposta": true},
     {"a": "host:103", "b": "host:104"},
     {"a": "host:104", "b": "host:111"}]}
  }
 }}
]
```

Quando a fila acaba, ou quando a ligação já tinha sido decidida em outra tela, a resposta explica em um `Text`. Se ainda houver proposta, o mesmo `Text` vai no começo da superfície seguinte.

```json exemplo=fila_vazia
[
 {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}},
 {"version": "1.0", "createSurface": {
  "surfaceId": "mesa",
  "catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
  "components": [
   {"id": "root", "component": "Column", "children": ["aviso"]},
   {"id": "aviso", "component": "Text", "text": {"@path": "/aviso"}}
  ],
  "dataModel": {"aviso": "A ligação já tinha sido decidida em outra tela. Não há mais propostas na fila."}
 }}
]
```

### `conflito` (RF-03)

As duas versões da mesma porta. Na largura do painel os cartões ficam um embaixo do outro, cada um com o seu botão, e a balança compara as provas lado a lado. Ficar com uma rejeita a outra.

```json exemplo=conflito
[
 {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}},
 {"version": "1.0", "createSurface": {
  "surfaceId": "mesa",
  "catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
  "components": [
   {"id": "root", "component": "Column", "children": ["explica", "cartao_a", "ficar_a", "cartao_b", "ficar_b", "rotulo_provas", "balanca"]},
   {"id": "explica", "component": "Text", "text": {"@path": "/explica"}},
   {"id": "cartao_a", "component": "CartaoLigacao", "@catalogId": "urn:topologia-viva:catalogo:v1", "ligacao": {"@path": "/versao_a"}},
   {"id": "ficar_a", "component": "Button", "child": "ficar_a_texto", "action": {"event": {"name": "resolver_conflito", "context": {"vencedora": "lig:0f26af6fa189", "perdedora": "lig:ca6ca71d72ed"}}}},
   {"id": "ficar_a_texto", "component": "Text", "text": {"@path": "/ficar_a"}},
   {"id": "cartao_b", "component": "CartaoLigacao", "@catalogId": "urn:topologia-viva:catalogo:v1", "ligacao": {"@path": "/versao_b"}},
   {"id": "ficar_b", "component": "Button", "child": "ficar_b_texto", "action": {"event": {"name": "resolver_conflito", "context": {"vencedora": "lig:ca6ca71d72ed", "perdedora": "lig:0f26af6fa189"}}}},
   {"id": "ficar_b_texto", "component": "Text", "text": {"@path": "/ficar_b"}},
   {"id": "rotulo_provas", "component": "Text", "variant": "caption", "text": "Provas de cada versão"},
   {"id": "balanca", "component": "BalancaDeProvas", "@catalogId": "urn:topologia-viva:catalogo:v1", "prato_a": {"@path": "/prato_a"}, "prato_b": {"@path": "/prato_b"}}
  ],
  "dataModel": {
   "explica": "A porta gigabit-ethernet-1/1/5 de 10.4-SWT-DELTA aponta para dois hosts. Ficar com uma versão rejeita a outra.",
   "versao_a": {"id": "lig:0f26af6fa189", "nome_a": "10.4-SWT-DELTA", "porta_a": "gigabit-ethernet-1/1/5", "nome_b": "10.11-SWT-TETA", "porta_b": null, "camada": "fisica", "transporte": [], "estado": "queda", "epicentro": true, "confianca": 55, "veredito": "provavel", "conflito": true},
   "versao_b": {"id": "lig:ca6ca71d72ed", "nome_a": "10.4-SWT-DELTA", "porta_a": "gigabit-ethernet-1/1/5", "nome_b": "10.13-SWT-IOTA", "porta_b": null, "camada": "fisica", "transporte": [], "estado": "vivo", "confianca": 45, "veredito": "presumida", "conflito": true},
   "ficar_a": "Ficar com 10.11-SWT-TETA",
   "ficar_b": "Ficar com 10.13-SWT-IOTA",
   "prato_a": {"titulo": "10.11-SWT-TETA", "provas": [
    {"fonte": "mapa", "peso": 75, "texto": "Ligados no mapa do Zabbix \"Anel leste\"."}]},
   "prato_b": {"titulo": "10.13-SWT-IOTA", "provas": [
    {"fonte": "descricao", "peso": 65, "texto": "gigabit-ethernet-1/1/5 (SWT-IOTA)"}]}
  }
 }}
]
```

### `escada` (RF-04)

```json exemplo=escada
[
 {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}},
 {"version": "1.0", "createSurface": {
  "surfaceId": "mesa",
  "catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
  "components": [
   {"id": "root", "component": "Column", "children": ["resumo", "degraus"]},
   {"id": "resumo", "component": "Text", "text": {"@path": "/resumo"}},
   {"id": "degraus", "component": "List", "children": {"componentId": "degrau", "path": "/degraus"}},
   {"id": "degrau", "component": "Card", "child": "degrau_corpo"},
   {"id": "degrau_corpo", "component": "Column", "children": ["degrau_host", "degrau_acao", "degrau_motivo"]},
   {"id": "degrau_host", "component": "Text", "text": {"@path": "nome"}},
   {"id": "degrau_acao", "component": "Text", "text": {"@path": "acao"}},
   {"id": "degrau_motivo", "component": "Text", "variant": "caption", "text": {"@path": "motivo"}}
  ],
  "dataModel": {
   "resumo": "2 hosts sem vizinhança medida. O próximo passo de cada um:",
   "degraus": [
    {"nome": "10.3-SWT-GAMA", "acao": "Ligar o LLDP no equipamento ou liberar a MIB LLDP na visão SNMP.", "motivo": "Huawei · o item LLDP veio vazio nas duas últimas coletas"},
    {"nome": "10.12-RB-KAPA", "acao": "Vincular o template TV Vizinhança por SSH e preencher as macros.", "motivo": "MikroTik · SNMP indisponível"}]
  }
 }}
]
```

### `mapas` (RF-05 e RD-30)

Em cima, os recortes que o investigador sugeriu. O nome pode ser editado antes de aceitar: o campo escreve em `nome` do item, e a ação lê o mesmo `nome`.

Embaixo, os mapas que o agente guarda: os criados na página (`salvar_mapa`, seção 6) e os recortes já aceitos, cada um com o botão **Apagar**. Os criados vêm antes, por nome. Mapa do Zabbix e mapa de tag não aparecem aqui: quem os muda é o Zabbix. O criado por tag (014) diz quais em `hosts`, `Criado na página · Tags: pop: Centro · Hosts (2): …`, e o que está sem host nenhum também vem, com `Nenhum host agora`: fora do seletor, é só aqui que ele se apaga.

```json exemplo=mapas
[
 {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}},
 {"version": "1.0", "createSurface": {
  "surfaceId": "mesa",
  "catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
  "components": [
   {"id": "root", "component": "Column", "children": ["resumo", "sugestoes", "resumo_guardados", "guardados"]},
   {"id": "resumo", "component": "Text", "text": {"@path": "/resumo"}},
   {"id": "sugestoes", "component": "List", "children": {"componentId": "sugestao", "path": "/mapas"}},
   {"id": "sugestao", "component": "Card", "child": "sugestao_corpo"},
   {"id": "sugestao_corpo", "component": "Column", "children": ["sugestao_nome", "sugestao_hosts", "sugestao_aceitar"]},
   {"id": "sugestao_nome", "component": "TextField", "label": "Nome do mapa", "value": {"@path": "nome"}},
   {"id": "sugestao_hosts", "component": "Text", "variant": "caption", "text": {"@path": "hosts"}},
   {"id": "sugestao_aceitar", "component": "Button", "child": "sugestao_aceitar_texto", "action": {"event": {"name": "aceitar_mapa", "context": {"id": {"@path": "id"}, "nome": {"@path": "nome"}}}}},
   {"id": "sugestao_aceitar_texto", "component": "Text", "text": "Aceitar este mapa"},
   {"id": "resumo_guardados", "component": "Text", "text": {"@path": "/resumo_guardados"}},
   {"id": "guardados", "component": "List", "children": {"componentId": "guardado", "path": "/guardados"}},
   {"id": "guardado", "component": "Card", "child": "guardado_corpo"},
   {"id": "guardado_corpo", "component": "Column", "children": ["guardado_nome", "guardado_hosts", "guardado_apagar"]},
   {"id": "guardado_nome", "component": "Text", "text": {"@path": "nome"}},
   {"id": "guardado_hosts", "component": "Text", "variant": "caption", "text": {"@path": "hosts"}},
   {"id": "guardado_apagar", "component": "Button", "child": "guardado_apagar_texto", "action": {"event": {"name": "apagar_mapa", "context": {"id": {"@path": "id"}}}}},
   {"id": "guardado_apagar_texto", "component": "Text", "text": "Apagar"}
  ],
  "dataModel": {
   "resumo": "Recortes sugeridos pelo investigador: 1. Ajuste o nome, se quiser, e aceite.",
   "mapas": [
    {"id": "ia:ba9876543210", "nome": "Enlace de rádio ETA", "hosts": "Hosts (2): 10.7-AP-ETA, 10.8-CLI-ETA"}],
   "resumo_guardados": "Mapas criados na página ou aceitos: 2. Apagar tira o mapa do seletor; os hosts continuam no mapa total.",
   "guardados": [
    {"id": "manual:3f9a1c0b7e2d", "nome": "Anel norte", "hosts": "Criado na página · Hosts (2): 10.1-CRS-POP-ALFA, 10.14-RB-LAMBDA"},
    {"id": "ia:0123456789ab", "nome": "Anel do POP ALFA", "hosts": "Sugerido pela IA e aceito · Hosts (3): 10.1-CRS-POP-ALFA, 10.2-RB-POP-BETA, 10.14-RB-LAMBDA"}]
  }
 }}
]
```

Depois de `aceitar_mapa`, `salvar_mapa` ou `apagar_mapa`, a mesma superfície volta com um `Text` de id `aviso` no começo, lido de `/aviso`, que diz o que foi feito: são os exemplos `mapas_salvo` e `mapas_apagado` da seção 6. Sem nada guardado, `guardados` vem `[]`, e `resumo_guardados` diz isso.

## 6. Ações

Um `Button` com `"action": {"event": {"name": "…", "context": {…}}}` faz o painel enviar ao PHP, no campo `corpo` do formulário, `{"mensagem": <envelope>}`. O envelope é a mensagem `action` do A2UI 1.0 (`renderer_to_agent.json`), só com os cinco campos obrigatórios:

```json
{"version": "1.0",
 "action": {"name": "aceitar_ligacao",
            "surfaceId": "mesa",
            "sourceComponentId": "aceitar",
            "timestamp": "2026-12-23T06:30:21.034Z",
            "context": {"id": "lig:ca6ca71d72ed"}}}
```

`context` chega com os `{"@path": …}` já trocados pelo valor do `dataModel` na hora do clique. O PHP acrescenta `usuario` ao lado de `mensagem`.

| `action.name` | `context` | Quem | O que a resposta traz |
|---|---|---|---|
| `aceitar_ligacao`, `rejeitar_ligacao`, `pular_ligacao` | `{"id": "lig:…"}` | Super Admin | a próxima proposta da fila, ou a fila vazia |
| `resolver_conflito` | `{"vencedora": "lig:…", "perdedora": "lig:…"}` | Super Admin | o próximo conflito, ou um aviso de que não há mais |
| `aceitar_mapa` | `{"id": "…", "nome": "…"}` | Super Admin | a superfície `mapas` atualizada. `nome` é o que a pessoa deixou no campo: pode vir alterado ou vazio |
| `salvar_mapa` | `{"nome": "…", "hosts": ["101", …]}` para criar, com `"tags": [{"tag": "…", "valor": "…"}]` se for por tag; com `"id": "manual:…"`, para trocar nome, hosts e tags de um mapa criado antes | Super Admin | a superfície `mapas`, com `aviso` e, se gravou, `salvo` (abaixo) |
| `apagar_mapa` | `{"id": "manual:…"}` ou `{"id": "ia:…"}` | Super Admin | a superfície `mapas`, com `aviso` (abaixo) |
| `abrir_dossie` | `{"id": "lig:…"}` | qualquer um que veja as duas pontas | a superfície `dossie` |

Enquanto a resposta não chega, o painel não envia outra ação. Depois de `aceitar_ligacao`, `rejeitar_ligacao`, `resolver_conflito`, `aceitar_mapa`, `salvar_mapa` e `apagar_mapa` respondidas com sucesso, ele avisa o mapa (seção 7).

**Atalhos:** com o foco dentro da mesa, `A`, `R` e `P` acionam o primeiro `Button` da superfície cuja ação se chama `aceitar_ligacao`, `rejeitar_ligacao` e `pular_ligacao`. Não valem dentro de campo de texto, com `Ctrl`, `Alt` ou `Cmd`, nem com a tecla presa. O painel mostra a letra ao lado do botão e a lista no rodapé. Para o atalho existir, basta a superfície ter o botão com esse nome de ação; ponha no máximo um de cada.

### `salvar_mapa`: criar um mapa escolhendo os hosts (RD-30)

É a terceira fonte de mapa da RD-30: uma pessoa cria o mapa na página e escolhe os hosts, um a um ou por tag. Quem manda esta ação não é um botão da mesa, é o diálogo **Criar mapa** da página. O que segue é tudo de que o diálogo precisa.

**Quem pode.** Só Super Admin: a view manda `criar_mapa` verdadeiro no `tv-config` só para ele, e é com essa chave que o diálogo aparece (`_reversa_forward/003-mapa-vivo/interface-php-js.md`, seção Página). Para os demais o portão responde HTTP 403 com `{"erro":"proibido",…}`.

**O pedido.** `POST` no endereço `urls.mesa` do `tv-config` (`zabbix.php?action=topologia.viva.mesa`), formulário comum (`URLSearchParams`, `credentials: 'same-origin'`), com dois campos: `nt_csrf`, que é o `csrf.mesa` do `tv-config`, e `corpo`, o JSON abaixo em texto, com até 16 KB. É o mesmo envelope de toda ação: `envelopeDeAcao()` e `corpo()`, de `assets/js/mesa/logica.js`, já o montam, e `lerResposta()` separa o array do `{"erro","detalhe"}`. Importar as três não leva o renderizador para o pacote do mapa: o `carga.js` já importa desse arquivo. O PHP espera o agente por até 20 s: dê ao pedido um prazo maior, como os 25 s do painel.

```json pedido=salvar_mapa
{"mensagem": {"version": "1.0",
              "action": {"name": "salvar_mapa",
                         "surfaceId": "mesa",
                         "sourceComponentId": "criar_mapa",
                         "timestamp": "2026-12-24T18:30:00.000Z",
                         "context": {"nome": "Anel norte", "hosts": ["101", "114"]}}}}
```

| Campo do `context` | Formato | Regra |
|---|---|---|
| `nome` | texto | o que a pessoa digitou. O portão e o agente fazem a mesma limpeza do `aceitar_mapa`: caractere de controle vira espaço, espaços seguidos viram um, somem os das pontas, e o que passar de **40 caracteres** é cortado. Nome que fica vazio é recusa (`pedido_invalido`). Ponha `maxlength="40"` no campo e não envie nome em branco |
| `hosts` | lista de 1 a 500 textos, sem repetição; com `tags`, pode ser `[]` | os hostids escolhidos a dedo, **só os dígitos**: do nó `host:101`, o texto `"101"`. Número (`101`), id de nó (`"host:101"`), lista vazia sem `tags`, campo ausente, mais de 500 ou hostid repetido é recusa (`pedido_invalido`). Hostid que não está na leitura do agente é ignorado, e o aviso diz quantos ficaram de fora. O host que só está no mapa pela tag não vai aqui |
| `tags` | lista de até 20 `{"tag": "pop", "valor": "Centro"}`, sem par repetido; opcional | 014: entram os hosts que têm **uma** das tags, e o agente os procura de novo a cada leitura. As opções são as de `recurso=tags`. `tag` tem de 1 a 255 caracteres e `valor`, de 0 a 255, os dois obrigatórios e iguais ao cadastro do host: ninguém os limpa nem corta. `"valor": ""` quer dizer **qualquer valor**, também o vazio. Fora disso é recusa. `[]` é o mesmo que não mandar |
| `id` | `manual:` + 12 hexadecimais; opcional | **sem `id`, cria** um mapa novo, e o agente gera o id. **Com o `id`** de um mapa de `origem` `manual` (como veio em `recurso=mapas`), troca o nome, a lista de hosts **e** as tags dele pelos enviados, e o id continua o mesmo: para só renomear, mande os mesmos hosts e as mesmas tags. No mapa por tag, os hosts a mandar de volta são os de `fixos`, e não os de `hosts`; sem `tags`, ele deixa de ser por tag. Outro formato, ou id de mapa que não é `manual`, é recusa |

**A resposta.** HTTP 200 com o array de envelopes da superfície `mapas`, como em toda ação. O diálogo lê dois campos de `resposta[1].createSurface.dataModel`:

- `salvo`: o id do mapa gravado. **Só vem quando o mapa foi gravado**: é por ele que o diálogo sabe que deu certo.
- `aviso`: a frase que diz o que foi feito, para mostrar à pessoa.

```json exemplo=mapas_salvo
[
 {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}},
 {"version": "1.0", "createSurface": {
  "surfaceId": "mesa",
  "catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
  "components": [
   {"id": "root", "component": "Column", "children": ["aviso", "resumo", "sugestoes", "resumo_guardados", "guardados"]},
   {"id": "aviso", "component": "Text", "text": {"@path": "/aviso"}},
   {"id": "resumo", "component": "Text", "text": {"@path": "/resumo"}},
   {"id": "sugestoes", "component": "List", "children": {"componentId": "sugestao", "path": "/mapas"}},
   {"id": "sugestao", "component": "Card", "child": "sugestao_corpo"},
   {"id": "sugestao_corpo", "component": "Column", "children": ["sugestao_nome", "sugestao_hosts", "sugestao_aceitar"]},
   {"id": "sugestao_nome", "component": "TextField", "label": "Nome do mapa", "value": {"@path": "nome"}},
   {"id": "sugestao_hosts", "component": "Text", "variant": "caption", "text": {"@path": "hosts"}},
   {"id": "sugestao_aceitar", "component": "Button", "child": "sugestao_aceitar_texto", "action": {"event": {"name": "aceitar_mapa", "context": {"id": {"@path": "id"}, "nome": {"@path": "nome"}}}}},
   {"id": "sugestao_aceitar_texto", "component": "Text", "text": "Aceitar este mapa"},
   {"id": "resumo_guardados", "component": "Text", "text": {"@path": "/resumo_guardados"}},
   {"id": "guardados", "component": "List", "children": {"componentId": "guardado", "path": "/guardados"}},
   {"id": "guardado", "component": "Card", "child": "guardado_corpo"},
   {"id": "guardado_corpo", "component": "Column", "children": ["guardado_nome", "guardado_hosts", "guardado_apagar"]},
   {"id": "guardado_nome", "component": "Text", "text": {"@path": "nome"}},
   {"id": "guardado_hosts", "component": "Text", "variant": "caption", "text": {"@path": "hosts"}},
   {"id": "guardado_apagar", "component": "Button", "child": "guardado_apagar_texto", "action": {"event": {"name": "apagar_mapa", "context": {"id": {"@path": "id"}}}}},
   {"id": "guardado_apagar_texto", "component": "Text", "text": "Apagar"}
  ],
  "dataModel": {
   "aviso": "Mapa criado.",
   "resumo": "Nenhum recorte sugerido pelo investigador.",
   "mapas": [],
   "resumo_guardados": "Mapas criados na página ou aceitos: 1. Apagar tira o mapa do seletor; os hosts continuam no mapa total.",
   "guardados": [
    {"id": "manual:3f9a1c0b7e2d", "nome": "Anel norte", "hosts": "Criado na página · Hosts (2): 10.1-CRS-POP-ALFA, 10.14-RB-LAMBDA"}],
   "salvo": "manual:3f9a1c0b7e2d"
  }
 }}
]
```

O que o diálogo faz com a resposta:

| O que veio | O que quer dizer | O que fazer |
|---|---|---|
| array, com `dataModel.salvo` | gravou. `aviso` é `Mapa criado.` ou `Mapa atualizado.`, e ganha `Hosts que não estão na leitura do Zabbix e ficaram de fora: N.` se algum hostid foi ignorado | fechar o diálogo e buscar `recurso=mapas` de novo (seção 7): o mapa já está lá, com `"origem": "manual"` e o id de `salvo`, e abre por `recurso=topologia&mapa=<id>` |
| array, **sem** `dataModel.salvo` | não gravou, e `aviso` diz por quê: `Nenhum dos hosts escolhidos está na leitura do Zabbix: o mapa não foi salvo.`; com `tags`, `Nenhum host tem as tags escolhidas na leitura do Zabbix: o mapa não foi salvo.`; ou, com `id`, `Este mapa não existe mais: pode ter sido apagado em outra tela. Nada foi salvo.` | manter o diálogo aberto e mostrar o `aviso` |
| objeto com `erro` | falha: `proibido` (HTTP 403), `pedido_invalido` (contexto fora da tabela acima, token CSRF vencido, ou agente de outra versão, que não conhece a ação: o `detalhe` diz qual dos três), `nao_configurado`, `agente_fora` ou `sem_dados` | mostrar o `detalhe`, que já vem como frase |

O mapa passa a existir na hora: o agente refaz o resultado antes de responder. Ele entra em `recurso=mapas` depois dos mapas do Zabbix e dos de tag, por nome, só com os hosts que ainda existem no Zabbix; se todos saírem, ele some da lista e continua guardado. No mapa por tag, quem ganha a tag no Zabbix entra na leitura seguinte do cadastro (15 minutos, no padrão), e quem a perde sai. Dois mapas podem ter o mesmo nome: o que os distingue é o id. Quem não é Super Admin só recebe o mapa criado se enxergar **todos** os hosts com que ele foi salvo, mesmo os que depois saíram do Zabbix: se um deles for apagado, o mapa fica só para o Super Admin, até ser salvo de novo (com o `id`) sem esse host.

### `apagar_mapa`: tirar um mapa criado ou aceito (RD-30)

Vale para o mapa criado na página (`manual:…`) e para o recorte da IA aceito na mesa (`ia:…`). Mapa do Zabbix e mapa de tag não se apagam aqui: o primeiro some quando sai do Zabbix, e o segundo, quando a tag `tv:mapa` sai dos hosts. Quem manda é o botão **Apagar** da superfície `mapas`; a página pode mandar o mesmo pedido de outro lugar.

```json pedido=apagar_mapa
{"mensagem": {"version": "1.0",
              "action": {"name": "apagar_mapa",
                         "surfaceId": "mesa",
                         "sourceComponentId": "guardado_apagar",
                         "timestamp": "2026-12-24T18:31:00.000Z",
                         "context": {"id": "manual:3f9a1c0b7e2d"}}}}
```

`id` é `manual:` ou `ia:` seguido de 12 hexadecimais; outro formato é recusa (`pedido_invalido`). Não há confirmação nem desfazer: os hosts continuam no mapa total, e o que se perde é o nome e a lista. O recorte da IA apagado volta a ser sugestão, se o investigador ainda o sugerir.

```json exemplo=mapas_apagado
[
 {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}},
 {"version": "1.0", "createSurface": {
  "surfaceId": "mesa",
  "catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
  "components": [
   {"id": "root", "component": "Column", "children": ["aviso", "resumo", "sugestoes", "resumo_guardados", "guardados"]},
   {"id": "aviso", "component": "Text", "text": {"@path": "/aviso"}},
   {"id": "resumo", "component": "Text", "text": {"@path": "/resumo"}},
   {"id": "sugestoes", "component": "List", "children": {"componentId": "sugestao", "path": "/mapas"}},
   {"id": "sugestao", "component": "Card", "child": "sugestao_corpo"},
   {"id": "sugestao_corpo", "component": "Column", "children": ["sugestao_nome", "sugestao_hosts", "sugestao_aceitar"]},
   {"id": "sugestao_nome", "component": "TextField", "label": "Nome do mapa", "value": {"@path": "nome"}},
   {"id": "sugestao_hosts", "component": "Text", "variant": "caption", "text": {"@path": "hosts"}},
   {"id": "sugestao_aceitar", "component": "Button", "child": "sugestao_aceitar_texto", "action": {"event": {"name": "aceitar_mapa", "context": {"id": {"@path": "id"}, "nome": {"@path": "nome"}}}}},
   {"id": "sugestao_aceitar_texto", "component": "Text", "text": "Aceitar este mapa"},
   {"id": "resumo_guardados", "component": "Text", "text": {"@path": "/resumo_guardados"}},
   {"id": "guardados", "component": "List", "children": {"componentId": "guardado", "path": "/guardados"}},
   {"id": "guardado", "component": "Card", "child": "guardado_corpo"},
   {"id": "guardado_corpo", "component": "Column", "children": ["guardado_nome", "guardado_hosts", "guardado_apagar"]},
   {"id": "guardado_nome", "component": "Text", "text": {"@path": "nome"}},
   {"id": "guardado_hosts", "component": "Text", "variant": "caption", "text": {"@path": "hosts"}},
   {"id": "guardado_apagar", "component": "Button", "child": "guardado_apagar_texto", "action": {"event": {"name": "apagar_mapa", "context": {"id": {"@path": "id"}}}}},
   {"id": "guardado_apagar_texto", "component": "Text", "text": "Apagar"}
  ],
  "dataModel": {
   "aviso": "Mapa apagado: Anel norte. Os hosts dele continuam no mapa total.",
   "resumo": "Nenhum recorte sugerido pelo investigador.",
   "mapas": [],
   "resumo_guardados": "Nenhum mapa criado na página nem recorte aceito.",
   "guardados": []
  }
 }}
]
```

Resposta em array quer dizer que o mapa não existe mais: se outra tela já o tinha apagado, o `aviso` é `Este mapa já tinha sido apagado.` As falhas são as do `salvar_mapa`.

## 7. Eventos entre a mesa e o mapa

Tudo acontece em `document`, com `CustomEvent`. A mesa já faz a parte dela; a do mapa é a ação T010, em `assets/js/viva/principal.js`.

| Evento | Quem dispara | `detail` | Quem ouve e o que faz |
|---|---|---|---|
| `tv:ligacao-escolhida` | o mapa, ao clicar em uma linha | `{"id": "lig:…"}` | a mesa, **só se estiver aberta**: pede o `dossie` e chama `preventDefault()` |
| `tv:realcar` | a mesa, com o mouse ou o foco em um `CartaoLigacao` | `{"id": "lig:…"}`, ou `{"id": null}` para apagar | o mapa: acende a linha, sem ir ao agente (RF-07) |
| `tv:mesa-decidiu` | a mesa, depois de uma decisão respondida com sucesso; `salvar_mapa` e `apagar_mapa` contam | `{"id": "…", "acao": "<action.name>"}`; `id` é `null` no `salvar_mapa` que cria | o mapa: busca os dados de novo, e com eles a lista de mapas |

O que a T010 precisa escrever no mapa:

```js
import { ligarMesa } from '../mesa/carga.js';

ligarMesa(cfg, barra);   // botão "Mesa" na barra; sem urls.mesa no tv-config, não faz nada

// Clique em uma linha. Criado com `cancelable`, o evento conta se a mesa ficou com a ligação:
const livre = document.dispatchEvent(new window.CustomEvent('tv:ligacao-escolhida', { detail: { id }, cancelable: true }));
// livre === false: a mesa abriu o dossiê dela; o dossiê simples da 003 não é preciso (RF-01).

document.addEventListener('tv:realcar', (ev) => { /* ev.detail.id: acender; null: apagar */ });
document.addEventListener('tv:mesa-decidiu', atualizar);
```

- **O que o mapa dá à mesa (013):** `window.TVMapa`, criado pelo `principal.js` do mapa antes de `ligarMesa`. A mesa só conhece ids, e tudo vem do que a página já leu, já filtrado pelo PHP:
  - `desenhar(ligacao, [{nome, porta}, {nome, porta}])` devolve o elemento da ligação; os ícones são os das pontas da ligação com aquele `id`;
  - `icone(id)` devolve o endereço da imagem do nó, com o estado dele, ou vazio;
  - `traco(a, b)` devolve `{cor, corNaFaixa, traco, ponta, largura, dupla}` da ligação entre os dois, a que caiu primeiro, ou `null`. `corNaFaixa` é a que se vê em cima da faixa azul; `dupla`, os dois riscos da DWDM, `{risco, vao}`, ou `null`;
  - `rede()` promete a rede inteira lida. Em mapa recortado ela é lida de novo se o mapa já tem uma leitura mais nova. A mesa a pede ao abrir e a cada resposta do agente, e redesenha quando ela chega.
- `ligarMesa` é a única parte da mesa que entra no `nt-viva.js`. No primeiro clique ela injeta `nt-mesa.js`, tirando o endereço do `<script>` do próprio `nt-viva.js`; a view não muda.
- Com a mesa fechada, ou antes de ela ser baixada, ninguém cancela `tv:ligacao-escolhida`, e o mapa segue com o dossiê simples.
- Ao abrir e ao fechar, a mesa liga ou desliga a classe `tv-com-mesa` em `#tv-raiz` e dispara `resize` na janela. Em tela de 1100 px ou mais o mapa encolhe 460 px (`topologia-viva.css`), e o `resize` faz o mapa medir a área de novo. Em tela menor a mesa cobre a direita do mapa, como o dossiê.
- Ao fechar, e quando o cartão some da tela, a mesa dispara `tv:realcar` com `id: null`.
- O painel é `<aside id="tv-mesa">`, dentro de `.tv-corpo`. `Esc` com o foco na mesa a fecha e devolve o foco ao botão.
- O diálogo **Criar mapa** fala com o PHP por conta própria, sem passar pelo painel: depois de um `salvar_mapa` com `salvo`, é ele que dispara `tv:mesa-decidiu`, com `{"id": <salvo>, "acao": "salvar_mapa"}`, ou chama o mesmo `atualizar`. A mesa aberta na aba **Mapas** só mostra o mapa novo quando a aba é pedida de novo.

## 8. Como foi conferido

| O quê | Onde | Resultado |
|---|---|---|
| Lógica pura, exemplos deste arquivo, peso do pacote | `node --test tools/testes/mesa.test.mjs` | no relato da ação |
| Os seis exemplos no renderizador real | Chrome sem tela, página de teste fora do repositório, `fetch` trocado por um agente simulado | desenham sem erro, nos dois temas |
| Teclado, foco, eventos, falhas, usuário comum | a mesma página, com teclas e mouse de verdade pelo protocolo de depuração | todas as conferências certas |
| Marcação maliciosa em 12 campos do `dataModel` | a mesma página | aparece como texto; nenhum `img`, `a` ou `script` criado |
| Os seis exemplos e sete recusas | `a2ui-core==0.10.0`, com o código da seção 4 | aceita e recusa o mesmo que o navegador |

A página de teste e o agente simulado não estão no repositório. No Zabbix de verdade, quem confere é a bancada (`BANCADA.md`).

Em 2026-12-24 (feature 010, RD-30) a superfície `mapas` ganhou a lista dos guardados, e as ações, `salvar_mapa` e `apagar_mapa`. Conferido sem navegador: os exemplos `mapas`, `mapas_salvo` e `mapas_apagado` passam no `a2ui-core` e têm a forma do que o agente devolve (`agente/tests/test_mesa.py`), os dois pedidos escritos na seção 6 passam pelo portão e pelo agente como estão (`tests/PortaoMesaTest.php`, `test_mesa.py`), e o pacote da mesa desenha a lista e manda o `apagar_mapa` pelo botão (`tools/testes/mesa-tela.test.mjs`). Falta a tela de verdade, no navegador, e o diálogo **Criar mapa**, que é da página.
