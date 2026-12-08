#!/usr/bin/env bash
# clean-audio.sh - one recording in, a listenable one out: measure it, hear a sample, fix the file.
#
# WHAT IT IS FOR. Recordings arrive unusable - the level far too low, a fan in the room, a mix that
# clips on one syllable - and the repair is a chain, not a fader. This runs a chain over a whole
# file and writes a copy beside it (or where you say). No ear required, and nothing uploaded.
#
# TWO PROFILES, and every number in them is a setting:
#
#   speech   (default)  highpass -> denoise -> gate -> compressor -> limiter -> loudness
#   natural             EQ -> compressor -> de-esser -> limiter -> loudness
#
# THREE MODES: analyze (measure, write nothing) · sample (first 90 s) · full (the whole file).
# NEEDS ffmpeg and ffprobe on PATH. Nothing else.
#
# EXIT CODES: 0 a report or a file was produced · 2 a usage or environment problem, said as a
# sentence · 1 is reserved for a failed self-test elsewhere in this tool.
set -euo pipefail

usage() {
  cat <<'EOF'
usage: ./clean-audio.sh <input> [options]

  --mode analyze|sample|full   default: analyze
  --profile speech|natural     default: speech
  --target LUFS                default: -14   (what YouTube normalises to)
  --ceiling dBTP               default: -1.5
  --lra LU                     default: 11
  --highpass Hz                default: 75
  --deess 0..1                 natural profile only, default: 0
  --thump "s,e;s,e"            natural profile only: windows for a low-end bump repair
  --linear                     natural profile only: static gain instead of compression
  --out PATH                   a folder or a file; default: beside the input

examples:
  ./clean-audio.sh session-12.mp4
  ./clean-audio.sh session-12.mp4 --mode sample
  ./clean-audio.sh session-12.mp4 --mode full --target -16
  ./clean-audio.sh take.wav --profile natural --deess 0.35
EOF
}

fail() { echo "clean-audio: $1" >&2; exit "${2:-2}"; }

[ $# -lt 1 ] && { usage; exit 2; }
IN=$1; shift

MODE=analyze; PROFILE=speech; TARGET=-14.0; CEILING=-1.5; LRA=11; HIGHPASS=75
DEESS=0; THUMP=""; LINEAR=0; OUT=""

while [ $# -gt 0 ]; do
  case "$1" in
    --mode)     MODE=${2:-}; shift 2 ;;
    --profile)  PROFILE=${2:-}; shift 2 ;;
    --target)   TARGET=${2:-}; shift 2 ;;
    --ceiling)  CEILING=${2:-}; shift 2 ;;
    --lra)      LRA=${2:-}; shift 2 ;;
    --highpass) HIGHPASS=${2:-}; shift 2 ;;
    --deess)    DEESS=${2:-}; shift 2 ;;
    --thump)    THUMP=${2:-}; shift 2 ;;
    --linear)   LINEAR=1; shift ;;
    --out)      OUT=${2:-}; shift 2 ;;
    -h|--help)  usage; exit 0 ;;
    *)          fail "unknown option: $1" 2 ;;
  esac
done

case "$MODE"    in analyze|sample|full) ;; *) fail "--mode must be analyze, sample or full" 2 ;; esac
case "$PROFILE" in speech|natural) ;;      *) fail "--profile must be speech or natural" 2 ;; esac

command -v ffmpeg  >/dev/null 2>&1 || fail "ffmpeg is not on your PATH. Install it (https://ffmpeg.org/download.html) and open a new shell." 2
command -v ffprobe >/dev/null 2>&1 || fail "ffprobe is not on your PATH - it ships beside ffmpeg, so install the full build." 2
[ -f "$IN" ] || fail "no such file: $IN" 2

BASE=$(basename "$IN"); BASE=${BASE%.*}
DIR=$(dirname "$IN")
IN=$(cd "$DIR" && pwd)/$(basename "$IN")
DIR=$(dirname "$IN")

if [ -n "$(ffprobe -v error -select_streams v:0 -show_entries stream=index -of csv=p=0 -- "$IN" 2>/dev/null)" ]; then
  HASVIDEO=1; EXT=.mp4
else
  HASVIDEO=0; EXT=.m4a
fi

OUT=${OUT%/}
if [ -z "$OUT" ]; then
  OUTDIR=$DIR; OUTFILE=$DIR/$BASE$EXT
else
  case "$(basename "$OUT")" in
    *.*) OUTFILE=$OUT; OUTDIR=$(dirname "$OUT") ;;   # a file name
    *)   OUTDIR=$OUT;   OUTFILE=$OUT/$BASE$EXT ;;    # a folder
  esac
