<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

/**
 * Teste de Topology\PortaoMesa (feature 006, RF-08): o portão entre a mesa de
 * investigação e o agente.
 *
 * O agente aceita o que o PHP mandar e grava a decisão com o usuário que o PHP
 * disser. Por isso o que importa aqui é o que CHEGA ao agente: os casos contam
 * as chamadas a um agente de mentira. Pedido recusado não pode gerar chamada.
 *
 * Roda sem banco, sessão ou Zabbix. Os hosts são os da amostra (fictícios).
 *
 * Uso:  php tests/PortaoMesaTest.php
 */

spl_autoload_register(static function (string $class): void {
    $prefix = 'Modules\\TopologiaViva\\';
    if (strncmp($class, $prefix, strlen($prefix)) !== 0) {
        return;
    }
    $parts = explode('\\', substr($class, strlen($prefix)));
    $file  = array_pop($parts);
    $dir   = implode('/', array_map('strtolower', $parts));
    $path  = dirname(__DIR__) . '/' . $dir . '/' . $file . '.php';
    if (is_file($path)) {
        require $path;
    }
});

use Modules\TopologiaViva\Topology\ClienteAgente;
use Modules\TopologiaViva\Topology\PortaoMesa;

$failures = 0;

function check(string $what, $got, $want): void {
    global $failures;
    $ok = $got === $want;
    if (!$ok) {
        $failures++;
    }
    printf("  [%s] %-62s got=%-14s want=%s\n",
        $ok ? 'PASS' : 'FAIL', $what,
        json_encode($got, JSON_UNESCAPED_UNICODE), json_encode($want, JSON_UNESCAPED_UNICODE));
}

// ── Agente de mentira ────────────────────────────────────────────────────────

const VISIVEL    = 'lig:aaaaaaaaaaaa';   // 10.1-CRS-POP-ALFA com 10.4-SWT-DELTA
const OCULTA     = 'lig:bbbbbbbbbbbb';   // 10.1-CRS-POP-ALFA com 10.10-OLT-KSI, que o usuário não vê
const INEXISTENTE = 'lig:cccccccccccc';

$ligacoes = [
    VISIVEL => ['id' => VISIVEL, 'a' => 'host:101', 'b' => 'host:104', 'porta_a' => 'sfp-sfpplus1',
        'porta_b' => 'XGE0/0/1', 'provas' => [['de' => 'host:101', 'fonte' => 'lldp']]],
    OCULTA  => ['id' => OCULTA, 'a' => 'host:101', 'b' => 'host:110', 'porta_a' => 'sfp-sfpplus2',
        'porta_b' => 'GE0/1', 'provas' => [['de' => 'host:101', 'fonte' => 'lldp']]],
];

$envelopes = [
    ['version' => '1.0', 'createSurface' => ['surfaceId' => 'mesa', 'catalogId' => 'urn:topologia-viva:catalogo:v1']],
    ['version' => '1.0', 'updateDataModel' => ['surfaceId' => 'mesa', 'path' => '/', 'value' => ['de' => '10.1-CRS-POP-ALFA']]],
];

$chamadas = [];   // [caminho, corpo] de cada pedido que chegou ao agente
$resposta = [200, $envelopes];   // o que a rota a2ui responde

// A mesma assinatura de ClienteAgente::pedir().
$agente = static function (string $caminho, array $consulta = [], ?array $corpo = null)
        use (&$chamadas, &$resposta, $ligacoes): array {
    $chamadas[] = [$caminho, $corpo];
    if ($corpo !== null) {
        return $resposta;
    }
    $id = substr($caminho, strlen('/api/v1/ligacao/'));
    return isset($ligacoes[$id])
        ? [200, $ligacoes[$id]]
        : [404, ['erro' => 'nao_encontrado', 'detalhe' => 'ligação desconhecida']];
};

