import io
import math
import struct
import wave
from pathlib import Path
from PIL import Image, ImageDraw
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.forensic_engine.hashing.hasher import compute_file_hashes
from app.models.learning import LearningModule, SampleEvidence


CASE_STUDIES_DATA = [
    {
        "slug": "corporate-ransomware-investigation",
        "title": "1. Corporate Ransomware Investigation",
        "category": "case_study",
        "difficulty": "Advanced",
        "summary": "Triage an enterprise ransomware outbreak from initial phishing payload through lateral movement and shadow copy deletion.",
        "reference_lab": "DFIR-NEXUS / Zplus Cyber Technology Reference Lab",
        "workflow_steps_json": [
            "Isolate affected endpoints without powering off volatile memory.",
            "Acquire RAM dump and triage Windows Event Logs (4624, 4688, 7045).",
            "Calculate SHA-256 hashes of ransom note and encrypted sample artifacts.",
            "Reconstruct MACB timeline to pinpoint initial execution vector.",
            "Generate executive report and signed Chain of Custody certificate.",
        ],
        "content_markdown": (
            "### Scenario Overview\n"
            "An accounting workstation triggered an EDR alert after executing a macro-enabled spreadsheet, "
            "followed by rapid SMB encryption across FileServer-02.\n\n"
            "### Key Forensic Objectives\n"
            "- Preserve original artifacts read-only before running string or entropy analysis.\n"
            "- Inspect Prefetch, ShimCache, and Amcache timestamps to detect timestomping.\n"
            "- Document every handoff in an append-only hash-chained Chain of Custody."
        ),
    },
    {
        "slug": "insider-data-theft",
        "title": "2. Insider Data Theft",
        "category": "case_study",
        "difficulty": "Intermediate",
        "summary": "Investigate suspected intellectual property exfiltration via removable USB media and cloud staging archives.",
        "reference_lab": "DFIR-NEXUS / Zplus Cyber Technology Reference Lab",
        "workflow_steps_json": [
            "Image workstation and inspect USBSTOR registry keys & SetupAPI logs.",
            "Analyze LNK files and Jump Lists for accessed confidential directories.",
            "Detect renamed ZIP/OOXML archives masquerading as media files.",
            "Correlate MACB access timestamps against badge-swipe records.",
        ],
        "content_markdown": (
            "### Scenario Overview\n"
            "Prior to resignation, a privileged engineer archived source repositories and renamed `.zip` containers to `.jpg`.\n\n"
            "### Forensic Technique\n"
            "Use DFIR-NEXUS magic-byte signature validation to flag extension mismatches and extract EXIF/archive metadata."
        ),
    },
    {
        "slug": "email-fraud-investigation",
        "title": "3. Email Fraud & BEC Investigation",
        "category": "case_study",
        "difficulty": "Intermediate",
        "summary": "Analyze spoofed Business Email Compromise headers, SPF/DKIM failures, and malicious PDF invoices.",
        "reference_lab": "DFIR-NEXUS / Zplus Cyber Technology Reference Lab",
        "workflow_steps_json": [
            "Acquire raw .eml source without altering MIME boundaries.",
            "Inspect Received hops, Return-Path, Reply-To, and Authentication-Results.",
            "Hash and inspect attached PDF/Excel payloads in isolated working copies.",
        ],
        "content_markdown": (
            "### Scenario Overview\n"
            "Finance received an urgent wire transfer request claiming to originate from the CFO.\n\n"
            "### Key Checks\n"
            "Verify originating SMTP IP hops, PDF Producer metadata, and document author anomalies."
        ),
    },
    {
        "slug": "social-media-cybercrime",
        "title": "4. Social Media Cybercrime",
        "category": "case_study",
        "difficulty": "Beginner",
        "summary": "Preserve volatile social media evidence, profile captures, EXIF image trails, and impersonation timelines.",
        "reference_lab": "DFIR-NEXUS / Zplus Cyber Technology Reference Lab",
        "workflow_steps_json": [
            "Capture full-page artifacts with UTC timestamp and URL provenance.",
            "Hash original downloaded media and inspect EXIF/GPS coordinates if preserved.",
            "Maintain victim-submitted evidence in immutable original folders.",
        ],
        "content_markdown": (
            "### Scenario Overview\n"
            "Investigating impersonation and harassment across social platforms requires rapid, verifiable preservation before takedown."
        ),
    },
    {
        "slug": "mobile-device-forensics",
        "title": "5. Mobile Device Forensics",
        "category": "case_study",
        "difficulty": "Advanced",
        "summary": "Examine logical mobile backups, SQLite messaging stores, and camera EXIF geolocation metadata.",
        "reference_lab": "DFIR-NEXUS / Zplus Cyber Technology Reference Lab",
        "workflow_steps_json": [
            "Place device in RF isolation (Faraday / Airplane mode) per SOP.",
            "Perform logical/physical extraction via verified hardware write-blocking.",
            "Extract camera EXIF GPS coordinates and correlate with call/message timeline.",
        ],
        "content_markdown": (
            "### Scenario Overview\n"
            "Mobile artifacts combine SQLite communication logs with rich JPEG EXIF GPS tags and audio voicemails."
        ),
    },
    {
        "slug": "digital-evidence-acquisition",
        "title": "6. Digital Evidence Acquisition SOP",
        "category": "lab_procedure",
        "difficulty": "Beginner",
        "summary": "Standard Operating Procedure for hardware write-blocking, bit-stream imaging, and dual SHA-256/MD5 sealing.",
        "reference_lab": "Zplus Cyber Technology Forensic Lab Practice Reference",
        "workflow_steps_json": [
            "Verify hardware write-blocker state before connecting suspect media.",
            "Document serial numbers, capacity, and physical condition.",
            "Acquire bit-stream image and immediately compute SHA-256 & MD5.",
            "Seal original media and perform all analysis exclusively on verified working copies.",
        ],
        "content_markdown": (
            "### Laboratory Acquisition Standards\n"
            "Inspired by professional forensic laboratory practices including **Zplus Cyber Technology**, every acquisition "
            "must strictly separate original sealed media from working analysis copies."
        ),
    },
    {
        "slug": "cybercrime-police-reporting-workflow",
        "title": "7. Cybercrime Police Reporting Workflow",
        "category": "victim_guide",
        "difficulty": "Beginner",
        "summary": "Victim-to-Investigator guide covering immediate containment, evidence preservation, and law-enforcement filing.",
        "reference_lab": "DFIR-NEXUS / Zplus Cyber Technology Reference Lab",
        "workflow_steps_json": [
            "Immediate Incident Response: Disconnect compromised network interface; do NOT wipe or factory-reset.",
            "Preserve Digital Evidence: Save emails (.eml), screenshots, transaction receipts, and log files untouched.",
            "Reporting Cybercrime: File official FIR / Cybercrime Portal complaint with hash manifest.",
            "Evidence Acquisition: Hand over media to certified forensic examiner under Chain of Custody.",
            "Secure Storage & Hash Verification: Verify SHA-256 digests match intake receipt.",
            "Investigation Documentation & Final Report Generation: Export signed forensic report for legal counsel.",
        ],
        "content_markdown": (
            "### Victim-to-Investigator End-to-End Playbook\n"
            "1. **Immediate Response**: Avoid rebooting live systems where volatile evidence resides.\n"
            "2. **Preservation**: Never open suspicious attachments directly on production hosts.\n"
            "3. **Reporting**: Include timestamps in UTC, financial transaction IDs, and SHA-256 hashes.\n"
            "4. **Laboratory Intake**: Formalize Chain of Custody before forensic examination."
        ),
    },
    {
        "slug": "laboratory-investigation-procedures",
        "title": "8. Laboratory Investigation Procedures (Zplus Cyber Technology Reference)",
        "category": "lab_procedure",
        "difficulty": "Intermediate",
        "summary": "Structured laboratory triage, AES-256 encrypted vaulting, peer review, and verification certificate issuance.",
        "reference_lab": "Zplus Cyber Technology Forensic Lab Practice Reference",
        "workflow_steps_json": [
            "Intake & Case Registration with isolated 500 MB+ storage quota.",
            "Automated File Categorization & Magic-Byte Signature Validation.",
            "Read-Only EXIF/Metadata Extraction & MACB Timeline Reconstruction.",
            "AES-256-GCM Encrypted Evidence Vaulting with Argon2id key derivation.",
            "Multi-format Report Signing (Ed25519 + X.509) & Verification Certificate Issuance.",
        ],
        "content_markdown": (
            "### Zplus Cyber Technology Inspired Lab Workflow\n"
            "Professional cyber forensic laboratories enforce repeatable, auditable steps: intake logging, "
            "write-protected acquisition, dual hashing (SHA-256 primary, MD5 legacy), metadata preservation, "
            "chronological timeline correlation, and peer-signed final reporting."
        ),
    },
]


