<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

/**
 * Teste de Actions\TopologiaVivaDados (feature 003, RF-02; feature 006, RF-05 e
 * RF-08; RD-30): o caminho inteiro, do agente à resposta, para três perfis.
 *
 * As regras do filtro estão em FiltroPermissaoTest.php. Aqui fica o que é da
 * action: quem ela diz ao filtro que é Super Admin (só ele lê o motivo da IA e
 * o nome do sysmap), que o mapa que o usuário não recebe em "mapas" responde
 * igual ao que não existe, e que o mapa de tag abre só com os hosts dele.
 *
 * Roda sem banco, sessão ou Zabbix: as classes do Zabbix abaixo são dublês com
 * o mínimo que a action usa. O agente é o servidor embutido do PHP (php -S) em
 * 127.0.0.1, numa porta livre, só enquanto o teste roda. Dados fictícios.
 *
 * Uso:  php tests/TopologiaVivaDadosTest.php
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
    public static $data = ['userid' => '1'];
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
    /** Os hostids e os proxyids que o usuário da vez enxerga. */
    public static array $hosts = [], $proxies = ['1' => ['proxyid' => '1']];

    public static function Proxy(): object {
        return new class {
            public function get(array $opcoes): array { return API::$proxies; }
        };
    }

    public static function Host(): object {
        return new class {
            public function get(array $opcoes): array {
                $vistos = [];
                foreach (array_intersect($opcoes['hostids'], API::$hosts) as $hostid) {
                    $vistos[$hostid] = ['hostid' => $hostid];
                }
                return $vistos;
            }
        };
    }

    public static function Map(): object {
        return new class {
            public function get(array $opcoes): array { return []; }
        };
    }
}

define('USER_TYPE_ZABBIX_USER', 1);
define('USER_TYPE_ZABBIX_ADMIN', 2);
define('USER_TYPE_SUPER_ADMIN', 3);

