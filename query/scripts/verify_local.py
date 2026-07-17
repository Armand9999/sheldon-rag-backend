# Verify query pipeline (local retrieve + generate test)
# Run: python query/scripts/verify_local.py
# Requires: KNOWLEDGE_BASE_ID, BUCKET_NAME, and AWS credentials with Bedrock access.

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

if not os.environ.get("KNOWLEDGE_BASE_ID"):
    raise SystemExit("Set KNOWLEDGE_BASE_ID before running verify_local.py")
if not os.environ.get("BUCKET_NAME"):
    raise SystemExit("Set BUCKET_NAME before running verify_local.py")

os.environ.setdefault(
    "MODEL_ARN",
    "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-micro-v1:0",
)
os.environ.setdefault("NUMBER_OF_RESULTS", "5")

from retrieve import normalize_source_uri, retrieve_and_generate

QUERY = os.environ.get("VERIFY_QUERY", "What are the main topics in this document?")
DOCUMENT_KEY = os.environ.get("VERIFY_DOCUMENT_KEY", "processed/sample.pdf")
SOURCE_URI = normalize_source_uri(DOCUMENT_KEY)

result = retrieve_and_generate(QUERY, source_uri=SOURCE_URI)

assert result["answer"], "answer must be non-empty"
print("PASS: answer received ({} chars)".format(len(result["answer"])))
print("PASS: citations count = {}".format(len(result["citations"])))
if result["citations"]:
    print("PASS: first citation source = {}".format(result["citations"][0].get("source", "")[:80]))
print("sessionId:", result.get("sessionId"))
print(json.dumps({"answer_preview": result["answer"][:200]}, indent=2))