def _ensure_sample_files(sample_dir: Path) -> list[dict]:
    sample_dir.mkdir(parents=True, exist_ok=True)
    specs = []

    # 1. Sample Image (PNG with simulated EXIF-like text metadata)
    img_path = sample_dir / "sample_evidence_photo.png"
    if not img_path.exists():
        img = Image.new("RGB", (640, 360), color=(9, 9, 11))
        draw = ImageDraw.Draw(img)
        draw.rectangle([20, 20, 620, 340], outline=(220, 20, 60), width=4)
        draw.text((48, 150), "DFIR-NEXUS PRACTICE SAMPLE IMAGE (SANDBOX)", fill=(255, 255, 255))
        img.save(img_path, format="PNG")
    specs.append({
        "title": "Sample PNG Evidence Photo",
        "filename": img_path.name,
        "category": "Images",
        "description": "Clean synthetic PNG image for practicing SHA-256 hashing, PNG metadata extraction, and categorization.",
        "is_corrupted_sample": False,
        "path": img_path,
    })

    # 2. Sample PDF
    pdf_path = sample_dir / "sample_incident_memo.pdf"
    if not pdf_path.exists():
        c = canvas.Canvas(str(pdf_path))
        c.setTitle("DFIR-NEXUS Practice Incident Memo")
        c.setAuthor("DFIR-NEXUS Sandbox Lab")
        c.drawString(72, 720, "DFIR-NEXUS Practice Sandbox Document")
        c.drawString(72, 695, "Classification: Simulated Training Artifact Only")
        c.save()
    specs.append({
        "title": "Sample PDF Incident Memo",
        "filename": pdf_path.name,
        "category": "PDF",
        "description": "Synthetic PDF document containing Author and Title metadata for PDF triage practice.",
        "is_corrupted_sample": False,
        "path": pdf_path,
    })

    # 3. Sample Text / Log
    log_path = sample_dir / "sample_auth_security.log"
    if not log_path.exists():
        log_path.write_text(
            "2026-11-30T08:12:11Z INFO sshd Failed password for admin from 203.0.113.45 port 52411\n"
            "2026-11-30T08:12:19Z WARN sshd Accepted publickey for svc_backup from 198.51.100.12\n"
            "2026-11-30T08:14:02Z ALERT auditd Archive created: /tmp/exfil_staging.zip\n",
            encoding="utf-8",
        )
    specs.append({
        "title": "Sample Security Auth Log",
        "filename": log_path.name,
        "category": "Text",
        "description": "Simulated SSH/auditd security log for timeline & text categorization practice.",
        "is_corrupted_sample": False,
        "path": log_path,
    })

    # 4. Sample Document (CSV spreadsheet)
    csv_path = sample_dir / "sample_access_ledger.csv"
    if not csv_path.exists():
        csv_path.write_text(
            "timestamp_utc,username,source_ip,action,status\n"
            "2026-11-30T09:00:00Z,jdoe,10.10.4.22,VPN_LOGIN,SUCCESS\n"
            "2026-11-30T09:15:30Z,jdoe,10.10.4.22,EXPORT_FINANCE_DB,FLAGGED\n",
            encoding="utf-8",
        )
    specs.append({
        "title": "Sample Access Ledger CSV",
        "filename": csv_path.name,
        "category": "Excel",
        "description": "Simulated CSV access ledger categorized under Excel/Spreadsheets.",
        "is_corrupted_sample": False,
        "path": csv_path,
    })

    # 5. Sample Audio (WAV)
    wav_path = sample_dir / "sample_voicemail.wav"
    if not wav_path.exists():
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(8000)
            frames = bytearray()
            for i in range(4000):
                val = int(12000 * math.sin(2 * math.pi * 440 * i / 8000))
                frames.extend(struct.pack("<h", val))
            wf.writeframes(bytes(frames))
        wav_path.write_bytes(buf.getvalue())
    specs.append({
        "title": "Sample WAV Audio Voicemail",
        "filename": wav_path.name,
        "category": "Voice / Audio",
        "description": "Synthesized 0.5s RIFF/WAVE audio file for audio metadata and codec practice.",
        "is_corrupted_sample": False,
        "path": wav_path,
    })

    # 6. Sample Video (valid MP4 ftyp header + minimal moov atom)
    mp4_path = sample_dir / "sample_cctv_clip.mp4"
    if not mp4_path.exists():
        ftyp = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41"
        free = b"\x00\x00\x00\x10freeDFIRNEXUS"
        mp4_path.write_bytes(ftyp + free)
    specs.append({
        "title": "Sample MP4 Video Container",
        "filename": mp4_path.name,
        "category": "Video",
        "description": "Minimal ISO Base Media MP4 sample for signature detection practice.",
        "is_corrupted_sample": False,
        "path": mp4_path,
    })

    # 7. Intentionally Corrupted / Masqueraded Sample
    corrupt_path = sample_dir / "corrupted_masquerade.pdf"
    if not corrupt_path.exists():
        corrupt_path.write_bytes(b"MZ\x90\x00CORRUPTED_SIMULATED_PE_HEADER_IN_PDF_EXTENSION_DFIR_TRAINING")
    specs.append({
        "title": "Intentionally Corrupted & Masqueraded Sample",
        "filename": corrupt_path.name,
        "category": "Other / Unknown",
        "description": "Intentionally malformed MZ binary bearing a .pdf extension to practice anomaly & extension-mismatch detection.",
        "is_corrupted_sample": True,
        "path": corrupt_path,
    })

    return specs


