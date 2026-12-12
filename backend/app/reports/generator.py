import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

from docx import Document as DocxDocument
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pptx import Presentation
from pptx.util import Inches, Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.audit.service import append_audit_log, append_chain_of_custody
from app.config.settings import settings
from app.forensic_engine.hashing.hasher import compute_file_hashes
from app.models.auth import User
from app.models.case import Case, Evidence, EvidenceHash, EvidenceMetadata
from app.models.forensic import ChainOfCustody, StorageRecord, TimelineEvent
from app.models.reporting import Report
from app.security.crypto_signing import sign_artifact_digest
from app.security.path_guard import ensure_within_directory
from app.services.s3_storage import remove_local_file, store_local_file


def _collect_case_report_data(db: Session, case: Case, investigator: User) -> Dict[str, Any]:
    evidence_list = db.query(Evidence).filter(Evidence.case_id == case.id).order_by(Evidence.id.asc()).all()
    timeline = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case.id)
        .order_by(TimelineEvent.event_timestamp_utc.asc())
        .all()
    )
    custody = (
        db.query(ChainOfCustody)
        .filter(ChainOfCustody.case_id == case.id)
        .order_by(ChainOfCustody.id.asc())
        .all()
    )

    inventory: List[Dict[str, Any]] = []
    suspicious_findings: List[Dict[str, Any]] = []
    verified_count = 0
    for ev in evidence_list:
        orig_hash = (
            db.query(EvidenceHash)
            .filter(EvidenceHash.evidence_id == ev.id, EvidenceHash.copy_type == "original")
            .first()
        )
        meta = db.query(EvidenceMetadata).filter(EvidenceMetadata.evidence_id == ev.id).first()
        if ev.integrity_status == "Verified":
            verified_count += 1
        row = {
            "evidence_uid": ev.evidence_uid,
            "filename": ev.original_filename,
            "category": ev.category,
            "mime_type": ev.mime_type,
            "size_bytes": ev.file_size_bytes,
            "sha256": orig_hash.sha256_hash if orig_hash else "N/A",
            "md5": orig_hash.md5_hash if orig_hash else "N/A",
            "integrity_status": ev.integrity_status,
            "suspicious_flag": ev.suspicious_flag,
            "suspicious_reason": ev.suspicious_reason or "",
            "author": meta.author if meta else None,
            "camera": meta.device_info if meta else None,
            "gps": f"{meta.gps_latitude}, {meta.gps_longitude}" if (meta and meta.gps_latitude is not None) else None,
            "software": meta.software if meta else None,
            "created_utc": meta.file_created_at.isoformat() if (meta and meta.file_created_at) else "N/A",
            "modified_utc": meta.file_modified_at.isoformat() if (meta and meta.file_modified_at) else "N/A",
        }
        inventory.append(row)
        if ev.suspicious_flag:
            suspicious_findings.append(
                {
                    "evidence_uid": ev.evidence_uid,
                    "filename": ev.original_filename,
                    "reason": ev.suspicious_reason or "Signature/extension anomaly flagged",
                }
            )

    for tl in timeline:
        if tl.anomaly_flag:
            suspicious_findings.append(
                {
                    "evidence_uid": tl.metadata_json.get("evidence_uid", "CASE"),
                    "filename": tl.source_filename,
                    "reason": tl.anomaly_reason or tl.description,
                }
            )

    analysis_summary = (
        f"Total Evidence Items: {len(inventory)} | Integrity Verified: {verified_count}/{len(inventory)} | "
        f"Timeline Events Reconstructed: {len(timeline)} | Suspicious Findings Flagged: {len(suspicious_findings)}."
    )
    conclusions = (
        case.conclusions
        or f"Automated forensic acquisition, dual-hashing (SHA-256/MD5), metadata extraction, and MACB timeline reconstruction completed for case {case.case_code}. {len(suspicious_findings)} anomaly indicator(s) require examiner review."
    )

    return {
        "case_name": case.title,
        "case_id": case.case_code,
        "case_status": case.status,
        "priority": case.priority,
        "investigator_name": investigator.full_name,
        "investigator_username": investigator.username,
        "investigation_date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "inventory": inventory,
        "timeline": timeline,
        "custody": custody,
        "analysis_results": analysis_summary,
        "suspicious_findings": suspicious_findings,
        "conclusions": conclusions,
    }


