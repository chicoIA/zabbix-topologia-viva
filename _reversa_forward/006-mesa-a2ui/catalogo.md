# Catálogo da mesa: o contrato entre o agente e o navegador

> Feature `006-mesa-a2ui`. O navegador (`assets/js/mesa/`) e o agente (`agente/mesa.py`) são escritos por subagentes diferentes: este arquivo é o contrato entre os dois, e também entre a mesa e o mapa. Quem precisar mudar algo aqui muda o arquivo e avisa no relato.
>
> Os blocos marcados com `exemplo=` e `documento=` são lidos por máquina: `tools/testes/mesa.test.mjs` confere os exemplos, e os testes do agente podem carregar o documento do catálogo daqui (seção 4).

## 1. A conversa

O navegador nunca fala com o agente. Ele manda um POST ao PHP (`topologia.viva.mesa`, contrato em `_reversa_forward/003-mapa-vivo/interface-php-js.md`), o portão confere perfil e listas fechadas, escreve `usuario` e repassa a `POST /api/v1/a2ui`.

| O agente recebe | Quando |
|---|---|
| `{"abrir":"dossie","alvo":"lig:…","usuario":{…}}` | alguém escolheu uma ligação no mapa com a mesa aberta |
| `{"abrir":"fila"\|"conflito"\|"escada"\|"mapas","usuario":{…}}` | Super Admin abriu a mesa ou trocou de aba. A mesa não manda `alvo` nestas |
| `{"mensagem":<envelope de ação>,"usuario":{…}}` | um botão da superfície foi acionado, por clique ou atalho (seção 6) |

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
| `Button` | `child`\* (id, em geral um `Text`); `action`\* (seção 6); `variant`: `default` (padrão), `primary` ou `borderless`; `weight` | `primary` tem borda grossa e negrito; `borderless` parece link |
| `TextField` | `label`\*, `value`\* (textos dinâmicos); `placeholder`; `variant`: `shortText` (padrão), `longText`, `number`, `obscured`; `weight` | campo de texto. Com `value` em `{"@path": …}`, o que a pessoa digita vai para o `dataModel` e pode entrar no `context` de uma ação |

**Modelo de lista:** em `children`, `{"componentId": "item", "path": "/lista"}` repete o componente `item` para cada elemento de `/lista`. Dentro do modelo, `{"@path": "nome"}` (sem barra) lê o campo do elemento da vez. Vale também no `context` de uma ação. Os exemplos `escada` e `mapas` usam isso.

`@checks` existe no esquema de `Button` e `TextField`, mas depende de funções: não use.

## 3. Componentes próprios

Catálogo `urn:topologia-viva:catalogo:v1`. Cada propriedade é um **valor dinâmico**: sempre `{"@path": "/…"}` apontando para um objeto ou lista do `dataModel`. O componente lê só os campos das tabelas, corta texto longo e troca valor fora da lista pelo padrão, então dado torto não quebra a tela.

### `CartaoLigacao`

As duas pontas como placas, a porta em destaque e a linha entre elas no traço do mapa: cheia (física), tracejada (virtual) ou pontilhada (internet); a 45% se `presumida`; vermelha em `queda`, com o corte se for epicentro; losango `≠` no conflito; ondas se o transporte tem `radio`; selo `TCP`, `UDP`, `VPN`. Embaixo, a mesma informação em uma frase.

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

Desenho de um salto ao redor de uma ligação. As pontas da ligação em foco ficam no centro; quem é vizinho só de uma ponta fica do lado dela. O componente desenha o que receber: quem tira os hosts que o usuário não enxerga (`usuario.hosts`) é o agente.

| Propriedade | Tipo | Obrigatória |
|---|---|---|
| `nos` | valor dinâmico: lista de `{"id", "nome"}` | sim |
| `ligacoes` | valor dinâmico: lista de `{"a", "b", "foco", "proposta"}` | sim |

