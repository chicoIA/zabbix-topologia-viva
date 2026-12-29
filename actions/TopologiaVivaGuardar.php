<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Actions;

use CCsrfTokenHelper;
use CWebUser;
use Modules\TopologiaViva\Topology\ClienteAgente;
use Modules\TopologiaViva\Topology\PortaoConversa;

/**
 * TopologiaVivaGuardar (topologia.viva.guardar): a posição padrão do mapa
 * (RD-39) e a cópia do que as pessoas definiram (RD-40). Feature 018.
 *
 * Só Super Admin. Esta action confere o perfil e o token, diz ao agente quem é
 * a pessoa e repassa: quem confere a posição e a cópia é o agente.
 *
 * GET:   {"criada_em":<hora>,"copia":"<texto>"}: o arquivo que a página baixa,
 *        como texto.
 * POST:  o_que     posicao | copia
 *        corpo     em "posicao", {"mapa":"total","lugares":{…}}, ou lugares
 *                  nulo para tirar o padrão; em "copia", o texto do arquivo
 *        confirmar 1 = restaura; sem ele, em "copia", só o resumo
 *        nt_csrf   token CSRF da action
 *   Resposta: {"em":<hora>} ou {"resumo":{…},"restaurada":true}.
 *
 * Falha é {"erro","detalhe"}, com HTTP 200, como em topologia.viva.dados. Quem
 * não é Super Admin recebe nao_encontrado, igual ao que não existe.
 */
class TopologiaVivaGuardar extends NetworkTopologyController {

    /** Do texto da cópia. O PHP do Zabbix aceita 16 MB no pedido inteiro. */
    private const MAX_CORPO = 12 * 1024 * 1024;

    protected function init(): void {
        // A conferência automática é para formulário do Zabbix; o token da
        // action é conferido em doAction().
        $this->disableCsrfValidation();
    }

    protected function checkInput(): bool {
        // Só POST escreve; qualquer outro método apenas lê, e não tem campo nenhum.
        $ok = !$this->escrita() || $this->validateInput([
            'o_que'     => 'required|in posicao,copia',
            'corpo'     => 'required|string',
            'confirmar' => 'in 0,1',
            'nt_csrf'   => 'string',
        ]);

        if (!$ok) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido'));
        }
        return $ok;
    }

    protected function checkPermissions(): bool {
        // A recusa é em doAction(): aqui ela viraria a página de acesso negado do Zabbix, fora do contrato.
        return $this->getUserType() >= USER_TYPE_ZABBIX_USER;
    }

    protected function doAction(): void {
        if ($this->getUserType() !== USER_TYPE_SUPER_ADMIN) {
            $this->jsonResponse(ClienteAgente::falha('nao_encontrado'));
            return;
        }
        if (!$this->rateLimitOk('viva_guardar', 30, 10)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Muitos pedidos em pouco tempo.'));
            return;
        }
        if ($this->escrita() && !CCsrfTokenHelper::check((string) $this->getInput('nt_csrf', ''), 'topologia.viva.guardar')) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Token CSRF inválido. Recarregue a página.'));
            return;
        }
        $cliente = ClienteAgente::daConfig();
        if ($cliente === null) {
            $this->jsonResponse(ClienteAgente::falha('nao_configurado'));
            return;
        }

        $this->jsonResponse(self::repasse(...($this->escrita() ? $this->escrever($cliente) : $cliente->pedir('/api/v1/copia'))));
    }

    /** [status, corpo] do agente, ou o que ele responderia a um corpo que nem vale mandar. */
    private function escrever(ClienteAgente $cliente): array {
        $texto   = (string) $this->getInput('corpo');
        $sessao  = is_array(CWebUser::$data) ? CWebUser::$data : [];
        $userid  = (string) ($sessao['userid'] ?? '');
        $usuario = ['id' => $userid, 'nome' => PortaoConversa::nome($sessao) ?: 'usuário ' . $userid];
        if (strlen($texto) > self::MAX_CORPO) {
            return [400, ['erro' => 'copia_recusada', 'detalhe' => 'O arquivo passa de 12 MB. Nada foi mudado.']];
        }
        // A cópia segue como texto: abrir e fechar o JSON aqui trocaria {} por [], e quem a confere é o agente.
        if ($this->getInput('o_que') === 'copia') {
            return $cliente->pedir('/api/v1/copia', [], ['usuario' => $usuario, 'copia' => $texto,
                'confirmar' => (string) $this->getInput('confirmar', '0') === '1']);
        }
        $pedido = json_decode($texto, true, 8);
        if (!is_array($pedido) || !is_string($pedido['mapa'] ?? null) || !array_key_exists('lugares', $pedido)) {
            return [400, null];
        }
        return $cliente->pedir('/api/v1/posicao', [], ['usuario' => $usuario, 'mapa' => $pedido['mapa'], 'lugares' => $pedido['lugares']]);
    }

    /** O que vai para a tela a partir do [status, corpo] do agente. Pura, para o teste. */
    public static function repasse(int $status, $corpo): array {
        // A recusa da cópia é frase do agente, feita para a pessoa.
        if ($status === 400 && ($corpo['erro'] ?? null) === 'copia_recusada' && is_string($corpo['detalhe'] ?? null)) {
            return ClienteAgente::falha('pedido_invalido', $corpo['detalhe']);
        }
        // O módulo é atualizado antes do agente, e só o agente que ainda não tem a rota não a conhece.
        if ($status === 404 && ($corpo['detalhe'] ?? null) === 'rota desconhecida') {
            return ClienteAgente::falha('pedido_invalido', 'O agente é de uma versão anterior à do módulo: atualize o agente.');
        }

        return ClienteAgente::erro($status, $corpo) ?? $corpo;
    }

    private function escrita(): bool {
        return ($_SERVER['REQUEST_METHOD'] ?? '') === 'POST';
    }
}
