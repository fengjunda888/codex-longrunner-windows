param(
  [Parameter(Mandatory = $false)][string]$ProjectRoot = (Resolve-Path -LiteralPath ".").Path,
  [Parameter(Mandatory = $false)][ValidateSet("qt", "tk")][string]$UI = "qt",
  [Parameter(Mandatory = $false)][switch]$SkipInterfaceValidation,
  [Parameter(Mandatory = $false)][switch]$SkipSelfTest,
  [Parameter(Mandatory = $false)][switch]$SkipExeSelfTest,
  [Parameter(Mandatory = $false)][switch]$AllowPipInstall,
  [Parameter(Mandatory = $false)][string]$ExeNameSuffix = ""
)

$ErrorActionPreference = "Stop"

$root = Resolve-Path -LiteralPath $ProjectRoot
$toolDir = $root
$venvDir = Join-Path $toolDir ".venv"
$venv312Dir = Join-Path $toolDir ".venv312"
$distDir = Join-Path $toolDir "dist"
$qtDistDir = Join-Path $toolDir "dist_qt"
$qtDistStagingDir = Join-Path $toolDir "build\\dist_qt-staging"
$qtWorkDir = Join-Path $toolDir "build\\CodexLongRunner-qt-work"
$guiEntry = Join-Path $toolDir "gui_entry.py"
$qtSpec = Join-Path $toolDir "CodexLongRunner-qt.spec"
$iconPath = Join-Path $toolDir "installer\\assets\\CodexLongRunner.ico"
$versionPath = Join-Path $toolDir "VERSION"
$metadataPath = Join-Path $toolDir "APP_METADATA.json"
$qtReqPath = Join-Path $toolDir "requirements-qt.txt"
$versionFilePath = Join-Path $toolDir "build\\version_info.txt"
$interfaceValidator = Join-Path $toolDir "scripts\\validate-runner-interfaces.ps1"
$selfTestScript = Join-Path $toolDir "scripts\\selftest_offline.py"

if ($UI -eq "tk") {
  if (-not (Test-Path -LiteralPath $guiEntry)) {
    throw "Missing gui entry: $guiEntry"
  }
} elseif ($UI -eq "qt") {
  if (-not (Test-Path -LiteralPath $qtSpec)) {
    throw "Missing Qt spec: $qtSpec"
  }
}
if (-not (Test-Path -LiteralPath $iconPath)) {
  throw "Missing icon: $iconPath"
}
if (-not (Test-Path -LiteralPath $versionPath)) {
  throw "Missing version file: $versionPath"
}
if (-not (Test-Path -LiteralPath $metadataPath)) {
  throw "Missing metadata file: $metadataPath"
}
if (-not $SkipInterfaceValidation.IsPresent) {
  if (-not (Test-Path -LiteralPath $interfaceValidator)) {
    throw "Missing interface validator script: $interfaceValidator"
  }
  Write-Host "Validating runner interfaces (run_loop/run_ui_loop)..." 
  & "powershell" "-NoProfile" "-ExecutionPolicy" "Bypass" "-File" $interfaceValidator "-ProjectRoot" $toolDir
  if ($LASTEXITCODE -ne 0) {
    throw "Runner interface validation failed (see output above)."
  }
}

function Invoke-Checked {
  param(
    [Parameter(Mandatory = $true)][string]$FilePath,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments
  )
  & $FilePath @Arguments
  if ($LASTEXITCODE -ne 0) {
    throw "Command failed with exit code ${LASTEXITCODE}: $FilePath $($Arguments -join ' ')"
  }
}

