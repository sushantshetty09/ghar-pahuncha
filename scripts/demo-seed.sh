#!/usr/bin/env bash
# Demo seed (see backend/demo.py). Start the API in demo mode first:
#   DEMO_FOG_OVERRIDE=dense DEMO_TIME_SCALE=20 scripts/dev-api-fast.sh --memory
# Extra arguments are passed through, e.g. scripts/demo-run.sh --step
set -euo pipefail
cd "$(dirname "$0")/../backend"
PY=.venv/bin/python; [ -x "$PY" ] || PY=.venv/Scripts/python
[ -x "$PY" ] || PY=python3
exec "$PY" demo.py seed "$@"
