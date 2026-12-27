<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Topology;

/**
 * PortaoConversa: decide o que da conversa no mapa segue para o agente
 * (feature 009; contrato em _reversa_forward/009-conversa-no-mapa/roadmap.md,
 * seções 5.2 e 5.4).
 *
 * O navegador manda o "pedido" de POST /api/v1/conversa: {"tipo":"estado",…}.
 * Só passa o que está nas listas fechadas (tipo, ação, campos e tamanhos) e que
 * a pessoa pode. Corrigem o Super Admin e os grupos que ele escolheu na
 * configuração (013, D-24); os demais consultam o estado, falam, recomeçam a
 * conversa e pedem explicação. O que cada um enxerga quem confere é o agente,
 * com a lista de hosts que vai em "usuario": ela só falta para o Super Admin.
 *
 * O campo "usuario" é escrito aqui, com o que o Zabbix diz da sessão. O pedido
 * é remontado só com as chaves conhecidas, e assim um "usuario" vindo do
 * navegador não tem como chegar ao agente.
 *
 * Classe pura: a API do Zabbix e o HTTP entram como funções, e o teste as troca.
 */
final class PortaoConversa {

    /** pedido.tipo => só quem corrige? A mesma tabela de agente/conversa.py (TIPOS). */
    public const TIPOS = [
        'estado'     => false,
        'dizer'      => false,
        'acao'       => false,
        'nova'       => false,
        'confirmar'  => true,
        'descartar'  => true,
        'correcoes'  => true,
        'abrir_mcp'  => true,
        'fechar_mcp' => true,
    ];

    /**
     * ação => [só quem corrige?, argumento => tamanho máximo]. Tamanho 0 é número
     * inteiro. As mesmas ações, argumentos e tamanhos de agente/mcp.py
     * (FERRAMENTAS); não há ação para confirmar.
     */
    public const ACOES = [
        'explicar_ligacao' => [false, ['ligacao' => 16, 'host' => 128]],
        'propor_correcao'  => [true, ['ligacao' => 16, 'a' => 128, 'porta_a' => 64, 'b' => 128, 'porta_b' => 64, 'camada' => 7]],
        'definir_tipo'     => [true, ['ligacao' => 16, 'host' => 128, 'tipo' => 16]],
        'procurar_itens'   => [true, ['host' => 128, 'texto' => 128]],
        'associar_item'    => [true, ['host' => 128, 'porta' => 255, 'entrada' => 1024, 'saida' => 1024, 'erros_entrada' => 1024, 'erros_saida' => 1024]],
        'desfazer'         => [true, ['correcao' => 0, 'ligacao' => 16, 'host' => 128]],
    ];

    /**
     * Os campos que cada tipo de pedido leva, além de "tipo". "desde" vale em
     * todos: a resposta é sempre o estado, e com ele só vêm as mensagens novas.
     * "edicao" é a do rascunho que a página mostrou: sem ela não há o que
     * confirmar (RF-06). "dono" é o usuário de quem se encerra o acesso ao /mcp, e
     * só o Super Admin o manda (013, RF-20).
     */
    private const CAMPOS = [
        'estado'     => ['desde', 'assunto'],
        'dizer'      => ['texto', 'assunto', 'desde'],
        'acao'       => ['nome', 'argumentos', 'desde'],
        'confirmar'  => ['edicao', 'desde'],
        'descartar'  => ['item', 'desde'],
        'nova'       => ['desde'],
        'correcoes'  => ['desde'],
        'abrir_mcp'  => ['agente', 'desde'],
        'fechar_mcp' => ['agente', 'dono', 'desde'],
    ];

    /** De qual agente da pessoa é o acesso ao /mcp (feature 012). A mesma lista de agente/conversa.py (AGENTES). */
    public const AGENTES = ['claude', 'codex', 'opencode', 'gemini', 'antigravity', 'outro'];

    /** O que cabe em 2 minutos de voz (014). A mesma conta de agente/conversa.py. */
    public const MAX_FALA = 3000;
    public const MAX_NOME = 60;

    /** O mesmo formato que topologia.viva.dados aceita em "ligacao" (RD-29). */
    private const LIGACAO_RX = '/^lig:[0-9a-f]{12}$/D';

