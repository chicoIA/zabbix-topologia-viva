<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

/**
 * Teste de Topology\FiltroPermissao (feature 003, RF-02) e das partes puras de
 * Topology\ClienteAgente (RF-09, RF-10).
 *
 * O agente não conhece permissão de usuário: este filtro é o único ponto em que
 * a resposta dele é recortada ao que o usuário enxerga. O que escapar daqui vai
 * no JSON, mesmo que a tela não desenhe. Por isso os casos conferem o TEXTO da
 * resposta: nome, id e contagem do que o usuário não vê não podem aparecer.
 *
 * Roda sem banco, sessão ou Zabbix. A base é agente/tests/fixtures/gabarito.json
 * (dados fictícios); as ligações dele trazem "fontes", aqui viram "provas".
 *
 * Uso:  php tests/FiltroPermissaoTest.php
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
use Modules\TopologiaViva\Topology\FiltroPermissao;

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

// ── Resposta de exemplo, montada do gabarito ─────────────────────────────────

$gabarito = json_decode((string) file_get_contents(
    dirname(__DIR__) . '/agente/tests/fixtures/gabarito.json'), true);

$nomes = [
    'host:101' => '10.1-CRS-POP-ALFA', 'host:104' => '10.4-SWT-DELTA', 'host:109' => 'SITE-INSTITUCIONAL',
    'host:110' => '10.10-OLT-KSI', 'host:111' => '10.11-SWT-TETA', 'host:112' => '10.12-RB-KAPA',
    'host:114' => '10.14-RB-LAMBDA', 'proxy:1' => 'proxy-um', 'proxy:2' => 'proxy-dois',
    'segmento:101:sfp-sfpplus1' => 'Segmento em sfp-sfpplus1',
];

$nos = [];
foreach ($gabarito['estado_nos'] as $id => $estado) {
    $no = [
        'id'     => $id,
        'tipo'   => explode(':', $id)[0],
        'nome'   => $nomes[$id] ?? 'NO-' . $id,
        'estado' => $estado,
        'portas' => [],
    ];
    if (isset($gabarito['segmentos'][$id])) {
        $no += $gabarito['segmentos'][$id];   // nao_monitorados
    }
    $nos[] = $no;
}

$ligacoes = [];
foreach ($gabarito['ligacoes'] as $lig) {
    $lig['provas'] = array_map(static function (string $fonte) use ($lig): array {
        return ['fonte' => $fonte, 'de' => $lig['a'], 'texto' => 'prova de ' . $fonte];
    }, $lig['fontes']);
    unset($lig['fontes']);
    $ligacoes[] = $lig;
}

$topo = [
    'versao'    => 1,
    'gerado_em' => 1766400000,
    'mapa'      => 'todos',
    'cobertura' => $gabarito['cobertura'],
    'nos'       => $nos,
    'ligacoes'  => $ligacoes,
];

/** Conjunto de hostids visíveis, no formato de API::Host()->get() com preservekeys. */
function menos(string ...$ocultos): array {
    $v = [];
    foreach (range(101, 114) as $h) {
        if (!in_array((string) $h, $ocultos, true)) {
            $v[(string) $h] = ['hostid' => (string) $h];
        }
    }
    return $v;
}

function ids(array $itens): array {
    $ids = array_column($itens, 'id');
    sort($ids);
    return $ids;
}

function tem(array $resposta, string $texto): bool {
    return strpos((string) json_encode($resposta, JSON_UNESCAPED_UNICODE), $texto) !== false;
}

// ── Quem vê tudo recebe tudo ─────────────────────────────────────────────────

echo "\n  FiltroPermissao: usuário que vê os 14 hosts\n\n";

$r = FiltroPermissao::topologia($topo, menos());
check('nenhum nó sai',                       count($r['nos']), 17);
check('nenhuma ligação sai',                 count($r['ligacoes']), 11);
check('a conta da cobertura é a do agente',  $r['cobertura'], $gabarito['cobertura']);
check('versão, hora e mapa passam',          [$r['versao'], $r['gerado_em'], $r['mapa']], [1, 1766400000, 'todos']);
check('nao_monitorados continua contagem',
    array_column($r['nos'], 'nao_monitorados', 'id')['segmento:101:sfp-sfpplus1'] ?? null, 2);

// ── Cenário "permissão parcial" da spec: o usuário não enxerga TETA ──────────

echo "\n  FiltroPermissao: host oculto (TETA, host 111)\n\n";

$r = FiltroPermissao::topologia($topo, menos('111'));
check('o nó some',                           in_array('host:111', ids($r['nos']), true), false);
check('as duas linhas dele somem',           count($r['ligacoes']), 9);
check('o id não aparece em lugar nenhum',    tem($r, 'host:111'), false);
check('o nome não aparece em lugar nenhum',  tem($r, 'TETA'), false);
// KAPA (112) só tinha ligação com TETA. Continua no mapa, sem linha: a de
// gerência não é inventada aqui, porque o PHP não calcula topologia. É um limite
// conhecido: host solto diz que há vizinho oculto, e só o agente pode fechar isso.
check('o vizinho visível fica',              in_array('host:112', ids($r['nos']), true), true);
// Cobertura refeita sobre o que sobrou (D-04): repassar "14" contaria o host
// oculto. so_gerencia = hosts sem vizinhança VISÍVEL, para a soma fechar.
check('cobertura recalculada',               $r['cobertura'],
    ['hosts' => 13, 'com_vizinhanca' => 10, 'so_gerencia' => 3]);

// Conflito (RD-17): a porta gigabit-ethernet-1/1/5 de DELTA aponta para TETA e
// para IOTA. Sem TETA sobra uma linha só naquela porta; a marca de conflito e os
// 20 pontos a menos (RD-15) diriam que há ali outro host.
$iota = array_column($r['ligacoes'], null, 'id')['lig:ca6ca71d72ed'];
check('conflito some com a outra ligação',   [$iota['conflito'], $iota['confianca'], $iota['veredito']], [false, 65, 'provavel']);
$iota = array_column(FiltroPermissao::topologia($topo, menos())['ligacoes'], null, 'id')['lig:ca6ca71d72ed'];
check('vendo as duas, o conflito fica',      [$iota['conflito'], $iota['confianca'], $iota['veredito']], [true, 45, 'presumida']);
$manual = $topo;
$manual['ligacoes'][8]['confianca'] = 100;   // "manual" é sempre 100 e não perdeu os 20 pontos
$iota = array_column(FiltroPermissao::topologia($manual, menos('111'))['ligacoes'], null, 'id')['lig:ca6ca71d72ed'];
check('ligação manual continua com 100',     [$iota['conflito'], $iota['confianca']], [false, 100]);

// Prova fornecida por host oculto sai; ligação que fica sem prova sai junto:
// tudo o que se sabe dela veio de onde o usuário não enxerga.
$comProva = $topo;
$comProva['ligacoes'][0]['provas'][] = ['fonte' => 'descricao', 'de' => 'host:111', 'texto' => 'porta cita TETA'];
$r = FiltroPermissao::topologia($comProva, menos('111'));
check('prova vinda de host oculto sai',      [count($r['ligacoes'][0]['provas']), tem($r, 'TETA')], [2, false]);
$comProva['ligacoes'][0]['provas'] = [['fonte' => 'ia', 'de' => 'host:111', 'texto' => 'x']];
$r = FiltroPermissao::topologia($comProva, menos('111'));
check('ligação só com prova oculta sai',     in_array($topo['ligacoes'][0]['id'], ids($r['ligacoes']), true), false);

// ── Segmento (RD-18) ─────────────────────────────────────────────────────────
// O id do segmento carrega o hostid e a porta do dono, e nao_monitorados conta
// o que o dono anuncia. Dono oculto: o segmento some inteiro.

echo "\n  FiltroPermissao: segmento\n\n";

$r = FiltroPermissao::topologia($topo, menos('101'));
check('dono oculto: o segmento some',        tem($r, 'segmento:101'), false);
check('dono oculto: a contagem some',        tem($r, 'nao_monitorados'), false);
check('dono oculto: a porta dele some',      tem($r, 'sfp-sfpplus1'), false);
check('quem pendia do segmento fica',        in_array('host:114', ids($r['nos']), true), true);

$r = FiltroPermissao::topologia($topo, menos('114'));
check('dono visível: o segmento fica',       in_array('segmento:101:sfp-sfpplus1', ids($r['nos']), true), true);
check('a linha do host oculto some',         tem($r, 'host:114'), false);
// A prova do segmento diz quantos vizinhos LLDP a porta tem, e o texto é do
// agente (provas.py). Com nao_monitorados 2 e nenhum host à vista, "3 vizinhos"
// contaria um host oculto. Para este usuário ele é um vizinho fora do Zabbix.
$comTexto = $topo;
$comTexto['ligacoes'][1]['provas'][0]['texto'] = 'sfp-sfpplus1: 3 vizinhos LLDP na mesma porta';
$r = FiltroPermissao::topologia($comTexto, menos('114'));
$segmento = array_column($r['nos'], null, 'id')['segmento:101:sfp-sfpplus1'];
$aVista   = count(array_filter($r['ligacoes'], static function (array $l): bool {
    return $l['b'] === 'segmento:101:sfp-sfpplus1' && $l['a'] !== 'host:101';
}));
check('host oculto do segmento vira não monitorado', $segmento['nao_monitorados'], 3);
check('a contagem da prova não deixa sobra',  3 - $segmento['nao_monitorados'] - $aVista, 0);
$r = FiltroPermissao::topologia($comTexto, menos());
check('vendo tudo, a contagem é a do agente', array_column($r['nos'], 'nao_monitorados', 'id')['segmento:101:sfp-sfpplus1'], 2);
// Só o vizinho anunciado por LLDP entra na conta: é dele que o texto fala.
$semLldp = $comTexto;
$semLldp['ligacoes'][2]['provas'][0]['fonte'] = 'descricao';
$r = FiltroPermissao::topologia($semLldp, menos('114'));
check('host oculto sem LLDP não soma',       array_column($r['nos'], 'nao_monitorados', 'id')['segmento:101:sfp-sfpplus1'], 2);