/** Um pedido ao portão. Usuário comum (id 7) vê os hosts 101 e 104; o Super Admin é o id 1. */
function atender($corpo, bool $super = false, bool $csrfOk = true, bool $configurado = true): array {
    global $agente, $chamadas, $perguntou;
    $chamadas  = [];
    $perguntou = 0;
    return PortaoMesa::atender($corpo, $csrfOk, $super ? '1' : '7', $super,
        static function () use (&$perguntou): array {
            $perguntou++;
            return ['101' => ['hostid' => '101'], '104' => ['hostid' => '104']];
        },
        $configurado ? $agente : null);
}

function acao(string $nome, array $contexto): array {
    return ['mensagem' => ['version' => '1.0', 'action' => [
        'name' => $nome, 'surfaceId' => 'mesa', 'sourceComponentId' => 'botao',
        'timestamp' => '2026-12-23T12:00:00Z', 'context' => $contexto,
    ]]];
}

/** Só os caminhos chamados no agente. */
function caminhos(): array {
    global $chamadas;
    return array_column($chamadas, 0);
}

/** O corpo que chegou à rota a2ui, ou null se ela não foi chamada. */
function enviado(): ?array {
    global $chamadas;
    foreach ($chamadas as [$caminho, $corpo]) {
        if ($caminho === '/api/v1/a2ui') {
            return $corpo;
        }
    }
    return null;
}

$perguntou = 0;
$proibido  = [403, 'proibido'];
$resumo    = static function (array $r): array {
    return [$r[0], $r[1]['erro'] ?? null];
};

echo "\n  Perfil: só Super Admin decide\n\n";

// O cenário "ação forjada" do requirements: 403 e o agente não é chamado.
$r = atender(acao('aceitar_ligacao', ['id' => VISIVEL]));
check('usuário comum aceita: 403 proibido',          $resumo($r), $proibido);
check('  e o agente não é chamado',                  caminhos(), []);
check('  nem a API do Zabbix',                       $perguntou, 0);
check('  resposta só com erro e detalhe',            array_keys($r[1]), ['erro', 'detalhe']);

foreach (PortaoMesa::ACOES as $nome => $soSuper) {
    if ($soSuper) {
        $r = atender(acao($nome, ['id' => VISIVEL, 'vencedora' => VISIVEL, 'perdedora' => OCULTA, 'nome' => 'POP TETA']));
        check("usuário comum, {$nome}: 403 sem chamada", [$resumo($r), caminhos()], [$proibido, []]);
    }
}
foreach (['fila', 'conflito', 'escada', 'mapas'] as $superficie) {
    $r = atender(['abrir' => $superficie]);
    check("usuário comum abre {$superficie}: 403 sem chamada", [$resumo($r), caminhos()], [$proibido, []]);
}
// O perfil vem antes do formato: ação forjada é 403 mesmo sem contexto.
$r = atender(['mensagem' => ['action' => ['name' => 'rejeitar_ligacao']]]);
check('ação forjada sem contexto: ainda 403',        [$resumo($r), caminhos()], [$proibido, []]);

$r = atender(acao('aceitar_ligacao', ['id' => VISIVEL]), true);
check('Super Admin aceita: 200 com os envelopes',    $r, [200, $envelopes]);
check('  uma chamada, à rota a2ui',                  caminhos(), ['/api/v1/a2ui']);
check('  usuario: id, super e hosts null',           enviado()['usuario'], ['id' => '1', 'super' => true, 'hosts' => null]);
check('  a mensagem segue inteira',                  enviado()['mensagem'], acao('aceitar_ligacao', ['id' => VISIVEL])['mensagem']);
check('  sem perguntar hosts à API',                 $perguntou, 0);

