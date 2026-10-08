$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if ($args.Count -lt 1) {
    throw "Usage: powershell -ExecutionPolicy Bypass -File scripts/load-fixtures.ps1 path\to\fixtures.csv"
}
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }
& $python (Join-Path $root "scripts\load-fixtures.py") $args[0]
if ($LASTEXITCODE -ne 0) { throw "load-fixtures failed" }
