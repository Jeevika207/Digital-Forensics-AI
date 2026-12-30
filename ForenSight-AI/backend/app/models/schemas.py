"""Pydantic request and response schemas for ForenSight AI."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class CaseCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    lead_investigator: str | None = Field(default=None, max_length=120)


class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_code: str
    name: str
    description: str | None
    lead_investigator: str
    status: str
    created_at: datetime
    evidence_count: int = 0


class InvestigatorNoteCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)
    investigator_name: str | None = Field(default=None, max_length=120)


class InvestigatorNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    evidence_id: int
    investigator_name: str
    content: str
    created_at: datetime
    updated_at: datetime


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    finding_code: str
    evidence_id: int
    evidence_code: str | None = None
    analysis_job_id: int | None
    analysis_method: str
    finding_source_type: str
    category: str
    observation: str
    location: str | None
    severity: str
    explanation: str
    known_limitations: str
    recommended_action: str
    review_status: str
    reviewed_by: str | None
    review_comment: str | None
    reviewed_at: datetime | None
    created_at: datetime


class FindingReviewRequest(BaseModel):
    status: Literal["Pending Review", "Marked for Review", "Dismissed", "Confirmed"]
    comment: str | None = Field(default=None, max_length=2000)
    investigator_name: str | None = Field(default=None, max_length=120)


class AnalysisJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_code: str
    evidence_id: int
    engine_name: str
    status: str
    progress_percent: int
    summary: str | None
    error_message: str | None
    parameters: dict[str, Any] | None
    started_at: datetime
    completed_at: datetime | None


class EvidenceSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    evidence_code: str
    case_id: int
    case_code: str
    case_name: str
    original_filename: str
    description: str | None
    source: str
    investigator_name: str
    file_size_bytes: int
    detected_mime: str
    file_extension: str
    evidence_type: str
    sha256_hash: str
    encryption_algorithm: str
    encryption_key_id: str
    is_duplicate_in_case: bool
    duplicate_of_code: str | None
    integrity_status: str
    last_verified_at: datetime | None
    last_verification_message: str | None
    analysis_status: str
    last_analysed_at: datetime | None
    uploaded_at: datetime
    findings_count: int = 0
    high_severity_count: int = 0
    pending_reviews_count: int = 0


class EvidenceDetailOut(EvidenceSummaryOut):
    encryption_nonce_hex: str
    extracted_metadata: dict[str, Any] | None = None
    analysis_artifacts: dict[str, Any] | None = None
    notes: list[InvestigatorNoteOut] = []
    latest_job: AnalysisJobOut | None = None
    findings: list[FindingOut] = []


class IntegrityVerificationOut(BaseModel):
    evidence_id: int
    evidence_code: str
    integrity_status: str
    match: bool
    stored_sha256: str
    recalculated_sha256: str | None
    encryption_authenticated: bool
    message: str
    verified_at: datetime


class ExternalComparisonOut(BaseModel):
    evidence_id: int
    evidence_code: str
    external_filename: str
    external_file_size_bytes: int
    stored_sha256: str
    external_sha256: str
    match: bool
    message: str
    compared_at: datetime


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_code: str
    evidence_code: str | None
    case_code: str | None
    investigator: str
    action: str
    outcome: str
    details: str | None
    timestamp_utc: datetime


class ReportGenerateRequest(BaseModel):
    evidence_id: int
    title: str | None = Field(default=None, max_length=200)
    investigator_remarks: str | None = Field(default=None, max_length=4000)
    generated_by: str | None = Field(default=None, max_length=120)


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    report_code: str
    evidence_id: int
    evidence_code: str
    case_name: str
    original_filename: str
    title: str
    generated_by: str
    file_size_bytes: int
    sha256_hash: str
    investigator_remarks: str | None
    generated_at: datetime


class DashboardStatsOut(BaseModel):
    total_evidence: int
    analysed_evidence: int
    integrity_alerts: int
    pending_reviews: int
    total_cases: int
    total_reports: int
    evidence_distribution: list[dict[str, Any]]
    activity_series: list[dict[str, Any]]
    recent_evidence: list[EvidenceSummaryOut]
    recent_audit: list[AuditEventOut]
