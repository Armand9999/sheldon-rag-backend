import os
import json
from datetime import datetime, timedelta, timezone
from write_manifest import write_manifest
from poll_ingestion_job import _handle_failure, utcnow, ZeroChunksIndexed
import logging

logger = logging.getLogger(__name__)


MAX_RETRIES = 3
QUEUED_STALE_MINUTES = 5
MANIFEST_PREFIX = "manifest/"

BUCKET    = os.environ["BUCKET_NAME"]
QUEUE_URL = os.environ["QUEUE_URL"]
KB_ID     = os.environ["KNOWLEDGE_BASE_ID"]
DS_ID     = os.environ["DATA_SOURCE_ID"]

def check_idempotency(s3, sqs, bedrock, doc_id, receipt_handle):
    """
    Returns "proceed" or "skip". Raises RetryLater to back off without failing.
    """
    key = f"{MANIFEST_PREFIX}{doc_id}.json"

    try:
        obj = s3.get_object(Bucket=BUCKET, Key=key)
        manifest = json.loads(obj["Body"].read())
    except s3.exceptions.NoSuchKey:
        return "proceed"   # not found → new document

    status = manifest["status"]

    if status == "COMPLETE":
        logger.info("duplicate_delivery", doc_id=doc_id)
        sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
        return "skip"

    if status == "QUEUED":
        age = datetime.now(timezone.utc) - datetime.fromisoformat(manifest["updated_at"])
        if age < timedelta(minutes=QUEUED_STALE_MINUTES):
            sqs.change_message_visibility(
                QueueUrl=QUEUE_URL,
                ReceiptHandle=receipt_handle,
                VisibilityTimeout=300
            )
            raise RetryLater("QUEUED manifest is recent, backing off")
        return "proceed"   # stale QUEUED — previous Lambda died

    if status == "INGESTING":
        job = bedrock.get_ingestion_job(
            knowledgeBaseId=KB_ID,
            dataSourceId=DS_ID,
            ingestionJobId=manifest["job_id"]
        )["ingestionJob"]
        if job["status"] == "IN_PROGRESS":
            sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
            return "skip"
        elif job["status"] == "COMPLETE":
            chunk_count = (
                job.get("statistics", {})
                .get("numberOfNewDocumentsIndexed", 0)
            )
            if chunk_count == 0:
                _handle_failure(s3, doc_id, manifest, 
                            error="job COMPLETE but 0 chunks indexed")
                sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
                raise ZeroChunksIndexed(doc_id)
            
            write_manifest(s3, doc_id,
                        status="COMPLETE",
                        chunk_count=chunk_count,
                        ingestion_completed_at=utcnow())
            sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
            logger.info(f"ingestion_complete: doc_id={doc_id} chunks={chunk_count}")
            return
        return "proceed"   # job FAILED — re-ingest

    if status == "FAILED":
        if manifest["retry_count"] >= MAX_RETRIES:
            s3.copy_object(
                Bucket=BUCKET,
                CopySource={"Bucket": BUCKET, "Key": manifest["s3_key"]},
                Key="failed/" + manifest["s3_key"]
            )
            sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
            return "skip"
        write_manifest(s3, doc_id, status="QUEUED",
                       retry_count=manifest["retry_count"] + 1)
        return "proceed"

    return "proceed"   # unknown status — safe fallback