// Ponto desenhado no mapa (RD-18): o estado dele junta o de todos os ligados, e a prova é do host que está na rede.
// Quem não enxerga todos lê a mesma resposta com os ocultos de pé ou caídos.
$noPonto = static function (string $oculto, string $ponto, string $ligacao): array {
    $no  = static function (string $id, string $estado): array {
        return ['id' => $id, 'tipo' => explode(':', $id)[0], 'nome' => 'NO-' . $id, 'estado' => $estado, 'portas' => []];
    };
    $lig = static function (string $id, string $host, string $estado, array $provas): array {
        return ['id' => $id, 'a' => $host, 'b' => 'segmento:101:desenho', 'porta_a' => null, 'porta_b' => null, 'camada' => 'fisica',
            'transporte' => [], 'vlans' => [], 'confianca' => 75, 'veredito' => 'provavel', 'conflito' => false,
            'estado' => $estado, 'epicentro' => $estado === 'queda', 'provas' => $provas];
    };
    $mapa = static function (string $de, string $nome): array {
        return ['fonte' => 'mapa', 'de' => $de, 'texto' => 'mapa do Zabbix "' . $nome . '": ligado ao mesmo ponto do desenho'];
    };
    $rede = static function (string $de, string $ip): array {
        return ['fonte' => 'rede', 'de' => $de, 'texto' => 'ether5: ' . $ip . ' na rede 198.51.100.0/30'];
    };
    return ['versao' => 1, 'gerado_em' => 1, 'mapa' => 'todos', 'cobertura' => [],
        'nos' => [$no('host:101', 'queda'), $no('host:114', $oculto), $no('host:104', 'vivo'), $no('segmento:101:desenho', $ponto)],
        'ligacoes' => [
            $lig('lig:1', 'host:101', $ligacao, [$mapa('host:101', 'TORRE-UM'), $mapa('host:101', 'TORRE-DOIS')]),
            $lig('lig:2', 'host:114', 'vivo', [$mapa('host:114', 'TORRE-UM')]),
            $lig('lig:3', 'host:104', 'vivo', [$rede('host:101', '198.51.100.2'), $rede('host:114', '198.51.100.6')]),
        ]];
};
$semO114 = FiltroPermissao::topologia($noPonto('vivo', 'vivo', 'queda'), menos('114'));
check('ponto com host oculto: estado desconhecido', array_column($semO114['nos'], 'estado', 'id')['segmento:101:desenho'], 'desconhecido');
check('a ligação dele diz só o host à vista', array_column($semO114['ligacoes'], 'estado', 'id'), ['lig:1' => 'queda', 'lig:3' => 'desconhecido']);
check('de pé ou caído, o oculto não muda nada', json_encode($semO114), json_encode(FiltroPermissao::topologia($noPonto('queda', 'queda', 'sombra'), menos('114'))));
check('nem o IP do oculto, que vinha na prova', array_column(array_column($semO114['ligacoes'], 'provas', 'id')['lig:3'], 'texto'), ['ether5: 198.51.100.2 na rede 198.51.100.0/30']);
check('nem em quantos mapas o ponto está',    count(array_column($semO114['ligacoes'], 'provas', 'id')['lig:1']), 1);
$tudoNoPonto = FiltroPermissao::topologia($noPonto('vivo', 'vivo', 'queda'), menos(), true);
check('vendo tudo, o estado é o do agente',   array_column($tudoNoPonto['nos'], 'estado', 'id')['segmento:101:desenho'], 'vivo');
check('e o Super Admin lê os dois mapas',     count(array_column($tudoNoPonto['ligacoes'], 'provas', 'id')['lig:1']), 2);

// nao_monitorados é só contagem (RD-26): se um dia vier lista de nomes, não passa.
$lista = $topo;
foreach ($lista['nos'] as &$no) {
    if ($no['tipo'] === 'segmento') {
        $no['nao_monitorados'] = ['cliente-ficticio-01', 'aldeia-ficticia'];
    }
}
unset($no);
$r = FiltroPermissao::topologia($lista, menos());
check('lista no lugar da contagem não passa', tem($r, 'ficticia'), false);

// ── Proxy e servidor (D-03) ──────────────────────────────────────────────────
// A regra: nó que não é host só aparece se restar um host VISÍVEL ligado a ele.
// Nome e estado de um proxy que só mede o que o usuário não vê são informação
// sobre o que ele não vê. Com um host visível pendurado, o proxy aparece: é o
// que explica por que aquele host está "cego". O servidor segue a mesma regra.

echo "\n  FiltroPermissao: proxy e servidor\n\n";

$r = FiltroPermissao::topologia($topo, menos('110'));
check('proxy só de host oculto some',        tem($r, 'proxy:2') || tem($r, 'proxy-dois'), false);
check('proxy com host visível fica',         in_array('proxy:1', ids($r['nos']), true), true);
check('cobertura sem o host do proxy',       $r['cobertura'],
    ['hosts' => 13, 'com_vizinhanca' => 12, 'so_gerencia' => 1]);

$comServidor = [
    'versao' => 1, 'gerado_em' => 1766400000, 'mapa' => 'todos', 'cobertura' => [],
    'nos' => [
        ['id' => 'host:109', 'tipo' => 'host', 'nome' => 'SITE-INSTITUCIONAL', 'estado' => 'vivo', 'portas' => []],
        ['id' => 'servidor', 'tipo' => 'servidor', 'nome' => 'Zabbix', 'estado' => 'vivo', 'portas' => []],
    ],
    'ligacoes' => [[
        'id' => 'lig:aaaaaaaaaaaa', 'a' => 'host:109', 'b' => 'servidor', 'porta_a' => null, 'porta_b' => null,
        'camada' => 'internet', 'transporte' => ['tcp'], 'estado' => 'vivo', 'confianca' => 10,
        'veredito' => 'presumida', 'conflito' => false,
        'provas' => [['fonte' => 'gerencia', 'de' => 'servidor', 'texto' => 'medido pelo servidor']],
    ]],
];
check('servidor com host visível fica',
    ids(FiltroPermissao::topologia($comServidor, menos())['nos']), ['host:109', 'servidor']);
check('servidor sem host visível some',
    FiltroPermissao::topologia($comServidor, menos('109'))['nos'], []);

// ── Sem permissão nenhuma, e resposta fora do esquema ────────────────────────

echo "\n  FiltroPermissao: vazio e entrada torta\n\n";

$r = FiltroPermissao::topologia($topo, []);
check('ninguém visível: nada sai',           [$r['nos'], $r['ligacoes']], [[], []]);
check('ninguém visível: cobertura zerada',   $r['cobertura'],
    ['hosts' => 0, 'com_vizinhanca' => 0, 'so_gerencia' => 0]);

// Tipo de nó que o filtro não conhece não passa: na dúvida, fecha.
$torto = $topo;
$torto['nos'][]    = ['id' => 'nuvem:7', 'tipo' => 'nuvem', 'nome' => 'cliente-ficticio-01'];
$torto['nos'][]    = 'texto solto';
$torto['ligacoes'][] = ['id' => 'lig:bbbbbbbbbbbb', 'a' => 'host:101', 'b' => 'nuvem:7', 'provas' => []];
$torto['segredo']  = 'cliente-ficticio-01';
$r = FiltroPermissao::topologia($torto, menos());
check('nó de tipo desconhecido não passa',   tem($r, 'nuvem'), false);
check('campo fora do esquema não passa',     tem($r, 'ficticio'), false);
check('resposta vazia não quebra',           FiltroPermissao::topologia([], menos())['nos'], []);

// O mesmo dentro de nó, porta, VLAN, ligação e prova (RD-26): só o que o esquema
// nomeia. Os valores são fictícios; "medido_por" é do esquema e passa.
$torto = $topo;
$torto['nos'][0] += ['vizinhos_nao_monitorados' => ['cliente-ficticio-01'], 'medido_por' => [
    'id' => 'proxy:1', 'nome' => 'proxy-um', 'estado' => 'vivo', 'endereco' => 'aldeia-ficticia']];
$torto['nos'][0]['portas'] = [['nome' => 'sfp-sfpplus2', 'estado' => 'up', 'bruto' => 'cliente-ficticio-01',
    'vlans' => [['id' => 803, 'interface' => 'VLAN803-PTP-BETA', 'estado' => 'up', 'aninhamento' => 'medido',
        'bruto' => 'aldeia-ficticia']]]];
$torto['ligacoes'][0]['extra_lig'] = 'cliente-ficticio-01';
$torto['ligacoes'][0]['provas'][0]['bruto'] = 'aldeia-ficticia';
$r = FiltroPermissao::topologia($torto, menos());
check('campo extra em nó, porta, VLAN, ligação e prova', tem($r, 'ficti') || tem($r, 'bruto') || tem($r, 'extra_lig'), false);
check('o que é do esquema continua',
    [$r['nos'][0]['medido_por'], $r['nos'][0]['portas'][0]['vlans'][0]['interface'], count($r['ligacoes'][0]['provas'])],
    [['id' => 'proxy:1', 'nome' => 'proxy-um', 'estado' => 'vivo'], 'VLAN803-PTP-BETA', 2]);

// A lista de campos do filtro é a do contrato: campo novo no esquema que o
// filtro não conheça sumiria da tela sem aviso, e este teste avisa. No mapa, o
// esquema tem ainda o que o agente manda só para o filtro decidir, e que não passa.
$defs = json_decode((string) file_get_contents(
    dirname(__DIR__) . '/_reversa_sdd/contratos/topologia.schema.json'), true)['$defs'];
