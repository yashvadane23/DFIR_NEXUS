import os
import shutil
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.audit.service import append_audit_log, append_chain_of_custody
from app.config.settings import settings
from app.forensic_engine.categorization.classifier import CATEGORY_FOLDER_MAP, classify_evidence_file
from app.forensic_engine.compression.zipper import create_case_zip_archive
from app.forensic_engine.encryption.aes_gcm import encrypt_file_aes_gcm
from app.forensic_engine.hashing.hasher import compute_file_hashes, verify_copy_integrity
from app.forensic_engine.metadata.extractor import extract_file_metadata
from app.forensic_engine.timeline.reconstructor import generate_timeline_for_evidence
from app.models.auth import User
from app.models.case import Case, Evidence, EvidenceHash, EvidenceMetadata
from app.models.forensic import ProcessingLog, StorageRecord
from app.security.path_guard import ensure_within_directory, sanitize_filename
from app.services.s3_storage import materialize_storage_path, remove_local_file, store_local_file


def _scan_with_clamav_if_configured(file_path: Path) -> str:
    """Scan file using ClamAV daemon (INSTREAM) or clamscan ONLY if enabled/configured."""
    if not settings.CLAMAV_ENABLED:
        return "Not Configured"
    try:
        with socket.create_connection((settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=5) as sock:
            sock.sendall(b"zINSTREAM\0")
            with open(file_path, "rb") as f:
                while True:
                    chunk = f.read(8192)
                    if not chunk:
                        break
                    sock.sendall(len(chunk).to_bytes(4, "big") + chunk)
            sock.sendall((0).to_bytes(4, "big"))
            resp = sock.recv(1024).decode("utf-8", errors="ignore").strip("\x00\n ")
            return resp or "Scan Completed"
    except Exception as exc:
        return f"Scanner Unavailable: {exc}"


def _log_step(
    db: Session,
    case_id: int,
    step_name: str,
    message: str,
    status: str = "success",
    evidence_id: Optional[int] = None,
    details: Optional[dict] = None,
) -> None:
    db.add(
        ProcessingLog(
            case_id=case_id,
            evidence_id=evidence_id,
            step_name=step_name,
            status=status,
            message=message,
            details_json=details or {},
        )
    )
    db.flush()


def get_case_storage_dirs(case_code: str) -> dict[str, Path]:
    base = ensure_within_directory(settings.cases_dir, settings.cases_dir / case_code)
    dirs = {
        "base": base,
        "original": base / "original",
        "working": base / "working",
        "encrypted": base / "encrypted",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs


def _process_single_evidence_file_local(
    db: Session,
    *,
    case: Case,
    uploader: User,
    staged_file_path: Path,
    original_filename: str,
    dek: Optional[bytes] = None,
    create_zip: bool = False,
) -> Evidence:
    """
    Execute the 10-step single-click forensic evidence processing pipeline:
    1. Validate uploaded file & check storage quota
    2. Generate unique Evidence ID
    3. Preserve original evidence (read-only) & create isolated working copy
    4. Calculate SHA-256 and MD5 hashes (before & after)
    5. Extract read-only metadata & EXIF
    6. Classify file into categorized directory
    7. Generate AES-256-GCM encrypted storage copy if DEK provided
    8. Create compressed archive when requested (never replacing original)
    9. Record Chain of Custody, Timeline, Storage, and Audit Logs
    10. Update processing & case storage status
    """
    if not staged_file_path.exists() or not staged_file_path.is_file():
        raise FileNotFoundError(f"Staged evidence file not found: {staged_file_path}")

    file_size = staged_file_path.stat().st_size
    max_bytes = settings.MAX_UPLOAD_FILE_SIZE_MB * 1024 * 1024
    if file_size > max_bytes:
        raise ValueError(f"File '{original_filename}' exceeds max upload size ({settings.MAX_UPLOAD_FILE_SIZE_MB} MB).")

    quota_bytes = case.quota_mb * 1024 * 1024
    if case.storage_used_bytes + file_size > quota_bytes:
        raise ValueError(
            f"Case storage quota exceeded ({case.quota_mb} MB). Current usage: {round(case.storage_used_bytes / (1024*1024), 2)} MB."
        )

    evidence_uid = f"EVD-{uuid.uuid4().hex[:12].upper()}"
    safe_name = sanitize_filename(original_filename)
    case_dirs = get_case_storage_dirs(case.case_code)
    encrypted_path: Optional[Path] = None
    archive_path: Optional[Path] = None
    encrypted_record: Optional[StorageRecord] = None
    archive_record: Optional[StorageRecord] = None

    # Step 4a: Pre-ingestion hash on staged file
    pre_hashes = compute_file_hashes(staged_file_path)

    # Step 6a: Classify using magic bytes, signatures, and extension validation
    cls = classify_evidence_file(staged_file_path, original_filename)
    cat_folder = CATEGORY_FOLDER_MAP.get(cls.category, "Other_Unknown")

    # Step 3: Preserve immutable original and create categorized working copy
    orig_dir = ensure_within_directory(case_dirs["original"], case_dirs["original"] / cat_folder)
    work_dir = ensure_within_directory(case_dirs["working"], case_dirs["working"] / cat_folder)
    orig_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    orig_path = ensure_within_directory(orig_dir, orig_dir / f"{evidence_uid}_{safe_name}")
    work_path = ensure_within_directory(work_dir, work_dir / f"{evidence_uid}_{safe_name}")

    shutil.copy2(staged_file_path, orig_path)
    shutil.copy2(orig_path, work_path)

    # Enforce read-only permissions on original evidence
    try:
        os.chmod(orig_path, 0o444)
    except OSError:
        pass

    # Step 4b: Verify post-preservation integrity (Original vs Working vs Pre-Ingestion)
    match, orig_hashes, work_hashes = verify_copy_integrity(orig_path, work_path)
    integrity_status = "Verified" if (match and orig_hashes["sha256"] == pre_hashes["sha256"]) else "Modified"

    # Optional malware scan if ClamAV configured
    malware_status = _scan_with_clamav_if_configured(work_path)
    suspicious_flag = cls.suspicious_mismatch or ("FOUND" in malware_status.upper())
    suspicious_reason = cls.mismatch_reason
    if "FOUND" in malware_status.upper():
        suspicious_reason = f"{suspicious_reason} | Malware detected: {malware_status}".strip(" |")

    ev = Evidence(
        evidence_uid=evidence_uid,
        case_id=case.id,
        uploaded_by_id=uploader.id,
        original_filename=original_filename,
        safe_filename=safe_name,
        category=cls.category,
        mime_type=cls.mime_type,
        detected_signature=cls.detected_signature,
        extension=cls.extension,
        file_size_bytes=file_size,
        original_path=str(orig_path),
        working_path=str(work_path),
        is_encrypted=False,
        integrity_status=integrity_status,
        suspicious_flag=suspicious_flag,
        suspicious_reason=suspicious_reason or None,
        malware_scan_status=malware_status,
        processing_status="Processing",
    )
    db.add(ev)
    db.flush()

    _log_step(db, case.id, "VALIDATE_AND_PRESERVE", f"Preserved immutable original for {original_filename}", evidence_id=ev.id)

    # Store Original & Working hash rows
    db.add(
        EvidenceHash(
            evidence_id=ev.id,
            copy_type="original",
            md5_hash=orig_hashes["md5"],
            sha256_hash=orig_hashes["sha256"],
            verified=True,
            verified_by_id=uploader.id,
            verified_at=datetime.now(timezone.utc),
        )
    )
    db.add(
        EvidenceHash(
            evidence_id=ev.id,
            copy_type="working",
            md5_hash=work_hashes["md5"],
            sha256_hash=work_hashes["sha256"],
            verified=match,
            verified_by_id=uploader.id,
            verified_at=datetime.now(timezone.utc),
        )
    )
    _log_step(
        db,
        case.id,
        "DUAL_HASHING",
        f"SHA-256: {orig_hashes['sha256']} | MD5: {orig_hashes['md5']}",
        evidence_id=ev.id,
    )

    # Step 5: Read-only Metadata & EXIF extraction (from working/original read-only)
    meta_dict = extract_file_metadata(orig_path, cls.mime_type, cls.extension)
    meta_record = EvidenceMetadata(evidence_id=ev.id, **meta_dict)
    db.add(meta_record)
    db.flush()
    _log_step(db, case.id, "METADATA_EXTRACTION", f"Extracted metadata (ExifTool={meta_dict['exiftool_used']})", evidence_id=ev.id)

    # Verify original wasn't modified during metadata extraction
    post_meta_hashes = compute_file_hashes(orig_path)
    if post_meta_hashes["sha256"] != orig_hashes["sha256"]:
        ev.integrity_status = "Modified"

    # Step 7: AES-256-GCM encrypted copy if DEK is supplied
    if dek is not None:
        enc_dir = ensure_within_directory(case_dirs["encrypted"], case_dirs["encrypted"] / cat_folder)
        encrypted_path = ensure_within_directory(enc_dir, enc_dir / f"{evidence_uid}_{safe_name}.dfnx")
        enc_size = encrypt_file_aes_gcm(orig_path, encrypted_path, dek)
        enc_hashes = compute_file_hashes(encrypted_path)
        ev.is_encrypted = True
        db.add(
            EvidenceHash(
                evidence_id=ev.id,
                copy_type="encrypted",
                md5_hash=enc_hashes["md5"],
                sha256_hash=enc_hashes["sha256"],
                verified=True,
                verified_by_id=uploader.id,
                verified_at=datetime.now(timezone.utc),
            )
        )
        encrypted_record = StorageRecord(
            case_id=case.id,
            record_type="encrypted",
            file_path=str(encrypted_path),
            original_size_bytes=file_size,
            stored_size_bytes=enc_size,
        )
        db.add(encrypted_record)
        _log_step(
            db,
            case.id,
            "AES_256_ENCRYPTION",
            f"Encrypted copy created at {encrypted_path.name}",
            evidence_id=ev.id,
        )

    # Step 8: Optional ZIP archive
    if create_zip:
        archive_path = ensure_within_directory(
            settings.archives_dir,
            settings.archives_dir / f"{case.case_code}_{evidence_uid}.zip",
        )
        comp = create_case_zip_archive([(work_path, f"{cat_folder}/{safe_name}")], archive_path)
        archive_record = StorageRecord(
            case_id=case.id,
            record_type="archive",
            file_path=str(comp.archive_path),
            original_size_bytes=comp.original_size_bytes,
            stored_size_bytes=comp.compressed_size_bytes,
            compression_ratio=comp.compression_ratio,
        )
        db.add(archive_record)
        _log_step(
            db,
            case.id,
            "COMPRESSION",
            f"Compressed archive created ({comp.compression_ratio}% reduction)",
            evidence_id=ev.id,
        )

    # Record original & working StorageRecords and update case storage_used_bytes
    original_record = StorageRecord(
        case_id=case.id,
        record_type="original",
        file_path=str(orig_path),
        original_size_bytes=file_size,
        stored_size_bytes=file_size,
    )
    working_record = StorageRecord(
        case_id=case.id,
        record_type="working",
        file_path=str(work_path),
        original_size_bytes=file_size,
        stored_size_bytes=file_size,
    )
    db.add(original_record)
    db.add(working_record)
    case.storage_used_bytes += file_size

    # Step 9: Timeline, Chain of Custody, Audit Log
    generate_timeline_for_evidence(db, case_id=case.id, evidence=ev, meta=meta_record)

    append_chain_of_custody(
        db,
        case_id=case.id,
        evidence_id=ev.id,
        investigator_id=uploader.id,
        investigator_name=uploader.full_name,
        action="EVIDENCE_INGESTED_AND_PROCESSED",
        details=f"Ingested '{original_filename}' ({file_size} bytes) into category '{cls.category}'. Integrity={ev.integrity_status}.",
        file_hash_sha256=orig_hashes["sha256"],
    )

    append_audit_log(
        db,
        user_id=uploader.id,
        username=uploader.username,
        action="EVIDENCE_PROCESSED",
        resource_type="evidence",
        resource_id=ev.evidence_uid,
        details={"case_code": case.case_code, "category": cls.category, "sha256": orig_hashes["sha256"]},
    )

    ev.processing_status = "Completed"
    ev.processed_at = datetime.now(timezone.utc)
    _log_step(db, case.id, "PIPELINE_COMPLETE", f"Completed processing {evidence_uid}", evidence_id=ev.id)

    local_artifacts = [orig_path, work_path]
    if encrypted_path:
        local_artifacts.append(encrypted_path)
    if archive_path:
        local_artifacts.append(archive_path)
    stored_paths = {str(path): store_local_file(path) for path in local_artifacts}
    ev.original_path = stored_paths[str(orig_path)]
    ev.working_path = stored_paths[str(work_path)]
    if encrypted_path and encrypted_record:
        ev.encrypted_path = stored_paths[str(encrypted_path)]
        encrypted_record.file_path = ev.encrypted_path
    if archive_path and archive_record:
        archive_record.file_path = stored_paths[str(archive_path)]
    original_record.file_path = ev.original_path
    working_record.file_path = ev.working_path
    db.flush()

    for path in local_artifacts:
        if stored_paths[str(path)] != str(path):
            remove_local_file(path)

    return ev


def process_single_evidence_file(
    db: Session,
    *,
    case: Case,
    uploader: User,
    staged_file_path: Path | str,
    original_filename: str,
    dek: Optional[bytes] = None,
    create_zip: bool = False,
) -> Evidence:
    with materialize_storage_path(staged_file_path) as local_staged_path:
        return _process_single_evidence_file_local(
            db,
            case=case,
            uploader=uploader,
            staged_file_path=local_staged_path,
            original_filename=original_filename,
            dek=dek,
            create_zip=create_zip,
        )
