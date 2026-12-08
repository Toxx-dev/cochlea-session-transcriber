#!/usr/bin/env bash
# summary.sh - build the summary scaffold for a finished run.
#
#   ./summary.sh out/session-12
set -euo pipefail
cd "$(dirname "$0")"

if [ $# -lt 1 ]; then
  echo "usage: ./summary.sh <run folder>"
  exit 1
fi
exec ./.venv/bin/python pipeline/summary.py --run "$1"
