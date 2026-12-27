<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
declare(strict_types = 1);

namespace Modules\TopologiaViva\Topology;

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
 *   - "desde", "fabricante" e "sessoes" são só do host, e "desde" também da ligação
 *     em queda: no ponto compartilhado, no proxy ou no mapa, a hora em que o
 *     estado mudou contaria a queda de um host oculto;
 *   - sessão OSPF cujo vizinho tem o IP de um host oculto passa como a de um IP que
 *     não é de ninguém: para este usuário, é o que ela é (sessoes());
 *   - porta que não está em queda, sem VLAN e sem ligação à vista sai: o agente só a
 *     manda por ter ligação (RD-12), e sozinha ela diria que há um host oculto do
 *     outro lado;
 *   - vizinhança que só um segmento oculto explica é, para este usuário, uma
 *     vizinhança não identificada (RD-35): sem o rótulo, a falta dele contaria que há
 *     um host oculto entre os dois;
 *   - recorte (mapa ou vizinhança) é feito aqui, DEPOIS do filtro, sobre a rede
 *     inteira: o caminho nunca passa por nó oculto;
 *   - cobertura é refeita sobre o que sobrou (D-04);
 *   - só há mapa com motivo (RD-30), e cada origem tem a regra dela: o do Zabbix
 *     só passa para quem o enxerga no Zabbix; o de tag do host fica só com os
 *     hosts visíveis de que o usuário enxerga a tag, e com o nome como um
 *     desses o escreve; o criado na página (manual) e o aceito na mesa (ia) só
 *     passam para quem enxerga todos os hosts com que foram guardados; o de
 *     origem que o filtro não conhece não passa;
 *   - nó de tipo desconhecido e campo fora do esquema não passam.
 *
 * O que o filtro não esconde: host que perde todos os vizinhos fica sem
 * ligação. A de gerência (RD-21) não é inventada aqui, porque o PHP não calcula
 * topologia. Também não esconde o que o agente concluiu com a rede inteira: a
 * VLAN posta em uma porta física, ou a confiança de uma ligação, pode ter pesado
 * um host oculto (limite aceito na RD-26).
 *
 * $visiveis é sempre um conjunto com o hostid na chave, como devolve
 * API::Host()->get() com preservekeys; $sysmaps é o mesmo com o sysmapid, de
 * API::Map()->get().
 */
final class FiltroPermissao {

    /** Do pior para o melhor: o estado de um mapa é o pior entre os hosts dele (D-04b). */
    private const PIOR = ['queda', 'cego', 'problema', 'desconhecido', 'vivo'];

    /**
     * RD-30: as quatro origens de mapa, cada uma com o formato do id dela
     * (_reversa_sdd/contratos/topologia.schema.json, "mapa"). Origem fora daqui,
     * ou id que não é o dela, não passa: na dúvida, fecha.
     */
    private const ORIGENS = [
        'zabbix' => '/^zabbix:(\d+)$/D',
        'tag'    => '/^tag:[0-9a-f]{12}$/D',
        'manual' => '/^manual:[0-9a-f]{12}$/D',
        'ia'     => '/^ia:[0-9a-f]{12}$/D',
    ];

    /** Zabbix 8.0: no lugar do nome do proxy que o usuário não enxerga. */
    public const PROXY_OCULTO = 'proxy sem acesso';

    /**
     * Os campos de _reversa_sdd/contratos/topologia.schema.json e da lista de
     * mapas. O que o agente mandar fora daqui não passa (RD-26); o teste compara
     * esta lista com o esquema. "tag" é a linha de /tags, que está em http-agente.md.
     */
    public const CAMPOS = [
        'no'         => ['id', 'tipo', 'nome', 'ip', 'papel', 'definido', 'fabricante', 'estado', 'severidade', 'desde',
                         'nao_monitorados', 'medido_por', 'sessoes', 'portas'],
        'medido_por' => ['id', 'nome', 'estado'],
        'porta'      => ['nome', 'descricao', 'estado', 'membros', 'vlans'],
        'vlan'       => ['id', 'interface', 'descricao', 'estado', 'aninhamento'],
        'sessao'     => ['ip', 'interface', 'estado'],
        'ligacao'    => ['id', 'a', 'b', 'porta_a', 'porta_b', 'camada', 'transporte', 'tecnologia', 'definido', 'vlans', 'estado',
                         'epicentro', 'desde', 'confianca', 'veredito', 'conflito', 'provas'],
        'prova'      => ['fonte', 'de', 'texto'],
        'mapa'       => ['id', 'nome', 'origem', 'hosts', 'estado', 'tags', 'fixos'],
        'tag'        => ['tag', 'valor', 'hosts'],
    ];

