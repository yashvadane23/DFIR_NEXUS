import concurrent.futures
import json
import shutil
import threading
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.audit.service import append_audit_log, append_chain_of_custody
from app.config.settings import settings
from app.database.session import get_db
from app.forensic_engine.compression.zipper import safe_extract_zip
from app.models.auth import User
from app.models.case import Case
from app.models.forensic import ProcessingQueue
from app.models.learning import SystemSetting
from app.security.auth import get_current_user, require_roles
from app.security.path_guard import ensure_within_directory, sanitize_filename
from app.services.s3_storage import store_local_file
from app.workers.tasks import execute_queued_case, process_bulk_case_task

router = APIRouter(prefix="/bulk", tags=["Bulk Case Processing"])

_executor_lock = threading.Lock()


def _store_staged_file(path: Path, object_key: str) -> str:
    stored_path = store_local_file(path, object_key)
    if stored_path != str(path):
        path.unlink(missing_ok=True)
    return stored_path


class BulkManifestItem(BaseModel):
    title: str
    description: Optional[str] = None
    priority: str = "Medium"
    filename: str
    content_text: Optional[str] = None
    simulate_missing_file: bool = False


class BulkManifestRequest(BaseModel):
    cases: List[BulkManifestItem]
    concurrency: Optional[int] = None
    create_zip: bool = False


def _get_concurrency(db: Session, requested: Optional[int] = None) -> int:
    if requested and 1 <= requested <= 32:
        return requested
    row = db.query(SystemSetting).filter(SystemSetting.key == "bulk_concurrency").first()
    if row:
        try:
            return max(1, min(32, int(row.value)))
        except ValueError:
            pass
    return settings.BULK_CONCURRENCY


def _dispatch_jobs(
    db: Session,
    jobs: List[dict],
    user_id: int,
    concurrency: int,
    create_zip: bool,
) -> str:
    """Dispatch via Celery+Redis if configured & reachable, else run in background ThreadPoolExecutor."""
    if not settings.CELERY_TASK_ALWAYS_EAGER:
        try:
            task_ids: dict[int, str] = {}
            for job in jobs:
                res = process_bulk_case_task.delay(job["queue_id"], job["staged_files"], user_id, create_zip)
                task_ids[job["queue_id"]] = res.id
            if task_ids:
                for row in db.query(ProcessingQueue).filter(ProcessingQueue.id.in_(list(task_ids.keys()))).all():
                    row.celery_task_id = task_ids.get(row.id)
                db.commit()
            return "celery_redis"
        except Exception:
            pass

    def _run_pool():
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            futs = [
                pool.submit(execute_queued_case, job["queue_id"], job["staged_files"], user_id, create_zip)
                for job in jobs
            ]
            concurrent.futures.wait(futs)

    t = threading.Thread(target=_run_pool, daemon=True)
    t.start()
    return "background_threadpool"