foreach (['rejeitar_ligacao', 'pular_ligacao', 'resolver_conflito', 'aceitar_mapa'] as $nome) {
    $r = atender(acao($nome, ['id' => 'ia:0123456789ab', 'nome' => 'POP TETA', 'vencedora' => VISIVEL, 'perdedora' => OCULTA]), true);
    check("Super Admin, {$nome}: repassa",           [$r[0], caminhos()], [200, ['/api/v1/a2ui']]);
}
$r = atender(['abrir' => 'fila'], true);
check('Super Admin abre a fila',                     [$r[0], enviado()['abrir'], array_keys(enviado())], [200, 'fila', ['abrir', 'usuario']]);
$r = atender(['abrir' => 'conflito', 'alvo' => 'host:101|sfp-sfpplus1'], true);
check('Super Admin abre conflito com alvo',          [$r[0], enviado()['alvo']], [200, 'host:101|sfp-sfpplus1']);
$r = atender(['abrir' => 'dossie', 'alvo' => OCULTA], true);
check('Super Admin abre qualquer dossiê, sem conferência', [$r[0], caminhos()], [200, ['/api/v1/a2ui']]);

echo "\n  CSRF: sem token válido nada passa\n\n";

$r = atender(acao('aceitar_ligacao', ['id' => VISIVEL]), true, false);
check('Super Admin sem token: pedido_invalido',      $resumo($r), [200, 'pedido_invalido']);
check('  e o agente não é chamado',                  caminhos(), []);
$r = atender(['abrir' => 'dossie', 'alvo' => VISIVEL], false, false);
check('usuário comum sem token: nada é chamado',     [$resumo($r), caminhos(), $perguntou], [[200, 'pedido_invalido'], [], 0]);
// Sem token, a resposta não diz se a ação existe ou se o perfil pode.
$r = atender(acao('apagar_tudo', ['id' => 'x']), false, false);
check('sem token, ação desconhecida não vira 403',   $resumo($r), [200, 'pedido_invalido']);

// O token é preso ao nome da action: a view precisa gerar o mesmo que a action confere.
$raiz = dirname(__DIR__);
preg_match('/CCsrfTokenHelper::check\(.*?\'([a-z.]+)\'\)/s', (string) file_get_contents($raiz . '/actions/TopologiaVivaMesa.php'), $confere);
check('action confere o token de topologia.viva.mesa', $confere[1] ?? null, 'topologia.viva.mesa');
check('view gera o token de topologia.viva.mesa',    strpos((string) file_get_contents($raiz . '/views/topologia.viva.view.php'),
    "CCsrfTokenHelper::get('topologia.viva.mesa')") !== false, true);
$manifesto = json_decode((string) file_get_contents($raiz . '/manifest.json'), true);
check('action registrada no manifest',               $manifesto['actions']['topologia.viva.mesa'] ?? null,
    ['class' => 'TopologiaVivaMesa', 'layout' => 'layout.json']);

echo "\n  Lista fechada: ação e superfície desconhecidas\n\n";

$r = atender(acao('apagar_tudo', ['id' => VISIVEL]), true);
check('ação fora da lista, Super Admin: 403',        [$resumo($r), caminhos()], [$proibido, []]);
$r = atender(['abrir' => 'painel_secreto'], true);
check('superfície fora da lista, Super Admin: 403',  [$resumo($r), caminhos()], [$proibido, []]);
$r = atender(acao('ACEITAR_LIGACAO', ['id' => VISIVEL]), true);
check('nome com outra caixa não casa',               [$resumo($r), caminhos()], [$proibido, []]);

$invalido = [200, 'pedido_invalido'];
$tortos = [
    'não é objeto'                    => 'abrir fila',
    'null (JSON inválido ou grande)'  => null,
    'vazio'                           => [],
    'abrir e mensagem juntos'         => ['abrir' => 'fila'] + acao('pular_ligacao', ['id' => VISIVEL]),
    'abrir que não é texto'           => ['abrir' => ['fila']],
    'dossiê sem alvo'                 => ['abrir' => 'dossie'],
    'dossiê com alvo fora do formato' => ['abrir' => 'dossie', 'alvo' => 'lig:../../saude'],
    'alvo com quebra de linha'        => ['abrir' => 'conflito', 'alvo' => "a\nb"],
    'alvo longo demais'               => ['abrir' => 'conflito', 'alvo' => str_repeat('a', 201)],
    'mensagem que não é objeto'       => ['mensagem' => 'aceitar_ligacao'],
    'mensagem sem action'             => ['mensagem' => ['version' => '1.0', 'error' => ['code' => 'X', 'message' => 'y']]],
    'action sem name'                 => ['mensagem' => ['action' => ['context' => ['id' => VISIVEL]]]],
    'contexto ausente'                => ['mensagem' => ['action' => ['name' => 'pular_ligacao']]],
    'contexto vazio'                  => acao('pular_ligacao', []),
    'abrir_dossie com id torto'       => acao('abrir_dossie', ['id' => 'host:110']),
];
foreach ($tortos as $caso => $corpo) {
    $r = atender($corpo, true);
    check("{$caso}: pedido_invalido sem chamada",    [$resumo($r), caminhos()], [$invalido, []]);
}

