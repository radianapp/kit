# Jalankan Visual Board radian-kit (server lokal 127.0.0.1) memakai state.db pengembangan.
# Bawaan: mode auto-reload (server dimulai ulang & halaman dimuat ulang otomatis saat kode .py berubah).
# Pemakaian: pwsh scripts/run-server.ps1 [-NoReload] [-NoWindow] [-Port 8765]
param(
    [switch]$NoReload,
    [switch]$NoWindow,
    [int]$Port = 0
)
$ErrorActionPreference = 'Stop'
$extra = @('ui')
if (-not $NoReload) { $extra += '--reload' }
if ($NoWindow) { $extra += '--no-window' }
if ($Port -gt 0) { $extra += @('--port', $Port) }
& (Join-Path $PSScriptRoot 'dev-local.ps1') @extra
exit $LASTEXITCODE