$campos = FiltroPermissao::CAMPOS;
check('campos do filtro = campos do esquema', [
    $campos['no'], $campos['medido_por'], $campos['porta'], $campos['vlan'], $campos['prova'],
    array_merge($campos['ligacao'], FiltroPermissao::SO_DO_FILTRO['ligacao'] ?? []),
    array_merge($campos['sessao'], FiltroPermissao::SO_DO_FILTRO['sessao']),
    array_merge($campos['mapa'], FiltroPermissao::SO_DO_FILTRO['mapa']),
], [
    array_keys($defs['no']['properties']), array_keys($defs['no']['properties']['medido_por']['properties']),
    array_keys($defs['porta']['properties']), array_keys($defs['vlan']['properties']),
    array_keys($defs['prova']['properties']), array_keys($defs['ligacao']['properties']),
    array_keys($defs['sessao']['properties']), array_keys($defs['mapa']['properties']),
]);

// ── Tipo, fabricante, hora e sessões (013) ───────────────────────────────────
// "fabricante", "desde" e "sessoes" são do host. Em qualquer outro nó o filtro os
// tira: o ponto compartilhado, o proxy e o mapa juntam o estado de vários hosts,
// e a hora em que o deles mudou é a da queda de um que o usuário pode não ver.

echo "\n  FiltroPermissao: tipo, hora e sessões (013)\n\n";

$porId = static function (array $r): array {
    return array_column($r['nos'], null, 'id');
};
$comHora = $topo;
foreach ($comHora['nos'] as &$no) {
    $no += ['papel' => 'switch', 'fabricante' => 'datacom', 'desde' => 1766300000,
        'sessoes' => [['ip' => '198.51.100.77', 'estado' => 'vivo', 'donos' => []]]];
}
unset($no);
foreach ($comHora['ligacoes'] as &$lig) {
    $lig += ['tecnologia' => 'dwdm', 'desde' => 1766300000];
}
unset($lig);
$r = FiltroPermissao::topologia($comHora, menos());
$doHost = static function (string $campo) use ($porId, $r): array {
    return array_keys(array_filter($porId($r), static function (array $no) use ($campo): bool {
        return isset($no[$campo]) && strncmp($no['id'], 'host:', 5) !== 0;
    }));
};
check('desde, fabricante e sessoes fora do host: tirados', [$doHost('desde'), $doHost('fabricante'), $doHost('sessoes')], [[], [], []]);
check('no host, passam', array_intersect_key($porId($r)['host:111'], ['papel' => 1, 'fabricante' => 1, 'desde' => 1, 'sessoes' => 1]),
    ['papel' => 'switch', 'fabricante' => 'datacom', 'desde' => 1766300000, 'sessoes' => [['ip' => '198.51.100.77', 'estado' => 'vivo']]]);
check('desde de ligação: só a que está em queda', array_values(array_unique(array_column(
    array_filter($r['ligacoes'], static function (array $l): bool { return isset($l['desde']); }), 'estado'))), ['queda']);
check('a tecnologia passa',                  array_unique(array_column($r['ligacoes'], 'tecnologia')), ['dwdm']);
check('mapa não leva hora',                  tem(FiltroPermissao::mapas(['mapas' => [['id' => 'tag:71ab40637eb6', 'nome' => 'Anel ALFA',
    'origem' => 'tag', 'hosts' => ['101', '102'], 'estado' => 'queda', 'desde' => 1766300000]]], menos('101'), $topo, []), 'desde'), false);
$torto = $topo;
$torto['nos'][0]['desde'] = 'cliente-ficticio-01';
$torto['nos'][1]['sessoes'] = 'cliente-ficticio-01';
$torto['ligacoes'][6]['desde'] = ['cliente-ficticio-01'];
check('hora que não é número e sessões que não são lista', tem(FiltroPermissao::topologia($torto, menos()), 'ficticio'), false);

// O ponto desenhado com um host oculto: a hora dele e a da ligação dele diriam quando o oculto caiu.
$pontoComHora = $noPonto('queda', 'queda', 'queda');
foreach (['nos', 'ligacoes'] as $lista) {
    foreach (array_keys($pontoComHora[$lista]) as $i) {
        $pontoComHora[$lista][$i]['desde'] = 1766300000 + $i;
    }
}
$r = FiltroPermissao::topologia($pontoComHora, menos('114'));
check('ponto com host oculto: nenhuma hora nele nem na ligação dele',
    [isset($porId($r)['segmento:101:desenho']['desde']), array_column($r['ligacoes'], 'desde')], [false, []]);

// Sessão OSPF: o usuário lê o IP do vizinho no item do host, no próprio Zabbix. O que
// ele não pode saber é que esse IP é de um host que ele não enxerga. O agente manda
// em "donos" os equipamentos que têm o IP, e a regra é uma só: quem não enxerga dono
// nenhum lê o mesmo que leria se o IP não fosse de ninguém.
$sessao = static function (array $donos, array $ocultos, array $mais = []) use ($topo, $porId): ?array {
    $topo['nos'][0]['sessoes'] = [$mais + ['ip' => '198.51.100.7', 'interface' => 'vlan30', 'estado' => 'vivo', 'donos' => $donos]];
    return $porId(FiltroPermissao::topologia($topo, menos(...$ocultos)))[$topo['nos'][0]['id']]['sessoes'] ?? null;
};
$vista = [['ip' => '198.51.100.7', 'interface' => 'vlan30', 'estado' => 'vivo']];
check('IP que não é de host: a sessão aparece', $sessao([], []), $vista);
check('IP de host oculto: a mesma resposta',  $sessao([['111']], ['111']), $vista);
check('IP de dois hosts ocultos: a mesma',    $sessao([['111'], ['112']], ['111', '112']), $vista);
check('IP de host à vista: já é ligação, não sessão', $sessao([['111']], []), null);
check('IP de dois hosts à vista: a sessão sem dono', $sessao([['111'], ['112']], []), $vista);
// Com um à vista e outro oculto, dizer "sem dono" contaria que há um segundo.
check('IP de um à vista e um oculto: nada',   $sessao([['111'], ['112']], ['112']), null);
check('um terceiro oculto não muda nada',     $sessao([['111'], ['112'], ['113']], ['113']), $vista);
// Visões do mesmo equipamento (RD-02) são um dono só: ver a secundária não conta que a principal existe.
check('duas visões à vista: um dono só',      $sessao([['111', '112']], []), null);
check('só a visão secundária à vista: nada',  $sessao([['111', '112']], ['111']), null);
foreach (['texto', null, ['111'], [['111'], 'x'], [[]]] as $torta) {
    check('donos fora do contrato: a sessão não passa', $sessao([], [], ['donos' => $torta]), null);
}
check('campo extra na sessão não passa',      $sessao([], [], ['vizinho' => 'cliente-ficticio-01']), $vista);
// A que não está de pé só vira ligação se já esteve (RD-14). Se nenhuma ligação à vista a cita, ela aparece, sem o dono: a queda
// ficaria escondida. Quem decide é o que o usuário já vê, a ligação e o dono à vista, e nunca um oculto.
$fora = static function (string $estado, array $donos, array $ocultos, ?string $citada = null) use ($topo, $porId): ?string {
    $lig = &$topo['ligacoes'][0];
    if ($citada !== null) {
        $lig['provas'][] = ['fonte' => 'roteamento', 'de' => $lig['a'], 'texto' => 'sessão OSPF de 198.51.100.6 em vlan30 com 198.51.100.7 ' . $citada];
    }
    $a = array_search($lig['a'], array_column($topo['nos'], 'id'), true);
    $topo['nos'][$a]['sessoes'] = [['ip' => '198.51.100.7', 'estado' => $estado, 'donos' => $donos]];
    return $porId(FiltroPermissao::topologia($topo, menos(...$ocultos)))[$lig['a']]['sessoes'][0]['estado'] ?? null;
};
$par = substr($topo['ligacoes'][0]['b'], 5);
foreach (['queda' => 'fora do ar', 'desconhecido' => 'sem leitura'] as $estado => $frase) {
    check("$estado, dono à vista, nenhuma ligação a cita: aparece", $fora($estado, [[$par]], []), $estado);
    check("$estado, com um segundo dono oculto: igual", $fora($estado, [[$par], ['111']], ['111']), $estado);
    check("$estado, e a ligação já a cita: não repete", $fora($estado, [[$par]], [], $frase), null);
    check("$estado, citada em ligação com ponta oculta: aparece", $fora($estado, [[$par], ['112']], [$par], $frase), $estado);
}
check('estado fora do contrato, com dono à vista: não passa', $fora('caiu do 10.11-SWT-TETA', [[$par]], []), null);
$comSessao = $topo;
$comSessao['nos'][0]['sessoes'] = [['ip' => '198.51.100.7', 'estado' => 'vivo', 'donos' => [['201', '202']]]];
check('os donos são perguntados ao Zabbix',   array_values(array_diff(FiltroPermissao::hostids($comSessao), FiltroPermissao::hostids($topo))), ['201', '202']);
check('e não chegam à página, nem no recorte', tem(FiltroPermissao::recorte($comSessao, menos(), 'vizinhanca:101', ['101'], 1), 'donos'), false);
// A amostra das quatro frentes, como a página a recebe (tools/testes/amostra.mjs, respostaTipos).
$tipos  = json_decode((string) file_get_contents(dirname(__DIR__) . '/agente/tests/fixtures/topologia-tipos.json'), true)['resposta'];
$todos  = array_flip(FiltroPermissao::hostids($tipos));
$passou = FiltroPermissao::topologia($tipos, $todos);
check('amostra dos tipos: só as sessões sem dono certo', array_map(static function (array $no): array {
    return array_column($no['sessoes'], 'ip');
}, array_filter($porId($passou), static function (array $no): bool { return isset($no['sessoes']); })),
    ['host:201' => ['203.0.113.9'], 'host:203' => ['198.51.100.26']]);