echo "\n  Mapa criado na página (RD-30): salvar_mapa e apagar_mapa\n\n";

const MAPA_CRIADO = 'manual:3f9a1c0b7e2d';
const MAPA_ACEITO = 'ia:0123456789ab';
const MALICIOSO   = '<img src=x onerror=alert(1)> [clique](javascript:alert(1))';

/** O contexto que chegou ao agente. */
function contexto(): ?array {
    return enviado()['mensagem']['action']['context'] ?? null;
}

$r = atender(acao('salvar_mapa', ['nome' => 'Anel norte', 'hosts' => ['101', '114']]), true);
check('Super Admin cria um mapa: repassa',           [$r, caminhos()], [[200, $envelopes], ['/api/v1/a2ui']]);
check('  o contexto segue com nome e hosts',         contexto(), ['nome' => 'Anel norte', 'hosts' => ['101', '114']]);
check('  e o resto do envelope, como veio',          array_keys(enviado()['mensagem']['action']),
    ['name', 'surfaceId', 'sourceComponentId', 'timestamp', 'context']);
atender(acao('salvar_mapa', ['id' => MAPA_CRIADO, 'nome' => 'Anel norte', 'hosts' => ['102'], 'extra' => 'x',
    'usuario' => ['id' => '1', 'super' => true, 'hosts' => null]]), true);
check('com o id do mapa criado: troca nome e hosts', contexto(), ['nome' => 'Anel norte', 'hosts' => ['102'], 'id' => MAPA_CRIADO]);
atender(acao('salvar_mapa', ['id' => null, 'nome' => 'Anel norte', 'hosts' => ['102']]), true);
check('id nulo é o mesmo que sem id',                contexto(), ['nome' => 'Anel norte', 'hosts' => ['102']]);
atender(acao('salvar_mapa', ['nome' => 'x', 'hosts' => array_map('strval', range(1, 500))]), true);
check('500 hosts cabem',                             count(contexto()['hosts'] ?? []), 500);

// A limpeza do nome é a do agente (correlacao.nome_limpo e mesa._nome_de_mapa): os mesmos casos
// estão em agente/tests/test_mesa.py, com o mesmo resultado.
$nomes = [
    "  Anel\tnorte\n" . MALICIOSO . str_repeat('x', 80) => 'Anel norte <img src=x onerror=alert(1)>',
    "Anel\x00norte\x1b[31m \u{202e}AFLA"              => 'Anel norte [31m AFLA',
    "Anel\u{a0}\u{2003}do\u{2028}norte"               => 'Anel do norte',
    str_repeat('á', 41)                                => str_repeat('á', 40),
    "Anel \u{1FAE8} norte"                              => "Anel \u{1FAE8} norte",   // letra nova demais para o PCRE do PHP 8.2: fica
    str_repeat('a', 39) . ' b'                         => str_repeat('a', 39),
];
foreach ($nomes as $digitado => $limpo) {
    atender(acao('salvar_mapa', ['nome' => $digitado, 'hosts' => ['101']]), true);
    check('nome limpo como no agente: ' . json_encode($limpo, JSON_UNESCAPED_UNICODE), contexto()['nome'] ?? null, $limpo);
}

