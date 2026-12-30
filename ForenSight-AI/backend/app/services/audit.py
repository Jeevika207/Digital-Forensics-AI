"""Append-only chain-of-custody audit event logger."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.entities import AuditEvent, utcnow
from app.services.codes import next_audit_code


def record_audit_event(
    db: Session,
    *,
    investigator: str,
    action: str,
    outcome: str = "Success",
    evidence_code: str | None = None,
    case_code: str | None = None,
    details: str | None = None,
    commit: bool = False,
) -> AuditEvent:
    event = AuditEvent(
        event_code=next_audit_code(db),
        evidence_code=evidence_code,
        case_code=case_code,
        investigator=investigator,
        action=action,
        outcome=outcome,
        details=details,
        timestamp_utc=utcnow(),
    )
    db.add(event)
    db.flush()
    if commit:
        db.commit()
        db.refresh(event)
    return event
