<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Actions;

use API;
use Modules\TopologiaViva\Topology\ClienteAgente;
use Modules\TopologiaViva\Topology\FiltroPermissao;

/**
 * TopologiaVivaDados (topologia.viva.dados): os dados da página Topologia Viva.
 *
 * Valida o pedido, busca no agente, filtra pelo que o usuário enxerga e
 * responde. Não calcula topologia. Contrato com o JS em
 * _reversa_forward/003-mapa-vivo/interface-php-js.md.
 *
 * Pedido (GET):
 *   recurso  topologia | vizinhanca | mapas | ligacao | tags
 *   mapa     id do mapa, em "topologia"; ausente = todos
 *   host     hostid, em "vizinhanca"
 *   saltos   1 a 4, em "vizinhanca"
 *   id       lig:…, em "ligacao"
 *
 * Resposta: sempre HTTP 200 com JSON. Sucesso é o corpo do agente já filtrado;
 * falha é {"erro","detalhe"}.
 *
 * O que o usuário não enxerga responde igual ao que não existe (RF-02): mapa
 * que ele não recebe em "mapas", vizinhança de host oculto e ligação com ponta
 * oculta são todos nao_encontrado. "tags" (feature 014), que serve ao Criar
 * mapa, é só do Super Admin: para os outros é mais um nao_encontrado.
 *
 * Fora "tags", todo recurso sai da rede inteira (/api/v1/topologia) já
 * filtrada: o recorte de mapa e de vizinhança é feito no PHP, depois do filtro,
 * e a ligação avulsa é procurada no que sobrou. Os recortes do agente não
 * servem aqui, porque são feitos antes do filtro e atravessam host oculto. De
 * quebra, o pedido pelo que existe e está oculto faz as mesmas chamadas que o
 * pedido pelo que não existe, e leva o mesmo tempo.
 */
class TopologiaVivaDados extends NetworkTopologyController {

    /** Formato do id de mapa ("todos", "zabbix:3", "tag:" ou "manual:" e 12 hexadecimais). A página valida a URL com o mesmo. */
    public const MAPA_RX = '/^[A-Za-z0-9:_.-]{1,64}$/D';

    private const LIGACAO_RX = '/^lig:[0-9a-f]{12}$/D';

    protected function init(): void {
        // Só leitura: não há formulário do Zabbix aqui.
        $this->disableCsrfValidation();
    }

