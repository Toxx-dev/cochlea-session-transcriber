param(
  [Parameter(Mandatory = $true)][string]$File,
  [string]$Out = "out",
  [string]$Model = "large-v3",
  [int]$MinSpeakers = 2,
  [int]$MaxSpeakers = 8,
  [string]$Registry = "",
  [int]$BatchSize = 4,
  [string]$Device = ""
)

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
  Write-Host "Run .\setup.ps1 first - there is no .venv yet." -ForegroundColor Red
  exit 2
}

if ($Out -and -not [System.IO.Path]::IsPathRooted($Out)) {
  $Out = Join-Path $PSScriptRoot $Out
}

$cmdArgs = @(
  (Join-Path $PSScriptRoot "pipeline\transcribe.py"),
  "--file", $File,
  "--out", $Out,
  "--model", $Model,
  "--min-speakers", $MinSpeakers,
  "--max-speakers", $MaxSpeakers,
  "--batch-size", $BatchSize
)
if ($Registry) { $cmdArgs += @("--registry", $Registry) }
if ($Device) { $cmdArgs += @("--device", $Device) }

& $py @cmdArgs
