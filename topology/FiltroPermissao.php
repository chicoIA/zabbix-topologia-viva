<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\NetworkTopology\Topology;

/**
 * FiltroPermissao: recorta a resposta do agente ao que o usuário enxerga (RF-02).
 *
 * O agente não conhece permissão. Quem chama pergunta à API do Zabbix quais dos
 * hostids citados o usuário vê (hostids() diz quais perguntar) e entrega o
 * conjunto aqui. Classe pura: nenhuma chamada de API, banco ou rede.
 *
 * Regras:
 *   - host fora do conjunto some, com toda ligação que toque nele;
 *   - segmento some com o dono: o id dele carrega hostid e porta do dono;
 *   - proxy e servidor só ficam com um host visível ligado a eles (D-03);
 *   - prova fornecida por nó oculto sai, e ligação sem prova sai junto;
 *   - texto de prova que não fala só das duas pontas (motivo da IA, nome do
 *     sysmap) vai inteiro só para o Super Admin; os demais leem a frase fixa;
 *   - conflito (RD-17) só fica se a outra ligação da porta também ficou;
 *   - host oculto que um segmento anuncia por LLDP soma em nao_monitorados:
 *     para este usuário ele é um vizinho fora do Zabbix, e a contagem da prova
 *     do segmento continua fechando sem dizer quantos são ocultos;
 *   - recorte (mapa ou vizinhança) é feito aqui, DEPOIS do filtro, sobre a rede
 *     inteira: o caminho nunca passa por nó oculto;
 *   - cobertura é refeita sobre o que sobrou (D-04);
 *   - mapa do Zabbix só passa para quem o enxerga no Zabbix; mapa automático que
 *     perde host ganha id e nome do primeiro host visível (D-04b); mapa aceito
 *     na mesa (origem ia) que perde host sai da lista;
 *   - nó de tipo desconhecido e campo fora do esquema não passam.
 *
 * O que o filtro não esconde: host que perde todos os vizinhos fica sem
 * ligação. A de gerência (RD-21) não é inventada aqui, porque o PHP não calcula
 * topologia.
 *
 * $visiveis é sempre um conjunto com o hostid na chave, como devolve
 * API::Host()->get() com preservekeys; $sysmaps é o mesmo com o sysmapid, de
 * API::Map()->get().
 */
final class FiltroPermissao {

    /** Do pior para o melhor: o estado de um mapa é o pior entre os hosts dele (D-04b). */
    private const PIOR = ['queda', 'cego', 'problema', 'desconhecido', 'vivo'];

    /** Como o agente nomeia o mapa automático, pelo host central (agente/correlacao.py). */
    private const VIZINHANCA = 'Vizinhança de ';

    /** Zabbix 8.0: no lugar do nome do proxy que o usuário não enxerga. */
    public const PROXY_OCULTO = 'proxy sem acesso';

    /**
     * Os campos de _reversa_sdd/contratos/topologia.schema.json e da lista de
     * mapas. O que o agente mandar fora daqui não passa (RD-26); o teste compara
     * esta lista com o esquema.
     */
    public const CAMPOS = [
        'no'         => ['id', 'tipo', 'nome', 'ip', 'papel', 'estado', 'severidade', 'nao_monitorados', 'medido_por', 'portas'],
        'medido_por' => ['id', 'nome', 'estado'],
        'porta'      => ['nome', 'descricao', 'estado', 'membros', 'vlans'],
        'vlan'       => ['id', 'interface', 'descricao', 'estado', 'aninhamento'],
        'ligacao'    => ['id', 'a', 'b', 'porta_a', 'porta_b', 'camada', 'transporte', 'vlans', 'estado', 'epicentro',
                         'confianca', 'veredito', 'conflito', 'provas'],
        'prova'      => ['fonte', 'de', 'texto'],
        'mapa'       => ['id', 'nome', 'origem', 'hosts', 'estado'],
    ];

