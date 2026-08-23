# Browser uploads go straight to S3 with a presigned PUT.
# The bucket CORS config must allow PUT from http://localhost:5173 (and 127.0.0.1)
# with the Content-Type header, otherwise the browser upload will fail.

import re
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from django.conf import settings


def _client():
    # Regional endpoint avoids S3 307 redirects. Browsers cannot follow those
    # on a CORS PUT, which surfaces as "Failed to fetch".
    region = settings.AWS_S3_REGION_NAME
    return boto3.client(
        "s3",
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=region,
        endpoint_url=f"https://s3.{region}.amazonaws.com",
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
    )


def safe_filename(name):
    name = Path(name).name
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return name or "upload"


def object_key(tenant_id, kb_id, upload_id, filename):
    return f"tenants/{tenant_id}/kbs/{kb_id}/{upload_id}/{safe_filename(filename)}"


def key_prefix(tenant_id, kb_id):
    return f"tenants/{tenant_id}/kbs/{kb_id}/"


def presign_put(key, content_type):
    return _client().generate_presigned_url(
        "put_object",
        Params={"Bucket": settings.AWS_STORAGE_BUCKET_NAME, "Key": key, "ContentType": content_type},
        ExpiresIn=settings.AWS_S3_PRESIGN_EXPIRES,
    )


def head_object(key):
    return _client().head_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=key)


def get_object_bytes(key):
    response = _client().get_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=key)
    return response["Body"].read()


def delete_object(key):
    try:
        _client().delete_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=key)
    except ClientError:
        pass


def configure_bucket_cors():
    """Allow browser PUTs from the same origins Django CORS already allows."""
    _client().put_bucket_cors(
        Bucket=settings.AWS_STORAGE_BUCKET_NAME,
        CORSConfiguration={
            "CORSRules": [
                {
                    "AllowedHeaders": ["*"],
                    "AllowedMethods": ["GET", "PUT", "HEAD"],
                    "AllowedOrigins": list(settings.CORS_ALLOWED_ORIGINS),
                    "ExposeHeaders": ["ETag", "x-amz-request-id"],
                    "MaxAgeSeconds": 3600,
                }
            ]
        },
    )
