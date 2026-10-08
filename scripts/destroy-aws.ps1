<#
.SYNOPSIS
  Delete the api-server CloudFormation stack and fixture table.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts/destroy-aws.ps1
#>
$ErrorActionPreference = "Stop"
$region = if ($env:AWS_REGION) { $env:AWS_REGION } elseif ($env:AWS_DEFAULT_REGION) { $env:AWS_DEFAULT_REGION } else { "ap-southeast-2" }
$stackName = if ($env:API_SERVER_STACK) { $env:API_SERVER_STACK } else { "api-server-app" }

Write-Host "Deleting stack $stackName in $region (this removes the HTTP API, Lambda, and DynamoDB table)."
aws cloudformation delete-stack --stack-name $stackName --region $region
if ($LASTEXITCODE -ne 0) {
    throw "Could not start stack delete."
}
aws cloudformation wait stack-delete-complete --stack-name $stackName --region $region
if ($LASTEXITCODE -ne 0) {
    throw "Stack delete did not complete."
}
Write-Host "Stack deleted. The next deploy will receive a new execute-api URL."
