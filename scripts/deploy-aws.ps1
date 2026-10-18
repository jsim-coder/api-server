<#
.SYNOPSIS
  Create or update api-server (HTTP API, one Lambda, DynamoDB fixtures).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts/deploy-aws.ps1
#>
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

$region = if ($env:AWS_REGION) { $env:AWS_REGION } elseif ($env:AWS_DEFAULT_REGION) { $env:AWS_DEFAULT_REGION } else { "ap-southeast-2" }
$environment = if ($env:API_SERVER_ENVIRONMENT) { $env:API_SERVER_ENVIRONMENT } else { "test" }
$stackName = if ($env:API_SERVER_STACK) { $env:API_SERVER_STACK } else { "api-server-app" }
$apiKey = if ($env:API_SERVER_KEY) { $env:API_SERVER_KEY } else { "" }
$adminPassword = if ($env:API_SERVER_ADMIN_PASSWORD) { $env:API_SERVER_ADMIN_PASSWORD } else { "" }
$adminSession = if ($env:API_SERVER_ADMIN_SESSION_SECRET) { $env:API_SERVER_ADMIN_SESSION_SECRET } else { "" }
$webhookSecret = if ($env:API_SERVER_WEBHOOK_SECRET) { $env:API_SERVER_WEBHOOK_SECRET } else { "" }
$webhookAllowlist = if ($env:API_SERVER_WEBHOOK_ALLOWLIST) { $env:API_SERVER_WEBHOOK_ALLOWLIST } else { "" }
if (-not $apiKey) {
    throw "Set API_SERVER_KEY before deploy. Hosted mode fails closed without a test-client key."
}
if (-not $adminPassword -or -not $adminSession) {
    throw "Set API_SERVER_ADMIN_PASSWORD and API_SERVER_ADMIN_SESSION_SECRET before deploy. Do not store them in git."
}
if ($adminSession.Length -lt 32) {
    throw "API_SERVER_ADMIN_SESSION_SECRET must be at least 32 characters."
}
$template = Join-Path $root "infrastructure\http-api.yaml"
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

if (-not (Get-Command aws -ErrorAction SilentlyContinue)) {
    throw "The AWS CLI is not installed or not on PATH."
}

function Invoke-Aws {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$AwsArgs)
    & aws @AwsArgs
    if ($LASTEXITCODE -ne 0) {
        throw "AWS CLI failed. Command arguments are omitted so secrets are not printed."
    }
}

function Ensure-ArtifactBucket([string]$Bucket, [string]$Region) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    aws s3api head-bucket --bucket $Bucket 2>&1 | Out-Null
    $bucketExists = $LASTEXITCODE -eq 0
    $ErrorActionPreference = $previous
    if (-not $bucketExists) {
        Write-Host "Creating artifact bucket s3://$Bucket"
        Invoke-Aws s3api create-bucket --bucket $Bucket --region $Region --create-bucket-configuration "LocationConstraint=$Region"
    }
}

$accountId = (aws sts get-caller-identity --query Account --output text).Trim()
if ($LASTEXITCODE -ne 0 -or -not $accountId) {
    throw "Could not read the AWS account ID."
}

$artifactBucket = "api-server-$environment-lambda-$accountId"
Ensure-ArtifactBucket $artifactBucket $region
$zipPath = Join-Path $env:TEMP "api-server-lambda.zip"
Write-Host "Packing Lambda zip"
& $python (Join-Path $root "scripts\pack-lambda.py") $zipPath
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $zipPath)) {
    throw "Could not pack the Lambda zip."
}
$zipHash = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash.Substring(0, 16).ToLowerInvariant()
$artifactKey = "functions-$zipHash.zip"
Write-Host "Uploading s3://$artifactBucket/$artifactKey"
Invoke-Aws s3 cp $zipPath "s3://$artifactBucket/$artifactKey" --region $region --only-show-errors

try {
    Invoke-Aws cloudformation deploy `
        --template-file $template `
        --stack-name $stackName `
        --region $region `
        --capabilities CAPABILITY_NAMED_IAM `
        --parameter-overrides "Environment=$environment" "ApiKey=$apiKey" "AdminPassword=$adminPassword" "AdminSessionSecret=$adminSession" "WebhookSecret=$webhookSecret" "WebhookAllowlist=$webhookAllowlist" "ArtifactBucket=$artifactBucket" "ArtifactKey=$artifactKey" `
        --tags Application=api-server Environment=$environment Owner=mitigate CostAllocation=test-api-server `
        --no-fail-on-empty-changeset
}
catch {
    throw "CloudFormation deploy failed. Parameter values are omitted so secrets are not printed."
}

$apiUrl = (aws cloudformation describe-stacks --stack-name $stackName --region $region --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text).Trim()
$table = (aws cloudformation describe-stacks --stack-name $stackName --region $region --query "Stacks[0].Outputs[?OutputKey=='TableName'].OutputValue" --output text).Trim()

$logGroup = "/aws/lambda/api-server-$environment-mock"
$previous = $ErrorActionPreference
$ErrorActionPreference = "Continue"
aws logs create-log-group --log-group-name $logGroup --region $region 2>&1 | Out-Null
$ErrorActionPreference = $previous
Invoke-Aws logs put-retention-policy --log-group-name $logGroup --retention-in-days 14 --region $region

Write-Host ""
Write-Host "AWS deploy finished."
Write-Host "Public API base: $apiUrl"
Write-Host "Health: $apiUrl/health"
Write-Host "Admin portal: $apiUrl/admin"
Write-Host "Fixture table: $table"
Write-Host "Tear down: powershell -ExecutionPolicy Bypass -File scripts/destroy-aws.ps1"
Write-Host "James_Dev IAM must allow DynamoDB and role mitigate-api-server-* (see docs/operations/iam-deploy.md)."
