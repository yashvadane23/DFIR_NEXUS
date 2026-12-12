import uuid
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.audit.service import append_audit_log, append_chain_of_custody
from app.certificates.generator import issue_case_certificate
from app.config.settings import settings
from app.database.session import get_db
from app.forensic_engine.compression.zipper import create_case_zip_archive
from app.forensic_engine.encryption.aes_gcm import generate_case_key_material
from app.forensic_engine.pipeline import get_case_storage_dirs
from app.models.auth import User
from app.models.case import Case, Evidence
from app.models.forensic import StorageRecord
from app.models.learning import SystemSetting
from app.schemas.common import CaseCreateRequest, CaseUpdateRequest
from app.security.auth import get_current_user, require_roles
from app.security.path_guard import ensure_within_directory
from app.services.s3_storage import (
    materialize_storage_path,
    storage_file_exists,
    storage_file_name,
    storage_file_response,
    remove_local_file,
    store_local_file,
)

router = APIRouter(prefix="/cases", tags=["Case Management"])


def _get_setting_int(db: Session, key: str, default: int) -> int:
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if row:
        try:
            return int(row.value)
        except ValueError:
            pass
    return default


def _serialize_case(db: Session, case: Case) -> dict:
    warning_mb = _get_setting_int(db, "quota_warning_mb", settings.QUOTA_WARNING_MB)
    used_mb = round(case.storage_used_bytes / (1024 * 1024), 2)
    remaining_mb = round(max(0.0, case.quota_mb - used_mb), 2)
    ev_count = db.query(Evidence).filter(Evidence.case_id == case.id).count()
    return {
        "id": case.id,
        "case_code": case.case_code,
        "title": case.title,
        "description": case.description,
        "incident_type": case.incident_type,
        "status": case.status,
        "priority": case.priority,
        "investigator_id": case.investigator_id,
        "investigator_name": case.investigator.full_name if case.investigator else "Unknown",
        "quota_mb": case.quota_mb,
        "storage_used_bytes": case.storage_used_bytes,
        "storage_used_mb": used_mb,
        "remaining_mb": remaining_mb,
        "quota_warning": used_mb >= warning_mb,
        "quota_exceeded": used_mb >= case.quota_mb,
        "quota_warning_mb": warning_mb,
        "is_archived": case.is_archived,
        "archived_at": case.archived_at.isoformat() if case.archived_at else None,
        "encryption_enabled": case.encryption_enabled,
        "evidence_count": ev_count,
        "conclusions": case.conclusions,
        "error_message": case.error_message,
        "completed_at": case.completed_at.isoformat() if case.completed_at else None,
        "created_at": case.created_at.isoformat(),
        "updated_at": case.updated_at.isoformat(),
    }


@router.get("")
def list_cases(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    include_archived: bool = True,
    search: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Case).options(joinedload(Case.investigator))
    if status_filter:
        q = q.filter(Case.status == status_filter)
    if not include_archived:
        q = q.filter(Case.is_archived == False)  # noqa: E712
    if search:
        term = f"%{search.strip()}%"
        q = q.filter((Case.case_code.ilike(term)) | (Case.title.ilike(term)))
    total = q.count()
    items = q.order_by(Case.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [_serialize_case(db, c) for c in items]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreateRequest,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    default_quota = _get_setting_int(db, "default_case_quota_mb", settings.DEFAULT_CASE_QUOTA_MB)
    quota_mb = payload.quota_mb or default_quota
    case_code = f"CASE-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:6].upper()}"

    salt_b64 = None
    verifier_bundle = None
    recovery_hash = None
    recovery_key = None

    if payload.enable_encryption:
        if not payload.encryption_password:
            raise HTTPException(status_code=400, detail="Encryption master password (min 8 chars) is required when encryption is enabled.")
        _, salt_b64, verifier_bundle, recovery_key, recovery_hash = generate_case_key_material(payload.encryption_password)

    case = Case(
        case_code=case_code,
        title=payload.title.strip(),
        description=payload.description,
        incident_type=payload.incident_type.strip(),
        status="Pending",
        priority=payload.priority,
        investigator_id=current_user.id,
        quota_mb=quota_mb,
        encryption_enabled=payload.enable_encryption,
        encryption_salt=salt_b64,
        encryption_verifier=verifier_bundle,
        recovery_key_hash=recovery_hash,
    )
    db.add(case)
    db.flush()
    get_case_storage_dirs(case_code)

    append_chain_of_custody(
        db,
        case_id=case.id,
        investigator_id=current_user.id,
        investigator_name=current_user.full_name,
        action="CASE_CREATED",
        details=f"Case {case_code} ('{case.title}') initialized with {quota_mb} MB storage quota. Encryption={payload.enable_encryption}.",
    )
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CASE_CREATED",
        resource_type="case",
        resource_id=case_code,
    )
    db.commit()
    db.refresh(case)
    case = db.query(Case).options(joinedload(Case.investigator)).filter(Case.id == case.id).first()
    res = _serialize_case(db, case)
    if recovery_key:
        res["one_time_recovery_key"] = recovery_key
    return res


@router.get("/{case_id}")
def get_case(
    case_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).options(joinedload(Case.investigator)).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    storage_records = (
        db.query(StorageRecord)
        .filter(StorageRecord.case_id == case.id)
        .order_by(StorageRecord.id.desc())
        .limit(50)
        .all()
    )
    res = _serialize_case(db, case)
    res["storage_records"] = [
        {
            "id": s.id,
            "record_type": s.record_type,
            "file_path": storage_file_name(s.file_path),
            "original_size_bytes": s.original_size_bytes,
            "stored_size_bytes": s.stored_size_bytes,
            "compression_ratio": s.compression_ratio,
            "created_at": s.created_at.isoformat(),
        }
        for s in storage_records
    ]
    return res


