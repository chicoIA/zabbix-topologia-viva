<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Topology;

/**
 * Trafego: de que itens do Zabbix sai o gráfico de uma porta, e a série dele
 * (feature 015, RD-38). Classe pura: os itens e as linhas de histórico entram
 * prontos, como a API os devolve.
 *
 * Não há aqui chave de template nenhum. O item diz o que é por si: a unidade, as
 * palavras da chave, as do nome e a etiqueta. As palavras são as que os
 * templates usam em inglês, português, espanhol e alemão. Quem não se encaixa
 * fica sem gráfico, e uma pessoa associa o item (RF-07).
 */
final class Trafego {

    public const PAPEIS = ['entrada', 'saida', 'erros_entrada', 'erros_saida'];

    /** Onde o nome da porta entra na chave que uma associação ensina (agente/trafego.py usa a mesma marca). */
    public const MARCA = '{porta}';

    private const ENTRADA = ['in', 'input', 'inbound', 'incoming', 'ingress', 'rx', 'received', 'receive', 'recv', 'download',
        'entrada', 'entrante', 'entrantes', 'recebido', 'recebidos', 'recebida', 'recibido', 'recibidos', 'eingehend', 'eingehende', 'eingehender', 'eingehendes', 'empfangen'];
    private const SAIDA = ['out', 'output', 'outbound', 'outgoing', 'egress', 'tx', 'sent', 'send', 'transmitted', 'transmit', 'upload',
        'saida', 'saidas', 'salida', 'saliente', 'salientes', 'enviado', 'enviados', 'enviada', 'transmitido', 'transmitidos', 'ausgehend', 'ausgehende', 'ausgehender', 'ausgehendes', 'gesendet'];
    private const ERRO = ['error', 'errors', 'err', 'errs', 'erro', 'erros', 'errores', 'fehler'];
    private const TRAFEGO = ['octet', 'octets', 'octetos', 'byte', 'bytes', 'bit', 'bits', 'traffic', 'trafego', 'trafico', 'throughput',
        'bandwidth', 'banda', 'consumo', 'datenverkehr'];
    private const VELOCIDADE = ['speed', 'highspeed', 'velocidade', 'velocidad', 'geschwindigkeit'];
    /** Conta pacotes, e não bits. Mas "packets with errors" é erro. */
    private const PACOTE = ['packet', 'packets', 'pacote', 'pacotes', 'paquetes', 'pps'];
    /** O que também tem entrada e saída, e às vezes até bit por segundo, e não é o consumo da porta: parte dele, um resumo ou outra medida. */
    private const OUTRA_COISA = ['unicast', 'multicast', 'broadcast', 'discard', 'discards', 'discarded', 'descarte', 'descartes', 'descartado', 'descartados', 'drop', 'drops', 'dropped', 'power', 'potencia',
        'signal', 'sinal', 'utilization', 'utilizacao', 'util', 'percent', 'queue', 'fila', 'limit', 'limite', 'threshold', 'limiar',
        'maximo', 'minimo', 'max', 'min', 'maximum', 'minimum', 'peak', 'pico', 'average', 'avg', 'media', 'mean', 'percentile', 'percentil',
        'forecast', 'capacity', 'cir', 'pir', 'qos', 'cbqos', 'ipv', 'phy', 'overruns', 'status', 'temperature', 'temperatura', 'voltage'];

    /** Quanto um valor de erros por segundo vale depois dele, se o seguinte demorar. Acima disso é falta de leitura. */
    // ponytail: item lido a cada mais de 5 min conta erro a menos; trocar pelo intervalo do item se aparecer algum.
    private const VALE_S = 300;

