Set-Location (Split-Path $PSScriptRoot -Parent)
.\.venv\Scripts\python.exe scripts\status.py
exit $LASTEXITCODE