def _render_pdf(data: Dict[str, Any], out_path: Path, report_uid: str, signer_name: str) -> None:
    doc = SimpleDocTemplate(str(out_path), pagesize=LETTER, title=f"DFIR-NEXUS Report {report_uid}")
    styles = getSampleStyleSheet()
    crimson = colors.HexColor("#DC143C")
    midnight = colors.HexColor("#09090B")
    ash = colors.HexColor("#59434D")

    h1 = ParagraphStyle("DFIR_H1", parent=styles["Heading1"], textColor=crimson, fontSize=18, spaceAfter=8)
    h2 = ParagraphStyle("DFIR_H2", parent=styles["Heading2"], textColor=ash, fontSize=12, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("DFIR_Body", parent=styles["BodyText"], fontSize=9, leading=12)

    story = [
        Paragraph("DFIR-NEXUS FORENSIC INVESTIGATION REPORT", h1),
        Paragraph(
            f"<b>Report ID:</b> {report_uid} &nbsp;|&nbsp; <b>Case ID:</b> {data['case_id']} &nbsp;|&nbsp; "
            f"<b>Case Name:</b> {data['case_name']}",
            body,
        ),
        Paragraph(
            f"<b>Investigator:</b> {data['investigator_name']} ({data['investigator_username']}) &nbsp;|&nbsp; "
            f"<b>Investigation Date:</b> {data['investigation_date']}",
            body,
        ),
        Spacer(1, 10),
        Paragraph("1. Analysis Results & Executive Summary", h2),
        Paragraph(data["analysis_results"], body),
        Paragraph("2. Evidence Inventory, Metadata & Cryptographic Hashes", h2),
    ]

    ev_rows = [["Evidence ID", "Filename", "Category", "Integrity", "SHA-256 (prefix)", "MD5"]]
    for item in data["inventory"][:40]:
        ev_rows.append([
            item["evidence_uid"],
            item["filename"][:26],
            item["category"],
            item["integrity_status"],
            item["sha256"][:20] + "...",
            item["md5"],
        ])
    if len(ev_rows) == 1:
        ev_rows.append(["-", "No evidence ingested", "-", "-", "-", "-"])

    t = Table(ev_rows, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), midnight),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("GRID", (0, 0), (-1, -1), 0.4, ash),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
            ]
        )
    )
    story.append(t)

    story.append(Paragraph("3. Suspicious Activity Findings", h2))
    if data["suspicious_findings"]:
        for sf in data["suspicious_findings"][:25]:
            story.append(Paragraph(f"• <b>[{sf['evidence_uid']}] {sf['filename']}</b>: {sf['reason']}", body))
    else:
        story.append(Paragraph("No signature mismatches or timestamp anomalies detected in automated scan.", body))

    story.append(Paragraph("4. Timeline Reconstruction (MACB Events)", h2))
    tl_rows = [["Timestamp (UTC)", "MACB", "Filename", "Event Description"]]
    for ev in data["timeline"][:35]:
        tl_rows.append([
            ev.event_timestamp_utc.strftime("%Y-%m-%d %H:%M:%S"),
            ev.macb_flag,
            ev.source_filename[:22],
            ev.description[:52],
        ])
    if len(tl_rows) == 1:
        tl_rows.append(["-", "-", "-", "No timeline events recorded"])
    t_tl = Table(tl_rows, repeatRows=1)
    t_tl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ash),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("GRID", (0, 0), (-1, -1), 0.4, ash),
            ]
        )
    )
    story.append(t_tl)

    story.append(Paragraph("5. Chain of Custody Log", h2))
    coc_rows = [["UTC Timestamp", "Investigator", "Action", "Entry Hash (prefix)"]]
    for c in data["custody"][:30]:
        coc_rows.append([
            c.timestamp_utc.strftime("%Y-%m-%d %H:%M:%S"),
            c.investigator_name[:20],
            c.action[:30],
            c.entry_hash[:24] + "...",
        ])
    if len(coc_rows) == 1:
        coc_rows.append(["-", "-", "-", "No custody records"])
    t_coc = Table(coc_rows, repeatRows=1)
    t_coc.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), midnight),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("GRID", (0, 0), (-1, -1), 0.4, ash),
            ]
        )
    )
    story.append(t_coc)

    story.append(Paragraph("6. Conclusions & Cryptographic Attestation", h2))
    story.append(Paragraph(data["conclusions"], body))
    story.append(Spacer(1, 6))
    story.append(
        Paragraph(
            f"<b>Investigator Digital Signer:</b> {signer_name} &nbsp;|&nbsp; "
            "<b>Signing Mechanism:</b> Ed25519 + X.509 DFIR-NEXUS CA Certificate (signature verified via /reports/verify)",
            body,
        )
    )
    doc.build(story)


