<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Actions;

use API;
use Modules\TopologiaViva\Topology\ClienteAgente;
use Modules\TopologiaViva\Topology\Trafego;

/**
 * TopologiaVivaTrafego (topologia.viva.trafego): o tráfego e os erros de uma
 * porta, para o gráfico do dossiê da ligação (feature 015, RD-38). Contrato em
 * _reversa_forward/015-trafego-no-dossie/roadmap.md, seção 2.
 *
 * Só leitura, e tudo pela API do Zabbix, que aplica a permissão de quem pede:
 * daqui não sai item de host que a pessoa não enxerga. O agente só diz o que
 * uma pessoa associou e os outros hosts do mesmo equipamento (RD-02); sem ele, o
 * gráfico sai do mesmo jeito, com o que o host pedido tem.
 *
 * Pedido (GET):
 *   host      hostid
 *   porta     nome da interface, como o mapa a mostra
 *   de, ate   o período, em segundos desde 1970
 *   pontos    50 a 800, em quantos trechos resumir
 *   procurar  em vez da série, os itens numéricos do host com este texto
 */
class TopologiaVivaTrafego extends NetworkTopologyController {

    /** Até aqui vale o histórico, leitura por leitura; acima, as tendências, que são de uma hora. */
    private const HISTORICO_S = 2 * 86400;

    /** Item lido a cada segundo encheria a memória: com tantas linhas, somados todos os itens, valem as tendências. */
    private const MAX_LINHAS = 60000;

    private const MAX_ITENS = 10000;

    private const MAX_ACHADOS = 50;

    private const CAMPOS = ['itemid', 'hostid', 'name', 'key_', 'units', 'value_type', 'status', 'lastclock', 'lastvalue'];

    protected function init(): void {
        // Só leitura: não há formulário do Zabbix aqui.
        $this->disableCsrfValidation();
    }