// O IP que a ligação cita sai do texto da prova, e test_contrato.py garante que o da amostra é o do agente. Se a frase mudar, isto falha.
$caidas = $tipos;
foreach ($caidas['nos'] as &$no) {
    foreach (array_keys($no['sessoes'] ?? []) as $i) {
        $no['sessoes'][$i]['estado'] = 'queda';
    }
}
unset($no);
check('  e, com todas fora do ar, as mesmas: a ligação cita as outras', array_map(static function (array $sessoes): array {
    return array_column($sessoes, 'ip');
}, array_filter(array_column(FiltroPermissao::topologia($caidas, $todos)['nos'], 'sessoes', 'id'))),
    ['host:201' => ['203.0.113.9'], 'host:203' => ['198.51.100.26']]);
check('e as tecnologias, com quem as disse', [array_column($passou['ligacoes'], 'tecnologia', 'id'), array_column($passou['ligacoes'], 'definido', 'id')],
    [array_column($tipos['ligacoes'], 'tecnologia', 'id'), array_column($tipos['ligacoes'], 'definido', 'id')]);
// A varredura: escondido um host por vez, o id e o nome dele não aparecem em lugar nenhum da resposta, nem no texto de uma prova.
// Só a descrição de porta fica de fora: quem enxerga o host já a lê no Zabbix (RD-26).
$semDescricao = static function (array $r): array {
    foreach ($r['nos'] as &$no) {
        foreach ($no['portas'] as &$porta) {
            unset($porta['descricao']);
        }
        unset($porta);
    }
    return $r;
};
$varrer = static function (callable $vaza) use ($tipos, $todos): array {
    return array_values(array_filter(array_keys($todos), static function ($h) use ($vaza, $tipos, $todos): bool {
        return $vaza(FiltroPermissao::topologia($tipos, array_diff_key($todos, [$h => true])), (string) $h);
    }));
};
check('um host oculto por vez: nenhum aparece na resposta', $varrer(static function (array $r, string $h) use ($semDescricao, $porId, $tipos): bool {
    $r = $semDescricao($r);
    return tem($r, 'host:' . $h) || tem($r, '"' . $h . '"') || tem($r, $porId($tipos)['host:' . $h]['nome']);
}), []);
// O mesmo com sessões de todo jeito, nas duas amostras: donos de um, de dois e de duas visões, nos três estados, citadas ou não por
// uma ligação. (1) As que a pessoa lê são as que leria se o oculto não estivesse em "donos" nem na rede. (2) A que está fora do ar só
// falta se uma ligação à vista a cita: a falta nunca conta de um oculto.
$comSessoes = static function (array $rede): array {
    $hosts = array_values(array_filter(array_column($rede['nos'], 'id'), static function (string $id): bool { return strncmp($id, 'host:', 5) === 0; }));
    $n = 0;
    $soltas = [];
    foreach ($hosts as $i => $id) {
        [$x, $y] = [substr($hosts[($i + 1) % count($hosts)], 5), substr($hosts[($i + 2) % count($hosts)], 5)];
        foreach ([[], [[$x]], [[$x], [$y]], [[$x, $y]]] as $donos) {
            foreach (['vivo', 'queda', 'desconhecido'] as $estado) {
                $soltas[$id][] = ['ip' => '203.0.113.' . ++$n, 'estado' => $estado, 'donos' => $donos];
            }
        }
    }
    foreach ($rede['ligacoes'] as &$lig) {
        if (strncmp($lig['a'] . $lig['b'], 'host:', 5) !== 0 || strncmp($lig['b'], 'host:', 5) !== 0) {
            continue;
        }
        foreach (['vivo' => 'UP', 'queda' => 'fora do ar', 'desconhecido' => 'sem leitura'] as $estado => $frase) {
            $ip = '198.51.100.' . ++$n;
            $lig['provas'][] = ['fonte' => 'roteamento', 'de' => $lig['a'], 'texto' => "sessão OSPF com $ip $frase"];
            $soltas[$lig['a']][] = ['ip' => $ip, 'estado' => $estado, 'donos' => [[substr($lig['b'], 5)]]];
        }
    }
    unset($lig);
    foreach ($rede['nos'] as &$no) {
        if (isset($soltas[$no['id']])) {
            $no['sessoes'] = array_merge($no['sessoes'] ?? [], $soltas[$no['id']]);
        }
    }
    return $rede;
};
$apagar = static function (array $rede, string $h): array {
    $dele = static function ($id) use ($h): bool { return preg_match('/^(host|segmento):' . $h . '(:|$)/D', (string) $id) === 1; };
    $rede['nos'] = array_values(array_filter($rede['nos'], static function (array $no) use ($dele): bool { return !$dele($no['id']); }));
    $rede['ligacoes'] = array_values(array_filter($rede['ligacoes'], static function (array $l) use ($dele): bool { return !$dele($l['a']) && !$dele($l['b']); }));
    foreach ($rede['nos'] as &$no) {
        foreach (array_keys($no['sessoes'] ?? []) as $i) {
            $no['sessoes'][$i]['donos'] = array_values(array_filter(array_map(static function (array $visoes) use ($h): array {
                return array_values(array_diff($visoes, [$h]));
            }, $no['sessoes'][$i]['donos'])));
        }
    }
    return $rede;
};
foreach (['amostra' => $topo, 'amostra dos tipos' => $tipos] as $qual => $rede) {
    $rede  = $comSessoes($rede);
    $todas = array_flip(FiltroPermissao::hostids($rede));
    $lidas = static function (array $r): array { return array_filter(array_column($r['nos'], 'sessoes', 'id')); };
    $difere = $calada = $conferidas = [];
    foreach (array_keys($todas) as $h) {
        $h = (string) $h;
        $visiveis = array_diff_key($todas, [$h => true]);
        $r = FiltroPermissao::topologia($rede, $visiveis);
        if ($lidas($r) !== $lidas(FiltroPermissao::topologia($apagar($rede, $h), $visiveis))) {
            $difere[] = $h;
        }
        $textos = implode("\n", array_map(static function (array $l): string { return implode("\n", array_column($l['provas'], 'texto')); }, $r['ligacoes'])) . "\n";
        foreach ($rede['nos'] as $no) {
            $chegou = array_column($lidas($r)[$no['id']] ?? [], 'ip');
            foreach (isset($porId($r)[$no['id']]) ? $no['sessoes'] ?? [] : [] as $s) {
                $conferidas[] = $s['ip'];
                if ($s['estado'] !== 'vivo' && !in_array($s['ip'], $chegou, true) && strpos($textos, " com {$s['ip']} ") === false) {
                    $calada[] = "$h: {$s['ip']}";
                }
            }
        }
    }
    check("$qual, um oculto por vez: as sessões não contam dele", [$difere, $calada, count($conferidas) > 1000], [[], [], true]);
}
// RD-12: porta que não caiu só vem por ter ligação ou VLAN. Sem uma nem outra na resposta, ela diria que há um host oculto do outro lado.
$sobrando = static function (array $r): array {
    $usadas = [];
    foreach ($r['ligacoes'] as $l) {
        $usadas[$l['a'] . ' ' . $l['porta_a']] = $usadas[$l['b'] . ' ' . $l['porta_b']] = true;
    }
    $sobram = [];
    foreach ($r['nos'] as $no) {
        foreach ($no['portas'] as $porta) {
            if ($porta['estado'] !== 'down' && !$porta['vlans'] && !isset($usadas[$no['id'] . ' ' . $porta['nome']])) {
                $sobram[] = $no['id'] . ' ' . $porta['nome'];
            }
        }
    }
    return $sobram;
};
check('nenhuma porta de pé sem VLAN e sem ligação', $varrer(static function (array $r) use ($sobrando): bool {
    return $sobrando($r) !== [];
}), []);
$semO205 = array_column($porId(FiltroPermissao::topologia($tipos, array_diff_key($todos, ['205' => true])))['host:206']['portas'], 'nome');
check('  só sai a que levava ao oculto',     $semO205, ['GigabitEthernet0/0/2', 'GigabitEthernet0/0/5', 'sem porta']);
check('  a porta caída fica, com ou sem o vizinho à vista', in_array('gigabit-ethernet-1/1/7',
    array_column($porId(FiltroPermissao::topologia($tipos, array_diff_key($todos, ['207' => true])))['host:205']['portas'], 'nome'), true), true);
check('  quem vê tudo não perde porta',      array_column($passou['nos'], 'portas', 'id'), array_column($tipos['nos'], 'portas', 'id'));

