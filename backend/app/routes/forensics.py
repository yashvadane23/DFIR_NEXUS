import csv
import io
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.audit.service import (
    append_audit_log,
    append_chain_of_custody,
    verify_audit_chain,
    verify_case_custody_chain,
)
from app.database.session import get_db
from app.models.auth import User
from app.models.case import Case, Evidence
from app.models.forensic import ChainOfCustody, TimelineEvent
from app.models.reporting import AuditLog
from app.security.auth import get_current_user, require_roles

router = APIRouter(tags=["Timeline & Chain of Custody"])


@router.get("/timeline/case/{case_id}")
def get_case_timeline(
    case_id: int,
    macb_flag: Optional[str] = None,
    evidence_type: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    q = db.query(TimelineEvent).filter(TimelineEvent.case_id == case_id)
    if macb_flag:
        q = q.filter(TimelineEvent.macb_flag == macb_flag.upper())
    if date_from:
        try:
            dt_from = datetime.fromisoformat(date_from)
            if dt_from.tzinfo is None:
                dt_from = dt_from.replace(tzinfo=timezone.utc)
            q = q.filter(TimelineEvent.event_timestamp_utc >= dt_from)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date_from format; use ISO-8601 (YYYY-MM-DD).") from exc
    if date_to:
        try:
            dt_to = datetime.fromisoformat(date_to)
            if dt_to.tzinfo is None:
                dt_to = dt_to.replace(tzinfo=timezone.utc)
            q = q.filter(TimelineEvent.event_timestamp_utc <= dt_to)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date_to format; use ISO-8601 (YYYY-MM-DD).") from exc

    events = q.order_by(TimelineEvent.event_timestamp_utc.asc(), TimelineEvent.id.asc()).all()
    if evidence_type:
        ev_ids = {e.id for e in db.query(Evidence).filter(Evidence.case_id == case_id, Evidence.category == evidence_type).all()}
        events = [e for e in events if e.evidence_id in ev_ids]

    return {
        "case_id": case.id,
        "case_code": case.case_code,
        "total_events": len(events),
        "anomaly_count": sum(1 for e in events if e.anomaly_flag),
        "events": [
            {
                "id": e.id,
                "evidence_id": e.evidence_id,
                "event_type": e.event_type,
                "macb_flag": e.macb_flag,
                "timestamp_utc": e.event_timestamp_utc.isoformat(),
                "timezone_assumption": e.timezone_assumption,
                "source_filename": e.source_filename,
                "description": e.description,
                "anomaly_flag": e.anomaly_flag,
                "anomaly_reason": e.anomaly_reason,
                "metadata": e.metadata_json,
            }
            for e in events
        ],
    }


@router.get("/timeline/case/{case_id}/export")
def export_case_timeline(
    case_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    events = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case_id)
        .order_by(TimelineEvent.event_timestamp_utc.asc())
        .all()
    )
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Timestamp (UTC)", "Timezone Assumption", "MACB Flag", "Event Type", "Filename", "Description", "Anomaly", "Anomaly Reason"])
    for e in events:
        w.writerow([
            e.event_timestamp_utc.isoformat(),
            e.timezone_assumption,
            e.macb_flag,
            e.event_type,
            e.source_filename,
            e.description,
            e.anomaly_flag,
            e.anomaly_reason or "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={case.case_code}_timeline.csv"},
    )


@router.get("/custody/case/{case_id}")
def get_chain_of_custody(
    case_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    entries = (
        db.query(ChainOfCustody)
        .filter(ChainOfCustody.case_id == case_id)
        .order_by(ChainOfCustody.id.asc())
        .all()
    )
    chain_valid, count, broken_id = verify_case_custody_chain(db, case_id)
    return {
        "case_id": case.id,
        "case_code": case.case_code,
        "chain_valid": chain_valid,
        "verified_entries": count,
        "broken_entry_id": broken_id,
        "entries": [
            {
                "id": c.id,
                "evidence_id": c.evidence_id,
                "investigator_id": c.investigator_id,
                "investigator_name": c.investigator_name,
                "action": c.action,
                "details": c.details,
                "file_hash_sha256": c.file_hash_sha256,
                "timestamp_utc": c.timestamp_utc.isoformat(),
                "previous_entry_hash": c.previous_entry_hash,
                "entry_hash": c.entry_hash,
            }
            for c in entries
        ],
    }


@router.get("/custody/case/{case_id}/export")
def export_chain_of_custody(
    case_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    entries = (
        db.query(ChainOfCustody)
        .filter(ChainOfCustody.case_id == case_id)
        .order_by(ChainOfCustody.id.asc())
        .all()
    )
    append_chain_of_custody(
        db,
        case_id=case.id,
        investigator_id=current_user.id,
        investigator_name=current_user.full_name,
        action="CHAIN_OF_CUSTODY_EXPORTED",
        details=f"Chain of Custody CSV exported by {current_user.full_name}.",
    )
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CUSTODY_EXPORTED",
        resource_type="case",
        resource_id=case.case_code,
    )
    db.commit()

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Entry ID", "UTC Timestamp", "Case Code", "Evidence ID", "Investigator", "Action", "Details", "File SHA-256", "Previous Entry Hash", "Entry Hash"])
    for c in entries:
        w.writerow([
            c.id,
            c.timestamp_utc.isoformat(),
            case.case_code,
            c.evidence_id or "",
            c.investigator_name,
            c.action,
            c.details,
            c.file_hash_sha256 or "",
            c.previous_entry_hash,
            c.entry_hash,
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={case.case_code}_chain_of_custody.csv"},
    )


@router.get("/custody/audit-logs")
def get_system_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    chain_valid, count, broken_id = verify_audit_chain(db)
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    return {
        "chain_valid": chain_valid,
        "total_records": count,
        "broken_record_id": broken_id,
        "items": [
            {
                "id": l.id,
                "username": l.username,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "status": l.status,
                "ip_address": l.ip_address,
                "timestamp_utc": l.timestamp_utc.isoformat(),
                "previous_hash": l.previous_hash,
                "record_hash": l.record_hash,
                "details": l.details_json,
            }
            for l in logs
        ],
    }