    /**
     * O item de cada papel, entre os candidatos do equipamento, mais a "velocidade" da porta.
     * O que uma pessoa associou vence; depois, a chave que uma associação ensinou; por último, a evidência.
     *
     * @param array $itens      como item.get os devolve, com "tags" e "preprocessing"
     * @param array $associados papel => chave
     * @param array $modelos    [['papel' => …, 'chave' => 'foo.rx[{porta}]'], …]
     */
    public static function escolher(array $itens, string $porta, array $associados = [], array $modelos = []): array {
        $por_chave = [];
        foreach ($itens as $item) {
            $por_chave[$item['key_']] ??= $item;
        }
        $achados = $notas = [];
        foreach ($itens as $item) {
            [$papel, $nota] = self::papel($item, $porta);
            // O empate vai para o id menor: a mesma pergunta tem sempre a mesma resposta.
            if ($papel !== null && ($nota > ($notas[$papel] ?? -1)
                    || ($nota === $notas[$papel] && (int) $item['itemid'] < (int) $achados[$papel]['itemid']))) {
                $achados[$papel] = $item;
                $notas[$papel]   = $nota;
            }
        }
        foreach ($modelos as $modelo) {
            $chave = str_replace(self::MARCA, $porta, $modelo['chave']);
            // O que se aprendeu em uma porta não desmente o item de outra que diz, por si, que é o contrário.
            if (in_array($modelo['papel'], self::PAPEIS, true) && isset($por_chave[$chave])
                    && in_array(self::papel($por_chave[$chave], $porta)[0], [null, $modelo['papel']], true)) {
                $achados[$modelo['papel']] = $por_chave[$chave] + ['associado' => true];
            }
        }
        foreach ($associados as $papel => $chave) {
            if (in_array($papel, self::PAPEIS, true) && isset($por_chave[$chave])) {
                $achados[$papel] = $por_chave[$chave] + ['associado' => true];
            }
        }
        return $achados;
    }

    /** As chaves que o módulo pede pelo nome exato: as associadas e as que os modelos dão para esta porta. */
    public static function chaves(string $porta, array $associados, array $modelos): array {
        $chaves = array_values($associados);
        foreach ($modelos as $modelo) {
            $chaves[] = str_replace(self::MARCA, $porta, $modelo['chave']);
        }
        return array_values(array_unique($chaves));
    }

    /** [papel, nota] do item para esta porta, ou [null, 0]: é de outra porta, ou de outra coisa. */
    private static function papel(array $item, string $porta): array {
        $nada = [null, 0];
        [$funcao, $parametros] = self::partes($item['key_']);
        [$nome, $final] = self::semDescricao($item, $porta);
        $etiqueta = self::naEtiqueta($item['tags'] ?? [], $porta);

        // De porta que se chama "2", o parâmetro 2 pode ser o índice de outra: vale menos que a etiqueta e que o nome. E o item cuja
        // etiqueta diz que é de outra porta só cita esta.
        $nota = max(in_array($porta, $parametros, true) ? (ctype_digit($porta) ? 60 : 300) : 0, $etiqueta ?? 0,
            $etiqueta === null ? 0 : self::cita(strpbrk($porta, '()') !== false ? $item['name'] : $nome, $porta));
        if ($nota === 0) {
            return $nada;
        }

        $outros  = implode(' ', array_diff($parametros, [$porta]));
        $nome    = str_replace($porta, ' ', self::fim($nome, $porta));
        $palavras = array_merge(...array_map([self::class, 'palavras'], [$funcao, $outros, $final, $nome]));
        $tem     = static fn(array $lista): bool => array_intersect($palavras, $lista) !== [];

        $unidade = self::unidade($item['units'] ?? '');
        // A chave é escrita por quem fez o template, e vale mais que o nome, que a pessoa muda. O último parêntese só decide quando o
        // nome não diz nada: em "eth0 traffic in (OUT-SP)" ele é a descrição.
        $entra = null;
        foreach ([$funcao, $outros, $nome, $final] as $i => $texto) {
            $p = self::palavras($texto);
            [$e, $s] = [array_intersect($p, self::ENTRADA) !== [], array_intersect($p, self::SAIDA) !== []];
            if ($e !== $s) {
                $entra = $e;
                $nota += 8 - 2 * $i;
                break;
            }
        }
        if ($entra === null) {
            return $tem(self::VELOCIDADE) && !$tem(self::ERRO) && !$tem(self::OUTRA_COISA) && !$tem(self::PACOTE) ? ['velocidade', $nota] : $nada;
        }
        $nota += (int) ($item['lastclock'] ?? 0) > 0 ? 40 : 0;   // o que está sendo lido, antes do que parou
        $unidade_dita = ltrim(trim($item['units'] ?? ''), '!');
        if ($tem(self::OUTRA_COISA) || $unidade_dita === '%') {
            return $nada;
        }
        if ($tem(self::ERRO)) {
            return [$entra ? 'erros_entrada' : 'erros_saida', $nota];
        }
        // Unidade por segundo que não é bit nem byte é outra medida, e não um contador.
        if ($tem(self::PACOTE) || ($unidade === null && (!$tem(self::TRAFEGO) || preg_match('/\/s$|ps$/i', $unidade_dita) === 1))) {
            return $nada;
        }
        if (in_array('rate', $palavras, true) && !$tem(self::TRAFEGO)) {
            return $nada;   // a taxa em que o rádio modula, e não o que passa por ele
        }
        // O contador de 64 bits não dá a volta em segundos, como o de 32.
        return [$entra ? 'entrada' : 'saida', $nota + ($unidade !== null ? 20 : 0) + (in_array('hc', $palavras, true) ? 1 : 0)];
    }

