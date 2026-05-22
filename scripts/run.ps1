param(
  [Parameter(Mandatory = $false)][string]$ProjectRoot = ".",
  [Parameter(Mandatory = $false)][string]$PlanPath = ".\\plan.md",
  [Parameter(Mandatory = $false)][int]$ThresholdPct = 70
)

$ErrorActionPreference = "Stop"

$project = Resolve-Path -LiteralPath $ProjectRoot
$plan = Resolve-Path -LiteralPath $PlanPath

python (Join-Path $PSScriptRoot "..\\longrunner\\cli.py") run `
  --project $project `
  --plan $plan `
  --threshold-pct $ThresholdPct
