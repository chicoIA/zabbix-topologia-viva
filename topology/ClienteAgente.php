<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Topology;

use APP;

/**
 * ClienteAgente: fala HTTP com o agente (_reversa_sdd/contratos/http-agente.md)
 * e guarda onde ele mora.
 *
 * A configuração {url, token, grupos} fica em module.config, chave "topologia_viva"
 * (D-05). Qualquer usuário a lê, pelo ModuleManager, para o PHP poder buscar os
 * dados; só Super Admin grava, e a conferência disso está em CModule::update().
 * "grupos" são os grupos de usuários do Zabbix que corrigem o mapa (013, D-24).
 * O token só sai daqui no cabeçalho Authorization: nenhuma action o devolve.
 * Super Admin o alcança por fora do módulo, em module.get e no log de auditoria
 * do Zabbix, que registra o module.config inteiro a cada gravação.
 *
 * erro() e falha() montam o {"erro","detalhe"} do contrato com o JS (RF-10).
 * A frase é sempre do PHP: o que o agente escreveu não é repassado, e assim URL
 * interna, token e stack não têm como chegar à tela.
 */
final class ClienteAgente {

    /** Segundos de espera por resposta do agente. */
    public const TEMPO_LIMITE_S = 5;

    /** Com corpo, o pedido é da rota a2ui, que pode esperar pela IA. */
    public const TEMPO_LIMITE_A2UI_S = 20;

    /** A voz (014): o agente desiste de uma fala em 80 s (PRAZO_S, em agente/voz.py), e a resposta dele ainda chega. */
    public const TEMPO_LIMITE_VOZ_S = 90;

    private const MODULE_ID = 'topologia_viva';
    private const CHAVE     = 'topologia_viva';

    /**
     * O 400 do agente. O PHP confere o pedido antes de mandar: se o agente o
     * recusa mesmo assim, os dois não seguem o mesmo contrato, e "Pedido inválido."
     * mandaria a pessoa procurar o erro no que ela digitou.
     */
    public const RECUSADO = 'O agente recusou o pedido. Se o módulo e o agente são de versões diferentes, atualize o que ficou para trás.';

    private const FRASES = [
        'nao_configurado' => 'O agente ainda não foi configurado.',
        'agente_fora'     => 'O agente não respondeu.',
        'sem_dados'       => 'O agente ainda não tem uma leitura completa.',
        'nao_encontrado'  => 'Não encontrado.',
        'pedido_invalido' => 'Pedido inválido.',
    ];

    public function __construct(private string $url, private string $token) {}

    /** O cliente da configuração gravada, ou null se faltar URL ou token. */
    public static function daConfig(): ?self {
        $cfg = self::configuracao();
        return $cfg['url'] !== '' && $cfg['token'] !== '' ? new self($cfg['url'], $cfg['token']) : null;
    }

    /** {url, token, grupos} gravados; valor ausente ou fora do formato vem vazio. */
    public static function configuracao(): array {
        $module = APP::ModuleManager()->getModule(self::MODULE_ID);
        $bruto  = $module !== null ? ($module->getConfig()[self::CHAVE] ?? null) : null;
        $url    = is_array($bruto) && is_string($bruto['url'] ?? null) ? $bruto['url'] : '';
        $token  = is_array($bruto) && is_string($bruto['token'] ?? null) ? $bruto['token'] : '';

        return [
            'url'   => self::urlValida($url) ? $url : '',
            'token' => self::tokenValido($token) ? $token : '',
            'grupos' => is_array($bruto) && self::gruposValidos($bruto['grupos'] ?? null) ? $bruto['grupos'] : [],
        ];
    }

    /** Uma lista de usrgrpid, em texto, como a API do Zabbix os dá. Um id torto invalida a lista: na dúvida, ninguém corrige. */
    public static function gruposValidos($grupos): bool {
        return is_array($grupos) && $grupos === array_filter($grupos,
            static fn($id) => is_string($id) && preg_match('/^\d{1,20}$/D', $id) === 1);
    }

    /** Grava a configuração inteira. Lança \APIException se quem chama não for Super Admin. */
    public static function gravar(string $url, string $token, array $grupos): void {
        $module = APP::ModuleManager()->getModule(self::MODULE_ID);
        if ($module === null) {
            throw new \RuntimeException('módulo topologia_viva não encontrado');
        }
        SharedConfig::write($module, self::CHAVE, ['url' => $url, 'token' => $token, 'grupos' => $grupos]);
    }

    /**
     * D-06: só http(s), sem usuário na URL, sem consulta nem fragmento. A regra é
     * uma lista de caracteres permitidos, e não um parser, para o PHP e a
     * biblioteca HTTP não discordarem sobre qual é o host.
     */
    public static function urlValida(string $url): bool {
        return strlen($url) <= 255 && preg_match(
            '#^https?://(?:[A-Za-z0-9._-]+|\[[0-9A-Fa-f:.]+\])(?::\d{1,5})?(?:/[A-Za-z0-9._~/-]*)?$#Di', $url) === 1;
    }

    /** Sem espaço nem quebra de linha: o token vai dentro de um cabeçalho HTTP. */
    public static function tokenValido(string $token): bool {
        return preg_match('/^[\x21-\x7E]{1,512}$/D', $token) === 1;
    }

