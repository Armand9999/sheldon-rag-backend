# Sheldon — Document Intelligence

End-to-end, **document-scoped RAG** platform on AWS. Upload a PDF, async ingestion indexes it into Amazon Bedrock Knowledge Base (S3 Vectors), and a chat UI answers questions grounded in that document—with citations.

| Layer | What it does |
|-------|----------------|
| **Ingestion** | S3 upload → SQS → Lambda starts Bedrock KB sync; S3 manifest tracks status |
| **Query API** | API Gateway → Lambda retrieves document-scoped chunks + generates with Nova Micro |
| **Chat UI** | Lives in a separate repo (`sheldon-chat`) — Next.js + Cognito + Amplify |

For LinkedIn/resume/portfolio copy, see [docs/portfolio-copy.md](docs/portfolio-copy.md).  
Before going public, follow [docs/pre-launch-checklist.md](docs/pre-launch-checklist.md).

---

## Architecture

```mermaid
flowchart TB
  subgraph ingest [Ingestion]
    Upload[PDF Upload] --> S3[S3 intake]
    S3 --> SQS[SQS Queue]
    SQS --> IngestLambda[ingestion-trigger Lambda]
    IngestLambda --> Manifest[S3 Manifest State]
    IngestLambda --> BedrockKB[Bedrock Knowledge Base]
    BedrockKB --> Vectors[S3 Vectors]
  end
  subgraph query [Query]
    Sheldon[Sheldon Chat UI] --> APIGW[API Gateway]
    APIGW --> QueryLambda[rag-query-handler]
    QueryLambda --> DDB[DynamoDB Rate Limits]
    QueryLambda --> BedrockKB
    QueryLambda --> Nova[Nova Micro LLM]
  end
```

### Ingestion flow

1. Client uploads PDF to `intake/native/`
2. S3 event → SQS → `ingestion-trigger` Lambda
3. Lambda copies to `processed/`, writes manifest (`QUEUED` → `INGESTING` → `COMPLETE` / `FAILED`)
4. Starts Bedrock Knowledge Base ingestion job; vectors land in **S3 Vectors** (Titan Embed Text v2)

### Query flow

1. Authenticated client posts `{ query, documentKey }` to `POST /query`
2. DynamoDB enforces per-user / per-document daily quota
3. Lambda over-fetches KB results, **filters by exact S3 source URI**, then generates with **Amazon Nova Micro**
4. Response includes answer + citation excerpts with relevance scores

---

## Repository layout

```
├── src/                 # ingestion-trigger Lambda (Python 3.12)
├── template.yaml        # AWS SAM — ingestion function + SQS
├── query/
│   ├── src/             # rag-query-handler (retrieve, rate limit, handler)
│   └── scripts/         # deploy.ps1, IAM policies, local tests
└── docs/                # Portfolio copy, demo script, pre-launch checklist
```

Frontend (Next.js “Sheldon” UI): [Armand9999/sheldon-chat](https://github.com/Armand9999/sheldon-chat)

---

## Tech stack

| Area | Technologies |
|------|----------------|
| Backend | Python 3.12, boto3, AWS Lambda |
| AI / RAG | Amazon Bedrock Knowledge Base, Titan Embeddings, Nova Micro, S3 Vectors |
| Integration | S3, SQS, API Gateway HTTP API, Cognito JWT, DynamoDB |
| Deploy | AWS SAM, PowerShell deploy scripts |

---

## Prerequisites

- AWS account with Bedrock model access (Titan Embed + Nova Micro) in your region (default `us-east-1`)
- An existing Bedrock Knowledge Base wired to an S3 Vectors index and an S3 data source watching `processed/`
- Cognito User Pool JWT authorizer on the query API (frontend handles login)
- Python 3.12, AWS CLI, PowerShell

**Do not commit real account IDs, bucket names, or secrets.** Use environment variables and the placeholder configs in this repo.

---

## Configuration

### Ingestion Lambda (`template.yaml`)

Set environment variables (or SAM parameters) before deploy:

| Variable | Description |
|----------|-------------|
| `KNOWLEDGE_BASE_ID` | Bedrock Knowledge Base ID |
| `DATA_SOURCE_ID` | Bedrock data source ID |
| `BUCKET_NAME` | Document bucket |
| `QUEUE_URL` | SQS ingest queue URL |

### Query Lambda

Deploy with:

```powershell
# Required env for deploy.ps1
$env:KNOWLEDGE_BASE_ID = "YOUR_KNOWLEDGE_BASE_ID"
$env:BUCKET_NAME = "rag-documents-YOUR_ACCOUNT_ID-us-east-1-an"

powershell -ExecutionPolicy Bypass -File query/scripts/deploy.ps1
```

`deploy.ps1` resolves the AWS account ID via `sts get-caller-identity` and substitutes placeholders in the IAM policy.

Permissions needed: [query/scripts/REQUIRED_PERMISSIONS.md](query/scripts/REQUIRED_PERMISSIONS.md).

### Chat app

The UI is in the separate [sheldon-chat](https://github.com/Armand9999/sheldon-chat) repo (Amplify). Point its `NEXT_PUBLIC_API_URL` at the API Gateway endpoint this query Lambda exposes.

---

## Quick start

1. Fill placeholders in `template.yaml` (or set Lambda env vars) for KB ID, data source ID, bucket, and queue URL; deploy the ingestion function.
2. Set `$env:KNOWLEDGE_BASE_ID` and `$env:BUCKET_NAME`, then run `query/scripts/deploy.ps1`.
3. Confirm `POST /query` with a Cognito ID token and a `documentKey` under `processed/`.
4. Use the chat app against the deployed API for end-to-end demos.

---

## Notable engineering details

- **Idempotent ingestion** — Manifest checks skip duplicates; FAILED retries are capped; stale in-flight jobs can resume on redelivery.
- **S3 Vectors metadata** — Index validation ensures Bedrock text/metadata fields are non-filterable (avoids 2048-byte limit failures).
- **Document-scoped retrieval** — S3 Vectors does not expose source URI as filterable metadata on this setup; the query path over-fetches and filters client-side by URI.
- **Rate limiting** — DynamoDB conditional writes: default **10 queries / user / document / UTC day**.

---

## Docs for hiring materials

| Doc | Purpose |
|-----|---------|
| [docs/portfolio-copy.md](docs/portfolio-copy.md) | LinkedIn, resume bullets, portfolio case study |
| [docs/demo-video-script.md](docs/demo-video-script.md) | Screen recording script + screenshot shot list |
| [docs/pre-launch-checklist.md](docs/pre-launch-checklist.md) | Demo deploy, Cognito demo user, public GitHub hygiene |

---

## License

Personal / portfolio project. Adapt freely for your own learning; do not publish secrets or third-party document content without permission.