@router.post("/upload")
async def bulk_upload_cases(
    files: List[UploadFile] = File(...),
    mode: str = Form(default="one_case_per_file"),  # one_case_per_file | zip_folders
    concurrency: Optional[int] = Form(default=None),
    create_zip: bool = Form(default=False),
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    """
    Bulk upload cases for parallel automated forensic processing.
    Supports uploading many individual case files OR a ZIP archive containing per-case subdirectories.
    """
    batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"
    batch_stage_dir = ensure_within_directory(settings.quarantine_dir, settings.quarantine_dir / batch_id)
    batch_stage_dir.mkdir(parents=True, exist_ok=True)

    grouped_cases: dict[str, list[dict]] = {}

    if mode == "zip_folders" and len(files) == 1 and (files[0].filename or "").lower().endswith(".zip"):
        zip_path = batch_stage_dir / "upload_bundle.zip"
        with open(zip_path, "wb") as f:
            while True:
                chunk = await files[0].read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
        extract_dir = batch_stage_dir / "extracted"
        try:
            extracted = safe_extract_zip(zip_path, extract_dir)
        except (ValueError, zipfile.BadZipFile) as exc:
            shutil.rmtree(batch_stage_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail=f"Invalid or unsafe ZIP archive: {exc}") from exc
        if not extracted:
            shutil.rmtree(batch_stage_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail="Uploaded ZIP archive contains no extractable files.")
        zip_path.unlink(missing_ok=True)
        for ep in extracted:
            rel = ep.relative_to(extract_dir)
            case_group = rel.parts[0] if len(rel.parts) > 1 else ep.stem
            stored_path = _store_staged_file(
                ep,
                f"staging/{batch_id}/{rel.as_posix()}",
            )
            grouped_cases.setdefault(case_group, []).append({"staged_path": stored_path, "original_filename": ep.name})
    else:
        for idx, uf in enumerate(files):
            safe_name = sanitize_filename(uf.filename or f"case_file_{idx}.bin")
            case_dir = batch_stage_dir / f"c_{idx}"
            case_dir.mkdir(parents=True, exist_ok=True)
            dest = case_dir / safe_name
            with open(dest, "wb") as f:
                while True:
                    chunk = await uf.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
            stored_path = _store_staged_file(dest, f"staging/{batch_id}/c_{idx}/{safe_name}")
            grouped_cases[f"{Path(safe_name).stem}_{idx+1}"] = [
                {"staged_path": stored_path, "original_filename": uf.filename or safe_name}
            ]

    jobs = []
    for group_name, staged_list in grouped_cases.items():
        case_code = f"CASE-BLK-{uuid.uuid4().hex[:8].upper()}"
        case = Case(
            case_code=case_code,
            title=f"Bulk Case: {group_name[:180]}",
            description=f"Ingested in bulk batch {batch_id}",
            incident_type="Bulk Automated Triage",
            status="Pending",
            priority="Medium",
            investigator_id=current_user.id,
            quota_mb=settings.DEFAULT_CASE_QUOTA_MB,
        )
        db.add(case)
        db.flush()

        q_item = ProcessingQueue(
            batch_id=batch_id,
            case_id=case.id,
            status="Pending",
            total_files=len(staged_list),
            processed_files=0,
        )
        db.add(q_item)
        db.flush()

        # Persist manifest for retry capability
        manifest_path = batch_stage_dir / f"queue_{q_item.id}.json"
        manifest_path.write_text(json.dumps(staged_list), encoding="utf-8")

        append_chain_of_custody(
            db,
            case_id=case.id,
            investigator_id=current_user.id,
            investigator_name=current_user.full_name,
            action="BULK_CASE_QUEUED",
            details=f"Case {case_code} queued in batch {batch_id} ({len(staged_list)} file(s)).",
        )
        jobs.append({"queue_id": q_item.id, "staged_files": staged_list})

    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="BULK_BATCH_SUBMITTED",
        resource_type="bulk_batch",
        resource_id=batch_id,
        details={"total_cases": len(jobs)},
    )
    db.commit()

    workers = _get_concurrency(db, concurrency)
    dispatch_mode = _dispatch_jobs(db, jobs, current_user.id, workers, create_zip)

    return {
        "batch_id": batch_id,
        "total_queued": len(jobs),
        "concurrency": workers,
        "dispatch_mode": dispatch_mode,
    }


