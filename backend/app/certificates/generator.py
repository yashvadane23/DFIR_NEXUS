import hashlib
import io
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER, landscape
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.audit.service import append_audit_log, append_chain_of_custody
from app.config.settings import settings
from app.forensic_engine.hashing.hasher import compute_file_hashes
from app.models.auth import User
from app.models.case import Case, Evidence, EvidenceHash
from app.models.forensic import StorageRecord
from app.models.reporting import Certificate, Report
from app.security.crypto_signing import sign_artifact_digest
from app.security.path_guard import ensure_within_directory
from app.services.s3_storage import remove_local_file, store_local_file


def _compute_case_merkle_sha256(db: Session, case_id: int) -> tuple[int, str]:
    evidences = db.query(Evidence).filter(Evidence.case_id == case_id).order_by(Evidence.evidence_uid.asc()).all()
    if not evidences:
        return 0, hashlib.sha256(f"EMPTY_CASE:{case_id}".encode("utf-8")).hexdigest()
    hashes = []
    for ev in evidences:
        h = (
            db.query(EvidenceHash)
            .filter(EvidenceHash.evidence_id == ev.id, EvidenceHash.copy_type == "original")
            .first()
        )
        if h:
            hashes.append(f"{ev.evidence_uid}:{h.sha256_hash}")
    digest = hashlib.sha256("|".join(hashes).encode("utf-8")).hexdigest()
    return len(evidences), digest


