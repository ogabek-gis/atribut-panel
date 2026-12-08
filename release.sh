#!/usr/bin/env bash
# Foydalanish: ./release.sh 1.3.0
# metadata.txt dagi versiyani yangilaydi, git tag qo'yadi va atribut_panel-<versiya>.zip yasaydi.
set -euo pipefail
V="${1:?versiya kerak, masalan: ./release.sh 1.3.0}"
cd "$(dirname "$0")"
sed -i "s/^version=.*/version=${V}/" metadata.txt
grep -q "^## \[${V}\]" CHANGELOG.md || { echo "CHANGELOG.md da [${V}] bo'limi yo'q"; exit 1; }
git add -A && git commit -qm "v${V}" || true
git tag -a "v${V}" -m "v${V}"
cd .. && rm -f "atribut_panel-${V}.zip"
git -C atribut_panel archive --format=zip --prefix=atribut_panel/ -o "../atribut_panel-${V}.zip" "v${V}"
echo "Tayyor: atribut_panel-${V}.zip"