def _render_docx(data: Dict[str, Any], out_path: Path, report_uid: str, signer_name: str) -> None:
    d = DocxDocument()
    d.add_heading("DFIR-NEXUS Forensic Investigation Report", level=0)
    d.add_paragraph(
        f"Report ID: {report_uid}\nCase ID: {data['case_id']}\nCase Name: {data['case_name']}\n"
        f"Investigator: {data['investigator_name']}\nInvestigation Date: {data['investigation_date']}"
    )
    d.add_heading("Analysis Results", level=1)
    d.add_paragraph(data["analysis_results"])

    d.add_heading("Evidence Inventory & Hashes", level=1)
    table = d.add_table(rows=1, cols=6)
    hdr = table.rows[0].cells
    for idx, label in enumerate(["Evidence ID", "Filename", "Category", "Integrity", "SHA-256", "MD5"]):
        hdr[idx].text = label
    for item in data["inventory"]:
        row = table.add_row().cells
        row[0].text = item["evidence_uid"]
        row[1].text = item["filename"]
        row[2].text = item["category"]
        row[3].text = item["integrity_status"]
        row[4].text = item["sha256"]
        row[5].text = item["md5"]

    d.add_heading("File Metadata Summary", level=1)
    for item in data["inventory"]:
        d.add_paragraph(
            f"{item['evidence_uid']} ({item['filename']}): Author={item['author'] or 'N/A'}, "
            f"Device={item['camera'] or 'N/A'}, GPS={item['gps'] or 'N/A'}, Software={item['software'] or 'N/A'}, "
            f"Created={item['created_utc']}, Modified={item['modified_utc']}"
        )

    d.add_heading("Suspicious Activity Findings", level=1)
    if data["suspicious_findings"]:
        for sf in data["suspicious_findings"]:
            d.add_paragraph(f"[{sf['evidence_uid']}] {sf['filename']}: {sf['reason']}", style="List Bullet")
    else:
        d.add_paragraph("No suspicious findings flagged.")

    d.add_heading("Timeline Reconstruction (MACB)", level=1)
    for tl in data["timeline"][:100]:
        d.add_paragraph(f"{tl.event_timestamp_utc.isoformat()} [{tl.macb_flag}] {tl.source_filename} - {tl.description}")

    d.add_heading("Chain of Custody", level=1)
    for c in data["custody"][:100]:
        d.add_paragraph(f"{c.timestamp_utc.isoformat()} | {c.investigator_name} | {c.action} | Hash={c.entry_hash}")

    d.add_heading("Conclusions & Investigator Signature", level=1)
    d.add_paragraph(data["conclusions"])
    d.add_paragraph(f"Digitally Signed By: {signer_name} (Ed25519 + X.509 Certificate; verify via DFIR-NEXUS Registry)")
    d.save(str(out_path))


