param(
  [Parameter(Mandatory = $false)][string]$ProjectRoot = (Resolve-Path -LiteralPath ".").Path
)

$ErrorActionPreference = "Stop"

$root = Resolve-Path -LiteralPath $ProjectRoot
$pip = Join-Path $root ".venv312\\Scripts\\pip.exe"
$out = Join-Path $root "requirements-qt.txt"

if (-not (Test-Path -LiteralPath $pip)) {
  throw "Missing Qt venv pip: $pip"
}

$text = & $pip freeze
if ($LASTEXITCODE -ne 0) { throw "pip freeze failed: $pip" }

$header = @"
# Frozen Qt build/runtime dependencies (Windows)
#
# Source of truth for release builds:
# - `.venv312` is expected to contain these versions.
# - Regenerate with: `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\freeze-qt-requirements.ps1`
#
# Notes:
# - Keep this file committed so Qt builds are reproducible and reviewable.
"@.TrimEnd()

Set-Content -LiteralPath $out -Value ($header + "`r`n" + $text + "`r`n") -Encoding UTF8

Write-Host "Wrote: $out"
exit 0

