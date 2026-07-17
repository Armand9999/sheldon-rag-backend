# Required IAM permissions to run deploy.ps1
#
# If deploy fails with AccessDenied, an admin must grant these actions.
# Attach to your deployer principal or run deploy.ps1 with an admin principal.
#
# Replace YOUR_ACCOUNT_ID with the target AWS account ID.

## IAM (create query Lambda execution role)
- iam:CreateRole
- iam:GetRole
- iam:PutRolePolicy
- iam:PassRole (on arn:aws:iam::YOUR_ACCOUNT_ID:role/rag-query-handler-role)

## Lambda
- lambda:CreateFunction
- lambda:GetFunction
- lambda:GetFunctionConfiguration
- lambda:UpdateFunctionCode
- lambda:UpdateFunctionConfiguration
- lambda:AddPermission
- lambda:WaitFunction*

## API Gateway v2 (HTTP API)
- apigateway:GET
- apigateway:POST
- apigateway:PUT
- apigateway:PATCH

## DynamoDB (daily per-document rate limit table)
Deploy-time (for deployer):
- dynamodb:CreateTable
- dynamodb:DescribeTable
- dynamodb:UpdateTimeToLive
- dynamodb:DescribeTimeToLive
on `arn:aws:dynamodb:us-east-1:YOUR_ACCOUNT_ID:table/rag-query-daily-limits`

Runtime (on `rag-query-handler-role`):
- dynamodb:PutItem
- dynamodb:GetItem (optional troubleshooting)
- dynamodb:UpdateItem
on `arn:aws:dynamodb:us-east-1:YOUR_ACCOUNT_ID:table/rag-query-daily-limits`

Default quota: **10 queries per user per document per UTC day** (`DAILY_QUERY_LIMIT` env var).

## Bedrock (for local verify_local.py - deployer likely already has these)
- bedrock:Retrieve
- bedrock:InvokeModel

## After deploy succeeds
Test with a Cognito JWT (Authorization: Bearer <token>):
  curl -X POST "https://<api-id>.execute-api.us-east-1.amazonaws.com/query" \
    -H "Content-Type: application/json" \
    -H "Authorization: Bearer <id_token>" \
    -d '{"query":"What are HTTP API REST endpoints?","documentKey":"processed/your-doc.pdf"}'

First call in a UTC day should return 200.
Eleventh call from the same user against the same document the same UTC day should return 429 with resetAt.
Different documents each get their own 10-query daily quota.

Or run: python query/scripts/verify_local.py (set KNOWLEDGE_BASE_ID and BUCKET_NAME; tests retrieve without API Gateway)