// Vizinhança não identificada (RD-35): a ligação cujo par tem um segmento em comum não leva o rótulo, e o agente diz em
// "segmentos" quais são. Se todos são de um host oculto, a falta do rótulo contaria que ele existe, entre os dois.
$emComum = static function (?array $segmentos, array $ocultos, array $mais = []) use ($topo): array {
    $topo['ligacoes'][0] = $mais + ($segmentos === null ? ['tecnologia' => 'nao_identificada'] : ['segmentos' => $segmentos]) + $topo['ligacoes'][0];
    return FiltroPermissao::topologia($topo, menos(...$ocultos));
};
$do111 = ['segmento:111:ether1'];
check('segmento só de host oculto: a mesma resposta que sem ele', json_encode($emComum($do111, ['111'])) === json_encode($emComum(null, ['111'])), true);
check('  e o rótulo está nela',              $emComum($do111, ['111'])['ligacoes'][0]['tecnologia'] ?? null, 'nao_identificada');
$aVista = $emComum($do111, []);
check('segmento à vista: sem rótulo, e sem o campo do filtro', [isset($aVista['ligacoes'][0]['tecnologia']), tem($aVista, 'segmentos')], [false, false]);
check('basta um segmento à vista',           isset($emComum(['segmento:111:ether1', 'segmento:103:ether2'], ['111'])['ligacoes'][0]['tecnologia']), false);
$dita = $emComum($do111, ['111'], ['tecnologia' => 'gre', 'definido' => true])['ligacoes'][0];
check('o tipo que uma pessoa definiu fica',  [$dita['tecnologia'], $dita['definido']], ['gre', true]);
$avulsa = ['segmentos' => ['segmento:999:ether1']] + $topo['ligacoes'][0];
check('ligação avulsa: o dono do segmento é perguntado, e a regra é a mesma', [in_array('999', FiltroPermissao::hostids($avulsa), true),
    FiltroPermissao::ligacao($avulsa, menos())['tecnologia'] ?? null], [true, 'nao_identificada']);
// A LAN-to-LAN só passa na guarda se o vizinho visto na porta é host do Zabbix: com ele oculto, o rótulo contaria que é (RD-35).
$lan = static function (array $ocultos, array $mais = []) use ($topo): array {
    $topo['ligacoes'][0] = $mais + ['tecnologia' => 'lan_to_lan', 'vistos' => ['host:103', 'host:111']] + $topo['ligacoes'][0];
    return FiltroPermissao::topologia($topo, menos(...$ocultos));
};
check('LAN-to-LAN com um visto oculto: a mesma resposta da não identificada', json_encode($lan(['111'])) === json_encode($emComum(null, ['111'])), true);
check('  com todos à vista, fica, e sem o campo do filtro', [$lan([])['ligacoes'][0]['tecnologia'], tem($lan([]), 'vistos')], ['lan_to_lan', false]);
check('  com segmento à vista, sem rótulo',  isset($lan(['111'], ['segmentos' => ['segmento:103:ether2']])['ligacoes'][0]['tecnologia']), false);
check('  com o segmento também oculto, não identificada', $lan(['111'], ['segmentos' => $do111])['ligacoes'][0]['tecnologia'], 'nao_identificada');
check('  a que uma pessoa definiu fica',     $lan(['111'], ['definido' => true])['ligacoes'][0]['tecnologia'], 'lan_to_lan');
$daAmostra = array_column(FiltroPermissao::topologia($tipos, array_diff_key($todos, ['205' => true]))['ligacoes'], 'tecnologia', 'id');
check('  e na amostra, sem o 205',           $daAmostra['lig:5c169485ab2a'], 'nao_identificada');
$avulsa = ['tecnologia' => 'lan_to_lan', 'vistos' => ['host:999']] + $topo['ligacoes'][0];
check('ligação avulsa: o visto é perguntado, e a regra é a mesma', [in_array('999', FiltroPermissao::hostids($avulsa), true),
    FiltroPermissao::ligacao($avulsa, menos())['tecnologia'] ?? null], [true, 'nao_identificada']);
foreach (['texto', 7, null] as $torta) {
    check('vistos fora do contrato não quebra', isset(FiltroPermissao::ligacao(['vistos' => $torta] + $topo['ligacoes'][0], menos())['vistos']), false);
    check('segmentos fora do contrato não quebra', isset(FiltroPermissao::ligacao(['segmentos' => $torta] + $topo['ligacoes'][0], menos())['segmentos']), false);
}

// ── Texto livre de prova (RF-02; 006, RF-08) ─────────────────────────────────
// O motivo da IA é texto livre e pode citar um terceiro host; a prova de mapa
// traz o nome do sysmap, que no Zabbix tem compartilhamento próprio. As duas
// pontas da ligação abaixo (hosts 103 e 104) são visíveis, e o texto cita TETA.

echo "\n  FiltroPermissao: texto livre de prova\n\n";

$livre = $topo;
$livre['ligacoes'][3]['provas'] = [
    ['fonte' => 'descricao', 'de' => 'host:103', 'texto' => 'ether5: descrição "PTP-DELTA"'],
    ['fonte' => 'ia', 'de' => 'host:103', 'texto' => 'proposta da IA: mesmo padrão do enlace do 10.11-SWT-TETA (cita "PTP-DELTA")'],
    ['fonte' => 'mapa', 'de' => 'host:103', 'texto' => 'mapa do Zabbix "CLIENTE-FICTICIO - anel do 10.11-SWT-TETA", rótulo "ether5"'],
    ['fonte' => 'nova', 'de' => 'host:103', 'texto' => 'fonte que o esquema não tem, via 10.11-SWT-TETA'],
];
$textos = static function (array $r): array {
    return array_column(array_column($r['ligacoes'], null, 'id')['lig:c4fa67f05489']['provas'], 'texto', 'fonte');
};

$r = FiltroPermissao::topologia($livre, menos('111'));
check('motivo da IA e nome do sysmap não chegam', tem($r, 'TETA') || tem($r, 'FICTICIO'), false);
check('as provas ficam, com a frase fixa',   $textos($r), [
    'descricao' => 'ether5: descrição "PTP-DELTA"',
    'ia'        => 'proposta do investigador de IA; o motivo só aparece para o Super Admin',
    'mapa'      => 'mapa do Zabbix',
    'nova'      => '',
]);
check('ligação avulsa: a mesma troca',       tem(FiltroPermissao::ligacao($livre['ligacoes'][3], menos('111')), 'TETA'), false);
check('recorte: a mesma troca',
    tem(FiltroPermissao::recorte($livre, menos('111'), 'vizinhanca:103', ['103'], 1), 'TETA'), false);
// Ver todos os hosts não basta: o sysmap pode não ser compartilhado com o usuário.
check('vê todos os hosts, mas não é Super Admin', tem(FiltroPermissao::topologia($livre, menos()), 'FICTICIO'), false);
// O Super Admin vê tudo no Zabbix e é quem decide na mesa: lê o texto do agente.
check('Super Admin lê o texto do agente',    $textos(FiltroPermissao::topologia($livre, menos(), true)),
    array_column($livre['ligacoes'][3]['provas'], 'texto', 'fonte'));
check('Super Admin, no recorte e na ligação avulsa', [
    tem(FiltroPermissao::recorte($livre, menos(), 'vizinhanca:103', ['103'], 1, true), 'FICTICIO'),
    tem(FiltroPermissao::ligacao($livre['ligacoes'][3], menos(), true), 'FICTICIO'),
], [true, true]);
// Fonte nova no esquema obriga a decidir, no filtro, se o texto dela é livre.
check('fontes do filtro = fontes do esquema', array_keys(FiltroPermissao::FONTES), $defs['prova']['properties']['fonte']['enum']);

// ── Recorte: vizinhança e mapa ───────────────────────────────────────────────
// O recorte é feito depois do filtro, sobre o que o usuário vê. Feito antes (no
// agente), ele atravessa o host oculto e entrega quem está do outro lado: KAPA
// só fica a 2 saltos de DELTA passando por TETA.

echo "\n  FiltroPermissao: recorte\n\n";

$hostsDe = static function (array $r): array {
    return array_values(array_filter(ids($r['nos']), static function (string $id): bool {
        return strncmp($id, 'host:', 5) === 0;
    }));
};

$r = FiltroPermissao::recorte($topo, menos(), 'vizinhanca:112', ['112'], 1);
check('1 salto de KAPA: KAPA e TETA',        [$hostsDe($r), count($r['ligacoes']), $r['mapa']],
    [['host:111', 'host:112'], 1, 'vizinhanca:112']);
$r = FiltroPermissao::recorte($topo, menos(), 'vizinhanca:112', ['112'], 2);
check('2 saltos, vendo tudo: chega a DELTA', $hostsDe($r), ['host:104', 'host:111', 'host:112']);
check('cobertura é a do recorte',            $r['cobertura'], ['hosts' => 3, 'com_vizinhanca' => 3, 'so_gerencia' => 0]);

$r = FiltroPermissao::recorte($topo, menos('111'), 'vizinhanca:112', ['112'], 2);
check('2 saltos sem TETA: só KAPA',          [$hostsDe($r), $r['ligacoes']], [['host:112'], []]);
$um   = FiltroPermissao::recorte($topo, menos('111'), 'vizinhanca:104', ['104'], 1);
$dois = FiltroPermissao::recorte($topo, menos('111'), 'vizinhanca:104', ['104'], 2);
check('DELTA sem TETA: 2 saltos = 1 salto',  [$hostsDe($dois), $hostsDe($um)],
    [['host:103', 'host:104', 'host:113'], ['host:103', 'host:104', 'host:113']]);
check('host oculto: recorte vazio',          FiltroPermissao::recorte($topo, menos('111'), 'vizinhanca:111', ['111'], 4)['nos'], []);
check('host que não existe: recorte vazio',  FiltroPermissao::recorte($topo, menos(), 'vizinhanca:999', ['999'], 4)['nos'], []);

// Segmento não conta salto; proxy não dá passagem (senão todo órfão seria vizinho de todo órfão).
$r = FiltroPermissao::recorte($topo, menos(), 'vizinhanca:114', ['114'], 1);
check('pelo segmento, LAMBDA chega a ALFA',  ids($r['nos']), ['host:101', 'host:114', 'segmento:101:sfp-sfpplus1']);
$r = FiltroPermissao::recorte($topo, menos(), 'vizinhanca:109', ['109'], 4);
check('órfão: só ele e o proxy',             ids($r['nos']), ['host:109', 'proxy:1']);