    protected function checkInput(): bool {
        $ok = $this->validateInput([
            'host'     => 'required|id',
            'porta'    => 'required|string',
            'de'       => 'int32',
            'ate'      => 'int32',
            'pontos'   => 'ge 50|le 800',
            'procurar' => 'string',
        ]);
        if ($ok) {
            $porta = (string) $this->getInput('porta');
            $ok = $porta !== '' && mb_strlen($porta) <= 255 && mb_strlen((string) $this->getInput('procurar', '')) <= 128
                && ($this->hasInput('procurar')
                    || ((int) $this->getInput('de', 0) >= 0 && (int) $this->getInput('ate', 0) > (int) $this->getInput('de', 0)));
        }
        if (!$ok) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido'));
        }
        return $ok;
    }

    protected function checkPermissions(): bool {
        return $this->getUserType() >= USER_TYPE_ZABBIX_USER;
    }

    protected function doAction(): void {
        // O gráfico pede a cada 30 s e a cada zoom; isto só segura laço desgovernado.
        if (!$this->rateLimitOk('trafego', 40, 10)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Muitos pedidos em pouco tempo.'));
            return;
        }
        try {
            $resposta = $this->hasInput('procurar') ? $this->procurar() : $this->serie();
        }
        catch (\Throwable $e) {
            error_log(sprintf('topologia.viva.trafego: %s: %s (%s:%d)', get_class($e), $e->getMessage(), $e->getFile(), $e->getLine()));
            $resposta = ClienteAgente::falha('sem_resposta', 'O tráfego não pôde ser lido.');
        }
        $this->jsonResponse($resposta);
    }

    private function serie(): array {
        $porta = (string) $this->getInput('porta');
        [$hosts, $associados, $modelos] = $this->doAgente($porta);

        $itens  = $this->itens($hosts, ['search' => ['name' => $porta, 'key_' => $porta], 'searchByAny' => true]);
        $chaves = Trafego::chaves($porta, $associados, $modelos);
        if ($chaves) {
            $itens += $this->itens($hosts, ['filter' => ['key_' => $chaves]]);
        }
        $papeis = Trafego::escolher(array_values($itens), $porta, $associados, $modelos);
        if (!isset($papeis['entrada']) && !isset($papeis['saida'])) {
            // A porta pode estar só na etiqueta, que a busca por texto não alcança: vêm todos os itens do equipamento, uma vez.
            $papeis = Trafego::escolher(array_values($this->itens($hosts, []) + $itens), $porta, $associados, $modelos);
        }
        $velocidade = Trafego::velocidade($papeis['velocidade'] ?? null);
        unset($papeis['velocidade']);
        if (!isset($papeis['entrada']) && !isset($papeis['saida'])) {
            return ['itens' => new \stdClass()];
        }

        [$de, $ate] = [(int) $this->getInput('de'), (int) $this->getInput('ate')];
        [$linhas, $horas] = $this->leituras($papeis, $de, $ate);

        return [
            'itens' => array_map(static fn(array $i): array => ['nome' => $i['name'], 'chave' => $i['key_'],
                'associado' => $i['associado'] ?? false], $papeis),
            'velocidade' => $velocidade,
        ] + Trafego::serie($papeis, $linhas, $horas, $de, $ate, (int) $this->getInput('pontos', 300));
    }

    /** Os itens numéricos do equipamento com o texto, para quem associa. Sem texto, os que citam a porta. */
    private function procurar(): array {
        $porta = (string) $this->getInput('porta');
        $texto = trim((string) $this->getInput('procurar')) ?: $porta;
        [$hosts] = $this->doAgente($porta);
        $itens = $this->itens($hosts, ['search' => ['name' => $texto, 'key_' => $texto], 'searchByAny' => true, 'sortfield' => 'name']);

        return ['achados' => array_map(static fn(array $i): array => ['nome' => $i['name'], 'chave' => $i['key_'], 'unidade' => $i['units']],
            array_slice(array_values($itens), 0, self::MAX_ACHADOS))];
    }

    /** itemid => item, só os numéricos e ligados, dos hosts que a pessoa enxerga. */
    private function itens(array $hosts, array $consulta): array {
        $itens = API::Item()->get($consulta + [
            'output'              => self::CAMPOS,
            'hostids'             => $hosts,
            'selectTags'          => ['tag', 'value'],
            'selectPreprocessing' => ['type', 'params'],
            'limit'               => self::MAX_ITENS,
            'preservekeys'        => true,
        ]);

        // O tipo e o estado são conferidos aqui: com "searchByAny", a API junta também o "filter" com OU.
        return array_filter(is_array($itens) ? $itens : [],
            static fn(array $i): bool => in_array((int) $i['value_type'], [0, 3], true) && (int) $i['status'] === 0);
    }

    /** [hostids, papel => chave, modelos]: o que o agente sabe da porta. Sem agente, ou com um anterior à 015, só o host pedido. */
    private function doAgente(string $porta): array {
        $host = (string) $this->getInput('host');
        $cliente = ClienteAgente::daConfig();
        [$status, $corpo] = $cliente === null ? [0, null] : $cliente->pedir('/api/v1/trafego', ['host' => $host, 'porta' => $porta]);
        if ($status !== 200 || !is_array($corpo)) {
            return [[$host], [], []];
        }
        $hosts = array_filter((array) ($corpo['hosts'] ?? []), static fn($h): bool => is_string($h) && ctype_digit($h));
        $associados = array_filter((array) ($corpo['itens'] ?? []), 'is_string');
        $modelos = array_values(array_filter((array) ($corpo['modelos'] ?? []),
            static fn($m): bool => is_array($m) && is_string($m['papel'] ?? null) && is_string($m['chave'] ?? null)));

        return [array_values(array_unique([$host, ...$hosts])), $associados, $modelos];
    }

    /** [itemid => linhas, são tendências?]: o que cobre melhor o período. O Zabbix guarda o histórico por menos tempo que as tendências. */
    private function leituras(array $papeis, int $de, int $ate): array {
        $curto  = $ate - $de <= self::HISTORICO_S;
        $linhas = $curto ? $this->historico($papeis, $de, $ate) : [];
        $desde  = $this->primeira($papeis, $linhas);
        if ($desde !== null && $desde - $de <= 3600) {
            return [$linhas, false];
        }
        $medias = $this->tendencias($papeis, $de, $ate);
        $antes  = $this->primeira($papeis, $medias);
        if ($antes !== null && ($desde === null || $antes < $desde - 3600)) {
            return [$medias, true];
        }
        // Item sem tendência, ou que nasceu há pouco: vale o histórico que houver.
        return [$curto ? $linhas : $this->historico($papeis, $de, $ate), false];
    }

    /** A hora da primeira leitura do tráfego, ou null. A do item de erro não diz nada sobre ele. */
    private function primeira(array $papeis, array $linhas): ?int {
        $horas = [];
        foreach (['entrada', 'saida'] as $papel) {
            foreach ($linhas[$papeis[$papel]['itemid'] ?? ''] ?? [] as $linha) {
                $horas[] = (int) $linha['clock'];
            }
        }
        return $horas ? min($horas) : null;
    }

    /** itemid => linhas de history.get. Vazio se não há nenhuma, ou se são linhas demais. */
    private function historico(array $papeis, int $de, int $ate): array {
        $linhas = [];
        $cabem  = self::MAX_LINHAS;
        foreach (array_unique(array_column($papeis, 'value_type')) as $tipo) {
            $deste = API::History()->get([
                'output'    => ['itemid', 'clock', 'value'],
                'history'   => (int) $tipo,
                'itemids'   => array_column(array_filter($papeis, static fn(array $i): bool => $i['value_type'] === $tipo), 'itemid'),
                'time_from' => $de,
                'time_till' => $ate,
                'limit'     => $cabem,
            ]);
            if (!is_array($deste) || count($deste) >= $cabem) {
                return [];
            }
            $cabem -= count($deste);
            foreach ($deste as $linha) {
                $linhas[$linha['itemid']][] = $linha;
            }
        }
        return $linhas;
    }

    private function tendencias(array $papeis, int $de, int $ate): array {
        $linhas = [];
        $todas  = API::Trend()->get([
            'output'    => ['itemid', 'clock', 'num', 'value_avg', 'value_max'],
            'itemids'   => array_column($papeis, 'itemid'),
            'time_from' => $de - 3599,   // a hora que começou antes e entra no período
            'time_till' => $ate,
        ]);
        foreach (is_array($todas) ? $todas : [] as $linha) {
            $linhas[$linha['itemid']][] = $linha;
        }
        return $linhas;
    }
}
