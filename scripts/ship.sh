#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Publica uma versão com um comando: testes → versão → NOTAS.md → commit → push → tag → release.
# Uso: scripts/ship.sh "<mensagem convencional>" [minor]
#
# Não espera o CI. A release aciona o release.yml (ZIPs do módulo) e a tag aciona o imagem.yml (GHCR).
# Escrito para o bash 3.2 do macOS. PHP e ci:xss ficam para o CI.
set -euo pipefail

cd "$(dirname "$0")/.."

msg="${1:-}"
tipo="${2:-patch}"
[ -n "$msg" ] || { echo 'uso: scripts/ship.sh "<mensagem convencional>" [minor]' >&2; exit 2; }
[ "$tipo" = patch ] || [ "$tipo" = minor ] || { echo "o segundo argumento só pode ser: minor" >&2; exit 2; }
[ "$(git rev-parse --abbrev-ref HEAD)" = main ] || { echo "ship.sh só roda na main" >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "falta o gh autenticado: rode gh auth login" >&2; exit 1; }

versao_de() { sed -n 's/.*"version": *"\([0-9][0-9.]*\)".*/\1/p' "$1" | head -1; }

echo "== testes"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -r agente/requirements-teste.txt
.venv/bin/python -m unittest discover -s agente/tests -t .
if [ -n "$(find assets/js -name '*.test.mjs' -print -quit)" ]; then
    node --test "assets/js/**/*.test.mjs"
fi
[ -d node_modules ] || npm ci
npm run build
npm run ci:package

echo "== versão"
atual="$(versao_de manifest.json)"
IFS=. read -r maior menor patch <<EOF
$atual
EOF
if [ "$maior" -lt 6 ]; then
    nova="6.0.0" # o fork herdou as tags v5.x; a primeira versão própria é a 6.0.0
elif [ "$tipo" = minor ]; then
    nova="$maior.$((menor + 1)).0"
else
    nova="$maior.$menor.$((patch + 1))"
fi
sed -i.bak "s/\"version\": *\"$atual\"/\"version\": \"$nova\"/" manifest.json
rm manifest.json.bak
npm version "$nova" --no-git-tag-version --allow-same-version >/dev/null
for arquivo in manifest.json package.json package-lock.json; do
    [ "$(versao_de "$arquivo")" = "$nova" ] || { echo "$arquivo não ficou em $nova; nada foi publicado" >&2; exit 1; }
done

echo "== notas"
[ -f NOTAS.md ] || printf '# Notas de versão\n' >NOTAS.md
{
    head -1 NOTAS.md
    printf '\n## v%s (%s)\n\n- %s\n' "$nova" "$(date +%F)" "$msg"
    tail -n +2 NOTAS.md
} >NOTAS.md.novo
mv NOTAS.md.novo NOTAS.md

echo "== publicação de v$nova"
git add -A
git commit -q -m "$msg" -m "Versão $nova"
git tag "v$nova"
git push -q origin main "v$nova"
gh release create "v$nova" --verify-tag --latest --title "v$nova" --notes "$msg"

sleep 5
if [ -z "$(gh run list --limit 1 2>/dev/null)" ]; then
    echo "AVISO: nenhum workflow rodou neste repositório. Ligue o GitHub Actions na aba Actions;" >&2
    echo "       sem ele, a imagem do GHCR e os ZIPs da release não saem." >&2
fi
echo "publicado: v$nova"
