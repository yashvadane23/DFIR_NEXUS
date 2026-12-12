import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Any, List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_STORAGE_DIR = BASE_BACKEND_DIR.parent / "storage"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BASE_BACKEND_DIR.parent / ".env"), str(BASE_BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "DFIR-NEXUS"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    DATABASE_URL: str = f"sqlite:///{(BASE_BACKEND_DIR / 'dfir_nexus.db').as_posix()}"

    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    CELERY_TASK_ALWAYS_EAGER: bool = True
    BULK_CONCURRENCY: int = 4

    STORAGE_ROOT: str = str(DEFAULT_STORAGE_DIR)
    DEFAULT_CASE_QUOTA_MB: int = 500
    QUOTA_WARNING_MB: int = 450
    MAX_UPLOAD_FILE_SIZE_MB: int = 250

    S3_ENABLED: bool = False
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_BUCKET_NAME: str = "dfir-nexus-evidence"
    S3_REGION: str = "us-east-1"

    CLAMAV_ENABLED: bool = False
    CLAMAV_HOST: str = "localhost"
    CLAMAV_PORT: int = 3310

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,http://localhost:3000"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def use_psycopg3_for_postgres_urls(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def storage_root_path(self) -> Path:
        p = Path(self.STORAGE_ROOT)
        if not p.is_absolute():
            p = (BASE_BACKEND_DIR / p).resolve()
        return p

    @property
    def cases_dir(self) -> Path:
        return self.storage_root_path / "cases"

    @property
    def archives_dir(self) -> Path:
        return self.storage_root_path / "archives"

    @property
    def reports_dir(self) -> Path:
        return self.storage_root_path / "reports"

    @property
    def certificates_dir(self) -> Path:
        return self.storage_root_path / "certificates"

    @property
    def quarantine_dir(self) -> Path:
        return self.storage_root_path / "quarantine"

    @property
    def keys_dir(self) -> Path:
        return self.storage_root_path / "keys"

    def ensure_storage_dirs(self) -> None:
        for d in (
            self.storage_root_path,
            self.cases_dir,
            self.archives_dir,
            self.reports_dir,
            self.certificates_dir,
            self.quarantine_dir,
            self.keys_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)

    def resolve_jwt_secret(self) -> str:
        placeholder = "CHANGE_ME_GENERATE_WITH_OPENSSL_RAND_HEX_32"
        if self.JWT_SECRET_KEY and self.JWT_SECRET_KEY != placeholder:
            return self.JWT_SECRET_KEY
        if self.APP_ENV.lower() == "production":
            raise RuntimeError("JWT_SECRET_KEY must be explicitly configured in production.")
        self.ensure_storage_dirs()
        secret_file = self.keys_dir / ".dev_jwt_secret"
        if secret_file.exists():
            val = secret_file.read_text(encoding="utf-8").strip()
            if len(val) >= 32:
                return val
        generated = secrets.token_hex(32)
        secret_file.write_text(generated, encoding="utf-8")
        try:
            os.chmod(secret_file, 0o600)
        except OSError:
            pass
        return generated


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure_storage_dirs()
    return s


settings = get_settings()