    protected function checkInput(): bool {
        $ok = $this->validateInput([
            'recurso' => 'required|in topologia,vizinhanca,mapas,ligacao,tags',
            'mapa'    => 'string',
            'host'    => 'id',
            'saltos'  => 'in 1,2,3,4',
            'id'      => 'string',
        ]);

        if ($ok) {
            switch ($this->getInput('recurso')) {
                case 'topologia':
                    $ok = preg_match(self::MAPA_RX, (string) $this->getInput('mapa', 'todos')) === 1;
                    break;
                case 'vizinhanca':
                    $ok = $this->hasInput('host');
                    break;
                case 'ligacao':
                    $ok = preg_match(self::LIGACAO_RX, (string) $this->getInput('id', '')) === 1;
                    break;
            }
        }

        if (!$ok) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido'));
        }
        return $ok;
    }

    protected function checkPermissions(): bool {
        return $this->getUserType() >= USER_TYPE_ZABBIX_USER;
    }

    protected function doAction(): void {
        // A tela pede a cada 30 s; isto só segura laço desgovernado.
        if (!$this->rateLimitOk('viva', 30, 10)) {
            $this->jsonResponse(ClienteAgente::falha('pedido_invalido', 'Muitos pedidos em pouco tempo.'));
            return;
        }

        $cliente = ClienteAgente::daConfig();
        if ($cliente === null) {
            $this->jsonResponse(ClienteAgente::falha('nao_configurado'));
            return;
        }

        try {
            switch ($this->getInput('recurso')) {
                case 'topologia':  $resposta = $this->topologia($cliente); break;
                case 'vizinhanca': $resposta = $this->vizinhanca($cliente); break;
                case 'mapas':      $resposta = $this->mapas($cliente); break;
                case 'tags':       $resposta = $this->tags($cliente); break;
                default:           $resposta = $this->ligacao($cliente);
            }
        }
        catch (\Throwable $e) {
            // O motivo vai para o log do servidor; a tela só sabe que não veio dado (RF-10).
            error_log(sprintf('topologia.viva.dados: %s: %s (%s:%d)', get_class($e), $e->getMessage(), $e->getFile(), $e->getLine()));
            $resposta = ClienteAgente::falha('agente_fora', 'A resposta não pôde ser montada.');
        }

        $this->jsonResponse($resposta);
    }

    private function topologia(ClienteAgente $cliente): array {
        [$erro, $topo, $visiveis] = $this->rede($cliente);
        if ($erro !== null) {
            return $erro;
        }

        $mapa = (string) $this->getInput('mapa', 'todos');
        if ($mapa === 'todos') {
            return FiltroPermissao::topologia($topo, $visiveis, $this->super());
        }

        // O mapa vale pelo id com que este usuário o recebe em "mapas"; os hosts dele são o centro do recorte.
        [$erro, $lista] = $this->buscar($cliente, '/api/v1/mapas');
        if ($erro !== null) {
            return $erro;
        }
        // A lista cita hosts que a topologia não tem: os que saíram da leitura e ainda contam para o mapa guardado.
        $visiveis += $this->visiveis(array_values(array_diff(FiltroPermissao::hostids($lista), FiltroPermissao::hostids($topo))));
        $mapas = FiltroPermissao::mapas($lista, $visiveis, $topo, $this->sysmaps($lista), $this->super())['mapas'];
        $hosts = array_column($mapas, 'hosts', 'id')[$mapa] ?? null;

        return $hosts === null
            ? ClienteAgente::falha('nao_encontrado')
            : FiltroPermissao::recorte($topo, $visiveis, $mapa, $hosts, 1, $this->super());
    }

    private function vizinhanca(ClienteAgente $cliente): array {
        [$erro, $topo, $visiveis] = $this->rede($cliente);
        if ($erro !== null) {
            return $erro;
        }

        $host    = (string) $this->getInput('host');
        $recorte = FiltroPermissao::recorte($topo, $visiveis, 'vizinhanca:' . $host, [$host],
            (int) $this->getInput('saltos', 1), $this->super());

        return $recorte['nos'] ? $recorte : ClienteAgente::falha('nao_encontrado');
    }

    private function mapas(ClienteAgente $cliente): array {
        [$erro, $corpo] = $this->buscar($cliente, '/api/v1/mapas');
        if ($erro !== null) {
            return $erro;
        }

        $citados  = FiltroPermissao::hostids($corpo);
        $visiveis = $this->visiveis($citados);
        $topo     = [];

        // Algum mapa pode perder host: o estado dele é refeito com os que sobram (D-04b), e o estado de
        // cada host só vem na topologia. O criado na página e o aceito na mesa saem da lista (RD-30).
        // ponytail: o host ausente de um mapa guardado ("ausentes", FiltroPermissao::SO_DO_FILTRO) também traz a topologia,
        // sem precisar dela. Se o pedido a mais pesar, pedir só quando mapa do Zabbix ou de tag perde host.
        if (count($visiveis) < count($citados)) {
            [, $topo] = $this->buscar($cliente, '/api/v1/topologia');
        }

        return FiltroPermissao::mapas($corpo, $visiveis, $topo, $this->sysmaps($corpo), $this->super());
    }

    private function ligacao(ClienteAgente $cliente): array {
        [$erro, $topo, $visiveis] = $this->rede($cliente);
        if ($erro !== null) {
            return $erro;
        }

        // Procurada na rede já filtrada: o conflito (RD-17) depende das outras ligações que o usuário vê.
        $id = (string) $this->getInput('id');
        foreach (FiltroPermissao::topologia($topo, $visiveis, $this->super())['ligacoes'] as $lig) {
            if (($lig['id'] ?? null) === $id) {
                return $lig;
            }
        }
        return ClienteAgente::falha('nao_encontrado');
    }

    /** As tags dos hosts, para escolher as de um mapa criado (feature 014). Só quem cria mapa as recebe. */
    private function tags(ClienteAgente $cliente): array {
        if (!$this->super()) {
            return ClienteAgente::falha('nao_encontrado');
        }
        [$erro, $corpo] = $this->buscar($cliente, '/api/v1/tags');
        // O módulo é atualizado antes do agente, e só o agente que ainda não tem a rota responde 404 aqui.
        if (($erro['erro'] ?? null) === 'nao_encontrado') {
            return ClienteAgente::falha('pedido_invalido', 'O agente é de uma versão anterior à do módulo: atualize o agente.');
        }

        return $erro ?? FiltroPermissao::tags($corpo);
    }

    /** Só o Super Admin lê o texto livre das provas: motivo da IA e nome de sysmap (FiltroPermissao::FONTES). */
    private function super(): bool {
        return $this->getUserType() === USER_TYPE_SUPER_ADMIN;
    }

    /** [erro, topologia, visíveis]: a rede inteira como o agente a vê, e os hosts dela que o usuário enxerga. */
    private function rede(ClienteAgente $cliente): array {
        [$erro, $topo] = $this->buscar($cliente, '/api/v1/topologia');

        return [$erro, $topo, $erro === null ? $this->visiveis(FiltroPermissao::hostids($topo)) : []];
    }

    /** [erro, corpo]: o {"erro","detalhe"} do contrato e corpo vazio, ou null e o corpo do agente. */
    private function buscar(ClienteAgente $cliente, string $caminho, array $consulta = []): array {
        [$status, $corpo] = $cliente->pedir($caminho, $consulta);
        $erro = ClienteAgente::erro($status, $corpo);
        if ($erro !== null) {
            return [$erro, []];
        }

        return [null, $this->super() ? $corpo : FiltroPermissao::semNomeDeProxy($corpo, $this->proxies())];
    }

    /** Os proxies que o usuário enxerga: todos no Zabbix 7.0, os liberados ao grupo dele no 8.0. */
    private function proxies(): array {
        $proxies = API::Proxy()->get(['output' => ['proxyid'], 'preservekeys' => true]);

        return is_array($proxies) ? $proxies : [];
    }

    /**
     * D-02: dos hostids citados pelo agente, quais o usuário enxerga agora. A
     * API do Zabbix já aplica a permissão dele; a chave do resultado é o hostid.
     */
    private function visiveis(array $hostids): array {
        if (!$hostids) {
            return [];
        }
        $hosts = API::Host()->get([
            'output'       => ['hostid'],
            'hostids'      => $hostids,
            'preservekeys' => true,
        ]);

        return is_array($hosts) ? $hosts : [];
    }

    /**
     * Dos mapas do Zabbix citados pelo agente, quais o usuário enxerga. O map.get
     * aplica o compartilhamento do mapa e a permissão nos elementos dele.
     */
    private function sysmaps(array $corpo): array {
        $sysmapids = FiltroPermissao::sysmapids($corpo);
        if (!$sysmapids) {
            return [];
        }
        $mapas = API::Map()->get([
            'output'       => ['sysmapid'],
            'sysmapids'    => $sysmapids,
            'preservekeys' => true,
        ]);

        return is_array($mapas) ? $mapas : [];
    }
}
