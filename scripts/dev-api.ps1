# Official path: build with SAM in the Lambda Python 3.12 container and run the API with
# `sam local start-api` on :3000, against LocalStack. Needs Docker running and LocalStack:
#   docker run -d -p 4566:4566 localstack/localstack
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\backend")
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
& $py local_tables.py --endpoint http://localhost:4566
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
sam build --use-container
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
sam local start-api --port 3000 --parameter-overrides DynamoDbEndpoint=http://host.docker.internal:4566
exit $LASTEXITCODE
