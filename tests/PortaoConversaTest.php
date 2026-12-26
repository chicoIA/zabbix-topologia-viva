<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

/**
 * Teste de Topology\PortaoConversa (feature 009): o portão entre o painel de
 * conversa do mapa e o agente.
 *
 * O agente aceita o que o PHP mandar e grava a correção com o usuário que o PHP
 * disser. Por isso o que importa aqui é o que CHEGA ao agente: os casos contam
 * as chamadas a um agente de mentira. Pedido recusado não pode gerar chamada.
 *
 * Roda sem banco, sessão ou Zabbix. Os hosts são os da amostra (fictícios).
 *
 * Uso:  php tests/PortaoConversaTest.php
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
use Modules\TopologiaViva\Topology\PortaoConversa;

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

const LIGACAO = 'lig:aaaaaaaaaaaa';   // 10.1-CRS-POP-ALFA com 10.2-RB-POP-BETA
const AGENTE  = 'http://agente:8090';

$estado = ['versao' => 3, 'ia' => 'nenhum', 'pode_corrigir' => true, 'pensando' => false, 'mensagens' => [],
    'rascunho' => [], 'marcas' => []];

$chamadas = [];   // [caminho, corpo] de cada pedido que chegou ao agente
$resposta = [200, $estado];   // o que a rota da conversa responde

// A mesma assinatura de ClienteAgente::pedir().
$agente = static function (string $caminho, array $consulta = [], ?array $corpo = null) use (&$chamadas, &$resposta): array {
    $chamadas[] = [$caminho, $corpo];
    return $resposta;
};

/** Um pedido ao portão. Bruno (id 7) não é Super Admin e vê os hosts 101 e 104; Ana (id 1) é. Bruno só corrige com $corrige, o que a action tira dos grupos. */
function atender($corpo, bool $super = false, bool $csrfOk = true, bool $configurado = true, bool $corrige = false): array {
    global $agente, $chamadas, $perguntou;
    $chamadas  = [];
    $perguntou = 0;
    return PortaoConversa::atender($corpo, $csrfOk, $super ? '1' : '7', $super ? 'Ana' : 'Bruno', $super, $corrige,
        static function () use (&$perguntou): array {
            $perguntou++;
            return ['101' => ['hostid' => '101'], '104' => ['hostid' => '104']];
        },
        $configurado ? $agente : null, AGENTE);
}

function acao(string $nome, array $argumentos = []): array {
    return ['tipo' => 'acao', 'nome' => $nome, 'argumentos' => $argumentos];
}

/** Só os caminhos chamados no agente. */
function caminhos(): array {
    global $chamadas;
    return array_column($chamadas, 0);
}

/** O corpo que chegou à rota da conversa, ou null se ela não foi chamada. */
function enviado(): ?array {
    global $chamadas;
    return $chamadas[0][1] ?? null;
}

$perguntou = 0;
$proibido  = [403, 'proibido'];
$invalido  = [200, 'pedido_invalido'];
$rota      = ['/api/v1/conversa'];
$resumo    = static function (array $r): array {
    return [$r[0], $r[1]['erro'] ?? null];
};

echo "\n  Perfil: só quem corrige corrige\n\n";

$r = atender(acao('propor_correcao', ['ligacao' => LIGACAO]));
check('usuário comum propõe: 403 proibido',          $resumo($r), $proibido);
check('  e o agente não é chamado',                  caminhos(), []);
check('  nem a API do Zabbix',                       $perguntou, 0);
check('  resposta só com erro e detalhe',            array_keys($r[1]), ['erro', 'detalhe']);

foreach (PortaoConversa::TIPOS as $tipo => $soQuemCorrige) {
    if ($soQuemCorrige) {
        $r = atender(['tipo' => $tipo, 'item' => 1, 'desde' => 0]);
        check("usuário comum, {$tipo}: 403 sem chamada", [$resumo($r), caminhos()], [$proibido, []]);
    }
}
foreach (PortaoConversa::ACOES as $nome => [$soQuemCorrige]) {
    if ($soQuemCorrige) {
        $r = atender(acao($nome, ['ligacao' => LIGACAO]));
        check("usuário comum, ação {$nome}: 403 sem chamada", [$resumo($r), caminhos()], [$proibido, []]);
    }
}
// O perfil vem antes do formato: ação forjada é 403 mesmo com o resto torto.
$r = atender(['tipo' => 'acao', 'nome' => 'desfazer', 'argumentos' => 'tudo', 'desde' => -1]);
check('ação forjada com o resto torto: ainda 403',   [$resumo($r), caminhos()], [$proibido, []]);
$r = atender(['tipo' => 'confirmar', 'desde' => 'x']);
check('confirmar forjado com o resto torto: 403',    [$resumo($r), caminhos()], [$proibido, []]);

