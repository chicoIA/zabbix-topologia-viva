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

use Modules\NetworkTopology\Topology\ClienteAgente;
use Modules\NetworkTopology\Topology\FiltroPermissao;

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
// filtro não conheça sumiria da tela sem aviso, e este teste avisa.
$defs = json_decode((string) file_get_contents(
    dirname(__DIR__) . '/_reversa_sdd/contratos/topologia.schema.json'), true)['$defs'];
$campos = FiltroPermissao::CAMPOS;
check('campos do filtro = campos do esquema', [
    $campos['no'], $campos['medido_por'], $campos['porta'], $campos['vlan'], $campos['ligacao'], $campos['prova'],
], [
    array_keys($defs['no']['properties']), array_keys($defs['no']['properties']['medido_por']['properties']),
    array_keys($defs['porta']['properties']), array_keys($defs['vlan']['properties']),
    array_keys($defs['ligacao']['properties']), array_keys($defs['prova']['properties']),
]);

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
    'ia'        => 'proposta do investigador de IA; o motivo aparece para quem decide',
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

// ── Lista de mapas (D-04b) ───────────────────────────────────────────────────

echo "\n  FiltroPermissao: mapas\n\n";

// Como o agente os monta (correlacao._mapas): o do Zabbix com o nome do sysmap,
// o automático com "auto:<menor hostid>" e "Vizinhança de <host central>", e o
// de quem só tem gerência com o nome do proxy.
$mapas = ['mapas' => [
    ['id' => 'zabbix:1', 'nome' => 'POP-TETA', 'origem' => 'zabbix', 'hosts' => ['104', '111', '112'], 'estado' => 'queda'],
    ['id' => 'auto:101', 'nome' => 'Vizinhança de 10.1-CRS-POP-ALFA', 'origem' => 'auto', 'hosts' => ['101', '102', '114'], 'estado' => 'vivo'],
    ['id' => 'auto:103', 'nome' => 'Vizinhança de NO-host:103', 'origem' => 'auto', 'hosts' => ['103'], 'estado' => 'vivo'],
    ['id' => 'auto:proxy:2', 'nome' => 'Só gerência: proxy-dois', 'origem' => 'auto', 'hosts' => ['110'], 'estado' => 'cego'],
]];
$sysmaps = ['1' => ['sysmapid' => '1']];   // como API::Map()->get() com preservekeys

check('mapas: hostids citados',              FiltroPermissao::hostids($mapas), ['104', '111', '112', '101', '102', '114', '103', '110']);
check('mapas: sysmapids citados',            FiltroPermissao::sysmapids($mapas), ['1']);

$r = FiltroPermissao::mapas($mapas, menos(), $topo, $sysmaps);
check('vendo tudo: os quatro mapas, intactos', $r, $mapas);

$r = FiltroPermissao::mapas($mapas, menos('111', '112', '110'), $topo, $sysmaps);
check('host oculto sai do mapa',             $r['mapas'][0]['hosts'], ['104']);
// O "queda" vinha de TETA e KAPA. Repassá-lo diria ao usuário que algo que ele
// não vê caiu; o estado é refeito só com o que sobrou.
check('estado refeito só com os visíveis',   $r['mapas'][0]['estado'], 'vivo');
check('mapa que fica vazio some',            array_column($r['mapas'], 'id'), ['zabbix:1', 'auto:101', 'auto:103']);
check('nem o nome dele aparece',             tem($r, 'proxy-dois'), false);
check('mapa intacto mantém id, nome e estado', $r['mapas'][1], $mapas['mapas'][1]);

$r = FiltroPermissao::mapas($mapas, menos('104'), $topo, $sysmaps);
check('pior estado entre os visíveis',       $r['mapas'][0]['estado'], 'queda');

$r = FiltroPermissao::mapas($mapas, menos('111'), [], $sysmaps);
check('sem a topologia, não repassa o do agente', $r['mapas'][0]['estado'], 'desconhecido');

// O id e o nome do mapa automático saem de hosts: o menor hostid e o host
// central. Se um deles é o oculto, id e nome o entregam. O mapa que perde host
// passa a ter o id e o nome do primeiro host que o usuário vê.
$r = FiltroPermissao::mapas($mapas, menos('101'), $topo, $sysmaps);
check('mapa automático sem o host central',  $r['mapas'][1],
    ['id' => 'auto:102', 'nome' => 'Vizinhança de NO-host:102', 'origem' => 'auto', 'hosts' => ['102', '114'], 'estado' => 'vivo']);
check('nem id nem nome do oculto',           tem($r, '101') || tem($r, 'ALFA'), false);
// O id trocado volta para a ordem do agente (menor hostid): fora do lugar, ele
// diria que o mapa tinha um hostid menor.
$r = FiltroPermissao::mapas($mapas, menos('101', '102'), $topo, $sysmaps);
check('a lista continua em ordem de id',     array_column($r['mapas'], 'id'), ['zabbix:1', 'auto:103', 'auto:114', 'auto:proxy:2']);
// O de "só gerência" leva o nome do proxy, que o usuário vê junto com o host (D-03).
$doisOrfaos = ['mapas' => [['id' => 'auto:proxy:2', 'nome' => 'Só gerência: proxy-dois', 'origem' => 'auto',
    'hosts' => ['109', '110'], 'estado' => 'cego']]];