spl_autoload_register(static function (string $class): void {
    $prefix = 'Modules\\NetworkTopology\\';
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

use Modules\NetworkTopology\Actions\TopologiaVivaDados;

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

/** Um pedido a topologia.viva.dados; devolve o JSON da resposta, decodificado. */
function pedir(int $tipo, array $hosts, array $entrada): array {
    CController::$tipo = $tipo;
    API::$hosts        = $hosts;

    $acao = new TopologiaVivaDados();
    $acao->entrada = $entrada;
    foreach (['checkInput', 'doAction'] as $metodo) {
        if ((new ReflectionMethod($acao, $metodo))->invoke($acao) === false) {
            break;
        }
    }

    return json_decode($acao->resposta->data['main_block'], true);
}

function tem(array $resposta, string $texto): bool {
    return strpos((string) json_encode($resposta, JSON_UNESCAPED_UNICODE), $texto) !== false;
}

// ── O agente de mentira ──────────────────────────────────────────────────────
// Três hosts em linha, ALFA – BETA – TETA. A ligação ALFA–BETA traz o motivo da
// IA e o nome de um sysmap, e os dois citam o TETA. Os mapas: um que a tag
// tv:mapa dos três hosts pede, um criado na página com os três, e dois aceitos
// na mesa, um com os três hosts e outro só com ALFA e BETA.

$no = static function (string $hostid, string $nome): array {
    return ['id' => 'host:' . $hostid, 'tipo' => 'host', 'nome' => $nome, 'estado' => 'vivo', 'portas' => []];
};
$ligacao = static function (string $id, string $a, string $b, array $provas): array {
    return ['id' => $id, 'a' => 'host:' . $a, 'b' => 'host:' . $b, 'porta_a' => null, 'porta_b' => null,
        'camada' => 'fisica', 'transporte' => [], 'estado' => 'vivo', 'confianca' => 60, 'veredito' => 'provavel',
        'conflito' => false, 'provas' => $provas];
};

const MOTIVO = 'proposta da IA: mesmo padrão do enlace do 10.11-SWT-TETA (cita "PTP-BETA")';
const SYSMAP = 'mapa do Zabbix "CLIENTE-FICTICIO - anel do 10.11-SWT-TETA"';

$rotas = [
    '/api/v1/topologia' => [
        'versao' => 1, 'gerado_em' => 1766400000, 'mapa' => 'todos',
        'cobertura' => ['hosts' => 3, 'com_vizinhanca' => 3, 'so_gerencia' => 0],
        'nos' => [$no('101', '10.1-CRS-POP-ALFA') + ['medido_por' => ['id' => 'proxy:1', 'nome' => 'proxy-um', 'estado' => 'queda']],
            $no('102', '10.2-CCR-BETA'), $no('111', '10.11-SWT-TETA')],
        'ligacoes' => [
            $ligacao('lig:aaaaaaaaaaaa', '101', '102', [
                ['fonte' => 'ia', 'de' => 'host:101', 'texto' => MOTIVO],
                ['fonte' => 'mapa', 'de' => 'host:101', 'texto' => SYSMAP],
            ]),
            $ligacao('lig:bbbbbbbbbbbb', '102', '111', [
                ['fonte' => 'lldp', 'de' => 'host:102', 'texto' => 'ether2: vizinho LLDP "10.11-SWT-TETA"'],
            ]),
        ],
    ],
    '/api/v1/mapas' => ['mapas' => [
        ['id' => 'tag:71ab40637eb6', 'nome' => 'Anel ALFA', 'origem' => 'tag', 'hosts' => ['101', '102', '111'], 'estado' => 'vivo'],
        ['id' => 'manual:3f9a1c0b7e2d', 'nome' => 'Anel até o TETA', 'origem' => 'manual', 'hosts' => ['101', '102', '111'], 'estado' => 'vivo'],
        ['id' => 'ia:0123456789ab', 'nome' => 'Anel ALFA BETA TETA', 'origem' => 'ia', 'hosts' => ['101', '102', '111'], 'estado' => 'vivo'],
        ['id' => 'ia:ba9876543210', 'nome' => 'Par ALFA BETA', 'origem' => 'ia', 'hosts' => ['101', '102'], 'estado' => 'vivo'],
    ]],
];

$roteador = (string) tempnam(sys_get_temp_dir(), 'tv-agente-');
file_put_contents($roteador, '<?php
$rotas = ' . var_export($rotas, true) . ';
$corpo = $rotas[parse_url($_SERVER["REQUEST_URI"], PHP_URL_PATH)] ?? null;
header("Content-Type: application/json");
if ($corpo === null) {
    http_response_code(404);
}
echo json_encode($corpo ?? ["erro" => "nao_encontrado"]);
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

$todos  = ['101', '102', '111'];
$semTeta = ['101', '102'];
$textos = static function (array $lig): array {
    return array_column($lig['provas'] ?? [], 'texto', 'fonte');
};
$fixos = ['ia' => 'proposta do investigador de IA; o motivo aparece para quem decide', 'mapa' => 'mapa do Zabbix'];

// ── Texto livre de prova: só o Super Admin lê ────────────────────────────────

echo "\n  TopologiaVivaDados: texto livre de prova\n\n";

check('agente de mentira no ar',              $noAr, true);

$r = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'topologia']);
check('usuário restrito: nada cita o host oculto', [count($r['nos'] ?? []), tem($r, 'TETA'), tem($r, 'host:111')], [2, false, false]);
check('usuário restrito: as provas ficam, com a frase fixa', $textos($r['ligacoes'][0] ?? []), $fixos);
$r = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'ligacao', 'id' => 'lig:aaaaaaaaaaaa']);
check('usuário restrito, ligação avulsa',     [$textos($r), tem($r, 'TETA')], [$fixos, false]);
$r = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'vizinhanca', 'host' => '101', 'saltos' => '2']);
check('usuário restrito, vizinhança',         [count($r['nos'] ?? []), tem($r, 'TETA')], [2, false]);
// Ver todos os hosts não faz do admin quem decide, nem dono do sysmap.
$r = pedir(USER_TYPE_ZABBIX_ADMIN, $todos, ['recurso' => 'topologia']);
check('admin que vê os três hosts: frase fixa', [count($r['nos'] ?? []), $textos($r['ligacoes'][0] ?? [])], [3, $fixos]);
$r = pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'topologia']);
check('Super Admin lê o texto do agente',     $textos($r['ligacoes'][0] ?? []), ['ia' => MOTIVO, 'mapa' => SYSMAP]);
$r = pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'ligacao', 'id' => 'lig:aaaaaaaaaaaa']);
check('Super Admin, ligação avulsa',          $textos($r), ['ia' => MOTIVO, 'mapa' => SYSMAP]);

