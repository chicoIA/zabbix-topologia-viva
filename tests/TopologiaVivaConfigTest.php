<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

/**
 * Teste de Actions\TopologiaVivaConfig (feature 003, RF-09) e da entrada da
 * página (RF-01): o item de menu, o manifest, TopologiaVivaView e a view.
 *
 * RF-09: só Super Admin lê e grava onde o agente mora; o token não volta ao
 * navegador no GET, no teste de conexão nem na recusa; o token guardado não
 * segue para outro endereço; e só é gravado o que passou no teste de conexão.
 * 013, RF-17: a escolha dos grupos que corrigem, no mesmo formulário.
 *
 * Roda sem banco, sessão ou Zabbix: as classes do Zabbix abaixo são dublês com
 * o mínimo que o módulo usa. O agente é o servidor embutido do PHP (php -S) em
 * 127.0.0.1, numa porta livre, só enquanto o teste roda. Dados fictícios.
 *
 * Uso:  php tests/TopologiaVivaConfigTest.php
 */

class CController {
    public static int $tipo = 1;
    public array $entrada = [];
    public $resposta;
    protected function getUserType(): int { return self::$tipo; }
    protected function setResponse($resposta): void { $this->resposta = $resposta; }
    protected function disableCsrfValidation(): void {}
    protected function validateInput(array $regras): bool { return true; }
    protected function hasInput(string $nome): bool { return array_key_exists($nome, $this->entrada); }
    /** Como no Zabbix: sem padrão, o campo que não veio é um aviso do PHP. */
    protected function getInput(string $nome, $padrao = null) { return $padrao === null ? $this->entrada[$nome] : $this->entrada[$nome] ?? $padrao; }
}

class CControllerResponseData {
    public function __construct(public array $data) {}
    public function setTitle(string $titulo): void {}
}

class CControllerResponseFatal {}

class CWebUser {
    public static $data = ['userid' => '1'];
    public static function isGuest() { return false; }
}

class CCsrfTokenHelper {
    public static function get(string $acao): string { return 'csrf-' . $acao; }
    public static function check(string $token, string $acao): bool { return $token === self::get($acao); }
}

class CMenuItem {
    public string $acao = '';
    public function __construct(public string $rotulo) {}
    public function setAction(string $acao): self { $this->acao = $acao; return $this; }
}

class CDiv {
    public function setId(string $id): self { return $this; }
}

class CHtmlPage {
    public function setTitle(string $titulo): self { return $this; }
    public function setDocUrl(string $url): self { return $this; }
    public function addItem($item): self { return $this; }
    public function show(): void { echo '<div id="tv-raiz"></div>'; }
}

class APP {
    /** O module.config, como o ModuleManager o entrega. */
    public static array $config = [];
    /** rótulo do menu => [rótulo do item => action] */
    public static array $menu = [];

    public static function ModuleManager(): object {
        return new class {
            public function getModule(string $id): object {
                return new class {
                    public function getModuleId(): string { return '7'; }
                    public function getConfig(): array { return APP::$config; }
                    public function setConfig(array $config): void { APP::$config = $config; }
                };
            }
        };
    }

    public static function Component(): object {
        return new class {
            private string $menu = '';
            public function get(string $nome): self { return $this; }
            public function findOrAdd(string $rotulo): self { $this->menu = $rotulo; return $this; }
            public function getSubmenu(): self { return $this; }
            public function add(CMenuItem $item): self { APP::$menu[$this->menu][$item->rotulo] = $item->acao; return $this; }
        };
    }
}

class API {
    /** Cada module.config que SharedConfig::write() mandou gravar. */
    public static array $gravado = [];
    /** O que UserGroup.get devolve: false é a falha da API do frontend. */
    public static $grupos = [['usrgrpid' => '9', 'name' => 'Operação'], ['usrgrpid' => '7', 'name' => 'Plantão <b>']];

    public static function UserGroup(): object {
        return new class {
            public function get(array $opcoes) { return API::$grupos; }
        };
    }

    public static function Module(): object {
        return new class {
            public function get(array $opcoes): array { return ['7' => ['config' => APP::$config]]; }
            public function update(array $modulos): bool { API::$gravado[] = $modulos[0]['config']; return true; }
        };
    }
}

class CModuleDeTeste {}
class_alias('CModuleDeTeste', 'Zabbix\Core\CModule');

if (!function_exists('_')) {
    function _(string $texto): string { return $texto; }
}

define('USER_TYPE_ZABBIX_USER', 1);
define('USER_TYPE_ZABBIX_ADMIN', 2);
define('USER_TYPE_SUPER_ADMIN', 3);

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

