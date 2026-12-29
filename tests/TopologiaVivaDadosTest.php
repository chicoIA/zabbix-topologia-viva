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
 * igual ao que não existe, que o mapa de tag abre só com os hosts dele, e que
 * ela pergunta ao Zabbix também pelos hosts que só servem ao filtro: a visão
 * que tem a tag e o host que saiu da leitura.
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

use Modules\TopologiaViva\Actions\TopologiaVivaDados;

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
//
// Há ainda o 103, outra visão do BETA (RD-02: o mesmo IP, medido de outra
// origem). É no cadastro dele que está a tag do mapa "Contrato SIGMA", e quem
// entra no mapa é a visão principal, o 102. E um mapa criado na página com
// ALFA, BETA e o 109, que depois saiu da leitura do agente.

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
        'cobertura' => ['hosts' => 4, 'com_vizinhanca' => 3, 'so_gerencia' => 1],
        'nos' => [$no('101', '10.1-CRS-POP-ALFA') + ['medido_por' => ['id' => 'proxy:1', 'nome' => 'proxy-um', 'estado' => 'queda']],
            $no('102', '10.2-CCR-BETA'), $no('103', '10.2-CCR-BETA--VISTA-SUL'), $no('111', '10.11-SWT-TETA')],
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
        ['id' => 'tag:e440d87e5e8f', 'nome' => 'Contrato SIGMA', 'origem' => 'tag', 'hosts' => ['102'], 'tag_em' => ['102' => ['103']], 'estado' => 'vivo'],
        ['id' => 'manual:3f9a1c0b7e2d', 'nome' => 'Anel até o TETA', 'origem' => 'manual', 'hosts' => ['101', '102', '111'], 'estado' => 'vivo'],
        ['id' => 'manual:aaaaaaaaaaaa', 'nome' => 'ALFA, BETA e o 10.9-RB-IOTA', 'origem' => 'manual', 'hosts' => ['101', '102'], 'ausentes' => ['109'], 'estado' => 'vivo'],
        ['id' => 'ia:0123456789ab', 'nome' => 'Anel ALFA BETA TETA', 'origem' => 'ia', 'hosts' => ['101', '102', '111'], 'estado' => 'vivo'],
        ['id' => 'ia:ba9876543210', 'nome' => 'Par ALFA BETA', 'origem' => 'ia', 'hosts' => ['101', '102'], 'estado' => 'vivo'],
    ]],
    // 018: a posição padrão, igual para todo mapa, com um host que não está em nenhum deles (o 109).
    '/api/v1/posicao' => ['em' => 1766400123, 'nome' => 'Ana', 'lugares' => ['host:101' => [10, 20, 'tag:71ab40637eb6'], 'host:102' => [30, -40, 'manual:3f9a1c0b7e2d'],
        'host:111' => [50, 60], 'host:109' => [70, 80]]],
    '/api/v1/tags' => ['tags' => [['tag' => 'pop', 'valor' => 'Centro', 'hosts' => ['101', '111'], 'extra' => 'x']]],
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

$todos  = ['101', '102', '103', '111'];   // os hosts que o Zabbix tem; o 109 não é mais um deles
$semTeta = ['101', '102'];
// A lista como a página a recebe: o que o agente manda só para o filtro decidir não passa.
$doAgente = array_column(array_map(static function (array $mapa): array {
    return array_diff_key($mapa, ['tag_em' => true, 'ausentes' => true]);
}, $rotas['/api/v1/mapas']['mapas']), null, 'id');
$textos = static function (array $lig): array {
    return array_column($lig['provas'] ?? [], 'texto', 'fonte');
};
$fixos = ['ia' => 'proposta do investigador de IA; o motivo só aparece para o Super Admin', 'mapa' => 'mapa do Zabbix'];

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
check('admin que vê todos os hosts: frase fixa', [count($r['nos'] ?? []), $textos($r['ligacoes'][0] ?? [])], [4, $fixos]);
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
check('Super Admin: a lista do agente, sem o que é só do filtro', $r, ['mapas' => array_values($doAgente)]);
$r = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'mapas']);
check('usuário restrito: um id por mapa, sem o que cita o oculto',
    [array_column($r['mapas'] ?? [], 'id'), tem($r, 'TETA'), tem($r, '111')], [['tag:71ab40637eb6', 'ia:ba9876543210'], false, false]);
check('o mapa de tag fica só com os hosts dele',
    $r['mapas'][0] ?? null, array_replace($rotas['/api/v1/mapas']['mapas'][0], ['hosts' => ['101', '102']]));
check('o aceito com os hosts todos à vista vem como a pessoa deixou',
    $r['mapas'][1] ?? null, $doAgente['ia:ba9876543210']);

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

// ── O que só serve ao filtro: a tag em outra visão e o host fora da leitura ──
// O agente só conhece a rede: quem enxerga o quê é pergunta ao Zabbix, e a action
// tem de fazê-la também pelo 103 (que tem a tag) e pelo 109 (que saiu da leitura).

echo "\n  TopologiaVivaDados: tag em outra visão e host fora da leitura\n\n";

$sigma    = 'tag:e440d87e5e8f';
$guardado = 'manual:aaaaaaaaaaaa';
$abrir    = static function (int $tipo, array $hosts, string $mapa): array {
    $r = pedir($tipo, $hosts, ['recurso' => 'topologia', 'mapa' => $mapa]);
    return isset($r['erro']) ? $r : [$r['mapa'] ?? null, array_column($r['nos'] ?? [], 'id')];
};

