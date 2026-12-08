#!/usr/bin/env bash
# setup.sh - build the transcriber's virtual environment and install its packages.
#
#   ./setup.sh            # NVIDIA GPU (CUDA 12.8 wheels)
#   ./setup.sh --cpu      # no NVIDIA GPU: CPU wheels (works, but slowly)
#   ./setup.sh --no-cache # if a download stalls with no error: skip pip's cache
#
# Python 3.12 is required. If `python3.12` is not on PATH, set PYTHON=/path/to/python3.12
set -euo pipefail
cd "$(dirname "$0")"

CPU=""
CACHE=""
for a in "$@"; do
  case "$a" in
    --cpu) CPU=1 ;;
    --no-cache) CACHE="--no-cache-dir" ;;
    *) echo "unknown option: $a (use --cpu or --no-cache)"; exit 2 ;;
  esac
done

PY=${PYTHON:-python3.12}
command -v "$PY" >/dev/null 2>&1 || {
  echo "python3.12 not found. Install Python 3.12, or set PYTHON=/path/to/python3.12"
  exit 2
}

echo "== python =="
"$PY" -c 'import sys; print(sys.executable, "%d.%d" % sys.version_info[:2])'

echo "== venv =="
"$PY" -m venv .venv

echo "== torch =="
# THE CACHE IS A KNOWN STALL (2026-12-07): a pip HTTP cache in a bad state hangs every download
# with no error and no progress. --no-cache is the way past it; see docs/TROUBLESHOOTING.md.
if [ -n "$CACHE" ]; then echo "  pip cache skipped (--no-cache)"; fi
if [ -n "$CPU" ]; then
  echo "  CPU wheels (no CUDA)"
  ./.venv/bin/python -m pip install $CACHE torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cpu
else
  echo "  CUDA 12.8 wheels"
  ./.venv/bin/python -m pip install $CACHE torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128
fi

echo "== the transcriber =="
./.venv/bin/python -m pip install $CACHE -r requirements.txt

echo "== checks =="
./.venv/bin/python -m pip check || echo "  pip reported a dependency conflict above - send that output along."
./.venv/bin/python - <<'PY'
from importlib.metadata import version
print("whisperx", version("whisperx"), "| torch", version("torch"), "| pyannote-audio", version("pyannote-audio"))
PY

if command -v ffmpeg >/dev/null 2>&1; then
  echo "  ffmpeg: $(command -v ffmpeg)"
else
  echo "  ffmpeg: NOT FOUND - install it (Debian/Ubuntu: sudo apt install ffmpeg)"
fi
if [ -n "${HF_TOKEN:-}" ]; then echo "  HF_TOKEN: set"; else echo "  HF_TOKEN: not set - see README step 3"; fi

echo ""
echo "Setup done. Next: ./run.sh /path/to/session.mp4"
