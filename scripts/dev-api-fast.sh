#!/usr/bin/env bash
# Fast dev runner: real Lambda handlers behind a tiny HTTP server on :3000.
#   scripts/dev-api-fast.sh            # DynamoDB on LocalStack (DYNAMODB_ENDPOINT, default http://localhost:4566)
#   scripts/dev-api-fast.sh --memory   # in-memory DynamoDB, no Docker needed
set -euo pipefail
cd "$(dirname "$0")/../backend"
PY=.venv/bin/python; [ -x "$PY" ] || PY=.venv/Scripts/python
[ -x "$PY" ] || PY=python3
exec "$PY" local_server.py --port 3000 "$@"