use Modules\TopologiaViva\Actions\TopologiaVivaConfig;
use Modules\TopologiaViva\Actions\TopologiaVivaView;
use Modules\TopologiaViva\Module;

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

/** Chama um método protegido da action, como o CController do Zabbix faz. */
function chamar(object $acao, string $metodo) {
    return (new ReflectionMethod($acao, $metodo))->invoke($acao);
}

function entra(string $classe, int $tipo): bool {
    CController::$tipo = $tipo;
    return chamar(new $classe(), 'checkPermissions');
}

/** Tudo o que topologia.viva.config já respondeu, em texto: o token não pode estar aqui. */
$cru = '';

/** Um pedido do Super Admin a topologia.viva.config; devolve o JSON da resposta, decodificado. */
function pedir(string $metodo, array $entrada = []): array {
    global $cru;
    CController::$tipo = USER_TYPE_SUPER_ADMIN;
    $_SERVER['REQUEST_METHOD'] = $metodo;

    $acao = new TopologiaVivaConfig();
    $acao->entrada = $entrada;
    if (chamar($acao, 'checkInput')) {
        chamar($acao, 'doAction');
    }
    $cru .= $acao->resposta->data['main_block'] . "\n";

    return json_decode($acao->resposta->data['main_block'], true);
}

/** Os dados que TopologiaVivaView entrega à view para a URL dada. */
function pagina(int $tipo, array $entrada): array {
    CController::$tipo = $tipo;
    $acao = new TopologiaVivaView();
    $acao->entrada = $entrada;
    chamar($acao, 'doAction');

    return $acao->resposta->data;
}

/** [tv-config decodificado, HTML inteiro, tv-config como foi escrito] da view. */
function desenhar(array $data): array {
    ob_start();
    include dirname(__DIR__) . '/views/topologia.viva.view.php';
    $html = (string) ob_get_clean();
    preg_match('#<script type="application/json" id="tv-config">(.*?)</script>#s', $html, $m);

    return [json_decode($m[1] ?? '', true), $html, $m[1] ?? ''];
}

// ── O agente de mentira ──────────────────────────────────────────────────────
// /saude responde sem token e traz um campo a mais, que não pode ser repassado;
// as outras rotas respondem 401 sem o token certo, como o agente de verdade.

const TOKEN = 'token-ficticio-0123456789';

