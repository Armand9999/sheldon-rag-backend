import json
import logging
import os
import boto3
from botocore.exceptions import ClientError
from rate_limit import DAILY_QUERY_LIMIT, RateLimitExceeded, consume_daily_quota
from retrieve import (
    NoDocumentChunksError,
    generate_answer,
    normalize_source_uri,
    retrieve_document_chunks,
)

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")
BUCKET_NAME = os.environ.get("BUCKET_NAME", "")

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "POST,OPTIONS",
}


def handler(event: dict, context) -> dict:
    method = event.get("requestContext", {}).get("http", {}).get("method", "")

    if method == "OPTIONS":
        return _response(200, {"ok": True})

    if method != "POST":
        return _response(405, {"error": f"Method {method} not allowed. Use POST."})

    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _response(400, {"error": "Invalid JSON body"})

    query = (body.get("query") or body.get("message") or "").strip()
    if not query:
        return _response(400, {"error": "query is required"})

    document_key = (
        body.get("documentKey")
        or body.get("s3Key")
        or body.get("sourceUri")
        or body.get("document")
        or ""
    )
    if not str(document_key).strip():
        return _response(
            400,
            {
                "error": "documentKey is required",
                "hint": "Pass the processed/ object key, e.g. processed/1784047695545-parish-history.pdf",
            },
        )

    try:
        source_uri = normalize_source_uri(str(document_key), bucket=BUCKET_NAME)
    except ValueError as e:
        return _response(400, {"error": str(e)})

    exists, head_error = _document_exists(source_uri)
    if not exists:
        body = {
            "error": "document not found in processed/",
            "documentUri": source_uri,
        }
        if head_error:
            body["hint"] = head_error
        return _response(404, body)

    user_id = _extract_user_id(event)
    if not user_id:
        return _response(401, {"error": "Unauthorized: missing Cognito user identity"})

    try:
        chunks = retrieve_document_chunks(query, source_uri)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("ThrottlingException", "ServiceUnavailableException"):
            return _response(503, {"error": "Service temporarily unavailable. Retry later."})
        logger.exception("retrieve_error")
        return _response(500, {"error": "Internal error retrieving document chunks."})

    if not chunks:
        return _response(
            404,
            {
                "error": "no indexed content found for document",
                "documentUri": source_uri,
                "hint": "Confirm the file was ingested successfully into the knowledge base.",
            },
        )

    request_id = getattr(context, "aws_request_id", None)
    try:
        consume_daily_quota(user_id, source_uri, request_id=request_id)
    except RateLimitExceeded as e:
        return _response(
            429,
            {
                "error": "daily query limit exceeded",
                "limit": DAILY_QUERY_LIMIT,
                "resetAt": e.reset_at,
            },
            extra_headers={"Retry-After": str(e.retry_after)},
        )
    except ClientError:
        logger.exception("rate_limit_dynamodb_error")
        return _response(500, {"error": "Internal error enforcing rate limit."})

    try:
        answer = generate_answer(query, chunks)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code == "ValidationException":
            return _response(400, {"error": str(e)})
        if code in ("ThrottlingException", "ServiceUnavailableException"):
            return _response(503, {"error": "Service temporarily unavailable. Retry later."})
        logger.exception("generate_error")
        return _response(500, {"error": "Internal error generating answer."})
    except Exception:
        logger.exception("unexpected_error")
        return _response(500, {"error": "Internal server error."})

    return _response(
        200,
        {
            "answer": answer,
            "citations": [
                {
                    "source": c["uri"],
                    "excerpt": (c["text"] or "")[:500],
                    "score": c.get("score"),
                }
                for c in chunks
            ],
            "sessionId": body.get("sessionId"),
            "documentUri": source_uri,
        },
    )


def _document_exists(source_uri: str) -> tuple[bool, str | None]:
    """Check the processed/ object exists before calling Bedrock.

    Returns (exists, error_hint). error_hint is set when the check fails
    for a reason other than a clean missing-object response.
    """
    without_scheme = source_uri[len("s3://"):]
    bucket, _, key = without_scheme.partition("/")
    if not bucket or not key:
        return False, "invalid document URI"
    try:
        s3.head_object(Bucket=bucket, Key=key)
        return True, None
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("404", "NoSuchKey", "NotFound"):
            return False, None
        logger.warning("head_object_failed", extra={"error": str(e), "uri": source_uri})
        return False, f"S3 head_object failed ({code})"


def _extract_user_id(event: dict) -> str | None:
    """Read Cognito identity from HTTP API JWT authorizer claims."""
    claims = (
        event.get("requestContext", {})
        .get("authorizer", {})
        .get("jwt", {})
        .get("claims", {})
    )
    user_id = claims.get("sub") or claims.get("username")
    if isinstance(user_id, str):
        user_id = user_id.strip()
        return user_id or None
    return None


def _response(status_code: int, body: dict, extra_headers: dict | None = None) -> dict:
    headers = dict(CORS_HEADERS)
    if extra_headers:
        headers.update(extra_headers)
    return {
        "statusCode": status_code,
        "headers": headers,
        "body": json.dumps(body),
    }