    /**
     * GET no agente, ou POST com $corpo em JSON. Devolve [status, corpo]: status
     * 0 é "sem resposta", e o corpo é o JSON decodificado, ou null se não for
     * JSON. Não segue redirecionamento (D-06). $limite, em segundos, troca o
     * tempo de espera de quem precisa de outro.
     */
    public function pedir(string $caminho, array $consulta = [], ?array $corpo = null, ?int $limite = null): array {
        $url        = $this->url . $caminho . ($consulta ? '?' . http_build_query($consulta) : '');
        $cabecalhos = ['Accept: application/json', 'Authorization: Bearer ' . $this->token];
        $limite   ??= $corpo === null ? self::TEMPO_LIMITE_S : self::TEMPO_LIMITE_A2UI_S;
        $envio      = [];
        if ($corpo !== null) {
            $cabecalhos[] = 'Content-Type: application/json';
            $envio = ['method' => 'POST', 'content' => (string) json_encode($corpo,
                JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_INVALID_UTF8_SUBSTITUTE)];
        }

        if (function_exists('curl_init')) {
            $ch = curl_init($url);
            curl_setopt_array($ch, [
                CURLOPT_RETURNTRANSFER => true,
                CURLOPT_FOLLOWLOCATION => false,
                CURLOPT_PROTOCOLS      => CURLPROTO_HTTP | CURLPROTO_HTTPS,
                CURLOPT_CONNECTTIMEOUT => self::TEMPO_LIMITE_S,
                CURLOPT_TIMEOUT        => $limite,
                // "Expect:" vazio: sem ele o cURL espera 1 s por um "100 Continue" que o agente não manda.
                CURLOPT_HTTPHEADER     => array_merge($cabecalhos, $envio ? ['Expect:'] : []),
            ] + ($envio ? [CURLOPT_POSTFIELDS => $envio['content']] : []));
            $corpo  = curl_exec($ch);
            $status = $corpo === false ? 0 : (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        }
        else {
            // Sem cURL. Aqui o tempo limite vale por operação de rede, e não para o pedido inteiro.
            $fluxo = @fopen($url, 'r', false, stream_context_create(['http' => $envio + [
                'method'          => 'GET',
                'header'          => implode("\r\n", $cabecalhos),
                'timeout'         => $limite,
                'follow_location' => 0,
                'ignore_errors'   => true,
            ]]));
            $corpo  = false;
            $status = 0;
            if ($fluxo !== false) {
                $corpo = stream_get_contents($fluxo);
                $meta  = stream_get_meta_data($fluxo);
                fclose($fluxo);
                // A primeira linha dos cabeçalhos é "HTTP/1.1 200 OK". Resposta cortada pelo tempo não vale.
                if (empty($meta['timed_out'])
                        && preg_match('#^HTTP/\S+ (\d{3})#', (string) ($meta['wrapper_data'][0] ?? ''), $m)) {
                    $status = (int) $m[1];
                }
            }
        }

        return [$status, is_string($corpo) ? json_decode($corpo, true) : null];
    }

    /** O erro do contrato para uma resposta do agente, ou null se ela serve. */
    public static function erro(int $status, $corpo = null): ?array {
        if ($status === 200 && is_array($corpo)) {
            return null;
        }
        return match ($status) {
            400      => self::falha('pedido_invalido', self::RECUSADO),
            // Token recusado se resolve na tela de configuração.
            401, 403 => self::falha('nao_configurado', 'O agente recusou o token configurado.'),
            404      => self::falha('nao_encontrado'),
            503      => self::falha('sem_dados'),
            default  => self::falha('agente_fora'),
        };
    }

    /**
     * O que o teste de conexão devolve à tela, a partir da resposta de /saude: os
     * campos do contrato, cada um só com o tipo que o contrato dá, ou o erro. O
     * endereço é escolhido por quem configura e pode não ser o agente (D-06):
     * nada além disso é repassado, e todo endereço que não responde como o
     * agente dá o mesmo erro, seja porta fechada, 404 ou outro serviço. Só o 503
     * fica à parte: é o agente dizendo que ainda não leu.
     */
    public static function saude(int $status, $corpo): array {
        if ($status === 503) {
            return self::falha('sem_dados');
        }
        if ($status !== 200 || !is_array($corpo) || ($corpo['ok'] ?? null) !== true
                || !is_int($corpo['idade_s'] ?? null) || !is_int($corpo['hosts'] ?? null)) {
            return self::falha('agente_fora', 'O endereço não respondeu como o agente.');
        }

        $saude = ['ok' => true, 'idade_s' => $corpo['idade_s'], 'hosts' => $corpo['hosts']];
        if (is_string($corpo['ia'] ?? null) && preg_match('/^[A-Za-z0-9_.-]{1,32}$/D', $corpo['ia']) === 1) {
            $saude['ia'] = $corpo['ia'];
        }
        return $saude;
    }

    /** {"erro","detalhe"} do contrato com o JS. */
    public static function falha(string $codigo, ?string $detalhe = null): array {
        return ['erro' => $codigo, 'detalhe' => $detalhe ?? self::FRASES[$codigo]];
    }
}
