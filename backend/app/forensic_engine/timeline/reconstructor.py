from datetime import datetime, timezone
from typing import List, Dict, Any
from sqlalchemy.orm import Session

from app.models.case import Evidence, EvidenceMetadata
from app.models.forensic import TimelineEvent


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def generate_timeline_for_evidence(
    db: Session,
    *,
    case_id: int,
    evidence: Evidence,
    meta: EvidenceMetadata,
    timezone_assumption: str = "UTC",
) -> List[TimelineEvent]:
    """Create MACB + ingestion timeline events and detect timestamp anomalies."""
    events: List[TimelineEvent] = []
    now_utc = datetime.now(timezone.utc)

    created_utc = _ensure_utc(meta.file_created_at)
    modified_utc = _ensure_utc(meta.file_modified_at)
    accessed_utc = _ensure_utc(meta.file_accessed_at)
    birth_utc = _ensure_utc(meta.file_birth_at)

    # Anomaly detection rules
    mod_before_birth = bool(modified_utc and birth_utc and modified_utc < birth_utc)
    future_mod = bool(modified_utc and modified_utc > now_utc)
    future_create = bool(created_utc and created_utc > now_utc)

    macb_entries = [
        ("Modified", "M", modified_utc, mod_before_birth or future_mod,
         "Modified timestamp precedes file birth/creation or is in the future (possible timestomping)."
         if (mod_before_birth or future_mod) else None),
        ("Accessed", "A", accessed_utc, False, None),
        ("Created", "C", created_utc, future_create,
         "Created timestamp is in the future relative to UTC system clock." if future_create else None),
        ("Birth", "B", birth_utc, False, None),
    ]

    for ev_type, flag, ts, anomaly, reason in macb_entries:
        if ts is None:
            events.append(
                TimelineEvent(
                    case_id=case_id,
                    evidence_id=evidence.id,
                    event_type="Anomaly",
                    macb_flag=flag,
                    event_timestamp_utc=now_utc,
                    timezone_assumption=timezone_assumption,
                    source_filename=evidence.original_filename,
                    description=f"Missing {ev_type} ({flag}) timestamp for {evidence.original_filename}",
                    anomaly_flag=True,
                    anomaly_reason=f"Missing {ev_type} filesystem timestamp.",
                    metadata_json={"evidence_uid": evidence.evidence_uid, "missing_flag": flag},
                )
            )
            continue

        events.append(
            TimelineEvent(
                case_id=case_id,
                evidence_id=evidence.id,
                event_type=ev_type,
                macb_flag=flag,
                event_timestamp_utc=ts,
                timezone_assumption=timezone_assumption,
                source_filename=evidence.original_filename,
                description=f"Filesystem {ev_type} ({flag}) timestamp recorded for {evidence.original_filename}",
                anomaly_flag=anomaly,
                anomaly_reason=reason,
                metadata_json={"evidence_uid": evidence.evidence_uid, "category": evidence.category},
            )
        )

    # Ingestion system event
    events.append(
        TimelineEvent(
            case_id=case_id,
            evidence_id=evidence.id,
            event_type="Ingestion",
            macb_flag="SYSTEM",
            event_timestamp_utc=now_utc,
            timezone_assumption="UTC",
            source_filename=evidence.original_filename,
            description=f"Evidence {evidence.evidence_uid} ({evidence.original_filename}) ingested and verified into DFIR-NEXUS",
            anomaly_flag=evidence.suspicious_flag,
            anomaly_reason=evidence.suspicious_reason if evidence.suspicious_flag else None,
            metadata_json={"evidence_uid": evidence.evidence_uid, "category": evidence.category},
        )
    )

    for ev in events:
        db.add(ev)
    db.flush()
    return events


def reconstruct_case_timeline(db: Session, case_id: int) -> Dict[str, Any]:
    """Return chronologically ordered timeline events plus cross-evidence anomaly summary."""
    rows = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case_id)
        .order_by(TimelineEvent.event_timestamp_utc.asc(), TimelineEvent.id.asc())
        .all()
    )
    anomalies = [r for r in rows if r.anomaly_flag]
    return {
        "total_events": len(rows),
        "anomaly_count": len(anomalies),
        "events": rows,
    }
