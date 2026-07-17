"""Unit-level verification of rate limit module with a fake DynamoDB client."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from botocore.exceptions import ClientError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ["RATE_LIMIT_TABLE_NAME"] = "rag-query-daily-limits"
os.environ["DAILY_QUERY_LIMIT"] = "10"
os.environ.setdefault("KNOWLEDGE_BASE_ID", "test-knowledge-base-id")
os.environ.setdefault(
    "MODEL_ARN",
    "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-micro-v1:0",
)
os.environ.setdefault("NUMBER_OF_RESULTS", "5")

import rate_limit
from rate_limit import RateLimitExceeded


DOC_A = "s3://bucket/processed/doc-a.pdf"
DOC_B = "s3://bucket/processed/doc-b.pdf"


class FakeDynamoDb:
    def __init__(self):
        self.items = {}

    def put_item(self, *, TableName, Item, ConditionExpression):
        pk = Item["pk"]["S"]
        sk = Item["sk"]["S"]
        key = (pk, sk)
        if ConditionExpression == "attribute_not_exists(pk)" and key in self.items:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException", "Message": "exists"}},
                "PutItem",
            )
        self.items[key] = Item
        return {}


class RateLimitTests(unittest.TestCase):
    def test_ten_queries_allowed_eleventh_blocked(self):
        fake = FakeDynamoDb()
        with patch.object(rate_limit, "dynamodb", fake):
            for i in range(10):
                result = rate_limit.consume_daily_quota("user-a", DOC_A, request_id=f"r{i}")
                self.assertEqual(result["queryCount"], i + 1)
                self.assertEqual(result["remaining"], 10 - (i + 1))

            with self.assertRaises(RateLimitExceeded):
                rate_limit.consume_daily_quota("user-a", DOC_A, request_id="r11")

            self.assertEqual(len(fake.items), 10)

    def test_separate_documents_have_separate_quotas(self):
        fake = FakeDynamoDb()
        with patch.object(rate_limit, "dynamodb", fake):
            for _ in range(10):
                rate_limit.consume_daily_quota("user-a", DOC_A)

            second_doc = rate_limit.consume_daily_quota("user-a", DOC_B)
            self.assertEqual(second_doc["queryCount"], 1)

            other_user = rate_limit.consume_daily_quota("user-b", DOC_A)
            self.assertEqual(other_user["queryCount"], 1)

            self.assertEqual(len(fake.items), 12)


class HandlerAuthTests(unittest.TestCase):
    def test_missing_user_returns_401(self):
        import lambda_function

        event = {
            "requestContext": {"http": {"method": "POST"}},
            "body": json.dumps(
                {
                    "query": "hello",
                    "documentKey": "processed/doc-a.pdf",
                }
            ),
        }

        class Ctx:
            aws_request_id = "req-1"

        with patch.object(lambda_function, "_document_exists", return_value=(True, None)):
            resp = lambda_function.handler(event, Ctx())
        self.assertEqual(resp["statusCode"], 401)

    def test_rate_limited_returns_429(self):
        import lambda_function

        event = {
            "requestContext": {
                "http": {"method": "POST"},
                "authorizer": {"jwt": {"claims": {"sub": "user-a"}}},
            },
            "body": json.dumps(
                {
                    "query": "hello",
                    "documentKey": "processed/doc-a.pdf",
                }
            ),
        }

        class Ctx:
            aws_request_id = "req-2"

        with patch.object(lambda_function, "_document_exists", return_value=(True, None)), patch.object(
            lambda_function,
            "retrieve_document_chunks",
            return_value=[{"uri": DOC_A, "text": "chunk", "score": 0.9}],
        ), patch.object(
            lambda_function,
            "consume_daily_quota",
            side_effect=RateLimitExceeded(reset_at="2026-07-15T00:00:00Z", retry_after=3600),
        ):
            resp = lambda_function.handler(event, Ctx())

        self.assertEqual(resp["statusCode"], 429)
        self.assertIn("Retry-After", resp["headers"])
        body = json.loads(resp["body"])
        self.assertEqual(body["error"], "daily query limit exceeded")
        self.assertEqual(body["limit"], 10)


if __name__ == "__main__":
    unittest.main()