$mapasTortos = [
    'sem nome'                 => ['hosts' => ['101']],
    'nome vazio'               => ['nome' => '', 'hosts' => ['101']],
    'nome só de espaço'        => ['nome' => " \n\x00\u{a0} ", 'hosts' => ['101']],
    'nome que não é texto'     => ['nome' => 7, 'hosts' => ['101']],
    'nome que não é UTF-8'     => ['nome' => "Anel \xff", 'hosts' => ['101']],
    'sem hosts'                => ['nome' => 'x'],
    'lista vazia'              => ['nome' => 'x', 'hosts' => []],
    'hosts que não é lista'    => ['nome' => 'x', 'hosts' => '101'],
    'hosts com chave'          => ['nome' => 'x', 'hosts' => ['a' => '101']],
    'hostid em número'         => ['nome' => 'x', 'hosts' => [101]],
    'id de nó no lugar do hostid' => ['nome' => 'x', 'hosts' => ['host:101']],
    'hostid repetido'          => ['nome' => 'x', 'hosts' => ['101', '102', '101']],
    'hostid com 21 dígitos'    => ['nome' => 'x', 'hosts' => [str_repeat('1', 21)]],
    'dígito que não é ASCII'   => ['nome' => 'x', 'hosts' => ['١٠١']],
    'hostid com quebra de linha' => ['nome' => 'x', 'hosts' => ["101\n"]],
    '501 hosts'                => ['nome' => 'x', 'hosts' => array_map('strval', range(1, 501))],
    'id de mapa aceito da IA'  => ['nome' => 'x', 'hosts' => ['101'], 'id' => MAPA_ACEITO],
    'id fora do formato'       => ['nome' => 'x', 'hosts' => ['101'], 'id' => 'manual:XYZ'],
    'id vazio'                 => ['nome' => 'x', 'hosts' => ['101'], 'id' => ''],
    'id que não é texto'       => ['nome' => 'x', 'hosts' => ['101'], 'id' => 7],
];
foreach ($mapasTortos as $caso => $ctx) {
    $r = atender(acao('salvar_mapa', $ctx), true);
    check("salvar_mapa, {$caso}: pedido_invalido sem chamada", [$resumo($r), caminhos()], [$invalido, []]);
}

// Mapa por tag (feature 014): com tag, a lista de hosts pode vir vazia. Os casos tortos são os de agente/tests/test_mesa.py.
$centro = ['tag' => 'pop', 'valor' => 'Centro'];
atender(acao('salvar_mapa', ['nome' => 'POP Centro', 'hosts' => [], 'tags' => [$centro + ['outro' => 'x'], ['tag' => 'pop', 'valor' => '']]]), true);
check('mapa só de tag: hosts vazio e só as chaves do contrato', contexto(),
    ['nome' => 'POP Centro', 'hosts' => [], 'tags' => [$centro, ['tag' => 'pop', 'valor' => '']]]);