    /**
     * Atende um pedido da conversa. Devolve [status HTTP, resposta]: a resposta é
     * o estado da conversa, como o agente o mandou, ou o {"erro","detalhe"} do
     * contrato com o JS. Só a recusa do portão sai com 403; as outras falhas saem
     * com 200, como em topologia.viva.dados.
     *
     * @param mixed     $corpo    o pedido do navegador, já decodificado
     * @param bool      $csrfOk   o token CSRF da action conferiu
     * @param string    $nome     o nome de exibição do usuário (ver nome())
     * @param bool      $super    é Super Admin: vê a rede inteira, e sempre corrige
     * @param bool      $corrige  está em um dos grupos que corrigem
     * @param callable  $visiveis function(): array, os hosts que o usuário enxerga, com o
     *                            hostid na chave. Só não é chamada para o Super Admin
     * @param ?callable $agente   ClienteAgente::pedir(), ou null sem agente configurado
     * @param string    $url      o endereço do agente que o módulo conhece, para o agente da pessoa (/mcp)
     */
    public static function atender($corpo, bool $csrfOk, string $userid, string $nome, bool $super,
            bool $corrige, callable $visiveis, ?callable $agente, string $url = ''): array {
        // Sem token, nem o formato do pedido é comentado.
        if (!$csrfOk) {
            return [200, ClienteAgente::falha('pedido_invalido', 'Token CSRF inválido. Recarregue a página.')];
        }

        $corrige = $super || $corrige;
        [$status, $pedido] = self::conferir($corpo, $corrige, $super);
        if ($status === 403) {
            return [403, ClienteAgente::falha('proibido', 'Seu perfil não pode fazer isso.')];
        }
        if ($status !== 200) {
            return [200, ClienteAgente::falha('pedido_invalido')];
        }
        if ($agente === null) {
            return [200, ClienteAgente::falha('nao_configurado')];
        }

        // ponytail: a lista inteira de hosts visíveis a cada pedido de quem não é Super Admin, e o
        // painel dele consulta a cada 3 s. Se pesar em instalação grande, guardar por
        // usuário durante alguns segundos.
        $hosts = $super ? null : array_map('strval', array_keys($visiveis()));

        [$st, $estado] = $agente('/api/v1/conversa', [], [
            'usuario' => ['id' => $userid, 'nome' => $nome, 'super' => $super, 'corrige' => $corrige, 'hosts' => $hosts],
            'pedido'  => $pedido,
        ]);
        $erro = ClienteAgente::erro($st, $estado);
        // O contrato é um objeto com a versão do diário; outra coisa não é o estado da conversa.
        if ($erro === null && !is_int($estado['versao'] ?? null)) {
            $erro = ClienteAgente::falha('agente_fora');
        }
        if ($erro !== null) {
            return [200, $erro];
        }

        // O agente da pessoa fala direto com o do mapa, da máquina dela. O endereço é o que o
        // agente do mapa informa (MCP_URL); sem ele, o que o módulo conhece, e a página avisa.
        // Os dois campos entram no comando que ela cola no terminal: só passam no formato.
        if ($pedido['tipo'] === 'abrir_mcp' && is_array($estado['mcp'] ?? null)) {
            ['token' => $token, 'url' => $informada] = $estado['mcp'] + ['token' => null, 'url' => null];
            if (!is_string($token) || preg_match('/^[A-Za-z0-9_-]{1,128}$/D', $token) !== 1) {
                return [200, ClienteAgente::falha('agente_fora')];
            }
            if (!is_string($informada) || !ClienteAgente::urlValida($informada)) {
                $estado['mcp']['url'] = rtrim($url, '/') . '/mcp';
                $estado['mcp']['do_modulo'] = true;
            }
        }

        return [200, $estado];
    }

    /**
     * O nome de exibição a partir dos dados da sessão (CWebUser::$data, igual no
     * Zabbix 7.0 e no 8.0): nome e sobrenome, ou o nome de usuário. É dado: sai em
     * uma linha, sem caractere de controle e com até 60 caracteres. Vazio se não
     * houver o que mostrar; o agente então mostra o id.
     */
    public static function nome(array $sessao): string {
        $partes = [];
        foreach (['name', 'surname'] as $campo) {
            if (is_string($sessao[$campo] ?? null)) {
                $partes[] = $sessao[$campo];
            }
        }
        foreach ([implode(' ', $partes), is_string($sessao['username'] ?? null) ? $sessao['username'] : ''] as $bruto) {
            // \p{C} leva os caracteres de controle e os de formato (como o que inverte
            // a escrita); \p{Z}, toda forma de espaço e de quebra de linha.
            $limpo = preg_replace('/[\p{C}\p{Z}]+/u', ' ', $bruto);
            if (is_string($limpo) && preg_match('/^.{1,' . self::MAX_NOME . '}/u', trim($limpo), $m) === 1) {
                return rtrim($m[0]);
            }
        }
        return '';
    }

