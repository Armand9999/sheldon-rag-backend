import hashlib
import os
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

TABLE_NAME = os.environ["RATE_LIMIT_TABLE_NAME"]
TTL_DAYS = int(os.environ.get("RATE_LIMIT_TTL_DAYS", "7"))
DAILY_QUERY_LIMIT = int(os.environ.get("DAILY_QUERY_LIMIT", "10"))

dynamodb = boto3.client("dynamodb")


class RateLimitExceeded(Exception):
    def __init__(self, *, reset_at: str, retry_after: int) -> None:
        super().__init__("daily query limit exceeded")
        self.reset_at = reset_at
        self.retry_after = retry_after


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _day_key(now: datetime) -> str:
    return now.strftime("%Y-%m-%d")


def _document_key(document_uri: str) -> str:
    return hashlib.sha256(document_uri.encode()).hexdigest()[:16]


def next_utc_midnight(now: datetime | None = None) -> datetime:
    current = now or _utc_now()
    tomorrow = current.date() + timedelta(days=1)
    return datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=timezone.utc)


def consume_daily_quota(
    user_id: str,
    document_uri: str,
    request_id: str | None = None,
) -> dict:
    """
    Atomically consume one query for the user/document on the current UTC day.

    Uses PutItem into numbered slots (1..DAILY_QUERY_LIMIT) so it works with
    dynamodb:PutItem alone (no UpdateItem required on the Lambda role).

    Raises RateLimitExceeded once the per-document daily quota is exhausted.
    """
    now = _utc_now()
    day = _day_key(now)
    reset_at = next_utc_midnight(now)
    retry_after = max(int((reset_at - now).total_seconds()), 1)
    expires_at = int((now + timedelta(days=TTL_DAYS)).timestamp())
    doc_key = _document_key(document_uri)

    last_error: ClientError | None = None
    for slot in range(1, DAILY_QUERY_LIMIT + 1):
        item = {
            "pk": {"S": f"USER#{user_id}"},
            "sk": {"S": f"DAY#{day}#DOC#{doc_key}#SLOT#{slot:02d}"},
            "userId": {"S": user_id},
            "day": {"S": day},
            "documentUri": {"S": document_uri},
            "slot": {"N": str(slot)},
            "createdAt": {"S": now.isoformat().replace("+00:00", "Z")},
            "expiresAt": {"N": str(expires_at)},
        }
        if request_id:
            item["requestId"] = {"S": request_id}

        try:
            dynamodb.put_item(
                TableName=TABLE_NAME,
                Item=item,
                ConditionExpression="attribute_not_exists(pk)",
            )
            return {
                "userId": user_id,
                "documentUri": document_uri,
                "day": day,
                "queryCount": slot,
                "remaining": max(DAILY_QUERY_LIMIT - slot, 0),
                "resetAt": reset_at.isoformat().replace("+00:00", "Z"),
            }
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                last_error = e
                continue
            raise

    raise RateLimitExceeded(
        reset_at=reset_at.isoformat().replace("+00:00", "Z"),
        retry_after=retry_after,
    ) from last_error
