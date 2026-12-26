<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Topology;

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
 * O mapa que uma pessoa cria na página (RD-30) entra por aqui, nas ações
 * salvar_mapa e apagar_mapa. O contexto delas é conferido com as mesmas regras
 * do agente (agente/mesa.py) e segue remontado: só as chaves do contrato, com o
 * nome já limpo.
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
        'salvar_mapa'       => true,
        'apagar_mapa'       => true,
        'abrir_dossie'      => false,
    ];

    /** Letras do nome de um mapa: o resto é cortado, como no agente (investigador.MAX_NOME). */
    private const MAX_NOME = 40;

    /** Hosts de um mapa criado na página, escolhidos a dedo (mesa.MAX_HOSTS, no agente). */
    private const MAX_HOSTS = 500;

    /** Tags de um mapa criado na página (mesa.MAX_TAGS, no agente). */
    private const MAX_TAGS = 20;

    /** O mesmo formato que topologia.viva.dados aceita em "ligacao" (RD-29). */
    private const LIGACAO_RX = '/^lig:[0-9a-f]{12}$/D';

    /** Id do mapa criado na página, e dos que a mesa guarda e deixa apagar: o criado e o recorte da IA aceito. */
    private const MAPA_MANUAL_RX   = '/^manual:[0-9a-f]{12}$/D';
    private const MAPA_GUARDADO_RX = '/^(?:manual|ia):[0-9a-f]{12}$/D';

    private const HOSTID_RX = '/^[0-9]{1,20}$/D';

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
        elseif ($nome === 'salvar_mapa' || $nome === 'apagar_mapa') {
            $contexto = $nome === 'salvar_mapa' ? self::mapaASalvar($contexto) : self::mapaAApagar($contexto);
            if ($contexto === null) {
                return $fora;
            }
            $corpo['mensagem']['action']['context'] = $contexto;
        }

        return [200, ['mensagem' => $corpo['mensagem']], $ligacao];
    }

    private static function ehLigacao($id): bool {
        return is_string($id) && preg_match(self::LIGACAO_RX, $id) === 1;
    }

    /**
     * RD-30: o contexto de salvar_mapa só com as chaves do contrato, ou null se
     * ele não serve. "hosts" é uma lista de 1 a MAX_HOSTS hostids, em texto só de
     * dígitos e sem repetição; quais deles existem, só o agente sabe. Com "tags"
     * (feature 014), ela pode vir vazia: os hosts são os que têm uma delas. Sem
     * "id" o agente cria o mapa; com o id de um mapa criado na página, troca nome,
     * hosts e tags.
     */
    private static function mapaASalvar(array $contexto): ?array {
        $nome  = self::nomeDeMapa($contexto['nome'] ?? null);
        $hosts = $contexto['hosts'] ?? null;
        $tags  = self::tags($contexto['tags'] ?? []);
        $id    = $contexto['id'] ?? null;

        if ($nome === '' || $tags === null || !is_array($hosts) || (!$hosts && !$tags) || $hosts !== array_values($hosts)
                || count($hosts) > self::MAX_HOSTS) {
            return null;
        }
        foreach ($hosts as $hostid) {
            if (!is_string($hostid) || preg_match(self::HOSTID_RX, $hostid) !== 1) {
                return null;
            }
        }
        if (count(array_unique($hosts)) !== count($hosts)
                || ($id !== null && !(is_string($id) && preg_match(self::MAPA_MANUAL_RX, $id) === 1))) {
            return null;
        }

        return ['nome' => $nome, 'hosts' => $hosts] + ($tags ? ['tags' => $tags] : []) + ($id !== null ? ['id' => $id] : []);
    }

    /**
     * As tags de um mapa criado, só com as chaves do contrato, ou null se a lista
     * não serve: até MAX_TAGS, sem repetição, com o nome de 1 a 255 letras e o
     * valor de 0 a 255 (vazio é qualquer valor), como no Zabbix. O texto não é
     * limpo: tem de ser igual ao que está no cadastro do host.
     */
    private static function tags($tags): ?array {
        if (!is_array($tags) || $tags !== array_values($tags) || count($tags) > self::MAX_TAGS) {
            return null;
        }
        $limpas = [];
        foreach ($tags as $par) {
            $tag   = is_array($par) ? ($par['tag'] ?? null) : null;
            $valor = is_array($par) ? ($par['valor'] ?? null) : null;
            if (!is_string($tag) || preg_match('/^.{1,255}$/Dus', $tag) !== 1
                    || !is_string($valor) || preg_match('/^.{0,255}$/Dus', $valor) !== 1
                    || in_array(['tag' => $tag, 'valor' => $valor], $limpas, true)) {
                return null;
            }
            $limpas[] = ['tag' => $tag, 'valor' => $valor];
        }

        return $limpas;
    }

    /** RD-30: o contexto de apagar_mapa. Só se apaga o que a mesa guarda: mapa do Zabbix e de tag, não. */
    private static function mapaAApagar(array $contexto): ?array {
        $id = $contexto['id'] ?? null;

        return is_string($id) && preg_match(self::MAPA_GUARDADO_RX, $id) === 1 ? ['id' => $id] : null;
    }

    /**
     * O nome que a pessoa digitou, com a limpeza do agente (correlacao.nome_limpo
     * e mesa._nome_de_mapa): caractere de controle vira espaço, espaços seguidos
     * viram um, os das pontas saem, e o que passa de MAX_NOME letras é cortado.
     * O que não é texto, ou não é UTF-8, sai vazio. Controle, formato, uso
     * privado e separador são o que o Python não tem como imprimível; o espaço
     * comum vai junto e volta um só. O \p{Cn} fica de fora de propósito: letra
     * que o PCRE deste PHP ainda não conhece segue como veio, e o agente decide.
     */
    private static function nomeDeMapa($nome): string {
        $limpo = is_string($nome) ? preg_replace('/[\p{Cc}\p{Cf}\p{Co}\p{Z}]+/u', ' ', $nome) : null;
        if (!is_string($limpo) || preg_match('/^.{0,' . self::MAX_NOME . '}/us', trim($limpo), $m) !== 1) {
            return '';
        }

        return rtrim($m[0]);
    }
}
