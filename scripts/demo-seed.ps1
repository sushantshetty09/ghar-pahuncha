# Demo seed (see backend/demo.py). Start the API in demo mode first:
#   $env:DEMO_FOG_OVERRIDE="dense"; $env:DEMO_TIME_SCALE="20"; scripts\dev-api-fast.ps1 -Memory
# Extra arguments are passed through, e.g. scripts\demo-run.ps1 --step
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\backend")
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
& $py demo.py seed @args
exit $LASTEXITCODE
