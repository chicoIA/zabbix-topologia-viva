<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

/**
 * Teste de Actions\TopologiaVivaColeta (feature 004, RF-07).
 *
 * Duas coisas: só Super Admin recebe a escada, e os outros recebem o mesmo
 * nao_encontrado sem que a configuração do agente seja sequer consultada; e o
 * que vem do agente é repassado só com os campos do contrato.
 *
 * Roda sem banco, sessão, Zabbix ou rede: as classes do Zabbix abaixo são
 * dublês com o mínimo que a action usa. Dados fictícios.
 *
 * Uso:  php tests/TopologiaVivaColetaTest.php
 */

class CController {
    public static int $tipo = 1;
    public $resposta;
    protected function getUserType(): int { return self::$tipo; }
    protected function setResponse($resposta): void { $this->resposta = $resposta; }
    protected function disableCsrfValidation(): void {}
}

class CControllerResponseData {
    public function __construct(public array $data) {}
}

class CWebUser {
    public static $data = ['userid' => '1'];
}

class APP {
    public static int $consultas = 0;
    public static function ModuleManager(): object {
        self::$consultas++;
        // Módulo sem configuração do agente.
        return new class {
            public function getModule(string $id): object {
                return new class {
                    public function getConfig(): array { return []; }
                };
            }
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

use Modules\NetworkTopology\Actions\TopologiaVivaColeta;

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

/** Roda a action como um usuário do tipo dado e devolve o JSON da resposta, decodificado. */
function responder(int $tipo): array {
    CController::$tipo = $tipo;
    $acao = new TopologiaVivaColeta();
    (new ReflectionMethod($acao, 'doAction'))->invoke($acao);

    return json_decode($acao->resposta->data['main_block'], true);
}

echo "\n  TopologiaVivaColeta: só Super Admin (RF-07)\n\n";

$comum = responder(USER_TYPE_ZABBIX_USER);
check('usuário comum: nao_encontrado',        $comum['erro'], 'nao_encontrado');
check('admin: a mesma resposta do comum',     responder(USER_TYPE_ZABBIX_ADMIN), $comum);
check('a recusa nem consulta a configuração', APP::$consultas, 0);
check('super sem agente: nao_configurado',    responder(USER_TYPE_SUPER_ADMIN)['erro'], 'nao_configurado');
check('só o super chega à configuração',      APP::$consultas, 1);

echo "\n  TopologiaVivaColeta: repasse do agente\n\n";

$degrau = ['host' => '103', 'nome' => '10.3-SWT-GAMA', 'fabricante' => 'huawei', 'degrau' => 'liberar_mib',
    'motivo' => 'LLDP veio vazio em duas coletas seguidas.', 'template' => null];

check('degrau do contrato passa inteiro',
    TopologiaVivaColeta::repasse(200, ['degraus' => [$degrau]]), ['degraus' => [$degrau]]);
check('campo fora do contrato não passa',
    TopologiaVivaColeta::repasse(200, ['degraus' => [$degrau + ['token' => 'abc'], 'solto']]), ['degraus' => [$degrau]]);
check('escada vazia é sucesso',               TopologiaVivaColeta::repasse(200, ['degraus' => []]), ['degraus' => []]);
check('200 sem a lista: agente_fora',         TopologiaVivaColeta::repasse(200, ['ok' => true])['erro'], 'agente_fora');
check('agente sem a rota: nao_encontrado',    TopologiaVivaColeta::repasse(404, null)['erro'], 'nao_encontrado');
check('agente sem leitura: sem_dados',        TopologiaVivaColeta::repasse(503, null)['erro'], 'sem_dados');
check('sem resposta: agente_fora',            TopologiaVivaColeta::repasse(0, null)['erro'], 'agente_fora');

echo $failures === 0
    ? "\n  TopologiaVivaColetaTest: todas as conferências passaram\n"
    : "\n  TopologiaVivaColetaTest: {$failures} falha(s)\n";

exit($failures === 0 ? 0 : 1);
