<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Actions;

use API;
use CCsrfTokenHelper;
use Modules\TopologiaViva\Topology\ClienteAgente;

/**
 * TopologiaVivaConfig (topologia.viva.config): onde o agente mora (003, RF-09) e
 * que grupos de usuários corrigem o mapa, além do Super Admin (013, RF-17).
 *
 * Só Super Admin. O formulário é desenhado pelo JS da página; aqui fica o que
 * ele lê e grava. Contrato em _reversa_forward/003-mapa-vivo/interface-php-js.md.
 *
 * GET:   {"url":"http://agente:8090","tem_token":true,"grupos":[{"id":"7",
 *        "nome":"Operação","marcado":true}]}. O token nunca volta.
 * POST:  url     endereço do agente (D-06: só http ou https, sem usuário)
 *        token   vazio mantém o atual, desde que a URL não mude
 *        grupos  ids dos grupos que corrigem, separados por vírgula; vazio é
 *                nenhum, e ausente mantém os que estão salvos
 *        testar  1 = só testa, sem gravar
 *        nt_csrf token CSRF da action
 *   Resposta: {"ok":true,"saude":{…}} ou {"erro","detalhe"}.
 *
 * Todo POST testa a conexão antes: /saude diz se o agente responde, e uma rota
 * com autenticação diz se o token confere. Só é gravado o que passou no teste,
 * então {"erro":…} quer dizer sempre "nada mudou".
 */
class TopologiaVivaConfig extends NetworkTopologyController {

    protected function init(): void {
        // A conferência automática é para formulário do Zabbix; o token da
        // action é conferido em checkInput().
        $this->disableCsrfValidation();
    }

    protected function checkInput(): bool {
        $ok = $this->validateInput([
            'url'     => 'string',
            'token'   => 'string',
            'grupos'  => 'string',
            'testar'  => 'in 0,1',
            'nt_csrf' => 'string',
        ]);

        if (!$ok) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido'));
        }
        elseif ($this->gravacao() && !CCsrfTokenHelper::check(
                (string) $this->getInput('nt_csrf', ''), 'topologia.viva.config')) {
            $ok = false;
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido',
                'Token CSRF inválido. Recarregue a página.'));
        }
        return $ok;
    }

    protected function checkPermissions(): bool {
        return $this->getUserType() === USER_TYPE_SUPER_ADMIN;
    }

    protected function doAction(): void {
        $atual = ClienteAgente::configuracao();

        if (!$this->gravacao()) {
            $this->jsonResponse(['url' => $atual['url'], 'tem_token' => $atual['token'] !== ''] + $this->grupos($atual['grupos']));
            return;
        }

        // Cada teste pode prender um processo do PHP por até 10 s.
        if (!$this->rateLimitOk('viva_config', 5, 10)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Muitos pedidos em pouco tempo.'));
            return;
        }

        $url   = rtrim(trim((string) $this->getInput('url', '')), '/');
        $token = (string) $this->getInput('token', '');

        if (!ClienteAgente::urlValida($url)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido',
                'URL inválida. Use http:// ou https://, sem usuário, senha ou parâmetros.'));
            return;
        }

        // A página só manda o campo se o GET trouxe a lista: sem ele, a escolha fica como está.
        $grupos = $atual['grupos'];
        if ($this->hasInput('grupos')) {
            $texto  = (string) $this->getInput('grupos');
            $grupos = $texto === '' ? [] : array_values(array_unique(explode(',', $texto)));
            if (!ClienteAgente::gruposValidos($grupos)) {
                $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Lista de grupos inválida. Recarregue a página.'));
                return;
            }
        }

        // O token guardado só acompanha a URL para a qual foi informado: trocar
        // a URL e deixar o campo vazio o entregaria a outro endereço.
        if ($token === '' && $url === $atual['url']) {
            $token = $atual['token'];
        }
        if (!ClienteAgente::tokenValido($token)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido',
                'Informe o token do agente, sem espaços.'));
            return;
        }

        $cliente = new ClienteAgente($url, $token);
        $saude   = ClienteAgente::saude(...$cliente->pedir('/saude'));
        $erro    = isset($saude['erro']) ? $saude : null;

        if ($erro === null) {
            // /saude não pede token. Qualquer outra rota responde 401 se ele não confere.
            [$status] = $cliente->pedir('/api/v1/mapas');
            if ($status === 401 || $status === 403) {
                $erro = ClienteAgente::erro($status);
            }
        }
        if ($erro !== null) {
            $this->jsonResponse($erro);
            return;
        }

        if ((string) $this->getInput('testar', '0') !== '1') {
            try {
                ClienteAgente::gravar($url, $token, $grupos);
            }
            catch (\Throwable $e) {
                // O motivo vai para o log do servidor, não para a tela (RF-10). Sem a pilha:
                // ela traria os argumentos de gravar(), e um deles é o token.
                error_log(sprintf('topologia.viva.config: %s: %s (%s:%d)', get_class($e), $e->getMessage(), $e->getFile(), $e->getLine()));
                $this->jsonResponse(ClienteAgente::falha('nao_configurado',
                    'A configuração não pôde ser gravada.'));
                return;
            }
        }

        // Só os campos do contrato de /saude, conferidos em ClienteAgente::saude().
        $this->jsonResponse(['ok' => true, 'saude' => $saude]);
    }

    /** {"grupos": os grupos de usuários do Zabbix, com os escolhidos marcados}, ou nada se a API não os deu. */
    private function grupos(array $escolhidos): array {
        $todos = API::UserGroup()->get(['output' => ['usrgrpid', 'name'], 'sortfield' => 'name']);
        return is_array($todos) ? ['grupos' => array_map(static fn(array $g): array => [
            'id'      => (string) $g['usrgrpid'],
            'nome'    => $g['name'],
            'marcado' => in_array((string) $g['usrgrpid'], $escolhidos, true),
        ], array_values($todos))] : [];
    }

    /** Só POST grava ou testa; qualquer outro método apenas lê. */
    private function gravacao(): bool {
        return ($_SERVER['REQUEST_METHOD'] ?? '') === 'POST';
    }
}
