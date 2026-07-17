# Create DynamoDB table for per-user daily query limits + enable TTL.
# Requires dynamodb:CreateTable / DescribeTable / UpdateTimeToLive / DescribeTimeToLive.
# Run: powershell -ExecutionPolicy Bypass -File query/scripts/create_rate_limit_table.ps1
#
# Important: keep ErrorActionPreference Continue. aws.exe writes to stderr for
# expected NotFound/AccessDenied cases, and Stop would abort the script early.

$ErrorActionPreference = "Continue"
$TableName = "rag-query-daily-limits"

function Invoke-AwsQuiet {
    param([Parameter(Mandatory = $true)][string[]]$AwsArgs)
    $output = & aws @AwsArgs 2>&1
    return @{
        ExitCode = $LASTEXITCODE
        Output   = ($output | Out-String).Trim()
    }
}

Write-Host "Creating table $TableName (if missing)..."
$describe = Invoke-AwsQuiet @("dynamodb", "describe-table", "--table-name", $TableName, "--output", "json")
$exists = ($describe.ExitCode -eq 0)

if ($exists) {
    Write-Host "  Table already exists."
}
else {
    if ($describe.Output -match "AccessDenied") {
        Write-Host "  DescribeTable denied for current identity; will try CreateTable anyway."
    }

    Write-Host "  Creating table..."
    $create = Invoke-AwsQuiet @(
        "dynamodb", "create-table",
        "--table-name", $TableName,
        "--attribute-definitions", "AttributeName=pk,AttributeType=S", "AttributeName=sk,AttributeType=S",
        "--key-schema", "AttributeName=pk,KeyType=HASH", "AttributeName=sk,KeyType=RANGE",
        "--billing-mode", "PAY_PER_REQUEST",
        "--output", "json"
    )
    if ($create.ExitCode -ne 0) {
        if ($create.Output -match "ResourceInUseException") {
            Write-Host "  Table already exists (ResourceInUseException)."
        }
        else {
            Write-Host "CreateTable failed:"
            Write-Host $create.Output
            Write-Host ""
            Write-Host "Grant these actions to your IAM user/role, then re-run:"
            Write-Host "  dynamodb:CreateTable"
            Write-Host "  dynamodb:DescribeTable"
            Write-Host "  dynamodb:UpdateTimeToLive"
            Write-Host "  dynamodb:DescribeTimeToLive"
            Write-Host "on arn:aws:dynamodb:us-east-1:YOUR_ACCOUNT_ID:table/$TableName"
            exit 1
        }
    }
    else {
        Write-Host "  Waiting for table to become ACTIVE..."
        $wait = Invoke-AwsQuiet @("dynamodb", "wait", "table-exists", "--table-name", $TableName)
        if ($wait.ExitCode -ne 0) {
            Write-Host "wait table-exists failed:"
            Write-Host $wait.Output
            exit 1
        }
        Write-Host "  Table created."
    }
}

$ttlResult = Invoke-AwsQuiet @("dynamodb", "describe-time-to-live", "--table-name", $TableName, "--output", "json")
if ($ttlResult.ExitCode -ne 0) {
    Write-Host "DescribeTimeToLive failed:"
    Write-Host $ttlResult.Output
    exit 1
}
$ttl = $ttlResult.Output | ConvertFrom-Json
$status = $ttl.TimeToLiveDescription.TimeToLiveStatus
if ($status -ne "ENABLED" -and $status -ne "ENABLING") {
    $enable = Invoke-AwsQuiet @(
        "dynamodb", "update-time-to-live",
        "--table-name", $TableName,
        "--time-to-live-specification", "Enabled=true,AttributeName=expiresAt",
        "--output", "json"
    )
    if ($enable.ExitCode -ne 0) {
        Write-Host "UpdateTimeToLive failed:"
        Write-Host $enable.Output
        exit 1
    }
    Write-Host "  TTL enabled on expiresAt."
}
else {
    Write-Host "  TTL status: $status"
}

Write-Host ""
Write-Host "Table ready: $TableName"
Write-Host ""
Write-Host "Also ensure rag-query-handler-role has DynamoDB UpdateItem on:"
Write-Host "  arn:aws:dynamodb:us-east-1:YOUR_ACCOUNT_ID:table/rag-query-daily-limits"
Write-Host ""
Write-Host "Attach via:"
Write-Host "  aws iam put-role-policy --role-name rag-query-handler-role --policy-name RagQueryHandlerExecution --policy-document file://query/scripts/iam-execution-policy.json"