function Warn-IfRunningLongRunner {
  param(
    [Parameter(Mandatory = $true)][string]$RootDir
  )

  $hits = @()
  $old = $ErrorActionPreference
  $ErrorActionPreference = "SilentlyContinue"
  try {
    $csv = & tasklist /FO CSV
    if ($LASTEXITCODE -ne 0 -or -not $csv) { return }
    $rows = $csv | ConvertFrom-Csv
    foreach ($r in $rows) {
      $name = [string]$r.'Image Name'
      if (-not $name) { continue }
      if ($name -like "CodexLongRunner*.exe") {
        $hits += $r
      }
    }
  } finally {
    $ErrorActionPreference = $old
  }

  if ($hits.Count -gt 0) {
    Write-Host "WARN: Detected running CodexLongRunner process(es). Overwriting dist\\CodexLongRunner.exe may fail:" -ForegroundColor Yellow
    foreach ($h in $hits) {
      Write-Host ("  - " + $h.'Image Name' + "  PID=" + $h.PID) -ForegroundColor Yellow
    }
    Write-Host "WARN: Close the running app(s) and re-run build to update the main EXE under dist\\." -ForegroundColor Yellow
  }
}

Warn-IfRunningLongRunner -RootDir $toolDir

function Read-FrozenRequirements {
  param(
    [Parameter(Mandatory = $true)][string]$Path
  )

  $map = @{}
  $lines = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 -ErrorAction Stop
  foreach ($line in ($lines -split "`r?`n")) {
    $t = $line.Trim()
    if (-not $t) { continue }
    if ($t.StartsWith("#")) { continue }
    if ($t -notmatch "^[^=]+==[^=]+$") { continue }
    $parts = $t.Split("==", 2)
    $name = $parts[0].Trim()
    $ver = $parts[1].Trim()
    if ($name) { $map[$name] = $ver }
  }
  return $map
}

function Read-PipFreeze {
  param(
    [Parameter(Mandatory = $true)][string]$PipExe
  )

  $out = & $PipExe "freeze"
  if ($LASTEXITCODE -ne 0) { throw "pip freeze failed: $PipExe" }
  $map = @{}
  foreach ($line in ($out -split "`r?`n")) {
    $t = $line.Trim()
    if (-not $t) { continue }
    if ($t -notmatch "^[^=]+==[^=]+$") { continue }
    $parts = $t.Split("==", 2)
    $name = $parts[0].Trim()
    $ver = $parts[1].Trim()
    if ($name) { $map[$name] = $ver }
  }
  return $map
}

$version = (Get-Content -LiteralPath $versionPath -Raw -Encoding UTF8).Trim()
$metadata = Get-Content -LiteralPath $metadataPath -Raw -Encoding UTF8 | ConvertFrom-Json
$exeName = [string]$metadata.exe_name
if ([string]::IsNullOrWhiteSpace($exeName)) {
  throw "metadata.exe_name is empty"
}
$exeNameFinal = $exeName
if (-not [string]::IsNullOrWhiteSpace($ExeNameSuffix)) {
  $exeNameFinal = "$exeName$ExeNameSuffix"
}
$versionedExeBaseName = "$exeName-v$version"

