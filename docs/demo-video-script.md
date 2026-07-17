# Demo video script & screenshot shot list

Use this when recording Sheldon for LinkedIn, portfolio, and recruiter packets. Target length: **45–90 seconds** (tight cut: 30–60s for LinkedIn).

---

## Pre-flight

- [ ] Chat app reachable (local or deployed)
- [ ] Demo Cognito user ready (shareable credentials or temp password reset documented offline only)
- [ ] One clean sample PDF ready (public-domain or your own writing; no private employer docs)
- [ ] Browser zoom ~110%, dark/light theme consistent, no `.env` or tokens visible in DevTools
- [ ] Clear chat history / start with empty state for a clean first impression

---

## Screenshot shot list (4–6 stills)

| # | Shot | What to capture | Filename suggestion |
|---|------|-----------------|---------------------|
| 1 | Login | Sheldon brand + sign-in form | `01-login.png` |
| 2 | Empty / upload | Upload area + architecture diagram (if visible) | `02-upload.png` |
| 3 | Ingesting | Pipeline status / “INGESTING” progress | `03-ingesting.png` |
| 4 | Ready to ask | Document selected, COMPLETE, suggested prompts | `04-ready.png` |
| 5 | Answer + citations | Assistant message with citation cards / scores | `05-answer-citations.png` |
| 6 | Architecture | Full in-app architecture diagram | `06-architecture.png` |

Tips: Crop to the app chrome; avoid OS taskbars and personal bookmarks. Prefer 16:9 or 4:3.

---

## Video script (≈75 seconds)

### Beat 1 — Hook (0:00–0:08)

**On screen:** Login or home with Sheldon branding.  
**Say (optional VO):** “Sheldon is a document intelligence app I built on AWS—upload a PDF, then ask questions grounded in that file only.”

### Beat 2 — Upload (0:08–0:22)

**Action:** Sign in (cut if credentials must stay private—jump to already-signed-in), pick PDF, upload.  
**Show:** Intake / upload confirmation.  
**VO:** “Ingestion is async: S3 triggers SQS, a Lambda starts a Bedrock Knowledge Base sync into S3 Vectors.”

### Beat 3 — Ingest wait (0:22–0:35)

**Action:** Status polling until COMPLETE (speed-up 2–4× if wait is long; caption “sped up”).  
**Show:** Live pipeline steps if the UI animates them.  
**VO:** “Manifest state tracks QUEUED, INGESTING, then COMPLETE.”

### Beat 4 — Ask (0:35–0:55)

**Action:** Type a concrete question about the PDF (e.g. “Summarize the main sections” or a factual ask from your sample doc). Submit.  
**Show:** Loading briefly, then full answer. Expand citations.  
**VO:** “The query Lambda retrieves chunks for this document only, then Nova Micro generates a grounded answer with citations.”

### Beat 5 — Close (0:55–1:15)

**Action:** Scroll citations / relevance scores; cut to architecture diagram.  
**VO:** “Auth via Cognito, rate limits in DynamoDB, full stack on AWS. Links in the description.”  
**End card (2s):** Project name + GitHub / Demo URLs (placeholders until live).

---

## LinkedIn packaging

1. Upload vertical or landscape cut to LinkedIn native video, or link Loom URL.
2. Paste launch post from [portfolio-copy.md](portfolio-copy.md).
3. First comment: one-line stack + “happy to walk through architecture.”

### Caption timestamps (optional)

```
0:00 Intro
0:08 Upload
0:22 Ingest
0:35 Ask + citations
0:55 Architecture
```

---

## Do not film

- AWS Console with account ID in the URL bar (blur or crop)
- Network tab with JWT or API keys
- Real Cognito passwords typed on screen (pre-auth or mock)
- Documents containing PII or proprietary text you cannot publish
