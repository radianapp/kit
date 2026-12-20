#!/usr/bin/env bash
# Siapkan lingkungan pengembangan lokal: state.db terpisah (.dev/state.db), workspace @official dari
# catalog/official, lalu jalankan radian-kit.
# Pemakaian: scripts/dev-local.sh [argumen radian-kit]   (default: catalog search)
set -euo pipefail

ROOT="${RADIAN_KIT_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT"
export RADIAN_KIT_DB="${RADIAN_KIT_DB:-$ROOT/.dev/state.db}"
mkdir -p "$(dirname "$RADIAN_KIT_DB")"

command -v uv >/dev/null 2>&1 || { echo "uv tidak ditemukan. Pasang dari https://docs.astral.sh/uv/" >&2; exit 1; }
uv sync --quiet

# Daftarkan @official hanya bila belum ada; sinkronkan selalu agar katalog mengikuti berkas terbaru.
if ! uv run radian-kit workspace list 2>/dev/null | grep -q '@official'; then
  uv run radian-kit workspace add "$ROOT/catalog/official" -n official --trust official
else
  uv run radian-kit workspace sync official
fi

echo "state.db lokal: $RADIAN_KIT_DB"
if [ "$#" -eq 0 ]; then
  exec uv run radian-kit catalog search
fi
exec uv run radian-kit "$@"
