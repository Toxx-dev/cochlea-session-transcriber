#!/usr/bin/env bash
# run.sh - transcribe one recording.
#
#   ./run.sh /path/to/session-12.mp4
#   ./run.sh /path/to/session-12.mp4 /path/to/out
#
# Any further arguments go straight to pipeline/transcribe.py.
set -euo pipefail
cd "$(dirname "$0")"

if [ $# -lt 1 ]; then
  echo "usage: ./run.sh <recording> [out dir] [extra flags]"
  exit 2
fi

FILE=$1
OUT=${2:-out}
exec ./.venv/bin/python pipeline/transcribe.py --file "$FILE" --out "$OUT" "${@:3}"
