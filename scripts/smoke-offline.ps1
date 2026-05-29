param(
  [Parameter(Mandatory = $false)][string]$ProjectRoot = (Resolve-Path -LiteralPath ".").Path
)

$ErrorActionPreference = "Stop"

$root = Resolve-Path -LiteralPath $ProjectRoot

Write-Host "Smoke (offline) for: $root"

Write-Host "1) Validate runner interfaces..."
& "powershell" "-NoProfile" "-ExecutionPolicy" "Bypass" "-File" (Join-Path $root "scripts\\validate-runner-interfaces.ps1") "-ProjectRoot" $root
if ($LASTEXITCODE -ne 0) { throw "runner interface validation failed" }

Write-Host "2) Sanity check required files..."
$required = @(
  (Join-Path $root "VERSION"),
  (Join-Path $root "APP_METADATA.json"),
  (Join-Path $root "qt_entry.py"),
  (Join-Path $root "longrunner\\appserver_runner.py"),
  (Join-Path $root "longrunner\\desktop_ui_runner.py"),
  (Join-Path $root "scripts\\build-exe.ps1")
)
foreach ($p in $required) {
  if (-not (Test-Path -LiteralPath $p)) { throw "Missing required file: $p" }
}

Write-Host "3) Grep for known crash footguns..."
$bad = @(
  "conversation_dir=",
  "got an unexpected keyword argument 'conversation_dir'"
)
foreach ($needle in $bad) {
  $hits = & rg -n -S $needle $root -g "!scripts/smoke-offline.ps1" -g "!scripts/selftest_offline.py" 2>$null
  if ($LASTEXITCODE -eq 0 -and $hits) {
    throw "Found forbidden pattern: $needle"
  }
}

Write-Host "3b) Ensure runner entrypoints fail loudly on unknown kwargs..."
$runnerText = Get-Content -LiteralPath (Join-Path $root "longrunner\\appserver_runner.py") -Raw -Encoding UTF8
if (-not ($runnerText -match 'def\s+run_loop\s*\([\s\S]*\*\*unexpected_kwargs')) {
  throw "longrunner/appserver_runner.py run_loop() should accept **unexpected_kwargs for compatibility hardening."
}
$uiRunnerText = Get-Content -LiteralPath (Join-Path $root "longrunner\\desktop_ui_runner.py") -Raw -Encoding UTF8
if (-not ($uiRunnerText -match 'def\s+run_ui_loop\s*\([\s\S]*\*\*unexpected_kwargs')) {
  throw "longrunner/desktop_ui_runner.py run_ui_loop() should accept **unexpected_kwargs for compatibility hardening."
}

Write-Host "4) Guard against silent exception swallowing in critical modules..."
$critical = @(
  "qt_entry.py",
  "longrunner\\appserver_runner.py",
  "longrunner\\desktop_ui_runner.py",
  "longrunner\\mobile_server.py",
  "longrunner\\gui.py"
)
foreach ($rel in $critical) {
  $path = Join-Path $root $rel
  if (-not (Test-Path -LiteralPath $path)) { continue }
  $hits = & rg -n -U -S "except\\s+Exception\\s*:\\s*(?:\\r?\\n)\\s*pass\\b" $path 2>$null
  if ($LASTEXITCODE -eq 0 -and $hits) {
    throw "Found silent except/pass in critical file: $rel"
  }
}

# A softer but still useful guard: avoid swallowing errors with bare return/continue/break in GUI.
$guiPath = Join-Path $root "longrunner\\gui.py"
if (Test-Path -LiteralPath $guiPath) {
  $hits = & rg -n -U -S "except\\s+Exception\\s*:\\s*(?:\\r?\\n)\\s*(?:return|continue|break)\\b" $guiPath 2>$null
  if ($LASTEXITCODE -eq 0 -and $hits) {
    throw "Found suspicious except/return|continue|break in longrunner\\gui.py (may hide errors)."
  }
}

Write-Host "5) Guard against misleading status strings..."
$qtText = Get-Content -LiteralPath (Join-Path $root "qt_entry.py") -Raw -Encoding UTF8
if ($qtText -match 'state\.last_status\s*=\s*"Finished"\s*$') {
  throw "qt_entry.py sets last_status='Finished' unconditionally; this can hide nonzero exits."
}

Write-Host "6) Syntax check (AST parse; no pyc writes)..."
$selfTestPy = (Join-Path $root ".venv\\Scripts\\python.exe")
if (-not (Test-Path -LiteralPath $selfTestPy)) { $selfTestPy = "python" }
$env:PYTHONDONTWRITEBYTECODE = "1"
& $selfTestPy (Join-Path $root "scripts\\syntax_offline.py") $root
if ($LASTEXITCODE -ne 0) { throw "syntax check failed" }

Write-Host "OK" -ForegroundColor Green
exit 0
