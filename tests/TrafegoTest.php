<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

/**
 * Teste de Topology\Trafego (feature 015, RD-38): achar os itens de uma porta em
 * qualquer jeito de nomear item, e a conta da série e dos erros.
 *
 * Roda sem banco, sessão ou Zabbix. Dados fictícios.
 *
 * Uso:  php tests/TrafegoTest.php
 */

require dirname(__DIR__) . '/topology/Trafego.php';

use Modules\TopologiaViva\Topology\Trafego;

$falhas = 0;
function check(string $o_que, $got, $want): void {
    global $falhas;
    if ($got !== $want) {
        $falhas++;
        printf("  [FAIL] %s got=%s want=%s\n", $o_que, json_encode($got, JSON_UNESCAPED_UNICODE), json_encode($want, JSON_UNESCAPED_UNICODE));
    }
}

$id = 0;
function item(string $chave, string $nome, string $unidade = '', array $mais = []): array {
    global $id;
    return $mais + ['itemid' => (string) ++$id, 'key_' => $chave, 'name' => $nome, 'units' => $unidade, 'lastclock' => '100', 'lastvalue' => '0',
        'tags' => [], 'preprocessing' => []];
}
$passos = static fn(array ...$p): array => ['preprocessing' => array_map(static fn(array $x): array => ['type' => (string) $x[0], 'params' => (string) ($x[1] ?? '')], $p)];
$chaves = static function (array $itens, string $porta, array $a = [], array $m = []): array {
    $r = array_map(static fn(array $i): string => $i['key_'], Trafego::escolher($itens, $porta, $a, $m));
    ksort($r);
    return $r;
};

// ── Cada ambiente com o seu jeito de nomear ─────────────────────────────────
$oficial = [];
foreach ([1 => 'GE0/1', 10 => 'GE0/10', 2 => 'GE0/2'] as $n => $p) {
    $desc = $n === 2 ? 'SAIDA para GE0/1' : 'IN-MATRIZ';
    array_push($oficial,
        item("net.if.in[ifHCInOctets.$n]", "Interface $p($desc): Bits received", 'bps'),
        item("net.if.out[ifHCOutOctets.$n]", "Interface $p($desc): Bits sent", 'bps'),
        item("net.if.in.errors[ifInErrors.$n]", "Interface $p($desc): Inbound packets with errors"),
        item("net.if.out.errors[ifOutErrors.$n]", "Interface $p($desc): Outbound packets with errors"),
        item("net.if.in.discards[ifInDiscards.$n]", "Interface $p($desc): Inbound packets discarded"),
        item("net.if.speed[ifHighSpeed.$n]", "Interface $p($desc): Speed", 'bps'),
        item("net.if.status[ifOperStatus.$n]", "Interface $p($desc): Operational status"));
}
check('modelo oficial, com o nome da porta só no nome do item', $chaves($oficial, 'GE0/1'), ['entrada' => 'net.if.in[ifHCInOctets.1]',
    'erros_entrada' => 'net.if.in.errors[ifInErrors.1]', 'erros_saida' => 'net.if.out.errors[ifOutErrors.1]', 'saida' => 'net.if.out[ifHCOutOctets.1]',
    'velocidade' => 'net.if.speed[ifHighSpeed.1]']);
check('  e a porta vizinha que começa igual tem os dela', $chaves($oficial, 'GE0/10')['entrada'], 'net.if.in[ifHCInOctets.10]');

$provedor = [
    item('net.if.speed[ether1]', 'Interface ether1 (IN-CENTRO) (Speed)', 'bps'),
    item('snmp.net.out.if[ether1]', 'Interface ether1 (IN-CENTRO) (saída)', 'bps'),
    item('snmp.net.in.erros.if[ether1]', 'Interface ether1 (IN-CENTRO) (erros entrada)'),
    item('snmp.net.out.erros.if[ether1]', 'Interface ether1 (IN-CENTRO) (erros out)'),
    item('snmp.net.in.if[ether1]', 'Interface ether1 (IN-CENTRO) (entrada)', 'bps'),
    item('snmp.net.in.if[ether10]', 'Interface ether10 (ether1) (entrada)', 'bps'),
    item('snmp.net.in.if[ether1.100]', 'Interface ether1.100 () (entrada)', 'bps'),
    item('snmp.net.status.if[ether1]', 'Interface ether1 (IN-CENTRO) (status)'),
    item('lane.rx.power[ether1]', 'ether1 (RX)', 'dbm'),
    item('rx.rate.wlan[ether1]', 'RxRate ether1', 'bps'),
];
check('chave com o nome da porta, e a descrição da interface que diz IN', $chaves($provedor, 'ether1'), ['entrada' => 'snmp.net.in.if[ether1]',
    'erros_entrada' => 'snmp.net.in.erros.if[ether1]', 'erros_saida' => 'snmp.net.out.erros.if[ether1]', 'saida' => 'snmp.net.out.if[ether1]',
    'velocidade' => 'net.if.speed[ether1]']);