def seed_learning_and_samples(db: Session) -> None:
    """Idempotently seed learning modules and practice sandbox files."""
    first_module_id = None
    for idx, mod in enumerate(CASE_STUDIES_DATA):
        existing = db.query(LearningModule).filter(LearningModule.slug == mod["slug"]).first()
        if not existing:
            obj = LearningModule(
                slug=mod["slug"],
                title=mod["title"],
                category=mod["category"],
                difficulty=mod["difficulty"],
                summary=mod["summary"],
                content_markdown=mod["content_markdown"],
                workflow_steps_json=mod["workflow_steps_json"],
                reference_lab=mod["reference_lab"],
                order_index=idx + 1,
            )
            db.add(obj)
            db.flush()
            if first_module_id is None:
                first_module_id = obj.id
        elif first_module_id is None:
            first_module_id = existing.id

    sample_dir = settings.storage_root_path / "sample_evidence"
    specs = _ensure_sample_files(sample_dir)
    for spec in specs:
        existing_s = db.query(SampleEvidence).filter(SampleEvidence.filename == spec["filename"]).first()
        if not existing_s:
            p: Path = spec["path"]
            hashes = compute_file_hashes(p)
            db.add(
                SampleEvidence(
                    module_id=first_module_id,
                    title=spec["title"],
                    filename=spec["filename"],
                    category=spec["category"],
                    description=spec["description"],
                    is_corrupted_sample=spec["is_corrupted_sample"],
                    expected_sha256=hashes["sha256"],
                    expected_md5=hashes["md5"],
                    file_path=str(p),
                    file_size_bytes=p.stat().st_size,
                )
            )
    db.flush()
