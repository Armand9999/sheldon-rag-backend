import json
import urllib.parse
import hashlib

def parse_sqs_message(sqs_event: dict) -> dict:
    record    = sqs_event["Records"][0]
    body      = json.loads(record["body"])
    s3_record = body["Records"][0]

    event_name = s3_record["eventName"]
    if not event_name.startswith("ObjectCreated"):
        return None

    bucket  = s3_record["s3"]["bucket"]["name"]
    raw_key = s3_record["s3"]["object"]["key"]
    key     = urllib.parse.unquote_plus(raw_key)
    etag    = s3_record["s3"]["object"]["eTag"]
    size    = s3_record["s3"]["object"]["size"]        # ← add this

    document_id = hashlib.sha256(
        f"{bucket}/{key}".encode()
    ).hexdigest()[:32]

    return {
        "bucket":          bucket,
        "key":             key,
        "etag":            etag,
        "file_size_bytes": size,                       # ← and this
        "document_id":     document_id,
    }
