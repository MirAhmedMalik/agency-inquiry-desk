# Free tests and the secret scan. No keys, no cost.
Set-Location (Split-Path $PSScriptRoot -Parent)
.\.venv\Scripts\python.exe -m pytest -q --tb=short
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe scripts\secret_scan.py
exit $LASTEXITCODE
