<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Actions;

use API;
use CCsrfTokenHelper;
use CWebUser;
use Modules\TopologiaViva\Topology\ClienteAgente;
use Modules\TopologiaViva\Topology\PortaoConversa;

/**
 * TopologiaVivaConversa (topologia.viva.conversa): o portão da conversa no mapa
 * (feature 009).
 *
 * O painel de conversa fala com o agente por aqui: esta action confere token,
 * perfil e listas fechadas, escreve quem é o usuário e se ele corrige, e
 * repassa. A decisão está em Topology\PortaoConversa; aqui fica só o que
 * depende do Zabbix. Contrato com o JS em _reversa_forward/009-conversa-no-mapa/roadmap.md, seção 5.4.
 *
 * Pedido (POST, formulário):
 *   corpo    JSON em texto: o "pedido" da conversa, {"tipo":"estado",…}
 *   nt_csrf  token CSRF da action
 *
 * Resposta: o estado da conversa, como o agente o mandou; em "abrir_mcp", com o
 * endereço do agente em mcp.url. Recusa do portão é HTTP 403 com
 * {"erro":"proibido",…}, e o agente não é chamado. As outras falhas são HTTP 200
 * com {"erro","detalhe"}, como em topologia.viva.dados.
 */
class TopologiaVivaConversa extends NetworkTopologyController {

    /** O maior pedido é uma fala de 3.000 caracteres: até 12 KB em UTF-8. */
    private const MAX_CORPO = 16384;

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
        // Todo usuário conversa e pede explicação. Quem pode o quê é com o portão.
        return $this->getUserType() >= USER_TYPE_ZABBIX_USER;
    }

    protected function doAction(): void {
        // O painel consulta o estado a cada 3 s; as ações vêm por cima disso. O
        // limite só segura laço desgovernado.
        if (!$this->rateLimitOk('viva_conversa', 60, 10)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Muitos pedidos em pouco tempo.'));
            return;
        }

        $bruto   = (string) $this->getInput('corpo');
        $cliente = ClienteAgente::daConfig();
        $config  = ClienteAgente::configuracao();
        $sessao  = is_array(CWebUser::$data) ? CWebUser::$data : [];
        $userid  = (string) ($sessao['userid'] ?? '');

        // 013, D-24: quem corrige é o Super Admin e quem está em um dos grupos escolhidos. Os grupos da pessoa vêm do
        // núcleo do Zabbix (include/perm.inc.php, igual no 7.0 e no 8.0) a cada pedido: não dependem de o papel dela ter
        // acesso à API, e sair do grupo vale na consulta seguinte. O convidado, que é qualquer um, nunca corrige.
        $convidado = CWebUser::isGuest();
        $super     = !$convidado && $this->getUserType() === USER_TYPE_SUPER_ADMIN;
        $corrige   = !$convidado && $config['grupos'] && array_intersect($config['grupos'], getUserGroupsByUserId($userid)) !== [];

        try {
            [$status, $resposta] = PortaoConversa::atender(
                strlen($bruto) <= self::MAX_CORPO ? json_decode($bruto, true, 16) : null,
                CCsrfTokenHelper::check((string) $this->getInput('nt_csrf', ''), 'topologia.viva.conversa'),
                $userid,
                PortaoConversa::nome($sessao),
                $super,
                $corrige,
                static function (): array {
                    // A API do Zabbix já aplica a permissão do usuário; a chave do resultado é o hostid.
                    $hosts = API::Host()->get(['output' => ['hostid'], 'preservekeys' => true]);
                    return is_array($hosts) ? $hosts : [];
                },
                $cliente !== null ? [$cliente, 'pedir'] : null,
                $config['url']
            );
        }
        catch (\Throwable $e) {
            // O motivo vai para o log do servidor; a tela só sabe que não veio resposta.
            error_log(sprintf('topologia.viva.conversa: %s: %s (%s:%d)', get_class($e), $e->getMessage(), $e->getFile(), $e->getLine()));
            [$status, $resposta] = [200, ClienteAgente::falha('agente_fora', 'A resposta não pôde ser montada.')];
        }

        // O convidado não usa a voz do servidor (topologia.viva.voz): para a página dele, é como se ela não existisse.
        if ($convidado && isset($resposta['voz'])) {
            $resposta['voz'] = 'nenhuma';
        }

        if ($status !== 200) {
            http_response_code($status);
        }
        $this->jsonResponse($resposta);
    }
}