// O que o usuário comum pode: estado, dizer, nova e a ação de explicar.
$podem = [
    'estado'            => ['tipo' => 'estado', 'desde' => 4, 'assunto' => ['ligacao' => LIGACAO]],
    'dizer'             => ['tipo' => 'dizer', 'texto' => 'por que essa ligação existe?', 'assunto' => ['host' => '101'], 'desde' => 0],
    'nova'              => ['tipo' => 'nova'],
    'explicar_ligacao'  => acao('explicar_ligacao', ['ligacao' => LIGACAO]) + ['desde' => 2],
    'explicar por host' => acao('explicar_ligacao', ['host' => '10.1-CRS-POP-ALFA']),
];
foreach ($podem as $caso => $pedido) {
    $r = atender($pedido);
    check("usuário comum, {$caso}: repassa",          [$r, caminhos()], [[200, $estado], $rota]);
    check('  o pedido segue como veio',              enviado()['pedido'], $pedido);
}
check('  usuario: id, nome, super e corrige falsos, e os hosts dele', enviado()['usuario'],
    ['id' => '7', 'nome' => 'Bruno', 'super' => false, 'corrige' => false, 'hosts' => ['101', '104']]);
check('  segue só usuario e pedido',                 array_keys(enviado()), ['usuario', 'pedido']);
check('  os hosts vêm da API do Zabbix, uma vez',    $perguntou, 1);

echo "\n  Super Admin: todos os tipos e as quatro ações\n\n";

$passam = [
    'estado'     => ['tipo' => 'estado'],
    'confirmar'  => ['tipo' => 'confirmar', 'edicao' => 3, 'desde' => 7],
    'confirmar a edição zero' => ['tipo' => 'confirmar', 'edicao' => 0],
    'descartar um item' => ['tipo' => 'descartar', 'item' => 2, 'desde' => 7],
    'descartar tudo' => ['tipo' => 'descartar'],
    'correcoes'  => ['tipo' => 'correcoes'],
    'fechar_mcp' => ['tipo' => 'fechar_mcp'],
    'fechar_mcp de um agente' => ['tipo' => 'fechar_mcp', 'agente' => 'codex', 'desde' => 3],
    'fechar_mcp de outra pessoa' => ['tipo' => 'fechar_mcp', 'agente' => 'codex', 'dono' => '7'],
    'abrir_mcp do Claude Code' => ['tipo' => 'abrir_mcp', 'agente' => 'claude'],
    'tirar'      => acao('propor_correcao', ['ligacao' => LIGACAO]),
    'trocar'     => acao('propor_correcao', ['ligacao' => LIGACAO, 'porta_b' => 'ether5']),
    'criar'      => acao('propor_correcao', ['a' => 'host:101', 'porta_a' => 'sfp-sfpplus1', 'b' => '10.4-SWT-DELTA', 'camada' => 'virtual']),
    'definir o tipo da ligação' => acao('definir_tipo', ['ligacao' => LIGACAO, 'tipo' => 'nao_identificada']),
    'definir o tipo do host' => acao('definir_tipo', ['host' => '10.4-SWT-DELTA', 'tipo' => 'olt']),
    'desfazer o tipo do host' => acao('desfazer', ['host' => 'host:104']),
    'desfazer a correção' => acao('desfazer', ['correcao' => 12]),
    'desfazer pela ligação' => acao('desfazer', ['ligacao' => LIGACAO]),
];
foreach ($passam as $caso => $pedido) {
    $r = atender($pedido, true);
    check("Super Admin, {$caso}: repassa",            [$r[0], caminhos(), enviado()['pedido']], [200, $rota, $pedido]);
}
check('  usuario: id, nome, super, que implica corrige, e hosts null', enviado()['usuario'],
    ['id' => '1', 'nome' => 'Ana', 'super' => true, 'corrige' => true, 'hosts' => null]);
check('  sem perguntar hosts à API',                 $perguntou, 0);

