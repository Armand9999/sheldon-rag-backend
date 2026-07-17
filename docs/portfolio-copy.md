# Sheldon — Portfolio & Career Copy Pack

Paste-ready copy for LinkedIn, resume, and portfolio. Use the same project identity everywhere.

| Field | Value |
|-------|-------|
| **Name** | Sheldon — Document Intelligence |
| **One-liner** | End-to-end, document-scoped RAG platform on AWS Bedrock with async ingestion, grounded Q&A, and citations |
| **Role framing** | Designed and built the full stack: event-driven ingestion pipeline, query API, and authenticated chat UI |

---

## Core narrative

Use the full version on LinkedIn/portfolio; shorten to 3–4 sentences on a resume summary if needed.

> **Sheldon** is a production-style RAG system I built on AWS. Users upload a PDF, an async pipeline indexes it into Amazon Bedrock Knowledge Base backed by S3 Vectors, and a chat interface answers questions grounded in that single document—with source citations and relevance scores.
>
> I owned the integration layer end-to-end: SQS-driven ingestion with S3 manifest tracking and idempotent job orchestration; a query Lambda behind API Gateway with Cognito auth and per-user/document daily rate limits; and a Next.js frontend with live pipeline visualization. Notable engineering challenges included remediating S3 Vectors filterable-metadata limits during ingestion and implementing document-scoped retrieval when the vector index could not filter by source URI natively.

---

## LinkedIn

### Featured project

**Title:** Sheldon — Document Intelligence (AWS RAG Platform)

**Description:**

Built an end-to-end retrieval-augmented generation system on AWS. PDF uploads trigger an SQS/Lambda ingestion pipeline that syncs documents into Amazon Bedrock Knowledge Base (Titan embeddings, S3 Vectors). A Next.js chat app authenticates via Cognito and queries a Lambda-backed API that retrieves document-scoped context and generates grounded answers with Amazon Nova Micro, including citations.

**Tech tags:** AWS Lambda, Amazon Bedrock, S3 Vectors, SQS, API Gateway, Amazon Cognito, DynamoDB, Next.js, TypeScript, Python, RAG

**Link:** Demo URL when live; until then public GitHub or note “Demo deploying — code and architecture available.”

### Profile / Projects bullets (pick 2–3)

- Architected an event-driven RAG ingestion pipeline (S3 → SQS → Lambda → Bedrock KB) with manifest-based state tracking, idempotency, retry logic, and failed-document quarantine.
- Implemented document-scoped retrieval and grounded generation (retrieve + filter + Converse) after discovering S3 Vectors could not filter by source URI; returns citation excerpts with relevance scores.
- Delivered authenticated query API (API Gateway, Cognito JWT) with DynamoDB per-user/document daily rate limiting and a Next.js chat UI with ingestion status polling and live architecture visualization.

### Launch post (publish when demo is live)

> Shipped **Sheldon** — a document intelligence app I built on AWS Bedrock.
>
> Upload a PDF → async ingestion indexes it into S3 Vectors → ask questions scoped to that document only, with citations.
>
> Stack: SQS/Lambda orchestration, Bedrock KB, Nova Micro, Cognito, API Gateway, DynamoDB rate limits, Next.js.
>
> [Demo link] | [GitHub link]
>
> Built while deepening my work in production RAG patterns—not just calling an LLM, but wiring ingestion, retrieval constraints, auth, and quotas across AWS services.

**Attach:** 30–60s screen recording (upload → ingest complete → ask question → citations) + architecture screenshot. See [demo-video-script.md](demo-video-script.md).

### Skills to add / endorse

Retrieval-Augmented Generation (RAG) · Amazon Bedrock · AWS Lambda · API Integration · Amazon S3 · Event-Driven Architecture · Python · TypeScript · Next.js · Vector Databases · LLM Applications

---

## Resume

### Header line

**Sheldon — Document Intelligence** | Personal Project | Jul 2026 – Present  
*AWS RAG platform: async document ingestion, vector search, grounded Q&A*

### Default bullets (general / balanced)