| Campo | Tipo | Obrigatório | Observação |
|---|---|---|---|
| `nos[].id` | texto | sim | o id do nó no esquema (`host:104`, `segmento:…`) |
| `nos[].nome` | texto | sim | até 15 caracteres no desenho; o nome inteiro fica na dica |
| `ligacoes[].a`, `ligacoes[].b` | texto | sim | ids de `nos`; ligação para nó que não veio é descartada |
| `ligacoes[].proposta` | booleano | não | a ligação proposta: vai ao centro, **tracejada** |
| `ligacoes[].foco` | booleano | não | ligação que já existe e é o assunto da superfície: vai ao centro, cheia e grossa |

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
    {"nome": "10.3-SWT-GAMA", "acao": "Ligar o LLDP no equipamento ou liberar a MIB LLDP na visão SNMP.", "motivo": "huawei · o item LLDP veio vazio nas duas últimas coletas"},
    {"nome": "10.12-RB-KAPA", "acao": "Vincular o template TV Vizinhança por SSH e preencher as macros.", "motivo": "mikrotik · SNMP indisponível"}]
  }
 }}
]
```

### `mapas` (RF-05)

O nome pode ser editado antes de aceitar: o campo escreve em `nome` do item, e a ação lê o mesmo `nome`.

```json exemplo=mapas
[
 {"version": "1.0", "deleteSurface": {"surfaceId": "mesa"}},
 {"version": "1.0", "createSurface": {
  "surfaceId": "mesa",
  "catalogId": "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
  "components": [
   {"id": "root", "component": "Column", "children": ["resumo", "sugestoes"]},
   {"id": "resumo", "component": "Text", "text": {"@path": "/resumo"}},
   {"id": "sugestoes", "component": "List", "children": {"componentId": "sugestao", "path": "/mapas"}},
   {"id": "sugestao", "component": "Card", "child": "sugestao_corpo"},
   {"id": "sugestao_corpo", "component": "Column", "children": ["sugestao_nome", "sugestao_hosts", "sugestao_aceitar"]},
   {"id": "sugestao_nome", "component": "TextField", "label": "Nome do mapa", "value": {"@path": "nome"}},
   {"id": "sugestao_hosts", "component": "Text", "variant": "caption", "text": {"@path": "hosts"}},
   {"id": "sugestao_aceitar", "component": "Button", "child": "sugestao_aceitar_texto", "action": {"event": {"name": "aceitar_mapa", "context": {"id": {"@path": "id"}, "nome": {"@path": "nome"}}}}},
   {"id": "sugestao_aceitar_texto", "component": "Text", "text": "Aceitar este mapa"}
  ],
  "dataModel": {
   "resumo": "2 recortes sugeridos pelo investigador. Ajuste o nome, se quiser, e aceite.",
   "mapas": [
    {"id": "ia:1", "nome": "Anel do POP ALFA", "hosts": "3 hosts: 10.1-CRS-POP-ALFA, 10.2-RB-POP-BETA, 10.14-RB-LAMBDA"},
    {"id": "ia:2", "nome": "Enlace de rádio ETA", "hosts": "2 hosts: 10.7-AP-ETA, 10.8-CLI-ETA"}]
  }
 }}
]
```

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
| `abrir_dossie` | `{"id": "lig:…"}` | qualquer um que veja as duas pontas | a superfície `dossie` |

Enquanto a resposta não chega, o painel não envia outra ação. Depois de `aceitar_ligacao`, `rejeitar_ligacao`, `resolver_conflito` e `aceitar_mapa` respondidas com sucesso, ele avisa o mapa (seção 7).

**Atalhos:** com o foco dentro da mesa, `A`, `R` e `P` acionam o primeiro `Button` da superfície cuja ação se chama `aceitar_ligacao`, `rejeitar_ligacao` e `pular_ligacao`. Não valem dentro de campo de texto, com `Ctrl`, `Alt` ou `Cmd`, nem com a tecla presa. O painel mostra a letra ao lado do botão e a lista no rodapé. Para o atalho existir, basta a superfície ter o botão com esse nome de ação; ponha no máximo um de cada.

## 7. Eventos entre a mesa e o mapa

Tudo acontece em `document`, com `CustomEvent`. A mesa já faz a parte dela; a do mapa é a ação T010, em `assets/js/viva/principal.js`.

| Evento | Quem dispara | `detail` | Quem ouve e o que faz |
|---|---|---|---|
| `tv:ligacao-escolhida` | o mapa, ao clicar em uma linha | `{"id": "lig:…"}` | a mesa, **só se estiver aberta**: pede o `dossie` e chama `preventDefault()` |
| `tv:realcar` | a mesa, com o mouse ou o foco em um `CartaoLigacao` | `{"id": "lig:…"}`, ou `{"id": null}` para apagar | o mapa: acende a linha, sem ir ao agente (RF-07) |
| `tv:mesa-decidiu` | a mesa, depois de uma decisão respondida com sucesso | `{"id": "…", "acao": "<action.name>"}` | o mapa: busca os dados de novo |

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

- `ligarMesa` é a única parte da mesa que entra no `nt-viva.js`. No primeiro clique ela injeta `nt-mesa.js`, tirando o endereço do `<script>` do próprio `nt-viva.js`; a view não muda.
- Com a mesa fechada, ou antes de ela ser baixada, ninguém cancela `tv:ligacao-escolhida`, e o mapa segue com o dossiê simples.
- Ao abrir e ao fechar, a mesa liga ou desliga a classe `tv-com-mesa` em `#tv-raiz` e dispara `resize` na janela. Em tela de 1100 px ou mais o mapa encolhe 460 px (`topologia-viva.css`), e o `resize` faz o mapa medir a área de novo. Em tela menor a mesa cobre a direita do mapa, como o dossiê.
- Ao fechar, e quando o cartão some da tela, a mesa dispara `tv:realcar` com `id: null`.
- O painel é `<aside id="tv-mesa">`, dentro de `.tv-corpo`. `Esc` com o foco na mesa a fecha e devolve o foco ao botão.

## 8. Como foi conferido

| O quê | Onde | Resultado |
|---|---|---|
| Lógica pura, exemplos deste arquivo, peso do pacote | `node --test tools/testes/mesa.test.mjs` | no relato da ação |
| Os seis exemplos no renderizador real | Chrome sem tela, página de teste fora do repositório, `fetch` trocado por um agente simulado | desenham sem erro, nos dois temas |
| Teclado, foco, eventos, falhas, usuário comum | a mesma página, com teclas e mouse de verdade pelo protocolo de depuração | todas as conferências certas |
| Marcação maliciosa em 12 campos do `dataModel` | a mesma página | aparece como texto; nenhum `img`, `a` ou `script` criado |
| Os seis exemplos e sete recusas | `a2ui-core==0.10.0`, com o código da seção 4 | aceita e recusa o mesmo que o navegador |

A página de teste e o agente simulado não estão no repositório. No Zabbix de verdade, quem confere é a bancada (`BANCADA.md`).
