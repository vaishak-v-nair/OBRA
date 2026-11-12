$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
Set-Location (Split-Path $PSScriptRoot -Parent)
# Exactly one independent attempt per invocation. Never retries a request or test.
& uv run --directory apps/api python -m scripts.browser_transport_verification
exit $LASTEXITCODE