// ── Proxy: no Zabbix 8.0 o usuário pode não ter acesso a ele ─────────────────

echo "\n  TopologiaVivaDados: nome de proxy\n\n";

$medidoPor = static function (int $tipo, array $proxies): array {
    API::$proxies = $proxies;
    $r = pedir($tipo, ['101', '102'], ['recurso' => 'topologia']);
    API::$proxies = ['1' => ['proxyid' => '1']];
    return $r['nos'][0]['medido_por'] ?? [];
};
check('usuário com acesso lê o nome',         $medidoPor(USER_TYPE_ZABBIX_USER, ['1' => ['proxyid' => '1']])['nome'] ?? null, 'proxy-um');
check('sem acesso: frase fixa, e o estado fica', $medidoPor(USER_TYPE_ZABBIX_USER, []), ['id' => 'proxy:1', 'nome' => 'proxy sem acesso', 'estado' => 'queda']);
check('Super Admin lê sempre',                $medidoPor(USER_TYPE_SUPER_ADMIN, [])['nome'] ?? null, 'proxy-um');

// ── Mapas: de tag, criado na página e aceito na mesa (RD-30; 006, RF-05) ─────

echo "\n  TopologiaVivaDados: mapas\n\n";

$r = pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'mapas']);
check('Super Admin: a lista do agente',       $r, $rotas['/api/v1/mapas']);
$r = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'mapas']);
check('usuário restrito: um id por mapa, sem o que cita o oculto',
    [array_column($r['mapas'] ?? [], 'id'), tem($r, 'TETA'), tem($r, '111')], [['tag:71ab40637eb6', 'ia:ba9876543210'], false, false]);
check('o mapa de tag fica só com os hosts dele',
    $r['mapas'][0] ?? null, array_replace($rotas['/api/v1/mapas']['mapas'][0], ['hosts' => ['101', '102']]));
check('o aceito com os hosts todos à vista vem como a pessoa deixou',
    $r['mapas'][1] ?? null, $rotas['/api/v1/mapas']['mapas'][3]);

$r = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'topologia', 'mapa' => 'tag:71ab40637eb6']);
check('o mapa de tag abre só com os hosts dele', [$r['mapa'] ?? null, array_column($r['nos'] ?? [], 'id'), tem($r, 'TETA')],
    ['tag:71ab40637eb6', ['host:101', 'host:102'], false]);
$inexistente = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'topologia', 'mapa' => 'ia:ffffffffffff']);
check('mapa que não existe: nao_encontrado',  $inexistente['erro'] ?? null, 'nao_encontrado');
foreach (['manual:3f9a1c0b7e2d' => 'criado na página', 'ia:0123456789ab' => 'aceito na mesa'] as $id => $qual) {
    check("mapa {$qual} que perdeu host: igual ao que não existe",
        pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'topologia', 'mapa' => $id]), $inexistente);
    $r = pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'topologia', 'mapa' => $id]);
    check("Super Admin abre o mapa {$qual} inteiro", [$r['mapa'] ?? null, count($r['nos'] ?? [])], [$id, 3]);
}
$r = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'topologia', 'mapa' => 'ia:ba9876543210']);
check('mapa aceito visível: abre com os hosts dele', [$r['mapa'] ?? null, array_column($r['nos'] ?? [], 'id'), tem($r, 'TETA')],
    ['ia:ba9876543210', ['host:101', 'host:102'], false]);
// Mapa automático não existe mais (RD-30): o id dele responde como qualquer outro que não existe.
check('mapa automático: nao_encontrado, até para o Super Admin',
    pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'topologia', 'mapa' => 'auto:101']), $inexistente);

echo "\n  TopologiaVivaDados: pedido\n\n";

check('id de ligação fora do formato: pedido_invalido',
    pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'ligacao', 'id' => 'lig:xyz'])['erro'] ?? null, 'pedido_invalido');
check('ligação com ponta oculta = ligação que não existe',
    pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'ligacao', 'id' => 'lig:bbbbbbbbbbbb']),
    pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'ligacao', 'id' => 'lig:cccccccccccc']));

echo $failures === 0
    ? "\n  TopologiaVivaDadosTest: todas as conferências passaram\n"
    : "\n  TopologiaVivaDadosTest: {$failures} falha(s)\n";

exit($failures === 0 ? 0 : 1);
