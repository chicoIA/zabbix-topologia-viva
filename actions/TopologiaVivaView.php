<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\NetworkTopology\Actions;

use CController;
use CControllerResponseData;
use CControllerResponseFatal;

/**
 * TopologiaVivaView (topologia.viva.view): a página Topologia Viva (RF-01).
 *
 * Só entrega o esqueleto e a visão pedida na URL (mapa, host, saltos), já
 * validada. Os dados vêm depois, por topologia.viva.dados, que é onde a
 * permissão do usuário é aplicada.
 */
class TopologiaVivaView extends CController {

    protected function init(): void {
        // Página só de leitura.
        $this->disableCsrfValidation();
    }

    protected function checkInput(): bool {
        $ret = $this->validateInput([
            'mapa'   => 'string',
            'host'   => 'string',
            'saltos' => 'string',
        ]);

        if (!$ret) {
            $this->setResponse(new CControllerResponseFatal());
        }
        return $ret;
    }

    protected function checkPermissions(): bool {
        return $this->getUserType() >= USER_TYPE_ZABBIX_USER;
    }

    protected function doAction(): void {
        // URL guardada com valor torto abre a visão padrão, em vez de dar erro.
        $mapa = (string) $this->getInput('mapa', 'todos');
        $host = (string) $this->getInput('host', '');

        $response = new CControllerResponseData([
            'mapa'   => preg_match(TopologiaVivaDados::MAPA_RX, $mapa) === 1 ? $mapa : 'todos',
            'host'   => preg_match('/^\d{1,20}$/D', $host) === 1 ? $host : '',
            'saltos' => max(1, min(4, (int) $this->getInput('saltos', '1'))),
            'super'  => $this->getUserType() === USER_TYPE_SUPER_ADMIN,
        ]);
        $response->setTitle('Topologia Viva');
        $this->setResponse($response);
    }
}
