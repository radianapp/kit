#!/usr/bin/env bash
# Naikkan versi radian-kit di pyproject.toml dan src/radian_kit/__init__.py.
# Pemakaian: scripts/bump-version.sh 0.2.0
# Opsional: RADIAN_KIT_ROOT=<folder repo> (default: folder di atas scripts/).
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Pemakaian: $0 <versi-semver>  (mis. 0.2.0 atau 1.0.0-rc.1)" >&2
  exit 2
fi
VERSION="$1"
if ! printf '%s' "$VERSION" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$'; then
  echo "Versi tidak valid: '$VERSION' (harus SemVer, mis. 0.2.0)." >&2
  exit 2
fi

ROOT="${RADIAN_KIT_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
PYPROJECT="$ROOT/pyproject.toml"
INIT="$ROOT/src/radian_kit/__init__.py"
for f in "$PYPROJECT" "$INIT"; do
  [ -f "$f" ] || { echo "Berkas tidak ditemukan: $f" >&2; exit 1; }
done

# Pastikan tepat satu baris versi di tiap berkas sebelum mengubah apa pun.
[ "$(grep -Ec '^version = "' "$PYPROJECT")" = "1" ] || { echo "pyproject.toml: baris version tidak tunggal." >&2; exit 1; }
[ "$(grep -Ec '^__version__ = "' "$INIT")" = "1" ] || { echo "__init__.py: baris __version__ tidak tunggal." >&2; exit 1; }

OLD="$(grep -E '^version = "' "$PYPROJECT" | sed -E 's/^version = "([^"]+)".*/\1/')"

# Tulis lewat berkas sementara (sed -i berbeda di macOS dan GNU); pertahankan akhir baris asli.
tmp="$(mktemp)"
sed -E "s/^version = \"[^\"]+\"/version = \"$VERSION\"/" "$PYPROJECT" > "$tmp" && cat "$tmp" > "$PYPROJECT"
sed -E "s/^__version__ = \"[^\"]+\"/__version__ = \"$VERSION\"/" "$INIT" > "$tmp" && cat "$tmp" > "$INIT"
rm -f "$tmp"

echo "Versi dinaikkan: $OLD -> $VERSION"
echo "Langkah berikutnya:"
echo "  1. Pindahkan butir 'Belum Dirilis' di CHANGELOG.md ke judul versi $VERSION."
echo "  2. git commit -am \"chore: rilis $VERSION\" && git tag v$VERSION && git push --tags"
