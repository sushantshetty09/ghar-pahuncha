# Smoke test any running API (fast runner, sam local, or deployed).
#   scripts\smoke-test.ps1                       # http://localhost:3000
#   scripts\smoke-test.ps1 https://abc.execute-api.ap-south-1.amazonaws.com
param([string]$BaseUrl = "http://localhost:3000")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\backend")
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
& $py smoke_test.py --base-url $BaseUrl
exit $LASTEXITCODE