fi

DEESSPART=""
if [ "$(awk -v d="$DEESS" 'BEGIN{print (d>0)}')" = "1" ]; then
  DEESSPART="deesser=i=$DEESS:m=0.5:f=0.5:s=o,"
fi

SPEECH="highpass=f=$HIGHPASS,afftdn=nr=12:nf=-40,agate=threshold=0.025:ratio=3:attack=15:release=220:range=0.08,acompressor=threshold=-18dB:ratio=3:attack=15:release=250"
NATURAL="highpass=f=70,bass=g=2.2:f=175:w=1.0,acompressor=threshold=-20dB:ratio=2:attack=20:release=300,${DEESSPART}treble=g=-2.5:f=7000:w=1.2,lowpass=f=15500"

if [ -n "$THUMP" ] && [ "$PROFILE" = "natural" ]; then
  THUMPPART=""
  IFS=';' read -ra SPANS <<< "$THUMP"
  for span in "${SPANS[@]}"; do
    s=${span%%,*}; e=${span##*,}
    if [ -n "$s" ] && [ -n "$e" ]; then
      THUMPPART="${THUMPPART}equalizer=f=60:t=q:w=1.4:g=-9:enable='between(t,$s,$e)',equalizer=f=100:t=q:w=1.4:g=-5:enable='between(t,$s,$e)',"
    fi
  done
  THUMPPART=${THUMPPART%,}
  [ -n "$THUMPPART" ] && NATURAL="$NATURAL,$THUMPPART"
fi

if [ "$PROFILE" = "speech" ]; then
  PRE=$SPEECH; LIMITER="alimiter=limit=-1.7dB:level=0:attack=5:release=60"
else
  PRE=$NATURAL; LIMITER="alimiter=limit=-2.5dB:level=0:attack=5:release=60"
fi

measure_gain() {
  local json gain
  json=$(ffmpeg -hide_banner -nostats -i "$IN" -af "loudnorm=I=${TARGET}:TP=${CEILING}:LRA=${LRA}:print_format=json" -f null - 2>&1 || true)
  echo "$json" | grep -o '"input_i"[^,]*' | sed 's/.*: *"//; s/"//'
}

if [ "$MODE" = "analyze" ]; then
  echo "== $BASE  (profile: $PROFILE) =="
  ffmpeg -hide_banner -nostats -i "$IN" -af volumedetect -f null - 2>&1 | grep -E 'mean_volume|max_volume' | sed 's/.*] */  /' || true
  I_IN=$(measure_gain)
  if [ -n "$I_IN" ]; then
    echo "  input loudness $I_IN LUFS"
    echo "  the chain would target $TARGET LUFS at $CEILING dBTP"
  fi
  echo ""
  echo "  nothing written - add --mode sample to listen, or --mode full to fix the file."
  exit 0
fi

if [ "$LINEAR" = "1" ]; then
  I_IN=$(measure_gain)
  GAIN=$(awk -v t="$TARGET" -v i="$I_IN" 'BEGIN{printf "%.2f", t - i}')
  echo "  linear: measured $I_IN LUFS, moving by $GAIN dB"
  CHAIN="volume=${GAIN}dB,$LIMITER"
else
  CHAIN="$PRE,loudnorm=I=${TARGET}:TP=${CEILING}:LRA=${LRA},$LIMITER"
fi

if [ "$HASVIDEO" = "1" ]; then
  CODEC=(-c:v copy -c:a aac -b:a 192k -movflags +faststart)
else
  CODEC=(-c:a aac -b:a 192k -movflags +faststart)
fi

TARGS=(-hide_banner -y)
[ "$MODE" = "sample" ] && { TARGS+=(-t 90); OUTFILE="${OUTFILE%.*}$EXT"; OUTFILE="${OUTDIR}/${BASE} - sample${EXT}"; }
TARGS+=(-i "$IN" "${CODEC[@]}" -af "$CHAIN" "$OUTFILE")

[ -d "$OUTDIR" ] || mkdir -p "$OUTDIR"
ffmpeg "${TARGS[@]}" 2>&1 | tail -4 || true
[ -f "$OUTFILE" ] || fail "the render produced no file - run it again with --mode analyze and read the measurement." 2

SIZE=$(awk -v b="$(wc -c < "$OUTFILE")" 'BEGIN{printf "%.1f", b/1048576}')
LABEL=cleaned; [ "$MODE" = "sample" ] && LABEL=sample
echo "$LABEL -> $OUTFILE  ($SIZE MB)"
echo "  listen to it before you commit: a chain that fixes a room can flatten a performance."
exit 0