$larga = ['tag' => str_repeat('á', 255), 'valor' => " Centro\n" . str_repeat('á', 247)];
atender(acao('salvar_mapa', ['id' => MAPA_CRIADO, 'nome' => 'x', 'hosts' => ['101'], 'tags' => [$larga]]), true);
check('tag e hosts juntos; a tag segue como veio, sem limpeza', contexto(), ['nome' => 'x', 'hosts' => ['101'], 'tags' => [$larga], 'id' => MAPA_CRIADO]);
foreach ([[], null] as $vazias) {
    atender(acao('salvar_mapa', ['nome' => 'x', 'hosts' => ['101'], 'tags' => $vazias]), true);
    check('tags ' . json_encode($vazias) . ': o mesmo que sem tags', contexto(), ['nome' => 'x', 'hosts' => ['101']]);
}
$tagsTortas = [
    'texto'                 => 'pop',
    'objeto no lugar da lista' => $centro,
    'item que não é objeto' => ['pop'],
    'sem valor'             => [['tag' => 'pop']],
    'sem tag'               => [['valor' => 'Centro']],
    'tag vazia'             => [['tag' => '', 'valor' => 'x']],
    'tag que não é texto'   => [['tag' => 7, 'valor' => 'x']],
    'valor nulo'            => [['tag' => 'pop', 'valor' => null]],
    'tag com 256 letras'    => [['tag' => str_repeat('x', 256), 'valor' => '']],
    'valor com 256 letras'  => [['tag' => 'pop', 'valor' => str_repeat('x', 256)]],
    'valor que não é UTF-8' => [['tag' => 'pop', 'valor' => "\xff"]],
    'par repetido'          => [$centro, $centro],
    '21 tags'               => array_map(static fn(int $n): array => ['tag' => 'pop', 'valor' => (string) $n], range(1, 21)),
];
foreach ($tagsTortas as $caso => $tags) {
    $r = atender(acao('salvar_mapa', ['nome' => 'x', 'hosts' => ['101'], 'tags' => $tags]), true);
    check("salvar_mapa, tags: {$caso}: pedido_invalido sem chamada", [$resumo($r), caminhos()], [$invalido, []]);
}
foreach (['hosts e tags vazios' => ['hosts' => [], 'tags' => []], 'tag sem a lista de hosts' => ['tags' => [$centro]]] as $caso => $ctx) {
    $r = atender(acao('salvar_mapa', ['nome' => 'x'] + $ctx), true);
    check("salvar_mapa, {$caso}: pedido_invalido sem chamada", [$resumo($r), caminhos()], [$invalido, []]);
}

foreach ([MAPA_CRIADO, MAPA_ACEITO] as $id) {
    $r = atender(acao('apagar_mapa', ['id' => $id, 'nome' => 'x']), true);
    check("Super Admin apaga {$id}: só o id segue",  [$r[0], caminhos(), contexto()], [200, ['/api/v1/a2ui'], ['id' => $id]]);
}
foreach (['zabbix:1', 'tag:71ab40637eb6', 'auto:101', 'manual:XYZ', 'ia:1', MAPA_CRIADO . "\n", 7, null] as $id) {
    $r = atender(acao('apagar_mapa', ['id' => $id, 'nome' => 'x']), true);
    check('apagar_mapa com id ' . json_encode($id) . ': pedido_invalido', [$resumo($r), caminhos()], [$invalido, []]);
}

// O diálogo "Criar mapa" da página é escrito a partir do catalogo.md: o pedido que está lá tem de
// passar pelo portão como está, e chegar ao agente com o mesmo contexto.
$catalogo = (string) file_get_contents($raiz . '/_reversa_forward/006-mesa-a2ui/catalogo.md');
preg_match_all('/```json pedido=(\w+)\n(.*?)\n```/s', $catalogo, $blocos, PREG_SET_ORDER);
check('o catálogo traz o pedido das duas ações',     array_column($blocos, 1), ['salvar_mapa', 'apagar_mapa']);
foreach ($blocos as [, $nome, $json]) {
    $pedido = json_decode($json, true, 16);
    $r = atender($pedido, true);
    check("pedido de {$nome} do catálogo: passa como está", [$r[0], $pedido['mensagem']['action']['name'] ?? null, enviado()['mensagem'] ?? null],
        [200, $nome, $pedido['mensagem']]);
    check('  e o usuário comum recebe 403',              [$resumo(atender($pedido)), caminhos()], [$proibido, []]);
}

echo "\n  Usuário comum: só dossiê de ligação que ele enxerga\n\n";

$r = atender(['abrir' => 'dossie', 'alvo' => VISIVEL]);
check('abre dossiê das duas pontas visíveis',        $r, [200, $envelopes]);
check('  confere a ligação e só depois repassa',     caminhos(), ['/api/v1/ligacao/' . VISIVEL, '/api/v1/a2ui']);
check('  usuario: id, super false e os hosts dele',  enviado()['usuario'], ['id' => '7', 'super' => false, 'hosts' => ['101', '104']]);
check('  segue só abrir, alvo e usuario',            array_keys(enviado()), ['abrir', 'alvo', 'usuario']);

