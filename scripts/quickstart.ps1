# LIVO Nexus Reborn quickstart (Windows PowerShell). Creates .venv, installs pinned dependencies, starts the studio.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path .\.venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
$seed = @()
if (-not (Test-Path .\native-workspace\studio.rl)) { $seed = @('--seed') }
Write-Host 'Open http://127.0.0.1:8765 in your browser. Press Ctrl+C to stop.'
.\.venv\Scripts\python.exe -m nexus.studio --mode relate --workspace .\native-workspace @seed --port 8765