    /**
     * O que o agente manda só para este filtro decidir. Não está em CAMPOS e por
     * isso não passa. No mapa (mapas()): "tag_em", os hosts que têm a tag quando
     * ela não está no cadastro do host listado (RD-02), "ausentes", os hosts com
     * que o mapa foi guardado e que saíram da leitura, e "grafias", como cada host
     * escreve o nome do mapa de tag, quando eles divergem. Na sessão (sessoes()):
     * "donos", os equipamentos que têm o IP do vizinho. Na ligação (ligacao()):
     * "segmentos", os que o par tem em comum, e "vistos", os hosts que a guarda da
     * LAN-to-LAN viu nas portas. O teste confere com o esquema.
     */
    public const SO_DO_FILTRO = ['mapa' => ['tag_em', 'ausentes', 'grafias'], 'sessao' => ['donos'], 'ligacao' => ['segmentos', 'vistos']];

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
        'ia'         => 'proposta do investigador de IA; o motivo só aparece para o Super Admin',
        'gerencia'   => null,
    ];

    /**
     * Hostids citados na resposta (topologia, ligação avulsa ou lista de mapas):
     * os que quem chama pergunta à API do Zabbix para montar $visiveis.
     */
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
            foreach (self::lista($no['sessoes'] ?? null) as $sessao) {
                foreach (self::lista($sessao['donos'] ?? null) as $equipamento) {
                    $ids += array_fill_keys(self::ids($equipamento), true);
                }
            }
        }
        foreach (self::lista($corpo['ligacoes'] ?? [$corpo]) as $lig) {
            $anota($lig['a'] ?? null);
            $anota($lig['b'] ?? null);
            foreach (self::SO_DO_FILTRO['ligacao'] as $campo) {
                array_map($anota, is_array($lig[$campo] ?? null) ? $lig[$campo] : []);
            }
            foreach (self::lista($lig['provas'] ?? null) as $prova) {
                $anota($prova['de'] ?? null);
            }
        }
        foreach (self::lista($corpo['mapas'] ?? null) as $mapa) {
            // Os hosts do mapa e os que só servem para decidir (SO_DO_FILTRO): quem tem a tag e quem saiu da leitura.
            $listas = array_merge([$mapa['hosts'] ?? null, $mapa['ausentes'] ?? null],
                is_array($mapa['tag_em'] ?? null) ? array_values($mapa['tag_em']) : [],
                is_array($mapa['grafias'] ?? null) ? [array_keys($mapa['grafias'])] : []);
            foreach ($listas as $lista) {
                foreach (self::ids($lista) as $hostid) {
                    $ids[$hostid] = true;
                }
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
        $brutas  = self::lista($topo['ligacoes'] ?? null);
        $vistas  = array_map(static function (array $lig) use ($visiveis, $super): ?array { return self::ligacao($lig, $visiveis, $super); }, $brutas);
        $citadas = self::citadas(array_filter($vistas));

        $nos = [];
        foreach (self::lista($topo['nos'] ?? null) as $no) {
            $id = $no['id'] ?? null;
            if (self::passa($id, $visiveis)) {
                $nos[$id] = self::no($no, $visiveis, $citadas[$id] ?? []);
            }
        }

        $ligacoes = [];
        $ocultos  = [];   // segmento visível => hosts ocultos que ele anuncia por LLDP
        $parciais = [];   // ponto desenhado no mapa => true, se este usuário não enxerga todos os hosts dele
        foreach ($brutas as $i => $bruta) {
            $lig = $vistas[$i];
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
                unset($ligacoes[$i]['desde']);   // a hora que veio pode ser a da queda de um oculto
            }
        }

        return self::montar($topo, is_string($topo['mapa'] ?? null) ? $topo['mapa'] : 'todos',
            self::semPortaSolta($nos, $ligacoes), self::semConflitoOculto($ligacoes));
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
     * fonte que o esquema não tem sai vazio. A ligação sem tecnologia cujos
     * "segmentos" são todos ocultos sai como a de um par que não tem nenhum (RD-35).
     * A LAN-to-LAN com um dos "vistos" oculto sai como se ele não fosse host do
     * Zabbix: a guarda não a teria deixado passar.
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
        if (($lig['estado'] ?? null) !== 'queda' || !is_int($lig['desde'] ?? null)) {
            unset($lig['desde']);
        }
        $passa = static function ($id) use ($visiveis): bool { return self::passa($id, $visiveis); };
        if (!isset($lig['definido']) && is_array($lig['vistos'] ?? null) && array_filter($lig['vistos'], $passa) !== $lig['vistos']) {
            unset($lig['tecnologia']);
            $lig['segmentos'] ??= [];
        }
        if (!isset($lig['tecnologia']) && is_array($lig['segmentos'] ?? null) && !array_filter($lig['segmentos'], $passa)) {
            $lig['tecnologia'] = 'nao_identificada';
        }
        // Na ordem do esquema: a do agente diria se a tecnologia veio dele ou foi posta aqui.
        return array_merge(array_intersect_key(array_flip(self::CAMPOS['ligacao']), $lig), self::so($lig, 'ligacao'));
    }

    /**
     * Resposta de /mapas: host oculto sai da lista e mapa que fica vazio some.
     * Só passam as quatro origens da RD-30, cada uma com o id dela (ORIGENS).
     *
     * Mapa do Zabbix só passa se o usuário o enxerga no Zabbix ($sysmaps): o
     * nome é o do sysmap, e o agente não sabe com quem ele é compartilhado.
     *
     * Mapa de tag (a tag tv:mapa, posta no cadastro do host) que perdeu host
     * fica só com os visíveis. O nome é o valor da tag, e só o lê quem enxerga um
     * host que a tem. Quase sempre é o próprio host listado. Com duas visões do
     * mesmo equipamento (RD-02), a tag de uma põe no mapa a principal: o agente
     * diz em "tag_em" quais visões têm a tag, e o host só fica no mapa de quem
     * enxerga uma delas. O id é um resumo do nome, não dos hosts.
     *
     * Nomes que só diferem na caixa são um mapa só. Quando os hosts o escrevem de
     * jeitos diferentes, o agente manda em "grafias" a de cada host que tem a
     * tag, em ordem de hostid, e o nome que este usuário lê é o do primeiro deles
     * que ele enxerga: a grafia de um host oculto diria que ele existe, e como a
     * tag está escrita lá. Sem nenhuma à vista, o mapa não passa.
     *
     * Nos dois, o mapa que perdeu host tem o estado refeito com os que sobraram:
     * o do agente contava com o host oculto. O estado de cada host vem de $topo,
     * a rede inteira.
     *
     * Mapa criado na página (origem "manual") e mapa aceito na mesa (origem
     * "ia", feature 006) que perderam host saem da lista: o nome é texto livre,
     * escrito por quem via o conjunto inteiro, e pode citar o oculto; no aceito,
     * o id ainda é um resumo dos hostids. Com todos os hosts visíveis passam
     * como vieram. O conjunto é o que foi guardado: o host que saiu da leitura
     * do agente (apagado, desativado) vem em "ausentes", fora de "hosts", e conta
     * do mesmo jeito. Sem isso o mapa apareceria, quando o host oculto saísse, a
     * quem não o enxergava. Quem ainda enxerga o ausente no Zabbix segue com o
     * mapa; o ausente que o Zabbix não devolve a ninguém tira o mapa de todos,
     * menos do Super Admin ($super): ele enxerga tudo, e para ele esse host não
     * existe mais.
     *
     * No mapa criado por tag (feature 014), "hosts" já traz os que têm a tag, e a
     * regra é a mesma. "tags" e "fixos" são de quem edita o mapa: só o Super Admin
     * os recebe, porque a tag pode estar em um host que o usuário não enxerga.
     *
     * A ordem é a do agente: o filtro só tira. Um id por mapa: se o agente
     * repetir um, vale o primeiro.
     */
    public static function mapas(array $corpo, array $visiveis, array $topo, array $sysmaps, bool $super = false): array {
        $daRede = [];
        foreach (self::lista($topo['nos'] ?? null) as $no) {
            if (self::ehHost($no['id'] ?? null)) {
                $daRede[self::dono($no['id'])] = $no;
            }
        }

        $mapas = [];
        foreach (self::lista($corpo['mapas'] ?? null) as $mapa) {
            $id     = $mapa['id'] ?? null;
            $origem = $mapa['origem'] ?? null;
            if (!is_string($id) || !is_string($origem) || !isset(self::ORIGENS[$origem])
                    || preg_match(self::ORIGENS[$origem], $id, $m) !== 1
                    || ($origem === 'zabbix' && !isset($sysmaps[$m[1]]))) {
                continue;
            }

            $todos = self::ids($mapa['hosts'] ?? null);
            $tagEm = $origem === 'tag' && is_array($mapa['tag_em'] ?? null) ? $mapa['tag_em'] : [];
            $hosts = array_values(array_filter($todos, static function (string $h) use ($visiveis, $tagEm): bool {
                return isset($visiveis[$h]) && (!array_key_exists($h, $tagEm)
                    || array_intersect_key(array_flip(self::ids($tagEm[$h])), $visiveis) !== []);
            }));
            if (!$hosts) {
                continue;
            }
            if ($origem === 'tag' && array_key_exists('grafias', $mapa)) {
                $nome = self::grafia($mapa['grafias'], $visiveis);
                if ($nome === null) {
                    continue;
                }
                $mapa['nome'] = $nome;
            }
            $guardado = $origem === 'manual' || $origem === 'ia';
            if ($guardado && !$super && array_diff_key(array_flip(self::ids($mapa['ausentes'] ?? null)), $visiveis) !== []) {
                continue;
            }
            if (count($hosts) < count($todos)) {
                if ($guardado && !$super) {   // para o Super Admin, o host que o Zabbix não devolve não existe mais: sai só ele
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
            }
            $mapa['hosts'] = $hosts;
            if (isset($mapa['fixos'])) {   // a edição parte daqui: o apagado não pode ser gravado de volta
                $mapa['fixos'] = array_values(array_intersect(self::ids($mapa['fixos']), $hosts));
            }
            if (!$super) {
                unset($mapa['tags'], $mapa['fixos']);
            }
            $mapas[$id] ??= self::so($mapa, 'mapa');
        }

        return ['mapas' => array_values($mapas)];
    }

    /**
     * Resposta de /tags (feature 014), só com os campos do contrato. Não recorta
     * por host: quem chama só a entrega ao Super Admin, que enxerga todos.
     */
    public static function tags(array $corpo): array {
        return ['tags' => array_values(array_map(static function (array $linha): array {
            return self::so($linha, 'tag');
        }, self::lista($corpo['tags'] ?? null)))];
    }

    /**
     * Zabbix 8.0: proxy passou a ter permissão, e as telas dele escondem o nome de quem não a tem. Aqui, o mesmo: o nome do proxy que
     * não está em $proxies (proxyid => …) vira frase fixa no nó e em "medido_por". O estado fica, porque é ele que explica o host
     * cego. No 7.0 o usuário recebe todos os proxies, e nada muda. Nome de mapa não leva nome de proxy: o mapa de "só gerência"
     * acabou com a RD-30.
     */
    public static function semNomeDeProxy(array $corpo, array $proxies): array {
        $oculto = static function ($id) use ($proxies): bool {
            return is_string($id) && preg_match('/^proxy:(\d+)$/D', $id, $m) === 1 && !isset($proxies[$m[1]]);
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

        return $corpo;
    }

    /** Um nó só com os campos do esquema, nas portas, nas VLANs e nas sessões também. */
    private static function no(array $no, array $visiveis, array $citadas): array {
        $no      = self::so($no, 'no');
        $sessoes = self::sessoes($no['sessoes'] ?? null, $visiveis, $citadas);
        unset($no['sessoes']);

        if (!self::ehHost($no['id'])) {
            unset($no['desde'], $no['fabricante']);
        }
        elseif ($sessoes) {   // a lista vazia não vai: diria que havia uma, e que ela foi tirada
            $no['sessoes'] = $sessoes;
        }
        if (isset($no['desde']) && !is_int($no['desde'])) {
            unset($no['desde']);
        }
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

    /**
     * As sessões OSPF de um host que, para este usuário, não são ligação com um
     * host do mapa. O IP do vizinho ele já lê no Zabbix, no item do host. O que a
     * resposta não pode contar é que esse IP é de um host que ele não enxerga. Por
     * isso o agente manda todas as sessões, cada uma com os "donos" do IP, e a que
     * só tem dono oculto sai igual à que não tem dono nenhum. Se ela faltasse, a
     * falta diria que o host existe. Com um dono à vista, a que está de pé não passa:
     * sozinho, ele já é a ligação; com outro oculto, dizer que o IP tem dois donos
     * contaria do outro. A que não está de pé só é ligação se já esteve (RD-14): ela
     * passa, sem o dono, a não ser que uma ligação à vista já a cite ($citadas). A
     * conta só olha o que o usuário vê, e por isso é a mesma com ou sem um oculto.
     * Com dois ou mais à vista, é a sessão que o mapa não sabe de quem é. Dono é
     * equipamento: basta enxergar uma das visões dele (RD-02). Sem "donos" que se
     * leiam, na dúvida, fecha.
     */
    private static function sessoes($lista, array $visiveis, array $citadas): array {
        $saida = [];
        foreach (self::lista($lista) as $sessao) {
            $donos  = $sessao['donos'] ?? null;
            $avista = 0;
            foreach (is_array($donos) ? $donos : [null] as $equipamento) {
                $visoes = self::ids($equipamento);
                if (!$visoes) {
                    continue 2;
                }
                $avista += array_intersect_key(array_flip($visoes), $visiveis) !== [] ? 1 : 0;
            }
            $solta = in_array($sessao['estado'] ?? null, ['queda', 'desconhecido'], true)
                && is_string($sessao['ip'] ?? null) && !isset($citadas[$sessao['ip']]);
            if ($avista !== 1 || $solta) {
                $saida[] = self::so($sessao, 'sessao');
            }
        }
        return $saida;
    }

    /**
     * Nó => os IPs das sessões OSPF que são prova de uma destas ligações, já filtradas.
     * A prova não traz o IP em campo próprio: ele sai do texto do agente (provas.py, _roteamento).
     */
    private static function citadas(array $ligacoes): array {
        $citadas = [];
        foreach ($ligacoes as $lig) {
            foreach ($lig['provas'] as $prova) {
                if (($prova['fonte'] ?? null) === 'roteamento' && is_string($prova['de'] ?? null) && is_string($prova['texto'] ?? null)
                        && preg_match('/^sessão OSPF .*\bcom (\S+) (?:UP|de pé|fora do ar|sem leitura)$/Du', $prova['texto'], $m) === 1) {
                    $citadas[$prova['de']][$m[1]] = true;
                }
            }
        }
        return $citadas;
    }

    /** O item só com os campos que o esquema dá a esse tipo, na ordem em que vieram. */
    private static function so(array $item, string $tipo): array {
        return array_intersect_key($item, array_flip(self::CAMPOS[$tipo]));
    }

    /**
     * RD-12 sobre o que o usuário vê: a porta vem por ter ligação, VLAN ou queda. A que só
     * tinha a ligação com um host oculto sai com ela. Quem vê tudo não perde nenhuma.
     */
    private static function semPortaSolta(array $nos, array $ligacoes): array {
        $usadas = [];
        foreach ($ligacoes as $lig) {
            foreach (['a' => 'porta_a', 'b' => 'porta_b'] as $no => $porta) {
                if (is_string($lig[$porta] ?? null)) {
                    $usadas[$lig[$no]][$lig[$porta]] = true;
                }
            }
        }
        foreach ($nos as $id => $no) {
            if (isset($no['portas'])) {
                $nos[$id]['portas'] = array_values(array_filter($no['portas'], static function (array $porta) use ($usadas, $id): bool {
                    return ($porta['estado'] ?? null) === 'down' || !empty($porta['vlans']) || isset($usadas[$id][$porta['nome'] ?? '']);
                }));
            }
        }
        return $nos;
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

    /** RD-30: de "grafias" (hostid => nome, em ordem de hostid), a do primeiro host que o usuário enxerga; null se nenhuma serve. */
    private static function grafia($grafias, array $visiveis): ?string {
        foreach (is_array($grafias) ? $grafias : [] as $hostid => $nome) {
            if (isset($visiveis[$hostid]) && is_string($nome) && $nome !== '') {
                return $nome;
            }
        }
        return null;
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

    /** Os hostids de uma lista que veio do agente; o que não é lista vale como vazia. */
    private static function ids($lista): array {
        $hosts = [];
        foreach (is_array($lista) ? $lista : [] as $h) {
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
