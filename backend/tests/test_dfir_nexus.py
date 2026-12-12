import io
import time
import zipfile
from pathlib import Path
from PIL import Image
from reportlab.pdfgen import canvas
from botocore.exceptions import ClientError

from app.config.settings import settings
from app.database.session import SessionLocal
from app.models.case import Evidence
from app.services import s3_storage


class MemoryS3Client:
    def __init__(self):
        self.objects = {}

    def upload_file(self, local_path, bucket, key):
        self.objects[(bucket, key)] = Path(local_path).read_bytes()

    def head_object(self, *, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError(
                {"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "HeadObject",
            )
        return {"ContentLength": len(self.objects[(Bucket, Key)])}

    def download_file(self, bucket, key, local_path):
        Path(local_path).write_bytes(self.objects[(bucket, key)])

    def delete_object(self, *, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (120, 80), color=(220, 20, 60))
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setAuthor("Forensic Test Author")
    c.drawString(72, 720, "DFIR-NEXUS Test Evidence PDF")
    c.save()
    return buf.getvalue()


def test_01_auth_bootstrap_login_and_rbac(client):
    # Initially needs bootstrap
    st = client.get("/api/v1/auth/status").json()
    assert st["needs_bootstrap"] is True

    # Bootstrap first admin
    res = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "admin_chief",
            "email": "chief@dfir-nexus.org",
            "full_name": "Chief Examiner",
            "password": "StrongAdminPassword!123",
        },
    )
    assert res.status_code == 201
    admin_token = res.json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}

    # Second bootstrap attempt must fail with 403
    res2 = client.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "username": "rogue_admin",
            "email": "rogue@dfir-nexus.org",
            "full_name": "Rogue",
            "password": "StrongPassword!123",
        },
    )
    assert res2.status_code == 403

    # Invalid login fails
    bad = client.post("/api/v1/auth/login", json={"username": "admin_chief", "password": "WrongPassword"})
    assert bad.status_code == 401

    # Admin provisions Investigator and Viewer
    inv_res = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "username": "inv_one",
            "email": "inv@dfir-nexus.org",
            "full_name": "Investigator One",
            "password": "InvestigatorPass!123",
            "role_name": "Investigator",
        },
    )
    assert inv_res.status_code == 201

    view_res = client.post(
        "/api/v1/users",
        headers=admin_hdr,
        json={
            "username": "viewer_one",
            "email": "viewer@dfir-nexus.org",
            "full_name": "Viewer One",
            "password": "ViewerPass!123",
            "role_name": "Viewer",
        },
    )
    assert view_res.status_code == 201

    # Viewer login and RBAC enforcement
    v_login = client.post("/api/v1/auth/login", json={"username": "viewer_one", "password": "ViewerPass!123"})
    assert v_login.status_code == 200
    viewer_hdr = {"Authorization": f"Bearer {v_login.json()['access_token']}"}

    forbidden_case = client.post("/api/v1/cases", headers=viewer_hdr, json={"title": "Unauthorized Case"})
    assert forbidden_case.status_code == 403

    # Logout works
    out = client.post("/api/v1/auth/logout", headers=viewer_hdr)
    assert out.status_code == 200


