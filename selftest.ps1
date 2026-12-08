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
  & $py (Join-Path $PSScriptRoot "pipeline\label_transcript.py") --json (Join-Path $PSScriptRoot "example\transcript.v3.json") --mapping (Join-Path $PSScriptRoot "example\mapping.json") --out (Join-Path $PSScriptRoot "example\out\reading.md") --styled --source "example.mp4" --html --processed "2026-12-08 00:00"
  if ($LASTEXITCODE -ne 0) { throw "the reading copy failed" }
  & $py (Join-Path $PSScriptRoot "pipeline\full-transcript.py") --json (Join-Path $PSScriptRoot "example\transcript.v3.json") --mapping (Join-Path $PSScriptRoot "example\mapping.json") --out (Join-Path $PSScriptRoot "example\out\full-transcript.md") --source "example.mp4"
  if ($LASTEXITCODE -ne 0) { throw "the full transcript failed" }
  & $py (Join-Path $PSScriptRoot "pipeline\summary.py") --run (Join-Path $PSScriptRoot "example")
  if ($LASTEXITCODE -ne 0) { throw "the summary sheet failed" }

  foreach ($f in @("example\out\reading.md", "example\out\reading.html", "example\out\full-transcript.md", "example\summary-sheet.md")) {
    if (-not (Test-Path (Join-Path $PSScriptRoot $f))) { throw "missing $f" }
  }

  # ── the other two jobs: the fixer and the eye ──────────────────────────────────
  # This is the half that proves the settings are real. A tone is built, run through the chain at a
  # named target, then measured independently: if the knob did nothing, the number says so.
  Write-Host "== the fixer and the eye =="
  $probe = Join-Path $PSScriptRoot "example\_probe"
  New-Item -ItemType Directory -Force -Path $probe | Out-Null
  $tone = Join-Path $probe "tone.wav"
  if (-not (Test-Path $tone)) {
    & ffmpeg -hide_banner -loglevel error -y -f lavfi -i "sine=frequency=220:duration=1.5" -f lavfi -i "sine=frequency=1320:duration=1.5" -filter_complex "[0][1]concat=n=2:v=0:a=1,volume=-12dB" -ar 16000 -ac 1 "$tone"
    if ($LASTEXITCODE -ne 0) { throw "could not build the test tone - is ffmpeg on your PATH?" }
  }

  # the picture, and the quiet input it was made from
  $seen = & (Join-Path $PSScriptRoot "spectrogram.ps1") -In $tone -Out (Join-Path $probe "tone.spectrogram.png")
  if ($LASTEXITCODE -ne 0) { throw "the spectrogram failed" }
  if (-not (Test-Path (Join-Path $probe "tone.spectrogram.png"))) { throw "the spectrogram wrote no picture" }
  $inLine = $seen | Where-Object { $_ -match 'loudness' } | Select-Object -First 1
  if (-not $inLine) { throw "the spectrogram printed no measurement" }
  $before = [double]([regex]::Match($inLine, '(-?[\d.]+) LUFS').Groups[1].Value)
  if ($before -gt -22) { throw "the test tone is too loud to prove a lift: it measured $before LUFS" }

  # the lift: -14 is the target, and the input sits ten LU or more below it
  & (Join-Path $PSScriptRoot "clean-audio.ps1") -In $tone -Mode full -Target -14 -Ceiling -2 -Out $probe | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "clean-audio failed" }
  if (-not (Test-Path (Join-Path $probe "tone.m4a"))) { throw "clean-audio wrote no file" }

  $check = & (Join-Path $PSScriptRoot "spectrogram.ps1") -In (Join-Path $probe "tone.m4a") -NoPicture
  if ($LASTEXITCODE -ne 0) { throw "the measurement of the cleaned file failed" }
  $outLine = $check | Where-Object { $_ -match 'loudness' } | Select-Object -First 1
  if (-not $outLine) { throw "the cleaned file could not be measured" }
  $after = [double]([regex]::Match($outLine, '(-?[\d.]+) LUFS').Groups[1].Value)
  if ([math]::Abs($after + 14) -gt 1.5) { throw "the target did not hold: asked -14 LUFS, measured $after - the settings are not reaching the chain" }
  Write-Host ("  tone: {0} LUFS in, {1} out (target -14)  ·  a picture and a fixed file were written" -f $before, $after)

  Write-Host ""
  Write-Host "selftest: PASS - the tool works. The example is in example\out\." -ForegroundColor Green
  Pop-Location
} catch {
  Write-Host ""
  Write-Host "selftest: FAILED - $_" -ForegroundColor Red
  Pop-Location
  exit 1
}
