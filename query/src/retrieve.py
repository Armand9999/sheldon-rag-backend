import os
import logging
import json
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()

KNOWLEDGE_BASE_ID = os.environ["KNOWLEDGE_BASE_ID"]
MODEL_ARN = os.environ["MODEL_ARN"]
NUMBER_OF_RESULTS = int(os.environ.get("NUMBER_OF_RESULTS", "5"))
# Over-fetch then filter by exact S3 URI (S3 Vectors does not expose
# x-amz-bedrock-kb-source-uri as filterable metadata on this index).
RETRIEVE_CANDIDATE_COUNT = int(os.environ.get("RETRIEVE_CANDIDATE_COUNT", "50"))
BUCKET_NAME = os.environ.get("BUCKET_NAME", "")

bedrock_agent_runtime = boto3.client("bedrock-agent-runtime")
bedrock_runtime = boto3.client("bedrock-runtime")


class NoDocumentChunksError(Exception):
    """Raised when retrieval returns no chunks for the requested document."""


def normalize_source_uri(document_key: str, bucket: str | None = None) -> str:
    """
    Normalize client document identifiers to a full S3 URI.

    Accepts:
      - s3://bucket/processed/file.pdf
      - processed/file.pdf
      - /processed/file.pdf
      - file.pdf  (treated as processed/file.pdf)
    """
    value = (document_key or "").strip()
    if not value:
        raise ValueError("documentKey is required")

    if value.startswith("s3://"):
        return value

    key = value.lstrip("/")
    if not key.startswith("processed/"):
        key = f"processed/{key.split('/')[-1]}"

    bucket_name = bucket or BUCKET_NAME
    return f"s3://{bucket_name}/{key}"


def retrieve_and_generate(
    query: str,
    *,
    source_uri: str,
    session_id: str | None = None,
) -> dict:
    """
    Retrieve from the KB, keep only chunks for source_uri, then generate an answer.

    session_id is accepted for API compatibility but not used by this path
    (Retrieve + Converse is document-scoped and does not continue Bedrock RAG sessions).
    """
    del session_id  # unused for document-scoped path

    chunks = retrieve_document_chunks(query, source_uri)
    if not chunks:
        raise NoDocumentChunksError(source_uri)

    answer = generate_answer(query, chunks)
    return {
        "answer": answer,
        "citations": [
            {
                "source": c["uri"],
                "excerpt": (c["text"] or "")[:500],
                "score": c.get("score"),
            }
            for c in chunks[:NUMBER_OF_RESULTS]
        ],
        "sessionId": None,
        "documentUri": source_uri,
    }


def retrieve_document_chunks(query: str, source_uri: str) -> list[dict]:
    try:
        response = bedrock_agent_runtime.retrieve(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            retrievalQuery={"text": query},
            retrievalConfiguration={
                "vectorSearchConfiguration": {
                    "numberOfResults": RETRIEVE_CANDIDATE_COUNT,
                }
            },
        )
    except ClientError as e:
        logger.error("retrieve_failed", extra={"error": str(e), "source_uri": source_uri})
        raise

    matched = []
    for item in response.get("retrievalResults", []):
        uri = (
            item.get("location", {})
            .get("s3Location", {})
            .get("uri", "")
        )
        if uri != source_uri:
            continue
        text = item.get("content", {}).get("text", "") or ""
        matched.append({
            "uri": uri,
            "text": text,
            "score": item.get("score"),
        })
        if len(matched) >= NUMBER_OF_RESULTS:
            break
    return matched


def generate_answer(query: str, chunks: list[dict]) -> str:
    context = "\n\n".join(
        f"[Source {i + 1}]\n{c['text']}" for i, c in enumerate(chunks)
    )
    user_prompt = (
        "You are a helpful assistant. Answer the question using ONLY the "
        "document excerpts below. If the excerpts do not contain enough "
        "information, say you cannot find it in the document.\n\n"
        f"Question:\n{query}\n\n"
        f"Document excerpts:\n{context}"
    )

    # MODEL_ARN is foundation-model/...; Converse needs the model id suffix.
    model_id = MODEL_ARN.split("foundation-model/")[-1]

    try:
        response = bedrock_runtime.converse(
            modelId=model_id,
            messages=[
                {
                    "role": "user",
                    "content": [{"text": user_prompt}],
                }
            ],
            inferenceConfig={
                "maxTokens": 1024,
                "temperature": 0.2,
            },
        )
    except ClientError as e:
        logger.error("converse_failed", extra={"error": str(e)})
        raise

    parts = response.get("output", {}).get("message", {}).get("content", [])
    texts = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
    return "\n".join(texts).strip()