$roteador = (string) tempnam(sys_get_temp_dir(), 'tv-agente-');
file_put_contents($roteador, '<?php
header("Content-Type: application/json");
if (parse_url($_SERVER["REQUEST_URI"], PHP_URL_PATH) === "/saude") {
    echo json_encode(["ok" => true, "idade_s" => 12, "hosts" => 14, "ia" => "nenhum", "token" => "' . TOKEN . '"]);
}
elseif (($_SERVER["HTTP_AUTHORIZATION"] ?? "") !== "Bearer ' . TOKEN . '") {
    http_response_code(401);
    echo json_encode(["erro" => "nao_autorizado"]);
}
else {
    echo json_encode(["mapas" => []]);
}
');

$livre = stream_socket_server('tcp://127.0.0.1:0');
$porta = (int) substr((string) strrchr((string) stream_socket_get_name($livre, false), ':'), 1);
fclose($livre);

$nulo    = ['file', '/dev/null', 'r+'];
$agente  = proc_open([PHP_BINARY, '-S', '127.0.0.1:' . $porta, $roteador], [$nulo, $nulo, $nulo], $canos);
register_shutdown_function(static function () use ($agente, $roteador): void {
    if (is_resource($agente)) {
        proc_terminate($agente);
        proc_close($agente);
    }
    @unlink($roteador);
});

$noAr = false;
for ($vez = 0; $vez < 50 && !$noAr; $vez++) {
    $conexao = @fsockopen('127.0.0.1', $porta, $numero, $motivo, 0.2);
    $noAr    = $conexao !== false;
    $noAr ? fclose($conexao) : usleep(100000);
}

$url  = 'http://127.0.0.1:' . $porta;
$csrf = ['nt_csrf' => CCsrfTokenHelper::get('topologia.viva.config')];

APP::$config = ['topologia_viva' => ['url' => $url, 'token' => TOKEN], 'outra_chave' => ['fica' => true]];

// ── RF-09: quem entra ────────────────────────────────────────────────────────

echo "\n  TopologiaVivaConfig: só Super Admin (RF-09)\n\n";

check('agente de mentira no ar',              $noAr, true);
check('usuário comum não entra',              entra(TopologiaVivaConfig::class, USER_TYPE_ZABBIX_USER), false);
check('admin não entra',                      entra(TopologiaVivaConfig::class, USER_TYPE_ZABBIX_ADMIN), false);
check('Super Admin entra',                    entra(TopologiaVivaConfig::class, USER_TYPE_SUPER_ADMIN), true);

// ── RF-09: o token nunca volta ───────────────────────────────────────────────

echo "\n  TopologiaVivaConfig: leitura\n\n";

$semMarca = [['id' => '9', 'nome' => 'Operação', 'marcado' => false], ['id' => '7', 'nome' => 'Plantão <b>', 'marcado' => false]];
check('GET: a URL, se há token e os grupos, mais nada', pedir('GET'), ['url' => $url, 'tem_token' => true, 'grupos' => $semMarca]);
$guardada    = APP::$config;
APP::$config = ['topologia_viva' => ['url' => 'file:///etc/passwd', 'token' => "com espaço"]];
check('configuração fora do formato vem vazia', pedir('GET'), ['url' => '', 'tem_token' => false, 'grupos' => $semMarca]);
APP::$config = $guardada;

echo "\n  TopologiaVivaConfig: teste de conexão e gravação\n\n";

check('POST sem o token CSRF: pedido_invalido',
    pedir('POST', ['url' => $url, 'token' => TOKEN])['erro'] ?? null, 'pedido_invalido');
check('URL fora do formato: pedido_invalido',
    pedir('POST', $csrf + ['url' => 'file:///etc/passwd', 'token' => TOKEN])['erro'] ?? null, 'pedido_invalido');
// "localhost" é o mesmo agente com outro endereço: se o token guardado fosse
// junto, o teste de conexão passaria.
check('URL nova sem token: o guardado não vai junto',
    pedir('POST', $csrf + ['url' => 'http://localhost:' . $porta, 'token' => '', 'testar' => '1'])['erro'] ?? null, 'pedido_invalido');
check('testar com o token guardado: só os campos de /saude',
    pedir('POST', $csrf + ['url' => $url, 'token' => '', 'testar' => '1']),
    ['ok' => true, 'saude' => ['ok' => true, 'idade_s' => 12, 'hosts' => 14, 'ia' => 'nenhum']]);
check('token que o agente recusa: nao_configurado',
    pedir('POST', $csrf + ['url' => $url, 'token' => 'token-recusado'])['erro'] ?? null, 'nao_configurado');
check('teste e recusa não gravam nada',       API::$gravado, []);
check('token certo: grava',                   pedir('POST', $csrf + ['url' => $url . '/', 'token' => TOKEN])['ok'] ?? null, true);
check('gravou uma vez, só a chave do agente', API::$gravado,
    [['topologia_viva' => ['url' => $url, 'token' => TOKEN, 'grupos' => []], 'outra_chave' => ['fica' => true]]]);

echo "\n  TopologiaVivaConfig: os grupos que corrigem (013, RF-17)\n\n";

/** Os grupos da última gravação. */
$gravados = static fn() => end(API::$gravado)['topologia_viva']['grupos'];
$salvar   = $csrf + ['url' => $url, 'token' => ''];
check('POST com grupos: grava os ids',        [pedir('POST', $salvar + ['grupos' => '9,7'])['ok'] ?? null, $gravados()], [true, ['9', '7']]);
check('GET: os escolhidos vêm marcados',      array_column(pedir('GET')['grupos'], 'marcado', 'id'), ['9' => true, '7' => true]);
check('POST sem o campo mantém os que estão salvos', [pedir('POST', $salvar)['ok'] ?? null, $gravados()], [true, ['9', '7']]);
check('id repetido conta uma vez',            [pedir('POST', $salvar + ['grupos' => '7,7'])['ok'] ?? null, $gravados()], [true, ['7']]);
$antes = count(API::$gravado);
foreach (['7,', ',7', '7;9', 'todos', '-1', '7, 9', "7\n", '7,9 or 1=1', str_repeat('1', 21)] as $torto) {
    check('  grupos fora do formato: pedido_invalido, sem gravar',
        [pedir('POST', $salvar + ['grupos' => $torto])['erro'] ?? null, count(API::$gravado)], ['pedido_invalido', $antes]);
}
check('testar não grava grupos',              [pedir('POST', $salvar + ['grupos' => '9', 'testar' => '1'])['ok'] ?? null, count(API::$gravado)], [true, $antes]);
check('vazio é nenhum',                       [pedir('POST', $salvar + ['grupos' => ''])['ok'] ?? null, $gravados()], [true, []]);
API::$grupos = false;
check('sem a lista de grupos, o GET não a inventa', pedir('GET'), ['url' => $url, 'tem_token' => true]);
API::$grupos = [];
check('nenhuma resposta trouxe token',
    strpos($cru, TOKEN) !== false || strpos($cru, 'token-recusado') !== false, false);

// ── RF-01: menu, manifest e página ───────────────────────────────────────────

echo "\n  Topologia Viva: menu e página (RF-01)\n\n";

(new Module())->init();
check('item de menu em Monitoring',           APP::$menu['Monitoring']['Topologia Viva'] ?? null, 'topologia.viva.view');

$acoes = json_decode((string) file_get_contents(dirname(__DIR__) . '/manifest.json'), true)['actions'];
check('a action do menu abre a página',       $acoes['topologia.viva.view'] ?? null,
    ['class' => 'TopologiaVivaView', 'view' => 'topologia.viva.view', 'layout' => 'layout.htmlpage']);
$json = [];
foreach (['dados', 'config', 'coleta', 'mesa', 'conversa', 'voz'] as $nome) {
    $acao = $acoes['topologia.viva.' . $nome] ?? [];
    $json[$nome] = ($acao['layout'] ?? null) === 'layout.json'
        && is_file(dirname(__DIR__) . '/actions/' . ($acao['class'] ?? '') . '.php');
}
check('as outras actions respondem em JSON',  $json,
    ['dados' => true, 'config' => true, 'coleta' => true, 'mesa' => true, 'conversa' => true, 'voz' => true]);

check('qualquer usuário logado abre a página', entra(TopologiaVivaView::class, USER_TYPE_ZABBIX_USER), true);
check('URL torta abre a visão padrão',
    pagina(USER_TYPE_ZABBIX_USER, ['mapa' => '</script>', 'host' => '1 or 1', 'saltos' => '99']),
    ['mapa' => 'todos', 'host' => '', 'saltos' => 4, 'super' => false]);
check('URL válida passa, e o Super Admin é marcado',
    pagina(USER_TYPE_SUPER_ADMIN, ['mapa' => 'ia:0123456789ab', 'host' => '10683', 'saltos' => '2']),
    ['mapa' => 'ia:0123456789ab', 'host' => '10683', 'saltos' => 2, 'super' => true]);

[$cfg, $html] = desenhar(['mapa' => 'todos', 'host' => '', 'saltos' => 1, 'super' => false]);
check('usuário comum: sem o token CSRF da configuração',
    [$cfg['super'] ?? null, $cfg['csrf'] ?? null],
    [false, ['config' => '', 'mesa' => 'csrf-topologia.viva.mesa', 'conversa' => 'csrf-topologia.viva.conversa', 'voz' => 'csrf-topologia.viva.voz']]);
check('as actions de dados no tv-config', $cfg['urls'] ?? null, [
    'dados'    => 'zabbix.php?action=topologia.viva.dados',
    'config'   => 'zabbix.php?action=topologia.viva.config',
    'coleta'   => 'zabbix.php?action=topologia.viva.coleta',
    'trafego'  => 'zabbix.php?action=topologia.viva.trafego',
    'mesa'     => 'zabbix.php?action=topologia.viva.mesa',
    'conversa' => 'zabbix.php?action=topologia.viva.conversa',
    'voz'      => 'zabbix.php?action=topologia.viva.voz',
]);
check('o #tv-raiz vem antes do tv-config',    strpos($html, 'id="tv-raiz"') < strpos($html, 'id="tv-config"'), true);
[$cfg] = desenhar(['mapa' => 'todos', 'host' => '', 'saltos' => 1, 'super' => true]);
check('Super Admin recebe o token CSRF da configuração', $cfg['csrf']['config'] ?? null, 'csrf-topologia.viva.config');
// A action já valida a URL; a view não depende disso. Nenhum "<" chega cru ao
// tv-config: nem "</script>" fecha a tag, nem "<!--<script>" engole a de fechamento.
$hostil = '</script><!--<script>alert(1)';
[$cfg, $html, $bruto] = desenhar(['mapa' => $hostil, 'host' => '', 'saltos' => 1, 'super' => false]);
check('valor não escapa do tv-config',        [strpos($bruto, '<'), substr_count($html, '</script>'), $cfg['mapa'] ?? null],
    [false, 6, $hostil]);

echo $failures === 0
    ? "\n  TopologiaVivaConfigTest: todas as conferências passaram\n"
    : "\n  TopologiaVivaConfigTest: {$failures} falha(s)\n";

exit($failures === 0 ? 0 : 1);
