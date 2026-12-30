"""Sequential human-readable code generators for ForenSight AI entities."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import AnalysisJob, AuditEvent, Case, Evidence, Finding, Report


def _next_code(db: Session, model: type, prefix: str, width: int = 4) -> str:
    max_id = db.scalar(select(func.max(model.id))) or 0
    return f"{prefix}-{max_id + 1:0{width}d}"


def next_case_code(db: Session) -> str:
    return _next_code(db, Case, "CASE", 4)


def next_evidence_code(db: Session) -> str:
    return _next_code(db, Evidence, "EV", 4)


def next_job_code(db: Session) -> str:
    return _next_code(db, AnalysisJob, "JOB", 4)


def next_finding_code(db: Session) -> str:
    return _next_code(db, Finding, "FND", 4)


def next_audit_code(db: Session) -> str:
    return _next_code(db, AuditEvent, "AUD", 5)


def next_report_code(db: Session) -> str:
    return _next_code(db, Report, "RPT", 4)