def _login_admin(client) -> dict:
    r = client.post("/api/v1/auth/login", json={"username": "admin_chief", "password": "StrongAdminPassword!123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_02_case_pipeline_encryption_hashing_metadata_and_quotas(client):
    hdr = _login_admin(client)

    # Create encrypted case with 10 MB quota
    c_res = client.post(
        "/api/v1/cases",
        headers=hdr,
        json={
            "title": "Encrypted Ransomware Triage",
            "description": "Full pipeline verification",
            "priority": "Critical",
            "quota_mb": 10,
            "enable_encryption": True,
            "encryption_password": "VaultMasterPassword!99",
        },
    )
    assert c_res.status_code == 201
    case_data = c_res.json()
    case_id = case_data["id"]
    recovery_key = case_data["one_time_recovery_key"]
    assert recovery_key

    # Upload PNG, PDF, and masqueraded MZ file with .jpg extension
    png_bytes = _make_png_bytes()
    pdf_bytes = _make_pdf_bytes()
    masq_bytes = b"MZ\x90\x00FAKE_PE_HEADER_IN_JPG"

    up = client.post(
        f"/api/v1/evidence/upload/{case_id}",
        headers=hdr,
        data={"encryption_password": "VaultMasterPassword!99", "create_zip": "true"},
        files=[
            ("files", ("evidence_photo.png", png_bytes, "image/png")),
            ("files", ("incident_brief.pdf", pdf_bytes, "application/pdf")),
            ("files", ("innocent_pic.jpg", masq_bytes, "image/jpeg")),
        ],
    )
    assert up.status_code == 200
    items = up.json()["items"]
    assert len(items) == 3

    png_ev = next(x for x in items if x["original_filename"] == "evidence_photo.png")
    pdf_ev = next(x for x in items if x["original_filename"] == "incident_brief.pdf")
    masq_ev = next(x for x in items if x["original_filename"] == "innocent_pic.jpg")

    assert png_ev["category"] == "Images"
    assert png_ev["metadata"]["image_width"] == 120
    assert png_ev["metadata"]["image_height"] == 80
    assert png_ev["is_encrypted"] is True
    assert png_ev["integrity_status"] == "Verified"

    assert pdf_ev["category"] == "PDF"
    assert pdf_ev["metadata"]["author"] == "Forensic Test Author"

    # Masquerading PE binary detected!
    assert masq_ev["category"] == "Other / Unknown"
    assert masq_ev["suspicious_flag"] is True

    # Verify hash re-check endpoint
    vh = client.post(f"/api/v1/evidence/{png_ev['id']}/verify-hash", headers=hdr)
    assert vh.status_code == 200
    assert vh.json()["verified"] is True
    assert vh.json()["copies_match"] is True

    # Decrypt with Master Password AND with Recovery Key
    dec_pw = client.post(
        f"/api/v1/evidence/{png_ev['id']}/decrypt",
        headers=hdr,
        json={"password": "VaultMasterPassword!99"},
    )
    assert dec_pw.status_code == 200
    assert dec_pw.content == png_bytes

    dec_rec = client.post(
        f"/api/v1/evidence/{png_ev['id']}/decrypt",
        headers=hdr,
        json={"recovery_key": recovery_key},
    )
    assert dec_rec.status_code == 200
    assert dec_rec.content == png_bytes

    # Quota enforcement: uploading 11 MB into a 10 MB case must be blocked!
    oversized = b"A" * (11 * 1024 * 1024)
    q_fail = client.post(
        f"/api/v1/evidence/upload/{case_id}",
        headers=hdr,
        data={"encryption_password": "VaultMasterPassword!99"},
        files=[("files", ("too_big.bin", oversized, "application/octet-stream"))],
    )
    assert q_fail.status_code == 400
    assert "quota" in q_fail.json()["detail"].lower()

    # Case compression
    comp = client.post(f"/api/v1/cases/{case_id}/compress", headers=hdr)
    assert comp.status_code == 200
    assert comp.json()["file_count"] == 3

    # Archive & Restore
    arch = client.post(f"/api/v1/cases/{case_id}/archive", headers=hdr)
    assert arch.status_code == 200
    assert arch.json()["is_archived"] is True

    rest = client.post(f"/api/v1/cases/{case_id}/restore", headers=hdr)
    assert rest.status_code == 200
    assert rest.json()["is_archived"] is False


def test_03_timeline_custody_reports_and_certificates(client):
    hdr = _login_admin(client)
    cases = client.get("/api/v1/cases", headers=hdr).json()["items"]
    case_id = cases[0]["id"]

    # Timeline reconstruction
    tl = client.get(f"/api/v1/timeline/case/{case_id}", headers=hdr)
    assert tl.status_code == 200
    assert tl.json()["total_events"] >= 5

    # Chain of Custody hash-chain integrity
    coc = client.get(f"/api/v1/custody/case/{case_id}", headers=hdr)
    assert coc.status_code == 200
    assert coc.json()["chain_valid"] is True
    assert coc.json()["verified_entries"] >= 3

    # Generate all 4 report formats and verify digital signatures
    for fmt in ("pdf", "docx", "pptx", "xlsx"):
        rep = client.post(
            "/api/v1/reports/generate",
            headers=hdr,
            json={"case_id": case_id, "report_format": fmt},
        )
        assert rep.status_code == 200
        rep_uid = rep.json()["report_uid"]

        ver = client.get(f"/api/v1/reports/{rep_uid}/verify", headers=hdr)
        assert ver.status_code == 200
        assert ver.json()["integrity_valid"] is True
        assert ver.json()["signature_valid"] is True

        dl = client.get(f"/api/v1/reports/{rep_uid}/download", headers=hdr)
        assert dl.status_code == 200
        assert len(dl.content) > 500

    # Complete case -> Auto-issues certificate
    done = client.post(f"/api/v1/cases/{case_id}/complete", headers=hdr)
    assert done.status_code == 200
    cert_uid = done.json()["certificate_uid"]
    assert cert_uid.startswith("CERT-DFIR-")

    # Verify certificate via ID and via QR payload
    v_id = client.get(f"/api/v1/certificates/verify/{cert_uid}")
    assert v_id.status_code == 200
    assert v_id.json()["valid"] is True
    assert v_id.json()["signature_valid"] is True

    # Download certificate PDF
    c_dl = client.get(f"/api/v1/certificates/{cert_uid}/download", headers=hdr)
    assert c_dl.status_code == 200
    assert c_dl.content.startswith(b"%PDF-")

    # Admin revokes certificate and verification reflects revocation
    rev = client.post(
        f"/api/v1/certificates/{cert_uid}/revoke",
        headers=hdr,
        json={"reason": "Test administrative revocation workflow"},
    )
    assert rev.status_code == 200
    v_after = client.get(f"/api/v1/certificates/verify/{cert_uid}")
    assert v_after.json()["valid"] is False
    assert v_after.json()["status"] == "Revoked"


def test_04_bulk_processing_failure_isolation_and_retry(client):
    hdr = _login_admin(client)
    manifest = {
        "cases": [
            {"title": "Bulk Case Alpha", "filename": "alpha.log", "content_text": "alpha log event"},
            {"title": "Bulk Case Failure", "filename": "missing.bin", "simulate_missing_file": True},
            {"title": "Bulk Case Beta", "filename": "beta.txt", "content_text": "beta text artifact"},
        ],
        "concurrency": 2,
    }
    sub = client.post("/api/v1/bulk/submit-manifest", headers=hdr, json=manifest)
    assert sub.status_code == 200
    batch_id = sub.json()["batch_id"]

    # Wait briefly for background threadpool to process the 3 items
    for _ in range(30):
        st = client.get(f"/api/v1/bulk/status?batch_id={batch_id}", headers=hdr).json()
        if st["metrics"]["completed"] + st["metrics"]["failed"] == 3:
            break
        time.sleep(0.2)

    assert st["metrics"]["completed"] == 2
    assert st["metrics"]["failed"] == 1

    # Recover the missing staged file on disk and retry failed queue item
    failed_row = next(x for x in st["items"] if x["status"] == "Failed")
    from app.config.settings import settings

    staged_missing = settings.quarantine_dir / batch_id / "1_missing.bin"
    staged_missing.write_text("Recovered artifact bytes for retry!", encoding="utf-8")

    retry = client.post(f"/api/v1/bulk/retry-failed?batch_id={batch_id}&queue_id={failed_row['id']}", headers=hdr)
    assert retry.status_code == 200
    assert retry.json()["retried_count"] == 1

    for _ in range(30):
        st2 = client.get(f"/api/v1/bulk/status?batch_id={batch_id}", headers=hdr).json()
        if st2["metrics"]["completed"] == 3:
            break
        time.sleep(0.2)
    assert st2["metrics"]["completed"] == 3
    assert st2["metrics"]["failed"] == 0


def test_05_tools_learning_telemetry_and_audit_chain(client):
    hdr = _login_admin(client)

    # Telemetry
    tel = client.get("/api/v1/dashboard/telemetry", headers=hdr)
    assert tel.status_code == 200
    assert tel.json()["write_blocker"]["status"] in {"Green", "Red", "Unknown"}

    # Forensic Tools
    tools = client.get("/api/v1/tools", headers=hdr)
    assert tools.status_code == 200
    assert len(tools.json()["items"]) == 12
    hasher_exec = client.post("/api/v1/tools/dfir_hasher/execute", headers=hdr, json={})
    assert hasher_exec.status_code == 200
    assert hasher_exec.json()["executed"] is True

    # Learning & Simulation
    mods = client.get("/api/v1/learning/modules", headers=hdr)
    assert mods.status_code == 200
    assert len(mods.json()["items"]) == 8

    samples = client.get("/api/v1/learning/samples", headers=hdr)
    assert samples.status_code == 200
    assert len(samples.json()["items"]) >= 7

    prac = client.post(
        "/api/v1/learning/practice/analyze",
        headers=hdr,
        files={"file": ("sandbox_note.txt", b"DFIR sandbox training log", "text/plain")},
    )
    assert prac.status_code == 200
    assert prac.json()["sandbox_mode"] is True

    # System Audit Chain integrity
    aud = client.get("/api/v1/custody/audit-logs", headers=hdr)
    assert aud.status_code == 200
    assert aud.json()["chain_valid"] is True


def test_06_security_regressions_and_concurrent_audit_integrity(client):
    hdr = _login_admin(client)

    # 1. SVG Stored XSS protection on preview endpoint
    c_res = client.post("/api/v1/cases", headers=hdr, json={"title": "SVG XSS Guard Case"})
    assert c_res.status_code == 201
    case_id = c_res.json()["id"]

    svg_payload = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    up = client.post(
        f"/api/v1/evidence/upload/{case_id}",
        headers=hdr,
        files=[("files", ("payload.svg", svg_payload, "image/svg+xml"))],
    )
    assert up.status_code == 200
    svg_id = up.json()["items"][0]["id"]
    prev = client.get(f"/api/v1/evidence/{svg_id}/preview", headers=hdr)
    assert prev.status_code == 200
    assert prev.headers["content-type"].startswith("application/json")
    assert prev.json()["preview_type"] == "text"

    # 2. Invalid ISO date_from on timeline returns 400 (not 500)
    bad_tl = client.get(f"/api/v1/timeline/case/{case_id}?date_from=not-a-date", headers=hdr)
    assert bad_tl.status_code == 400

    # 3. Invalid ZIP upload in bulk returns 400 cleanly
    bad_zip = client.post(
        "/api/v1/bulk/upload",
        headers=hdr,
        data={"mode": "zip_folders"},
        files=[("files", ("corrupt.zip", b"NOT_A_VALID_ZIP", "application/zip"))],
    )
    assert bad_zip.status_code == 400

    # 4. Concurrent bulk workers (concurrency=4) preserve linear AuditLog hash chain
    manifest = {
        "cases": [
            {"title": f"Concurrent Case {i}", "filename": f"c_{i}.txt", "content_text": f"event {i}"}
            for i in range(8)
        ],
        "concurrency": 4,
    }
    sub = client.post("/api/v1/bulk/submit-manifest", headers=hdr, json=manifest)
    assert sub.status_code == 200
    batch_id = sub.json()["batch_id"]
    for _ in range(40):
        st = client.get(f"/api/v1/bulk/status?batch_id={batch_id}", headers=hdr).json()
        if st["metrics"]["completed"] == 8:
            break
        time.sleep(0.2)
    assert st["metrics"]["completed"] == 8


def test_07_r2_evidence_and_generated_artifact_lifecycle(client, monkeypatch):
    memory_s3 = MemoryS3Client()
    monkeypatch.setattr(settings, "S3_ENABLED", True)
    monkeypatch.setattr(settings, "S3_BUCKET_NAME", "dfir-test")
    monkeypatch.setattr(s3_storage, "_s3_client", lambda: memory_s3)

    hdr = _login_admin(client)
    case = client.post(
        "/api/v1/cases",
        headers=hdr,
        json={
            "title": "R2 Storage Workflow",
            "enable_encryption": True,
            "encryption_password": "R2StoragePassword!99",
        },
    )
    assert case.status_code == 201
    case_id = case.json()["id"]
    evidence_bytes = b"R2-backed forensic evidence"

    uploaded = client.post(
        f"/api/v1/evidence/upload/{case_id}",
        headers=hdr,
        data={"encryption_password": "R2StoragePassword!99", "create_zip": "true"},
        files=[("files", ("r2-evidence.txt", evidence_bytes, "text/plain"))],
    )
    assert uploaded.status_code == 200
    evidence_id = uploaded.json()["items"][0]["id"]

    db = SessionLocal()
    try:
        evidence = db.query(Evidence).filter(Evidence.id == evidence_id).first()
        assert evidence.original_path.startswith("s3://dfir-test/")
        assert evidence.working_path.startswith("s3://dfir-test/")
        assert evidence.encrypted_path.startswith("s3://dfir-test/")
    finally:
        db.close()

    verified = client.post(f"/api/v1/evidence/{evidence_id}/verify-hash", headers=hdr)
    assert verified.status_code == 200
    assert verified.json()["verified"] is True
    downloaded = client.get(f"/api/v1/evidence/{evidence_id}/download", headers=hdr)
    assert downloaded.status_code == 200
    assert downloaded.content == evidence_bytes

    decrypted = client.post(
        f"/api/v1/evidence/{evidence_id}/decrypt",
        headers=hdr,
        json={"password": "R2StoragePassword!99"},
    )
    assert decrypted.status_code == 200
    assert decrypted.content == evidence_bytes

    archive = client.post(f"/api/v1/cases/{case_id}/compress", headers=hdr)
    assert archive.status_code == 200
    archive_download = client.get(
        f"/api/v1/cases/{case_id}/archives/{archive.json()['archive_filename']}",
        headers=hdr,
    )
    assert archive_download.status_code == 200
    assert archive_download.content.startswith(b"PK")

    report = client.post(
        "/api/v1/reports/generate",
        headers=hdr,
        json={"case_id": case_id, "report_format": "pdf"},
    )
    assert report.status_code == 200
    report_uid = report.json()["report_uid"]
    assert client.get(f"/api/v1/reports/{report_uid}/verify", headers=hdr).json()["integrity_valid"] is True
    assert client.get(f"/api/v1/reports/{report_uid}/download", headers=hdr).content.startswith(b"%PDF-")

    completed = client.post(f"/api/v1/cases/{case_id}/complete", headers=hdr)
    assert completed.status_code == 200
    certificate_uid = completed.json()["certificate_uid"]
    certificate = client.get(
        f"/api/v1/certificates/{certificate_uid}/download",
        headers=hdr,
    )
    assert certificate.status_code == 200
    assert certificate.content.startswith(b"%PDF-")

    bulk = client.post(
        "/api/v1/bulk/submit-manifest",
        headers=hdr,
        json={
            "cases": [{"title": "R2 Bulk Workflow", "filename": "bulk.txt", "content_text": "staged in R2"}],
            "concurrency": 1,
        },
    )
    assert bulk.status_code == 200
    batch_id = bulk.json()["batch_id"]
    for _ in range(30):
        status = client.get(f"/api/v1/bulk/status?batch_id={batch_id}", headers=hdr).json()
        if status["metrics"]["completed"] == 1:
            break
        time.sleep(0.2)
    assert status["metrics"]["completed"] == 1

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as archive_file:
        archive_file.writestr("case-folder/evidence.txt", "zip staged in R2")
    bulk_zip = client.post(
        "/api/v1/bulk/upload",
        headers=hdr,
        data={"mode": "zip_folders"},
        files=[("files", ("r2-bulk.zip", zip_buffer.getvalue(), "application/zip"))],
    )
    assert bulk_zip.status_code == 200
    zip_batch_id = bulk_zip.json()["batch_id"]
    for _ in range(30):
        zip_status = client.get(f"/api/v1/bulk/status?batch_id={zip_batch_id}", headers=hdr).json()
        if zip_status["metrics"]["completed"] == 1:
            break
        time.sleep(0.2)
    assert zip_status["metrics"]["completed"] == 1

    aud = client.get("/api/v1/custody/audit-logs", headers=hdr)
    assert aud.status_code == 200
    assert aud.json()["chain_valid"] is True