    /** `net.if.in["eth0",errors]` → ['net.if.in', ['eth0', 'errors']]. */
    private static function partes(string $chave): array {
        $abre = strpos($chave, '[');
        if ($abre === false) {
            return [$chave, []];
        }
        $dentro = preg_replace('/\]\s*$/', '', substr($chave, $abre + 1));
        preg_match_all('/"((?:[^"\\\\]|\\\\.)*)"|([^,]+)/u', $dentro, $m, PREG_SET_ORDER);
        $partes = array_map(static fn(array $p): string => isset($p[2]) ? trim($p[2]) : str_replace('\\"', '"', $p[1]), $m);

        // Nome de porta com vírgula, sem aspas: vale também o texto inteiro.
        return [substr($chave, 0, $abre), array_values(array_unique([...$partes, trim($dentro)]))];
    }

    /** As palavras de um texto, sem acento e em minúsculas: `ifHCInOctets` → if, hc, in, octets. */
    private static function palavras(string $texto): array {
        $partes = preg_split('/[^\p{L}]+|(?<=\p{Ll})(?=\p{Lu})|(?<=\p{Lu})(?=\p{Lu}\p{Ll})/u', $texto, -1, PREG_SPLIT_NO_EMPTY) ?: [];

        return array_map(static fn(string $p): string => strtr(mb_strtolower($p), ['á' => 'a', 'â' => 'a', 'ã' => 'a', 'é' => 'e', 'ê' => 'e',
            'í' => 'i', 'ó' => 'o', 'ô' => 'o', 'õ' => 'o', 'ú' => 'u', 'ç' => 'c']), $partes);
    }

    /**
     * [o nome sem a descrição da interface, o último parêntese dele]. A descrição é texto livre ("IN-MATRIZ", "LINK COM ERRO") e
     * enganaria. Ela costuma vir entre parênteses, colada na porta ou não, e às vezes com parênteses dentro; a etiqueta também a diz.
     */
    private static function semDescricao(array $item, string $porta): array {
        $nome  = $item['name'];
        $final = preg_match('/\(([^()]*)\)\s*$/u', $nome, $m) === 1 ? $m[1] : '';
        foreach ($item['tags'] ?? [] as $etiqueta) {
            if (self::descreve($etiqueta) && mb_strlen(trim($etiqueta['value'] ?? '')) > 1 && trim($etiqueta['value']) !== $porta) {
                $nome = str_replace(trim($etiqueta['value']), ' ', $nome);
            }
        }
        $nome = preg_replace('/(?<=' . preg_quote($porta, '/') . ')\(.*\)/u', ' ', $nome) ?? $nome;
        $nome = preg_replace('/\((?:[^()]++|(?R))*\)/u', ' ', $nome) ?? $nome;
        // "in bps", "in Bits/s": aqui o "in" é preposição.
        $nome = preg_replace('/\bin\s+(?=[kmgt]?i?(?:bits?|bytes?|bps|b\/s)\b)/iu', ' ', $nome) ?? $nome;

        return [$nome, $final];
    }