// Recorte de mapa: os hosts do mapa e os vizinhos diretos. Com DELTA oculto,
// GAMA e IOTA (vizinhos só dele) não entram.
$r = FiltroPermissao::recorte($topo, menos(), 'zabbix:1', ['104', '111', '112'], 1);
check('mapa, vendo tudo: com os vizinhos',   $hostsDe($r), ['host:103', 'host:104', 'host:111', 'host:112', 'host:113']);
$r = FiltroPermissao::recorte($topo, menos('104'), 'zabbix:1', ['111', '112'], 1);
check('mapa sem DELTA: vizinho dele não entra', [$hostsDe($r), tem($r, 'GAMA') || tem($r, 'IOTA')], [['host:111', 'host:112'], false]);
// O conflito é o da rede inteira: no recorte de IOTA a outra ligação da porta
// fica de fora, mas o usuário a enxerga, e a marca continua.
$r = FiltroPermissao::recorte($topo, menos(), 'vizinhanca:113', ['113'], 1);
check('conflito visível fora do recorte fica', [count($r['ligacoes']), $r['ligacoes'][0]['conflito']], [1, true]);

// ── Uma ligação (recurso "ligacao") ──────────────────────────────────────────

echo "\n  FiltroPermissao: ligação avulsa\n\n";

$epicentro = $ligacoes[6];   // DELTA (104) ↔ TETA (111), em queda
check('as duas pontas visíveis: passa',
    FiltroPermissao::ligacao($epicentro, menos())['id'] ?? null, 'lig:0f26af6fa189');
check('uma ponta oculta: não existe',        FiltroPermissao::ligacao($epicentro, menos('111')), null);
check('gerência com host oculto: não existe', FiltroPermissao::ligacao($ligacoes[10], menos('110')), null);
check('erro do agente não é ligação',        FiltroPermissao::ligacao(['erro' => 'nao_encontrado'], menos()), null);

// ── Hostids a conferir na API ────────────────────────────────────────────────

echo "\n  FiltroPermissao: hostids citados\n\n";

check('topologia: 14 hosts, com o dono do segmento', count(FiltroPermissao::hostids($topo)), 14);
check('ligação avulsa: as duas pontas',      FiltroPermissao::hostids($epicentro), ['104', '111']);

// ── Lista de mapas (RD-30, D-04b) ────────────────────────────────────────────

echo "\n  FiltroPermissao: mapas\n\n";

// Como o agente os monta (correlacao._mapas), na ordem dele: o do Zabbix com o
// nome do sysmap; os que a tag tv:mapa do cadastro dos hosts pede, por nome; o
// criado na página; e o recorte da IA aceito na mesa. Nenhum é automático.
$mapas = ['mapas' => [
    ['id' => 'zabbix:1', 'nome' => 'POP-TETA', 'origem' => 'zabbix', 'hosts' => ['104', '111', '112'], 'estado' => 'queda'],
    ['id' => 'tag:7be6b330158f', 'nome' => 'Acesso DELTA', 'origem' => 'tag', 'hosts' => ['104', '111', '113'], 'estado' => 'queda'],
    ['id' => 'tag:71ab40637eb6', 'nome' => 'Anel ALFA', 'origem' => 'tag', 'hosts' => ['101', '102', '114'], 'estado' => 'vivo'],
    ['id' => 'manual:3f9a1c0b7e2d', 'nome' => 'ALFA e o vizinho LAMBDA', 'origem' => 'manual', 'hosts' => ['101', '114'], 'estado' => 'vivo'],
    ['id' => 'ia:0123456789ab', 'nome' => 'Anel ALFA BETA LAMBDA', 'origem' => 'ia', 'hosts' => ['101', '102', '114'], 'estado' => 'vivo'],
]];
$sysmaps = ['1' => ['sysmapid' => '1']];   // como API::Map()->get() com preservekeys
$idsDe   = static function (array $r): array {
    return array_column($r['mapas'], 'id');
};

check('mapas: hostids citados',              FiltroPermissao::hostids($mapas), ['104', '111', '112', '113', '101', '102', '114']);
check('mapas: sysmapids citados',            FiltroPermissao::sysmapids($mapas), ['1']);

$r = FiltroPermissao::mapas($mapas, menos(), $topo, $sysmaps);
check('vendo tudo: os cinco mapas, intactos', $r, $mapas);

$r = FiltroPermissao::mapas($mapas, menos('111', '112'), $topo, $sysmaps);
check('host oculto sai do mapa',             $r['mapas'][0]['hosts'], ['104']);
// O "queda" vinha de TETA e KAPA. Repassá-lo diria ao usuário que algo que ele
// não vê caiu; o estado é refeito só com o que sobrou.
check('estado refeito só com os visíveis',   $r['mapas'][0]['estado'], 'vivo');
check('mapa intacto mantém id, nome e estado', $r['mapas'][2], $mapas['mapas'][2]);

$r = FiltroPermissao::mapas($mapas, menos('104'), $topo, $sysmaps);
check('pior estado entre os visíveis',       $r['mapas'][0]['estado'], 'queda');

$r = FiltroPermissao::mapas($mapas, menos('111'), [], $sysmaps);
check('sem a topologia, não repassa o do agente', [$r['mapas'][0]['estado'], $r['mapas'][1]['estado']], ['desconhecido', 'desconhecido']);

// Mapa de tag (RD-30): a tag tv:mapa está no cadastro do host. Quem enxerga um
// host do mapa enxerga a tag dele no Zabbix, e por isso o nome fica; o id é um
// resumo do nome, não dos hosts. O mapa fica só com os hosts visíveis.
$r = FiltroPermissao::mapas($mapas, menos('111'), $topo, $sysmaps);
check('mapa de tag que perde host: fica com os visíveis', $r['mapas'][1],
    ['id' => 'tag:7be6b330158f', 'nome' => 'Acesso DELTA', 'origem' => 'tag', 'hosts' => ['104', '113'], 'estado' => 'problema']);
check('  e o oculto não aparece em mapa nenhum', tem($r, '111'), false);
$r = FiltroPermissao::mapas($mapas, menos('101', '102', '114'), $topo, $sysmaps);
check('mapa de tag sem host visível some, com o nome', [$idsDe($r), tem($r, 'ALFA')], [['zabbix:1', 'tag:7be6b330158f'], false]);

// Mapa criado na página (origem "manual") e mapa aceito na mesa (origem "ia",
// feature 006, RF-05): o nome é texto livre, escrito por quem via o conjunto
// inteiro, e no aceito o id é um resumo dos hostids. Quem vê todos os hosts os
// recebe como vieram; quem perde um não os recebe.
$r = FiltroPermissao::mapas($mapas, menos('110', '111'), $topo, $sysmaps);   // os ocultos não são desses mapas
check('criado e aceito com os hosts todos à vista', array_slice($r['mapas'], 3), array_slice($mapas['mapas'], 3));
$r = FiltroPermissao::mapas($mapas, menos('114'), $topo, $sysmaps);
check('criado e aceito que perdem host saem da lista',
    [$idsDe($r), tem($r, 'manual') || tem($r, 'ia:'), tem($r, 'LAMBDA')],
    [['zabbix:1', 'tag:7be6b330158f', 'tag:71ab40637eb6'], false, false]);
check('o de tag dos mesmos hosts fica, sem o oculto', $r['mapas'][2]['hosts'], ['101', '102']);
$r = FiltroPermissao::mapas($mapas, menos('102'), $topo, $sysmaps);
check('o criado que não tinha o oculto continua', $idsDe($r), ['zabbix:1', 'tag:7be6b330158f', 'tag:71ab40637eb6', 'manual:3f9a1c0b7e2d']);

// Tag em outra visão (RD-02): o mesmo IP em dois hosts é um equipamento só, e a
// tag de qualquer visão põe no mapa a principal. O nome do mapa é o valor da
// tag: quem enxerga a principal e não a visão que tem a tag leria um valor que o
// Zabbix não lhe mostra. O agente diz em "tag_em" onde a tag está. Aqui o 104
// (principal) entrou pela tag do 103 e do 113; o 101 tem a tag no cadastro dele.
$sigma  = ['id' => 'tag:e440d87e5e8f', 'nome' => 'Contrato SIGMA', 'origem' => 'tag', 'hosts' => ['101', '104'],
    'tag_em' => ['104' => ['103', '113']], 'estado' => 'problema'];
$visoes = ['mapas' => [$sigma]];
$limpo  = array_diff_key($sigma, ['tag_em' => true]);
check('tag em outra visão: hostids a perguntar', FiltroPermissao::hostids($visoes), ['101', '104', '103', '113']);
check('vendo tudo: o mapa inteiro, sem o campo do filtro', FiltroPermissao::mapas($visoes, menos(), $topo, []), ['mapas' => [$limpo]]);
check('basta enxergar uma das visões que têm a tag', FiltroPermissao::mapas($visoes, menos('103'), $topo, []), ['mapas' => [$limpo]]);
$r = FiltroPermissao::mapas($visoes, menos('103', '113'), $topo, []);
check('sem enxergar a visão que tem a tag: o host sai do mapa', $r,
    ['mapas' => [array_replace($limpo, ['hosts' => ['101'], 'estado' => 'vivo'])]]);
$r = FiltroPermissao::mapas($visoes, menos('101', '103', '113'), $topo, []);
check('  e o mapa que fica vazio some, com o nome', [$r, tem($r, 'SIGMA')], [['mapas' => []], false]);
// Quem enxerga a visão que tem a tag e não a principal não tem o que ver: o host do mapa é a principal.
check('só a visão com a tag à vista: mapa vazio', FiltroPermissao::mapas($visoes, menos('101', '104'), $topo, []), ['mapas' => []]);
// Na dúvida, fecha: nota torta vale como tag em host que ninguém enxerga.
foreach (['texto', [], [null, ['103']], 7] as $torta) {
    $torto = ['mapas' => [['tag_em' => ['104' => $torta]] + $sigma]];
    check('tag_em fora do contrato: o host sai', $idsDe(FiltroPermissao::mapas($torto, menos('101'), $topo, [])), []);
}
// A nota é do mapa de tag: nas outras origens ninguém a lê, e nenhum campo do filtro chega à página.
$r = FiltroPermissao::mapas(['mapas' => [['tag_em' => ['101' => ['999']]] + $mapas['mapas'][3]]], menos(), $topo, []);
check('tag_em em mapa criado na página não decide nada', [$idsDe($r), tem($r, 'tag_em')], [['manual:3f9a1c0b7e2d'], false]);