// O restrito enxerga o BETA (102) e não a visão dele que tem a tag (103): o valor da tag é o nome do mapa.
$r = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'mapas']);
check('sem enxergar o host que tem a tag: nem o nome do mapa', [tem($r, 'SIGMA'), tem($r, 'e440d87e5e8f')], [false, false]);
check('  e o mapa responde igual ao que não existe', $abrir(USER_TYPE_ZABBIX_USER, $semTeta, $sigma), $inexistente);
$r = pedir(USER_TYPE_ZABBIX_USER, ['101', '102', '103'], ['recurso' => 'mapas']);
check('enxergando a visão que tem a tag: o mapa, com a principal', array_column($r['mapas'] ?? [], null, 'id')[$sigma] ?? null, $doAgente[$sigma]);
check('  e ele abre',                         $abrir(USER_TYPE_ZABBIX_USER, ['101', '102', '103'], $sigma), [$sigma, ['host:101', 'host:102']]);

// O mapa foi criado com o 109, que saiu da leitura. O restrito enxerga os dois hosts que sobraram, e não o 109.
$r = pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'mapas']);
check('sem enxergar o host que saiu da leitura: sem o mapa criado com ele', [tem($r, 'IOTA'), tem($r, 'aaaaaaaaaaaa')], [false, false]);
check('  e o mapa responde igual ao que não existe', $abrir(USER_TYPE_ZABBIX_USER, $semTeta, $guardado), $inexistente);
// Desativado no Zabbix, o 109 continua lá: quem o enxerga via o conjunto inteiro, e segue com o mapa.
$r = pedir(USER_TYPE_ZABBIX_USER, ['101', '102', '109'], ['recurso' => 'mapas']);
check('enxergando o host que saiu da leitura: o mapa, com os que ficaram', array_column($r['mapas'] ?? [], null, 'id')[$guardado] ?? null, $doAgente[$guardado]);
check('  e ele abre',                         $abrir(USER_TYPE_ZABBIX_USER, ['101', '102', '109'], $guardado), [$guardado, ['host:101', 'host:102']]);
// Apagado do Zabbix, o 109 não volta para ninguém: o mapa fica só para o Super Admin, que pode refazê-lo ou apagá-lo.
check('Super Admin abre o mapa do host que não existe mais', $abrir(USER_TYPE_SUPER_ADMIN, $todos, $guardado), [$guardado, ['host:101', 'host:102', 'host:111']]);
check('admin que vê todos os hosts não é Super Admin', $abrir(USER_TYPE_ZABBIX_ADMIN, $todos, $guardado), $inexistente);

echo "\n  TopologiaVivaDados: posição padrão (feature 018, RD-39)\n\n";

$padrao = $rotas['/api/v1/posicao'];
check('Super Admin: o lugar de quem está no mapa, com o bairro e quem salvou', pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'topologia'])['padrao'] ?? null,
    ['em' => $padrao['em'], 'lugares' => array_slice($padrao['lugares'], 0, 3), 'nome' => 'Ana']);
check('usuário restrito: só o do que enxerga, sem o bairro nem o nome', pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'topologia'])['padrao'] ?? null,
    ['em' => $padrao['em'], 'lugares' => ['host:101' => [10, 20], 'host:102' => [30, -40]]]);
$bairros = static fn(array $hosts): array => array_map(static fn($l) => $l[2] ?? null,
    pedir(USER_TYPE_ZABBIX_USER, $hosts, ['recurso' => 'topologia', 'mapa' => 'total'])['padrao']['lugares'] ?? []);
check('no mapa total, o bairro vai só se a pessoa enxerga esse mapa', [$bairros($semTeta), $bairros($todos)],
    [['host:101' => 'tag:71ab40637eb6', 'host:102' => null], ['host:101' => 'tag:71ab40637eb6', 'host:102' => 'manual:3f9a1c0b7e2d', 'host:111' => null]]);
check('admin que vê todos os hosts não é Super Admin', array_keys(pedir(USER_TYPE_ZABBIX_ADMIN, $todos, ['recurso' => 'topologia'])['padrao'] ?? []), ['em', 'lugares']);
check('mapa que ele não vê: igual ao que não existe, sem padrão', pedir(USER_TYPE_ZABBIX_USER, $semTeta, ['recurso' => 'topologia', 'mapa' => 'ia:0123456789ab']), $inexistente);
foreach (['total', 'livre'] as $visao) {
    $r = pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'topologia', 'mapa' => $visao]);
    check("o mapa {$visao} é a rede inteira, com o padrão dele", [count($r['nos'] ?? []), $r['padrao']['em'] ?? null], [4, $padrao['em']]);
}
check('a vizinhança de um host não tem padrão', array_key_exists('padrao', pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'vizinhanca', 'host' => '101'])), false);

echo "\n  TopologiaVivaDados: tags dos hosts (feature 014)\n\n";

check('Super Admin recebe as linhas, só com os campos do contrato', pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'tags']),
    ['tags' => [['tag' => 'pop', 'valor' => 'Centro', 'hosts' => ['101', '111']]]]);
foreach ([USER_TYPE_ZABBIX_USER, USER_TYPE_ZABBIX_ADMIN] as $tipo) {
    check("perfil {$tipo}, mesmo vendo todos os hosts: nao_encontrado", pedir($tipo, $todos, ['recurso' => 'tags']), $inexistente);
}
// O módulo é atualizado antes do agente: até lá a rota não existe, e o agente responde 404.
APP::$config['topologia_viva']['url'] .= '/de-antes';
check('agente de antes da 014: a frase diz o que atualizar', pedir(USER_TYPE_SUPER_ADMIN, $todos, ['recurso' => 'tags']),
    ['erro' => 'pedido_invalido', 'detalhe' => 'O agente é de uma versão anterior à do módulo: atualize o agente.']);
check('  e só o Super Admin a recebe', pedir(USER_TYPE_ZABBIX_ADMIN, $todos, ['recurso' => 'tags']), $inexistente);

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
