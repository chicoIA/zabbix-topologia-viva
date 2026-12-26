<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Actions;

use CCsrfTokenHelper;
use CWebUser;
use Modules\TopologiaViva\Topology\ClienteAgente;

/**
 * TopologiaVivaVoz (topologia.viva.voz): leva a fala gravada na página ao
 * agente, que a transcreve no próprio servidor (feature 014, RD-37).
 *
 * O áudio passa por aqui e não fica: não vai para arquivo nem para log.
 * Contrato em _reversa_forward/014-voz-e-mapa-por-tag/roadmap.md, seção 3.
 *
 * Pedido (POST, formulário):
 *   audio    a fala em base64: WAV PCM de 16 bits, mono, de 16 kHz, de até 2 min 10 s
 *   nt_csrf  token CSRF da action
 *
 * Resposta: {"texto":"…"}, vazio se ninguém falou. O convidado recebe HTTP 403
 * com {"erro":"proibido",…}. As outras falhas são HTTP 200 com
 * {"erro","detalhe"}, como em topologia.viva.dados.
 */
class TopologiaVivaVoz extends NetworkTopologyController {

    /** 2 min 10 s de áudio são 5.546.728 caracteres. A folga é do cabeçalho do WAV; quem conta o tempo é o agente. */
    private const MAX_AUDIO = 5600000;

    /** O que o agente diz da voz => a frase da tela. O código é o do contrato; o detalhe dele não é repassado. */
    private const FRASES = [
        'voz_nenhuma'      => 'A voz não está instalada no servidor. Quem cuida do agente do mapa pode ligá-la.',
        'voz_preparando'   => 'A voz do servidor ainda está sendo preparada. Tente de novo em alguns minutos, ou escreva.',
        'voz_indisponivel' => 'A voz do servidor falhou agora. Tente uma fala mais curta, ou escreva.',
        'voz_ocupada'      => 'A voz do servidor está com a fala de outra pessoa. Tente de novo em instantes.',
        'audio_longo'      => 'A fala passou de 2 minutos. Fale em partes.',
    ];

    protected function init(): void {
        // A conferência automática é para formulário do Zabbix; o token da action é conferido em doAction().
        $this->disableCsrfValidation();
    }

    protected function checkInput(): bool {
        $ok = ($_SERVER['REQUEST_METHOD'] ?? '') === 'POST' && $this->validateInput([
            'audio'   => 'required|string',
            'nt_csrf' => 'string',
        ]);

        if (!$ok) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido'));
        }
        return $ok;
    }

    protected function checkPermissions(): bool {
        return $this->getUserType() >= USER_TYPE_ZABBIX_USER;
    }

    protected function doAction(): void {
        // Cada fala pode prender um processo do PHP por até 90 s.
        if (!$this->rateLimitOk('viva_voz', 10, 60)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Muitas falas em pouco tempo. Espere um minuto.'));
            return;
        }

        [$status, $resposta] = $this->atender();
        if ($status !== 200) {
            http_response_code($status);
        }
        $this->jsonResponse($resposta);
    }

    /** [status HTTP, resposta]. */
    private function atender(): array {
        if (!CCsrfTokenHelper::check((string) $this->getInput('nt_csrf', ''), 'topologia.viva.voz')) {
            return [200, ClienteAgente::falha('pedido_invalido', 'Token CSRF inválido. Recarregue a página.')];
        }
        // O convidado é qualquer um que abra a página, e cada fala ocupa o processador do servidor.
        if (CWebUser::isGuest()) {
            return [403, ClienteAgente::falha('proibido', 'O convidado não usa a voz do servidor.')];
        }

        $audio = (string) $this->getInput('audio');
        if (strlen($audio) > self::MAX_AUDIO) {
            return [200, ClienteAgente::falha('audio_longo', self::FRASES['audio_longo'])];
        }
        // O modo estrito do PHP ainda aceita espaço e falta de "=". Comparar com a volta não aceita.
        $wav = base64_decode($audio, true);
        if ($wav === false || $wav === '' || base64_encode($wav) !== $audio) {
            return [200, ClienteAgente::falha('pedido_invalido')];
        }
        unset($wav);

        $cliente = ClienteAgente::daConfig();
        if ($cliente === null) {
            return [200, ClienteAgente::falha('nao_configurado')];
        }
        [$status, $corpo] = $cliente->pedir('/api/v1/voz', [], ['audio' => $audio], ClienteAgente::TEMPO_LIMITE_VOZ_S);

        if ($status === 200 && is_string($corpo['texto'] ?? null)) {
            return [200, ['texto' => $corpo['texto']]];
        }
        $codigo = is_string($corpo['erro'] ?? null) ? $corpo['erro'] : '';
        if (isset(self::FRASES[$codigo])) {
            return [200, ClienteAgente::falha($codigo, self::FRASES[$codigo])];
        }
        if ($status === 404) {
            return [200, ClienteAgente::falha('voz_nenhuma', 'O agente ainda não conhece a voz. Atualize o agente.')];
        }
        return [200, ClienteAgente::erro($status)];
    }
}