// 013, D-24: quem corrige pelo grupo pode o mesmo, e a lista de hosts dele vai junto em todo pedido.
foreach ($passam as $caso => $pedido) {
    if (isset($pedido['dono'])) {
        continue;   // só do Super Admin: logo abaixo
    }
    $r = atender($pedido, false, true, true, true);
    check("quem corrige pelo grupo, {$caso}: repassa, com os hosts dele", [$r[0], enviado()['pedido'], enviado()['usuario']],
        [200, $pedido, ['id' => '7', 'nome' => 'Bruno', 'super' => false, 'corrige' => true, 'hosts' => ['101', '104']]]);
}

// RF-20: encerrar o acesso de outra pessoa é só do Super Admin, também para quem corrige pelo grupo, e nem dizendo que o dono é ele.
foreach (['1', '7', '', 7, ['1']] as $dono) {
    foreach ([false, true] as $corrige) {
        $r = atender(['tipo' => 'fechar_mcp', 'agente' => 'claude', 'dono' => $dono, 'desde' => -1], false, true, true, $corrige);
        check('dono de quem não é Super Admin: 403 sem chamada', [$resumo($r), caminhos()], [$proibido, []]);
    }
}
foreach (['', 'Ana', 7, ['7'], '7 OR 1', "7\n", str_repeat('1', 21)] as $dono) {
    $r = atender(['tipo' => 'fechar_mcp', 'dono' => $dono], true);
    check('dono fora do formato: pedido_invalido sem chamada', [$resumo($r), caminhos()], [$invalido, []]);
}
atender(['tipo' => 'fechar_mcp', 'dono' => null], false, true, true, true);
check('dono nulo é o mesmo que ausente: os da própria pessoa', enviado()['pedido'], ['tipo' => 'fechar_mcp']);
atender(['tipo' => 'abrir_mcp', 'agente' => 'claude', 'dono' => '7'], true);
check('não se abre acesso em nome de outro: "dono" não segue', enviado()['pedido'], ['tipo' => 'abrir_mcp', 'agente' => 'claude']);

// {} vira [] ao passar pelo PHP, e o agente espera um objeto: argumentos vazios não vão.
atender(acao('desfazer', []), true);
check('desfazer sem argumento: vai sem "argumentos"', enviado()['pedido'], ['tipo' => 'acao', 'nome' => 'desfazer']);
atender(acao('propor_correcao', ['ligacao' => LIGACAO, 'a' => null, 'porta_a' => null, 'porta_b' => '']), true);
check('argumento nulo é o mesmo que ausente',        enviado()['pedido']['argumentos'], ['ligacao' => LIGACAO, 'porta_b' => '']);
atender(['tipo' => 'estado', 'desde' => null, 'assunto' => null], true);
check('campo nulo é o mesmo que ausente',            enviado()['pedido'], ['tipo' => 'estado']);

echo "\n  abrir_mcp: o endereço do agente entra em mcp.url\n\n";

$resposta = [200, $estado + ['mcp' => ['token' => 'ficha-de-teste', 'expira_em' => 1798000000]]];
$r = atender(['tipo' => 'abrir_mcp'], true);
check('abrir_mcp soma o endereço que o módulo conhece', $r[1]['mcp'],
    ['token' => 'ficha-de-teste', 'expira_em' => 1798000000, 'url' => AGENTE . '/mcp', 'do_modulo' => true]);
$r = PortaoConversa::atender(['tipo' => 'abrir_mcp'], true, '1', 'Ana', true, true, static fn() => [], $agente, AGENTE . '/');
check('  sem barra dobrada',                         $r[1]['mcp']['url'], AGENTE . '/mcp');
$resposta[1]['mcp']['url'] = 'https://mapa.exemplo/mcp';
$r = atender(['tipo' => 'abrir_mcp'], true);
check('  o que o agente informa (MCP_URL) vence',    $r[1]['mcp'],
    ['token' => 'ficha-de-teste', 'expira_em' => 1798000000, 'url' => 'https://mapa.exemplo/mcp']);