def _render_pptx(data: Dict[str, Any], out_path: Path, report_uid: str, signer_name: str) -> None:
    prs = Presentation()
    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    title_slide.shapes.title.text = f"DFIR-NEXUS Forensic Report: {data['case_id']}"
    title_slide.placeholders[1].text = (
        f"Case: {data['case_name']}\nReport ID: {report_uid}\n"
        f"Investigator: {data['investigator_name']}\nDate: {data['investigation_date']}"
    )

    # Summary & Findings slide
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "Executive Summary & Suspicious Findings"
    tf2 = s2.placeholders[1].text_frame
    tf2.text = data["analysis_results"]
    for sf in data["suspicious_findings"][:6]:
        p = tf2.add_paragraph()
        p.text = f"[{sf['evidence_uid']}] {sf['filename']}: {sf['reason']}"
        p.font.size = Pt(14)

    # Evidence Inventory slide
    s3 = prs.slides.add_slide(prs.slide_layouts[1])
    s3.shapes.title.text = "Evidence Inventory & Integrity Hashes"
    tf3 = s3.placeholders[1].text_frame
    tf3.text = f"Total Evidence Items: {len(data['inventory'])}"
    for item in data["inventory"][:8]:
        p = tf3.add_paragraph()
        p.text = f"{item['evidence_uid']} | {item['filename']} | {item['integrity_status']} | SHA256: {item['sha256'][:24]}..."
        p.font.size = Pt(12)

    # Timeline & Custody slide
    s4 = prs.slides.add_slide(prs.slide_layouts[1])
    s4.shapes.title.text = "Timeline Reconstruction & Chain of Custody"
    tf4 = s4.placeholders[1].text_frame
    tf4.text = f"MACB Timeline Events: {len(data['timeline'])} | Chain of Custody Records: {len(data['custody'])}"
    for tl in data["timeline"][:6]:
        p = tf4.add_paragraph()
        p.text = f"[{tl.macb_flag}] {tl.event_timestamp_utc.strftime('%Y-%m-%d %H:%M')} - {tl.source_filename}"
        p.font.size = Pt(12)

    # Conclusions & Signature slide
    s5 = prs.slides.add_slide(prs.slide_layouts[1])
    s5.shapes.title.text = "Conclusions & Cryptographic Signature"
    tf5 = s5.placeholders[1].text_frame
    tf5.text = data["conclusions"]
    p_sig = tf5.add_paragraph()
    p_sig.text = f"Digitally Signed By: {signer_name} (Ed25519 + X.509 Verification)"
    p_sig.font.size = Pt(14)

    prs.save(str(out_path))


def _render_xlsx(data: Dict[str, Any], out_path: Path, report_uid: str, signer_name: str) -> None:
    wb = Workbook()
    header_fill = PatternFill("solid", fgColor="09090B")
    header_font = Font(color="FFFFFF", bold=True)

    ws_sum = wb.active
    ws_sum.title = "Case Summary"
    rows = [
        ("Report ID", report_uid),
        ("Case ID", data["case_id"]),
        ("Case Name", data["case_name"]),
        ("Investigator", data["investigator_name"]),
        ("Investigation Date", data["investigation_date"]),
        ("Analysis Results", data["analysis_results"]),
        ("Conclusions", data["conclusions"]),
        ("Digital Signer", signer_name),
    ]
    for r in rows:
        ws_sum.append(list(r))

    ws_ev = wb.create_sheet("Evidence & Hashes")
    ev_headers = ["Evidence ID", "Filename", "Category", "MIME", "Size (Bytes)", "Integrity", "SHA-256", "MD5", "Author", "Device", "GPS", "Suspicious", "Reason"]
    ws_ev.append(ev_headers)
    for cell in ws_ev[1]:
        cell.fill = header_fill
        cell.font = header_font
    for item in data["inventory"]:
        ws_ev.append([
            item["evidence_uid"], item["filename"], item["category"], item["mime_type"],
            item["size_bytes"], item["integrity_status"], item["sha256"], item["md5"],
            item["author"] or "", item["camera"] or "", item["gps"] or "",
            str(item["suspicious_flag"]), item["suspicious_reason"],
        ])

    ws_tl = wb.create_sheet("Timeline (MACB)")
    ws_tl.append(["Timestamp (UTC)", "MACB Flag", "Event Type", "Filename", "Description", "Anomaly", "Reason"])
    for tl in data["timeline"]:
        ws_tl.append([
            tl.event_timestamp_utc.isoformat(), tl.macb_flag, tl.event_type,
            tl.source_filename, tl.description, str(tl.anomaly_flag), tl.anomaly_reason or "",
        ])

    ws_coc = wb.create_sheet("Chain of Custody")
    ws_coc.append(["Timestamp (UTC)", "Investigator", "Action", "Details", "File SHA-256", "Entry Hash"])
    for c in data["custody"]:
        ws_coc.append([
            c.timestamp_utc.isoformat(), c.investigator_name, c.action,
            c.details, c.file_hash_sha256 or "", c.entry_hash,
        ])

    wb.save(str(out_path))