def issue_case_certificate(
    db: Session,
    *,
    case: Case,
    issuer: User,
    report: Optional[Report] = None,
) -> Certificate:
    """Issue a signed PDF verification certificate with QR code for a completed case."""
    cert_uid = f"CERT-DFIR-{uuid.uuid4().hex[:10].upper()}"
    ev_count, primary_sha256 = _compute_case_merkle_sha256(db, case.id)

    if report is None:
        report = (
            db.query(Report)
            .filter(Report.case_id == case.id)
            .order_by(Report.generated_at.desc())
            .first()
        )

    investigator = db.query(User).filter(User.id == case.investigator_id).first() or issuer
    issued_at = datetime.now(timezone.utc)
    completion_str = (case.completed_at or issued_at).strftime("%Y-%m-%d %H:%M:%S UTC")

    qr_payload = f"DFIR-NEXUS|CERT={cert_uid}|CASE={case.case_code}|SHA256={primary_sha256}"
    qr_img = qrcode.make(qr_payload)
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    qr_tmp_path = ensure_within_directory(settings.certificates_dir, settings.certificates_dir / f"{cert_uid}_qr.png")
    qr_tmp_path.write_bytes(qr_buf.getvalue())

    # Sign certificate metadata digest before embedding signature ID onto PDF
    cert_meta_digest = hashlib.sha256(
        f"{cert_uid}|{case.case_code}|{primary_sha256}|{ev_count}|{issued_at.isoformat()}".encode("utf-8")
    ).hexdigest()
    sig = sign_artifact_digest(
        db,
        signer=issuer,
        target_type="certificate",
        target_uid=cert_uid,
        target_sha256=cert_meta_digest,
    )

    pdf_path = ensure_within_directory(settings.certificates_dir, settings.certificates_dir / f"{cert_uid}.pdf")
    c = canvas.Canvas(str(pdf_path), pagesize=landscape(LETTER))
    w, h = landscape(LETTER)

    # Midnight Black border & Crimson accent
    c.setFillColor(colors.HexColor("#09090B"))
    c.rect(0, 0, w, h, fill=1, stroke=0)

    c.setStrokeColor(colors.HexColor("#DC143C"))
    c.setLineWidth(3)
    c.rect(24, 24, w - 48, h - 48, fill=0, stroke=1)

    c.setStrokeColor(colors.HexColor("#59434D"))
    c.setLineWidth(1)
    c.rect(34, 34, w - 68, h - 68, fill=0, stroke=1)

    c.setFillColor(colors.HexColor("#DC143C"))
    c.setFont("Helvetica-Bold", 24)
    c.drawString(54, h - 78, "DFIR-NEXUS")

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(54, h - 108, "CERTIFICATE OF FORENSIC PROCESSING & INTEGRITY VERIFICATION")

    c.setStrokeColor(colors.HexColor("#DC143C"))
    c.line(54, h - 122, w - 54, h - 122)

    fields = [
        ("Certificate ID", cert_uid),
        ("Case ID / Code", case.case_code),
        ("Case Title", case.title[:70]),
        ("Lead Investigator", f"{investigator.full_name} ({investigator.username})"),
        ("Completion Date", completion_str),
        ("Certificate Issued", issued_at.strftime("%Y-%m-%d %H:%M:%S UTC")),
        ("Evidence Files Processed", str(ev_count)),
        ("Verification SHA-256 Reference", primary_sha256),
        ("Associated Report ID", report.report_uid if report else "Pending Report Generation"),
        ("Digital Signature ID", f"{sig.signature_uid} ({sig.algorithm}, Cert Serial {sig.certificate_serial})"),
    ]
    y = h - 160
    for label, val in fields:
        c.setFillColor(colors.HexColor("#B59CA6"))
        c.setFont("Helvetica-Bold", 10)
        c.drawString(54, y, f"{label.upper()}:")
        c.setFillColor(colors.white)
        c.setFont("Helvetica", 10.5)
        c.drawString(260, y, val)
        y -= 28

    # Draw QR Code
    c.drawImage(str(qr_tmp_path), w - 190, 70, width=1.6 * inch, height=1.6 * inch)
    c.setFillColor(colors.HexColor("#B59CA6"))
    c.setFont("Helvetica", 8)
    c.drawCentredString(w - 132, 55, "SCAN TO VERIFY CERTIFICATE")

    # Forensic disclaimer (Requirement 9)
    c.setFillColor(colors.HexColor("#B59CA6"))
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(
        54,
        55,
        "Attestation Notice: This certificate confirms recorded digital processing, cryptographic hashing, and custody verification status within DFIR-NEXUS.",
    )
    c.drawString(
        54,
        44,
        "It does not independently guarantee legal admissibility or validate investigative conclusions outside judicial review.",
    )
    c.save()
    pdf_size = pdf_path.stat().st_size
    stored_pdf_path = store_local_file(pdf_path)

    try:
        qr_tmp_path.unlink(missing_ok=True)
    except OSError:
        pass

    cert = Certificate(
        certificate_uid=cert_uid,
        case_id=case.id,
        report_id=report.id if report else None,
        issued_by_id=issuer.id,
        signature_id=sig.id,
        evidence_count=ev_count,
        primary_sha256=primary_sha256,
        pdf_path=stored_pdf_path,
        qr_payload=qr_payload,
        status="Valid",
        issued_at=issued_at,
    )
    db.add(cert)
    db.flush()

    db.add(
        StorageRecord(
            case_id=case.id,
            record_type="certificate",
            file_path=stored_pdf_path,
            original_size_bytes=pdf_size,
            stored_size_bytes=pdf_size,
        )
    )
    append_chain_of_custody(
        db,
        case_id=case.id,
        investigator_id=issuer.id,
        investigator_name=issuer.full_name,
        action="CASE_CERTIFICATE_ISSUED",
        details=f"Issued verification certificate {cert_uid} for {ev_count} evidence file(s). Reference SHA-256: {primary_sha256}.",
        file_hash_sha256=primary_sha256,
    )
    append_audit_log(
        db,
        user_id=issuer.id,
        username=issuer.username,
        action="CERTIFICATE_ISSUED",
        resource_type="certificate",
        resource_id=cert_uid,
        details={"case_code": case.case_code, "primary_sha256": primary_sha256},
    )
    db.flush()
    if stored_pdf_path != str(pdf_path):
        remove_local_file(pdf_path)
    return cert
