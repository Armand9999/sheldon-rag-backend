import re
from typing import Any

REQUIRED_NON_FILTERABLE_KEYS = ("AMAZON_BEDROCK_TEXT", "AMAZON_BEDROCK_METADATA")
FILTERABLE_METADATA_LIMIT_BYTES = 2048


def _parse_s3_vectors_index(index_arn: str) -> tuple[str, str]:
    match = re.search(r"bucket/([^/]+)/index/([^/]+)$", index_arn)
    if not match:
        raise ValueError(f"Unrecognized S3 Vectors index ARN: {index_arn}")
    return match.group(1), match.group(2)


def validate_s3_vectors_index(bedrock, s3vectors, *, kb_id: str) -> dict[str, Any]:
    """Ensure the KB's S3 Vectors index can store Bedrock chunk metadata.

    Bedrock stores chunk text in AMAZON_BEDROCK_TEXT and context in
    AMAZON_BEDROCK_METADATA. If the index does not declare those keys as
    non-filterable at creation time, they default to filterable and exceed the
    2048-byte filterable-metadata limit, so ingestion fails at PutVectors.
    """
    result: dict[str, Any] = {"knowledge_base_id": kb_id}

    kb = bedrock.get_knowledge_base(knowledgeBaseId=kb_id)["knowledgeBase"]
    storage = kb.get("storageConfiguration") or {}
    result["storage_type"] = storage.get("type")

    if storage.get("type") != "S3_VECTORS":
        result["status"] = "skipped"
        result["reason"] = "Knowledge base is not backed by S3 Vectors"
        return result

    index_arn = storage["s3VectorsConfiguration"]["indexArn"]
    bucket_name, index_name = _parse_s3_vectors_index(index_arn)
    result["index_arn"] = index_arn
    result["vector_bucket_name"] = bucket_name
    result["index_name"] = index_name

    if s3vectors is None:
        # s3vectors client unavailable in this runtime — cannot verify; do not block.
        result["status"] = "unknown"
        result["reason"] = "s3vectors client unavailable"
        return result

    index = s3vectors.get_index(
        vectorBucketName=bucket_name,
        indexName=index_name,
    )["index"]
    metadata_cfg = index.get("metadataConfiguration") or {}
    non_filterable = set(metadata_cfg.get("nonFilterableMetadataKeys") or [])
    missing = [k for k in REQUIRED_NON_FILTERABLE_KEYS if k not in non_filterable]

    result["metadata_configuration"] = metadata_cfg
    result["missing_non_filterable_keys"] = missing
    result["status"] = "ok" if not missing else "misconfigured"
    result["filterable_metadata_limit_bytes"] = FILTERABLE_METADATA_LIMIT_BYTES
    return result


class S3VectorsIndexMisconfigured(Exception):
    """Raised when the KB vector index cannot store Bedrock chunk metadata."""

    def __init__(self, validation: dict[str, Any]) -> None:
        missing = ", ".join(validation.get("missing_non_filterable_keys") or [])
        super().__init__(
            f"S3 Vectors index {validation.get('index_name')} is missing "
            f"non-filterable metadata keys: {missing}. Bedrock stores chunk text in "
            f"AMAZON_BEDROCK_TEXT, which exceeds the {FILTERABLE_METADATA_LIMIT_BYTES}-byte "
            "filterable metadata limit unless those keys are configured at index "
            "creation time."
        )
        self.validation = validation
