<?php
/** Topologia Viva: a entrada no menu do Zabbix. */

namespace Modules\NetworkTopology;

use Zabbix\Core\CModule;
use APP;
use CMenuItem;

class Module extends CModule {

    /** Põe "Topologia Viva" em Monitoramento. O CSS e o JS entram pela view. */
    public function init(): void {
        APP::Component()->get('menu.main')
            ->findOrAdd(_('Monitoring'))
            ->getSubmenu()
            ->add(
                (new CMenuItem('Topologia Viva'))
                    ->setAction('topologia.viva.view')
            );
    }
}
