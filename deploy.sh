#!/usr/bin/env bash
#
# deploy.sh: instala a Topologia Viva no servidor web do Zabbix, por SSH.
#
# Uso:
#   ./deploy.sh <servidor>            # monta o ZIP e instala
#   ./deploy.sh package <pasta>       # só monta o ZIP, sem SSH (é o que o
#                                     # workflow de release usa)
#
# O servidor precisa de:
#   - Zabbix 7.0 ou 8.0, com PHP 8.0 ou mais novo
#   - unzip e sudo (para o usuário do SSH)
#   - acesso SSH por chave pública
#
# Fuehrt aus:
#   1. Build des Zips im lokalen /tmp
#   2. SCP zum Ziel-Server nach /tmp
#   3. Autodetect: PHP-FPM-Service + Zabbix-UI-Pfad
#   4. Entpacken nach <ui>/modules/
#   5. chown root:root
#   6. Reload php-fpm
#
# Nach dem Deploy in der Zabbix-UI:
#   Administration → General → Modules → Scan directory
#
# Só é preciso na primeira instalação. Action nova em módulo já registrado não
# pede isso: o CModuleManager::loadManifest() lê o manifest.json do disco a cada
# pedido, e a tabela 'module' só guarda pasta, estado e configuração.

set -euo pipefail

# ── Config ─────────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
readonly SCRIPT_DIR