check('a subinterface não toma a da porta, nem o contrário', $chaves($provedor, 'ether1.100'), ['entrada' => 'snmp.net.in.if[ether1.100]']);

check('agente do Zabbix, com aspas e modo', $chaves([
    item('net.if.in["eth0"]', 'Interface eth0: Bits received', 'bps'), item('net.if.out["eth0"]', 'Interface eth0: Bits sent', 'bps'),
    item('net.if.in["eth0",errors]', 'Interface eth0: Inbound packets with errors'),
    item('net.if.in["eth0",dropped]', 'Interface eth0: Inbound packets discarded'),
], 'eth0'), ['entrada' => 'net.if.in["eth0"]', 'erros_entrada' => 'net.if.in["eth0",errors]', 'saida' => 'net.if.out["eth0"]']);

check('chave que não diz nada: vale o nome, em outra língua, e a etiqueta', $chaves([
    item('custom.a[17]', 'Tráfico entrante', 'Bps', ['tags' => [['tag' => 'puerto', 'value' => 'xe-0/0/1 (ENLACE)']]]),
    item('custom.b[17]', 'Tráfico saliente: enviados', 'Bps', ['tags' => [['tag' => 'puerto', 'value' => 'xe-0/0/1 (ENLACE)']]]),
    item('custom.c[17]', 'Errores de entrada', '', ['tags' => [['tag' => 'puerto', 'value' => 'xe-0/0/1']]]),
], 'xe-0/0/1'), ['entrada' => 'custom.a[17]', 'erros_entrada' => 'custom.c[17]', 'saida' => 'custom.b[17]']);
check('contador de octetos sem unidade', $chaves([item('ifInOctets[lag-1]', 'lag-1'), item('ifHCInOctets[lag-1]', 'lag-1'), item('ifHCOutOctets[lag-1]', 'lag-1')], 'lag-1'),
    ['entrada' => 'ifHCInOctets[lag-1]', 'saida' => 'ifHCOutOctets[lag-1]']);
check('o que ninguém sabe o que é fica sem gráfico', $chaves([item('foo[ether1]', 'ether1 A', 'x'), item('bar[ether1]', 'ether1 Bits', 'bps'),
    item('net.if.total[ether1]', 'ether1 in and out', 'bps')], 'ether1'), []);

