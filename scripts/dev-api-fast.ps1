# Fast dev runner: real Lambda handlers behind a tiny HTTP server on :3000.
#   scripts\dev-api-fast.ps1            # DynamoDB on LocalStack (DYNAMODB_ENDPOINT, default http://localhost:4566)
#   scripts\dev-api-fast.ps1 -Memory    # in-memory DynamoDB, no Docker needed
param([switch]$Memory)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\backend")
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
$extra = @()
if ($Memory) { $extra += "--memory" }
& $py local_server.py --port 3000 @extra
exit $LASTEXITCODE