    /**
     * As fontes de prova do esquema, cada uma com o que lê quem não é Super Admin:
     * null é o texto do agente, que só fala das duas pontas e do que o Zabbix já
     * mostra delas (porta, descrição, tag, vizinho anunciado). As outras levam
     * frase fixa: o motivo da IA é texto livre e pode citar um terceiro host (a
     * frase é a da mesa, agente/mesa.py), e a prova de mapa traz o nome do
     * sysmap, que no Zabbix tem compartilhamento próprio. O teste compara as
     * chaves com o esquema: fonte nova obriga a decidir aqui.
     */
    public const FONTES = [
        'manual' => null, 'tag' => null, 'lldp' => null, 'cdp' => null, 'ssh' => null, 'radio' => null,
        'roteamento' => null,
        // ponytail: sem o nome do sysmap até para quem o enxerga. Para devolvê-lo, o agente
        // precisa mandar o sysmapid na prova, e o filtro conferir com $sysmaps.
        'mapa'       => 'mapa do Zabbix',
        'par_ptp'    => null, 'rede' => null, 'descricao' => null,
        'ia'         => 'proposta do investigador de IA; o motivo aparece para quem decide',
        'gerencia'   => null,
    ];

    /** Hostids citados na resposta (topologia, ligação avulsa ou lista de mapas). */
    public static function hostids(array $corpo): array {
        $ids = [];
        $anota = static function ($id) use (&$ids): void {
            $dono = self::dono($id);
            if ($dono !== null) {
                $ids[$dono] = true;
            }
        };

        foreach (self::lista($corpo['nos'] ?? null) as $no) {
            $anota($no['id'] ?? null);
        }
        foreach (self::lista($corpo['ligacoes'] ?? [$corpo]) as $lig) {
            $anota($lig['a'] ?? null);
            $anota($lig['b'] ?? null);
            foreach (self::lista($lig['provas'] ?? null) as $prova) {
                $anota($prova['de'] ?? null);
            }
        }
        foreach (self::lista($corpo['mapas'] ?? null) as $mapa) {
            foreach (self::hostsDoMapa($mapa) as $hostid) {
                $ids[$hostid] = true;
            }
        }

        return array_map('strval', array_keys($ids));
    }

    /** Sysmapids dos mapas do Zabbix citados em /mapas, para perguntar à API quais o usuário enxerga. */
    public static function sysmapids(array $corpo): array {
        $ids = [];
        foreach (self::lista($corpo['mapas'] ?? null) as $mapa) {
            if (is_string($mapa['id'] ?? null) && preg_match('/^zabbix:(\d+)$/D', $mapa['id'], $m)) {
                $ids[$m[1]] = true;
            }
        }
        return array_map('strval', array_keys($ids));
    }

    /**
     * Resposta de /topologia (a rede inteira), só com o que o usuário enxerga.
     * $super é o Super Admin: só ele lê o texto livre das provas (FONTES).
     */
    public static function topologia(array $topo, array $visiveis, bool $super = false): array {
        $nos = [];
        foreach (self::lista($topo['nos'] ?? null) as $no) {
            $id = $no['id'] ?? null;
            if (self::passa($id, $visiveis)) {
                $nos[$id] = self::no($no);
            }
        }

        $ligacoes = [];
        $ocultos  = [];   // segmento visível => hosts ocultos que ele anuncia por LLDP
        $parciais = [];   // ponto desenhado no mapa => true, se este usuário não enxerga todos os hosts dele
        foreach (self::lista($topo['ligacoes'] ?? null) as $bruta) {
            $lig = self::ligacao($bruta, $visiveis, $super);
            if ($lig !== null && isset($nos[$lig['a']], $nos[$lig['b']])) {
                $ligacoes[] = $lig;
                continue;
            }
            $a = $bruta['a'] ?? null;
            $b = $bruta['b'] ?? null;
            foreach ([[$a, $b], [$b, $a]] as [$segmento, $host]) {
                if (is_string($segmento) && isset($nos[$segmento]) && strncmp($segmento, 'segmento:', 9) === 0
                        && self::ehHost($host) && !isset($nos[$host])
                        && in_array('lldp', array_column(self::lista($bruta['provas'] ?? null), 'fonte'), true)) {
                    $ocultos[$segmento][$host] = true;
                }
                if (is_string($segmento) && isset($nos[$segmento]) && self::ehHost($host) && !isset($nos[$host])
                        && preg_match('/^segmento:\d+:desenho/', $segmento) === 1) {
                    $parciais[$segmento] = true;
                }
            }
        }

        // Para este usuário, o host oculto do segmento é um vizinho fora do Zabbix. Sem isso,
        // "3 vizinhos LLDP" na prova menos nao_monitorados daria quantos hosts ele não vê.
        foreach ($ocultos as $segmento => $hosts) {
            $nos[$segmento]['nao_monitorados'] = ($nos[$segmento]['nao_monitorados'] ?? 0) + count($hosts);
        }

        // O estado do ponto desenhado junta o de todos os ligados nele (RD-22), e contaria o dos ocultos. Para
        // este usuário ele é desconhecido, e a ligação só diz o que o host à vista diz (RD-23).
        // ponytail: a porta caída do roteador que leva ao ponto também se perde aqui; ela continua no nó dele.
        foreach ($parciais as $ponto => $_) {
            $nos[$ponto]['estado'] = 'desconhecido';
        }
        foreach ($ligacoes as $i => $lig) {
            $host = isset($parciais[$lig['b']]) ? $lig['a'] : (isset($parciais[$lig['a']]) ? $lig['b'] : null);
            if ($host !== null) {
                $estado = $nos[$host]['estado'] ?? null;
                $ligacoes[$i]['estado']    = in_array($estado, ['cego', 'queda'], true) ? $estado : 'desconhecido';
                $ligacoes[$i]['epicentro'] = $estado === 'queda';
            }
        }

        return self::montar($topo, is_string($topo['mapa'] ?? null) ? $topo['mapa'] : 'todos',
            $nos, self::semConflitoOculto($ligacoes));
    }

