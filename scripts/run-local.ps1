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

function Test-LocalPort([int]$Port) {
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $listener.Start()
        return $true
    } catch {
        return $false
    } finally {
        if ($listener) { $listener.Stop() }
    }
}

$preferred = 8765
if ($env:API_SERVER_PORT) {
    $preferred = [int]$env:API_SERVER_PORT
}
$candidates = @($preferred, 8765, 8770, 8780, 18010, 9000) | Select-Object -Unique
$port = $null
foreach ($candidate in $candidates) {
    if (Test-LocalPort $candidate) {
        $port = $candidate
        break
    }
}
if (-not $port) {
    throw "Windows refused every candidate port ($($candidates -join ', ')). Hyper-V/WSL often reserves ranges (WinError 10013). Set API_SERVER_PORT to a free port or run: netsh interface ipv4 show excludedportrange protocol=tcp"
}

Write-Host "api-server local: http://127.0.0.1:$port"
Write-Host "Health: http://127.0.0.1:$port/health"
Write-Host "Drop OpenAPI files in openapi\ then restart this process."
Write-Host "Python auto-reload is off (it often causes WinError 10013 on Windows). Restart the script after Python changes."
& $venvPython -m uvicorn api_server.app:create_app --factory --host 127.0.0.1 --port $port --app-dir (Join-Path $root "src")
