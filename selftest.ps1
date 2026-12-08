# selftest.ps1 - prove the plumbing before a real session.
#
#   .\selftest.ps1
#
# It checks the imports, runs the two internal selftests, and renders a small
# synthetic transcript from example\. It needs no models and no GPU.
# Ends with "selftest: PASS" or names the step that failed.
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
  $py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
  if (-not (Test-Path $py)) {
    Write-Host "No .venv yet - run .\setup.ps1 first." -ForegroundColor Red
    exit 2
  }

  Write-Host "== imports =="
  & $py -c "from importlib.metadata import version; print('whisperx', version('whisperx'), '| torch', version('torch'), '| pyannote-audio', version('pyannote-audio'))"
  if ($LASTEXITCODE -ne 0) { throw "the packages are not importable - re-run .\setup.ps1" }

  Write-Host "== the caption guard =="
  & $py (Join-Path $PSScriptRoot "pipeline\caption_guard.py") --selftest
  if ($LASTEXITCODE -ne 0) { throw "the caption guard's selftest failed" }

  Write-Host "== the segmenter =="
  & $py (Join-Path $PSScriptRoot "pipeline\segmentation.py") --selftest
  if ($LASTEXITCODE -ne 0) { throw "the segmenter's selftest failed" }

  Write-Host "== the example =="
  New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot "example\out") | Out-Null
  & $py (Join-Path $PSScriptRoot "pipeline\label_transcript.py") --json (Join-Path $PSScriptRoot "example\transcript.v3.json") --mapping (Join-Path $PSScriptRoot "example\mapping.json") --out (Join-Path $PSScriptRoot "example\out\reading.md") --styled --source "example.mp4" --html
  if ($LASTEXITCODE -ne 0) { throw "the reading copy failed" }
  & $py (Join-Path $PSScriptRoot "pipeline\full-transcript.py") --json (Join-Path $PSScriptRoot "example\transcript.v3.json") --mapping (Join-Path $PSScriptRoot "example\mapping.json") --out (Join-Path $PSScriptRoot "example\out\full-transcript.md") --source "example.mp4"
  if ($LASTEXITCODE -ne 0) { throw "the full transcript failed" }
  & $py (Join-Path $PSScriptRoot "pipeline\summary.py") --run (Join-Path $PSScriptRoot "example")
  if ($LASTEXITCODE -ne 0) { throw "the summary sheet failed" }

  foreach ($f in @("example\out\reading.md", "example\out\reading.html", "example\out\full-transcript.md", "example\summary-sheet.md")) {
    if (-not (Test-Path (Join-Path $PSScriptRoot $f))) { throw "missing $f" }
  }

  Write-Host ""
  Write-Host "selftest: PASS - the tool works. The example is in example\out\." -ForegroundColor Green
  Pop-Location
} catch {
  Write-Host ""
  Write-Host "selftest: FAILED - $_" -ForegroundColor Red
  Pop-Location
  exit 1
}
