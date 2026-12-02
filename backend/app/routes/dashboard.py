from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.auth import User
from app.models.case import Case, Evidence, EvidenceHash
from app.models.reporting import AuditLog, Certificate, Report
from app.security.auth import get_current_user
from app.services.telemetry import collect_system_telemetry

router = APIRouter(prefix="/dashboard", tags=["Dashboard & Telemetry"])


@router.get("/summary")
def dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total_cases = db.query(Case).count()
    pending_cases = db.query(Case).filter(Case.status == "Pending").count()
    processing_cases = db.query(Case).filter(Case.status == "Processing").count()
    completed_cases = db.query(Case).filter(Case.status == "Completed").count()
    failed_cases = db.query(Case).filter(Case.status == "Failed").count()
    paused_cases = db.query(Case).filter(Case.status == "Paused").count()
    archived_cases = db.query(Case).filter((Case.is_archived == True) | (Case.status == "Archived")).count()  # noqa: E712
    active_cases = db.query(Case).filter(Case.status.in_(["Pending", "Processing", "Paused"])).count()

    total_files = db.query(Evidence).count()
    verified_files = db.query(Evidence).filter(Evidence.integrity_status == "Verified").count()
    suspicious_files = db.query(Evidence).filter(Evidence.suspicious_flag == True).count()  # noqa: E712

    cat_rows = (
        db.query(Evidence.category, func.count(Evidence.id))
        .group_by(Evidence.category)
        .all()
    )
    categories = [{"category": cat, "count": cnt} for cat, cnt in cat_rows]

    status_breakdown = [
        {"status": "Completed", "count": completed_cases},
        {"status": "Processing", "count": processing_cases},
        {"status": "Pending", "count": pending_cases},
        {"status": "Failed", "count": failed_cases},
        {"status": "Paused", "count": paused_cases},
        {"status": "Archived", "count": archived_cases},
    ]

    recent_audit = (
        db.query(AuditLog)
        .order_by(AuditLog.id.desc())
        .limit(12)
        .all()
    )

    return {
        "widgets": {
            "total_cases": total_cases,
            "active_cases": active_cases,
            "pending_cases": pending_cases,
            "processing_cases": processing_cases,
            "completed_cases": completed_cases,
            "failed_cases": failed_cases,
            "archived_cases": archived_cases,
            "total_files_analyzed": total_files,
            "integrity_verified_files": verified_files,
            "suspicious_content_flagged": suspicious_files,
        },
        "categories": categories,
        "status_breakdown": status_breakdown,
        "recent_notifications": [
            {
                "id": a.id,
                "action": a.action,
                "username": a.username,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "status": a.status,
                "timestamp_utc": a.timestamp_utc.isoformat(),
            }
            for a in recent_audit
        ],
    }


@router.get("/telemetry")
def system_telemetry(current_user: User = Depends(get_current_user)):
    return collect_system_telemetry()


@router.get("/search")
def global_search(
    q: str = Query(..., min_length=2, max_length=128),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    term = f"%{q.strip()}%"
    cases = (
        db.query(Case)
        .filter((Case.case_code.ilike(term)) | (Case.title.ilike(term)))
        .limit(10)
        .all()
    )
    evidences = (
        db.query(Evidence)
        .filter((Evidence.original_filename.ilike(term)) | (Evidence.evidence_uid.ilike(term)))
        .limit(10)
        .all()
    )
    hashes = (
        db.query(EvidenceHash)
        .filter((EvidenceHash.sha256_hash.ilike(term)) | (EvidenceHash.md5_hash.ilike(term)))
        .limit(10)
        .all()
    )
    certs = db.query(Certificate).filter(Certificate.certificate_uid.ilike(term)).limit(5).all()
    reports = db.query(Report).filter(Report.report_uid.ilike(term)).limit(5).all()

    return {
        "query": q,
        "cases": [{"id": c.id, "case_code": c.case_code, "title": c.title, "status": c.status} for c in cases],
        "evidence": [{"id": e.id, "evidence_uid": e.evidence_uid, "filename": e.original_filename, "case_id": e.case_id, "category": e.category} for e in evidences],
        "hashes": [{"evidence_id": h.evidence_id, "sha256": h.sha256_hash, "md5": h.md5_hash} for h in hashes],
        "certificates": [{"certificate_uid": c.certificate_uid, "case_id": c.case_id, "status": c.status} for c in certs],
        "reports": [{"report_uid": r.report_uid, "case_id": r.case_id, "format": r.report_format} for r in reports],
    }