// O endereço e o token entram no comando que a pessoa cola no terminal: fora do formato, não passam.
foreach (['https://mapa.exemplo/;touch X;/mcp', 'https://mapa.exemplo/$(id)', "https://mapa.exemplo/mcp\n", 'mapa.exemplo/mcp', '', 7, null] as $ruim) {
    $resposta[1]['mcp']['url'] = $ruim;
    $r = atender(['tipo' => 'abrir_mcp'], true);
    check('  url do agente que não vale: a do módulo',  [$r[1]['mcp']['url'], $r[1]['mcp']['do_modulo'] ?? null], [AGENTE . '/mcp', true]);
}
unset($resposta[1]['mcp']['url']);
foreach (['$(id)', 'ficha"; id; "', "ficha\n", 'com espaço', '', str_repeat('a', 129), 7, null] as $ruim) {
    $resposta[1]['mcp']['token'] = $ruim;
    $r = atender(['tipo' => 'abrir_mcp'], true);
    check('  token fora do formato: agente_fora, sem ele', [$resumo($r), isset($r[1]['mcp'])], [[200, 'agente_fora'], false]);
}
$resposta[1]['mcp']['token'] = 'ficha-de-teste';
foreach (['de-fora', '', 7, ['claude'], 'CLAUDE'] as $ruim) {
    $r = atender(['tipo' => 'abrir_mcp', 'agente' => $ruim], true);
    check('  agente fora da lista: pedido_invalido',  [$resumo($r), caminhos()], [$invalido, []]);
}
$r = atender(['tipo' => 'estado'], true);
check('  em outro pedido o estado segue como veio',  $r[1]['mcp'], ['token' => 'ficha-de-teste', 'expira_em' => 1798000000]);
$resposta = [200, $estado];
$r = atender(['tipo' => 'abrir_mcp'], true);
check('  sem "mcp" do agente, nada é inventado',     $r, [200, $estado]);

echo "\n  CSRF: sem token válido nada passa\n\n";

$r = atender(['tipo' => 'confirmar'], true, false);
check('Super Admin sem token: pedido_invalido',      $resumo($r), $invalido);
check('  e o agente não é chamado',                  caminhos(), []);
$r = atender(['tipo' => 'estado'], false, false);
check('usuário comum sem token: nada é chamado',     [$resumo($r), caminhos(), $perguntou], [$invalido, [], 0]);
// Sem token, a resposta não diz se o tipo existe ou se o perfil pode.
$r = atender(['tipo' => 'apagar_tudo'], false, false);
check('sem token, tipo desconhecido não vira 403',   $resumo($r), $invalido);

// O token é preso ao nome da action: a view precisa gerar o mesmo que a action confere.
$raiz = dirname(__DIR__);
preg_match('/CCsrfTokenHelper::check\(.*?\'([a-z.]+)\'\)/s', (string) file_get_contents($raiz . '/actions/TopologiaVivaConversa.php'), $confere);
check('action confere o token de topologia.viva.conversa', $confere[1] ?? null, 'topologia.viva.conversa');
$view = (string) file_get_contents($raiz . '/views/topologia.viva.view.php');
check('view gera o token de topologia.viva.conversa', strpos($view, "CCsrfTokenHelper::get('topologia.viva.conversa')") !== false, true);
check('view entrega urls.conversa',                  strpos($view, "['urls']['conversa'] = 'zabbix.php?action=topologia.viva.conversa'") !== false, true);
$manifesto = json_decode((string) file_get_contents($raiz . '/manifest.json'), true);
check('action registrada no manifest',               $manifesto['actions']['topologia.viva.conversa'] ?? null,
    ['class' => 'TopologiaVivaConversa', 'layout' => 'layout.json']);

echo "\n  Lista fechada: tipo, ação, campos e tamanhos\n\n";

foreach (['apagar_tudo', 'ESTADO', 'rodar_comando', ''] as $tipo) {
    $r = atender(['tipo' => $tipo], true);
    check("tipo \"{$tipo}\", Super Admin: 403",        [$resumo($r), caminhos()], [$proibido, []]);
}
foreach (['confirmar', 'PROPOR_CORRECAO', 'rodar_comando'] as $nome) {
    $r = atender(acao($nome, ['ligacao' => LIGACAO]), true);
    check("ação \"{$nome}\", Super Admin: 403",        [$resumo($r), caminhos()], [$proibido, []]);
}

