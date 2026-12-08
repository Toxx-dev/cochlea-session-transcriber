#!/usr/bin/env bash
# selftest.sh - prove the plumbing before a real session.
#
#   ./selftest.sh
#
# It checks the imports, runs the two internal selftests, and renders a small
# synthetic transcript from example/. It needs no models and no GPU.
# Ends with "selftest: PASS" or names the step that failed.
set -euo pipefail
cd "$(dirname "$0")"

PY=./.venv/bin/python
if [ ! -x "$PY" ]; then
  echo "No .venv yet - run ./setup.sh first."
  exit 2
fi

echo "== imports =="
"$PY" -c "from importlib.metadata import version; print('whisperx', version('whisperx'), '| torch', version('torch'), '| pyannote-audio', version('pyannote-audio'))"

echo "== the caption guard =="
"$PY" pipeline/caption_guard.py --selftest

echo "== the segmenter =="
"$PY" pipeline/segmentation.py --selftest

echo "== the example =="
mkdir -p example/out
"$PY" pipeline/label_transcript.py --json example/transcript.v3.json --mapping example/mapping.json --out example/out/reading.md --styled --source "example.mp4" --html --processed "2026-12-08 00:00"
"$PY" pipeline/full-transcript.py --json example/transcript.v3.json --mapping example/mapping.json --out example/out/full-transcript.md --source "example.mp4"
"$PY" pipeline/summary.py --run example

for f in example/out/reading.md example/out/reading.html example/out/full-transcript.md example/summary-sheet.md; do
  [ -f "$f" ] || { echo "missing $f"; exit 1; }
done

# ── the other two jobs: the fixer and the eye ──────────────────────────────────
# The half that proves the settings are real: a tone is built, run through the chain at a named
# target, then measured independently. If the knob did nothing, the number says so.
echo "== the fixer and the eye =="
PROBE=example/_probe
mkdir -p "$PROBE"
TONE=$PROBE/tone.wav
if [ ! -f "$TONE" ]; then
  ffmpeg -hide_banner -loglevel error -y \
    -f lavfi -i "sine=frequency=220:duration=1.5" \
    -f lavfi -i "sine=frequency=1320:duration=1.5" \
    -filter_complex "[0][1]concat=n=2:v=0:a=1,volume=-12dB" -ar 16000 -ac 1 "$TONE" \
    || { echo "could not build the test tone - is ffmpeg on your PATH?"; exit 1; }
fi

./spectrogram.sh "$TONE" --out "$PROBE/tone.spectrogram.png" > /dev/null \
  || { echo "the spectrogram failed"; exit 1; }
[ -f "$PROBE/tone.spectrogram.png" ] || { echo "the spectrogram wrote no picture"; exit 1; }
BEFORE=$(./spectrogram.sh "$TONE" --numbers-only | grep -E '^  loudness' | awk '{print $2}')
HOLDS=$(awk -v b="${BEFORE:-0}" 'BEGIN { print (b <= -22) ? "ok" : "loud" }')
[ "$HOLDS" = "ok" ] || { echo "the test tone is too loud to prove a lift: it measured ${BEFORE:-nothing} LUFS"; exit 1; }

./clean-audio.sh "$TONE" --mode full --target -14 --ceiling -2 --out "$PROBE" > /dev/null \
  || { echo "clean-audio failed"; exit 1; }
[ -f "$PROBE/tone.m4a" ] || { echo "clean-audio wrote no file"; exit 1; }

AFTER=$(./spectrogram.sh "$PROBE/tone.m4a" --numbers-only | grep -E '^  loudness' | awk '{print $2}')
HOLDS=$(awk -v m="${AFTER:-0}" 'BEGIN { d = m + 14; if (d < 0) d = -d; print (d <= 1.5) ? "ok" : "bad" }')
if [ "$HOLDS" != "ok" ]; then
  echo "the target did not hold: asked -14 LUFS, measured ${AFTER:-nothing} - the settings are not reaching the chain"
  exit 1
fi
echo "  tone: $BEFORE LUFS in, $AFTER out (target -14)  ·  a picture and a fixed file were written"

echo ""
echo "selftest: PASS - the tool works. The example is in example/out/."
