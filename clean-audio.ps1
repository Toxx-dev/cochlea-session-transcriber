# clean-audio.ps1 - one recording in, a listenable one out: measure it, hear a sample, fix the file.
#
# WHAT IT IS FOR. Recordings arrive unusable - the level far too low, a fan in the room, a mix that
# clips on one syllable - and the repair is a chain, not a fader. This runs a chain over a whole
# file and writes a copy beside it (or where you say). No ear required, and nothing uploaded.
#
# TWO PROFILES, and every number in them is a setting:
#
#   speech   (default)  highpass -> denoise -> gate -> compressor -> limiter -> loudness
#                       a voice recorded on a phone, a headset, or in a room that is not a studio.
#   natural             EQ -> compressor -> de-esser -> limiter -> loudness
#                       a voice or an instrument that is already clean but sits wrong.
#
# THREE MODES:
#   analyze  measure the input and print what the chain would target. Writes nothing.
#   sample   the first 90 seconds through the chain, so you can listen before committing to it.
#   full     the whole file.
#
# NEEDS ffmpeg and ffprobe on PATH. Nothing else - no Python, no models, no account.
#
# EXAMPLES
#   .\clean-audio.ps1 -In session-12.mp4                      # measure it
#   .\clean-audio.ps1 -In session-12.mp4 -Mode sample         # 90 seconds, to listen
#   .\clean-audio.ps1 -In session-12.mp4 -Mode full
#   .\clean-audio.ps1 -In session-12.mp4 -Mode full -Target -16 -Ceiling -2
#   .\clean-audio.ps1 -In take.wav -Profile natural -Deess 0.35
#   .\clean-audio.ps1 -In take.wav -Profile natural -Thump "12.4,12.9;48.1,48.6"
#
# EXIT CODES: 0 a report or a file was produced · 2 a usage or environment problem, said as a
# sentence · 1 is reserved for a failed self-test elsewhere in this tool.

param(
  [Parameter(Mandatory = $true)][string]$In,
  [ValidateSet('analyze', 'sample', 'full')][string]$Mode = 'analyze',
  [ValidateSet('speech', 'natural')][string]$Profile = 'speech',
  [double]$Target = -14.0,     # integrated loudness: -14 is what YouTube normalises to, -16 suits speech
  [double]$Ceiling = -1.5,     # true peak: leave headroom, -1.5 dBTP is the safe default
  [double]$Lra = 11,           # loudness range: lower squeezes the dynamics, higher lets them breathe
  [double]$Highpass = 75,      # rumble below this is not speech; a deep voice may want 60-70
  [double]$Deess = 0,          # natural profile only: 0-1, start at 0.3 when sibilance bites
  [string]$Thump = '',         # natural profile only: "s,e;s,e" windows for a low-end bump repair
  [switch]$Linear,             # natural profile only: static gain instead of compression
  [string]$Out = ''            # a folder, or a file path; default is beside the input
)

$ErrorActionPreference = 'Stop'

function Fail($message, $code) {
  Write-Host "clean-audio: $message" -ForegroundColor Red
  exit $code
}

# ── the tools ────────────────────────────────────────────────────────────────────────────────────
$ff = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
if (-not $ff) { Fail "ffmpeg is not on your PATH. Install it (https://ffmpeg.org/download.html) and open a new shell." 2 }
$ffprobe = (Get-Command ffprobe -ErrorAction SilentlyContinue).Source
if (-not $ffprobe) { Fail "ffprobe is not on your PATH - it ships beside ffmpeg, so install the full build." 2 }

if (-not (Test-Path -LiteralPath $In)) { Fail "no such file: $In" 2 }
$In = (Resolve-Path -LiteralPath $In).Path
$base = [IO.Path]::GetFileNameWithoutExtension($In)

# ── where it lands ───────────────────────────────────────────────────────────────────────────────
$vstream = (& $ffprobe -v error -select_streams v:0 -show_entries stream=index -of csv=p=0 -- "$In") 2>$null
$hasVideo = -not [string]::IsNullOrWhiteSpace(($vstream | Out-String))
$ext = if ($hasVideo) { '.mp4' } else { '.m4a' }

