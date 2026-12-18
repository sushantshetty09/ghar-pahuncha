#!/usr/bin/env bash
# Smoke test any running API (fast runner, sam local, or deployed).
#   scripts/smoke-test.sh                       # http://127.0.0.1:3000
#   scripts/smoke-test.sh https://abc.execute-api.ap-south-1.amazonaws.com
set -euo pipefail
cd "$(dirname "$0")/../backend"
PY=.venv/bin/python; [ -x "$PY" ] || PY=.venv/Scripts/python
[ -x "$PY" ] || PY=python3
exec "$PY" smoke_test.py --base-url "${1:-http://127.0.0.1:3000}"
