$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    python -m venv .venv
}

& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -e ".\.[dev]"

$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $root ".env.example") $envFile
}

Get-Content $envFile | ForEach-Object {
    if ($_ -match "^\s*#" -or $_ -notmatch "=") {
        return
    }
    $name, $value = $_.Split("=", 2)
    Set-Item -Path "Env:$name" -Value $value
}

Write-Host "api-server local: http://127.0.0.1:8010"
Write-Host "Health: http://127.0.0.1:8010/health"
Write-Host "Drop OpenAPI files in openapi\ then restart this process."
& $venvPython -m uvicorn api_server.app:create_app --factory --reload --host 127.0.0.1 --port 8010 --app-dir (Join-Path $root "src")
