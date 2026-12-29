<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

/**
 * Teste de Actions\TopologiaVivaConversa e Actions\TopologiaVivaMesa (features
 * 009 e 006, D-01 e RF-08), de Actions\TopologiaVivaVoz (014, RD-37), que não tem
 * portão à parte, e da chave "criar_mapa" que a view entrega (feature 010, RD-30).
 *
 * As regras de cada portão estão em PortaoConversaTest.php e PortaoMesaTest.php.
 * Aqui fica o que é da action, e que os portões recebem pronto: quem ela diz
 * que é Super Admin (o Admin do Zabbix não é), quem ela diz que corrige pelos
 * grupos da configuração (013, D-24), a lista de hosts de quem não é Super
 * Admin, que é a que a API do Zabbix dá a ele, e o teto do corpo do pedido. Da
 * view, que o botão "Criar mapa" só vai para o Super Admin. E de
 * Actions\TopologiaVivaGuardar (018, RD-39 e RD-40), que também não tem portão.
 *
 * Roda sem banco, sessão ou Zabbix: as classes do Zabbix abaixo são dublês com
 * o mínimo que as actions e a view usam. O agente é o servidor embutido do PHP
 * (php -S) em 127.0.0.1, numa porta livre, só enquanto o teste roda: ele
 * devolve o que recebeu. Dados fictícios.
 *
 * Uso:  php tests/TopologiaVivaPortoesTest.php
 */

class CController {
    public static int $tipo = 1;
    public array $entrada = [];
    public $resposta;
    protected function getUserType(): int { return self::$tipo; }
    protected function setResponse($resposta): void { $this->resposta = $resposta; }
    protected function disableCsrfValidation(): void {}
    protected function validateInput(array $regras): bool { return true; }
    protected function hasInput(string $nome): bool { return isset($this->entrada[$nome]); }
    protected function getInput(string $nome, $padrao = null) { return $this->entrada[$nome] ?? $padrao; }
}

class CControllerResponseData {
    public function __construct(public array $data) {}
}

class CWebUser {
    public static $data = ['userid' => '7', 'name' => 'Ana', 'surname' => '', 'username' => 'ana'];
    public static function isGuest() { return self::$data['username'] == 'guest'; }
}

/** usuário => os grupos dele, como include/perm.inc.php os lê, sem passar pela API. */
$gruposDe = [];
function getUserGroupsByUserId($userId) {
    global $gruposDe;
    return $gruposDe[$userId] ?? [];
}

class CCsrfTokenHelper {
    public static function get(string $acao): string { return 'ficha:' . $acao; }
    public static function check(string $token, string $acao): bool { return $token === 'ficha:' . $acao; }
}

class CDiv {
    public function setId(string $id): self { return $this; }
}

class CHtmlPage {
    public function setTitle(string $titulo): self { return $this; }
    public function setDocUrl(string $url): self { return $this; }
    public function addItem($item): self { return $this; }
    public function show(): void {}
}

class APP {
    public static array $config = [];

    public static function ModuleManager(): object {
        return new class {
            public function getModule(string $id): object {
                return new class {
                    public function getConfig(): array { return APP::$config; }
                };
            }
        };
    }
}

class API {
    /** Os hostids que o usuário da vez enxerga, e o que foi perguntado ao Zabbix. */
    public static array $hosts = [], $perguntas = [];

