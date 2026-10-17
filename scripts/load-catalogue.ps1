$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }
& $python (Join-Path $root "scripts\load-catalogue.py") @args
if ($LASTEXITCODE -ne 0) { throw "load-catalogue failed" }