$r = FiltroPermissao::mapas($doisOrfaos, menos('109'), $topo, []);
check('"só gerência" mantém id e nome',      [$r['mapas'][0]['id'], $r['mapas'][0]['nome'], $r['mapas'][0]['hosts']],
    ['auto:proxy:2', 'Só gerência: proxy-dois', ['110']]);

// O nome do mapa do Zabbix é o do sysmap. Quem não o enxerga no Zabbix
// (compartilhamento do mapa) não o recebe aqui, mesmo vendo os hosts dele.
$r = FiltroPermissao::mapas($mapas, menos(), $topo, []);
check('sysmap que o usuário não vê: o mapa some', [array_column($r['mapas'], 'id'), tem($r, 'TETA')],
    [['auto:101', 'auto:103', 'auto:proxy:2'], false]);
$falso = ['mapas' => [['id' => 'outro:1', 'nome' => 'POP-TETA', 'origem' => 'zabbix', 'hosts' => ['104'], 'estado' => 'vivo']]];
check('origem zabbix com outro id não passa', FiltroPermissao::mapas($falso, menos(), $topo, $sysmaps), ['mapas' => []]);
$extra = ['mapas' => [$mapas['mapas'][1] + ['segredo' => 'cliente-ficticio-01']]];
check('campo fora do contrato não passa',    tem(FiltroPermissao::mapas($extra, menos(), $topo, []), 'ficticio'), false);

// Mapa aceito na mesa (origem "ia", feature 006, RF-05): o nome é o que a pessoa
// deixou e o id é um resumo dos hostids. Quem vê todos os hosts dele o recebe
// como veio. Quem perde um não o recebe: nome e id foram feitos para o conjunto
// inteiro, e refazê-los como no automático repetiria o id do mapa automático
// desses hosts, que continua na lista.
$aceito    = ['id' => 'ia:0123456789ab', 'nome' => 'Anel ALFA BETA LAMBDA', 'origem' => 'ia',
    'hosts' => ['101', '102', '114'], 'estado' => 'vivo'];
$comAceito = ['mapas' => array_merge($mapas['mapas'], [$aceito])];
$r = FiltroPermissao::mapas($comAceito, menos(), $topo, $sysmaps);
check('mapa aceito, vendo tudo: como veio, no fim', $r, $comAceito);
$r = FiltroPermissao::mapas($comAceito, menos('110'), $topo, $sysmaps);   // o oculto não é do mapa aceito
check('mapa aceito com os hosts todos à vista', end($r['mapas']), $aceito);
$r = FiltroPermissao::mapas($comAceito, menos('114'), $topo, $sysmaps);
check('mapa aceito que perde host sai da lista',
    [in_array('ia', array_column($r['mapas'], 'origem'), true), tem($r, 'ia:0123456789ab'), tem($r, 'LAMBDA')],
    [false, false, false]);
check('um id por mapa',                      array_column($r['mapas'], 'id'), ['zabbix:1', 'auto:101', 'auto:103', 'auto:proxy:2']);
check('o automático dos mesmos hosts fica como era', $r['mapas'][1],
    ['id' => 'auto:101', 'nome' => 'Vizinhança de 10.1-CRS-POP-ALFA', 'origem' => 'auto', 'hosts' => ['101', '102'], 'estado' => 'vivo']);
// Na dúvida, fecha: origem "ia" com id de automático também sai ao perder host,
// e id que o agente repetir vale uma vez só (a action escolhe o mapa pelo id).
$torto = ['mapas' => [['id' => 'auto:101', 'origem' => 'ia'] + $aceito]];
check('origem ia com id de automático: sai', FiltroPermissao::mapas($torto, menos('114'), $topo, []), ['mapas' => []]);
$repetido = ['mapas' => [$mapas['mapas'][1], ['id' => 'auto:101', 'hosts' => ['103']] + $aceito]];
check('id repetido: vale o primeiro',        FiltroPermissao::mapas($repetido, menos(), $topo, []), ['mapas' => [$mapas['mapas'][1]]]);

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
    'mapas' => [['id' => 'auto:proxy:2', 'nome' => 'Só gerência: proxy-dois'], ['id' => 'auto:7', 'nome' => 'Vizinhança de 7']],
];
$r = FiltroPermissao::semNomeDeProxy($corpo, ['1' => ['proxyid' => '1']]);
check('troca no nó, no medido_por e no mapa', [tem($r, 'proxy-dois'), array_column($r['mapas'], 'nome'), $r['nos'][3]['medido_por']],
    [false, ['Só gerência: proxy sem acesso', 'Vizinhança de 7'], ['id' => 'proxy:2', 'nome' => 'proxy sem acesso', 'estado' => 'queda']]);
check('o resto fica como veio',               [$r['nos'][0], $r['nos'][2], $r['nos'][3]['nome']], [$corpo['nos'][0], 'lixo', 'proxy:2']);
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
