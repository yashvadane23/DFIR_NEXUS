import os
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Iterator, Optional
from urllib.parse import quote, unquote, urlsplit

import boto3
from botocore.exceptions import ClientError
from starlette.responses import StreamingResponse

from app.config.settings import settings


def is_remote_storage_path(storage_path: str | Path) -> bool:
    return str(storage_path).startswith("s3://")


def storage_file_name(storage_path: str | Path) -> str:
    if is_remote_storage_path(storage_path):
        return PurePosixPath(unquote(urlsplit(str(storage_path)).path)).name
    return Path(storage_path).name


def _s3_client():
    if not settings.S3_ENABLED:
        raise RuntimeError("S3 storage was requested while S3_ENABLED is false.")
    if not settings.S3_BUCKET_NAME:
        raise RuntimeError("S3_BUCKET_NAME must be configured when S3 storage is enabled.")
    if settings.S3_ENDPOINT_URL and not (settings.S3_ACCESS_KEY and settings.S3_SECRET_KEY):
        raise RuntimeError("S3_ACCESS_KEY and S3_SECRET_KEY are required for the configured S3 endpoint.")
    return boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL or None,
        aws_access_key_id=settings.S3_ACCESS_KEY or None,
        aws_secret_access_key=settings.S3_SECRET_KEY or None,
        region_name=settings.S3_REGION or "auto",
    )


def _parse_s3_uri(storage_path: str | Path) -> tuple[str, str]:
    parsed = urlsplit(str(storage_path))
    key = unquote(parsed.path.lstrip("/"))
    if parsed.scheme != "s3" or not parsed.netloc or not key:
        raise ValueError(f"Invalid S3 storage URI: {storage_path}")
    if parsed.query or parsed.fragment:
        raise ValueError(f"Invalid S3 storage URI: {storage_path}")
    if parsed.netloc != settings.S3_BUCKET_NAME:
        raise ValueError("S3 storage URI references a bucket other than S3_BUCKET_NAME.")
    if key.startswith("/") or any(part in {".", ".."} for part in key.split("/")):
        raise ValueError("S3 storage URI contains an invalid object key.")
    return parsed.netloc, key


def upload_to_s3_if_enabled(local_path: Path, object_key: str) -> Optional[str]:
    if not settings.S3_ENABLED:
        return None
    if not local_path.is_file():
        raise FileNotFoundError(f"Cannot upload missing storage file: {local_path}")

    normalized_key = object_key.replace("\\", "/")
    key = PurePosixPath(normalized_key)
    if (
        normalized_key.startswith("/")
        or not key.parts
        or any(part in {".", ".."} for part in normalized_key.split("/"))
    ):
        raise ValueError(f"Invalid S3 object key: {object_key}")

    bucket = settings.S3_BUCKET_NAME
    client = _s3_client()
    client.upload_file(str(local_path), bucket, key.as_posix())
    uploaded = client.head_object(Bucket=bucket, Key=key.as_posix())
    if uploaded.get("ContentLength") != local_path.stat().st_size:
        raise IOError(f"Uploaded object size verification failed for {key.as_posix()}.")
    return f"s3://{bucket}/{quote(key.as_posix(), safe='/-_.~')}"


def store_local_file(local_path: Path, object_key: Optional[str] = None) -> str:
    if not settings.S3_ENABLED:
        return str(local_path)
    if object_key is None:
        try:
            object_key = local_path.relative_to(settings.storage_root_path).as_posix()
        except ValueError as exc:
            raise ValueError("An S3 object key is required for files outside STORAGE_ROOT.") from exc
    uri = upload_to_s3_if_enabled(local_path, object_key)
    if uri is None:
        raise RuntimeError("S3 storage was enabled but the file was not uploaded.")
    return uri


def remove_local_file(local_path: Path) -> None:
    if local_path.exists():
        os.chmod(local_path, 0o600)
        local_path.unlink()


def storage_file_exists(storage_path: str | Path) -> bool:
    if not is_remote_storage_path(storage_path):
        return Path(storage_path).is_file()
    bucket, key = _parse_s3_uri(storage_path)
    try:
        _s3_client().head_object(Bucket=bucket, Key=key)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchKey", "NotFound"}:
            return False
        raise
    return True


def delete_storage_path(storage_path: str | Path) -> None:
    if not is_remote_storage_path(storage_path):
        return
    bucket, key = _parse_s3_uri(storage_path)
    _s3_client().delete_object(Bucket=bucket, Key=key)


@contextmanager
def materialize_storage_path(storage_path: str | Path) -> Iterator[Path]:
    if not is_remote_storage_path(storage_path):
        yield Path(storage_path)
        return

    bucket, key = _parse_s3_uri(storage_path)
    filename = PurePosixPath(key).name or "artifact"
    with TemporaryDirectory(prefix="dfir_object_") as temp_dir:
        local_path = Path(temp_dir) / filename
        try:
            _s3_client().download_file(bucket, key, str(local_path))
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                raise FileNotFoundError(f"Stored object was not found: {storage_path}") from exc
            raise
        yield local_path


def iter_storage_file(storage_path: str | Path, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
    with materialize_storage_path(storage_path) as local_path:
        with local_path.open("rb") as source:
            while chunk := source.read(chunk_size):
                yield chunk


def storage_file_response(
    storage_path: str | Path,
    *,
    filename: str,
    media_type: str,
    headers: Optional[dict[str, str]] = None,
    disposition: str = "attachment",
) -> StreamingResponse:
    response_headers = dict(headers or {})
    response_headers["Content-Disposition"] = f"{disposition}; filename*=UTF-8''{quote(filename)}"
    return StreamingResponse(
        iter_storage_file(storage_path),
        media_type=media_type,
        headers=response_headers,
    )
