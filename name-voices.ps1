param(
  [Parameter(Mandatory = $true)][string]$Run,
  [string]$Build = "",
  [string]$Device = ""
)

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
  Write-Host "Run .\setup.ps1 first - there is no .venv yet." -ForegroundColor Red
  exit 1
}

$cmdArgs = @((Join-Path $PSScriptRoot "pipeline\name-voices.py"), "--run", $Run)
if ($Build) { $cmdArgs += @("--build", $Build) }
if ($Device) { $cmdArgs += @("--device", $Device) }

& $py @cmdArgs