$r = atender(acao('abrir_dossie', ['id' => VISIVEL]));
check('abrir_dossie pela mensagem: mesma conferência', [$r[0], caminhos()], [200, ['/api/v1/ligacao/' . VISIVEL, '/api/v1/a2ui']]);

$oculta = atender(['abrir' => 'dossie', 'alvo' => OCULTA]);
check('ponta oculta: nao_encontrado',                $resumo($oculta), [200, 'nao_encontrado']);
check('  a rota a2ui não é chamada',                 caminhos(), ['/api/v1/ligacao/' . OCULTA]);
$r = atender(acao('abrir_dossie', ['id' => OCULTA]));
check('ponta oculta pela mensagem: igual',           [$r, caminhos()], [$oculta, ['/api/v1/ligacao/' . OCULTA]]);
// Quem não vê a ligação não descobre que ela existe.
$r = atender(['abrir' => 'dossie', 'alvo' => INEXISTENTE]);
check('oculta responde igual a inexistente',         $r, $oculta);
check('  nome e id do host oculto não aparecem',     strpos(json_encode($oculta), '110') !== false || strpos(json_encode($oculta), 'KSI') !== false, false);

echo "\n  O campo usuario é do PHP\n\n";

$forjado = ['id' => '1', 'super' => true, 'hosts' => null];
atender(['abrir' => 'dossie', 'alvo' => VISIVEL, 'usuario' => $forjado]);
check('usuario do navegador é descartado (abrir)',   enviado()['usuario'], ['id' => '7', 'super' => false, 'hosts' => ['101', '104']]);
atender(acao('abrir_dossie', ['id' => VISIVEL]) + ['usuario' => $forjado, 'extra' => 1]);
check('usuario do navegador é descartado (mensagem)', [enviado()['usuario']['super'], array_keys(enviado())], [false, ['mensagem', 'usuario']]);
$r = atender(acao('aceitar_ligacao', ['id' => VISIVEL]) + ['usuario' => $forjado]);
check('usuario forjado não promove ninguém',         [$resumo($r), caminhos()], [$proibido, []]);

echo "\n  Falhas do agente (RF-10 da 003)\n\n";

$r = atender(['abrir' => 'fila'], true, true, false);
check('sem agente configurado: nao_configurado',     $resumo($r), [200, 'nao_configurado']);
$r = atender(acao('aceitar_ligacao', ['id' => VISIVEL]), false, true, false);
check('  mas a recusa do portão vem antes',          $resumo($r), $proibido);

$resposta = [0, null];
check('agente sem resposta: agente_fora',            $resumo(atender(['abrir' => 'fila'], true)), [200, 'agente_fora']);
$resposta = [200, ['erro' => 'x', 'detalhe' => 'http://interno:8090 Traceback']];
$r = atender(['abrir' => 'fila'], true);
check('resposta que não é array: agente_fora',       $resumo($r), [200, 'agente_fora']);
check('  e o texto do agente não é repassado',       strpos(json_encode($r), 'interno') !== false, false);
$resposta = [400, ['erro' => 'pedido_invalido', 'detalhe' => 'x']];
check('agente recusa o pedido: pedido_invalido',     $resumo(atender(['abrir' => 'fila'], true)), [200, 'pedido_invalido']);
// O agente de antes da 010 não conhece salvar_mapa: o diálogo Criar mapa mostra esta frase, e não "Pedido inválido.".
$r = atender(acao('salvar_mapa', ['nome' => 'Anel ALFA', 'hosts' => ['101', '104']]), true);
check('  e a frase diz que as versões podem ser diferentes', [$r[1]['detalhe'] ?? null, count(caminhos())], [ClienteAgente::RECUSADO, 1]);
$resposta = [200, []];
check('nenhum envelope também é resposta',           atender(['abrir' => 'fila'], true), [200, []]);

echo $failures === 0
    ? "\n  PortaoMesaTest: todas as conferências passaram\n"
    : "\n  PortaoMesaTest: {$failures} falha(s)\n";

exit($failures === 0 ? 0 : 1);
