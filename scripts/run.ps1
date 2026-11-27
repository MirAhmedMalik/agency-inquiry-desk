Set-Location (Split-Path $PSScriptRoot -Parent)
.\.venv\Scripts\python.exe scripts\run_demo.py
exit $LASTEXITCODE