def generate_case_report(db: Session, *, case: Case, generator: User, report_format: str) -> Report:
    fmt = report_format.lower().strip().lstrip(".")
    if fmt not in {"pdf", "docx", "pptx", "xlsx"}:
        raise ValueError("Unsupported report format. Choose from: pdf, docx, pptx, xlsx.")

    report_uid = f"RPT-{uuid.uuid4().hex[:12].upper()}"
    case_report_dir = ensure_within_directory(settings.cases_dir, settings.cases_dir / case.case_code / "reports")
    case_report_dir.mkdir(parents=True, exist_ok=True)
    out_path = ensure_within_directory(case_report_dir, case_report_dir / f"{report_uid}.{fmt}")

    investigator = db.query(User).filter(User.id == case.investigator_id).first() or generator
    data = _collect_case_report_data(db, case, investigator)

    if fmt == "pdf":
        _render_pdf(data, out_path, report_uid, generator.full_name)
    elif fmt == "docx":
        _render_docx(data, out_path, report_uid, generator.full_name)
    elif fmt == "pptx":
        _render_pptx(data, out_path, report_uid, generator.full_name)
    elif fmt == "xlsx":
        _render_xlsx(data, out_path, report_uid, generator.full_name)

    report_sha256 = compute_file_hashes(out_path)["sha256"]
    sig = sign_artifact_digest(
        db,
        signer=generator,
        target_type="report",
        target_uid=report_uid,
        target_sha256=report_sha256,
    )
    stored_path = store_local_file(out_path)

    rep = Report(
        report_uid=report_uid,
        case_id=case.id,
        generated_by_id=generator.id,
        report_format=fmt,
        file_path=stored_path,
        file_size_bytes=out_path.stat().st_size,
        report_sha256=report_sha256,
        signature_id=sig.id,
    )
    db.add(rep)
    db.flush()

    db.add(
        StorageRecord(
            case_id=case.id,
            record_type="report",
            file_path=stored_path,
            original_size_bytes=rep.file_size_bytes,
            stored_size_bytes=rep.file_size_bytes,
        )
    )
    append_chain_of_custody(
        db,
        case_id=case.id,
        investigator_id=generator.id,
        investigator_name=generator.full_name,
        action="REPORT_GENERATED_AND_SIGNED",
        details=f"Generated {fmt.upper()} report {report_uid} (SHA-256: {report_sha256}), signed with {sig.signature_uid}.",
        file_hash_sha256=report_sha256,
    )
    append_audit_log(
        db,
        user_id=generator.id,
        username=generator.username,
        action="REPORT_GENERATED",
        resource_type="report",
        resource_id=report_uid,
        details={"case_code": case.case_code, "format": fmt, "sha256": report_sha256},
    )
    db.flush()
    if stored_path != str(out_path):
        remove_local_file(out_path)
    return rep