// ── Onde a busca já errou: o item errado é pior que nenhum ──────────────────
$rede = static function (int $n, string $porta, string $desc, bool $etiquetas = true, string $molde = 'Interface %s(%s): '): array {
    $nome = sprintf($molde, $porta, $desc);
    $mais = $etiquetas ? ['tags' => [['tag' => 'component', 'value' => 'network'], ['tag' => 'description', 'value' => $desc], ['tag' => 'interface', 'value' => $porta]]] : [];
    return [item("net.if.in.discards[ifInDiscards.$n]", $nome . 'Inbound packets discarded', '', $mais), item("net.if.in.errors[ifInErrors.$n]", $nome . 'Inbound packets with errors', '', $mais),
        item("net.if.in[ifHCInOctets.$n]", $nome . 'Bits received', 'bps', $mais), item("net.if.out[ifHCOutOctets.$n]", $nome . 'Bits sent', 'bps', $mais),
        item("net.if.speed[ifHighSpeed.$n]", $nome . 'Speed', 'bps', $mais)];
};
$da = static fn(int $n): array => ['entrada' => "net.if.in[ifHCInOctets.$n]", 'erros_entrada' => "net.if.in.errors[ifInErrors.$n]", 'saida' => "net.if.out[ifHCOutOctets.$n]", 'velocidade' => "net.if.speed[ifHighSpeed.$n]"];
check('a descrição do membro é o nome do LAG', $chaves([...$rede(1, 'GE0/0/1', 'Eth-Trunk1'), ...$rede(2, 'Eth-Trunk1', 'UPLINK')], 'Eth-Trunk1'), $da(2));
check('  e o LAG sem item não ganha o do membro', $chaves($rede(1, 'Gi0/1', 'Po1'), 'Po1'), []);
foreach (['ERRO (CRC) LINK', 'a) IN erros', 'LINK (SP) - fila limite', 'Speed (1G) test', 'SAIDA max'] as $desc) {
    check("descrição que engana: $desc", [$chaves($rede(1, 'Gi0/1', $desc), 'Gi0/1'), $chaves($rede(1, 'Gi0/1', $desc, false), 'Gi0/1')], [$da(1), $da(1)]);
}
check('descrição sem parênteses', $chaves($rede(1, 'Gi0/1', 'LINK COM ERRO', false, 'Interface %s - %s: '), 'Gi0/1'), $da(1));
check('  que cita a porta do outro lado, sem item', $chaves($rede(1, 'Gi0/1', 'LINK Gi0/2', false, 'Interface %s - %s: '), 'Gi0/2'), []);
foreach ([['LAN 2', 'LAN'], ['Intel(R) Gigabit #2', 'Intel(R) Gigabit'], ['ether1 VIVO', 'ether1']] as [$outra, $esta]) {
    foreach ([true, false] as $com) {
        check("$outra não é $esta" . ($com ? '' : ', sem etiqueta'), $chaves([...$rede(1, $outra, '', $com), ...$rede(2, $esta, '', $com)], $esta), $da(2));
    }
}
check('a porta citada no nome do adaptador de outra', $chaves($rede(1, 'vmxnet3 Ethernet Adapter', 'LAN'), 'Ethernet'), []);
check('porta "2", e o item de índice 2 é da porta "1"', $chaves([...$rede(2, '1', 'x'), ...$rede(3, '2', 'x'), item('ifHCInOctets[2]', 'Porta 1 octets', '', ['tags' => [['tag' => 'interface', 'value' => '1']]])], '2'), $da(3));
check('resumo, IPv6, QoS e contrato não tomam o lugar do tráfego', $chaves([...$rede(1, 'Gi0/1', ''), item('net.if.in.max[Gi0/1]', 'Bits received, max 1h', 'bps'),
    item('p95.in[Gi0/1]', '95th percentile in', 'bps'), item('ipv6.in[Gi0/1]', 'IPv6 bits received', 'bps'), item('cbqos.out[Gi0/1,VOICE]', 'out', 'bps'),
    item('contrato.in[Gi0/1]', 'CIR in', 'bps'), item('erro.in[Gi0/1]', 'Inbound error rate', '%')], 'Gi0/1'), $da(1));
check('a direção é a do nome, e não a da descrição no fim', $chaves([item('oid.6[17]', 'eth0 traffic in (OUT-SP)', 'bps'), item('oid.10[17]', 'eth0 traffic out (OUT-SP)', 'bps')], 'eth0'),
    ['entrada' => 'oid.6[17]', 'saida' => 'oid.10[17]']);
check('"in bps" não é entrada', $chaves([item('net.if.total["eth0"]', 'Interface eth0: Total traffic in bps', 'bps'), item('b[1]', 'eth0 Outbound traffic in bps', 'bps')], 'eth0'), ['saida' => 'b[1]']);
check('"velocidade de download" é tráfego', $chaves([item('w.a[eth0]', 'Velocidade de download', 'Mbps'), item('w.b[eth0]', 'Velocidade de upload', 'Mbps')], 'eth0'), ['entrada' => 'w.a[eth0]', 'saida' => 'w.b[eth0]']);
check('pacotes e erros por segundo não viram bits', $chaves([item('x.in[p1]', 'p1 traffic in', 'pps'), item('y.in[p1]', 'p1 traffic in', 'ops/s')], 'p1'), []);
check('entre dois que servem, o que está sendo lido', $chaves([item('a.in[p1]', 'p1', 'bps', ['lastclock' => '0']), item('b.in[p1]', 'p1', 'bps')], 'p1'), ['entrada' => 'b.in[p1]']);

