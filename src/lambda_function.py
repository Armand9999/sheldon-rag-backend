import os
import json
import logging
import boto3
from botocore.exceptions import ClientError
from parse_sqs_message import parse_sqs_message
from idempotency_check import check_idempotency
from start_ingestion_job import start_ingestion_job
from poll_ingestion_job import poll_ingestion_job, _handle_failure, utcnow
from write_manifest import write_manifest
from validate_index import validate_s3_vectors_index, S3VectorsIndexMisconfigured




# ── logging ───────────────────────────────────────────────────────────────────
logger = logging.getLogger()
# logger.setLevel(logging.INFO)


# ── clients (initialised outside handler for Lambda reuse) ────────────────────
s3      = boto3.client("s3")
sqs     = boto3.client("sqs")
bedrock = boto3.client("bedrock-agent")

def _s3vectors_client():
    try:
        return boto3.client("s3vectors")
    except Exception:
        return None

# ── env vars ──────────────────────────────────────────────────────────────────
BUCKET    = os.environ["BUCKET_NAME"]
QUEUE_URL = os.environ["QUEUE_URL"]
KB_ID     = os.environ["KNOWLEDGE_BASE_ID"]
DS_ID     = os.environ["DATA_SOURCE_ID"]
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "3"))


# ── exceptions ────────────────────────────────────────────────────────────────
class RetryLater(Exception):          pass
class ImmediateJobFailure(Exception): pass
class DeadlineApproaching(Exception): pass
class IngestionJobFailed(Exception):  pass
class ZeroChunksIndexed(Exception):   pass


# ── handler ───────────────────────────────────────────────────────────────────
def handler(event: dict, context) -> None:
    receipt_handle = event["Records"][0]["receiptHandle"]

    # ── step 1: parse ─────────────────────────────────────────────────────────
    parsed = parse_sqs_message(event)
    if parsed is None:
        # non-ObjectCreated event — delete and exit cleanly
        sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
        return

    bucket      = parsed["bucket"]
    key         = parsed["key"]
    etag        = parsed["etag"]
    size        = parsed["file_size_bytes"]
    doc_id      = parsed["document_id"]

    logger.info("processing_document", doc_id=doc_id, key=key)

    # ── step 2: idempotency check ─────────────────────────────────────────────
    try:
        decision = check_idempotency(
            s3, sqs, bedrock, doc_id, receipt_handle
        )
    except RetryLater:
        # QUEUED manifest is recent — extend visibility, exit without failing
        sqs.change_message_visibility(
            QueueUrl=QUEUE_URL,
            ReceiptHandle=receipt_handle,
            VisibilityTimeout=300,
        )
        logger.info(json.dumps({
            "event": "backing_off_recent_queued",
            "doc_id": doc_id,
        }))
        return

    if decision == "skip":
        logger.info("skipped_duplicate", doc_id=doc_id)
        return

    # ── step 3: write manifest → QUEUED ───────────────────────────────────────
    manifest = write_manifest(
        s3, doc_id,
        status            = "QUEUED",
        s3_bucket         = bucket,
        s3_key            = key,
        etag              = etag,
        file_size_bytes   = size,
        retry_count       = 0,
        lambda_request_id = context.aws_request_id,
    )

    # ── step 3.5: copy native document to processed/ ─────────────────────
    try:
        s3.copy_object(
            Bucket=BUCKET,
            CopySource={"Bucket": bucket, "Key": key},
            Key=f"processed/{key.split('/')[-1]}",  # copy just the filename, not full path
        )
        logger.info(f"document_copied: from=intake/native/{key.split('/')[-1]} to=processed/")
    except ClientError as e:
        logger.error(f"copy_failed: {str(e)}")
        raise

    # ── step 3.9: validate S3 Vectors index config ───────────────────────────
    # Guards against the S3 Vectors 2048-byte filterable-metadata limit: Bedrock
    # writes chunk text to AMAZON_BEDROCK_TEXT, which must be non-filterable.
    index_validation = validate_s3_vectors_index(
        bedrock, _s3vectors_client(), kb_id=KB_ID,
    )
    if index_validation.get("status") == "misconfigured":
        message = (
            "S3 Vectors index misconfigured for Bedrock ingestion: missing "
            f"nonFilterableMetadataKeys {index_validation.get('missing_non_filterable_keys')}. "
            "Recreate the index with AMAZON_BEDROCK_TEXT and AMAZON_BEDROCK_METADATA "
            "as non-filterable metadata keys, then point the knowledge base to the new index."
        )
        write_manifest(s3, doc_id, status="FAILED", error=message)
        sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
        logger.error(json.dumps({"event": "s3_vectors_index_misconfigured", **index_validation}))
        raise S3VectorsIndexMisconfigured(index_validation)

    # ── step 4: start ingestion job ───────────────────────────────────────────
    try:
        retry_count = manifest.get("retry_count", 0)
        job_id = start_ingestion_job(doc_id, retry_count)
    except ImmediateJobFailure as e:
        # config error — retrying will not help
        write_manifest(s3, doc_id, status="FAILED", error=str(e))
        sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
        logger.error("immediate_job_failure", doc_id=doc_id, error=str(e))
        _emit_metric("ImmediateJobFailure")
        return
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("ThrottlingException", "ServiceUnavailableException"):
            raise  # let SQS retry
        raise

    manifest = write_manifest(
        s3, doc_id,
        status               = "INGESTING",
        job_id               = job_id,
        ingestion_started_at = utcnow(),
    )
    logger.info("job_started", doc_id=doc_id, job_id=job_id)

    # ── step 5: poll and finalise ─────────────────────────────────────────────
    try:
        poll_ingestion_job(
            bedrock, context, sqs, s3,
            job_id, doc_id, manifest, receipt_handle,
        )
        logger.info("ingestion_succeeded", doc_id=doc_id)

    except DeadlineApproaching:
        # Bedrock job is still running — leave INGESTING in manifest
        # SQS redelivers; next invocation resumes from job_id
        logger.warning("deadline_hit_job_still_running", doc_id=doc_id)
        raise  # do NOT delete SQS message

    except (IngestionJobFailed, ZeroChunksIndexed) as e:
        # manifest already written as FAILED inside poll_ingestion_job
        logger.error("ingestion_failed", doc_id=doc_id, error=str(e))
        raise  # let SQS manage retry / DLQ routing


# ── helpers ───────────────────────────────────────────────────────────────────
def _emit_metric(name: str) -> None:
    import boto3
    cw = boto3.client("cloudwatch")
    cw.put_metric_data(
        Namespace  = "RAG/Ingestion",
        MetricData = [{"MetricName": name, "Value": 1, "Unit": "Count"}],
    )
