# Naikkan versi radian-kit di pyproject.toml dan src/radian_kit/__init__.py.
# Pemakaian: pwsh scripts/bump-version.ps1 -Version 0.2.0
# Opsional: $env:RADIAN_KIT_ROOT = <folder repo> (default: folder di atas scripts/).
[CmdletBinding()]
param([Parameter(Mandatory = $true, Position = 0)][string]$Version)
$ErrorActionPreference = 'Stop'

if ($Version -notmatch '^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$') {
    [Console]::Error.WriteLine("Versi tidak valid: '$Version' (harus SemVer, mis. 0.2.0).")
    exit 2
}

$root = if ($env:RADIAN_KIT_ROOT) { $env:RADIAN_KIT_ROOT } else { Split-Path -Parent $PSScriptRoot }
$pyproject = Join-Path $root 'pyproject.toml'
$init = Join-Path $root 'src/radian_kit/__init__.py'
foreach ($f in @($pyproject, $init)) {
    if (-not (Test-Path -LiteralPath $f)) { [Console]::Error.WriteLine("Berkas tidak ditemukan: $f"); exit 1 }
}

function Set-SingleLine([string]$Path, [string]$Pattern, [string]$Replacement) {
    $text = [System.IO.File]::ReadAllText($Path)
    $matches2 = [regex]::Matches($text, $Pattern, 'Multiline')
    if ($matches2.Count -ne 1) { [Console]::Error.WriteLine("${Path}: baris versi tidak tunggal."); exit 1 }
    $new = [regex]::Replace($text, $Pattern, $Replacement, 'Multiline')
    [System.IO.File]::WriteAllText($Path, $new, (New-Object System.Text.UTF8Encoding($false)))
}

$old = ([regex]::Match([System.IO.File]::ReadAllText($pyproject), '^version = "([^"]+)"', 'Multiline')).Groups[1].Value
Set-SingleLine $pyproject '^version = "[^"]+"' "version = `"$Version`""
Set-SingleLine $init '^__version__ = "[^"]+"' "__version__ = `"$Version`""

Write-Host "Versi dinaikkan: $old -> $Version"
Write-Host 'Langkah berikutnya:'
Write-Host "  1. Pindahkan butir 'Belum Dirilis' di CHANGELOG.md ke judul versi $Version."
Write-Host "  2. git commit -am `"chore: rilis $Version`"; git tag v$Version; git push --tags"