    /** De "Interface Gi0/1 - LINK COM ERRO: Bits received", o fim: o que vem antes, com a porta, é ela e a descrição dela. */
    private static function fim(string $nome, string $porta): string {
        $corte = strrpos($nome, ': ');
        if ($corte === false || !self::cita(substr($nome, 0, $corte), $porta)
                || array_intersect(self::palavras(substr($nome, $corte)), [...self::ENTRADA, ...self::SAIDA, ...self::VELOCIDADE]) === []) {
            return $nome;
        }
        return substr($nome, $corte);
    }

    private static function descreve(array $etiqueta): bool {
        return preg_match('/desc|alias|coment|comment/i', (string) ($etiqueta['tag'] ?? '')) === 1;
    }

    /** O quanto o texto cita a porta, e não outra que começa igual: `ether1` não é `ether10`, `ae1` não é `ae1.100`, `LAN` não é `LAN 2`. */
    private static function cita(string $texto, string $porta): int {
        // "Interface X …" é da X; o que vem depois pode citar a do outro lado.
        $inicio = preg_match('/^\s*Interface\s/iu', $texto) === 1 ? '^\s*Interface\s+\[?' : '';
        if (preg_match('/' . $inicio . '(?<![\p{L}\d._\/:-])' . preg_quote($porta, '/') . '(?![\p{L}\d_\/-]|[.:]\d|\s+#?\d)(\s+\p{L})?/u', $texto, $m) !== 1) {
            return 0;
        }
        return isset($m[1]) ? 90 : 100;   // seguida de uma palavra, pode ser o começo do nome de outra
    }

    /**
     * O quanto uma etiqueta do item é a porta, sozinha ou com a descrição dela entre parênteses. A que é só a descrição não conta. Null: a
     * etiqueta que diz de que interface é o item diz outra.
     */
    private static function naEtiqueta(array $etiquetas, string $porta): ?int {
        $nota  = 0;
        $outra = false;
        foreach ($etiquetas as $etiqueta) {
            $valor = trim((string) ($etiqueta['value'] ?? ''));
            if (!self::descreve($etiqueta)) {
                $desta = $valor === $porta ? 200 : (strncmp($valor, $porta . ' (', strlen($porta) + 2) === 0 ? 150 : 0);
                $nota  = max($nota, $desta);
                $outra = $outra || ($desta === 0 && preg_match('/(interface|ifname|porta?|puerto)$/i', trim((string) ($etiqueta['tag'] ?? ''))) === 1);
            }
        }
        return $nota === 0 && $outra ? null : $nota;
    }

    /** Quantos bits vale um da unidade, se ela já é por segundo: bps, Mbps, kbit/s, KB/s, MiB/s. Null: ela não diz. */
    private static function unidade(string $unidade): ?float {
        if (preg_match('/^([kKmMgGtT]?)(i?)(?:(b(?:its?)?)|(B(?:ytes?)?|bytes?))(?:ps|\/s)$/', ltrim(trim($unidade), '!'), $m) !== 1) {
            return null;
        }
        $vezes = ['' => 0, 'k' => 1, 'm' => 2, 'g' => 3, 't' => 4][strtolower($m[1])];

        return ($m[2] === 'i' ? 1024 : 1000) ** $vezes * (($m[4] ?? '') === '' ? 1.0 : 8.0);
    }

    /** A velocidade da porta em bit/s, ou null. O `ifHighSpeed` cru vem em Mb/s. */
    public static function velocidade(?array $item): ?float {
        $valor = (float) ($item['lastvalue'] ?? 0);
        if ($valor <= 0) {
            return null;
        }
        $cru = ($item['units'] ?? '') === '' && in_array(1, array_map('intval', array_column($item['preprocessing'] ?? [], 'type')), true) === false
            && stripos($item['key_'] . $item['name'], 'highspeed') !== false;

        return $valor * (self::unidade($item['units'] ?? '') ?? ($cru ? 1e6 : 1.0));
    }

