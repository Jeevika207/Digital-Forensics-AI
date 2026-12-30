"""SQLAlchemy ORM models for ForenSight AI."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    lead_investigator: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    evidences: Mapped[list["Evidence"]] = relationship(back_populates="case", cascade="all, delete-orphan")


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)  # e.g. EV-0001
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    investigator_name: Mapped[str] = mapped_column(String(120), nullable=False)

    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    detected_mime: Mapped[str] = mapped_column(String(100), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # image | video | document

    # Acquisition integrity & encryption metadata (never stores raw bytes or key)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    encrypted_storage_ref: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    encryption_algorithm: Mapped[str] = mapped_column(String(40), default="AES-256-GCM", nullable=False)
    encryption_nonce_hex: Mapped[str] = mapped_column(String(32), nullable=False)
    encryption_key_id: Mapped[str] = mapped_column(String(64), nullable=False)

    is_duplicate_in_case: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    duplicate_of_code: Mapped[str | None] = mapped_column(String(32), nullable=True)

    integrity_status: Mapped[str] = mapped_column(String(32), default="Verified", nullable=False, index=True)
    # Verified | Alert | Unverified
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verification_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    analysis_status: Mapped[str] = mapped_column(String(32), default="Pending", nullable=False, index=True)
    # Pending | Running | Completed | Failed | Blocked
    last_analysed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    extracted_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    analysis_artifacts: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    case: Mapped["Case"] = relationship(back_populates="evidences")
    analysis_jobs: Mapped[list["AnalysisJob"]] = relationship(back_populates="evidence", cascade="all, delete-orphan")
    findings: Mapped[list["Finding"]] = relationship(back_populates="evidence", cascade="all, delete-orphan")
    notes: Mapped[list["InvestigatorNote"]] = relationship(back_populates="evidence", cascade="all, delete-orphan")
    reports: Mapped[list["Report"]] = relationship(back_populates="evidence", cascade="all, delete-orphan")


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    engine_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="Queued", nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    parameters: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    evidence: Mapped["Evidence"] = relationship(back_populates="analysis_jobs")


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    finding_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)  # e.g. FND-0001
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    analysis_job_id: Mapped[int | None] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="SET NULL"), nullable=True)

    analysis_method: Mapped[str] = mapped_column(String(120), nullable=False)
    finding_source_type: Mapped[str] = mapped_column(String(64), default="Rule-Based Forensic Analysis", nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    observation: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # Informational | Low | Medium | High
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    known_limitations: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)

    review_status: Mapped[str] = mapped_column(String(32), default="Pending Review", nullable=False, index=True)
    # Pending Review | Marked for Review | Dismissed | Confirmed
    reviewed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    evidence: Mapped["Evidence"] = relationship(back_populates="findings")


class InvestigatorNote(Base):
    __tablename__ = "investigator_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    investigator_name: Mapped[str] = mapped_column(String(120), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    evidence: Mapped["Evidence"] = relationship(back_populates="notes")


class AuditEvent(Base):
    """Append-only chain-of-custody and system audit log."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)  # e.g. AUD-00001
    evidence_code: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    case_code: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    investigator: Mapped[str] = mapped_column(String(120), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # Success | Warning | Failed | Blocked
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)  # e.g. RPT-0001
    evidence_id: Mapped[int] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    generated_by: Mapped[str] = mapped_column(String(120), nullable=False)
    file_ref: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    investigator_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    evidence: Mapped["Evidence"] = relationship(back_populates="reports")