    /**
     * O recorte ao redor de $hostids, a até $saltos ligações, feito sobre o que o
     * usuário enxerga: quem só se alcança passando por nó oculto não entra. Segue
     * a regra do agente (correlacao._ao_redor): segmento não conta salto, e proxy
     * e servidor não dão passagem. $topo é a rede inteira; sem nenhum dos
     * $hostids visível, o recorte sai vazio.
     */
    public static function recorte(array $topo, array $visiveis, string $mapa, array $hostids, int $saltos,
            bool $super = false): array {
        $tudo = self::topologia($topo, $visiveis, $super);
        $nos  = array_column($tudo['nos'], null, 'id');

        $vizinhos = [];
        foreach ($tudo['ligacoes'] as $lig) {
            $vizinhos[$lig['a']][$lig['b']] = $vizinhos[$lig['b']][$lig['a']] = true;
        }

        $vistos = [];
        foreach ($hostids as $hostid) {
            if (isset($nos['host:' . $hostid])) {
                $vistos['host:' . $hostid] = true;
            }
        }
        $fronteira = $vistos;
        for ($salto = 0; $salto < max(1, min(4, $saltos)) && $fronteira; $salto++) {
            $alcance = [];
            foreach ($fronteira as $no => $_) {
                if (self::dono($no) !== null) {   // host ou segmento
                    $alcance += $vizinhos[$no] ?? [];
                }
            }
            foreach ($alcance as $no => $_) {
                if (strncmp((string) $no, 'segmento:', 9) === 0) {
                    $alcance += $vizinhos[$no] ?? [];
                }
            }
            $fronteira = array_diff_key($alcance, $vistos);
            $vistos   += $fronteira;
        }

        return self::montar($tudo, $mapa, array_intersect_key($nos, $vistos),
            array_values(array_filter($tudo['ligacoes'], static function (array $lig) use ($vistos): bool {
                return isset($vistos[$lig['a']], $vistos[$lig['b']]);
            })));
    }

    /**
     * Uma ligação, ou null se o usuário não pode vê-la: ponta oculta, nenhuma
     * ponta que seja host, ou nenhuma prova vinda de nó visível. Sem $super, o
     * texto da prova de fonte com frase fixa (FONTES) é trocado por ela, e o de
     * fonte que o esquema não tem sai vazio.
     */
    public static function ligacao(array $lig, array $visiveis, bool $super = false): ?array {
        $a = $lig['a'] ?? null;
        $b = $lig['b'] ?? null;

        if (!self::passa($a, $visiveis) || !self::passa($b, $visiveis)
                || (!self::ehHost($a) && !self::ehHost($b))) {
            return null;
        }

        $provas = [];
        foreach (self::lista($lig['provas'] ?? null) as $prova) {
            $de = $prova['de'] ?? null;
            // Proxy só fornece prova da própria ligação de gerência.
            if ($de === $a || $de === $b || $de === 'servidor'
                    || (self::dono($de) !== null && self::passa($de, $visiveis))) {
                $prova = self::so($prova, 'prova');
                $fonte = is_string($prova['fonte'] ?? null) ? $prova['fonte'] : '';
                // "??" não serve: null aqui quer dizer "o texto do agente passa".
                $fixo  = array_key_exists($fonte, self::FONTES) ? self::FONTES[$fonte] : '';
                if (!$super && $fixo !== null) {
                    $prova['texto'] = $fixo;
                }
                if (!in_array($prova, $provas, true)) {   // a frase fixa repetida diria em quantos mapas o par está
                    $provas[] = $prova;
                }
            }
        }
        if (!$provas) {
            return null;
        }

        $lig['provas'] = $provas;
        return self::so($lig, 'ligacao');
    }

