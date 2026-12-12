import tempfile
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.audit.service import append_audit_log
from app.database.session import get_db
from app.forensic_engine.categorization.classifier import classify_evidence_file
from app.forensic_engine.hashing.hasher import compute_file_hashes
from app.forensic_engine.metadata.extractor import extract_file_metadata
from app.models.auth import User
from app.models.case import Evidence
from app.models.learning import LearningModule, SampleEvidence, SystemSetting
from app.schemas.common import SettingsUpdateRequest, ToolExecuteRequest
from app.security.auth import get_current_user, require_roles
from app.security.path_guard import sanitize_filename
from app.services.forensic_tools import execute_installed_tool, get_forensic_tools_status
from app.services.s3_storage import materialize_storage_path

router = APIRouter(tags=["Tools, Learning & Settings"])


@router.get("/tools")
def list_forensic_tools(current_user: User = Depends(get_current_user)):
    return {"items": get_forensic_tools_status()}


@router.post("/tools/{tool_id}/execute")
def run_forensic_tool(
    tool_id: str,
    payload: ToolExecuteRequest,
    current_user: User = Depends(require_roles("Administrator", "Investigator", "Analyst")),
    db: Session = Depends(get_db),
):
    ev_path = None
    if payload.evidence_id is not None:
        ev = db.query(Evidence).filter(Evidence.id == payload.evidence_id).first()
        if not ev:
            raise HTTPException(status_code=404, detail="Target evidence not found.")
        ev_path = ev.working_path or ev.original_path

    try:
        if ev_path:
            with materialize_storage_path(ev_path) as local_path:
                res = execute_installed_tool(tool_id, local_path)
        else:
            res = execute_installed_tool(tool_id, None)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Stored evidence file not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="FORENSIC_TOOL_INVOKED",
        resource_type="tool",
        resource_id=tool_id,
        details={"executed": res["executed"], "status": res["status"]},
    )
    db.commit()
    return res


@router.get("/learning/modules")
def list_learning_modules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mods = db.query(LearningModule).order_by(LearningModule.order_index.asc()).all()
    return {
        "items": [
            {
                "id": m.id,
                "slug": m.slug,
                "title": m.title,
                "category": m.category,
                "difficulty": m.difficulty,
                "summary": m.summary,
                "content_markdown": m.content_markdown,
                "workflow_steps": m.workflow_steps_json,
                "reference_lab": m.reference_lab,
            }
            for m in mods
        ]
    }


@router.get("/learning/samples")
def list_sample_evidence(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    samples = db.query(SampleEvidence).order_by(SampleEvidence.id.asc()).all()
    return {
        "items": [
            {
                "id": s.id,
                "title": s.title,
                "filename": s.filename,
                "category": s.category,
                "description": s.description,
                "is_corrupted_sample": s.is_corrupted_sample,
                "expected_sha256": s.expected_sha256,
                "expected_md5": s.expected_md5,
                "file_size_bytes": s.file_size_bytes,
            }
            for s in samples
        ]
    }


@router.get("/learning/samples/{sample_id}/download")
def download_sample_evidence(
    sample_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sample = db.query(SampleEvidence).filter(SampleEvidence.id == sample_id).first()
    if not sample or not Path(sample.file_path).exists():
        raise HTTPException(status_code=404, detail="Sample file not found.")
    return FileResponse(path=sample.file_path, filename=sample.filename)


@router.post("/learning/practice/analyze")
async def practice_sandbox_analyze(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """
    Isolated educational practice sandbox: hashes, classifies, and extracts metadata
    without creating a live investigation case or modifying production evidence tables.
    """
    safe_name = sanitize_filename(file.filename or "practice.bin")
    with tempfile.NamedTemporaryFile(delete=False, suffix=Path(safe_name).suffix) as tf:
        tmp = Path(tf.name)
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            tf.write(chunk)
    try:
        hashes = compute_file_hashes(tmp)
        cls = classify_evidence_file(tmp, file.filename or safe_name)
        meta = extract_file_metadata(tmp, cls.mime_type, cls.extension)
        return {
            "sandbox_mode": True,
            "notice": "Simulated educational exercise — isolated from live case investigations.",
            "filename": file.filename or safe_name,
            "file_size_bytes": tmp.stat().st_size,
            "hashes": hashes,
            "classification": {
                "category": cls.category,
                "mime_type": cls.mime_type,
                "detected_signature": cls.detected_signature,
                "suspicious_mismatch": cls.suspicious_mismatch,
                "mismatch_reason": cls.mismatch_reason,
            },
            "metadata": {
                "author": meta.get("author"),
                "software": meta.get("software"),
                "device_info": meta.get("device_info"),
                "gps_latitude": meta.get("gps_latitude"),
                "gps_longitude": meta.get("gps_longitude"),
                "image_width": meta.get("image_width"),
                "image_height": meta.get("image_height"),
                "duration_seconds": meta.get("duration_seconds"),
                "exiftool_used": meta.get("exiftool_used"),
                "raw_metadata": meta.get("raw_metadata_json"),
            },
        }
    finally:
        tmp.unlink(missing_ok=True)


@router.get("/settings")
def get_settings_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(SystemSetting).order_by(SystemSetting.key.asc()).all()
    return {
        "items": [{"key": r.key, "value": r.value, "description": r.description} for r in rows],
        "map": {r.key: r.value for r in rows},
    }


@router.patch("/settings")
def update_settings_endpoint(
    payload: SettingsUpdateRequest,
    current_user: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    for k, v in payload.settings.items():
        row = db.query(SystemSetting).filter(SystemSetting.key == k).first()
        if row:
            row.value = str(v)
        else:
            db.add(SystemSetting(key=k, value=str(v)))
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="SETTINGS_UPDATED",
        resource_type="settings",
        details=payload.settings,
    )
    db.commit()
    return {"message": "System settings updated.", "settings": payload.settings}
