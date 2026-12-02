from pathlib import Path
from typing import Optional
import boto3
from app.config.settings import settings


def upload_to_s3_if_enabled(local_path: Path, object_key: str) -> Optional[str]:
    """Upload artifact to S3-compatible object storage when S3_ENABLED=True."""
    if not settings.S3_ENABLED or not settings.S3_BUCKET_NAME:
        return None
    client = boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL or None,
        aws_access_key_id=settings.S3_ACCESS_KEY or None,
        aws_secret_access_key=settings.S3_SECRET_KEY or None,
        region_name=settings.S3_REGION or "us-east-1",
    )
    client.upload_file(str(local_path), settings.S3_BUCKET_NAME, object_key)
    return object_key
