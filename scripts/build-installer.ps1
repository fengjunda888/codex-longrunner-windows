param(
  [Parameter(Mandatory = $false)][string]$ProjectRoot = (Resolve-Path -LiteralPath ".").Path
)

$ErrorActionPreference = "Stop"

$root = Resolve-Path -LiteralPath $ProjectRoot
$toolDir = $root
$metadataPath = Join-Path $toolDir "APP_METADATA.json"
$generatedMetadataPath = Join-Path $toolDir "installer\\AppMetadata.generated.iss"
$issPath = Join-Path $toolDir "installer\\CodexLongRunner.iss"

if (-not (Test-Path -LiteralPath $metadataPath)) {
  throw "Missing metadata file: $metadataPath"
}

$metadata = Get-Content -LiteralPath $metadataPath -Raw -Encoding UTF8 | ConvertFrom-Json
$exeName = [string]$metadata.exe_name
if ([string]::IsNullOrWhiteSpace($exeName)) {
  throw "metadata.exe_name is empty"
}
$exePath = Join-Path $toolDir ("dist\\" + $exeName + ".exe")

if (-not (Test-Path -LiteralPath $exePath)) {
  throw "Missing EXE: $exePath. Run scripts\\build-exe.ps1 first."
}

if (-not (Test-Path -LiteralPath $issPath)) {
  throw "Missing Inno Setup script: $issPath"
}

$generated = @(
  '#define MyAppName "' + [string]$metadata.app_name + '"',
  '#define MyAppPublisher "' + [string]$metadata.publisher + '"',
  '#define MyAppExeName "' + $exeName + '.exe"'
) -join "`r`n"
Set-Content -LiteralPath $generatedMetadataPath -Value $generated -Encoding UTF8

$isccCandidates = @(
  (Get-Command ISCC -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
  "C:\Program Files\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ } | Select-Object -Unique

$isccPath = $isccCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $isccPath) {
  throw "ISCC.exe not found. Install Inno Setup 6, then re-run this script."
}

Write-Host "Using ISCC: $isccPath"
Push-Location -LiteralPath (Split-Path -Parent $issPath)
try {
  & $isccPath $issPath
} finally {
  Pop-Location
}

Write-Host "Done. Installer output under installer\\output\\"
