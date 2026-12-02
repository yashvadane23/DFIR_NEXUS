# DFIR-NEXUS — Digital Forensics & Incident Response Platform

**DFIR-NEXUS** is a full-stack Digital Forensics and Incident Response (DFIR) platform engineered for scalable evidence intake, immutable original preservation, dual cryptographic hashing, read-only metadata/EXIF extraction, MACB timeline reconstruction, append-only hash-chained Chain of Custody, multi-format cryptographically signed reports, automated case verification certificates, and bulk case automation (1,000+ cases).

---

## Architecture & Tech Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Framer Motion, Lucide Icons, Recharts, Canvas Particle Engine (`#DC143C` Crimson Red, `#09090B` Midnight Black, `#59434D` Wine Ash; Montserrat + Open Sans).
- **Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic migrations, Celery + Redis background workers, SlowAPI rate limiting.
- **Database & Storage:** PostgreSQL (with SQLite support for local dev/testing), segregated `original/`, `working/`, `encrypted/`, `archives/`, `reports/`, `certificates/`, and `quarantine/` directories, plus optional S3-compatible object storage.
- **Cryptography & Security:**
  - **Password Hashing & Key Derivation:** Argon2id (`argon2-cffi`)
  - **Evidence Vault Encryption:** AES-256-GCM with Master Password + One-Time Recovery Key wrapping
  - **Integrity Hashing:** Streaming SHA-256 (primary) + MD5 (legacy compatibility)
  - **Digital Signatures:** Ed25519 signatures backed by an internal DFIR-NEXUS X.509 CA certificate
  - **Tamper-Evident Logs:** Append-only SHA-256 hash-chained `chain_of_custody` and `audit_logs`
  - **Write-Blocker Telemetry:** Real OS/device inspection (`Green` / `Red` / `Unknown`) without false positives

---

## Quick Start with Docker Compose

```bash
cp .env.example .env
# Edit .env and set a strong JWT_SECRET_KEY (e.g. openssl rand -hex 32)
docker compose up --build -d
```

- Frontend UI: `http://localhost:5173`
- Backend API Docs (Swagger): `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`

---

## Platform Setup Guides

- [Windows Setup Instructions](docs/WINDOWS_SETUP.md)
- [Kali Linux Setup Instructions](docs/KALI_LINUX_SETUP.md)

---

## Example Login & End-to-End Verification Workflow

1. **Initial Admin Bootstrap (No Hardcoded Credentials):**
   - Start backend and frontend, then open `http://localhost:5173`.
   - On first launch, DFIR-NEXUS detects zero users and shows **Initialize Platform Administrator** (or run `python scripts/create_admin.py --username admin --email admin@dfir.local --full-name "Chief Examiner"`).
2. **Provision Team Roles:**
   - Navigate to **User Management** to create `Investigator`, `Analyst`, and `Viewer` accounts.
3. **Create a Case & Ingest Evidence:**
   - Open **Case Management** -> **New Investigation Case** (optionally enable AES-256-GCM vaulting and save the one-time Recovery Key).
   - Upload evidence files to trigger the 10-step pipeline (magic-byte classification, immutable original preservation, SHA-256/MD5 hashing, metadata/EXIF extraction, MACB timeline generation, encryption, and Chain of Custody logging).
4. **Bulk Automation (1,000+ Cases):**
   - Open **Bulk Case Processing** to upload multi-file batches, folder-structured ZIPs, or high-volume manifests with Pause, Resume, and Retry Failed recovery.
5. **Reconstruct Timeline & Generate Signed Reports / Certificates:**
   - Inspect **Timeline Reconstruction** (MACB + timestomping anomalies) and **Chain of Custody** (live hash-chain verification).
   - Export **PDF / DOCX / PPTX / XLSX** reports in **Reports** and verify their Ed25519 signatures.
   - Click **Complete Case** to automatically issue a QR-verified **Case Certificate** in PDF format.
6. **Learning & Simulation Sandbox:**
   - Open **Learn & Simulation** to explore 8 case studies (including Zplus Cyber Technology lab procedures), download synthetic & intentionally corrupted sample files, and run isolated sandbox analysis.

---

## Hardware / External Configuration Notes

- **Hardware Write-Blocker Detection:** `Green` is reported only when the OS verifies a read-only mount/block device (Linux `ro` / `/sys/block/*/ro`) or Windows `StorageDevicePolicies\WriteProtect=1`. Standard read-write host volumes accurately report `Red`.
- **External Forensic Binaries:** `ExifTool`, `The Sleuth Kit (fls/fsstat)`, `Volatility 3`, `TShark`, `YARA`, `dc3dd`, and `adb` are checked dynamically on `PATH`. Uninstalled tools display installation guidance and refuse simulated execution.
- **ClamAV & S3:** Disabled by default (`CLAMAV_ENABLED=false`, `S3_ENABLED=false`). Enable and supply endpoints in `.env` when integrating external scanners or MinIO/S3 buckets.
