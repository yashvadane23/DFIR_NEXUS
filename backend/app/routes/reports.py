from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.audit.service import append_audit_log, append_chain_of_custody
from app.certificates.generator import issue_case_certificate
from app.database.session import get_db
from app.forensic_engine.hashing.hasher import compute_file_hashes
from app.models.auth import User
from app.models.case import Case
from app.models.reporting import Certificate, DigitalSignature, Report
from app.reports.generator import generate_case_report
from app.schemas.common import ReportGenerateRequest, RevokeCertificateRequest
from app.security.auth import get_current_user, require_roles
from app.security.crypto_signing import verify_digital_signature
from app.services.s3_storage import (
    is_remote_storage_path,
    materialize_storage_path,
    storage_file_exists,
    storage_file_response,
)

router = APIRouter(tags=["Reports & Certificates"])


@router.get("/reports")
def list_reports(
    case_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Report)
    if case_id is not None:
        q = q.filter(Report.case_id == case_id)
    rows = q.order_by(Report.id.desc()).limit(200).all()
    res = []
    for r in rows:
        case = db.query(Case).filter(Case.id == r.case_id).first()
        sig = db.query(DigitalSignature).filter(DigitalSignature.id == r.signature_id).first() if r.signature_id else None
        res.append(
            {
                "id": r.id,
                "report_uid": r.report_uid,
                "case_id": r.case_id,
                "case_code": case.case_code if case else "",
                "case_title": case.title if case else "",
                "report_format": r.report_format,
                "file_size_bytes": r.file_size_bytes,
                "report_sha256": r.report_sha256,
                "signature_uid": sig.signature_uid if sig else None,
                "signer_name": sig.signer_name if sig else None,
                "signature_algorithm": sig.algorithm if sig else None,
                "certificate_serial": sig.certificate_serial if sig else None,
                "generated_at": r.generated_at.isoformat(),
            }
        )
    return {"items": res}


