<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * Topologia Viva: a página (feature 003).
 *
 * Entrega, na ordem combinada com o JS em
 * _reversa_forward/003-mapa-vivo/interface-php-js.md: a folha de estilo, o
 * #tv-raiz (o JS monta tudo dentro dele), o #tv-config em JSON, o Cytoscape
 * entre NT_ASSIGN_GUARD.on() e .off(), e o pacote nt-viva.js.
 *
 * Os arquivos entram por tag, e não pelo manifest, porque o Cytoscape precisa
 * carregar exatamente entre o .on() e o .off(), senão o Zabbix 8 quebra a
 * biblioteca.
 */

// ?v= muda a cada implantação, para o navegador não servir pacote antigo.
$tv_modulo = dirname(__DIR__);
$tv_v = 0;
foreach (['/assets/js/dist/nt-viva.js', '/assets/css/topologia-viva.css', '/manifest.json'] as $tv_arquivo) {
    if (is_file($tv_modulo . $tv_arquivo)) {
        $tv_v = max($tv_v, (int) filemtime($tv_modulo . $tv_arquivo));
    }
}
$tv_v = $tv_v ?: time();

$tv_super = (bool) $data['super'];

// O token CSRF é preso à action e à sessão, e só é entregue a quem pode usá-lo.
$tv_config = [
    'urls' => [
        'dados'  => 'zabbix.php?action=topologia.viva.dados',
        'config' => 'zabbix.php?action=topologia.viva.config',
        'coleta' => 'zabbix.php?action=topologia.viva.coleta',
        'trafego' => 'zabbix.php?action=topologia.viva.trafego',
    ],
    'csrf'        => ['config' => $tv_super ? CCsrfTokenHelper::get('topologia.viva.config') : ''],
    'super'       => $tv_super,
    'mapa'        => (string) $data['mapa'],
    'host'        => (string) $data['host'],
    'saltos'      => (int) $data['saltos'],
    'intervalo_s' => 30,
    'velho_s'     => 180,
];
// Feature 006, a mesa de investigação. Todo usuário logado abre dossiê, então todos recebem o token.
$tv_config['urls']['mesa'] = 'zabbix.php?action=topologia.viva.mesa';
$tv_config['csrf']['mesa'] = CCsrfTokenHelper::get('topologia.viva.mesa');
// Feature 009, a conversa no mapa. Todo usuário logado conversa e pede explicação; quem corrige é com o portão.
$tv_config['urls']['conversa'] = 'zabbix.php?action=topologia.viva.conversa';
$tv_config['csrf']['conversa'] = CCsrfTokenHelper::get('topologia.viva.conversa');
// Feature 014, a voz transcrita no servidor. O convidado conversa por texto, e a action o recusa.
$tv_config['urls']['voz'] = 'zabbix.php?action=topologia.viva.voz';
$tv_config['csrf']['voz'] = CWebUser::isGuest() ? '' : CCsrfTokenHelper::get('topologia.viva.voz');
// Feature 010: o botão "Criar mapa" só aparece para quem pode e quando o portão conhece a ação.
$tv_config['criar_mapa'] = $tv_super && isset(\Modules\TopologiaViva\Topology\PortaoMesa::ACOES['salvar_mapa']);
// Feature 018: a posição padrão do mapa e a cópia do que as pessoas definiram. Só o Super Admin salva, baixa e restaura.
if ($tv_super) {
    $tv_config['urls']['guardar'] = 'zabbix.php?action=topologia.viva.guardar';
    $tv_config['csrf']['guardar'] = CCsrfTokenHelper::get('topologia.viva.guardar');
}
?>
<link rel="stylesheet" type="text/css" href="modules/topologia_viva/assets/css/topologia-viva.css?v=<?= $tv_v ?>">
<?php
(new CHtmlPage())
    ->setTitle('Topologia Viva')
    ->setDocUrl('')
    ->addItem((new CDiv())->setId('tv-raiz'))
    ->show();

// JSON_HEX_TAG impede que um valor feche a tag <script>; sem
// JSON_INVALID_UTF8_SUBSTITUTE, um byte inválido faria json_encode devolver false.
?>
<script type="application/json" id="tv-config"><?= json_encode($tv_config, JSON_HEX_TAG | JSON_HEX_AMP | JSON_INVALID_UTF8_SUBSTITUTE) ?: '{}' ?></script>
<script src="modules/topologia_viva/assets/js/nt-assign-guard.js?v=<?= $tv_v ?>"></script>
<script>window.NT_ASSIGN_GUARD && window.NT_ASSIGN_GUARD.on();</script>
<script src="modules/topologia_viva/assets/js/cytoscape.min.js"></script>
<script>window.NT_ASSIGN_GUARD && window.NT_ASSIGN_GUARD.off();</script>
<script defer src="modules/topologia_viva/assets/js/dist/nt-viva.js?v=<?= $tv_v ?>"></script>