// ── O que uma pessoa associou, e o que isso ensina ──────────────────────────
$estranho = [item('wan.a[ether1]', 'WAN A ether1'), item('wan.b[ether1]', 'WAN B ether1'), item('snmp.net.in.if[ether1]', 'Interface ether1 () (entrada)', 'bps')];
check('associado vence a evidência', $chaves($estranho, 'ether1', ['entrada' => 'wan.a[ether1]', 'saida' => 'wan.b[ether1]', 'outro' => 'x']),
    ['entrada' => 'wan.a[ether1]', 'saida' => 'wan.b[ether1]']);
$modelo = [['papel' => 'saida', 'chave' => 'wan.b[{porta}]'], ['papel' => 'entrada', 'chave' => 'nao.ha[{porta}]']];
check('  o que uma associação ensinou ao contrário não troca a entrada pela saída nas outras', $chaves($provedor, 'ether1', [], [['papel' => 'entrada', 'chave' => 'snmp.net.out.if[{porta}]']])['entrada'], 'snmp.net.in.if[ether1]');
check('a chave que a associação ensinou serve a outra porta, se o item existe', $chaves($estranho, 'ether1', [], $modelo),
    ['entrada' => 'snmp.net.in.if[ether1]', 'saida' => 'wan.b[ether1]']);
check('e o contrato diz que foi uma pessoa', Trafego::escolher($estranho, 'ether1', [], $modelo)['saida']['associado'] ?? false, true);
check('chaves a pedir pelo nome exato', Trafego::chaves('ether2', ['entrada' => 'wan.a[ether1]'], $modelo), ['wan.a[ether1]', 'wan.b[ether2]', 'nao.ha[ether2]']);

// ── A série ─────────────────────────────────────────────────────────────────
$h = static fn(array $valores, int $cada = 60, int $de = 0): array => array_map(static fn($v, $i): array => ['clock' => (string) ($de + $i * $cada), 'value' => (string) $v], $valores, array_keys($valores));
$serie = static function (array $papeis, array $linhas, int $de, int $ate, int $pontos = 300, bool $horas = false): array {
    $itens = $por = [];
    foreach ($papeis as $papel => $item) {
        $itens[$papel] = $item;
        $por[$item['itemid']] = $linhas[$papel];
    }
    return Trafego::serie($itens, $por, $horas, $de, $ate, $pontos);
};
$bps = item('a', 'a', 'bps');
$s = $serie(['entrada' => $bps, 'saida' => item('b', 'b', 'Bps')], ['entrada' => $h([100, 200, 300]), 'saida' => $h([10, 20, 30])], 0, 120);
check('bit/s fica, byte/s vira bit/s', $s['pontos'], [[0, 100, 80, 100, 80, null, null], [60, 200, 160, 200, 160, null, null], [120, 300, 240, 300, 240, null, null]]);
foreach (['bps' => 5, 'Kbps' => 5e3, 'Mbps' => 5e6, 'kbit/s' => 5e3, 'Mb/s' => 5e6, 'Gbps' => 5e9, 'MB/s' => 4e7, 'KiB/s' => 40960, 'Bps' => 40] as $unidade => $quer) {
    check("a unidade $unidade", array_column($serie(['entrada' => item('u.in[x]', 'x traffic in', $unidade)], ['entrada' => $h([5, 5])], 0, 60)['pontos'], 1), [(int) $quer, (int) $quer]);
}
check('a velocidade da porta', [Trafego::velocidade(item('a', 'Speed', 'bps', ['lastvalue' => '1000000000'])), Trafego::velocidade(item('a', 'Speed', 'Mbps', ['lastvalue' => '1000'])),
    Trafego::velocidade(item('ifHighSpeed.1', 'Speed', '', ['lastvalue' => '1000'])), Trafego::velocidade(item('a', 'Speed', 'bps')), Trafego::velocidade(null)], [1e9, 1e9, 1e9, null, null]);
check('sem item de erro não há conta de erro', $s['erros'], null);
$s = $serie(['entrada' => $bps], ['entrada' => $h([0, 100, 500, 100], 10)], 0, 40, 2);
check('resumido: média do trecho, com o pico', $s['pontos'], [[5, 50, null, 100, null, null, null], [25, 300, null, 500, null, null, null]]);
check('contador que só sobe vira taxa, e o reinício do equipamento não vira pico', array_column($serie(['entrada' => item('ifHCInOctets[x]', 'x')],
    ['entrada' => $h([1000, 1600, 100, 700])], 0, 180)['pontos'], 1), [80, 80]);
