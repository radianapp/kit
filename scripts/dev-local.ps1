# Siapkan lingkungan pengembangan lokal: state.db terpisah (.dev/state.db), workspace @official dari
# catalog/official, lalu jalankan radian-kit.
# Pemakaian: pwsh scripts/dev-local.ps1 [argumen radian-kit]   (default: catalog search)
$ErrorActionPreference = 'Stop'

$root = if ($env:RADIAN_KIT_ROOT) { $env:RADIAN_KIT_ROOT } else { Split-Path -Parent $PSScriptRoot }
Set-Location -LiteralPath $root
if (-not $env:RADIAN_KIT_DB) { $env:RADIAN_KIT_DB = Join-Path $root '.dev/state.db' }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $env:RADIAN_KIT_DB) | Out-Null

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    [Console]::Error.WriteLine('uv tidak ditemukan. Pasang dari https://docs.astral.sh/uv/')
    exit 1
}
uv sync --quiet
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Daftarkan @official hanya bila belum ada; sinkronkan selalu agar katalog mengikuti berkas terbaru.
$listing = (uv run radian-kit workspace list 2>$null | Out-String)
if ($listing -notmatch '@official') {
    uv run radian-kit workspace add (Join-Path $root 'catalog/official') -n official --trust official
} else {
    uv run radian-kit workspace sync official
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "state.db lokal: $env:RADIAN_KIT_DB"
if ($args.Count -eq 0) { uv run radian-kit catalog search } else { uv run radian-kit @args }
exit $LASTEXITCODE
