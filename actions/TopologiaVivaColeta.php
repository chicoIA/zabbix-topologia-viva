<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\NetworkTopology\Actions;

use Modules\NetworkTopology\Topology\ClienteAgente;

/**
 * TopologiaVivaColeta (topologia.viva.coleta): a escada de coleta (feature 004, RF-07).
 *
 * Só Super Admin. Busca GET /api/v1/coleta no agente e repassa
 * {"degraus":[{host,nome,fabricante,degrau,motivo,template}]}
 * (_reversa_sdd/contratos/http-agente.md). Não há filtro de permissão porque
 * Super Admin enxerga todos os hosts. Contrato com o JS em
 * _reversa_forward/003-mapa-vivo/interface-php-js.md.
 *
 * Resposta: sempre HTTP 200 com JSON; falha é {"erro","detalhe"}, como em
 * topologia.viva.dados. Quem não é Super Admin recebe nao_encontrado, igual ao
 * que não existe. Por isso a recusa fica em doAction(): em checkPermissions()
 * ela viraria a página de acesso negado do Zabbix, fora do contrato.
 */
class TopologiaVivaColeta extends NetworkTopologyController {

    /** Campos do contrato. O que mais o agente mandar não é repassado. */
    private const CAMPOS = ['host' => 1, 'nome' => 1, 'fabricante' => 1, 'degrau' => 1, 'motivo' => 1, 'template' => 1];

    protected function init(): void {
        // Só leitura: não há formulário do Zabbix aqui.
        $this->disableCsrfValidation();
    }

    protected function checkInput(): bool {
        return true;
    }

    protected function checkPermissions(): bool {
        return $this->getUserType() >= USER_TYPE_ZABBIX_USER;
    }

    protected function doAction(): void {
        // Antes de tudo: a resposta de quem não pode não depende do agente.
        if ($this->getUserType() !== USER_TYPE_SUPER_ADMIN) {
            $this->jsonResponse(ClienteAgente::falha('nao_encontrado'));
            return;
        }

        // A tela pede só ao abrir a escada; isto segura laço desgovernado.
        if (!$this->rateLimitOk('viva_coleta', 10, 10)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Muitos pedidos em pouco tempo.'));
            return;
        }

        $cliente = ClienteAgente::daConfig();
        if ($cliente === null) {
            $this->jsonResponse(ClienteAgente::falha('nao_configurado'));
            return;
        }

        $this->jsonResponse(self::repasse(...$cliente->pedir('/api/v1/coleta')));
    }

    /** O que vai para a tela a partir do [status, corpo] do agente. Pura, para o teste. */
    public static function repasse(int $status, $corpo): array {
        $erro = ClienteAgente::erro($status, $corpo);
        if ($erro !== null) {
            return $erro;
        }
        // Sem a lista, responder {"degraus":[]} diria "nada a fazer", que é outra coisa.
        if (!is_array($corpo['degraus'] ?? null)) {
            return ClienteAgente::falha('agente_fora', 'O endereço respondeu, mas não como o agente.');
        }

        $degraus = [];
        foreach ($corpo['degraus'] as $degrau) {
            if (is_array($degrau)) {
                $degraus[] = array_intersect_key($degrau, self::CAMPOS);
            }
        }

        return ['degraus' => $degraus];
    }
}
