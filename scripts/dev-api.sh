#!/usr/bin/env bash
# Official path: build with SAM in the Lambda Python 3.12 container and run the API with
# `sam local start-api` on :3000, against LocalStack. Needs Docker running and LocalStack:
#   docker run -d -p 4566:4566 localstack/localstack
set -euo pipefail
cd "$(dirname "$0")/../backend"
PY=.venv/bin/python; [ -x "$PY" ] || PY=.venv/Scripts/python
[ -x "$PY" ] || PY=python3
"$PY" local_tables.py --endpoint http://localhost:4566
sam build --use-container
exec sam local start-api --port 3000 \
  --parameter-overrides DynamoDbEndpoint=http://host.docker.internal:4566