// Grafias (RD-30): nomes que só diferem na caixa são um mapa só, e o agente dá a
// ele a grafia do host de menor hostid. Se esse host é oculto, o nome diria ao
// usuário que ele existe, e como a tag está escrita lá. O agente manda em
// "grafias" a de cada host que tem a tag, e cada um lê a do menor que enxerga.
$anel     = ['grafias' => ['101' => 'Anel ALFA', '102' => 'Anel ALFA', '114' => 'anel alfa']] + $mapas['mapas'][2];
$grafias  = ['mapas' => [$anel]];
$nomeDe   = static function (array $r): ?string {
    return $r['mapas'][0]['nome'] ?? null;
};
check('grafias: hostids a perguntar',        FiltroPermissao::hostids(['mapas' => [['hosts' => ['101'], 'grafias' => ['101' => 'A', '201' => 'a']]]]), ['101', '201']);
check('vendo tudo: a do menor hostid, sem o campo do filtro', FiltroPermissao::mapas($grafias, menos(), $topo, []), ['mapas' => [$mapas['mapas'][2]]]);
$r = FiltroPermissao::mapas($grafias, menos('101', '102'), $topo, []);
check('só o 114 à vista: o nome como o 114 o escreve', [$nomeDe($r), $r['mapas'][0]['hosts'] ?? null, tem($r, 'Anel ALFA'), tem($r, 'grafias')],
    ['anel alfa', ['114'], false, false]);
check('o 102 e o 114 à vista: a do menor que ele enxerga', $nomeDe(FiltroPermissao::mapas($grafias, menos('101'), $topo, [])), 'Anel ALFA');
// Com visões (RD-02), quem tem a tag pode não ser host do mapa: vale a grafia da visão que o usuário enxerga.
$visto = ['grafias' => ['101' => 'Contrato SIGMA', '103' => 'contrato sigma', '113' => 'CONTRATO SIGMA']] + $sigma;
check('a grafia da visão que tem a tag', $nomeDe(FiltroPermissao::mapas(['mapas' => [$visto]], menos('101', '103'), $topo, [])), 'CONTRATO SIGMA');
// Na dúvida, fecha: sem uma grafia que o usuário possa ler, o mapa não passa.
foreach (['texto', [], ['114' => 7], ['114' => ''], ['999' => 'Anel ALFA']] as $torta) {
    check('grafias fora do contrato: o mapa não passa', FiltroPermissao::mapas(['mapas' => [['grafias' => $torta] + $anel]], menos('101', '102'), $topo, []), ['mapas' => []]);
}
// O campo é do mapa de tag: nas outras origens ninguém o lê, e ele não chega à página.
$r = FiltroPermissao::mapas(['mapas' => [['grafias' => ['101' => 'Outro nome']] + $mapas['mapas'][3]]], menos(), $topo, []);
check('grafias em mapa criado na página não decide nada', [$nomeDe($r), tem($r, 'grafias')], ['ALFA e o vizinho LAMBDA', false]);

// Host que saiu da leitura (RD-30): o agente só lê host ativo, e o que é apagado
// ou desativado no Zabbix sai de "hosts". O mapa criado na página e o aceito na
// mesa foram guardados com ele: se saísse sem deixar rastro, o mapa passaria a
// aparecer a quem não o enxergava, com o nome escrito por quem via tudo. O
// agente manda os que saíram em "ausentes", e o conjunto inteiro é que conta.
$comAusente = ['mapas' => [
    ['id' => 'manual:aaaaaaaaaaaa', 'nome' => 'Anel do 10.11-SWT-TETA', 'origem' => 'manual', 'hosts' => ['104'], 'ausentes' => ['111'], 'estado' => 'vivo'],
    ['id' => 'ia:cccccccccccc', 'nome' => 'TETA e IOTA', 'origem' => 'ia', 'hosts' => ['113'], 'ausentes' => ['111', '999'], 'estado' => 'problema'],
]];
$semOCampo = static function (array $mapa): array {
    return array_diff_key($mapa, ['ausentes' => true]);
};
check('ausentes: hostids a perguntar',       FiltroPermissao::hostids($comAusente), ['104', '111', '113', '999']);
$r = FiltroPermissao::mapas($comAusente, menos('111'), $topo, []);
check('guardado com host que saiu da leitura e o usuário não enxerga: fora', [$r, tem($r, 'TETA')], [['mapas' => []], false]);
// O 111 foi só desativado: quem o enxerga no Zabbix via o conjunto inteiro do criado, e segue com o mapa.
// O 999 foi apagado, e o Zabbix não o devolve a ninguém: o aceito fica só para o Super Admin.
check('quem enxerga o ausente no Zabbix segue com o mapa, sem o campo',
    FiltroPermissao::mapas($comAusente, menos(), $topo, []), ['mapas' => [$semOCampo($comAusente['mapas'][0])]]);
check('Super Admin: o host que o Zabbix não devolve não existe mais',
    FiltroPermissao::mapas($comAusente, menos('111'), $topo, [], true), ['mapas' => array_map($semOCampo, $comAusente['mapas'])]);
// O host acabou de ser apagado no Zabbix, e o agente ainda não releu o cadastro: o criado e o aceito ficam, sem ele.
$apagado = FiltroPermissao::mapas($mapas, menos('114'), $topo, $sysmaps, true);
check('Super Admin: o host apagado sai do mapa guardado, e o mapa fica',
    [$idsDe($apagado), in_array('114', array_merge(...array_column($apagado['mapas'], 'hosts')), true)],
    [['zabbix:1', 'tag:7be6b330158f', 'tag:71ab40637eb6', 'manual:3f9a1c0b7e2d', 'ia:0123456789ab'], false]);
// "ausentes" é dos guardados. No mapa de tag o host que saiu da leitura não tem mais tag que alguém leia.
$r = FiltroPermissao::mapas(['mapas' => [['ausentes' => ['999']] + $mapas['mapas'][2]]], menos(), $topo, []);
check('ausentes em mapa de tag não decide nada', [$idsDe($r), tem($r, 'ausentes')], [['tag:71ab40637eb6'], false]);

// Mapa criado por tag (014): "hosts" já traz os que têm a tag, e vale a regra do criado. As tags e os escolhidos a
// dedo servem só à edição: para os outros, diriam que tag há em um host que eles podem não enxergar.
$porTag = ['id' => 'manual:bbbbbbbbbbbb', 'nome' => 'POP Centro', 'origem' => 'manual', 'hosts' => ['101', '114'], 'estado' => 'vivo',
    'tags' => [['tag' => 'pop', 'valor' => 'Centro']], 'fixos' => ['101']];
$umSo = static function (array $visiveis, bool $super) use ($porTag, $topo): array {
    return FiltroPermissao::mapas(['mapas' => [$porTag]], $visiveis, $topo, [], $super)['mapas'];
};
check('mapa por tag: o Super Admin recebe tags e fixos', $umSo(menos(), true), [$porTag]);
check('  e o escolhido a dedo que foi apagado no Zabbix sai dos dois: salvar o mapa não o grava de volta', $umSo(menos('101'), true),
    [array_merge($porTag, ['hosts' => ['114'], 'fixos' => []])]);
check('  quem só enxerga todos os hosts, não', $umSo(menos(), false), [array_diff_key($porTag, ['tags' => true, 'fixos' => true])]);
check('  e o que não enxerga o que entrou pela tag não recebe o mapa', $umSo(menos('114'), false), []);
check('linhas de /tags só com os campos do contrato',
    FiltroPermissao::tags(['tags' => [['tag' => 'pop', 'valor' => 'Centro', 'hosts' => ['101'], 'extra' => 'x'], 'torta'], 'mais' => 1]),
    ['tags' => [['tag' => 'pop', 'valor' => 'Centro', 'hosts' => ['101']]]]);

// O nome do mapa do Zabbix é o do sysmap. Quem não o enxerga no Zabbix
// (compartilhamento do mapa) não o recebe aqui, mesmo vendo os hosts dele.
$r = FiltroPermissao::mapas($mapas, menos(), $topo, []);
check('sysmap que o usuário não vê: o mapa some', [$idsDe($r), tem($r, 'TETA')],
    [['tag:7be6b330158f', 'tag:71ab40637eb6', 'manual:3f9a1c0b7e2d', 'ia:0123456789ab'], false]);