    /**
     * O que o número do item é, e por quanto se multiplica para dar bit/s, ou erro:
     *   taxa      já é por segundo;
     *   variacao  quanto mudou desde a leitura anterior;
     *   total     o contador do equipamento, que só sobe.
     * O pré-processamento diz qual, quando a unidade não diz.
     */
    private static function natureza(array $item, bool $erro): array {
        $natureza = 'total';
        $vezes    = 1.0;
        foreach ($item['preprocessing'] ?? [] as $passo) {
            switch ((int) $passo['type']) {
                case 1:   // multiplicador
                    $vezes *= is_numeric($passo['params'] ?? null) ? (float) $passo['params'] : 1.0;
                    break;
                case 9:   // mudança simples
                    $natureza = 'variacao';
                    break;
                case 10:  // mudança por segundo
                    $natureza = 'taxa';
            }
        }
        if ($erro) {
            // Erro se conta em unidades: um multiplicador, de quem copiou o item de tráfego, inflaria a conta.
            return [$natureza, $vezes > 0 ? 1 / $vezes : 1.0];
        }
        $unidade = self::unidade($item['units'] ?? '');
        if ($unidade !== null) {
            return ['taxa', $unidade];
        }
        $bits = $vezes === 8.0 || array_intersect(self::palavras($item['key_'] . ' ' . $item['name']), ['bit', 'bits']) !== [];

        return [$natureza, $bits ? 1.0 : 8.0];
    }

    /**
     * A série do gráfico, em até $pontos trechos, no formato do contrato.
     *
     * @param array $papeis de escolher()
     * @param array $linhas itemid => linhas de history.get ou de trend.get
     * @param bool  $horas  as linhas são tendências, de uma hora cada
     */
    public static function serie(array $papeis, array $linhas, bool $horas, int $de, int $ate, int $pontos): array {
        $passo = max(1, (int) ceil(($ate - $de) / $pontos));
        if ($horas) {
            $passo = (int) ceil($passo / 3600) * 3600;
        }

        // Nas tendências, quantas leituras cabem em uma hora quem diz é a própria linha; se o item descarta as repetidas, o tráfego.
        $lidos = 1;
        foreach (['entrada', 'saida'] as $papel) {
            foreach ($horas ? $linhas[$papeis[$papel]['itemid'] ?? ''] ?? [] : [] as $linha) {
                $lidos = max($lidos, (int) $linha['num']);
            }
        }

        $trechos = $relogios = $total = [];
        foreach (self::PAPEIS as $coluna => $papel) {
            if (!isset($papeis[$papel])) {
                continue;
            }
            $erro   = $coluna > 1;
            $deste  = $linhas[$papeis[$papel]['itemid']] ?? [];
            usort($deste, static fn(array $a, array $b): int => (int) $a['clock'] <=> (int) $b['clock']);
            $total += $erro ? [$papel => 0.0] : [];
            $descarta = array_intersect(array_map('intval', array_column($papeis[$papel]['preprocessing'] ?? [], 'type')), [19, 20]) !== [];
            foreach (self::amostras($deste, self::natureza($papeis[$papel], $erro), $erro, $horas, $ate, $descarta ? $lidos : null) as [$clock, $valor, $pico]) {
                if ($horas) {
                    // A hora que só encosta no período vale pelo pedaço que está nele.
                    $dentro = min($ate, $clock + 1800) - max($de, $clock - 1800);
                    if ($dentro <= 0) {
                        continue;
                    }
                    $valor *= $erro ? $dentro / 3600 : 1;
                    $clock = min($ate, max($de, $clock));
                }
                elseif ($clock < $de || $clock > $ate) {
                    continue;
                }
                $i = intdiv($clock - $de, $passo);
                $trechos[$i][$coluna][] = $valor;
                $trechos[$i]['pico'][$coluna] = max($pico, $trechos[$i]['pico'][$coluna] ?? 0.0);
                $trechos[$i]['clock'][] = $clock;
                if ($erro) {
                    $total[$papel] += $valor;
                }
                else {
                    $relogios[$coluna][] = $clock;
                }
            }
        }
        ksort($trechos);

        $lista = [];
        foreach ($trechos as $t) {
            $media  = static fn(int $c): ?int => isset($t[$c]) ? (int) round(array_sum($t[$c]) / count($t[$c])) : null;
            $pico   = static fn(int $c): ?int => isset($t[$c]) ? (int) round($t['pico'][$c]) : null;
            $soma   = static fn(int $c): ?float => isset($t[$c]) ? round(array_sum($t[$c]), 2) : null;
            $lista[] = [(int) round(array_sum($t['clock']) / count($t['clock'])), $media(0), $media(1), $pico(0), $pico(1), $soma(2), $soma(3)];
        }

        return [
            'de' => $de, 'ate' => $ate, 'passo' => $passo,
            // Sem leitura por mais que isto, a linha se parte. O item que só guarda o que muda fica alguns minutos calado.
            'lacuna' => max(600, 3 * $passo, 3 * self::intervalo($relogios)),
            'fonte'  => $horas ? 'tendencias' : 'historico',
            'pontos' => $lista,
            'erros'  => $total ? ['entrada' => self::inteiro($total, 'erros_entrada'), 'saida' => self::inteiro($total, 'erros_saida')] : null,
        ];
    }

