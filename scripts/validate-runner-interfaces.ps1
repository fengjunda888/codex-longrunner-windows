param(
  [Parameter(Mandatory = $false)][string]$ProjectRoot = (Resolve-Path -LiteralPath ".").Path
)

$ErrorActionPreference = "Stop"

function Get-PyKwArgs {
  param(
    [Parameter(Mandatory = $true)][string]$Text,
    [Parameter(Mandatory = $true)][string]$FunctionName
  )

  # Very small, conservative parser:
  # - Finds occurrences of "<FunctionName>("
  # - Extracts until matching ')', tracking simple string quoting and nesting of ()[]{}.
  # - Returns a set of kwarg names matched by regex: "<name> ="
  $results = New-Object System.Collections.Generic.List[object]

  $pattern = [regex]::Escape($FunctionName) + "\s*\("
  $matches = [regex]::Matches($Text, $pattern)
  foreach ($m in $matches) {
    $i = $m.Index + $m.Length
    $depthParen = 1
    $depthBrack = 0
    $depthBrace = 0
    $inStr = $false
    $strQuote = ''
    $escape = $false
    $start = $i
    for (; $i -lt $Text.Length; $i++) {
      $ch = $Text[$i]
      if ($inStr) {
        if ($escape) { $escape = $false; continue }
        if ($ch -eq '\') { $escape = $true; continue }
        if ($ch -eq $strQuote) { $inStr = $false; $strQuote = '' }
        continue
      }
      if ($ch -eq "'" -or $ch -eq '"') { $inStr = $true; $strQuote = $ch; continue }
      switch ($ch) {
        '(' { $depthParen += 1; break }
        ')' { $depthParen -= 1; if ($depthParen -eq 0 -and $depthBrack -eq 0 -and $depthBrace -eq 0) { break } ; break }
        '[' { $depthBrack += 1; break }
        ']' { if ($depthBrack -gt 0) { $depthBrack -= 1 } ; break }
        '{' { $depthBrace += 1; break }
        '}' { if ($depthBrace -gt 0) { $depthBrace -= 1 } ; break }
      }
      if ($depthParen -eq 0 -and $depthBrack -eq 0 -and $depthBrace -eq 0) { break }
    }
    if ($depthParen -ne 0) {
      continue
    }
    $argText = $Text.Substring($start, $i - $start)
    $kw = [regex]::Matches($argText, "(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=")
    $names = New-Object System.Collections.Generic.HashSet[string]
    foreach ($k in $kw) { [void]$names.Add($k.Groups[1].Value) }
    $results.Add(@{ index = $m.Index; kwargs = $names })
  }
  return $results
}

function Get-PyDefKwParams {
  param(
    [Parameter(Mandatory = $true)][string]$Text,
    [Parameter(Mandatory = $true)][string]$FunctionName
  )

  $defRe = "def\s+" + [regex]::Escape($FunctionName) + "\s*\("
  $m = [regex]::Match($Text, $defRe)
  if (-not $m.Success) {
    return $null
  }
  $i = $m.Index + $m.Length
  $depthParen = 1
  $inStr = $false
  $strQuote = ''
  $escape = $false
  $start = $i
  for (; $i -lt $Text.Length; $i++) {
    $ch = $Text[$i]
    if ($inStr) {
      if ($escape) { $escape = $false; continue }
      if ($ch -eq '\') { $escape = $true; continue }
      if ($ch -eq $strQuote) { $inStr = $false; $strQuote = '' }
      continue
    }
    if ($ch -eq "'" -or $ch -eq '"') { $inStr = $true; $strQuote = $ch; continue }
    if ($ch -eq '(') { $depthParen += 1; continue }
    if ($ch -eq ')') { $depthParen -= 1; if ($depthParen -eq 0) { break } ; continue }
  }
  if ($depthParen -ne 0) { return $null }
  $sig = $Text.Substring($start, $i - $start)
  # Collect all parameter names that look like identifiers at line starts or after commas.
  # Conservative: excludes *args/**kwargs markers but we detect '**' separately.
  $hasStarStar = $sig -match "\*\*\s*[A-Za-z_][A-Za-z0-9_]*"
  $pm = [regex]::Matches($sig, "(?m)(?:^|,)\s*(\*\*|\*|)([A-Za-z_][A-Za-z0-9_]*)\s*(?:[:=,)]|$)")
  $names = New-Object System.Collections.Generic.HashSet[string]
  foreach ($p in $pm) {
    $prefix = $p.Groups[1].Value
    $name = $p.Groups[2].Value
    if ($prefix -eq "*") { continue }
    if ($prefix -eq "**") { continue }
    if ($name -eq "self") { continue }
    if ($name -eq "cls") { continue }
    [void]$names.Add($name)
  }
  return @{ names = $names; hasStarStar = $hasStarStar }
}

$root = Resolve-Path -LiteralPath $ProjectRoot
$qtEntry = Join-Path $root "qt_entry.py"
$guiPy = Join-Path $root "longrunner\\gui.py"
$runnerPy = Join-Path $root "longrunner\\appserver_runner.py"
$uiRunnerPy = Join-Path $root "longrunner\\desktop_ui_runner.py"

$filesToRead = @($qtEntry, $guiPy, $runnerPy, $uiRunnerPy) | Where-Object { Test-Path -LiteralPath $_ }
if ($filesToRead.Count -lt 2) {
  throw "Missing expected source files under: $root"
}

$qtText = Get-Content -LiteralPath $qtEntry -Raw -Encoding UTF8
$guiText = Get-Content -LiteralPath $guiPy -Raw -Encoding UTF8
$runnerText = Get-Content -LiteralPath $runnerPy -Raw -Encoding UTF8
$uiRunnerText = Get-Content -LiteralPath $uiRunnerPy -Raw -Encoding UTF8

$runLoopDef = Get-PyDefKwParams -Text $runnerText -FunctionName "run_loop"
if ($null -eq $runLoopDef) { throw "Failed to parse def run_loop() in $runnerPy" }
$runUiLoopDef = Get-PyDefKwParams -Text $uiRunnerText -FunctionName "run_ui_loop"
if ($null -eq $runUiLoopDef) { throw "Failed to parse def run_ui_loop() in $uiRunnerPy" }

$errors = New-Object System.Collections.Generic.List[string]

foreach ($call in (Get-PyKwArgs -Text $qtText -FunctionName "run_loop")) {
  $unknown = @()
  foreach ($k in $call.kwargs) {
    if (-not $runLoopDef.names.Contains($k)) { $unknown += $k }
  }
  if ($unknown.Count -gt 0 -and -not $runLoopDef.hasStarStar) {
    $errors.Add("qt_entry.py: run_loop() passes unknown kwargs: " + ($unknown -join ", "))
  }
}

foreach ($call in (Get-PyKwArgs -Text $guiText -FunctionName "run_loop")) {
  $unknown = @()
  foreach ($k in $call.kwargs) {
    if (-not $runLoopDef.names.Contains($k)) { $unknown += $k }
  }
  if ($unknown.Count -gt 0 -and -not $runLoopDef.hasStarStar) {
    $errors.Add("longrunner/gui.py: run_loop() passes unknown kwargs: " + ($unknown -join ", "))
  }
}

foreach ($call in (Get-PyKwArgs -Text $guiText -FunctionName "run_ui_loop")) {
  $unknown = @()
  foreach ($k in $call.kwargs) {
    if (-not $runUiLoopDef.names.Contains($k)) { $unknown += $k }
  }
  if ($unknown.Count -gt 0 -and -not $runUiLoopDef.hasStarStar) {
    $errors.Add("longrunner/gui.py: run_ui_loop() passes unknown kwargs: " + ($unknown -join ", "))
  }
}

if ($errors.Count -gt 0) {
  Write-Host "Runner interface validation FAILED:" -ForegroundColor Red
  foreach ($e in $errors) { Write-Host ("- " + $e) -ForegroundColor Red }
  exit 1
}

Write-Host "Runner interface validation OK." -ForegroundColor Green
exit 0

