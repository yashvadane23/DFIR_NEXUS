import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from app.config.settings import settings
from app.database.session import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.routes import auth, bulk, cases, dashboard, evidence, forensics, platform, reports, users
from app.services.bootstrap import initialize_platform_data

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("dfir_nexus")

limiter = Limiter(key_func=get_remote_address, default_limits=["300/minute"])


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_storage_dirs()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        initialize_platform_data(db)
    finally:
        db.close()
    logger.info("DFIR-NEXUS backend initialized successfully.")
    yield


app = FastAPI(
    title="DFIR-NEXUS API",
    description="Digital Forensics & Incident Response Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

prefix = settings.API_V1_PREFIX
app.include_router(auth.router, prefix=prefix)
app.include_router(users.router, prefix=prefix)
app.include_router(dashboard.router, prefix=prefix)
app.include_router(cases.router, prefix=prefix)
app.include_router(evidence.router, prefix=prefix)
app.include_router(bulk.router, prefix=prefix)
app.include_router(forensics.router, prefix=prefix)
app.include_router(reports.router, prefix=prefix)
app.include_router(platform.router, prefix=prefix)


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "DFIR-NEXUS"}
