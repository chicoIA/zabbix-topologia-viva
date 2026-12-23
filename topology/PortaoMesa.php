<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\NetworkTopology\Topology;

/**
 * PortaoMesa: decide o que da mesa de investigação segue para o agente
 * (feature 006, RF-08).
 *
 * O navegador manda {"abrir":"<superfície>","alvo":"…"} ou {"mensagem":<envelope
 * A2UI 1.0 com a ação do usuário>}. Só passa o que está nas listas fechadas e
 * que o perfil pode: Super Admin decide; usuário comum só abre o dossiê de
 * ligação cujas duas pontas enxerga, e isso é conferido aqui, antes do repasse.
 *
 * O campo "usuario" do contrato (_reversa_sdd/contratos/http-agente.md) é
 * escrito aqui. O pedido é remontado só com as chaves conhecidas, e assim um
 * "usuario" vindo do navegador não tem como chegar ao agente.
 *
 * Classe pura: a API do Zabbix e o HTTP entram como funções, e o teste as troca.
 */
final class PortaoMesa {

    public const SUPERFICIES = ['dossie', 'fila', 'conflito', 'escada', 'mapas'];

    /** action.name => só Super Admin? Tabela "Ações aceitas" do roadmap da 006. */
    public const ACOES = [
        'aceitar_ligacao'   => true,
        'rejeitar_ligacao'  => true,
        'pular_ligacao'     => true,
        'resolver_conflito' => true,
        'aceitar_mapa'      => true,
        'abrir_dossie'      => false,
    ];

    /** O mesmo formato que topologia.viva.dados aceita em "ligacao" (RD-29). */
    private const LIGACAO_RX = '/^lig:[0-9a-f]{12}$/D';

    /**
     * Atende um pedido da mesa. Devolve [status HTTP, resposta]: a resposta é o
     * array de envelopes A2UI do agente, ou o {"erro","detalhe"} do contrato com
     * o JS. Só a recusa do portão sai com 403; as outras falhas saem com 200,
     * como em topologia.viva.dados.
     *
     * @param mixed     $corpo    o pedido do navegador, já decodificado
     * @param bool      $csrfOk   o token CSRF da action conferiu
     * @param callable  $visiveis function(): array, os hosts que o usuário enxerga, com o
     *                            hostid na chave. Só é chamada para usuário comum
     * @param ?callable $agente   ClienteAgente::pedir(), ou null sem agente configurado
     */
    public static function atender($corpo, bool $csrfOk, string $userid, bool $super,
            callable $visiveis, ?callable $agente): array {
        // Sem token, nem o formato do pedido é comentado.
        if (!$csrfOk) {
            return [200, ClienteAgente::falha('pedido_invalido', 'Token CSRF inválido. Recarregue a página.')];
        }

        [$status, $pedido, $ligacao] = self::conferir($corpo, $super);
        if ($status === 403) {
            return [403, ClienteAgente::falha('proibido', 'Seu perfil não pode fazer isso.')];
        }
        if ($status !== 200) {
            return [200, ClienteAgente::falha('pedido_invalido')];
        }
        if ($agente === null) {
            return [200, ClienteAgente::falha('nao_configurado')];
        }

        $hosts = null;
        if (!$super) {
            // ponytail: a lista inteira de hosts visíveis a cada pedido; se pesar em
            // instalação grande, guardar por usuário durante alguns segundos.
            $conjunto = $visiveis();

            // O id é um resumo (RD-29): as pontas só o agente sabe. É uma leitura; a
            // rota a2ui só é chamada depois de conferidas. Ponta oculta responde
            // igual a ligação que não existe.
            if ($ligacao !== null) {
                [$st, $lig] = $agente('/api/v1/ligacao/' . $ligacao);
                $erro = ClienteAgente::erro($st, $lig);
                if ($erro === null && FiltroPermissao::ligacao($lig, $conjunto) === null) {
                    $erro = ClienteAgente::falha('nao_encontrado');
                }
                if ($erro !== null) {
                    return [200, $erro];
                }
            }
            $hosts = array_map('strval', array_keys($conjunto));
        }

        $pedido['usuario'] = ['id' => $userid, 'super' => $super, 'hosts' => $hosts];

        [$st, $envelopes] = $agente('/api/v1/a2ui', [], $pedido);
        $erro = ClienteAgente::erro($st, $envelopes);
        // O contrato é um array de envelopes; objeto não é resposta da mesa.
        if ($erro === null && $envelopes !== array_values($envelopes)) {
            $erro = ClienteAgente::falha('agente_fora');
        }

        return [200, $erro ?? $envelopes];
    }

    /**
     * Confere formato, listas e perfil. Devolve [status, pedido, ligacao]:
     *   400  fora do formato;
     *   403  superfície ou ação fora da lista, ou que este perfil não pode;
     *   200  "pedido" é o que segue para o agente, e "ligacao" é o id do dossiê
     *        pedido, se for um dossiê.
     * O perfil é conferido assim que se sabe o que foi pedido: ação forjada é 403
     * mesmo com o resto do envelope torto.
     */
    private static function conferir($corpo, bool $super): array {
        $fora = [400, null, null];
        $nao  = [403, null, null];

        if (!is_array($corpo) || isset($corpo['abrir']) === isset($corpo['mensagem'])) {
            return $fora;
        }

        if (isset($corpo['abrir'])) {
            $superficie = $corpo['abrir'];
            $alvo       = $corpo['alvo'] ?? null;

            if (!is_string($superficie)) {
                return $fora;
            }
            if (!in_array($superficie, self::SUPERFICIES, true) || (!$super && $superficie !== 'dossie')) {
                return $nao;
            }
            if ($superficie === 'dossie') {
                return self::ehLigacao($alvo) ? [200, ['abrir' => 'dossie', 'alvo' => $alvo], $alvo] : $fora;
            }
            if ($alvo === null) {
                return [200, ['abrir' => $superficie], null];
            }
            // Texto curto e sem caractere de controle; o que ele quer dizer é com o agente.
            return is_string($alvo) && preg_match('/^[^\x00-\x1F\x7F]{1,200}$/Du', $alvo) === 1
                ? [200, ['abrir' => $superficie, 'alvo' => $alvo], null]
                : $fora;
        }

        $acao = is_array($corpo['mensagem']) ? ($corpo['mensagem']['action'] ?? null) : null;
        $nome = is_array($acao) ? ($acao['name'] ?? null) : null;

        if (!is_string($nome)) {
            return $fora;
        }
        if (!isset(self::ACOES[$nome]) || (self::ACOES[$nome] && !$super)) {
            return $nao;
        }
        // Nenhuma ação da lista tem contexto vazio. Isso importa: {} vira [] ao
        // passar pelo PHP, e o agente o recusaria.
        $contexto = $acao['context'] ?? null;
        if (!is_array($contexto) || !$contexto) {
            return $fora;
        }

        $ligacao = null;
        if ($nome === 'abrir_dossie') {
            $ligacao = $contexto['id'] ?? null;
            if (!self::ehLigacao($ligacao)) {
                return $fora;
            }
        }

        return [200, ['mensagem' => $corpo['mensagem']], $ligacao];
    }

    private static function ehLigacao($id): bool {
        return is_string($id) && preg_match(self::LIGACAO_RX, $id) === 1;
    }
}