    public static function Host(): object {
        return new class {
            public function get(array $opcoes): array {
                API::$perguntas[] = $opcoes;
                return array_fill_keys(API::$hosts, ['hostid' => '']);
            }
        };
    }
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

$failures = 0;

// O que o teste imprime espera o fim: com a saída já começada, http_response_code() não muda mais nada no PHP 8.5.
ob_start();

function check(string $what, $got, $want): void {
    global $failures;
    $ok = $got === $want;
    if (!$ok) {
        $failures++;
    }
    printf("  [%s] %-66s got=%-14s want=%s\n",
        $ok ? 'PASS' : 'FAIL', $what,
        json_encode($got, JSON_UNESCAPED_UNICODE), json_encode($want, JSON_UNESCAPED_UNICODE));
}

/** Um pedido a uma das duas actions: [status HTTP, resposta, o que a action perguntou ao Zabbix]. */
function pedir(string $acao, int $tipo, array $hosts, $corpo): array {
    CController::$tipo = $tipo;
    API::$hosts        = $hosts;
    API::$perguntas    = [];
    http_response_code(200);

    $classe = 'Modules\\TopologiaViva\\Actions\\TopologiaViva' . ucfirst($acao);
    $action = new $classe();
    $action->entrada = ['corpo' => is_string($corpo) ? $corpo : json_encode($corpo), 'nt_csrf' => 'ficha:topologia.viva.' . $acao];
    foreach (['checkInput', 'doAction'] as $metodo) {
        if ((new ReflectionMethod($action, $metodo))->invoke($action) === false) {
            break;
        }
    }

    return [http_response_code(), json_decode($action->resposta->data['main_block'], true), API::$perguntas];
}

/** O "usuario" que chegou ao agente, ou null se o pedido não chegou lá. */
function chegou(array $resposta): ?array {
    return $resposta['chegou']['usuario'] ?? $resposta[0]['chegou']['usuario'] ?? null;
}

/** O tv-config que a view entrega a quem abre a página. */
function config(bool $super): array {
    $data = ['super' => $super, 'mapa' => 'todos', 'host' => '', 'saltos' => 1];
    ob_start();
    include dirname(__DIR__) . '/views/topologia.viva.view.php';
    preg_match('#<script type="application/json" id="tv-config">(.*?)</script>#s', (string) ob_get_clean(), $m);

    return json_decode($m[1] ?? 'null', true) ?? [];
}

// ── O agente de mentira ──────────────────────────────────────────────────────
// Devolve o que recebeu: na conversa, dentro de um estado; na mesa, dentro de um
// array, que é a forma da resposta dela. A ligação avulsa, que o portão da mesa
// pede antes de abrir o dossiê do usuário comum, é entre o ALFA e o BETA.

$roteador = (string) tempnam(sys_get_temp_dir(), 'tv-agente-');
file_put_contents($roteador, '<?php
$caminho = parse_url($_SERVER["REQUEST_URI"], PHP_URL_PATH);
$chegou  = ["chegou" => json_decode((string) file_get_contents("php://input"), true)];
header("Content-Type: application/json");
if ($caminho === "/api/v1/conversa") {
    echo json_encode(["versao" => 0, "voz" => "pronta", "mensagens" => [], "rascunho" => [], "marcas" => []] + $chegou);
}
elseif ($caminho === "/api/v1/voz") {
    // A fala de mentira diz a resposta: "status codigo", ou "demora", ou qualquer outra coisa, que é transcrita.
    $fala = (string) base64_decode($chegou["chegou"]["audio"]);
    if ($fala === "demora") {
        usleep(1500000);
    }
    if (preg_match("/^(\\d{3}) (\\w*)$/", $fala, $m)) {
        http_response_code((int) $m[1]);
        echo json_encode(["erro" => $m[2], "detalhe" => "http://203.0.113.9 interno"]);
    }
    else {
        echo json_encode(["texto" => "fala de " . strlen($fala) . " bytes"]);
    }
}
elseif (in_array($caminho, ["/api/v1/posicao", "/api/v1/copia"], true)) {
    // Na 018, o texto da cópia diz a resposta: "status codigo detalhe". O resto volta como chegou.
    if (preg_match("/^(\\d{3}) (\\w*) (.*)$/", (string) ($chegou["chegou"]["copia"] ?? ""), $m)) {
        http_response_code((int) $m[1]);
        echo json_encode(["erro" => $m[2], "detalhe" => $m[3]]);
    }
    else {
        echo json_encode(["rota" => $_SERVER["REQUEST_METHOD"] . " " . $caminho] + $chegou);
    }
}
elseif ($caminho === "/api/v1/a2ui") {
    echo json_encode([$chegou]);
}
else {
    echo json_encode(["id" => "lig:aaaaaaaaaaaa", "a" => "host:101", "b" => "host:102",
        "provas" => [["fonte" => "lldp", "de" => "host:101", "texto" => "ether1: vizinho LLDP"]]]);
}
');

$livre = stream_socket_server('tcp://127.0.0.1:0');
$porta = (int) substr((string) strrchr((string) stream_socket_get_name($livre, false), ':'), 1);
fclose($livre);

$nulo   = ['file', '/dev/null', 'r+'];
$agente = proc_open([PHP_BINARY, '-S', '127.0.0.1:' . $porta, $roteador], [$nulo, $nulo, $nulo], $canos);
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

APP::$config = ['topologia_viva' => ['url' => 'http://127.0.0.1:' . $porta, 'token' => 'token-ficticio-0123456789']];
$_SERVER['REQUEST_METHOD'] = 'POST';

$ana     = ['id' => '7', 'nome' => 'Ana', 'super' => true, 'corrige' => true, 'hosts' => null];
$semLiga = ['nopermissions' => true, 'editable' => true];   // o que desligaria, ou mudaria, a permissão na pergunta
$grande  = json_encode(['tipo' => 'estado', 'abrir' => 'fila', 'sobra' => str_repeat('x', 17000)]);

// ── A conversa (009, D-01; 013, D-24): o Super Admin corrige, e os grupos escolhidos ──

echo "\n  TopologiaVivaConversa: quem é Super Admin, os hosts do comum e o teto do corpo\n\n";

check('agente de mentira no ar',              $noAr, true);

[$st, $r, $perguntas] = pedir('conversa', USER_TYPE_SUPER_ADMIN, [], ['tipo' => 'correcoes']);
check('Super Admin: segue como super, sem lista de hosts', [$st, chegou($r)], [200, $ana]);
check('  e o Zabbix nem é perguntado pelos hosts', $perguntas, []);

// O Admin do Zabbix (tipo 2) enxerga muito, mas para a conversa é usuário comum.
[$st, $r] = pedir('conversa', USER_TYPE_ZABBIX_ADMIN, ['101', '102'], ['tipo' => 'correcoes']);
check('Admin do Zabbix não lista correções, e nada chega ao agente', [$st, $r['erro'] ?? null, chegou($r)], [403, 'proibido', null]);
[$st, $r] = pedir('conversa', USER_TYPE_ZABBIX_ADMIN, ['101', '102'], ['tipo' => 'confirmar', 'edicao' => 0]);
check('Admin do Zabbix não confirma',         [$st, $r['erro'] ?? null, chegou($r)], [403, 'proibido', null]);
[$st, $r, $perguntas] = pedir('conversa', USER_TYPE_ZABBIX_ADMIN, ['101', '102'], ['tipo' => 'estado']);
check('Admin do Zabbix consulta como comum, com os hosts que enxerga', [$st, chegou($r)],
    [200, ['id' => '7', 'nome' => 'Ana', 'super' => false, 'corrige' => false, 'hosts' => ['101', '102']]]);
// A lista é a que a API do Zabbix dá a ESTE usuário: a pergunta não leva opção que desligue a permissão.
check('  a pergunta de hosts não desliga a permissão', array_intersect_key($perguntas[0] ?? $semLiga, $semLiga), []);
[$st, $r] = pedir('conversa', USER_TYPE_ZABBIX_USER, ['101'], ['tipo' => 'estado']);
check('usuário comum: super falso, só os hosts dele', chegou($r), ['id' => '7', 'nome' => 'Ana', 'super' => false, 'corrige' => false, 'hosts' => ['101']]);

// 013, D-24: os grupos que corrigem, na configuração do módulo. [grupos escolhidos, grupos da pessoa, tipo, nome de usuário] => corrige?
$semGrupos = APP::$config;
$porGrupo  = ['id' => '7', 'nome' => 'Ana', 'super' => false, 'corrige' => true, 'hosts' => ['101']];
foreach ([
    'em um dos grupos escolhidos'           => [['7', '9'], ['12', '9'], USER_TYPE_ZABBIX_USER, 'ana', true],
    'Admin do Zabbix em um deles'           => [['9'], ['9'], USER_TYPE_ZABBIX_ADMIN, 'ana', true],
    'fora dos grupos'                       => [['7', '9'], ['12', '79'], USER_TYPE_ZABBIX_USER, 'ana', false],
    'Admin do Zabbix fora dos grupos'       => [['7'], ['12'], USER_TYPE_ZABBIX_ADMIN, 'ana', false],
    'sem grupo nenhum'                      => [['7'], [], USER_TYPE_ZABBIX_USER, 'ana', false],
    'nenhum grupo escolhido'                => [[], ['7'], USER_TYPE_ZABBIX_USER, 'ana', false],
    'configuração de antes dos grupos'      => [null, ['7'], USER_TYPE_ZABBIX_USER, 'ana', false],
    'configuração torta vale como nenhum'   => [['7', 'x'], ['7'], USER_TYPE_ZABBIX_USER, 'ana', false],
    'o convidado no grupo'                  => [['7'], ['7'], USER_TYPE_ZABBIX_USER, 'guest', false],
    'o convidado com papel de Super Admin'  => [['7'], ['7'], USER_TYPE_SUPER_ADMIN, 'guest', false],
] as $caso => [$escolhidos, $dele, $tipo, $usuario, $corrige]) {
    APP::$config = $semGrupos;
    if ($escolhidos !== null) {
        APP::$config['topologia_viva']['grupos'] = $escolhidos;
    }
    $gruposDe = ['7' => $dele, '1' => $escolhidos ?? []];
    CWebUser::$data['username'] = $usuario;
    [$st, $r] = pedir('conversa', $tipo, ['101'], ['tipo' => 'correcoes']);
    check("{$caso}: " . ($corrige ? 'corrige' : 'não corrige'), [$st, chegou($r)], $corrige ? [200, $porGrupo] : [403, null]);
    [$st, $r] = pedir('conversa', $tipo, ['101'], ['tipo' => 'estado']);
    check('  e a consulta leva isso ao agente', chegou($r), array_merge($porGrupo, ['corrige' => $corrige]));
}
// A mesa e o Criar mapa seguem só do Super Admin, com a pessoa no grupo.
APP::$config['topologia_viva']['grupos'] = ['7'];
$gruposDe = ['7' => ['7']];
CWebUser::$data['username'] = 'ana';
foreach ([['abrir' => 'fila'], ['abrir' => 'escada'], ['abrir' => 'mapas'],
        ['mensagem' => ['version' => '1.0', 'action' => ['name' => 'salvar_mapa', 'surfaceId' => 'mesa', 'sourceComponentId' => 'criar_mapa',
            'timestamp' => '2026-12-25T00:00:00.000Z', 'context' => ['nome' => 'Anel ALFA', 'hosts' => ['101']]]]]] as $pedido) {
    [$st, $r] = pedir('mesa', USER_TYPE_ZABBIX_USER, ['101'], $pedido);
    check('quem corrige pelo grupo não abre a mesa nem cria mapa', [$st, chegou($r)], [403, null]);
}
APP::$config = $semGrupos;

// Roadmap da 009, 5.4: o corpo tem até 16 KiB.
[$st, $r] = pedir('conversa', USER_TYPE_SUPER_ADMIN, [], $grande);
check('corpo de mais de 16 KiB: pedido_invalido, sem chegar ao agente', [$r['erro'] ?? null, chegou($r)], ['pedido_invalido', null]);
// 014: a fala mais longa, com 4 bytes por caractere, ainda cabe nele.
[$st, $r] = pedir('conversa', USER_TYPE_SUPER_ADMIN, [], json_encode(['tipo' => 'dizer', 'texto' => str_repeat("\u{1F4E1}", 3000)], JSON_UNESCAPED_UNICODE));
check('fala de 3.000 caracteres de 4 bytes cabe no corpo', chegou($r), $ana);

// ── A voz (014, RD-37): quem está logado e não é convidado ───────────────────

echo "\n  TopologiaVivaVoz: quem fala, o que passa e a frase de cada falha\n\n";

/** Uma fala à action: [status HTTP, resposta]. */
function falar(string $audio, string $ficha = 'ficha:topologia.viva.voz'): array {
    http_response_code(200);
    CController::$tipo = USER_TYPE_ZABBIX_USER;
    $action = new Modules\TopologiaViva\Actions\TopologiaVivaVoz();
    $action->entrada = ['audio' => $audio, 'nt_csrf' => $ficha];
    (new ReflectionMethod($action, 'doAction'))->invoke($action);
    return [http_response_code(), json_decode($action->resposta->data['main_block'], true)];
}

check('usuário comum fala, e o texto volta',  falar(base64_encode('abc')), [200, ['texto' => 'fala de 3 bytes']]);
$dois = 44 + 130 * 32000;   // o WAV de 2 min 10 s
check('a fala mais longa passa',              falar(base64_encode(str_repeat("\x01", $dois))), [200, ['texto' => "fala de {$dois} bytes"]]);
check('maior que isso: diz que é longa',      falar(str_repeat('A', 5600004))[1]['erro'], 'audio_longo');
foreach (['com espaço' => 'YW Jj', 'sem o fim' => 'YWI', 'fora do alfabeto' => 'YW*j', 'da variante de URL' => 'YW-_', 'vazio' => ''] as $caso => $torto) {
    check("base64 {$caso}: pedido_invalido",  falar($torto)[1]['erro'], 'pedido_invalido');
}
[$st, $r] = falar(base64_encode('abc'), 'ficha:topologia.viva.conversa');
check('token CSRF de outra action não serve', [$st, $r['erro'], str_contains($r['detalhe'], 'CSRF')], [200, 'pedido_invalido', true]);
foreach (['503 voz_nenhuma' => 'voz_nenhuma', '503 voz_preparando' => 'voz_preparando', '503 voz_indisponivel' => 'voz_indisponivel',
        '503 voz_ocupada' => 'voz_ocupada', '400 audio_longo' => 'audio_longo', '404 nao_encontrado' => 'voz_nenhuma',
        '400 pedido_invalido' => 'pedido_invalido', '401 nao_autorizado' => 'nao_configurado', '500 outro' => 'agente_fora'] as $diz => $codigo) {
    [$st, $r] = falar(base64_encode($diz));
    check("agente responde {$diz}: {$codigo}, com a frase daqui", [$st, $r['erro'], str_contains($r['detalhe'], '203.0.113.9')], [200, $codigo, false]);
}
CWebUser::$data['username'] = 'guest';
check('o convidado não fala',                 [falar(base64_encode('abc'))[0], falar(base64_encode('abc'))[1]['erro']], [403, 'proibido']);
check('  a página dele não recebe o token',   config(false)['csrf']['voz'] ?? null, '');
check('  e a conversa lhe diz que não há voz', pedir('conversa', USER_TYPE_ZABBIX_USER, ['101'], ['tipo' => 'estado'])[1]['voz'] ?? null, 'nenhuma');
CWebUser::$data['username'] = 'ana';
check('os demais recebem o token e a situação da voz', [config(false)['csrf']['voz'] ?? null, config(false)['urls']['voz'] ?? null,
    pedir('conversa', USER_TYPE_ZABBIX_USER, ['101'], ['tipo' => 'estado'])[1]['voz'] ?? null],
    ['ficha:topologia.viva.voz', 'zabbix.php?action=topologia.viva.voz', 'pronta']);
$demora = ['audio' => base64_encode('demora')];
$direto = Modules\TopologiaViva\Topology\ClienteAgente::daConfig();
check('o tempo limite é de quem pede: com 1 s, desiste', $direto->pedir('/api/v1/voz', [], $demora, 1)[0], 0);
check('  sem dizer, valem os 20 s de sempre', $direto->pedir('/api/v1/voz', [], $demora)[0], 200);

// ── A mesa (006, RF-08; 010, D-04): só o Super Admin decide e cria mapa ──────

echo "\n  TopologiaVivaMesa: quem é Super Admin, os hosts do comum e o teto do corpo\n\n";

$salvar = ['mensagem' => ['version' => '1.0', 'action' => ['name' => 'salvar_mapa', 'surfaceId' => 'mesa',
    'sourceComponentId' => 'criar_mapa', 'timestamp' => '2026-12-25T00:00:00.000Z', 'context' => ['nome' => 'Anel ALFA', 'hosts' => ['101', '102']]]]];
$dossie = ['abrir' => 'dossie', 'alvo' => 'lig:aaaaaaaaaaaa'];

[$st, $r, $perguntas] = pedir('mesa', USER_TYPE_SUPER_ADMIN, [], $salvar);
check('Super Admin cria mapa: segue como super, sem lista de hosts', [$st, chegou($r)], [200, ['id' => '7', 'super' => true, 'hosts' => null]]);
check('  e o Zabbix nem é perguntado pelos hosts', $perguntas, []);
[$st, $r] = pedir('mesa', USER_TYPE_ZABBIX_ADMIN, ['101', '102'], $salvar);
check('Admin do Zabbix não cria mapa, e nada chega ao agente', [$st, $r['erro'] ?? null, chegou($r)], [403, 'proibido', null]);
[$st, $r] = pedir('mesa', USER_TYPE_ZABBIX_ADMIN, ['101', '102'], ['abrir' => 'fila']);
check('Admin do Zabbix não abre a fila',      [$st, $r['erro'] ?? null, chegou($r)], [403, 'proibido', null]);
[$st, $r, $perguntas] = pedir('mesa', USER_TYPE_ZABBIX_ADMIN, ['101', '102'], $dossie);
check('Admin do Zabbix abre dossiê como comum, com os hosts que enxerga', [$st, chegou($r)],
    [200, ['id' => '7', 'super' => false, 'hosts' => ['101', '102']]]);
check('  a pergunta de hosts não desliga a permissão', array_intersect_key($perguntas[0] ?? $semLiga, $semLiga), []);
[$st, $r] = pedir('mesa', USER_TYPE_ZABBIX_USER, ['101'], $dossie);
check('dossiê de ligação com ponta que o comum não enxerga: nao_encontrado', [$r['erro'] ?? null, chegou($r)], ['nao_encontrado', null]);
[$st, $r] = pedir('mesa', USER_TYPE_SUPER_ADMIN, [], json_encode($salvar + ['sobra' => str_repeat('x', 65536)]));
check('corpo de mais de 64 KiB: pedido_invalido, sem chegar ao agente', [$r['erro'] ?? null, chegou($r)], ['pedido_invalido', null]);
// 014: o maior mapa do contrato, com 500 hostids de 20 dígitos e 20 tags de 255 letras de 4 bytes, ainda cabe nele.
$salvar['mensagem']['action']['context'] = ['nome' => 'Anel ALFA',
    'hosts' => array_map(static fn($i) => (string) (10 ** 18 + $i) . '0', range(1, 500)),
    'tags'  => array_map(static fn($i) => ['tag' => str_repeat("\u{1F4E1}", 253) . sprintf('%02d', $i), 'valor' => str_repeat("\u{1F4E1}", 255)], range(1, 20))];
[$st, $r] = pedir('mesa', USER_TYPE_SUPER_ADMIN, [], json_encode($salvar, JSON_UNESCAPED_UNICODE));
check('o maior mapa por tag cabe no corpo',   [$r['erro'] ?? null, chegou($r)['super'] ?? null], [null, true]);

// ── Guardar (018, RD-39 e RD-40): só o Super Admin salva a posição padrão, baixa e restaura ──

echo "\n  TopologiaVivaGuardar: quem pode, o que segue e a frase de cada falha\n\n";

/** Um pedido à action: a resposta, decodificada. */
function guardar(int $tipo, string $metodo, array $entrada = [], string $ficha = 'ficha:topologia.viva.guardar'): array {
    CController::$tipo = $tipo;
    $_SERVER['REQUEST_METHOD'] = $metodo;
    $action = new Modules\TopologiaViva\Actions\TopologiaVivaGuardar();
    $action->entrada = $entrada + ['nt_csrf' => $ficha];
    (new ReflectionMethod($action, 'doAction'))->invoke($action);
    $_SERVER['REQUEST_METHOD'] = 'POST';
    return json_decode($action->resposta->data['main_block'], true);
}

$quem    = ['id' => '7', 'nome' => 'Ana'];
$posicao = ['o_que' => 'posicao', 'corpo' => '{"mapa":"total","lugares":{"host:101":[10,-20,"zabbix:3"]},"usuario":{"id":"1","nome":"Outro"}}'];
$copia   = ['o_que' => 'copia', 'corpo' => '{"tabelas":{"posicao":[{"lugares":{}}]}}'];
check('baixar: a cópia como o agente a deu',  guardar(USER_TYPE_SUPER_ADMIN, 'GET')['rota'] ?? null, 'GET /api/v1/copia');
check('salvar: quem é vem do Zabbix, e não do corpo', guardar(USER_TYPE_SUPER_ADMIN, 'POST', $posicao),
    ['rota' => 'POST /api/v1/posicao', 'chegou' => ['usuario' => $quem, 'mapa' => 'total', 'lugares' => ['host:101' => [10, -20, 'zabbix:3']]]]);
check('tirar o padrão: lugares nulo segue nulo', array_key_exists('lugares', guardar(USER_TYPE_SUPER_ADMIN, 'POST',
    ['o_que' => 'posicao', 'corpo' => '{"mapa":"total","lugares":null}'])['chegou'] ?? []), true);
check('restaurar sem confirmar: o texto segue sem ser mexido', guardar(USER_TYPE_SUPER_ADMIN, 'POST', $copia)['chegou'] ?? null,
    ['usuario' => $quem, 'copia' => $copia['corpo'], 'confirmar' => false]);
check('  e confirmado, segue o confirmar',    guardar(USER_TYPE_SUPER_ADMIN, 'POST', $copia + ['confirmar' => '1'])['chegou']['confirmar'] ?? null, true);
foreach ([USER_TYPE_ZABBIX_USER, USER_TYPE_ZABBIX_ADMIN] as $tipo) {
    check("perfil {$tipo}: nao_encontrado em tudo", array_column([guardar($tipo, 'GET'), guardar($tipo, 'POST', $posicao), guardar($tipo, 'POST', $copia)], 'erro'),
        ['nao_encontrado', 'nao_encontrado', 'nao_encontrado']);
}
check('token CSRF de outra action não serve', str_contains(guardar(USER_TYPE_SUPER_ADMIN, 'POST', $posicao, 'ficha:topologia.viva.mesa')['detalhe'] ?? '', 'CSRF'), true);
foreach (['não é JSON' => '{', 'sem o mapa' => '{"lugares":{}}', 'sem os lugares' => '{"mapa":"total"}'] as $caso => $torto) {
    check("posição {$caso}: pedido_invalido, sem chegar ao agente", guardar(USER_TYPE_SUPER_ADMIN, 'POST', ['o_que' => 'posicao', 'corpo' => $torto])['erro'] ?? null, 'pedido_invalido');
}
check('arquivo de mais de 12 MB: nem chega ao agente', guardar(USER_TYPE_SUPER_ADMIN, 'POST', ['o_que' => 'copia', 'corpo' => str_repeat('x', 12582913)])['detalhe'] ?? null,
    'O arquivo passa de 12 MB. Nada foi mudado.');
foreach (['400 copia_recusada A frase do agente.' => 'A frase do agente.', '404 nao_encontrado rota desconhecida' => 'O agente é de uma versão anterior à do módulo: atualize o agente.',
        '400 pedido_invalido interno' => Modules\TopologiaViva\Topology\ClienteAgente::RECUSADO, '500 erro_interno interno' => 'O agente não respondeu.'] as $diz => $frase) {
    check('agente responde ' . substr($diz, 0, 18) . ': a frase certa', guardar(USER_TYPE_SUPER_ADMIN, 'POST', ['o_que' => 'copia', 'corpo' => $diz])['detalhe'] ?? null, $frase);
}

// ── A view (010, RD-30): o botão "Criar mapa" só para o Super Admin ──────────

echo "\n  topologia.viva.view: o tv-config\n\n";

$doSuper = config(true);
$doComum = config(false);
check('Super Admin recebe criar_mapa e o token da configuração', [$doSuper['criar_mapa'] ?? null, $doSuper['csrf']['config'] ?? null],
    [true, 'ficha:topologia.viva.config']);
check('os demais não: nem criar_mapa, nem o token da configuração', [$doComum['criar_mapa'] ?? null, $doComum['csrf']['config'] ?? null], [false, '']);
check('mesa e conversa vão para todos, com o token de cada uma', [$doComum['urls']['mesa'] ?? null, $doComum['csrf']['mesa'] ?? null,
    $doComum['urls']['conversa'] ?? null, $doComum['csrf']['conversa'] ?? null],
    ['zabbix.php?action=topologia.viva.mesa', 'ficha:topologia.viva.mesa', 'zabbix.php?action=topologia.viva.conversa', 'ficha:topologia.viva.conversa']);
check('018: guardar só vai para o Super Admin', [$doSuper['urls']['guardar'] ?? null, $doSuper['csrf']['guardar'] ?? null, $doComum['urls']['guardar'] ?? null, $doComum['csrf']['guardar'] ?? null],
    ['zabbix.php?action=topologia.viva.guardar', 'ficha:topologia.viva.guardar', null, null]);
check('as chaves do tv-config', array_keys($doSuper),
    ['urls', 'csrf', 'super', 'mapa', 'host', 'saltos', 'intervalo_s', 'velho_s', 'criar_mapa']);

echo $failures === 0
    ? "\n  TopologiaVivaPortoesTest: todas as conferências passaram\n"
    : "\n  TopologiaVivaPortoesTest: {$failures} falha(s)\n";

exit($failures === 0 ? 0 : 1);
