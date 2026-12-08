#!/usr/bin/env bash
# spectrogram.sh - the eye pass: one picture of the sound, and the numbers that go with it.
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
# NEEDS ffmpeg and ffprobe on PATH. Nothing else.
#
# EXIT CODES: 0 a picture or a report was produced · 2 a usage or environment problem, said as a
# sentence · 1 is reserved for a failed self-test elsewhere in this tool.
set -euo pipefail

usage() {
  cat <<'EOF'
usage: ./spectrogram.sh <input> [options]

  --out PATH        where the PNG lands; default: <input>.spectrogram.png beside it
  --scale log|lin|sqrt|cbrt   default: log  (log is what you want for a mix)
  --width N         default: 1400
  --height N        default: 600
  --numbers-only    skip the picture, print the measurement

examples:
  ./spectrogram.sh mix.wav
  ./spectrogram.sh session-12.mp4 --out diag/session-12.png
  ./spectrogram.sh mix.wav --numbers-only
EOF
}

fail() { echo "spectrogram: $1" >&2; exit 2; }

[ $# -lt 1 ] && { usage; exit 2; }
IN=$1; shift

OUT=""; SCALE=log; WIDTH=1400; HEIGHT=600; PICTURE=1

while [ $# -gt 0 ]; do
  case "$1" in
    --out)          OUT=${2:-}; shift 2 ;;
    --scale)        SCALE=${2:-}; shift 2 ;;
    --width)        WIDTH=${2:-}; shift 2 ;;
    --height)       HEIGHT=${2:-}; shift 2 ;;
    --numbers-only) PICTURE=0; shift ;;
    -h|--help)      usage; exit 0 ;;
    *)              fail "unknown option: $1" ;;
  esac
done

case "$SCALE" in log|lin|sqrt|cbrt) ;; *) fail "--scale must be log, lin, sqrt or cbrt" ;; esac

command -v ffmpeg  >/dev/null 2>&1 || fail "ffmpeg is not on your PATH. Install it (https://ffmpeg.org/download.html) and open a new shell."
command -v ffprobe >/dev/null 2>&1 || fail "ffprobe is not on your PATH - it ships beside ffmpeg, so install the full build."
[ -f "$IN" ] || fail "no such file: $IN"

DIR=$(cd "$(dirname "$IN")" && pwd)
BASE=$(basename "$IN"); BASE=${BASE%.*}
IN=$DIR/$(basename "$IN")
[ -n "$OUT" ] || OUT="$DIR/$BASE.spectrogram.png"
OUTDIR=$(dirname "$OUT")
[ -d "$OUTDIR" ] || mkdir -p "$OUTDIR"

DUR=$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 -- "$IN" 2>/dev/null || echo 0)

if [ "$PICTURE" = "1" ]; then
  ffmpeg -hide_banner -loglevel error -y -i "$IN" \
    -filter_complex "[0:a]showspectrumpic=s=${WIDTH}x${HEIGHT}:legend=1:scale=$SCALE:color=intensity[spec]" \
    -map "[spec]" -frames:v 1 "$OUT" || true
  [ -f "$OUT" ] || fail "the render produced no picture - run with --numbers-only to get the numbers alone."
fi

RAW=$(ffmpeg -hide_banner -nostats -vn -i "$IN" -af "ebur128=peak=true" -f null - 2>&1 || true)
I=$(echo "$RAW"  | grep -E '^ +I:'    | tail -1 | awk '{print $2}')
LRA=$(echo "$RAW"| grep -E '^ +LRA:'  | tail -1 | awk '{print $2}')
PEAK=$(echo "$RAW"| grep -E '^ +Peak:' | tail -1 | awk '{print $2}')
[ -n "$I" ] || fail "could not measure the file - is there an audio stream in it?"

MINS=$(awk -v d="$DUR" 'BEGIN{printf "%d", d/60}')
SECS=$(awk -v d="$DUR" 'BEGIN{printf "%02d", d%60}')

echo "== $(basename "$IN")  (${MINS}:${SECS})  =="
echo "  loudness   $I LUFS   (streaming normalises to -14, broadcast -23)"
echo "  range      $LRA LU     (4 is squeezed, 8-12 is a natural mix, 15+ the quiet parts vanish)"
echo "  true peak  $PEAK dBTP   (leave room: -1.5 for streaming, -2 for anything that will be re-encoded)"
[ "$PICTURE" = "1" ] && echo "  picture    $OUT"
exit 0
