param(
  [Parameter(Mandatory = $false)][string]$ProjectRoot = (Resolve-Path -LiteralPath ".").Path
)

$ErrorActionPreference = "Stop"

$root = Resolve-Path -LiteralPath $ProjectRoot

Write-Host "Smoke (offline) for: $root"

function _Get-SearchFiles {
  param(
    [Parameter(Mandatory = $true)][string]$Base
  )

  $skipDirs = @(
    "\\.git\\",
    "\\.venv\\",
    "\\.venv312\\",
    "\\__pycache__\\",
    "\\build\\",
    "\\dist\\",
    "\\dist_qt\\",
    "\\release\\",
    "\\.tmp-appserver-schema\\",
    "\\.longrunner\\"
  )

  Get-ChildItem -LiteralPath $Base -Recurse -File -ErrorAction SilentlyContinue |
    Where-Object {
      $p = $_.FullName
      foreach ($d in $skipDirs) { if ($p -like "*$d*") { return $false } }
      return $true
    }
}

function _Search-Tree {
  param(
    [Parameter(Mandatory = $true)][string]$Pattern,
    [Parameter(Mandatory = $true)][string]$Base,
    [Parameter(Mandatory = $false)][switch]$Regex,
    [Parameter(Mandatory = $false)][string[]]$ExcludeRel = @()
  )

  $rg = Get-Command rg -ErrorAction SilentlyContinue
  if ($rg) {
    # Keep current fast path when ripgrep exists.
    $args = @("-n", "-S")
    if ($Regex.IsPresent) { $args = @("-n", "-U", "-S") }
    foreach ($rel in $ExcludeRel) { $args += @("-g", "!$rel") }
    $out = & rg @args $Pattern $Base 2>$null
    if ($LASTEXITCODE -eq 0 -and $out) { return $out }
    return $null
  }

  # Fallback: PowerShell native search (slower but reliable).
  $files = _Get-SearchFiles -Base $Base
  if ($ExcludeRel.Count -gt 0) {
    $files = $files | Where-Object {
      $rel = $_.FullName.Substring($Base.Length).TrimStart("\\", "/")
      foreach ($x in $ExcludeRel) { if ($rel -ieq $x) { return $false } }
      return $true
    }
  }

  if ($Regex.IsPresent) {
    $hits = $files | Select-String -Pattern $Pattern -AllMatches -ErrorAction SilentlyContinue
  } else {
    $hits = $files | Select-String -SimpleMatch -Pattern $Pattern -AllMatches -ErrorAction SilentlyContinue
  }
  if ($hits) { return $hits | ForEach-Object { $_.ToString() } }
  return $null
}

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
  $hits = _Search-Tree -Pattern $needle -Base $root -ExcludeRel @("scripts/smoke-offline.ps1","scripts/selftest_offline.py")
  if ($hits) {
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
  $hits = _Search-Tree -Regex -Pattern "except\\s+Exception\\s*:\\s*(?:\\r?\\n)\\s*pass\\b" -Base $path
  if ($hits) {
    throw "Found silent except/pass in critical file: $rel"
  }
}

# A softer but still useful guard: avoid swallowing errors with bare return/continue/break in GUI.
$guiPath = Join-Path $root "longrunner\\gui.py"
if (Test-Path -LiteralPath $guiPath) {
  $hits = _Search-Tree -Regex -Pattern "except\\s+Exception\\s*:\\s*(?:\\r?\\n)\\s*(?:return|continue|break)\\b" -Base $guiPath
  if ($hits) {
    throw "Found suspicious except/return|continue|break in longrunner\\gui.py (may hide errors)."
  }
}

Write-Host "5) Guard against misleading status strings..."
$qtText = Get-Content -LiteralPath (Join-Path $root "qt_entry.py") -Raw -Encoding UTF8
if ($qtText -match 'state\.last_status\s*=\s*"Finished"\s*$') {
  throw "qt_entry.py sets last_status='Finished' unconditionally; this can hide nonzero exits."
}

Write-Host "5b) Ensure EXE selftest path exists (qt_entry.py)..."
if (-not ($qtText -match "--selftest")) {
  throw "qt_entry.py is missing --selftest handling."
}
if (-not ($qtText -match "SELFTEST_OK")) {
  throw "qt_entry.py is missing SELFTEST_OK marker logging."
}

Write-Host "5c) Ensure build script runs EXE selftest by default..."
$buildText = Get-Content -LiteralPath (Join-Path $root "scripts\\build-exe.ps1") -Raw -Encoding UTF8
if (-not ($buildText -match "--selftest")) {
  throw "scripts/build-exe.ps1 should run the built EXE with --selftest by default."
}

Write-Host "5d) Ensure Tk entrypoint supports --selftest (gui_entry.py)..."
$guiEntryText = Get-Content -LiteralPath (Join-Path $root "gui_entry.py") -Raw -Encoding UTF8
if (-not ($guiEntryText -match "--selftest")) {
  throw "gui_entry.py is missing --selftest handling."
}
if (-not ($guiEntryText -match "SELFTEST_OK")) {
  throw "gui_entry.py is missing SELFTEST_OK marker logging."
}

Write-Host "6) Syntax check (AST parse; no pyc writes)..."
$selfTestPy = (Join-Path $root ".venv\\Scripts\\python.exe")
if (-not (Test-Path -LiteralPath $selfTestPy)) { $selfTestPy = "python" }
$env:PYTHONDONTWRITEBYTECODE = "1"
& $selfTestPy (Join-Path $root "scripts\\syntax_offline.py") $root
if ($LASTEXITCODE -ne 0) { throw "syntax check failed" }

Write-Host "6b) Offline selftests (imports/signatures; no pyc writes)..."
& $selfTestPy (Join-Path $root "scripts\\selftest_offline.py")
if ($LASTEXITCODE -ne 0) { throw "offline selftests failed" }

Write-Host "OK" -ForegroundColor Green
exit 0
