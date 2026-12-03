from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any

from app.audit.service import audit_chain_lock, append_audit_log, append_chain_of_custody
from app.database.session import SessionLocal
from app.forensic_engine.pipeline import process_single_evidence_file
from app.models.auth import User
from app.models.case import Case
from app.models.forensic import ProcessingQueue, ProcessingLog
from app.workers.celery_app import celery_app


def execute_queued_case(queue_id: int, staged_files: List[Dict[str, str]], user_id: int, create_zip: bool = False) -> Dict[str, Any]:
    """
    Process a single bulk-queued case. On error, preserves staged evidence,
    marks case & queue Failed, logs error, and allows subsequent retry.
    """
    db = SessionLocal()
    try:
        queue_item = db.query(ProcessingQueue).filter(ProcessingQueue.id == queue_id).first()
        if not queue_item:
            return {"status": "missing", "queue_id": queue_id}

        if queue_item.status == "Paused":
            return {"status": "paused", "queue_id": queue_id}

        case = db.query(Case).filter(Case.id == queue_item.case_id).first()
        user = db.query(User).filter(User.id == user_id).first()
        if not case or not user:
            return {"status": "invalid_refs", "queue_id": queue_id}

        queue_item.status = "Processing"
        queue_item.attempts += 1
        queue_item.started_at = datetime.now(timezone.utc)
        queue_item.error_message = None
        case.status = "Processing"
        case.error_message = None
        db.commit()

        processed_count = 0
        for item in staged_files:
            # Check if paused mid-batch
            db.refresh(queue_item)
            if queue_item.status == "Paused":
                case.status = "Paused"
                db.commit()
                return {"status": "paused", "queue_id": queue_id, "processed_files": processed_count}

            staged_path = Path(item["staged_path"])
            original_name = item["original_filename"]
            with audit_chain_lock:
                process_single_evidence_file(
                    db,
                    case=case,
                    uploader=user,
                    staged_file_path=staged_path,
                    original_filename=original_name,
                    create_zip=create_zip,
                )
                processed_count += 1
                queue_item.processed_files = processed_count
                db.commit()

        case.status = "Completed"
        case.completed_at = datetime.now(timezone.utc)
        queue_item.status = "Completed"
        queue_item.completed_at = datetime.now(timezone.utc)
        db.commit()

        # Automatically generate Case Certificate upon completion
        from app.certificates.generator import issue_case_certificate

        with audit_chain_lock:
            issue_case_certificate(db, case=case, issuer=user)
            db.commit()

        return {"status": "completed", "case_code": case.case_code, "processed_files": processed_count}

    except Exception as exc:
        db.rollback()
        queue_item = db.query(ProcessingQueue).filter(ProcessingQueue.id == queue_id).first()
        if queue_item:
            queue_item.status = "Failed"
            queue_item.error_message = str(exc)
            case = db.query(Case).filter(Case.id == queue_item.case_id).first()
            if case:
                case.status = "Failed"
                case.error_message = str(exc)
            db.add(
                ProcessingLog(
                    case_id=queue_item.case_id,
                    queue_id=queue_item.id,
                    step_name="BULK_PROCESSING_ERROR",
                    status="error",
                    message=f"Processing failed (evidence preserved for retry): {exc}",
                    details_json={"attempts": queue_item.attempts},
                )
            )
            with audit_chain_lock:
                append_audit_log(
                    db,
                    user_id=user_id,
                    username="worker",
                    action="BULK_CASE_FAILED",
                    resource_type="case",
                    resource_id=str(queue_item.case_id),
                    status="error",
                    details={"error": str(exc)},
                )
                db.commit()
        return {"status": "failed", "queue_id": queue_id, "error": str(exc)}
    finally:
        db.close()


@celery_app.task(name="dfir_nexus.process_bulk_case", bind=True)
def process_bulk_case_task(self, queue_id: int, staged_files: List[Dict[str, str]], user_id: int, create_zip: bool = False):
    return execute_queued_case(queue_id=queue_id, staged_files=staged_files, user_id=user_id, create_zip=create_zip)
