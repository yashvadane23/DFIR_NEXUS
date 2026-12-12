import csv
import io
import shutil
import tempfile
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from cryptography.exceptions import InvalidTag
from sqlalchemy.orm import Session, joinedload

from app.audit.service import append_audit_log, append_chain_of_custody
from app.database.session import get_db
from app.forensic_engine.encryption.aes_gcm import decrypt_file_aes_gcm, unwrap_case_dek
from app.forensic_engine.hashing.hasher import compute_file_hashes, verify_copy_integrity
from app.forensic_engine.pipeline import process_single_evidence_file
from app.models.auth import User
from app.models.case import Case, Evidence, EvidenceHash, EvidenceMetadata
from app.schemas.common import DecryptEvidenceRequest
from app.security.auth import get_current_user, require_roles
from app.security.path_guard import sanitize_filename
from app.services.s3_storage import (
    materialize_storage_path,
    storage_file_exists,
    storage_file_response,
)

router = APIRouter(prefix="/evidence", tags=["Evidence Manager & Hashing"])


def _serialize_evidence(ev: Evidence, include_details: bool = False) -> dict:
    orig_hash = next((h for h in ev.hashes if h.copy_type == "original"), None)
    work_hash = next((h for h in ev.hashes if h.copy_type == "working"), None)
    data = {
        "id": ev.id,
        "evidence_uid": ev.evidence_uid,
        "case_id": ev.case_id,
        "case_code": ev.case.case_code if ev.case else "",
        "original_filename": ev.original_filename,
        "category": ev.category,
        "mime_type": ev.mime_type,
        "detected_signature": ev.detected_signature,
        "extension": ev.extension,
        "file_size_bytes": ev.file_size_bytes,
        "is_encrypted": ev.is_encrypted,
        "integrity_status": ev.integrity_status,
        "suspicious_flag": ev.suspicious_flag,
        "suspicious_reason": ev.suspicious_reason,
        "malware_scan_status": ev.malware_scan_status,
        "processing_status": ev.processing_status,
        "investigator_name": ev.uploaded_by.full_name if ev.uploaded_by else "Unknown",
        "sha256": orig_hash.sha256_hash if orig_hash else None,
        "md5": orig_hash.md5_hash if orig_hash else None,
        "working_sha256": work_hash.sha256_hash if work_hash else None,
        "uploaded_at": ev.uploaded_at.isoformat(),
        "processed_at": ev.processed_at.isoformat() if ev.processed_at else None,
    }
    if include_details and ev.metadata_record:
        m = ev.metadata_record
        data["metadata"] = {
            "file_created_at": m.file_created_at.isoformat() if m.file_created_at else None,
            "file_modified_at": m.file_modified_at.isoformat() if m.file_modified_at else None,
            "file_accessed_at": m.file_accessed_at.isoformat() if m.file_accessed_at else None,
            "file_birth_at": m.file_birth_at.isoformat() if m.file_birth_at else None,
            "gps_latitude": m.gps_latitude,
            "gps_longitude": m.gps_longitude,
            "camera_make": m.camera_make,
            "camera_model": m.camera_model,
            "device_info": m.device_info,
            "author": m.author,
            "software": m.software,
            "image_width": m.image_width,
            "image_height": m.image_height,
            "duration_seconds": m.duration_seconds,
            "audio_codec": m.audio_codec,
            "video_codec": m.video_codec,
            "exiftool_used": m.exiftool_used,
            "raw_metadata": m.raw_metadata_json,
        }
    return data


@router.get("")
def list_evidence(
    case_id: Optional[int] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Evidence).options(
        joinedload(Evidence.case),
        joinedload(Evidence.uploaded_by),
        joinedload(Evidence.hashes),
        joinedload(Evidence.metadata_record),
    )
    if case_id is not None:
        q = q.filter(Evidence.case_id == case_id)
    if category:
        q = q.filter(Evidence.category == category)
    if search:
        term = f"%{search.strip()}%"
        hash_ev_ids = [
            h.evidence_id
            for h in db.query(EvidenceHash.evidence_id)
            .filter((EvidenceHash.sha256_hash.ilike(term)) | (EvidenceHash.md5_hash.ilike(term)))
            .all()
        ]
        q = q.filter(
            (Evidence.original_filename.ilike(term))
            | (Evidence.evidence_uid.ilike(term))
            | (Evidence.id.in_(hash_ev_ids))
        )
    items = q.order_by(Evidence.id.desc()).limit(limit).all()
    return {"items": [_serialize_evidence(e, include_details=True) for e in items]}


