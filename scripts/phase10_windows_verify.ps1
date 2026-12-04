# From an extracted fresh Phase 10 candidate; no publication or overwrite.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (Test-Path '.venv') { throw 'Use a fresh extraction without an existing .venv' }
if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv } else { python -m venv .venv }
if ($LASTEXITCODE -ne 0) { throw 'venv failed' }
$python = Join-Path $PWD '.venv\Scripts\python.exe'
& $python -m pip install -r requirements-phase04.txt -r requirements-phase07-optional.txt -r requirements-relate-candidate.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency install failed; preserve terminal output; do not switch to fixture' }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $python -m scripts.phase10_release_gate --output "acceptance-$stamp"
if ($LASTEXITCODE -ne 0) { throw "Automated gates failed; see acceptance-$stamp" }
# Browser tests require an additional free developer dependency and browser download.
& $python -m pip install playwright
if ($LASTEXITCODE -ne 0) { throw 'Playwright install failed' }
& $python -m playwright install chromium
if ($LASTEXITCODE -ne 0) { throw 'Chromium install failed' }
& $python -m scripts.phase10_browser_native --output "browser-$stamp"
if ($LASTEXITCODE -ne 0) { throw "Native browser gate failed; see browser-$stamp" }
Write-Host 'Automated and browser gates passed. Manual release gates still required.'