    private static function inteiro(array $total, string $papel): ?int {
        return isset($total[$papel]) ? (int) round($total[$papel]) : null;
    }

    /** O intervalo do meio entre duas leituras seguidas do tráfego. */
    private static function intervalo(array $relogios): int {
        $vaos = [];
        foreach ($relogios as $clocks) {
            for ($i = 1, $n = count($clocks); $i < $n; $i++) {
                $vaos[] = $clocks[$i] - $clocks[$i - 1];
            }
        }
        sort($vaos);

        return $vaos ? $vaos[intdiv(count($vaos), 2)] : 0;
    }

    /** [[clock, valor, pico], …]: em bit/s ou, de erro, em erros contados. */
    private static function amostras(array $linhas, array $natureza, bool $erro, bool $horas, int $ate, ?int $por_hora): array {
        [$natureza, $vezes] = $natureza;
        $sai = [];
        foreach ($linhas as $i => $linha) {
            $clock = (int) $linha['clock'];
            $valor = (float) ($horas ? $linha['value_avg'] : $linha['value']) * $vezes;
            $pico  = $horas ? (float) $linha['value_max'] * $vezes : $valor;
            $antes = $linhas[$i - 1] ?? null;
            $vao   = $antes === null ? 0 : $clock - (int) $antes['clock'];
            if ($natureza !== 'taxa') {
                if ($vao <= 0 && !($horas && $natureza === 'variacao')) {
                    continue;   // sem a leitura anterior não se sabe quanto mudou
                }
                if ($natureza === 'total') {
                    $mudou = $valor - (float) ($horas ? $antes['value_avg'] : $antes['value']) * $vezes;
                    if ($mudou < 0) {
                        continue;   // o equipamento reiniciou, ou o contador deu a volta
                    }
                }
                else {
                    $mudou = $horas ? $valor * (int) $linha['num'] : $valor;
                    $vao   = $horas ? 3600 : $vao;
                }
                $valor = $pico = $erro ? $mudou : $mudou / $vao;
            }
            elseif ($erro) {
                // Erros por segundo, em conta: o valor vale até a leitura seguinte. O item que só guarda o que muda deixou de
                // guardar as iguais a ele.
                $ate_quando = (int) ($linhas[$i + 1]['clock'] ?? min($ate, $clock + max(60, $vao)));
                $valor = $pico = $valor * ($horas ? 3600 * (int) $linha['num'] / max(1, $por_hora ?? (int) $linha['num']) : min(self::VALE_S, max(0, $ate_quando - $clock)));
            }
            $sai[] = [$horas ? $clock + 1800 : $clock, $valor, $pico];
        }
        return $sai;
    }
}