    /**
     * Resposta de /mapas: host oculto sai da lista e mapa que fica vazio some.
     *
     * Mapa do Zabbix só passa se o usuário o enxerga no Zabbix ($sysmaps): o
     * nome é o do sysmap, e o agente não sabe com quem ele é compartilhado.
     *
     * Mapa que perdeu host tem o estado refeito com os que sobraram: o do agente
     * contava com o host oculto. Se for automático, id e nome também são
     * refeitos, com o primeiro host visível: o agente monta "auto:<menor hostid>"
     * e "Vizinhança de <host central>", e qualquer um dos dois pode ser o oculto.
     * O de "só gerência" mantém os dele, que são do proxy (visível com o host,
     * D-03). Estado e nome dos hosts vêm de $topo, a rede inteira.
     *
     * Mapa aceito na mesa (origem "ia", feature 006) que perdeu host sai da
     * lista: o nome é texto livre, escrito para o conjunto inteiro, e o id é um
     * resumo dos hostids; qualquer um dos dois entregaria o oculto, e refazê-los
     * como no automático repetiria o id do mapa automático desses hosts, que
     * continua na lista. Com todos os hosts visíveis ele passa como veio. O
     * mesmo vale para mapa de origem que o filtro não conhece.
     *
     * Um id por mapa: se o agente repetir um, vale o primeiro.
     */
    public static function mapas(array $corpo, array $visiveis, array $topo, array $sysmaps): array {
        $daRede = [];
        foreach (self::lista($topo['nos'] ?? null) as $no) {
            if (self::ehHost($no['id'] ?? null)) {
                $daRede[self::dono($no['id'])] = $no;
            }
        }

        $mapas = [];
        foreach (self::lista($corpo['mapas'] ?? null) as $mapa) {
            $id = $mapa['id'] ?? null;
            if (!is_string($id)) {
                continue;
            }
            $doZabbix = ($mapa['origem'] ?? null) === 'zabbix' || strncmp($id, 'zabbix:', 7) === 0;
            if ($doZabbix && !(preg_match('/^zabbix:(\d+)$/D', $id, $m) && isset($sysmaps[$m[1]]))) {
                continue;
            }

            $todos = self::hostsDoMapa($mapa);
            $hosts = array_values(array_filter($todos, static function (string $h) use ($visiveis): bool {
                return isset($visiveis[$h]);
            }));
            if (!$hosts) {
                continue;
            }
            if (count($hosts) < count($todos)) {
                $automatico = ($mapa['origem'] ?? null) === 'auto'
                    && preg_match('/^auto:(?:\d+|proxy:\d+|servidor)$/D', $id) === 1;
                if (!$doZabbix && !$automatico) {
                    continue;
                }
                $restantes = array_map(static function (string $h) use ($daRede) {
                    return $daRede[$h]['estado'] ?? 'desconhecido';
                }, $hosts);
                $mapa['estado'] = 'desconhecido';
                foreach (self::PIOR as $estado) {
                    if (in_array($estado, $restantes, true)) {
                        $mapa['estado'] = $estado;
                        break;
                    }
                }
                if (preg_match('/^auto:\d+$/D', $id) === 1) {
                    $nome         = $daRede[$hosts[0]]['nome'] ?? null;
                    $mapa['id']   = 'auto:' . $hosts[0];
                    $mapa['nome'] = self::VIZINHANCA . (is_string($nome) ? $nome : $hosts[0]);
                }
            }
            $mapa['hosts'] = $hosts;
            $mapas[$mapa['id']] ??= self::so($mapa, 'mapa');
        }
        $mapas = array_values($mapas);

        // A ordem do agente: mapas do Zabbix pelo sysmapid, automáticos pelo menor hostid, e o resto
        // como veio. Refeita porque o id trocado, fora do lugar, diria que havia um hostid menor.
        $ordem = static function (array $mapa): array {
            return preg_match('/^(zabbix|auto):(\d+)$/D', $mapa['id'], $m) === 1
                ? [$m[1] === 'zabbix' ? 0 : 1, (int) $m[2]]
                : [2, 0];
        };
        usort($mapas, static function (array $x, array $y) use ($ordem): int {
            return $ordem($x) <=> $ordem($y);
        });

        return ['mapas' => $mapas];
    }