check('mudança simples com o multiplicador 8 já é bit', array_column($serie(['entrada' => item('ifHCInOctets[x]', 'x', '', $passos([9], [1, 8]))],
    ['entrada' => $h([600, 1200])], 0, 60)['pontos'], 1), [20]);

// Erros por segundo: 2/s por um minuto são 120, mesmo que o item só guarde o que muda.
$taxa = item('e', 'e', '', $passos([10]));
$e = static fn(array $s): array => [$s['erros'], array_values(array_filter(array_column($s['pontos'], 5)))];
check('erros por segundo viram conta', $e($serie(['erros_entrada' => $taxa], ['erros_entrada' => $h([0, 2, 0, 0])], 0, 180)), [['entrada' => 120, 'saida' => null], [120.0]]);
check('  o item que descarta repetidos: 1/s guardado uma vez, e 0 três minutos depois', $serie(['erros_entrada' => $taxa],
    ['erros_entrada' => [['clock' => '0', 'value' => '1'], ['clock' => '180', 'value' => '0']]], 0, 600)['erros'], ['entrada' => 180, 'saida' => null]);
check('  e um buraco de uma hora não vira uma hora de erros', $serie(['erros_saida' => $taxa],
    ['erros_saida' => [['clock' => '0', 'value' => '1'], ['clock' => '3600', 'value' => '0']]], 0, 3600)['erros'], ['entrada' => null, 'saida' => 300]);
check('  o multiplicador copiado do tráfego não infla a conta', $serie(['erros_entrada' => item('e', 'e', '', $passos([1, 8], [10]))],
    ['erros_entrada' => $h([16, 0])], 0, 60)['erros'], ['entrada' => 120, 'saida' => null]);
check('  contador de erros do equipamento: a diferença', $serie(['erros_entrada' => item('ifInErrors[x]', 'x')], ['erros_entrada' => $h([50, 50, 57, 3, 4])], 0, 300)['erros'],
    ['entrada' => 8, 'saida' => null]);

// Tendências: uma linha por hora.
$t = static fn(array $linhas): array => array_map(static fn(array $l, int $i): array => ['clock' => (string) ($i * 3600), 'num' => (string) $l[0], 'value_avg' => (string) $l[1], 'value_max' => (string) $l[2]], $linhas, array_keys($linhas));
$descarta = item('e', 'e', '', $passos([10], [20, '3m']));
$s = $serie(['entrada' => $bps, 'erros_entrada' => $descarta], ['entrada' => $t([[120, 100, 900], [120, 200, 300]]), 'erros_entrada' => $t([[21, 0.5, 7], [20, 0, 0]])], 0, 7200, 300, true);
check('tendências: média, pico e o meio da hora', array_map(static fn(array $p): array => [$p[0], $p[1], $p[3]], $s['pontos']), [[1800, 100, 900], [5400, 200, 300]]);
check('  21 leituras guardadas, a meio erro por segundo, uma a cada 30 s', $s['erros'], ['entrada' => 315, 'saida' => null]);
check('  o trecho nunca é menor que uma hora, e a linha se parte só depois de três', [$s['passo'], $s['lacuna'], $s['fonte']], [3600, 10800, 'tendencias']);
check('  o item de erros lido menos vezes que o tráfego conta o mesmo', $serie(['entrada' => $bps, 'erros_entrada' => $taxa],
    ['entrada' => $t([[60, 1, 1], [60, 1, 1]]), 'erros_entrada' => $t([[12, 1, 1], [12, 1, 1]])], 0, 7200, 300, true)['erros'], ['entrada' => 7200, 'saida' => null]);
check('  o trecho menor que a hora mostra a hora em que ele está', array_map(static fn(array $p): array => [$p[0], $p[1]], $serie(['entrada' => $bps], ['entrada' => $t([[60, 7, 9], [60, 8, 9]])], 600, 1500, 300, true)['pontos']), [[1500, 7]]);
check('sem leitura nenhuma', $serie(['entrada' => $bps], ['entrada' => []], 0, 60)['pontos'], []);

printf("  TrafegoTest: %d falha(s)\n", $falhas);
exit($falhas ? 1 : 0);