@router.post("/submit-manifest")
def bulk_submit_manifest(
    payload: BulkManifestRequest,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    """High-volume JSON batch endpoint capable of queuing 1,000+ cases simultaneously."""
    if len(payload.cases) > 5000:
        raise HTTPException(status_code=400, detail="Maximum 5000 cases per single manifest request.")

    batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"
    batch_stage_dir = ensure_within_directory(settings.quarantine_dir, settings.quarantine_dir / batch_id)
    batch_stage_dir.mkdir(parents=True, exist_ok=True)

    jobs = []
    for idx, item in enumerate(payload.cases):
        case_code = f"CASE-BLK-{uuid.uuid4().hex[:8].upper()}"
        case = Case(
            case_code=case_code,
            title=item.title,
            description=item.description or f"Bulk manifest batch {batch_id}",
            incident_type="Bulk Automated Triage",
            status="Pending",
            priority=item.priority,
            investigator_id=current_user.id,
            quota_mb=settings.DEFAULT_CASE_QUOTA_MB,
        )
        db.add(case)
        db.flush()

        safe_name = sanitize_filename(item.filename)
        staged_file = batch_stage_dir / f"{idx}_{safe_name}"
        if not item.simulate_missing_file:
            staged_file.write_text(item.content_text or f"DFIR-NEXUS Bulk Artifact #{idx+1} for {case_code}", encoding="utf-8")

        staged_path = (
            _store_staged_file(staged_file, f"staging/{batch_id}/manifest/{idx}_{safe_name}")
            if not item.simulate_missing_file
            else str(staged_file)
        )
        staged_list = [{"staged_path": staged_path, "original_filename": item.filename}]
        q_item = ProcessingQueue(
            batch_id=batch_id,
            case_id=case.id,
            status="Pending",
            total_files=1,
            processed_files=0,
        )
        db.add(q_item)
        db.flush()
        (batch_stage_dir / f"queue_{q_item.id}.json").write_text(json.dumps(staged_list), encoding="utf-8")
        jobs.append({"queue_id": q_item.id, "staged_files": staged_list})

    db.commit()
    workers = _get_concurrency(db, payload.concurrency)
    dispatch_mode = _dispatch_jobs(db, jobs, current_user.id, workers, payload.create_zip)
    return {"batch_id": batch_id, "total_queued": len(jobs), "concurrency": workers, "dispatch_mode": dispatch_mode}


@router.get("/status")
def bulk_status(
    batch_id: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ProcessingQueue)
    if batch_id:
        q = q.filter(ProcessingQueue.batch_id == batch_id)

    total = q.count()
    pending = q.filter(ProcessingQueue.status == "Pending").count()
    processing = q.filter(ProcessingQueue.status == "Processing").count()
    completed = q.filter(ProcessingQueue.status == "Completed").count()
    failed = q.filter(ProcessingQueue.status == "Failed").count()
    paused = q.filter(ProcessingQueue.status == "Paused").count()

    done = completed + failed
    pct = round((done / total) * 100.0, 2) if total > 0 else 0.0

    # Calculate processing speed (cases/sec) from completed items with started_at & completed_at
    completed_rows = (
        q.filter(ProcessingQueue.status == "Completed", ProcessingQueue.started_at.isnot(None), ProcessingQueue.completed_at.isnot(None))
        .order_by(ProcessingQueue.id.desc())
        .limit(200)
        .all()
    )
    speed_cases_per_min = 0.0
    eta_seconds = None
    if completed_rows:
        def _utc(dt: datetime) -> datetime:
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

        earliest = min(_utc(r.created_at) for r in completed_rows)
        latest = max(_utc(r.completed_at) for r in completed_rows)
        elapsed = max((latest - earliest).total_seconds(), 0.5)
        rate_per_sec = len(completed_rows) / elapsed
        speed_cases_per_min = round(rate_per_sec * 60.0, 2)
        remaining = pending + processing
        if rate_per_sec > 0 and remaining > 0:
            eta_seconds = round(remaining / rate_per_sec, 1)

    recent_items = q.order_by(ProcessingQueue.id.desc()).limit(limit).all()
    case_map = {
        c.id: c.case_code
        for c in db.query(Case).filter(Case.id.in_([r.case_id for r in recent_items])).all()
    } if recent_items else {}

    return {
        "batch_id": batch_id or "ALL",
        "metrics": {
            "total": total,
            "pending": pending,
            "processing": processing,
            "completed": completed,
            "failed": failed,
            "paused": paused,
            "percentage": pct,
            "speed_cases_per_min": speed_cases_per_min,
            "eta_seconds": eta_seconds,
        },
        "items": [
            {
                "id": r.id,
                "batch_id": r.batch_id,
                "case_id": r.case_id,
                "case_code": case_map.get(r.case_id, ""),
                "status": r.status,
                "attempts": r.attempts,
                "total_files": r.total_files,
                "processed_files": r.processed_files,
                "error_message": r.error_message,
                "created_at": r.created_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in recent_items
        ],
    }


@router.post("/pause")
def pause_bulk_queue(
    batch_id: Optional[str] = None,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    q = db.query(ProcessingQueue).filter(ProcessingQueue.status.in_(["Pending", "Processing"]))
    if batch_id:
        q = q.filter(ProcessingQueue.batch_id == batch_id)
    updated = 0
    for row in q.all():
        row.status = "Paused"
        case = db.query(Case).filter(Case.id == row.case_id).first()
        if case and case.status in ("Pending", "Processing"):
            case.status = "Paused"
        updated += 1
    db.commit()
    return {"paused_count": updated}


@router.post("/resume")
def resume_bulk_queue(
    batch_id: Optional[str] = None,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    q = db.query(ProcessingQueue).filter(ProcessingQueue.status == "Paused")
    if batch_id:
        q = q.filter(ProcessingQueue.batch_id == batch_id)
    jobs = []
    for row in q.all():
        manifest = settings.quarantine_dir / row.batch_id / f"queue_{row.id}.json"
        if manifest.exists():
            row.status = "Pending"
            case = db.query(Case).filter(Case.id == row.case_id).first()
            if case and case.status == "Paused":
                case.status = "Pending"
            jobs.append({"queue_id": row.id, "staged_files": json.loads(manifest.read_text(encoding="utf-8"))})
    db.commit()
    if jobs:
        _dispatch_jobs(db, jobs, current_user.id, _get_concurrency(db), False)
    return {"resumed_count": len(jobs)}


@router.post("/retry-failed")
def retry_failed_bulk_cases(
    batch_id: Optional[str] = None,
    queue_id: Optional[int] = None,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    q = db.query(ProcessingQueue).filter(ProcessingQueue.status == "Failed")
    if batch_id:
        q = q.filter(ProcessingQueue.batch_id == batch_id)
    if queue_id:
        q = q.filter(ProcessingQueue.id == queue_id)

    jobs = []
    for row in q.all():
        manifest = settings.quarantine_dir / row.batch_id / f"queue_{row.id}.json"
        if manifest.exists():
            staged = json.loads(manifest.read_text(encoding="utf-8"))
            # Ensure staged file exists if it was a missing-file simulation or transient failure
            row.status = "Pending"
            row.error_message = None
            case = db.query(Case).filter(Case.id == row.case_id).first()
            if case:
                case.status = "Pending"
                case.error_message = None
            jobs.append({"queue_id": row.id, "staged_files": staged})
    db.commit()
    if jobs:
        _dispatch_jobs(db, jobs, current_user.id, _get_concurrency(db), False)
    return {"retried_count": len(jobs)}
