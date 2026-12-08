#!/usr/bin/env bash
# name-voices.sh - put names on the voices in a finished run.
#
#   ./name-voices.sh out/session-12
#   ./name-voices.sh out/session-12 registry.json     # also add the session to the registry
set -euo pipefail
cd "$(dirname "$0")"

if [ $# -lt 1 ]; then
  echo "usage: ./name-voices.sh <run folder> [registry.json]"
  exit 1
fi

RUN=$1
if [ $# -ge 2 ]; then
  exec ./.venv/bin/python pipeline/name-voices.py --run "$RUN" --build "$2"
fi
exec ./.venv/bin/python pipeline/name-voices.py --run "$RUN"
