# Deploy rag-query-handler Lambda + HTTP API Gateway
# Run: powershell -ExecutionPolicy Bypass -File query/scripts/deploy.ps1
#
# Required env before run:
#   $env:KNOWLEDGE_BASE_ID = "..."
#   $env:BUCKET_NAME = "rag-documents-<account>-us-east-1-an"
# Optional: $env:AWS_REGION (default us-east-1)
#
# Requires permissions listed in REQUIRED_PERMISSIONS.md
# Renders iam-execution-policy.json → iam-execution-policy.generated.json (gitignored)

$ErrorActionPreference = "Stop"

function Invoke-AwsCommand {
    param(
        [string]$Label,
        [string[]]$Command
    )
    $output = & aws @Command 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "${Label} failed:`n$output"
    }
    if ($output) { return ($output | Out-String).Trim() }
    return $null
}

function Test-AwsCommand {
    param([string[]]$Command)
    & aws @Command 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

$Region = if ($env:AWS_REGION) { $env:AWS_REGION } else { "us-east-1" }
$AccountId = Invoke-AwsCommand "GetCallerIdentity" @(
    "sts", "get-caller-identity", "--query", "Account", "--output", "text"
)
if (-not $AccountId) { throw "Could not resolve AWS account ID. Configure AWS CLI credentials." }

$KnowledgeBaseId = $env:KNOWLEDGE_BASE_ID
$BucketName = $env:BUCKET_NAME
if (-not $KnowledgeBaseId) {
    throw "Set KNOWLEDGE_BASE_ID (e.g. `$env:KNOWLEDGE_BASE_ID = 'YOUR_KB_ID') before running deploy.ps1"
}
if (-not $BucketName) {
    throw "Set BUCKET_NAME (e.g. `$env:BUCKET_NAME = 'rag-documents-$AccountId-$Region-an') before running deploy.ps1"
}

$FunctionName = "rag-query-handler"
$RoleName = "rag-query-handler-role"
$ApiName = "rag-query-api"
$RateLimitTable = "rag-query-daily-limits"
$RoleArn = "arn:aws:iam::${AccountId}:role/${RoleName}"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$QueryRoot = Split-Path -Parent $ScriptDir
$ZipPath = Join-Path $QueryRoot "query-handler.zip"
$TrustPolicy = (Join-Path $ScriptDir "iam-trust-policy.json") -replace '\\', '/'
$ExecPolicyTemplate = Join-Path $ScriptDir "iam-execution-policy.json"
$ExecPolicyRendered = Join-Path $ScriptDir "iam-execution-policy.generated.json"
$policyText = [System.IO.File]::ReadAllText($ExecPolicyTemplate)
$policyText = $policyText.Replace("YOUR_ACCOUNT_ID", $AccountId)
$policyText = $policyText.Replace("YOUR_KNOWLEDGE_BASE_ID", $KnowledgeBaseId)
$policyText = $policyText.Replace("YOUR_DOCUMENTS_BUCKET", $BucketName)
[System.IO.File]::WriteAllText($ExecPolicyRendered, $policyText, (New-Object System.Text.UTF8Encoding $false))
$ExecPolicy = $ExecPolicyRendered -replace '\\', '/'
$ZipUri = "fileb://$($ZipPath -replace '\\', '/')"
$EnvVars = "Variables={KNOWLEDGE_BASE_ID=$KnowledgeBaseId,MODEL_ARN=arn:aws:bedrock:${Region}::foundation-model/amazon.nova-micro-v1:0,NUMBER_OF_RESULTS=5,RATE_LIMIT_TABLE_NAME=$RateLimitTable,BUCKET_NAME=$BucketName,DAILY_QUERY_LIMIT=10}"

Write-Host "Step 1: Build deployment zip..."
python (Join-Path $ScriptDir "build_zip.py")
if (-not (Test-Path $ZipPath)) { throw "Zip not created at $ZipPath" }

Write-Host "Step 1.5: Create DynamoDB rate-limit table (if not exists)..."
if (Test-AwsCommand @("dynamodb", "describe-table", "--table-name", $RateLimitTable)) {
    Write-Host "  Table $RateLimitTable already exists."
} else {
    Invoke-AwsCommand "CreateTable" @(
        "dynamodb", "create-table",
        "--table-name", $RateLimitTable,
        "--attribute-definitions", "AttributeName=pk,AttributeType=S", "AttributeName=sk,AttributeType=S",
        "--key-schema", "AttributeName=pk,KeyType=HASH", "AttributeName=sk,KeyType=RANGE",
        "--billing-mode", "PAY_PER_REQUEST"
    ) | Out-Null
    Invoke-AwsCommand "WaitTableExists" @(
        "dynamodb", "wait", "table-exists",
        "--table-name", $RateLimitTable
    ) | Out-Null
    Write-Host "  Table $RateLimitTable created."
}

$ttlJson = Invoke-AwsCommand "DescribeTTL" @(
    "dynamodb", "describe-time-to-live",
    "--table-name", $RateLimitTable
)
$ttlStatus = ($ttlJson | ConvertFrom-Json).TimeToLiveDescription.TimeToLiveStatus
if ($ttlStatus -ne "ENABLED" -and $ttlStatus -ne "ENABLING") {
    Invoke-AwsCommand "EnableTTL" @(
        "dynamodb", "update-time-to-live",
        "--table-name", $RateLimitTable,
        "--time-to-live-specification", "Enabled=true,AttributeName=expiresAt"
    ) | Out-Null
    Write-Host "  TTL enabled on expiresAt."
} else {
    Write-Host "  TTL already $ttlStatus."
}

Write-Host "Step 2: Create IAM role (if not exists)..."
if (Test-AwsCommand @("iam", "get-role", "--role-name", $RoleName)) {
    Write-Host "  Role $RoleName already exists."
} else {
    Write-Host "  Creating role $RoleName..."
    Invoke-AwsCommand "CreateRole" @(
        "iam", "create-role",
        "--role-name", $RoleName,
        "--assume-role-policy-document", "file://$TrustPolicy"
    ) | Out-Null
    Start-Sleep -Seconds 10
}

try {
    Invoke-AwsCommand "PutRolePolicy" @(
        "iam", "put-role-policy",
        "--role-name", $RoleName,
        "--policy-name", "RagQueryHandlerExecution",
        "--policy-document", "file://$ExecPolicy"
    ) | Out-Null
    Write-Host "  Execution policy attached."
} catch {
    Write-Host "  WARNING: could not PutRolePolicy. Ensure rag-query-handler-role already has DynamoDB PutItem on $RateLimitTable."
    Write-Host "  $_"
}

Write-Host "Step 3: Create or update Lambda..."
if (Test-AwsCommand @("lambda", "get-function", "--function-name", $FunctionName)) {
    Invoke-AwsCommand "UpdateFunctionCode" @(
        "lambda", "update-function-code",
        "--function-name", $FunctionName,
        "--zip-file", $ZipUri
    ) | Out-Null
    Invoke-AwsCommand "WaitFunctionUpdated" @("lambda", "wait", "function-updated", "--function-name", $FunctionName) | Out-Null
    Invoke-AwsCommand "UpdateFunctionConfiguration" @(
        "lambda", "update-function-configuration",
        "--function-name", $FunctionName,
        "--timeout", "60",
        "--memory-size", "256",
        "--environment", $EnvVars
    ) | Out-Null
    Invoke-AwsCommand "WaitFunctionUpdated2" @("lambda", "wait", "function-updated", "--function-name", $FunctionName) | Out-Null
    Write-Host "  Lambda updated."
} else {
    Invoke-AwsCommand "CreateFunction" @(
        "lambda", "create-function",
        "--function-name", $FunctionName,
        "--runtime", "python3.12",
        "--role", $RoleArn,
        "--handler", "lambda_function.handler",
        "--zip-file", $ZipUri,
        "--timeout", "60",
        "--memory-size", "256",
        "--environment", $EnvVars
    ) | Out-Null
    Invoke-AwsCommand "WaitFunctionActive" @("lambda", "wait", "function-active", "--function-name", $FunctionName) | Out-Null
    Write-Host "  Lambda created."
}

$FunctionArn = "arn:aws:lambda:${Region}:${AccountId}:function:${FunctionName}"

Write-Host "Step 4: Create or find HTTP API..."
$apisJson = Invoke-AwsCommand "GetApis" @("apigatewayv2", "get-apis")
$apis = $apisJson | ConvertFrom-Json
$api = $apis.Items | Where-Object { $_.Name -eq $ApiName } | Select-Object -First 1

if (-not $api) {
    $apiJson = Invoke-AwsCommand "CreateApi" @(
        "apigatewayv2", "create-api",
        "--name", $ApiName,
        "--protocol-type", "HTTP",
        "--cors-configuration", "AllowOrigins=*,AllowMethods=POST,OPTIONS,AllowHeaders=content-type,authorization"
    )
    $apiId = ($apiJson | ConvertFrom-Json).ApiId
    Write-Host "  API created: $apiId"
} else {
    $apiId = $api.ApiId
    Write-Host "  API exists: $apiId"
    Invoke-AwsCommand "UpdateApiCors" @(
        "apigatewayv2", "update-api",
        "--api-id", $apiId,
        "--cors-configuration", "AllowOrigins=*,AllowMethods=POST,OPTIONS,AllowHeaders=content-type,authorization"
    ) | Out-Null
    Write-Host "  CORS updated (AllowHeaders includes authorization)."
}

Write-Host "Step 5: Create Lambda integration..."
$intJson = Invoke-AwsCommand "GetIntegrations" @("apigatewayv2", "get-integrations", "--api-id", $apiId)
$integrations = $intJson | ConvertFrom-Json
$integration = $integrations.Items | Where-Object { $_.IntegrationUri -like "*${FunctionName}*" } | Select-Object -First 1

if (-not $integration) {
    $newIntJson = Invoke-AwsCommand "CreateIntegration" @(
        "apigatewayv2", "create-integration",
        "--api-id", $apiId,
        "--integration-type", "AWS_PROXY",
        "--integration-uri", $FunctionArn,
        "--payload-format-version", "2.0"
    )
    $integrationId = ($newIntJson | ConvertFrom-Json).IntegrationId
    Write-Host "  Integration created: $integrationId"
} else {
    $integrationId = $integration.IntegrationId
    Write-Host "  Integration exists: $integrationId"
}

Write-Host "Step 6: Create routes..."
$routesJson = Invoke-AwsCommand "GetRoutes" @("apigatewayv2", "get-routes", "--api-id", $apiId)
$routes = $routesJson | ConvertFrom-Json
if (-not ($routes.Items | Where-Object { $_.RouteKey -eq "POST /query" })) {
    Invoke-AwsCommand "CreatePostRoute" @(
        "apigatewayv2", "create-route",
        "--api-id", $apiId,
        "--route-key", "POST /query",
        "--target", "integrations/$integrationId"
    ) | Out-Null
    Write-Host "  POST /query route created."
}
if (-not ($routes.Items | Where-Object { $_.RouteKey -eq "OPTIONS /query" })) {
    Invoke-AwsCommand "CreateOptionsRoute" @(
        "apigatewayv2", "create-route",
        "--api-id", $apiId,
        "--route-key", "OPTIONS /query",
        "--target", "integrations/$integrationId"
    ) | Out-Null
    Write-Host "  OPTIONS /query route created."
}

Write-Host "Step 7: Ensure default stage..."
$stagesJson = Invoke-AwsCommand "GetStages" @("apigatewayv2", "get-stages", "--api-id", $apiId)
$stages = $stagesJson | ConvertFrom-Json
if (-not ($stages.Items | Where-Object { $_.StageName -eq '$default' })) {
    Invoke-AwsCommand "CreateStage" @(
        "apigatewayv2", "create-stage",
        "--api-id", $apiId,
        "--stage-name", '$default',
        "--auto-deploy"
    ) | Out-Null
    Write-Host "  Default stage created."
}

Write-Host "Step 8: Grant API Gateway invoke permission..."
$sourceArn = "arn:aws:execute-api:${Region}:${AccountId}:${apiId}/*/*"
if (-not (Test-AwsCommand @(
    "lambda", "get-policy", "--function-name", $FunctionName
))) {
    # get-policy fails if no policy yet — that's fine
}
& aws lambda add-permission `
    --function-name $FunctionName `
    --statement-id "apigateway-invoke-$apiId" `
    --action lambda:InvokeFunction `
    --principal apigateway.amazonaws.com `
    --source-arn $sourceArn 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Host "  Permission added."
} else {
    Write-Host "  Permission may already exist (ok)."
}

$invokeUrl = "https://${apiId}.execute-api.${Region}.amazonaws.com/query"
Write-Host ""
Write-Host "Deploy complete."
Write-Host "Query endpoint: $invokeUrl"
Write-Host ""
Write-Host "Test:"
Write-Host ('  curl -X POST "' + $invokeUrl + '" -H "Content-Type: application/json" -d "{\"query\":\"What are HTTP API REST endpoints?\"}"')