# ── Release-ZIP bauen — EINE Quelle fuer Deploy UND GitHub-Release ──────────
# Baut das ZIP in das uebergebene Verzeichnis. Zwei Aufrufer teilen sich
# diese eine Funktion: der normale Deploy (out = $LOCAL_TMP, Versand per scp)
# und der 'package'-Modus, den der GitHub-Release-Workflow fuer die Release-
# Assets aufruft. EINE Exclude-Liste, EIN zip-Aufruf — sonst laufen das
# ausgelieferte und das zum Download angebotene Paket auseinander. Genau das
# war die Luecke hinter Issue #28: deploy.sh baute die Pakete laengst, nur lud
# sie beim Release niemand hoch, und ein zweiter, von Hand gepflegter Bau-Block
# haette dieselbe Falle nur verschoben.
#
# $1 = Zielverzeichnis
build_release_zip() {
    local out="$1"
    # Ausgabe-Verzeichnis ABSOLUT machen. Die zip-Aufrufe unten laufen in
    # Subshells, die vorher nach $STAGE cd'en — ein
    # RELATIVER $out (z.B. 'dist-release', wie es der Release-Workflow uebergibt)
    # zeigte dort ins Leere: »zip: Could not create output file«, Abbruch unter
    # set -e, und die Release-Automation baute LAUTLOS keine Assets. Der normale
    # Deploy fiel nicht auf, weil $LOCAL_TMP schon absolut ist; erst der
    # package-Modus mit relativem Ziel brachte den Bug. Das Verzeichnis existiert
    # hier bereits (deploy legt $LOCAL_TMP an, package macht mkdir -p).
    out="$(cd "$out" && pwd)"
    # Liegt das Ausgabe-Verzeichnis INNERHALB des Repos (der Release-Workflow
    # legt 'dist-release' im Checkout an), muss es aus dem Modul-rsync heraus:
    # sonst kopiert »rsync "$SCRIPT_DIR/"« das eben angelegte Verzeichnis als
    # leeres topologia_viva/<dir>/ ins Paket, und das Asset weicht vom Deploy
    # ab. Beim normalen Deploy ist $LOCAL_TMP ausserhalb des Repos, deshalb fiel
    # es nie auf. Ein Sentinel-Pfad, der nie existiert, haelt den Ausschluss
    # harmlos, wenn das Ziel ausserhalb liegt (kein Bash-Array wegen 3.2).
    local out_excl="/.__nt_pkg_out_sentinel__"
    case "$out" in
        "$SCRIPT_DIR"/*) out_excl="/${out#"$SCRIPT_DIR"/}" ;;
    esac
    local z_main="$out/topologia_viva.zip"

    # ── JS-Bundles bauen (esbuild) ─────────────────────────────────────────
    # Os pacotes nt-viva.js e nt-mesa.js saem dos fontes na hora, para o ZIP
    # nunca levar um pacote velho. Precisa de node e do esbuild (npm install).
    # Sem eles, para aqui com uma mensagem clara. O '*.map' da lista abaixo
    # segura um source map de depuração que alguém tenha deixado para trás.
    echo "→ Baue JS-Bundles (esbuild)"
    if [[ ! -x "$SCRIPT_DIR/node_modules/.bin/esbuild" ]]; then
        echo "❌ esbuild fehlt — einmalig 'npm install' im Projekt ausführen." >&2
        exit 1
    fi
    ( cd "$SCRIPT_DIR" && npm run build ) || { echo "❌ Bundle-Build fehlgeschlagen." >&2; exit 1; }

    # ── Zip bauen ──────────────────────────────────────────────────────────
    echo "→ Baue Zip"
    local STAGE
    STAGE=$(mktemp -d)
    # A pasta de destino fica sob a raiz web: tudo o que entra no ZIP pode ser
    # lido por qualquer um. Por isso ficam de fora os scripts, os templates e os
    # documentos, que se leem no repositório. LICENSE e THIRD-PARTY-LICENSES.md
    # vão junto: a licença do módulo e as das bibliotecas pedem isso. O
    # tools/check-package.mjs e o tools/testes/pacote.test.mjs leem esta lista.
    #
    # '.*' tira todo arquivo ou pasta oculta, em qualquer nível: é sempre
    # configuração local de alguma ferramenta, e o módulo não usa nenhum. A
    # '.impeccable/', criada por um plugin, ia para o pacote com caminhos da
    # máquina de quem implantava, porque a lista só conhecia as pastas ocultas
    # pelo nome. O tools/check-package.mjs confere.
    rsync -a \
        --exclude '.*' \
        --exclude 'tools' --exclude 'templates' --exclude 'tests' --exclude 'scripts' --exclude 'agente' \
        --exclude 'node_modules' --exclude 'build' --exclude 'package.json' --exclude 'package-lock.json' \
        --exclude '*.zip' --exclude '*.map' --exclude '*.sh' --exclude 'nt_smtp_password' \
        --exclude 'docs' --exclude 'README.*.md' --exclude 'CHANGELOG.md' --exclude 'CONTRIBUTING.md' --exclude 'SECURITY.md' \
        --exclude 'CLAUDE.md' --exclude 'AGENTS.md' --exclude '_reversa_*' \
        --exclude 'COMECE-AQUI.md' --exclude 'BANCADA.md' --exclude 'NOTAS.md' \
        --exclude 'docker-compose.yml' --exclude 'eslint.config.mjs' \
        --exclude "$out_excl" \
        "$SCRIPT_DIR/" "$STAGE/topologia_viva/" || { rm -rf "$STAGE"; exit 1; }
    rm -f "$z_main"
    # STAGE bei Fehler selbst wegraeumen: im package-Modus laeuft diese
    # Funktion VOR dem EXIT-Trap, und der raeumt ohnehin nur $LOCAL_TMP, nicht
    # dieses separate mktemp -d. Ohne das || bliebe bei jedem fehlgeschlagenen
    # (Re-)Lauf ein Stage-Verzeichnis liegen.
    (cd "$STAGE" && zip -rq "$z_main" topologia_viva) || { rm -rf "$STAGE"; exit 1; }
    rm -rf "$STAGE"
    echo "  → $z_main ($(du -h "$z_main" | cut -f1))"
}

# ── 'package'-Modus: nur das Release-ZIP bauen, kein SSH ────────────────────
# Baut das ZIP in ein Zielverzeichnis und beendet sich. Fuer den
# GitHub-Release-Workflow (.github/workflows/release.yml), der das Asset an
# einen veroeffentlichten Release haengt, und fuer den lokalen Gebrauch vor
# 'gh release create ... <dir>/*.zip'. Bewusst VOR der SSH-Maschinerie unten,
# damit hier weder ein Server-Argument noch eine Verbindung noetig ist.
# (Ein Zielserver mit dem Namen "package" liesse sich so nicht ansprechen —
# den gibt es nicht, und die Alternative waere ein '-'-Flag, das der
# Argument-Guard unten ohnehin ablehnt.)
if [[ "${1:-}" == "package" ]]; then
    PKG_DIR="${2:-}"
    if [[ -z "$PKG_DIR" ]]; then
        echo "Uso: $0 package <pasta>" >&2
        exit 1
    fi
    mkdir -p "$PKG_DIR"
    build_release_zip "$PKG_DIR"
    echo "✓ Release-ZIP in $PKG_DIR"
    exit 0
fi

# Arbeitsverzeichnisse: mktemp -d (0700) statt fester /tmp-Pfade.
#
# Feste Namen in einem world-writable /tmp sind angreifbar: ein beliebiger
# unprivilegierter User auf dem ZIELSERVER kann /tmp/topologia_viva.zip
# vorab als Symlink anlegen. scp oeffnet mit O_CREAT|O_TRUNC und folgt dem
# Symlink — der Angreifer kontrolliert die Datei, die Sekunden spaeter von
# "sudo unzip" als ROOT entpackt wird. Ein 0700-Verzeichnis mit zufaelligem
# Namen schliesst das Zeitfenster komplett. Beide Verzeichnisse raeumt der
# EXIT-Trap ab (vorher blieben die Remote-Zips dauerhaft liegen).
LOCAL_TMP="$(mktemp -d "${TMPDIR:-/tmp}/nt-deploy.XXXXXXXX")"
readonly LOCAL_TMP
readonly TMP_MAIN="$LOCAL_TMP/topologia_viva.zip"
# Remote-Pfade stehen erst fest, wenn die SSH-Verbindung steht (s.u.).
REMOTE_DIR=""

# ── Arg-Parsing ────────────────────────────────────────────────────────────
if [[ $# -ne 1 ]]; then
    cat >&2 <<EOF
Uso: $0 <servidor>          monta o ZIP e instala por SSH
     $0 package <pasta>     só monta o ZIP em <pasta>, sem SSH
EOF
    exit 1
fi
readonly SERVER="$1"

# Argument-Injection-Guard: ein SERVER-Argument das mit "-" beginnt wuerde
# ssh/scp als Option interpretieren (-oProxyCommand=... → lokale Command-
# Execution). Zusaetzlich nutzen alle ssh/scp-Aufrufe unten "--".
if [[ "$SERVER" == -* ]]; then
    echo "❌ Ungueltiger Server-Name: $SERVER" >&2
    exit 1
fi

# ── SSH-Connection-Multiplexing ────────────────────────────────────────────
# Alle ssh/scp-Aufrufe teilen sich EINE Verbindung (ControlMaster). Auf
# flakigen Links (Paketverlust, kurze stabile Fenster) ueberlebt so der
# ganze Deploy ueber eine schon offene Verbindung, statt bei jedem der ~10
# Round-Trips (Reachability, Autodetect, scp, Install, Reload) neu zu
# verbinden — wo jeder einzelne Verbindungsaufbau mittendrin scheitern kann.
# ServerAlive haelt die Verbindung wach und erkennt echte Abbrueche schnell.
# ControlMaster degradiert sauber: faellt der Master aus, verbindet ssh
# normal. Socket-Name aus dem (bereits validierten) Servernamen abgeleitet.
# Der Control-Socket liegt im eigenen 0700-Tempdir statt unter einem aus dem
# Servernamen ableitbaren /tmp-Pfad.
readonly SSH_CTL="$LOCAL_TMP/ssh.ctl"
readonly SSH_OPTS=(-o ControlMaster=auto -o "ControlPath=$SSH_CTL"
                   -o ControlPersist=60 -o ServerAliveInterval=5 -o ServerAliveCountMax=3)
# Reihenfolge im Cleanup: erst das Remote-Tempdir loeschen (braucht die
# Verbindung), dann den Master beenden, dann lokal aufraeumen (enthaelt den
# Socket).
cleanup() {
    if [[ -n "$REMOTE_DIR" ]]; then
        ssh "${SSH_OPTS[@]}" -- "$SERVER" "rm -rf -- '$REMOTE_DIR'" 2>/dev/null || true
    fi
    ssh "${SSH_OPTS[@]}" -O exit -- "$SERVER" 2>/dev/null || true
    rm -rf -- "$LOCAL_TMP"
}
trap cleanup EXIT

# ── SSH-Reachability testen (etabliert zugleich die Master-Verbindung) ──────
echo "→ Test SSH-Zugang: $SERVER"
if ! ssh "${SSH_OPTS[@]}" -o ConnectTimeout=8 -o BatchMode=yes -- "$SERVER" "true" 2>/dev/null; then
    echo "❌ SSH zu $SERVER fehlgeschlagen. Public-Key im ~/.ssh/authorized_keys?" >&2
    exit 1
fi

# ── Remote-Arbeitsverzeichnis (0700, zufaelliger Name) ─────────────────────
REMOTE_DIR="$(ssh "${SSH_OPTS[@]}" -- "$SERVER" 'umask 077; mktemp -d /tmp/nt-deploy.XXXXXXXX')"
if [[ -z "$REMOTE_DIR" || "$REMOTE_DIR" != /tmp/nt-deploy.* ]]; then
    echo "❌ Konnte auf $SERVER kein Temp-Verzeichnis anlegen." >&2
    exit 1
fi
readonly REMOTE_MAIN="$REMOTE_DIR/topologia_viva.zip"

# ── Remote-Umgebung autodetecten ───────────────────────────────────────────
echo "→ Autodetect PHP-FPM-Service + Zabbix-UI-Pfad auf $SERVER"
REMOTE_ENV=$(ssh "${SSH_OPTS[@]}" -- "$SERVER" bash <<'REMOTE_EOF'
set -e
# PHP-FPM-Service: die genaue Version finden (php8.2-fpm, php8.3-fpm, ...)
# PHP-FPM-Service finden.
#
# Frueher stand hier ein awk-Muster mit '\s' — das ist eine GNU-awk-Erweiterung.
# Debian nutzt per Default mawk, wo '\s' NICHT als Whitespace gilt: die Erkennung
# schlug dort still fehl, obwohl php8.2-fpm.service lief. Deshalb jetzt:
#   --plain --no-legend  entfernt Markierungsspalte (●) und Kopf-/Fusszeilen
#   $1 ~ /.../           Feldvergleich statt Zeilenanker (kein Whitespace noetig)
#   $2 == "loaded"       ueberspringt not-found-Reste (z.B. ein altes
#                        php8.3-fpm.service nach einem PHP-Upgrade)
# Das Muster deckt "php8.2-fpm" und "php-fpm" (RedHat) gleichermassen ab.
# Ueberschreibbar per NT_FPM_SERVICE, falls das Frontend anders neu geladen wird
# (mod_php -> apache2, Container-Setups, ...).
fpm="${NT_FPM_SERVICE:-}"
if [[ -z "$fpm" ]]; then
    fpm=$(systemctl list-units --type=service --all --plain --no-legend 2>/dev/null \
          | awk '$1 ~ /^php[0-9.]*-fpm\.service$/ && $2 == "loaded" {
                     sub(/\.service$/, "", $1); print $1; exit }')
fi
# Kein FPM? Dann laeuft PHP vermutlich als Webserver-Modul (mod_php) — in dem
# Fall den Webserver neu laden statt hart abzubrechen.
if [[ -z "$fpm" ]]; then
    for svc in apache2 httpd nginx; do
        if systemctl is-active --quiet "$svc" 2>/dev/null; then fpm="$svc"; break; fi
    done
fi

# Zabbix-UI-Pfad: der Ordner in dem /modules/ liegt
for candidate in /usr/share/zabbix/ui /var/www/html/zabbix/ui /var/www/zabbix/ui /usr/share/zabbix; do
    if [[ -d "$candidate/modules" ]] || [[ -d "$candidate/local/frontends/php/include/classes" ]]; then
        ui="$candidate"
        break
    fi
done

echo "FPM=${fpm:-NONE}"
echo "UI=${ui:-NONE}"
REMOTE_EOF
)

# "|| true": unter set -euo pipefail wuerde ein fehlender Treffer (partieller
# SSH-Output) das Skript stumm killen — die freundlichen ❌-Checks darunter
# waeren sonst unerreichbar.
FPM_SERVICE=$(echo "$REMOTE_ENV" | grep '^FPM=' | cut -d= -f2 || true)
UI_PATH=$(echo "$REMOTE_ENV" | grep '^UI=' | cut -d= -f2 || true)

if [[ "$FPM_SERVICE" == "NONE" || -z "$FPM_SERVICE" ]]; then
    cat >&2 <<EOF
❌ Kein php-fpm- oder Webserver-Dienst auf $SERVER gefunden.

   Nachsehen, was dort laeuft:
     ssh $SERVER "systemctl list-units --type=service --all | grep -iE 'php|apache|httpd|nginx'"

   Dann den passenden Dienst vorgeben, z.B.:
     NT_FPM_SERVICE=php8.2-fpm ./deploy.sh $SERVER
EOF
    exit 1
fi
if [[ "$UI_PATH" == "NONE" || -z "$UI_PATH" ]]; then
    echo "❌ Zabbix-UI-Pfad auf $SERVER nicht gefunden. Manuell setzen:" >&2
    echo "   export ZBX_UI_PATH=/pfad/zu/zabbix/ui" >&2
    exit 1
fi

readonly REMOTE_MODULES="$UI_PATH/modules"
echo "  php-fpm:    $FPM_SERVICE"
echo "  UI-Pfad:    $UI_PATH"
echo "  Modules:    $REMOTE_MODULES"

# ── JS-Bundles + Zip lokal bauen ───────────────────────────────────────────
# Dieselbe Funktion, die auch der 'package'-Modus (und darueber der GitHub-
# Release-Workflow) nutzt — Ausgabe hier nach $LOCAL_TMP.
build_release_zip "$LOCAL_TMP"

# ── SCP zum Server ─────────────────────────────────────────────────────────
echo "→ SCP zum Server"
scp -q "${SSH_OPTS[@]}" -- "$TMP_MAIN" "$SERVER:$REMOTE_MAIN"

# ── Installieren auf dem Server ────────────────────────────────────────────
echo "→ Installiere auf $SERVER"
# SC2087 bewusst aus: der Heredoc ist ABSICHTLICH unquoted. Die Variablen unten
# (REMOTE_MODULES, FPM_SERVICE, R_MAIN) werden LOKAL expandiert und als
# Literale zum Server geschickt. Quoten wuerde sie remote undefined lassen —
# genau das war frueher der Bug (unzip "" statt unzip "$REMOTE_MAIN").
# shellcheck disable=SC2087
ssh "${SSH_OPTS[@]}" -- "$SERVER" bash -s <<REMOTE_INSTALL
set -e
# Variablen hier lokal expandiert (unquoted Heredoc) — die inneren Bloecke
# nutzen sie remote als Shell-Variablen. Vorher waren die inneren Heredocs
# gequotet und \$REMOTE_MAIN blieb literal → remote undefined → unzip "".
R_MAIN="$REMOTE_MAIN"
cd "$REMOTE_MODULES"

# SELinux-Kontext wiederherstellen (RHEL/Rocky/Alma, Fedora).
#
# Wir entpacken nach /tmp und schieben das Ergebnis per "mv" an seinen Platz —
# mv ERHAELT den Kontext. Dateien aus /tmp tragen user_tmp_t, php-fpm laeuft
# als httpd_t und darf das nicht lesen. Das Modul liegt dann mit korrekten
# Rechten und Owner da und erscheint trotzdem nicht in der UI.
# Escaping: der aeussere Heredoc ist unquoted, deshalb \$ fuer alles, was erst
# auf dem Zielserver expandieren soll.
nt_restorecon() {
    command -v restorecon >/dev/null 2>&1 || return 0
    if command -v selinuxenabled >/dev/null 2>&1 && ! selinuxenabled 2>/dev/null; then
        return 0
    fi
    if sudo restorecon -R "\$@" 2>/dev/null; then
        echo "  SELinux-Kontext gesetzt: \$*"
    else
        echo "  ! restorecon fehlgeschlagen — bei aktivem SELinux von Hand nachziehen:"
        echo "      sudo restorecon -R \$*"
    fi
}

# Staging-Pattern: erst nach TEMP entpacken, dann atomar tauschen. Vorher
# lief "rm -rf" VOR unzip — schlug unzip fehl (kaputtes/fehlendes Zip),
# war das laufende Modul geloescht, kein Rollback.
$(cat <<'MAIN'
STAGE=$(mktemp -d /tmp/nt_stage.XXXXXX)
sudo unzip -q "$R_MAIN" -d "$STAGE"
# Tausch MIT Rollback: das alte Modul erst beiseitelegen (mv, kein rm), dann das
# neue einsetzen. Scheitert das Einsetzen, kommt das alte zurueck — nie steht der
# Web-Root ohne Modul da (Security-Review). mv im selben Verzeichnis ist ein
# Rename, praktisch unteilbar. Kein "x && y" als Statement: set -e wuerde bei
# falscher Bedingung das Skript beenden.
BACKUP="topologia_viva.bak.$$"
if [ -e topologia_viva ]; then
    sudo rm -rf "$BACKUP"
    sudo mv topologia_viva "$BACKUP"
fi
if sudo mv "$STAGE/topologia_viva" topologia_viva; then
    if [ -e "$BACKUP" ]; then sudo rm -rf "$BACKUP"; fi
else
    echo "  ! topologia_viva: Einspielen fehlgeschlagen — Rollback auf die vorige Version" >&2
    if [ -e "$BACKUP" ]; then sudo rm -rf topologia_viva; sudo mv "$BACKUP" topologia_viva; fi
    sudo rm -rf "$STAGE"
    exit 1
fi
sudo rm -rf "$STAGE"
sudo chown -R root:root topologia_viva
nt_restorecon topologia_viva
MAIN
)
sudo systemctl reload "$FPM_SERVICE"
echo "  deployed: \$(date)"
REMOTE_INSTALL

# ── Fertig ─────────────────────────────────────────────────────────────────
cat <<EOF

✓ Topologia Viva instalada em $SERVER

Na primeira vez, na tela do Zabbix, como Super Admin:
  1. Administração → Geral → Módulos → Verificar diretório
  2. Em Usuários → Papéis de usuário, desmarque o módulo em todos os papéis,
     menos no do Super Admin: todo papel nasce com módulo novo liberado
  3. Só então ative o módulo, e siga o docs/INSTALACAO.md, do passo 7 em diante
EOF