- Built a document-scoped RAG platform on **Amazon Bedrock Knowledge Base** and **S3 Vectors**, with **SQS/Lambda** ingestion, **API Gateway** query API, and **Next.js** chat UI authenticated via **Cognito**.
- Designed idempotent ingestion orchestration using **S3 manifest state** (QUEUED → INGESTING → COMPLETE/FAILED), retry handling, and S3 Vectors index validation to prevent Bedrock metadata ingestion failures.
- Implemented document-filtered retrieval (over-fetch + URI match) and **Nova Micro** grounded generation with citations; added **DynamoDB** per-user/document rate limiting on the query path.

### AI Engineering variant (lead with retrieval / models)

- Built a document-scoped RAG system using **Amazon Titan Embed Text v2**, **S3 Vectors**, and **Amazon Nova Micro** for grounded Q&A with citation excerpts and relevance scores.
- Designed retrieve-then-generate with post-retrieval URI filtering after S3 Vectors could not filter natively by source URI—ensuring answers stay scoped to a single uploaded PDF.
- Hardened the embedding pipeline with S3 Vectors index validation (non-filterable Bedrock metadata) to prevent 2048-byte filterable-metadata ingestion failures.

### Integration Developer variant (lead with orchestration / APIs)

- Orchestrated an event-driven document pipeline (**S3 → SQS → Lambda → Bedrock KB**) with idempotent job starts, manifest state machine, retries, and failed-document quarantine.
- Delivered a Cognito-authenticated **API Gateway** query API with **DynamoDB** atomic per-user/document daily rate limits (HTTP 429 + `Retry-After`).
- Automated deploy with AWS SAM and PowerShell (Lambda packaging, IAM role policy, DynamoDB table + TTL, HTTP API routes).

### Skills line (ATS)

`Python` · `TypeScript` · `Next.js` · `AWS Lambda` · `Amazon Bedrock` · `S3 Vectors` · `SQS` · `API Gateway` · `Cognito` · `DynamoDB` · `RAG` · `Vector Search` · `Event-Driven Architecture`

---

## Portfolio case study (standalone)

### Hero

- **Headline:** Sheldon — Document Intelligence
- **Subhead:** Upload a PDF. Ask questions. Get answers grounded in your document—with citations.
- **CTAs:** Live Demo · View Code

### Problem

Generic chatbots hallucinate on proprietary documents. This project demonstrates **scoped, citation-backed Q&A** over user-uploaded PDFs using a **fully AWS-native** stack—not a local notebook prototype.

### Solution

1. **Ingest** — PDF upload triggers async indexing via Bedrock Knowledge Base.
2. **Retrieve** — Query path fetches vector chunks scoped to the active document.
3. **Answer** — LLM generates a grounded response with source excerpts and scores.

### Architecture (short prose)

```
Upload PDF → S3 intake → SQS → ingestion-trigger Lambda
  → Bedrock Knowledge Base sync → S3 Vectors

Sheldon UI → API Gateway → rag-query-handler Lambda
  → DynamoDB rate limit → Bedrock retrieve (document-scoped)
  → Nova Micro Converse → answer + citations
```

Or screenshot the in-app diagram from the Sheldon chat UI.

### Technical highlights

1. **Ingestion orchestration** — SQS-driven Lambda with S3 manifest state, idempotency, polling, and failure quarantine.
2. **S3 Vectors hardening** — Proactive index validation plus remediation tooling for Bedrock chunk metadata limits.
3. **Document-scoped retrieval** — Over-fetch candidates, filter by exact S3 URI, generate from top chunks.
4. **Production controls** — Cognito JWT on the query API; DynamoDB slot-based daily limits per user and document.

### Outcomes (capability framing — no invented KPIs)

- End-to-end flow from PDF upload through indexed retrieval to cited answers
- Handles ingestion failures, duplicate events, and Lambda timeout/resume paths
- Enforces per-user/document query quotas with HTTP 429 and retry guidance
- Deploy automation via SAM and PowerShell scripts

### Call to action

> Interested in RAG systems or AWS integration work? [Contact] · [GitHub] · [LinkedIn]

---

## What to avoid in public materials

- Do not publish AWS account IDs, Knowledge Base IDs, Cognito pool/client IDs, or real bucket names.
- Frame as **production-style patterns** on a personal project—not as running enterprise SaaS.
- Lead with services wired and constraints solved (metadata limits, document scoping, rate limits)—not “I used ChatGPT.”
