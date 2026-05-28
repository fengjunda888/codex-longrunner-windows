$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $Root

$Py = Join-Path $ProjectRoot ".venv312\\Scripts\\python.exe"
if (!(Test-Path $Py)) {
  throw "Missing venv python: $Py"
}

Set-Location $ProjectRoot

& $Py -m PyInstaller -y ".\\CodexLongRunner-qt.spec"
if ($LASTEXITCODE -ne 0) {
  throw "PyInstaller failed with exit code $LASTEXITCODE"
}

Write-Host "Built: $ProjectRoot\\dist\\CodexLongRunner\\CodexLongRunner.exe"