@router.post("/reports/generate")
def create_report(
    payload: ReportGenerateRequest,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == payload.case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    rep = generate_case_report(db, case=case, generator=current_user, report_format=payload.report_format)
    db.commit()
    sig = db.query(DigitalSignature).filter(DigitalSignature.id == rep.signature_id).first()
    return {
        "report_uid": rep.report_uid,
        "case_id": rep.case_id,
        "case_code": case.case_code,
        "report_format": rep.report_format,
        "file_size_bytes": rep.file_size_bytes,
        "report_sha256": rep.report_sha256,
        "signature_uid": sig.signature_uid if sig else None,
        "certificate_serial": sig.certificate_serial if sig else None,
        "generated_at": rep.generated_at.isoformat(),
    }


@router.get("/reports/{report_uid}/download")
def download_report(
    report_uid: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rep = db.query(Report).filter(Report.report_uid == report_uid).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found.")
    if not storage_file_exists(rep.file_path):
        raise HTTPException(status_code=404, detail="Report file missing from storage.")
    mime_map = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    filename = rep.file_path.rsplit("/", 1)[-1] if is_remote_storage_path(rep.file_path) else Path(rep.file_path).name
    return storage_file_response(
        rep.file_path,
        filename=filename,
        media_type=mime_map.get(rep.report_format, "application/octet-stream"),
    )


@router.get("/reports/{report_uid}/verify")
def verify_report(
    report_uid: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rep = db.query(Report).filter(Report.report_uid == report_uid).first()
    if not rep:
        raise HTTPException(status_code=404, detail="Report not found.")
    if not storage_file_exists(rep.file_path):
        return {"report_uid": report_uid, "file_present": False, "integrity_valid": False, "signature_valid": False}

    with materialize_storage_path(rep.file_path) as local_path:
        actual_sha256 = compute_file_hashes(local_path)["sha256"]
    integrity_valid = actual_sha256 == rep.report_sha256
    sig = db.query(DigitalSignature).filter(DigitalSignature.id == rep.signature_id).first() if rep.signature_id else None
    signature_valid = verify_digital_signature(sig, actual_sha256) if sig else False
    return {
        "report_uid": report_uid,
        "file_present": True,
        "recorded_sha256": rep.report_sha256,
        "actual_sha256": actual_sha256,
        "integrity_valid": integrity_valid,
        "signature_valid": signature_valid,
        "signer_name": sig.signer_name if sig else None,
        "algorithm": sig.algorithm if sig else None,
        "certificate_serial": sig.certificate_serial if sig else None,
    }


@router.get("/certificates")
def list_certificates(
    case_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Certificate)
    if case_id is not None:
        q = q.filter(Certificate.case_id == case_id)
    rows = q.order_by(Certificate.id.desc()).limit(200).all()
    items = []
    for c in rows:
        case = db.query(Case).filter(Case.id == c.case_id).first()
        sig = db.query(DigitalSignature).filter(DigitalSignature.id == c.signature_id).first() if c.signature_id else None
        rep = db.query(Report).filter(Report.id == c.report_id).first() if c.report_id else None
        items.append(
            {
                "id": c.id,
                "certificate_uid": c.certificate_uid,
                "case_id": c.case_id,
                "case_code": case.case_code if case else "",
                "case_title": case.title if case else "",
                "report_uid": rep.report_uid if rep else None,
                "evidence_count": c.evidence_count,
                "primary_sha256": c.primary_sha256,
                "qr_payload": c.qr_payload,
                "status": c.status,
                "revoked_reason": c.revoked_reason,
                "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None,
                "signature_uid": sig.signature_uid if sig else None,
                "signer_name": sig.signer_name if sig else None,
                "issued_at": c.issued_at.isoformat(),
            }
        )
    return {"items": items}


@router.post("/certificates/generate/{case_id}")
def generate_certificate_endpoint(
    case_id: int,
    current_user: User = Depends(require_roles("Administrator", "Investigator")),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    cert = issue_case_certificate(db, case=case, issuer=current_user)
    db.commit()
    return {"certificate_uid": cert.certificate_uid, "case_code": case.case_code, "status": cert.status}


@router.get("/certificates/{certificate_uid}/download")
def download_certificate(
    certificate_uid: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cert = db.query(Certificate).filter(Certificate.certificate_uid == certificate_uid).first()
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    if not storage_file_exists(cert.pdf_path):
        raise HTTPException(status_code=404, detail="Certificate PDF missing.")
    filename = cert.pdf_path.rsplit("/", 1)[-1] if is_remote_storage_path(cert.pdf_path) else Path(cert.pdf_path).name
    return storage_file_response(cert.pdf_path, filename=filename, media_type="application/pdf")


@router.get("/certificates/verify/{identifier}")
def verify_certificate(
    identifier: str,
    db: Session = Depends(get_db),
):
    """Verify a certificate by its unique Certificate ID or scanned QR payload string."""
    cert_uid = identifier.strip()
    if "CERT=" in cert_uid:
        for part in cert_uid.split("|"):
            if part.startswith("CERT="):
                cert_uid = part.split("=", 1)[1]
                break

    cert = db.query(Certificate).filter(Certificate.certificate_uid == cert_uid).first()
    if not cert:
        return {"found": False, "valid": False, "message": "Certificate ID not found in DFIR-NEXUS registry."}

    case = db.query(Case).filter(Case.id == cert.case_id).first()
    sig = db.query(DigitalSignature).filter(DigitalSignature.id == cert.signature_id).first() if cert.signature_id else None
    sig_valid = verify_digital_signature(sig) if sig else False
    is_valid = cert.status == "Valid" and sig_valid

    return {
        "found": True,
        "valid": is_valid,
        "status": cert.status,
        "certificate_uid": cert.certificate_uid,
        "case_code": case.case_code if case else "",
        "case_title": case.title if case else "",
        "evidence_count": cert.evidence_count,
        "primary_sha256": cert.primary_sha256,
        "signature_valid": sig_valid,
        "signer_name": sig.signer_name if sig else None,
        "certificate_serial": sig.certificate_serial if sig else None,
        "issued_at": cert.issued_at.isoformat(),
        "revoked_reason": cert.revoked_reason,
        "disclaimer": "Confirms recorded forensic processing and cryptographic verification status; does not independently guarantee legal admissibility.",
    }


@router.post("/certificates/{certificate_uid}/revoke")
def revoke_certificate(
    certificate_uid: str,
    payload: RevokeCertificateRequest,
    current_user: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    cert = db.query(Certificate).filter(Certificate.certificate_uid == certificate_uid).first()
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    cert.status = "Revoked"
    cert.revoked_reason = payload.reason.strip()
    cert.revoked_by_id = current_user.id
    cert.revoked_at = datetime.now(timezone.utc)

    append_chain_of_custody(
        db,
        case_id=cert.case_id,
        investigator_id=current_user.id,
        investigator_name=current_user.full_name,
        action="CERTIFICATE_REVOKED",
        details=f"Certificate {certificate_uid} revoked by Administrator. Reason: {cert.revoked_reason}",
    )
    append_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CERTIFICATE_REVOKED",
        resource_type="certificate",
        resource_id=certificate_uid,
        details={"reason": cert.revoked_reason},
    )
    db.commit()
    return {"certificate_uid": cert.certificate_uid, "status": cert.status, "revoked_reason": cert.revoked_reason}