$versionParts = $version.Split(".")
while ($versionParts.Count -lt 4) {
  $versionParts += "0"
}
$versionQuad = ($versionParts[0..3] -join ", ")

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $versionFilePath) | Out-Null
$versionInfo = @"
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=($versionQuad),
    prodvers=($versionQuad),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '040904B0',
          [
            StringStruct('CompanyName', '$([string]$metadata.publisher)'),
            StringStruct('FileDescription', '$([string]$metadata.file_description)'),
            StringStruct('FileVersion', '$version'),
            StringStruct('InternalName', '$exeName'),
            StringStruct('OriginalFilename', '$exeName.exe'),
            StringStruct('ProductName', '$([string]$metadata.product_name)'),
            StringStruct('ProductVersion', '$version')
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@
Set-Content -LiteralPath $versionFilePath -Value $versionInfo -Encoding UTF8

if ($UI -eq "tk") {
  if (-not (Test-Path -LiteralPath (Join-Path $venvDir "Scripts\\python.exe"))) {
    Write-Host "Creating venv: $venvDir"
    Invoke-Checked "python" "-m" "venv" $venvDir
  } else {
    Write-Host "Reusing existing venv: $venvDir"
  }
}

if ($UI -eq "qt") {
  $py = Join-Path $venv312Dir "Scripts\\python.exe"
  if (-not (Test-Path -LiteralPath $py)) {
    throw "Qt build requires an existing venv with PySide6/qfluentwidgets. Missing: $py"
  }
  $pip = Join-Path $venv312Dir "Scripts\\pip.exe"
  $venvCfg = Join-Path $venv312Dir "pyvenv.cfg"
  if (Test-Path -LiteralPath $venvCfg) {
    $cfgText = (Get-Content -LiteralPath $venvCfg -Raw -Encoding UTF8)
    $exeLine = ($cfgText -split "`r?`n") | Where-Object { $_ -match "^executable\\s*=\\s*" } | Select-Object -First 1
    if ($exeLine) {
      $exePath = ($exeLine -replace "^executable\\s*=\\s*", "").Trim()
      if ($exePath -and -not (Test-Path -LiteralPath $exePath)) {
        throw "Qt venv looks broken: pyvenv.cfg points to a missing python executable: $exePath. Recreate .venv312 with a real Python install (not the WindowsApps placeholder), then retry."
      }
    }
  }

  # Best-effort dependency drift check so builds stay reproducible.
  if (Test-Path -LiteralPath $qtReqPath) {
    try {
      $want = Read-FrozenRequirements -Path $qtReqPath
      $have = Read-PipFreeze -PipExe $pip
      $mismatches = New-Object System.Collections.Generic.List[string]
      foreach ($k in $want.Keys) {
        if (-not $have.ContainsKey($k)) {
          $mismatches.Add("missing: $k==$($want[$k])")
          continue
        }
        if ($have[$k] -ne $want[$k]) {
          $mismatches.Add("version: $k have=$($have[$k]) want=$($want[$k])")
        }
      }
      if ($mismatches.Count -gt 0) {
        Write-Host "WARN: .venv312 dependency drift detected vs requirements-qt.txt (build may be non-reproducible):" -ForegroundColor Yellow
        foreach ($m in $mismatches) { Write-Host ("  - " + $m) -ForegroundColor Yellow }
        Write-Host "WARN: Expected freeze file: $qtReqPath" -ForegroundColor Yellow
      }
    } catch {
      Write-Host "WARN: Failed to validate .venv312 requirements drift: $($_.Exception.Message)" -ForegroundColor Yellow
    }
  } else {
    Write-Host "WARN: Missing requirements freeze file (skipping drift check): $qtReqPath" -ForegroundColor Yellow
  }
} else {
  $py = Join-Path $venvDir "Scripts\\python.exe"
  $pip = Join-Path $venvDir "Scripts\\pip.exe"
}

if (-not $SkipSelfTest.IsPresent) {
  if (-not (Test-Path -LiteralPath $selfTestScript)) {
    throw "Missing self-test script: $selfTestScript"
  }
  Write-Host "Running offline self-test..."
  # Prefer venv python when available, otherwise fall back to the selected build python.
  $selfTestPy = $py
  $py313 = Join-Path $toolDir ".venv\\Scripts\\python.exe"
  if (Test-Path -LiteralPath $py313) {
    $selfTestPy = $py313
  }
  # Avoid permission-related failures writing __pycache__ in some environments.
  $env:PYTHONDONTWRITEBYTECODE = "1"
  & $selfTestPy $selfTestScript
  if ($LASTEXITCODE -ne 0) {
    throw "Offline self-test failed (see output above)."
  }
}

Write-Host "Checking PyInstaller in venv..."
$pyInstallerOk = $false
$oldErrorActionPreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
  $pyInstallerVersion = & $py -m PyInstaller --version 2>$null
  if ($LASTEXITCODE -eq 0) {
    $pyInstallerOk = $true
  }
} finally {
  $ErrorActionPreference = $oldErrorActionPreference
}