// Só há mapa com motivo (RD-30): origem que o filtro não conhece não passa, nem
// para quem vê tudo. É o caso dos mapas automáticos de um agente de antes
// ("Vizinhança de …" e "Só gerência: <proxy>", cujo nome trazia o do proxy).
$antigos = ['mapas' => [
    ['id' => 'auto:101', 'nome' => 'Vizinhança de 10.1-CRS-POP-ALFA', 'origem' => 'auto', 'hosts' => ['101', '102', '114'], 'estado' => 'vivo'],
    ['id' => 'auto:proxy:2', 'nome' => 'Só gerência: proxy-dois', 'origem' => 'auto', 'hosts' => ['110'], 'estado' => 'cego'],
    ['id' => 'tag:71ab40637eb6', 'nome' => 'Sem origem', 'hosts' => ['101'], 'estado' => 'vivo'],
]];
check('mapa automático de agente antigo não passa', FiltroPermissao::mapas($antigos, menos(), $topo, $sysmaps), ['mapas' => []]);
// Na dúvida, fecha: cada origem tem o id dela. O do Zabbix é conferido pelo
// sysmapid, e os outros três não podem passar no lugar dele, nem um no do outro.
foreach ([['zabbix', 'outro:1'], ['zabbix', 'tag:71ab40637eb6'], ['tag', 'zabbix:1'], ['tag', 'zabbix:9'], ['tag', 'tag:XYZ'],
        ['manual', 'ia:0123456789ab'], ['ia', 'manual:3f9a1c0b7e2d'], ['ia', 'auto:101'], ['ia', 'ia:1']] as [$origem, $id]) {
    $torto = ['mapas' => [['id' => $id, 'nome' => 'POP-TETA', 'origem' => $origem, 'hosts' => ['104'], 'estado' => 'vivo']]];
    check("origem {$origem} com id {$id} não passa", FiltroPermissao::mapas($torto, menos(), $topo, $sysmaps), ['mapas' => []]);
}
$extra = ['mapas' => [$mapas['mapas'][2] + ['segredo' => 'cliente-ficticio-01']]];
check('campo fora do contrato não passa',    tem(FiltroPermissao::mapas($extra, menos(), $topo, []), 'ficticio'), false);
// Id que o agente repetir vale uma vez só (a action escolhe o mapa pelo id), e a
// ordem é a do agente: o filtro só tira.
$repetido = ['mapas' => [$mapas['mapas'][2], ['hosts' => ['103']] + $mapas['mapas'][2]]];
check('id repetido: vale o primeiro',        FiltroPermissao::mapas($repetido, menos(), $topo, []), ['mapas' => [$mapas['mapas'][2]]]);
$trocados = ['mapas' => array_reverse($mapas['mapas'])];
check('a ordem é a que o agente mandou',     $idsDe(FiltroPermissao::mapas($trocados, menos('114'), $topo, $sysmaps)),
    ['tag:71ab40637eb6', 'tag:7be6b330158f', 'zabbix:1']);

// ── ClienteAgente: URL, token e erros (sem rede) ─────────────────────────────

echo "\n  ClienteAgente: URL do agente (D-06)\n\n";

check('http com porta',                      ClienteAgente::urlValida('http://agente:8090'), true);
check('https com caminho',                   ClienteAgente::urlValida('https://agente.exemplo.test/tv'), true);
check('IP de documentação',                  ClienteAgente::urlValida('http://192.0.2.50:8090'), true);
check('nome de serviço com sublinhado',      ClienteAgente::urlValida('http://agente_teste:8090'), true);
check('usuário na URL: não',                 ClienteAgente::urlValida('http://alguem:senha@agente:8090'), false);
check('outro esquema: não',                  ClienteAgente::urlValida('file:///etc/passwd'), false);
check('gopher: não',                         ClienteAgente::urlValida('gopher://agente:8090'), false);
check('com consulta: não',                   ClienteAgente::urlValida('http://agente:8090/?x=1'), false);
check('quebra de linha: não',                ClienteAgente::urlValida("http://agente:8090\r\nX: y"), false);
check('vazia: não',                          ClienteAgente::urlValida(''), false);

check('token comum',                         ClienteAgente::tokenValido('abc123-DEF_456'), true);
check('token com quebra de linha: não',      ClienteAgente::tokenValido("abc\r\nX-Outro: 1"), false);
check('token vazio: não',                    ClienteAgente::tokenValido(''), false);

echo "\n  ClienteAgente: erro do contrato (RF-10)\n\n";

check('200 com JSON é sucesso',              ClienteAgente::erro(200, ['ok' => true]), null);
check('200 sem JSON: agente_fora',           ClienteAgente::erro(200, null)['erro'], 'agente_fora');
check('sem resposta: agente_fora',           ClienteAgente::erro(0, null)['erro'], 'agente_fora');
check('503: sem_dados',                      ClienteAgente::erro(503, null)['erro'], 'sem_dados');
check('404: nao_encontrado',                 ClienteAgente::erro(404, null)['erro'], 'nao_encontrado');
check('400: pedido_invalido',                ClienteAgente::erro(400, null)['erro'], 'pedido_invalido');
// O PHP confere o pedido antes de mandar. O 400 do agente é contrato diferente: a frase diz o que fazer.
check('  com a frase de versões diferentes', [ClienteAgente::erro(400, ['detalhe' => 'x'])['detalhe'], ClienteAgente::falha('pedido_invalido')['detalhe']],
    ['O agente recusou o pedido. Se o módulo e o agente são de versões diferentes, atualize o que ficou para trás.', 'Pedido inválido.']);
check('401: token recusado é configuração',  ClienteAgente::erro(401, null)['erro'], 'nao_configurado');
check('redirecionamento não é seguido',      ClienteAgente::erro(302, null)['erro'], 'agente_fora');
// O detalhe do agente nunca é repassado: a frase é sempre do PHP.
$vazou = ClienteAgente::erro(503, ['erro' => 'sem_dados', 'detalhe' => 'http://interno:8090 token=abc Traceback']);
check('só erro e detalhe',                   array_keys($vazou), ['erro', 'detalhe']);
check('detalhe do agente não é repassado',   tem($vazou, 'interno') || tem($vazou, 'Traceback'), false);

echo "\n  FiltroPermissao: nome de proxy sem acesso (Zabbix 8.0)\n\n";

$corpo = [
    'nos'   => [['id' => 'proxy:1', 'nome' => 'proxy-um'], ['id' => 'proxy:2', 'nome' => 'proxy-dois'], 'lixo',
        ['id' => 'host:7', 'nome' => 'proxy:2', 'medido_por' => ['id' => 'proxy:2', 'nome' => 'proxy-dois', 'estado' => 'queda']]],
    'mapas' => [['id' => 'tag:71ab40637eb6', 'nome' => 'Anel ALFA', 'origem' => 'tag', 'hosts' => ['7'], 'estado' => 'cego']],
];
$r = FiltroPermissao::semNomeDeProxy($corpo, ['1' => ['proxyid' => '1']]);
check('troca no nó e no medido_por',          [tem($r, 'proxy-dois'), $r['nos'][1]['nome'], $r['nos'][3]['medido_por']],
    [false, 'proxy sem acesso', ['id' => 'proxy:2', 'nome' => 'proxy sem acesso', 'estado' => 'queda']]);
check('o resto fica como veio',               [$r['nos'][0], $r['nos'][2], $r['nos'][3]['nome'], $r['mapas']],
    [$corpo['nos'][0], 'lixo', 'proxy:2', $corpo['mapas']]);
// O mapa "Só gerência: <proxy>" acabou com a RD-30, e com ele o único nome de mapa que levava o do proxy. Se um agente de
// antes ainda o mandar, quem o barra é o filtro dos mapas.
check('nome de mapa não leva nome de proxy',  tem(FiltroPermissao::mapas(FiltroPermissao::semNomeDeProxy($antigos, []), menos(), $topo, []), 'proxy'), false);
check('com acesso a todos, nada muda',        FiltroPermissao::semNomeDeProxy($corpo, ['1' => [], '2' => []]), $corpo);
check('corpo sem nós nem mapas',              FiltroPermissao::semNomeDeProxy(['erro' => 'x'], []), ['erro' => 'x']);

echo "\n  ClienteAgente: teste de conexão (RF-09, D-06)\n\n";

check('agente saudável: os quatro campos',
    ClienteAgente::saude(200, ['ok' => true, 'idade_s' => 12, 'hosts' => 14, 'ia' => 'nenhum']),
    ['ok' => true, 'idade_s' => 12, 'hosts' => 14, 'ia' => 'nenhum']);
// O endereço é o que o Super Admin digitou e pode ser outro serviço da rede
// interna: valor de outro tipo e campo a mais não são repassados.
$hostil = ClienteAgente::saude(200, ['ok' => true, 'idade_s' => '<b>idade</b>', 'hosts' => ['interno' => ['qualquer']],
    'ia' => '</script><img src=x onerror=alert(1)>']);
check('valores de outro tipo: não é o agente', [$hostil['erro'], tem($hostil, 'idade') || tem($hostil, 'interno') || tem($hostil, 'script')],
    ['agente_fora', false]);
check('campo a mais e "ia" fora do formato ficam de fora',
    ClienteAgente::saude(200, ['ok' => true, 'idade_s' => 1, 'hosts' => 2, 'ia' => '<img src=x>', 'segredo' => 'x']),
    ['ok' => true, 'idade_s' => 1, 'hosts' => 2]);
check('200 sem "ok": não é o agente',        ClienteAgente::saude(200, ['idade_s' => 1, 'hosts' => 3])['erro'], 'agente_fora');
check('"ok" que não é true: não é o agente', ClienteAgente::saude(200, ['ok' => 1, 'idade_s' => 1, 'hosts' => 3])['erro'], 'agente_fora');
// Porta fechada, 404, 401 e HTML dão a mesma resposta: o teste não serve para
// descobrir o que há em cada endereço.
check('404, 401, 400 e 200 sem JSON = sem resposta', array_unique(array_map('json_encode', [
    ClienteAgente::saude(0, null), ClienteAgente::saude(404, null), ClienteAgente::saude(401, ['erro' => 'x']),
    ClienteAgente::saude(400, null), ClienteAgente::saude(200, null), ClienteAgente::saude(302, null),
])), [json_encode(ClienteAgente::saude(0, null))]);
check('503: o agente ainda não leu',         ClienteAgente::saude(503, null)['erro'], 'sem_dados');

echo $failures === 0
    ? "\n  FiltroPermissaoTest: todas as conferências passaram\n"
    : "\n  FiltroPermissaoTest: {$failures} falha(s)\n";

exit($failures === 0 ? 0 : 1);