    /**
     * Zabbix 8.0: proxy passou a ter permissão, e as telas dele escondem o nome de quem não a tem. Aqui, o mesmo: o nome do proxy que
     * não está em $proxies (proxyid => …) vira frase fixa no nó, em "medido_por" e no mapa de só gerência. O estado fica, porque é
     * ele que explica o host cego. No 7.0 o usuário recebe todos os proxies, e nada muda.
     */
    public static function semNomeDeProxy(array $corpo, array $proxies): array {
        $oculto = static function ($id) use ($proxies): bool {
            return is_string($id) && preg_match('/^(?:auto:)?proxy:(\d+)$/D', $id, $m) === 1 && !isset($proxies[$m[1]]);
        };
        foreach (array_keys(self::lista($corpo['nos'] ?? null)) as $i) {
            $no = &$corpo['nos'][$i];
            if ($oculto($no['id'] ?? null)) {
                $no['nome'] = self::PROXY_OCULTO;
            }
            if (is_array($no['medido_por'] ?? null) && $oculto($no['medido_por']['id'] ?? null)) {
                $no['medido_por']['nome'] = self::PROXY_OCULTO;
            }
            unset($no);
        }
        foreach (array_keys(self::lista($corpo['mapas'] ?? null)) as $i) {
            if ($oculto($corpo['mapas'][$i]['id'] ?? null)) {
                $corpo['mapas'][$i]['nome'] = 'Só gerência: ' . self::PROXY_OCULTO;
            }
        }

        return $corpo;
    }

    /** Um nó só com os campos do esquema, nas portas e nas VLANs também. */
    private static function no(array $no): array {
        $no = self::so($no, 'no');

        // Só contagem (RD-26): nome de vizinho não monitorado nunca sai daqui.
        if (isset($no['nao_monitorados']) && !is_int($no['nao_monitorados'])) {
            unset($no['nao_monitorados']);
        }
        if (array_key_exists('medido_por', $no)) {
            if (is_array($no['medido_por'])) {
                $no['medido_por'] = self::so($no['medido_por'], 'medido_por');
            }
            else {
                unset($no['medido_por']);
            }
        }
        if (array_key_exists('portas', $no)) {
            $portas = [];
            foreach (self::lista($no['portas']) as $porta) {
                $porta = self::so($porta, 'porta');
                if (array_key_exists('vlans', $porta)) {
                    $vlans = [];
                    foreach (self::lista($porta['vlans']) as $vlan) {
                        $vlans[] = self::so($vlan, 'vlan');
                    }
                    $porta['vlans'] = $vlans;
                }
                $portas[] = $porta;
            }
            $no['portas'] = $portas;
        }
        return $no;
    }

    /** O item só com os campos que o esquema dá a esse tipo, na ordem em que vieram. */
    private static function so(array $item, string $tipo): array {
        return array_intersect_key($item, array_flip(self::CAMPOS[$tipo]));
    }

