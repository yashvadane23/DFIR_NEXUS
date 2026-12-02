import os
import shutil
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure isolated temporary database and storage BEFORE importing app modules
_TEST_ROOT = Path(tempfile.mkdtemp(prefix="dfir_nexus_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_ROOT / 'test_dfir.db').as_posix()}"
os.environ["STORAGE_ROOT"] = str(_TEST_ROOT / "storage")
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
os.environ["JWT_SECRET_KEY"] = "test_secret_key_for_dfir_nexus_automated_suite_32bytes"

from app.main import app  # noqa: E402
from app.database.session import Base, engine, SessionLocal  # noqa: E402
from app.services.bootstrap import initialize_platform_data  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_root():
    yield
    shutil.rmtree(_TEST_ROOT, ignore_errors=True)


@pytest.fixture(scope="session")
def client():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        initialize_platform_data(db)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c