@router.post("/upload/{case_id}")
async def upload_evidence(
    case_id: int,
    files: List[UploadFile] = File(...),
    encryption_password: Optional[str] = Form(default=None),
    recovery_key: Optional[str] = Form(default=None),
    create_zip: bool = Form(default=False),
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    if case.is_archived:
        raise HTTPException(status_code=400, detail="Case is archived. Restore it before uploading new evidence.")

    dek = None
    if case.encryption_enabled:
        if not encryption_password and not recovery_key:
            raise HTTPException(status_code=400, detail="Case encryption is active; provide master password or recovery key to encrypt uploaded evidence.")
        try:
            dek = unwrap_case_dek(
                salt_b64=case.encryption_salt,
                verifier_bundle=case.encryption_verifier,
                password=encryption_password,
                recovery_key=recovery_key,
            )
        except Exception as exc:
            raise HTTPException(status_code=403, detail=f"Invalid case encryption password or recovery key: {exc}")

    ingested = []
    with tempfile.TemporaryDirectory(prefix="dfir_stage_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        for uf in files:
            safe_name = sanitize_filename(uf.filename or "upload.bin")
            staged_path = tmp_root / safe_name
            with open(staged_path, "wb") as out:
                while True:
                    chunk = await uf.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            try:
                ev = process_single_evidence_file(
                    db,
                    case=case,
                    uploader=current_user,
                    staged_file_path=staged_path,
                    original_filename=uf.filename or safe_name,
                    dek=dek,
                    create_zip=create_zip,
                )
                ingested.append(ev.id)
            except ValueError as exc:
                db.rollback()
                raise HTTPException(status_code=400, detail=str(exc))

        if case.status == "Pending":
            case.status = "Processing"
        db.commit()

    results = (
        db.query(Evidence)
        .options(joinedload(Evidence.case), joinedload(Evidence.uploaded_by), joinedload(Evidence.hashes), joinedload(Evidence.metadata_record))
        .filter(Evidence.id.in_(ingested))
        .all()
    )
    return {"uploaded_count": len(results), "items": [_serialize_evidence(e, include_details=True) for e in results]}


@router.get("/export-inventory")
def export_evidence_inventory(
    case_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Evidence).options(joinedload(Evidence.case), joinedload(Evidence.hashes), joinedload(Evidence.uploaded_by))
    if case_id is not None:
        q = q.filter(Evidence.case_id == case_id)
    items = q.order_by(Evidence.id.asc()).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Evidence UID", "Case Code", "Filename", "Category", "MIME", "Size Bytes", "Integrity", "SHA-256", "MD5", "Investigator", "Uploaded UTC"])
    for ev in items:
        h = next((x for x in ev.hashes if x.copy_type == "original"), None)
        writer.writerow([
            ev.evidence_uid,
            ev.case.case_code if ev.case else "",
            ev.original_filename,
            ev.category,
            ev.mime_type,
            ev.file_size_bytes,
            ev.integrity_status,
            h.sha256_hash if h else "",
            h.md5_hash if h else "",
            ev.uploaded_by.full_name if ev.uploaded_by else "",
            ev.uploaded_at.isoformat(),
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=dfir_nexus_evidence_inventory.csv"},
    )


@router.get("/{evidence_id}")
def get_evidence_detail(
    evidence_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = (
        db.query(Evidence)
        .options(joinedload(Evidence.case), joinedload(Evidence.uploaded_by), joinedload(Evidence.hashes), joinedload(Evidence.metadata_record))
        .filter(Evidence.id == evidence_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    return _serialize_evidence(ev, include_details=True)


@router.get("/{evidence_id}/preview")
def preview_evidence(
    evidence_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.query(Evidence).filter(Evidence.id == evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    work_storage_path = ev.working_path or ev.original_path
    if not storage_file_exists(work_storage_path):
        raise HTTPException(status_code=404, detail="Working copy unavailable.")

    if ev.mime_type == "image/svg+xml" or ev.extension == ".svg":
        # Never render untrusted SVG inline as active markup (prevents stored XSS)
        with materialize_storage_path(work_storage_path) as work_path:
            raw = work_path.read_bytes()[:65536]
        return {"preview_type": "text", "content": raw.decode("utf-8", errors="replace")}
    if ev.category == "Images" or ev.mime_type.startswith("image/"):
        return storage_file_response(
            work_storage_path,
            filename=ev.original_filename,
            media_type=ev.mime_type,
            headers={"X-Content-Type-Options": "nosniff"},
            disposition="inline",
        )
    if ev.mime_type == "application/pdf":
        return storage_file_response(
            work_storage_path,
            filename=ev.original_filename,
            media_type="application/pdf",
            headers={"X-Content-Type-Options": "nosniff"},
            disposition="inline",
        )
    if ev.category == "Text" or ev.mime_type.startswith("text/"):
        with materialize_storage_path(work_storage_path) as work_path:
            raw = work_path.read_bytes()[:65536]
        return {"preview_type": "text", "content": raw.decode("utf-8", errors="replace")}
    return {"preview_type": "unsupported", "message": f"Direct browser preview disabled for category '{ev.category}' ({ev.mime_type}). Download working copy in isolated analysis environment."}


@router.get("/{evidence_id}/download")
def download_evidence(
    evidence_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.query(Evidence).filter(Evidence.id == evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    work_path = ev.working_path or ev.original_path
    if not storage_file_exists(work_path):
        raise HTTPException(status_code=404, detail="Working copy missing.")

    append_chain_of_custody(
        db,
        case_id=ev.case_id,
        evidence_id=ev.id,
        investigator_id=current_user.id,
        investigator_name=current_user.full_name,
        action="EVIDENCE_DOWNLOADED",
        details=f"Authorized download of working copy for {ev.evidence_uid} ({ev.original_filename}).",
    )
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="EVIDENCE_DOWNLOADED",
        resource_type="evidence",
        resource_id=ev.evidence_uid,
    )
    db.commit()
    return storage_file_response(
        work_path,
        filename=ev.original_filename,
        media_type=ev.mime_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/{evidence_id}/decrypt")
def decrypt_evidence_download(
    evidence_id: int,
    payload: DecryptEvidenceRequest,
    current_user: User = Depends(require_roles("Administrator", "Investigator", "Analyst")),
    db: Session = Depends(get_db),
):
    ev = db.query(Evidence).options(joinedload(Evidence.case)).filter(Evidence.id == evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    if not ev.is_encrypted or not ev.encrypted_path:
        raise HTTPException(status_code=400, detail="This evidence file does not have an encrypted copy.")
    if not storage_file_exists(ev.encrypted_path):
        raise HTTPException(status_code=404, detail="Encrypted artifact missing.")

    try:
        dek = unwrap_case_dek(
            salt_b64=ev.case.encryption_salt,
            verifier_bundle=ev.case.encryption_verifier,
            password=payload.password,
            recovery_key=payload.recovery_key,
        )
        with materialize_storage_path(ev.encrypted_path) as enc_path:
            plaintext = decrypt_file_aes_gcm(enc_path, dek)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Encrypted artifact missing.") from exc
    except (InvalidTag, ValueError) as exc:
        raise HTTPException(status_code=403, detail=f"Decryption failed: {exc}") from exc

    append_chain_of_custody(
        db,
        case_id=ev.case_id,
        evidence_id=ev.id,
        investigator_id=current_user.id,
        investigator_name=current_user.full_name,
        action="EVIDENCE_DECRYPTED",
        details=f"AES-256-GCM decryption verified for {ev.evidence_uid}.",
    )
    db.commit()
    return Response(
        content=plaintext,
        media_type=ev.mime_type,
        headers={"Content-Disposition": f'attachment; filename="decrypted_{ev.safe_filename}"'},
    )


@router.post("/{evidence_id}/verify-hash")
def verify_evidence_hash(
    evidence_id: int,
    current_user: User = Depends(require_roles("Administrator", "Investigator", "Analyst")),
    db: Session = Depends(get_db),
):
    ev = db.query(Evidence).options(joinedload(Evidence.hashes)).filter(Evidence.id == evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence not found.")

    if not storage_file_exists(ev.original_path) or not storage_file_exists(ev.working_path or ev.original_path):
        ev.integrity_status = "Corrupted"
        db.commit()
        return {"verified": False, "integrity_status": "Corrupted", "reason": "Original or working file missing from storage."}

    recorded_orig = next((h for h in ev.hashes if h.copy_type == "original"), None)
    with ExitStack() as stack:
        orig_path = stack.enter_context(materialize_storage_path(ev.original_path))
        work_path = stack.enter_context(materialize_storage_path(ev.working_path or ev.original_path))
        match, current_orig, current_work = verify_copy_integrity(orig_path, work_path)
    orig_matches_baseline = bool(recorded_orig and recorded_orig.sha256_hash == current_orig["sha256"])

    verified = match and orig_matches_baseline
    ev.integrity_status = "Verified" if verified else "Modified"

    if recorded_orig:
        recorded_orig.verified = orig_matches_baseline
        recorded_orig.verified_by_id = current_user.id
        recorded_orig.verified_at = datetime.now(timezone.utc)

    append_chain_of_custody(
        db,
        case_id=ev.case_id,
        evidence_id=ev.id,
        investigator_id=current_user.id,
        investigator_name=current_user.full_name,
        action="HASH_VERIFICATION_EXECUTED",
        details=f"Manual hash verification for {ev.evidence_uid}: Verified={verified}. Original SHA-256={current_orig['sha256']}.",
        file_hash_sha256=current_orig["sha256"],
    )
    db.commit()

    return {
        "evidence_uid": ev.evidence_uid,
        "verified": verified,
        "integrity_status": ev.integrity_status,
        "baseline_sha256": recorded_orig.sha256_hash if recorded_orig else None,
        "original_current": current_orig,
        "working_current": current_work,
        "copies_match": match,
    }


@router.post("/verify-manual")
async def manual_hash_lookup_or_compare(
    file: Optional[UploadFile] = File(default=None),
    expected_sha256: Optional[str] = Form(default=None),
    expected_md5: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    computed = None
    if file is not None:
        with tempfile.NamedTemporaryFile(delete=False) as tf:
            tmp = Path(tf.name)
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                tf.write(chunk)
        try:
            computed = compute_file_hashes(tmp)
        finally:
            tmp.unlink(missing_ok=True)

    target_sha = (expected_sha256 or (computed["sha256"] if computed else "")).strip().lower()
    target_md5 = (expected_md5 or (computed["md5"] if computed else "")).strip().lower()

    matched_records = []
    if target_sha or target_md5:
        q = db.query(EvidenceHash)
        if target_sha:
            q = q.filter(EvidenceHash.sha256_hash == target_sha)
        elif target_md5:
            q = q.filter(EvidenceHash.md5_hash == target_md5)
        for h in q.limit(20).all():
            ev = db.query(Evidence).filter(Evidence.id == h.evidence_id).first()
            matched_records.append(
                {
                    "evidence_uid": ev.evidence_uid if ev else None,
                    "filename": ev.original_filename if ev else None,
                    "copy_type": h.copy_type,
                    "sha256": h.sha256_hash,
                    "md5": h.md5_hash,
                }
            )

    sha_match = None
    if computed and expected_sha256:
        sha_match = computed["sha256"].lower() == expected_sha256.strip().lower()

    return {
        "computed_hashes": computed,
        "expected_sha256_match": sha_match,
        "database_matches": matched_records,
    }
