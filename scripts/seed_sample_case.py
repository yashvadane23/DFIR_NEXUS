"""Populate a sample DFIR-NEXUS investigation case using generated sandbox artifacts."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.certificates.generator import issue_case_certificate
from app.database.session import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.forensic_engine.pipeline import process_single_evidence_file
from app.models.auth import User
from app.models.case import Case
from app.models.learning import SampleEvidence
from app.reports.generator import generate_case_report
from app.services.bootstrap import initialize_platform_data


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        initialize_platform_data(db)
        user = db.query(User).first()
        if not user:
            print("No user exists yet. Create an admin first via the web UI or scripts/create_admin.py.")
            sys.exit(1)

        case = Case(
            case_code="CASE-DEMO-0001",
            title="Demo Incident: Suspected Data Exfiltration & Masquerade",
            description="Sample investigation seeded from DFIR-NEXUS sandbox artifacts.",
            incident_type="Insider Data Theft",
            status="Processing",
            priority="High",
            investigator_id=user.id,
            quota_mb=500,
        )
        db.add(case)
        db.flush()

        for sample in db.query(SampleEvidence).limit(4).all():
            p = Path(sample.file_path)
            if p.exists():
                process_single_evidence_file(
                    db,
                    case=case,
                    uploader=user,
                    staged_file_path=p,
                    original_filename=sample.filename,
                )

        case.status = "Completed"
        rep = generate_case_report(db, case=case, generator=user, report_format="pdf")
        cert = issue_case_certificate(db, case=case, issuer=user, report=rep)
        db.commit()
        print(f"Seeded demo case {case.case_code}, report {rep.report_uid}, certificate {cert.certificate_uid}.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
