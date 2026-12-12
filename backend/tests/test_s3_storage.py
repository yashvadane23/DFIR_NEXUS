from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from app.config.settings import Settings, settings
from app.services import s3_storage


class MemoryS3Client:
    def __init__(self):
        self.objects = {}

    def upload_file(self, local_path, bucket, key):
        self.objects[(bucket, key)] = Path(local_path).read_bytes()

    def head_object(self, *, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError(
                {"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "HeadObject",
            )
        content = self.objects[(Bucket, Key)]
        return {"ContentLength": len(content)}

    def download_file(self, bucket, key, local_path):
        Path(local_path).write_bytes(self.objects[(bucket, key)])

    def delete_object(self, *, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


def test_s3_storage_round_trip(monkeypatch, tmp_path):
    client = MemoryS3Client()
    monkeypatch.setattr(settings, "S3_ENABLED", True)
    monkeypatch.setattr(settings, "S3_BUCKET_NAME", "dfir-test")
    monkeypatch.setattr(settings, "S3_ENDPOINT_URL", "https://r2.example.test")
    monkeypatch.setattr(settings, "S3_ACCESS_KEY", "test-access")
    monkeypatch.setattr(settings, "S3_SECRET_KEY", "test-secret")
    monkeypatch.setattr(s3_storage, "_s3_client", lambda: client)

    source = tmp_path / "evidence.bin"
    source.write_bytes(b"forensic evidence")
    stored_path = s3_storage.store_local_file(source, "cases/CASE-1/evidence.bin")

    assert stored_path == "s3://dfir-test/cases/CASE-1/evidence.bin"
    assert s3_storage.storage_file_exists(stored_path)
    with s3_storage.materialize_storage_path(stored_path) as materialized:
        assert materialized.read_bytes() == source.read_bytes()
    assert b"".join(s3_storage.iter_storage_file(stored_path, chunk_size=4)) == source.read_bytes()

    s3_storage.delete_storage_path(stored_path)
    assert not s3_storage.storage_file_exists(stored_path)


def test_s3_storage_rejects_other_bucket(monkeypatch):
    monkeypatch.setattr(settings, "S3_ENABLED", True)
    monkeypatch.setattr(settings, "S3_BUCKET_NAME", "dfir-test")

    with pytest.raises(ValueError, match="other than S3_BUCKET_NAME"):
        s3_storage._parse_s3_uri("s3://another-bucket/case/evidence.bin")


def test_store_local_file_keeps_local_path_when_s3_disabled(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "S3_ENABLED", False)
    local_path = tmp_path / "local.bin"
    local_path.write_bytes(b"local")

    assert s3_storage.store_local_file(local_path) == str(local_path)


@pytest.mark.parametrize(
    ("database_url", "expected_url"),
    [
        ("postgres://user:pass@host:5432/db", "postgresql+psycopg://user:pass@host:5432/db"),
        ("postgresql://user:pass@host:5432/db", "postgresql+psycopg://user:pass@host:5432/db"),
    ],
)
def test_postgres_urls_use_psycopg3(database_url, expected_url):
    configured = Settings(_env_file=None, DATABASE_URL=database_url)

    assert configured.DATABASE_URL == expected_url
