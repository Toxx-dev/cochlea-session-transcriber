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
"$PY" pipeline/label_transcript.py --json example/transcript.v3.json --mapping example/mapping.json --out example/out/reading.md --styled --source "example.mp4" --html
"$PY" pipeline/full-transcript.py --json example/transcript.v3.json --mapping example/mapping.json --out example/out/full-transcript.md --source "example.mp4"
"$PY" pipeline/summary.py --run example

for f in example/out/reading.md example/out/reading.html example/out/full-transcript.md example/summary-sheet.md; do
  [ -f "$f" ] || { echo "missing $f"; exit 1; }
done

echo ""
echo "selftest: PASS - the tool works. The example is in example/out/."
