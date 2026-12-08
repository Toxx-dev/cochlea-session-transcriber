<#
  setup.ps1 - build the transcriber's virtual environment and install its packages.

  Run once, from this folder:

      .\setup.ps1              # NVIDIA GPU (CUDA 12.8 wheels)
      .\setup.ps1 -Cpu         # no NVIDIA GPU: CPU wheels (works, but slowly)
      .\setup.ps1 -NoCache     # if a download stalls with no error: skip pip's cache

  If `python` on PATH is not 3.12, pass the interpreter explicitly:

      .\setup.ps1 -Python "C:\Python312\python.exe"
#>
param(
  [string]$Python = "python",
  [switch]$Cpu,
  [switch]$NoCache
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$venv = Join-Path $root ".venv"
$py = Join-Path $venv "Scripts\python.exe"

function Fail($msg, $code = 2) {
  Write-Host ""
  Write-Host $msg -ForegroundColor Red
  exit $code
}

Write-Host "== python =="
$ver = $null
try { $ver = & $Python -c "import sys; print('%d.%d' % sys.version_info[:2])" } catch { }
if (-not $ver) { Fail "Python not found. Install Python 3.12 from python.org, or pass -Python <path>." }
if ($ver.Trim() -ne "3.12") { Fail "Python 3.12 is required; $Python reports $($ver.Trim())." }
Write-Host "  $Python ($($ver.Trim()))"

Write-Host "== venv =="
& $Python -m venv $venv
if ($LASTEXITCODE -ne 0) { Fail "Could not create the virtual environment in $venv." }

Write-Host "== torch =="
# WHICH WHEELS, DECIDED BY THE MACHINE (2026-12-07). PyPI's torch wheels are CPU-only on
# Windows, so any install that does not choose the CUDA index ends up doing inference on the
# CPU - a transcription that runs several times slower with nothing in any log to explain it.
# So the card is looked for here: -Cpu is honoured, a card gets the CUDA index, and no card
# is a sentence rather than a failed wheel download twenty minutes later.
$hasNvidia = $null -ne (Get-Command nvidia-smi -ErrorAction SilentlyContinue)
$torchIndex = ''
if ($Cpu) {
  $torchIndex = 'https://download.pytorch.org/whl/cpu'
  Write-Host "  CPU wheels - asked for with -Cpu"
} elseif ($hasNvidia) {
  $torchIndex = 'https://download.pytorch.org/whl/cu128'
  Write-Host "  CUDA 12.8 wheels - nvidia-smi found on PATH"
} else {
  Fail "No NVIDIA GPU found: nvidia-smi is not on PATH. If this machine has a card, install its driver and run setup again. If it does not, run: .\setup.ps1 -Cpu"
}
# THE CACHE IS A KNOWN STALL (2026-12-07). A pip HTTP cache in a bad state hangs every download
# with no error and no progress - measured here at four minutes on an 11 kB package against a
# 5 GB cache, and 1.2 s with the cache out of the way. So -NoCache is a first-class way past it.
$cacheArgs = @()
if ($NoCache) { $cacheArgs = @('--no-cache-dir'); Write-Host "  pip cache skipped (-NoCache)" }
& $py -m pip install @cacheArgs torch==2.8.0 torchaudio==2.8.0 --index-url $torchIndex
if ($LASTEXITCODE -ne 0) { Fail "The torch install failed. If this machine has no NVIDIA GPU, run: .\setup.ps1 -Cpu. If a download stalled with no error, run: .\setup.ps1 -NoCache" 1 }

Write-Host "== the transcriber =="
& $py -m pip install @cacheArgs -r (Join-Path $root "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "The requirements install failed. If it stalled with no error, run: .\setup.ps1 -NoCache" }

Write-Host "== checks =="
& $py -m pip check
if ($LASTEXITCODE -ne 0) { Write-Host "  pip reported a dependency conflict above - send that output along." -ForegroundColor Yellow }
$verLine = & $py -c "from importlib.metadata import version; print('whisperx', version('whisperx'), '| torch', version('torch'), '| pyannote-audio', version('pyannote-audio'))"
Write-Host "  $verLine"

$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
if ($ff) { Write-Host "  ffmpeg: $($ff.Source)" } else { Write-Host "  ffmpeg: NOT FOUND - install it (winget install Gyan.FFmpeg), then open a new terminal." -ForegroundColor Yellow }

$tok = [Environment]::GetEnvironmentVariable('HF_TOKEN', 'User')
if ($tok) { Write-Host "  HF_TOKEN: set" } else { Write-Host "  HF_TOKEN: not set - see README step 3 (Hugging Face token)." -ForegroundColor Yellow }

Write-Host ""
Write-Host "Setup done. Next:"
Write-Host '  1. ffmpeg on PATH, if the check above said it is missing.'
Write-Host '  2. set HF_TOKEN once (README step 3).'
Write-Host '  3. .\run.ps1 -File "D:\sessions\session-12.mp4"'