    /**
     * RD-17 sobre o que o usuário vê: conflito é a mesma porta física apontar para
     * hosts diferentes. Se a outra ligação da porta saiu no filtro, a marca e os
     * 20 pontos a menos (RD-15) diriam que há ali um host que ele não enxerga.
     * O filtro só tira a marca, nunca põe.
     */
    private static function semConflitoOculto(array $ligacoes): array {
        $ponta = static function (array $lig, string $no, string $porta): ?string {
            return is_string($lig[$porta] ?? null) && $lig[$porta] !== '' ? $lig[$no] . ' ' . $lig[$porta] : null;
        };

        $alvos = [];
        foreach ($ligacoes as $lig) {
            if (($lig['camada'] ?? null) === 'fisica' && self::ehHost($lig['a']) && self::ehHost($lig['b'])) {
                foreach ([['a', 'porta_a', 'b'], ['b', 'porta_b', 'a']] as [$no, $porta, $outro]) {
                    $chave = $ponta($lig, $no, $porta);
                    if ($chave !== null) {
                        $alvos[$chave][$lig[$outro]] = true;
                    }
                }
            }
        }

        foreach ($ligacoes as &$lig) {
            if (($lig['conflito'] ?? null) !== true
                    || count($alvos[$ponta($lig, 'a', 'porta_a') ?? ''] ?? []) > 1
                    || count($alvos[$ponta($lig, 'b', 'porta_b') ?? ''] ?? []) > 1) {
                continue;
            }
            $lig['conflito'] = false;
            // "manual" é sempre 100 e não perdeu ponto nenhum (RD-15).
            if (is_int($lig['confianca'] ?? null) && $lig['confianca'] < 100) {
                $lig['confianca'] = min(99, $lig['confianca'] + 20);
                $lig['veredito']  = $lig['confianca'] >= 80 ? 'confirmada'
                    : ($lig['confianca'] >= 50 ? 'provavel' : 'presumida');
            }
        }
        unset($lig);

        return $ligacoes;
    }

    /**
     * A resposta do contrato: nó que não é host só fica se sobrou ligação com ele
     * (D-03), e a cobertura é contada sobre o que sobrou (D-04).
     */
    private static function montar(array $topo, string $mapa, array $nos, array $ligacoes): array {
        $ancorado = [];   // ligacao() garante um host em uma das pontas
        foreach ($ligacoes as $lig) {
            $ancorado[$lig['a']] = $ancorado[$lig['b']] = true;
        }
        $nos = array_filter($nos, static function ($id) use ($ancorado): bool {
            return self::ehHost($id) || isset($ancorado[$id]);
        }, ARRAY_FILTER_USE_KEY);

        // Vizinhança = host com host ou com segmento. Host com proxy ou servidor é gerência.
        $hosts = $comVizinhanca = [];
        foreach ($nos as $id => $no) {
            if (self::ehHost($id)) {
                $hosts[$id] = true;
            }
        }
        foreach ($ligacoes as $lig) {
            if (self::dono($lig['a']) !== null && self::dono($lig['b']) !== null) {
                $comVizinhanca[$lig['a']] = $comVizinhanca[$lig['b']] = true;
            }
        }
        $comVizinhanca = count(array_intersect_key($comVizinhanca, $hosts));

        return [
            'versao'    => is_int($topo['versao'] ?? null) ? $topo['versao'] : 1,
            'gerado_em' => is_int($topo['gerado_em'] ?? null) ? $topo['gerado_em'] : 0,
            'mapa'      => $mapa,
            'cobertura' => [
                'hosts'          => count($hosts),
                'com_vizinhanca' => $comVizinhanca,
                // Host sem vizinhança visível conta aqui, para a soma fechar.
                'so_gerencia'    => count($hosts) - $comVizinhanca,
            ],
            'nos'       => array_values($nos),
            'ligacoes'  => $ligacoes,
        ];
    }

    /** Hostid que precisa ser visível para o nó aparecer: o próprio host, ou o dono do segmento. */
    private static function dono($id): ?string {
        return is_string($id) && preg_match('/^(?:host:(\d+)|segmento:(\d+):.+)$/Ds', $id, $m)
            ? ($m[1] !== '' ? $m[1] : $m[2])
            : null;
    }

    private static function ehHost($id): bool {
        return is_string($id) && preg_match('/^host:\d+$/D', $id) === 1;
    }

    /** Proxy e servidor passam aqui e dependem depois de um host visível ligado a eles. */
    private static function passa($id, array $visiveis): bool {
        $dono = self::dono($id);
        if ($dono !== null) {
            return isset($visiveis[$dono]);
        }
        return is_string($id) && preg_match('/^(?:proxy:\d+|servidor)$/D', $id) === 1;
    }

    private static function hostsDoMapa(array $mapa): array {
        $hosts = [];
        foreach (is_array($mapa['hosts'] ?? null) ? $mapa['hosts'] : [] as $h) {
            if (is_string($h) || is_int($h)) {
                $hosts[] = (string) $h;
            }
        }
        return $hosts;
    }

    /** O dado vem de fora: só itens que são objeto entram na conta. */
    private static function lista($valor): array {
        return is_array($valor) ? array_filter($valor, 'is_array') : [];
    }
}