if ($Out -eq '') {
  $outDir = Split-Path -Parent $In
} elseif ($Out.EndsWith('\') -or $Out.EndsWith('/') -or -not [IO.Path]::HasExtension($Out) -or (Test-Path -LiteralPath $Out -PathType Container)) {
  $outDir = $Out
} else {
  $outFile = $Out
}
if ($outDir) {
  if (-not (Test-Path -LiteralPath $outDir)) { New-Item -ItemType Directory -Force -Path $outDir | Out-Null }
  $outFile = Join-Path $outDir ($base + $ext)
}

# ── the chains ───────────────────────────────────────────────────────────────────────────────────
# speech: the house chain. afftdn is ffmpeg's own noise floor estimate; the gate kills room between
# turns; loudnorm does the level. alimiter runs AFTER loudnorm on purpose, and level=0 means no
# auto-makeup - alimiter boosts to 0 dB by default, which would undo the ceiling.
$speechPre = "highpass=f=$Highpass,afftdn=nr=12:nf=-40,agate=threshold=0.025:ratio=3:attack=15:release=220:range=0.08,acompressor=threshold=-18dB:ratio=3:attack=15:release=250"

# natural: gentle EQ, a soft compressor, an optional de-esser, then the same loudness finish.
$deessPart = ''
if ($Deess -gt 0) { $deessPart = "deesser=i=$Deess:m=0.5:f=0.5:s=o," }
$naturalPre = "highpass=f=70,bass=g=2.2:f=175:w=1.0,acompressor=threshold=-20dB:ratio=2:attack=20:release=300," + $deessPart + "treble=g=-2.5:f=7000:w=1.2,lowpass=f=15500"

# a thump repair is two narrow notches, enabled only inside the window you name: s,e in seconds.
if ($Thump -ne '' -and $Profile -eq 'natural') {
  $thumpPart = ''
  foreach ($span in ($Thump -split ';')) {
    $p = $span -split ','
    if ($p.Count -eq 2) {
      $thumpPart += "equalizer=f=60:t=q:w=1.4:g=-9:enable='between(t," + $p[0] + "," + $p[1] + ")',equalizer=f=100:t=q:w=1.4:g=-5:enable='between(t," + $p[0] + "," + $p[1] + ")',"
    }
  }
  $naturalPre = $naturalPre + ',' + $thumpPart.TrimEnd(',')
}

$limiter = if ($Profile -eq 'speech') { 'alimiter=limit=-1.7dB:level=0:attack=5:release=60' } else { 'alimiter=limit=-2.5dB:level=0:attack=5:release=60' }
$pre = if ($Profile -eq 'speech') { $speechPre } else { $naturalPre }

# ── analyze ─────────────────────────────────────────────────────────────────────────────────────
if ($Mode -eq 'analyze') {
  Write-Host "== $([IO.Path]::GetFileName($In))  (profile: $Profile) =="
  $vol = & $ff -hide_banner -nostats -i "$In" -af "volumedetect" -f null - 2>&1 | Select-String -Pattern 'mean_volume|max_volume'
  if ($vol) { $vol | ForEach-Object { Write-Host ("  " + ($_.Line -replace '.*\]\s*', '')) } }
  $ln = & $ff -hide_banner -nostats -i "$In" -af "loudnorm=I=${Target}:TP=${Ceiling}:LRA=${Lra}:print_format=json" -f null - 2>&1 | Out-String
  $i = ([regex]::Match($ln, '"input_i"\s*:\s*"(-?[\d.]+)"')).Groups[1].Value
  $tp = ([regex]::Match($ln, '"input_tp"\s*:\s*"(-?[\d.]+)"')).Groups[1].Value
  $lra = ([regex]::Match($ln, '"input_lra"\s*:\s*"(-?[\d.]+)"')).Groups[1].Value
  if ($i -ne '') {
    Write-Host ("  input loudness {0} LUFS  ·  true peak {1} dBTP  ·  range {2} LU" -f $i, $tp, $lra)
    Write-Host ("  the chain would target {0} LUFS at {1} dBTP" -f $Target, $Ceiling)
  }
  Write-Host ""
  Write-Host "  nothing written - add -Mode sample to listen, or -Mode full to fix the file."
  exit 0
}

# ── render ──────────────────────────────────────────────────────────────────────────────────────
$limitSecs = if ($Mode -eq 'sample') { '90' } else { '' }
$chain = ''
if ($Linear) {
  # static gain: measure once, move the whole file by the difference, then limit. No compression.
  $ln = & $ff -hide_banner -nostats -i "$In" -af "loudnorm=I=${Target}:TP=${Ceiling}:LRA=${Lra}:print_format=json" -f null - 2>&1 | Out-String
  $i = [double](([regex]::Match($ln, '"input_i"\s*:\s*"(-?[\d.]+)"')).Groups[1].Value)
  if ($i -le -70) { Fail "the file is silent or unmeasurably quiet - there is nothing to lift." 2 }
  $gain = [math]::Round($Target - $i, 2)
  Write-Host "  linear: measured $i LUFS, moving by $gain dB"
  $chain = "volume=${gain}dB," + $limiter
} else {
  $chain = "$pre,loudnorm=I=${Target}:TP=${Ceiling}:LRA=${Lra},$limiter"
}

$codec = if ($hasVideo) { @('-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart') } else { @('-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart') }
if ($Mode -eq 'sample') { $outFile = Join-Path (Split-Path -Parent $outFile) ($base + ' - sample' + $ext) }

$ffargs = @('-hide_banner', '-y')
if ($limitSecs -ne '') { $ffargs += @('-t', $limitSecs) }
$ffargs += @('-i', "$In")
$ffargs += $codec
$ffargs += @('-af', $chain, "$outFile")

& $ff @ffargs 2>&1 | Select-Object -Last 4 | Write-Host
if (-not (Test-Path -LiteralPath $outFile)) { Fail "the render produced no file - run it again with -Mode analyze and read the measurement." 2 }

$size = [math]::Round((Get-Item -LiteralPath $outFile).Length / 1MB, 1)
$label = if ($Mode -eq 'sample') { 'SAMPLE' } else { 'CLEANED' }
Write-Host ("{0} -> {1}  ({2} MB)" -f $label, $outFile, $size)
Write-Host "  listen to it before you commit: a chain that fixes a room can flatten a performance."
exit 0