    /**
     * Confere formato, listas e perfil. Devolve [status, pedido]:
     *   400  fora do formato;
     *   403  tipo ou ação fora da lista, ou que esta pessoa não pode;
     *   200  "pedido" é o que segue para o agente, só com as chaves conhecidas.
     * O perfil é conferido assim que se sabe o que foi pedido: ação forjada é 403
     * mesmo com o resto do pedido torto.
     */
    private static function conferir($corpo, bool $corrige, bool $super): array {
        $fora = [400, null];
        $nao  = [403, null];

        $tipo = is_array($corpo) ? ($corpo['tipo'] ?? null) : null;
        if (!is_string($tipo)) {
            return $fora;
        }
        if (!isset(self::TIPOS[$tipo]) || (self::TIPOS[$tipo] && !$corrige)) {
            return $nao;
        }

        if ($tipo === 'fechar_mcp' && ($corpo['dono'] ?? null) !== null && !$super) {
            return $nao;
        }

        $pedido = ['tipo' => $tipo];
        $argumentos = [];
        if ($tipo === 'acao') {
            $nome = $corpo['nome'] ?? null;
            if (!is_string($nome)) {
                return $fora;
            }
            if (!isset(self::ACOES[$nome]) || (self::ACOES[$nome][0] && !$corrige)) {
                return $nao;
            }
            $argumentos = self::ACOES[$nome][1];
        }

        foreach (self::CAMPOS[$tipo] as $campo) {
            $valor = $corpo[$campo] ?? null;
            // Nulo é o mesmo que ausente. Só a fala e a edição do rascunho não podem
            // faltar; o "nome" já foi conferido.
            if ($valor === null) {
                if ($campo === 'texto' || $campo === 'edicao') {
                    return $fora;
                }
                continue;
            }
            switch ($campo) {
                case 'desde':
                case 'edicao':
                    $serve = is_int($valor) && $valor >= 0;
                    break;
                case 'item':
                    $serve = is_int($valor) && $valor >= 1;
                    break;
                case 'texto':
                    $serve = self::ehTexto($valor, self::MAX_FALA);
                    break;
                case 'agente':
                    $serve = in_array($valor, self::AGENTES, true);
                    break;
                case 'dono':
                    $serve = is_string($valor) && preg_match('/^\d{1,20}$/D', $valor) === 1;
                    break;
                case 'assunto':
                    $serve = is_array($valor) && count($valor) === 1 && (
                        (is_string($valor['ligacao'] ?? null) && preg_match(self::LIGACAO_RX, $valor['ligacao']) === 1)
                        || (is_string($valor['host'] ?? null) && preg_match('/^\d{1,20}$/D', $valor['host']) === 1));
                    break;
                case 'argumentos':
                    // Argumento fora da lista não é descartado: sem ele o pedido viraria
                    // outro (trocar sem a porta nova é tirar). Nulo é o mesmo que ausente.
                    $serve = is_array($valor);
                    foreach ($serve ? $valor : [] as $chave => $dado) {
                        $maximo = $argumentos[$chave] ?? null;
                        $serve  = $serve && $maximo !== null && ($dado === null
                            || ($maximo === 0 ? is_int($dado) && $dado >= 1 : self::ehTexto($dado, $maximo, 0)));
                    }
                    // {} vira [] ao passar pelo PHP, e o agente espera um objeto: vazio, não vai.
                    $valor = $serve ? array_filter($valor, static fn($dado) => $dado !== null) : [];
                    if ($serve && !$valor) {
                        continue 2;
                    }
                    break;
                default:
                    $serve = true;   // "nome", já conferido contra a lista
            }
            if (!$serve) {
                return $fora;
            }
            $pedido[$campo] = $valor;
        }

        return [200, $pedido];
    }

    /** Texto UTF-8 com o número de caracteres entre $minimo e $maximo. */
    private static function ehTexto($valor, int $maximo, int $minimo = 1): bool {
        return is_string($valor) && preg_match('/^.{' . $minimo . ',' . $maximo . '}$/Dsu', $valor) === 1;
    }
}
