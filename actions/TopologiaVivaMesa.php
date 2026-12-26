<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Actions;

use API;
use CCsrfTokenHelper;
use CWebUser;
use Modules\TopologiaViva\Topology\ClienteAgente;
use Modules\TopologiaViva\Topology\PortaoMesa;

/**
 * TopologiaVivaMesa (topologia.viva.mesa): o portão da mesa de investigação
 * (feature 006, RF-08).
 *
 * A mesa é desenhada pelo agente, em A2UI. Esta action fica entre os dois:
 * confere token, perfil e listas fechadas, escreve quem é o usuário e repassa.
 * A decisão está em Topology\PortaoMesa; aqui fica só o que depende do Zabbix.
 * Contrato com o JS em _reversa_forward/003-mapa-vivo/interface-php-js.md.
 *
 * Pedido (POST, formulário):
 *   corpo    JSON em texto: {"abrir":"<superfície>","alvo":"…"} ou
 *            {"mensagem":<envelope A2UI 1.0 com a ação do usuário>}
 *   nt_csrf  token CSRF da action
 *
 * Resposta: o array JSON de envelopes A2UI do agente. Recusa do portão é HTTP
 * 403 com {"erro":"proibido",…}, e o agente não é chamado. As outras falhas são
 * HTTP 200 com {"erro","detalhe"}, como em topologia.viva.dados.
 */
class TopologiaVivaMesa extends NetworkTopologyController {

    /**
     * O maior pedido da mesa é o mapa criado na página: até 500 hostids (uns 12 KB)
     * e 20 tags, com nome e valor de 255 letras de até 4 bytes (uns 42 KB).
     */
    private const MAX_CORPO = 65536;

    protected function init(): void {
        // A conferência automática é para formulário do Zabbix; o token da
        // action é conferido em doAction(), e o resultado vai para o portão.
        $this->disableCsrfValidation();
    }

    protected function checkInput(): bool {
        $ok = ($_SERVER['REQUEST_METHOD'] ?? '') === 'POST' && $this->validateInput([
            'corpo'   => 'required|string',
            'nt_csrf' => 'string',
        ]);

        if (!$ok) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido'));
        }
        return $ok;
    }

    protected function checkPermissions(): bool {
        // Usuário comum abre dossiê. Quem pode o quê é com o portão.
        return $this->getUserType() >= USER_TYPE_ZABBIX_USER;
    }

    protected function doAction(): void {
        // Cada pedido pode prender um processo do PHP por até 20 s.
        if (!$this->rateLimitOk('viva_mesa', 20, 10)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Muitos pedidos em pouco tempo.'));
            return;
        }

        $bruto   = (string) $this->getInput('corpo');
        $cliente = ClienteAgente::daConfig();

        try {
            [$status, $resposta] = PortaoMesa::atender(
                strlen($bruto) <= self::MAX_CORPO ? json_decode($bruto, true, 16) : null,
                CCsrfTokenHelper::check((string) $this->getInput('nt_csrf', ''), 'topologia.viva.mesa'),
                (string) (CWebUser::$data['userid'] ?? ''),
                $this->getUserType() === USER_TYPE_SUPER_ADMIN,
                static function (): array {
                    // A API do Zabbix já aplica a permissão do usuário; a chave do resultado é o hostid.
                    $hosts = API::Host()->get(['output' => ['hostid'], 'preservekeys' => true]);
                    return is_array($hosts) ? $hosts : [];
                },
                $cliente !== null ? [$cliente, 'pedir'] : null
            );
        }
        catch (\Throwable $e) {
            // O motivo vai para o log do servidor; a tela só sabe que não veio resposta.
            error_log(sprintf('topologia.viva.mesa: %s: %s (%s:%d)', get_class($e), $e->getMessage(), $e->getFile(), $e->getLine()));
            [$status, $resposta] = [200, ClienteAgente::falha('agente_fora', 'A resposta não pôde ser montada.')];
        }

        if ($status !== 200) {
            http_response_code($status);
        }
        $this->jsonResponse($resposta);
    }
}
