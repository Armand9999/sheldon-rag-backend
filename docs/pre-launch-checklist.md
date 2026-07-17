# Pre-launch checklist

Complete this before linking Sheldon from LinkedIn, resume, or portfolio. Recruiters trust materials that resolve to a working demo or a clear public repo—not dead links.

---

## 1. Deploy the chat app

- [ ] Deploy `chat/` (Vercel, Amplify Hosting, or similar) with production env vars:
  - `NEXT_PUBLIC_API_URL` — API Gateway base URL (**no** trailing `/query`)
  - `NEXT_PUBLIC_COGNITO_USER_POOL_ID`
  - `NEXT_PUBLIC_COGNITO_CLIENT_ID`
  - `COGNITO_CLIENT_SECRET` — if the app client has a secret (server-only)
  - `NEXT_PUBLIC_AWS_REGION`
  - `S3_BUCKET_NAME`
  - AWS credentials or IAM role for upload/status routes (`s3:PutObject` on `intake/native/*`, read on `processed/*` and `manifest/*`)
- [ ] Confirm S3 CORS allows your demo origin ([chat/scripts/s3-cors.json](../chat/scripts/s3-cors.json))
- [ ] Smoke test: sign-in → upload → COMPLETE → one successful query
- [ ] Note production demo URL for LinkedIn / portfolio CTAs

Until this is done, use: **“Demo deploying — code and architecture available.”** Do not claim a live URL.

---

## 2. Demo Cognito user

- [ ] Create a dedicated demo user in the Cognito User Pool (not your personal admin account)
- [ ] Document credentials **offline only** (password manager)—never in the public repo
- [ ] Decide access model:
  - **A.** Share demo credentials privately with recruiters on request
  - **B.** Temporary password reset for interview day
  - **C.** (Later) public read-only guest path—requires extra product work
- [ ] Confirm JWT authorizer is attached to `POST /query` so unauthenticated calls fail cleanly
- [ ] Confirm daily rate limit (`DAILY_QUERY_LIMIT`, default 10) is high enough for a short demo session

---

## 3. Capture assets

- [ ] Screenshots per [demo-video-script.md](demo-video-script.md) shot list
- [ ] 45–90s demo video (Loom or native recording)
- [ ] Optional: architecture still for LinkedIn Featured media

Store assets outside the repo or under a private folder; commit only if they contain no secrets.

---

## 4. Public GitHub hygiene

- [ ] Push a clean public repo with [README.md](../README.md) as the landing page
- [ ] Confirm `.env.local` and secrets are **gitignored** and never committed
- [ ] Confirm account IDs / real KB IDs / Cognito IDs were redacted (placeholders in configs and examples)—see sanitization in this PR/workstream
- [ ] Link [docs/portfolio-copy.md](portfolio-copy.md) from the README for collaborators (optional)
- [ ] Add Topics on GitHub: `rag`, `aws`, `bedrock`, `lambda`, `nextjs`, `python`

Suggested About blurb (GitHub):

> Document-scoped RAG on AWS Bedrock + S3 Vectors: async SQS/Lambda ingestion, Cognito-authenticated query API, Next.js chat UI with citations.

---

## 5. Public links matrix

Fill in when ready; use the same URLs everywhere.

| Channel | URL | Status |
|---------|-----|--------|
| Live demo | _pending_ | |
| GitHub | _pending_ | |
| Demo video | _pending_ | |
| Architecture image | _pending_ | |

---

## 6. Final copy pass

- [ ] Resume project block uses Jul 2026 (or your start month) and ≥1 deployable link when available
- [ ] LinkedIn Featured project uses [portfolio-copy.md](portfolio-copy.md) description
- [ ] Portfolio page pasted from portfolio case study section
- [ ] No AWS account ID, KB ID, Cognito ID, or real bucket name in any public text
- [ ] Framing is “production-style personal project,” not “enterprise SaaS”

---

## Optional polish

- [ ] Root `docs/architecture.md` long-form write-up for senior interview prep
- [ ] Pin the GitHub repo on your profile
- [ ] Add “Open to work” / featured skills that match [portfolio-copy.md](portfolio-copy.md) skill list
