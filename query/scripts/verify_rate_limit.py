"""Verify daily rate limiting against DynamoDB (requires RATE_LIMIT_TABLE_NAME).

Does not call Bedrock. Simulates 10 allowed consumes + 11th blocked for one user/document,
and success for a second distinct document.
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

os.environ.setdefault("RATE_LIMIT_TABLE_NAME", "rag-query-daily-limits")
os.environ.setdefault("DAILY_QUERY_LIMIT", "10")

from rate_limit import DAILY_QUERY_LIMIT, RateLimitExceeded, consume_daily_quota


def main() -> None:
    user_a = f"test-user-a-{uuid.uuid4().hex[:8]}"
    doc_a = f"s3://bucket/processed/verify-{uuid.uuid4().hex[:8]}.pdf"
    doc_b = f"s3://bucket/processed/verify-{uuid.uuid4().hex[:8]}.pdf"

    for i in range(DAILY_QUERY_LIMIT):
        result = consume_daily_quota(user_a, doc_a, request_id=f"verify-{i}")
        print(f"PASS: consume {i + 1}/{DAILY_QUERY_LIMIT} for user A doc A:", result)

    try:
        consume_daily_quota(user_a, doc_a, request_id="verify-limit")
        print("FAIL: 11th consume for user A doc A should have raised RateLimitExceeded")
        sys.exit(1)
    except RateLimitExceeded as e:
        print(
            "PASS: 11th consume for user A doc A blocked.",
            f"resetAt={e.reset_at}",
            f"retry_after={e.retry_after}",
        )

    second_doc = consume_daily_quota(user_a, doc_b, request_id="verify-other-doc")
    print("PASS: first consume for user A doc B:", second_doc)
    print("All rate-limit checks passed.")


if __name__ == "__main__":
    main()
