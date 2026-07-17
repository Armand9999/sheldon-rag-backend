import os
import time
import logging
import json
from datetime import datetime, timezone
from write_manifest import write_manifest

logger = logging.getLogger()

BACKOFF_BASE   = 5    # seconds
BACKOFF_CAP    = 60   # seconds
DEADLINE_BUFFER = 30  # seconds safety margin before Lambda expires

BUCKET    = os.environ["BUCKET_NAME"]
QUEUE_URL = os.environ["QUEUE_URL"]
KB_ID = os.environ["KNOWLEDGE_BASE_ID"]
DS_ID  = os.environ["DATA_SOURCE_ID"]
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "3"))

def poll_ingestion_job(
    bedrock, context, sqs, s3,
    job_id: str, doc_id: str, manifest: dict, receipt_handle: str
) -> None:
    """
    Polls GetIngestionJob until terminal status or Lambda deadline.
    Mutates manifest and handles SQS message on exit.
    """
    deadline_ms = context.get_remaining_time_in_millis() - (DEADLINE_BUFFER * 1000)
    attempt = 0

    while True:
        remaining_ms = context.get_remaining_time_in_millis()

        # --- deadline guard ---
        if remaining_ms < DEADLINE_BUFFER * 1000:
            
            logger.warning(json.dumps({
                "event": "deadline approaching",
                "doc_id": doc_id,
                "job_id": job_id
            }))
            # job is still running in Bedrock — leave manifest as INGESTING
            # SQS will redeliver; next invocation resumes from job_id
            raise DeadlineApproaching("lambda timeout before job completed")

        # --- call Bedrock ---
        try:
            resp = bedrock.get_ingestion_job(
                knowledgeBaseId=KB_ID,
                dataSourceId=DS_ID,
                ingestionJobId=job_id,
            )
        except bedrock.exceptions.ThrottlingException:
            sleep = min(BACKOFF_BASE * (2 ** attempt), BACKOFF_CAP)
            logger.warning("throttled_get_job, retrying", sleep=sleep)
            time.sleep(sleep)
            attempt += 1
            continue

        job    = resp["ingestionJob"]
        status = job["status"]

        # --- terminal: success ---
        if status == "COMPLETE":
            chunk_count = (
                job.get("statistics", {})
                   .get("numberOfNewDocumentsIndexed", 0)
            )
            if chunk_count == 0:
                _handle_failure(
                    s3, doc_id, manifest,
                    error="job COMPLETE but 0 chunks indexed — likely empty or unreadable document"
                )
                raise ZeroChunksIndexed(doc_id)

            write_manifest(s3, doc_id,
                           status="COMPLETE",
                           chunk_count=chunk_count,
                           ingestion_completed_at=utcnow())
            sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
            logger.info("ingestion_complete", doc_id=doc_id, chunks=chunk_count)
            return

        # --- terminal: failure ---
        if status == "FAILED":
            raw_reasons = job.get("failureReasons", [])
            reasons = "; ".join(
                r if isinstance(r, str) else r.get("failureMessage", "unknown")
                for r in raw_reasons
            )
            _handle_failure(s3, doc_id, manifest, error=reasons)
            raise IngestionJobFailed(reasons)

        # --- non-terminal: IN_PROGRESS / STARTING ---
        sleep = min(BACKOFF_BASE * (2 ** attempt), BACKOFF_CAP)
        logger.debug("job_in_progress", doc_id=doc_id, attempt=attempt, sleep=sleep)
        time.sleep(sleep)
        attempt += 1


def _handle_failure(s3, doc_id: str, manifest: dict, error: str) -> None:
    retry_count = manifest.get("retry_count", 0) + 1
    write_manifest(s3, doc_id,
                   status="FAILED",
                   error=error,
                   retry_count=retry_count)
    if retry_count >= MAX_RETRIES:
        s3.copy_object(
            Bucket=BUCKET,
            CopySource={"Bucket": BUCKET, "Key": manifest["s3_key"]},
            Key="failed/" + manifest["s3_key"],
        )
        logger.error("max_retries_exceeded", doc_id=doc_id, error=error)


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class DeadlineApproaching(Exception): pass
class IngestionJobFailed(Exception):  pass
class ZeroChunksIndexed(Exception):   pass
