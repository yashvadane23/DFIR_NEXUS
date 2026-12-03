import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session

from app.models.reporting import AuditLog
from app.models.forensic import ChainOfCustody

GENESIS_HASH = "0" * 64

audit_chain_lock = threading.RLock()
custody_chain_lock = threading.RLock()


def _sha256_str(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_audit_log(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    user_id: Optional[int] = None,
    username: str = "system",
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    status: str = "success",
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    """Append a tamper-evident, hash-chained audit record inside the active transaction."""
    with audit_chain_lock:
        q = db.query(AuditLog).order_by(AuditLog.id.desc())
        if db.bind and db.bind.dialect.name == "postgresql":
            q = q.with_for_update()
        last_record = q.first()
        prev_hash = last_record.record_hash if last_record else GENESIS_HASH
        ts = datetime.now(timezone.utc)
        details_dict = details or {}
        canonical = json.dumps(
            {
                "prev": prev_hash,
                "ts": ts.isoformat(),
                "username": username,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id or "",
                "status": status,
                "details": details_dict,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        record_hash = _sha256_str(canonical)
        entry = AuditLog(
            user_id=user_id,
            username=username,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            status=status,
            details_json=details_dict,
            timestamp_utc=ts,
            previous_hash=prev_hash,
            record_hash=record_hash,
        )
        db.add(entry)
        db.flush()
        return entry


def verify_audit_chain(db: Session) -> Tuple[bool, int, Optional[int]]:
    """Verify hash-chain integrity across all AuditLog rows. Returns (valid, count, broken_id)."""
    rows = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
    expected_prev = GENESIS_HASH
    for row in rows:
        if row.previous_hash != expected_prev:
            return False, len(rows), row.id
        ts = row.timestamp_utc
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        canonical = json.dumps(
            {
                "prev": row.previous_hash,
                "ts": ts.isoformat(),
                "username": row.username,
                "action": row.action,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id or "",
                "status": row.status,
                "details": row.details_json or {},
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        if _sha256_str(canonical) != row.record_hash:
            return False, len(rows), row.id
        expected_prev = row.record_hash
    return True, len(rows), None


def append_chain_of_custody(
    db: Session,
    *,
    case_id: int,
    investigator_id: int,
    investigator_name: str,
    action: str,
    details: str,
    evidence_id: Optional[int] = None,
    file_hash_sha256: Optional[str] = None,
) -> ChainOfCustody:
    """Append an immutable, hash-chained Chain of Custody entry for a case."""
    with custody_chain_lock:
        q = (
            db.query(ChainOfCustody)
            .filter(ChainOfCustody.case_id == case_id)
            .order_by(ChainOfCustody.id.desc())
        )
        if db.bind and db.bind.dialect.name == "postgresql":
            q = q.with_for_update()
        last_entry = q.first()
        prev_hash = last_entry.entry_hash if last_entry else GENESIS_HASH
        ts = datetime.now(timezone.utc)
        canonical = json.dumps(
            {
                "prev": prev_hash,
                "ts": ts.isoformat(),
                "case_id": case_id,
                "evidence_id": evidence_id,
                "investigator_id": investigator_id,
                "action": action,
                "file_hash_sha256": file_hash_sha256 or "",
                "details": details,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        entry_hash = _sha256_str(canonical)
        entry = ChainOfCustody(
            case_id=case_id,
            evidence_id=evidence_id,
            investigator_id=investigator_id,
            investigator_name=investigator_name,
            action=action,
            details=details,
            file_hash_sha256=file_hash_sha256,
            timestamp_utc=ts,
            previous_entry_hash=prev_hash,
            entry_hash=entry_hash,
        )
        db.add(entry)
        db.flush()
        return entry


def verify_case_custody_chain(db: Session, case_id: int) -> Tuple[bool, int, Optional[int]]:
    """Verify hash-chain integrity of Chain of Custody entries for a given case."""
    rows = (
        db.query(ChainOfCustody)
        .filter(ChainOfCustody.case_id == case_id)
        .order_by(ChainOfCustody.id.asc())
        .all()
    )
    expected_prev = GENESIS_HASH
    for row in rows:
        if row.previous_entry_hash != expected_prev:
            return False, len(rows), row.id
        ts = row.timestamp_utc
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        canonical = json.dumps(
            {
                "prev": row.previous_entry_hash,
                "ts": ts.isoformat(),
                "case_id": row.case_id,
                "evidence_id": row.evidence_id,
                "investigator_id": row.investigator_id,
                "action": row.action,
                "file_hash_sha256": row.file_hash_sha256 or "",
                "details": row.details,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        if _sha256_str(canonical) != row.entry_hash:
            return False, len(rows), row.id
        expected_prev = row.entry_hash
    return True, len(rows), None