$tortos = [
    'não é objeto'                    => 'estado',
    'null (JSON inválido ou grande)'  => null,
    'vazio'                           => [],
    'tipo que não é texto'            => ['tipo' => ['estado']],
    'desde negativo'                  => ['tipo' => 'estado', 'desde' => -1],
    'desde que não é inteiro'         => ['tipo' => 'estado', 'desde' => '3'],
    'assunto que não é objeto'        => ['tipo' => 'estado', 'assunto' => LIGACAO],
    'assunto com ligação torta'       => ['tipo' => 'estado', 'assunto' => ['ligacao' => 'lig:../../saude']],
    'assunto com host que não é id'   => ['tipo' => 'estado', 'assunto' => ['host' => 'host:101']],
    'assunto com as duas chaves'      => ['tipo' => 'estado', 'assunto' => ['host' => '101', 'ligacao' => LIGACAO]],
    'assunto com chave de fora'       => ['tipo' => 'estado', 'assunto' => ['mapa' => 'todos']],
    'dizer sem texto'                 => ['tipo' => 'dizer'],
    'dizer com texto vazio'           => ['tipo' => 'dizer', 'texto' => ''],
    'dizer com texto longo demais'    => ['tipo' => 'dizer', 'texto' => str_repeat('a', 3001)],
    'dizer com texto que não é UTF-8' => ['tipo' => 'dizer', 'texto' => "\xff\xfe"],
    'dizer com texto que não é texto' => ['tipo' => 'dizer', 'texto' => ['tira']],
    'ação sem nome'                   => ['tipo' => 'acao', 'argumentos' => ['ligacao' => LIGACAO]],
    'argumentos que não são objeto'   => ['tipo' => 'acao', 'nome' => 'desfazer', 'argumentos' => 'tudo'],
    'argumentos em lista'             => ['tipo' => 'acao', 'nome' => 'desfazer', 'argumentos' => [LIGACAO]],
    'argumento fora da lista'         => acao('propor_correcao', ['ligacao' => LIGACAO, 'porta_B' => 'ether5']),
    'argumento de outra ação'         => acao('explicar_ligacao', ['ligacao' => LIGACAO, 'porta_a' => 'ether5']),
    'argumento que não é texto'       => acao('propor_correcao', ['ligacao' => [LIGACAO]]),
    'ligação longa demais'            => acao('propor_correcao', ['ligacao' => LIGACAO . '0']),
    'porta longa demais'              => acao('propor_correcao', ['ligacao' => LIGACAO, 'porta_a' => str_repeat('p', 65)]),
    'host longo demais'               => acao('explicar_ligacao', ['host' => str_repeat('h', 129)]),
    'tipo longo demais'               => acao('definir_tipo', ['ligacao' => LIGACAO, 'tipo' => str_repeat('t', 17)]),
    'tipo que não é texto'            => acao('definir_tipo', ['ligacao' => LIGACAO, 'tipo' => ['gre']]),
    'definir com argumento de outra ação' => acao('definir_tipo', ['ligacao' => LIGACAO, 'tipo' => 'gre', 'camada' => 'fisica']),
    'correção que não é número'       => acao('desfazer', ['correcao' => '12']),
    'correção zero'                   => acao('desfazer', ['correcao' => 0]),
    'confirmar sem a edição do rascunho' => ['tipo' => 'confirmar', 'desde' => 7],
    'edição que não é número'         => ['tipo' => 'confirmar', 'edicao' => '3'],
    'edição negativa'                 => ['tipo' => 'confirmar', 'edicao' => -1],
    'item zero'                       => ['tipo' => 'descartar', 'item' => 0],
    'item que não é número'           => ['tipo' => 'descartar', 'item' => '1'],
];
foreach ($tortos as $caso => $corpo) {
    $r = atender($corpo, true);
    check("{$caso}: pedido_invalido sem chamada",    [$resumo($r), caminhos()], [$invalido, []]);
}

// Os tamanhos contam caracteres, não bytes.
$r = atender(['tipo' => 'dizer', 'texto' => str_repeat('ç', 3000)], true);
check('fala de 3.000 caracteres acentuados passa',   [$r[0], caminhos()], [200, $rota]);
$r = atender(acao('propor_correcao', ['a' => str_repeat('ã', 128), 'b' => 'host:101', 'porta_a' => str_repeat('é', 64)]), true);
check('nome e porta no limite passam',               [$r[0], caminhos()], [200, $rota]);
$r = atender(['tipo' => 'dizer', 'texto' => "primeira linha\nsegunda linha"], true);
check('fala com quebra de linha passa',              enviado()['pedido']['texto'] ?? null, "primeira linha\nsegunda linha");

echo "\n  O campo usuario é do PHP\n\n";

