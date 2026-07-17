import os
import json
import boto3
from datetime import datetime, timezone

BUCKET    = os.environ["BUCKET_NAME"]
s3 = boto3.client("s3")

def write_manifest(s3, doc_id: str, **updates) -> dict:
    """
    Write or update the manifest JSON for a document.
    
    Args:
        s3: boto3 S3 client
        doc_id: document ID (used as the key)
        **updates: keyword arguments to merge into the manifest
                   (status, s3_bucket, s3_key, etag, etc.)
    
    Returns:
        The updated manifest dict
    """
    key = f"manifest/{doc_id}.json"
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    # Try to load existing manifest, fall back to blank template
    try:
        obj = s3.get_object(Bucket=BUCKET, Key=key)
        manifest = json.loads(obj["Body"].read())
    except s3.exceptions.NoSuchKey:
        manifest = {
            "document_id": doc_id,
            "status": None,
            "s3_bucket": None,
            "s3_key": None,
            "etag": None,
            "file_size_bytes": None,
            "retry_count": 0,
            "job_id": None,
            "lambda_request_id": None,
            "created_at": now,
            "updated_at": now,
            "ingestion_started_at": None,
            "ingestion_completed_at": None,
            "chunk_count": None,
            "error": None,
        }

    # Merge in any updates (status, job_id, error, etc.)
    manifest.update(updates)
    manifest["updated_at"] = now

    # Write back to S3
    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=json.dumps(manifest, default=str),
        ContentType="application/json",
    )
    return manifest
