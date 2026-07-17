import os, hashlib, logging
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
bedrock = boto3.client("bedrock-agent")

KB_ID = os.environ["KNOWLEDGE_BASE_ID"]
DS_ID = os.environ["DATA_SOURCE_ID"]


class ImmediateJobFailure(Exception):
    pass


def start_ingestion_job(doc_id: str, retry_count: int) -> str:
    """
    Calls StartIngestionJob and returns the job_id.
    Raises ImmediateJobFailure on config errors.
    Raises ClientError on transient errors (let SQS handle retry).
    """
    client_token = hashlib.md5(
        f"{doc_id}:{retry_count}".encode()
    ).hexdigest() + "0"

    try:
        response = bedrock.start_ingestion_job(
            knowledgeBaseId=KB_ID,
            dataSourceId=DS_ID,
            clientToken=client_token,
        )
    except ClientError as e:
        code = e.response["Error"]["Code"]

        if code == "ConflictException":
            # a job is already running — find it and return its ID
            logger.warning("job_conflict, polling existing job", doc_id=doc_id)
            return _get_running_job_id()

        if code in ("ThrottlingException", "ServiceUnavailableException"):
            # transient — let SQS visibility timeout retry
            raise

        if code in ("ValidationException", "ResourceNotFoundException"):
            # config error — retrying will not help
            raise ImmediateJobFailure(f"{code}: {e}") from e

        raise  # unknown error, surface it

    job = response["ingestionJob"]

    if job["status"] == "FAILED":
        raise ImmediateJobFailure(f"job failed immediately: {job}")

    return job["ingestionJobId"]


def _get_running_job_id() -> str:
    """
    When ConflictException fires, retrieve the currently running job's ID
    by listing jobs filtered to IN_PROGRESS status.
    """
    resp = bedrock.list_ingestion_jobs(
        knowledgeBaseId=KB_ID,
        dataSourceId=DS_ID,
        filters=[{"attribute": "STATUS", "operator": "EQ",
                  "values": ["IN_PROGRESS"]}],
        maxResults=1,
    )
    jobs = resp.get("ingestionJobSummaries", [])
    if not jobs:
        # race: the conflicting job finished between the two calls — safe to retry
        raise ClientError({"Error": {"Code": "RetryAfterConflict"}}, "ListIngestionJobs")
    return jobs[0]["ingestionJobId"]