if (-not $pyInstallerOk) {
  if ($AllowPipInstall.IsPresent) {
    Write-Host "Installing PyInstaller (venv-local; may require network)"
    Invoke-Checked $pip "install" "pyinstaller"
  } else {
    throw "PyInstaller is missing in the selected venv. Re-run with -AllowPipInstall to install it, or install it manually in the venv."
  }
} else {
  Write-Host "PyInstaller OK: $pyInstallerVersion"
}

Write-Host "Building exe to: $distDir"
Push-Location -LiteralPath $toolDir
try {
  if ($UI -eq "qt") {
    # Build into a dedicated staging dist directory to avoid failures when an
    # existing dist_qt\CodexLongRunner.exe is locked by a running instance or AV.
    New-Item -ItemType Directory -Force -Path $qtDistStagingDir | Out-Null
    Invoke-Checked $py "-m" "PyInstaller" "-y" $qtSpec "--distpath" $qtDistStagingDir "--workpath" $qtWorkDir
  } else {
    Invoke-Checked $py "-m" "PyInstaller" "--noconsole" "--onefile" "--name" $exeNameFinal "--icon" $iconPath "--version-file" $versionFilePath "--paths" $toolDir "--collect-submodules" "longrunner" $guiEntry
  }
} finally {
  Pop-Location
}

New-Item -ItemType Directory -Force -Path $distDir | Out-Null
if ($UI -eq "qt") {
  $builtExePath = Join-Path $qtDistStagingDir ($exeNameFinal + ".exe")
} else {
  $builtExePath = Join-Path $distDir ($exeNameFinal + ".exe")
}
if (-not (Test-Path -LiteralPath $builtExePath)) {
  throw "Missing built EXE after PyInstaller: $builtExePath"
}

$mainExePath = Join-Path $distDir ($exeNameFinal + ".exe")
if ($UI -eq "qt") {
  New-Item -ItemType Directory -Force -Path $qtDistDir | Out-Null
  $qtStagingExePath = Join-Path $qtDistDir ($exeNameFinal + ".exe")
  try {
    Copy-Item -LiteralPath $builtExePath -Destination $qtStagingExePath -Force
  } catch {
    Write-Host "WARN: Failed to overwrite Qt staging EXE (likely in use): $qtStagingExePath" -ForegroundColor Yellow
    Write-Host "WARN: Close the running app and re-run to update the Qt staging EXE." -ForegroundColor Yellow
  }
  try {
    Copy-Item -LiteralPath $builtExePath -Destination $mainExePath -Force
  } catch {
    Write-Host "WARN: Failed to overwrite main EXE (likely in use): $mainExePath"
    Write-Host "WARN: Close the running app and re-run to update the main EXE."
  }
}

$versionedExePath = Join-Path $distDir ($versionedExeBaseName + ".exe")
if (Test-Path -LiteralPath $versionedExePath) {
  $copyIndex = 2
  do {
    $versionedExePath = Join-Path $distDir ("$versionedExeBaseName-$copyIndex.exe")
    $copyIndex += 1
  } while (Test-Path -LiteralPath $versionedExePath)
}
Copy-Item -LiteralPath $builtExePath -Destination $versionedExePath

if ($UI -eq "qt" -and -not $SkipExeSelfTest.IsPresent) {
  Write-Host "Running EXE selftest on versioned output..."
  try {
    $p = Start-Process -FilePath $versionedExePath -ArgumentList "--selftest" -PassThru -Wait
    if ($p.ExitCode -ne 0) {
      throw "EXE selftest failed (exit code $($p.ExitCode)): $versionedExePath"
    }
  } catch {
    throw "EXE selftest failed: $($_.Exception.Message)"
  }
}

Write-Host "Done. Output under dist\\"
if ($UI -eq "qt") {
  Write-Host "Built Qt EXE (build staging): $builtExePath"
  Write-Host "Qt EXE (dist_qt target): $qtStagingExePath"
  Write-Host "Main EXE (dist target): $mainExePath"
} else {
  Write-Host "Main EXE: $builtExePath"
}
Write-Host "Versioned EXE: $versionedExePath"
