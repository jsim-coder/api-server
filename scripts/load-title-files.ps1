$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Import-DotEnv([string]$Path) {
    if (-not (Test-Path $Path)) { return }
    Get-Content -LiteralPath $Path | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith("#") -or $line -notmatch "=") { return }
        $name, $value = $line.Split("=", 2)
        $name = $name.Trim()
        $value = $value.Trim().Trim('"').Trim("'")
        if (-not $name -or [Environment]::GetEnvironmentVariable($name)) { return }
        [Environment]::SetEnvironmentVariable($name, $value, "Process")
    }
}

Import-DotEnv (Join-Path $root ".env")

if (-not $env:API_SERVER_TABLE) {
    $env:API_SERVER_TABLE = "api-server-test-fixtures"
}
$env:API_SERVER_STORE = "dynamodb"
if (-not $env:AWS_REGION) {
    $env:AWS_REGION = "ap-southeast-2"
}

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }
& $python (Join-Path $root "scripts\load-title-files.py") @args
if ($LASTEXITCODE -ne 0) { throw "load-title-files failed" }
