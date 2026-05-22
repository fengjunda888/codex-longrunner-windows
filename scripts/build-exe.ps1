param(
  [Parameter(Mandatory = $false)][string]$ProjectRoot = (Resolve-Path -LiteralPath ".").Path,
  [Parameter(Mandatory = $false)][string]$ExeNameSuffix = ""
)

$ErrorActionPreference = "Stop"

$root = Resolve-Path -LiteralPath $ProjectRoot
$toolDir = $root
$venvDir = Join-Path $toolDir ".venv"
$distDir = Join-Path $toolDir "dist"
$guiEntry = Join-Path $toolDir "gui_entry.py"
$iconPath = Join-Path $toolDir "installer\\assets\\CodexLongRunner.ico"
$versionPath = Join-Path $toolDir "VERSION"
$metadataPath = Join-Path $toolDir "APP_METADATA.json"
$versionFilePath = Join-Path $toolDir "build\\version_info.txt"

if (-not (Test-Path -LiteralPath $guiEntry)) {
  throw "Missing gui entry: $guiEntry"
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

if (-not (Test-Path -LiteralPath (Join-Path $venvDir "Scripts\\python.exe"))) {
  Write-Host "Creating venv: $venvDir"
  Invoke-Checked "python" "-m" "venv" $venvDir
} else {
  Write-Host "Reusing existing venv: $venvDir"
}

$py = Join-Path $venvDir "Scripts\\python.exe"
$pip = Join-Path $venvDir "Scripts\\pip.exe"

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
  Write-Host "Installing PyInstaller (venv-local; may require network)"
  Invoke-Checked $pip "install" "pyinstaller"
} else {
  Write-Host "PyInstaller OK: $pyInstallerVersion"
}

Write-Host "Building exe to: $distDir"
Push-Location -LiteralPath $toolDir
try {
  Invoke-Checked $py "-m" "PyInstaller" "--noconsole" "--onefile" "--name" $exeNameFinal "--icon" $iconPath "--version-file" $versionFilePath "--paths" $toolDir "--collect-submodules" "longrunner" $guiEntry
} finally {
  Pop-Location
}

New-Item -ItemType Directory -Force -Path $distDir | Out-Null
$builtExePath = Join-Path $distDir ($exeNameFinal + ".exe")
if (-not (Test-Path -LiteralPath $builtExePath)) {
  throw "Missing built EXE after PyInstaller: $builtExePath"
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

Write-Host "Done. Output under dist\\"
Write-Host "Main EXE: $builtExePath"
Write-Host "Versioned EXE: $versionedExePath"