@router.patch("/{case_id}")
def update_case(
    case_id: int,
    payload: CaseUpdateRequest,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    case = db.query(Case).options(joinedload(Case.investigator)).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    if payload.quota_mb is not None:
        if current_user.role.name != "Administrator":
            raise HTTPException(status_code=403, detail="Only Administrators can modify case storage quotas.")
        case.quota_mb = payload.quota_mb
    if payload.title is not None:
        case.title = payload.title.strip()
    if payload.description is not None:
        case.description = payload.description
    if payload.priority is not None:
        case.priority = payload.priority
    if payload.conclusions is not None:
        case.conclusions = payload.conclusions
    if payload.status is not None:
        case.status = payload.status

    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CASE_UPDATED",
        resource_type="case",
        resource_id=case.case_code,
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    return _serialize_case(db, case)


@router.post("/{case_id}/complete")
def complete_case(
    case_id: int,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    case = db.query(Case).options(joinedload(Case.investigator)).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    case.status = "Completed"
    case.completed_at = datetime.now(timezone.utc)
    db.flush()

    cert = issue_case_certificate(db, case=case, issuer=current_user)
    db.commit()
    return {
        "case": _serialize_case(db, case),
        "certificate_uid": cert.certificate_uid,
    }


@router.post("/{case_id}/compress")
def compress_case_evidence(
    case_id: int,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    evidences = db.query(Evidence).filter(Evidence.case_id == case.id).all()
    if not evidences:
        raise HTTPException(status_code=400, detail="No evidence files in this case to compress.")

    arch_name = f"{case.case_code}_CASE_ARCHIVE_{uuid.uuid4().hex[:6].upper()}.zip"
    arch_path = ensure_within_directory(settings.archives_dir, settings.archives_dir / arch_name)
    with ExitStack() as storage_stack:
        source_files = []
        for ev in evidences:
            storage_path = ev.working_path or ev.original_path
            if storage_file_exists(storage_path):
                local_path = storage_stack.enter_context(materialize_storage_path(storage_path))
                source_files.append(
                    (local_path, f"{ev.category.replace(' / ', '_')}/{ev.evidence_uid}_{ev.safe_filename}")
                )
        if not source_files:
            raise HTTPException(status_code=400, detail="No available evidence files in this case to compress.")
        comp = create_case_zip_archive(source_files, arch_path)

    stored_archive_path = store_local_file(arch_path)
    rec = StorageRecord(
        case_id=case.id,
        record_type="archive",
        file_path=stored_archive_path,
        original_size_bytes=comp.original_size_bytes,
        stored_size_bytes=comp.compressed_size_bytes,
        compression_ratio=comp.compression_ratio,
    )
    db.add(rec)
    append_chain_of_custody(
        db,
        case_id=case.id,
        investigator_id=current_user.id,
        investigator_name=current_user.full_name,
        action="CASE_COMPRESSED_ARCHIVE_CREATED",
        details=f"Created ZIP archive {arch_name} ({comp.file_count} files, {comp.compression_ratio}% reduction). Original evidence preserved unmodified.",
    )
    db.commit()
    if stored_archive_path != str(arch_path):
        remove_local_file(arch_path)

    return {
        "archive_filename": arch_name,
        "file_count": comp.file_count,
        "original_size_bytes": comp.original_size_bytes,
        "compressed_size_bytes": comp.compressed_size_bytes,
        "compression_ratio_percent": comp.compression_ratio,
    }


@router.get("/{case_id}/archives/{archive_filename}")
def download_case_archive(
    case_id: int,
    archive_filename: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case or not archive_filename.startswith(case.case_code):
        raise HTTPException(status_code=404, detail="Archive not found.")
    safe_archive_name = Path(archive_filename).name
    archive_record = (
        db.query(StorageRecord)
        .filter(StorageRecord.case_id == case.id, StorageRecord.record_type == "archive")
        .order_by(StorageRecord.id.desc())
        .all()
    )
    record = next((row for row in archive_record if storage_file_name(row.file_path) == safe_archive_name), None)
    if not record or not storage_file_exists(record.file_path):
        raise HTTPException(status_code=404, detail="Archive file missing.")
    return storage_file_response(record.file_path, filename=safe_archive_name, media_type="application/zip")


@router.post("/{case_id}/archive")
def archive_case(
    case_id: int,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    case = db.query(Case).options(joinedload(Case.investigator)).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    case.is_archived = True
    case.status = "Archived"
    case.archived_at = datetime.now(timezone.utc)
    append_chain_of_custody(
        db,
        case_id=case.id,
        investigator_id=current_user.id,
        investigator_name=current_user.full_name,
        action="CASE_ARCHIVED",
        details=f"Case {case.case_code} moved to archived state.",
    )
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CASE_ARCHIVED",
        resource_type="case",
        resource_id=case.case_code,
    )
    db.commit()
    return _serialize_case(db, case)


@router.post("/{case_id}/restore")
def restore_case(
    case_id: int,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    case = db.query(Case).options(joinedload(Case.investigator)).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    case.is_archived = False
    case.status = "Completed" if case.completed_at else "Pending"
    case.archived_at = None
    append_chain_of_custody(
        db,
        case_id=case.id,
        investigator_id=current_user.id,
        investigator_name=current_user.full_name,
        action="CASE_RESTORED",
        details=f"Case {case.case_code} restored from archive by {current_user.full_name}.",
    )
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CASE_RESTORED",
        resource_type="case",
        resource_id=case.case_code,
    )
    db.commit()
    return _serialize_case(db, case)
