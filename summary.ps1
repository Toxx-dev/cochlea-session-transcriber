param(
  [Parameter(Mandatory = $true)][string]$Run
)

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
  Write-Host "Run .\setup.ps1 first - there is no .venv yet." -ForegroundColor Red
  exit 1
}
& $py (Join-Path $PSScriptRoot "pipeline\summary.py") --run $Run
