# One-command setup. Safe to run again.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed." } }

if (-not (Test-Path ".venv")) { python -m venv .venv; Assert-Ok "Creating the virtual environment" }
# keep the download cache inside the project folder
$env:PIP_CACHE_DIR = Join-Path (Get-Location) ".cache\pip"
.\.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.lock
Assert-Ok "Installing libraries"
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
if (Test-Path ".git") { git config core.hooksPath .githooks; Assert-Ok "Turning on the secret scan hooks" }
.\.venv\Scripts\python.exe scripts\init_db.py
Assert-Ok "Creating the databases"
.\.venv\Scripts\python.exe scripts\seed.py
Assert-Ok "Building the sample data"
Write-Host "Setup done."
