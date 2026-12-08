# spectrogram.ps1 - the eye pass: one picture of the sound, and the numbers that go with it.
#
# WHAT IT IS FOR. Your ears say "it sounds thin" or "it is squashed" and you want to see why before
# you touch a fader. This renders the whole file as a frequency-over-time picture and prints the
# three numbers that describe the mix: integrated loudness, loudness range, and true peak. Read the
# picture for shape, the numbers for level, and change one thing at a time.
#
# HOW TO READ IT - the short version (docs/READING.md has the long one):
#   · a bright band low down that never stops        = rumble or a boom the highpass should take
#   · a dark top half with nothing in it             = dull: no air above ~8 kHz
#   · vertical stripes across everything             = clicks, clipping or a bad stitch
#   · everything at one brightness, top to bottom    = over-compressed, no dynamics left
#   · loudness range under ~4 LU                     = squeezed; over ~15 LU, the quiet parts vanish
#
# NEEDS ffmpeg and ffprobe on PATH. Nothing else - no Python, no models, no account.
#
# EXAMPLES
#   .\spectrogram.ps1 -In mix.wav
#   .\spectrogram.ps1 -In session-12.mp4 -Out diag\session-12.png
#   .\spectrogram.ps1 -In mix.wav -Scale lin -Width 1800
#   .\spectrogram.ps1 -In mix.wav -NoPicture          # the numbers only
#
# EXIT CODES: 0 a picture or a report was produced · 2 a usage or environment problem, said as a
# sentence · 1 is reserved for a failed self-test elsewhere in this tool.

param(
  [Parameter(Mandatory = $true)][string]$In,
  [string]$Out = '',
  [ValidateSet('log', 'lin', 'sqrt', 'cbrt')][string]$Scale = 'log',
  [int]$Width = 1400,
  [int]$Height = 600,
  [switch]$NoPicture
)

$ErrorActionPreference = 'Stop'

function Fail($message) {
  Write-Host "spectrogram: $message" -ForegroundColor Red
  exit 2
}

$ff = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
if (-not $ff) { Fail "ffmpeg is not on your PATH. Install it (https://ffmpeg.org/download.html) and open a new shell." }
$ffprobe = (Get-Command ffprobe -ErrorAction SilentlyContinue).Source
if (-not $ffprobe) { Fail "ffprobe is not on your PATH - it ships beside ffmpeg, so install the full build." }

if (-not (Test-Path -LiteralPath $In)) { Fail "no such file: $In" }
$In = (Resolve-Path -LiteralPath $In).Path
$base = [IO.Path]::GetFileNameWithoutExtension($In)

if ($Out -eq '') { $Out = Join-Path (Split-Path -Parent $In) ($base + '.spectrogram.png') }
$outDir = Split-Path -Parent $Out
if ($outDir -and -not (Test-Path -LiteralPath $outDir)) { New-Item -ItemType Directory -Force -Path $outDir | Out-Null }

# ── the numbers ──────────────────────────────────────────────────────────────────────────────────
$dur = (& $ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 -- "$In") 2>$null
$raw = (& $ff -hide_banner -nostats -vn -i "$In" -af "ebur128=peak=true" -f null -) 2>&1 | Out-String
$i = (([regex]::Matches($raw, '(?m)^\s+I:\s+(-?[\d.]+)\s+LUFS') | Select-Object -Last 1).Groups[1].Value)
$lra = (([regex]::Matches($raw, '(?m)^\s+LRA:\s+(-?[\d.]+)\s+LU') | Select-Object -Last 1).Groups[1].Value)
$peak = (([regex]::Matches($raw, '(?m)^\s+Peak:\s+(-?[\d.]+)\s+dBFS') | Select-Object -Last 1).Groups[1].Value)
if ($i -eq '') { Fail "could not measure the file - is there an audio stream in it?" }

# ── the picture ──────────────────────────────────────────────────────────────────────────────────
if (-not $NoPicture) {
  & $ff -hide_banner -loglevel error -y -i "$In" -filter_complex "[0:a]showspectrumpic=s=${Width}x${Height}:legend=1:scale=${Scale}:color=intensity[spec]" -map "[spec]" -frames:v 1 "$Out" 2>&1 | Write-Host
  if (-not (Test-Path -LiteralPath $Out)) { Fail "the render produced no picture - run with -NoPicture to get the numbers alone." }
}

# ── the report ───────────────────────────────────────────────────────────────────────────────────
$secs = 0.0
[void][double]::TryParse($dur, [ref]$secs)
$mins = [math]::Floor($secs / 60)
Write-Output ("== {0}  ({1}:{2:00})  ==" -f [IO.Path]::GetFileName($In), $mins, ($secs - $mins * 60))
Write-Output ("  loudness   {0} LUFS   (streaming normalises to -14, broadcast -23)" -f $i)
Write-Output ("  range      {0} LU     (4 is squeezed, 8-12 is a natural mix, 15+ the quiet parts vanish)" -f $lra)
Write-Output ("  true peak  {0} dBTP   (leave room: -1.5 for streaming, -2 for anything that will be re-encoded)" -f $peak)
if (-not $NoPicture) { Write-Output ("  picture    {0}" -f $Out) }
exit 0