$forjado = ['id' => '1', 'nome' => 'Ana', 'super' => true, 'corrige' => true, 'hosts' => null];
atender(['tipo' => 'estado', 'usuario' => $forjado, 'corrige' => true, 'extra' => 1, 'texto' => 'x', 'item' => 3]);
check('usuario e corrige do navegador são descartados', enviado()['usuario'],
    ['id' => '7', 'nome' => 'Bruno', 'super' => false, 'corrige' => false, 'hosts' => ['101', '104']]);
check('  e o pedido só leva os campos do tipo',      enviado()['pedido'], ['tipo' => 'estado']);
$r = atender(['tipo' => 'confirmar', 'edicao' => 0, 'corrige' => true, 'usuario' => $forjado]);
check('usuario forjado não promove ninguém',         [$resumo($r), caminhos()], [$proibido, []]);
atender(['tipo' => 'correcoes', 'desde' => 3, 'assunto' => ['host' => '101'], 'item' => 2, 'edicao' => 4], true);
check('campo de outro tipo não segue; "desde" vale em todos', enviado()['pedido'], ['tipo' => 'correcoes', 'desde' => 3]);

echo "\n  O nome de exibição vem da sessão do Zabbix\n\n";

check('nome e sobrenome',                            PortaoConversa::nome(['name' => 'Ana', 'surname' => 'do NOC', 'username' => 'ana']), 'Ana do NOC');
check('só o nome',                                   PortaoConversa::nome(['name' => 'Bruno', 'surname' => '', 'username' => 'bruno']), 'Bruno');
check('sem nome, o nome de usuário',                 PortaoConversa::nome(['name' => '', 'surname' => '', 'username' => 'bruno']), 'bruno');
check('sem nada, vazio',                             PortaoConversa::nome(['userid' => '7']), '');
check('em uma linha e sem caractere de controle',    PortaoConversa::nome(['name' => " Ana\x00\n\x1b[31m", 'surname' => "\u{202E}do  NOC\t"]), 'Ana [31m do NOC');
check('até 60 caracteres, contados em caracteres',   PortaoConversa::nome(['name' => str_repeat('ã', 80)]), str_repeat('ã', 60));
check('nome que não é UTF-8 cai no nome de usuário', PortaoConversa::nome(['name' => "\xff\xfe", 'username' => 'ana']), 'ana');
check('campo que não é texto não entra',             PortaoConversa::nome(['name' => ['Ana'], 'surname' => 7, 'username' => 'ana']), 'ana');

echo "\n  Falhas do agente (RF-10 da 003)\n\n";

$r = atender(['tipo' => 'estado'], true, true, false);
check('sem agente configurado: nao_configurado',     $resumo($r), [200, 'nao_configurado']);
$r = atender(['tipo' => 'confirmar'], false, true, false);
check('  mas a recusa do portão vem antes',          $resumo($r), $proibido);

$resposta = [0, null];
check('agente sem resposta: agente_fora',            $resumo(atender(['tipo' => 'estado'], true)), [200, 'agente_fora']);
$resposta = [200, ['erro' => 'x', 'detalhe' => 'http://interno:8090 Traceback']];
$r = atender(['tipo' => 'estado'], true);
check('resposta que não é o estado: agente_fora',    $resumo($r), [200, 'agente_fora']);
check('  e o texto do agente não é repassado',       strpos(json_encode($r), 'interno') !== false, false);
$resposta = [200, [['versao' => 3]]];
check('lista no lugar do estado: agente_fora',       $resumo(atender(['tipo' => 'estado'], true)), [200, 'agente_fora']);
$resposta = [400, ['erro' => 'pedido_invalido', 'detalhe' => 'x']];
$r = atender(['tipo' => 'estado'], true);
check('agente recusa o pedido: pedido_invalido',     $resumo($r), $invalido);
check('  e a frase diz que as versões podem ser diferentes', $r[1]['detalhe'] ?? null, ClienteAgente::RECUSADO);
$resposta = [404, ['erro' => 'nao_encontrado', 'detalhe' => 'x']];
check('agente anterior à 009, sem a rota: nao_encontrado', $resumo(atender(['tipo' => 'estado'], true)), [200, 'nao_encontrado']);
$resposta = [503, ['erro' => 'sem_dados', 'detalhe' => 'x']];
check('agente sem leitura: sem_dados',               $resumo(atender(['tipo' => 'estado'], true)), [200, 'sem_dados']);

echo $failures === 0
    ? "\n  PortaoConversaTest: todas as conferências passaram\n"
    : "\n  PortaoConversaTest: {$failures} falha(s)\n";

exit($failures === 0 ? 0 : 1);
