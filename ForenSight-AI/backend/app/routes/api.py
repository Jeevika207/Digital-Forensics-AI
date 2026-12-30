"""REST API endpoints for ForenSight AI."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.database.session import get_db
from app.models.entities import (
    AnalysisJob,
    AuditEvent,
    Case,
    Evidence,
    Finding,
    InvestigatorNote,
    Report,
    utcnow,
)
from app.models.schemas import (
    AnalysisJobOut,
    AuditEventOut,
    CaseCreate,
    CaseOut,
    DashboardStatsOut,
    EvidenceDetailOut,
    EvidenceSummaryOut,
    ExternalComparisonOut,
    FindingOut,
    FindingReviewRequest,
    IntegrityVerificationOut,
    InvestigatorNoteCreate,
    InvestigatorNoteOut,
    ReportGenerateRequest,
    ReportOut,
)
from app.reporting.pdf_generator import generate_forensic_pdf_report
from app.security.crypto import DecryptionError, get_key_manager
from app.services.audit import record_audit_event
from app.services.codes import next_case_code
from app.services.evidence_service import (
    compare_external_file,
    get_decrypted_evidence_bytes,
    get_evidence_artifacts_dir,
    ingest_evidence,
    run_forensic_analysis,
    verify_evidence_integrity,
)

router = APIRouter()


def _serialize_evidence_summary(ev: Evidence) -> EvidenceSummaryOut:
    findings = ev.findings or []
    high_cnt = sum(1 for f in findings if f.severity == "High")
    pending_cnt = sum(1 for f in findings if f.review_status in ("Pending Review", "Marked for Review"))
    return EvidenceSummaryOut(
        id=ev.id,
        evidence_code=ev.evidence_code,
        case_id=ev.case_id,
        case_code=ev.case.case_code,
        case_name=ev.case.name,
        original_filename=ev.original_filename,
        description=ev.description,
        source=ev.source,
        investigator_name=ev.investigator_name,
        file_size_bytes=ev.file_size_bytes,
        detected_mime=ev.detected_mime,
        file_extension=ev.file_extension,
        evidence_type=ev.evidence_type,
        sha256_hash=ev.sha256_hash,
        encryption_algorithm=ev.encryption_algorithm,
        encryption_key_id=ev.encryption_key_id,
        is_duplicate_in_case=ev.is_duplicate_in_case,
        duplicate_of_code=ev.duplicate_of_code,
        integrity_status=ev.integrity_status,
        last_verified_at=ev.last_verified_at,
        last_verification_message=ev.last_verification_message,
        analysis_status=ev.analysis_status,
        last_analysed_at=ev.last_analysed_at,
        uploaded_at=ev.uploaded_at,
        findings_count=len(findings),
        high_severity_count=high_cnt,
        pending_reviews_count=pending_cnt,
    )


def _serialize_finding(f: Finding, evidence_code: str | None = None) -> FindingOut:
    return FindingOut(
        id=f.id,
        finding_code=f.finding_code,
        evidence_id=f.evidence_id,
        evidence_code=evidence_code or (f.evidence.evidence_code if f.evidence else None),
        analysis_job_id=f.analysis_job_id,
        analysis_method=f.analysis_method,
        finding_source_type=f.finding_source_type,
        category=f.category,
        observation=f.observation,
        location=f.location,
        severity=f.severity,
        explanation=f.explanation,
        known_limitations=f.known_limitations,
        recommended_action=f.recommended_action,
        review_status=f.review_status,
        reviewed_by=f.reviewed_by,
        review_comment=f.review_comment,
        reviewed_at=f.reviewed_at,
        created_at=f.created_at,
    )


def _get_evidence_or_404(db: Session, evidence_id: int) -> Evidence:
    ev = db.scalar(
        select(Evidence)
        .options(
            selectinload(Evidence.case),
            selectinload(Evidence.findings),
            selectinload(Evidence.notes),
            selectinload(Evidence.analysis_jobs),
        )
        .where(Evidence.id == evidence_id)
    )
    if not ev:
        raise HTTPException(status_code=404, detail=f"Evidence record #{evidence_id} not found.")
    return ev


@router.get("/health")
def health_check() -> dict[str, Any]:
    settings = get_settings()
    km = get_key_manager()
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "environment": settings.app_env,
        "investigator": settings.default_investigator_name,
        "investigator_role": settings.default_investigator_role,
        "max_upload_mb": settings.max_upload_mb,
        "encryption_key_id": km.get_key_id(),
        "ai_model_status": "Rule-Based MVP (no trained ML model loaded)",
        "timestamp_utc": utcnow().isoformat(),
    }


@router.get("/dashboard", response_model=DashboardStatsOut)
def get_dashboard(db: Session = Depends(get_db)) -> DashboardStatsOut:
    total_evidence = db.scalar(select(func.count(Evidence.id))) or 0
    analysed_evidence = db.scalar(
        select(func.count(Evidence.id)).where(Evidence.analysis_status == "Completed")
    ) or 0
    integrity_alerts = db.scalar(
        select(func.count(Evidence.id)).where(Evidence.integrity_status == "Alert")
    ) or 0
    pending_reviews = db.scalar(
        select(func.count(Finding.id)).where(
            Finding.review_status.in_(["Pending Review", "Marked for Review"])
        )
    ) or 0
    total_cases = db.scalar(select(func.count(Case.id))) or 0
    total_reports = db.scalar(select(func.count(Report.id))) or 0

    # Distribution by evidence type
    type_counts = db.execute(
        select(Evidence.evidence_type, func.count(Evidence.id)).group_by(Evidence.evidence_type)
    ).all()
    type_map = {t: c for t, c in type_counts}
    evidence_distribution = [
        {"name": "Images", "type": "image", "value": int(type_map.get("image", 0)), "color": "#38BDF8"},
        {"name": "Videos", "type": "video", "value": int(type_map.get("video", 0)), "color": "#A78BFA"},
        {"name": "Documents", "type": "document", "value": int(type_map.get("document", 0)), "color": "#10B981"},
    ]

    # 7-day activity series from real timestamps
    today = datetime.now(timezone.utc).date()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    uploads_by_day: dict[str, int] = defaultdict(int)
    analyses_by_day: dict[str, int] = defaultdict(int)
    audits_by_day: dict[str, int] = defaultdict(int)

    since_dt = datetime.combine(days[0], datetime.min.time(), tzinfo=timezone.utc)
    for (ts,) in db.execute(select(Evidence.uploaded_at).where(Evidence.uploaded_at >= since_dt)).all():
        if ts:
            uploads_by_day[ts.date().isoformat()] += 1
    for (ts,) in db.execute(select(AnalysisJob.started_at).where(AnalysisJob.started_at >= since_dt)).all():
        if ts:
            analyses_by_day[ts.date().isoformat()] += 1
    for (ts,) in db.execute(select(AuditEvent.timestamp_utc).where(AuditEvent.timestamp_utc >= since_dt)).all():
        if ts:
            audits_by_day[ts.date().isoformat()] += 1

    activity_series = [
        {
            "date": d.strftime("%b %d"),
            "uploads": uploads_by_day[d.isoformat()],
            "analyses": analyses_by_day[d.isoformat()],
            "events": audits_by_day[d.isoformat()],
        }
        for d in days
    ]

    recent_ev_rows = db.scalars(
        select(Evidence)
        .options(selectinload(Evidence.case), selectinload(Evidence.findings))
        .order_by(desc(Evidence.uploaded_at))
        .limit(6)
    ).all()
    recent_evidence = [_serialize_evidence_summary(e) for e in recent_ev_rows]

    recent_audit_rows = db.scalars(
        select(AuditEvent).order_by(desc(AuditEvent.timestamp_utc)).limit(8)
    ).all()

    return DashboardStatsOut(
        total_evidence=int(total_evidence),
        analysed_evidence=int(analysed_evidence),
        integrity_alerts=int(integrity_alerts),
        pending_reviews=int(pending_reviews),
        total_cases=int(total_cases),
        total_reports=int(total_reports),
        evidence_distribution=evidence_distribution,
        activity_series=activity_series,
        recent_evidence=recent_evidence,
        recent_audit=[AuditEventOut.model_validate(a) for a in recent_audit_rows],
    )


@router.post("/cases", response_model=CaseOut, status_code=201)
def create_case(payload: CaseCreate, db: Session = Depends(get_db)) -> CaseOut:
    settings = get_settings()
    investigator = (payload.lead_investigator or settings.default_investigator_name).strip()
    existing = db.scalar(select(Case).where(func.lower(Case.name) == payload.name.strip().lower()))
    if existing:
        raise HTTPException(status_code=409, detail=f"Case '{payload.name}' already exists.")

    case = Case(
        case_code=next_case_code(db),
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        lead_investigator=investigator,
        status="Active",
    )
    db.add(case)
    db.flush()
    record_audit_event(
        db,
        investigator=investigator,
        action="Case Created",
        outcome="Success",
        case_code=case.case_code,
        details=f"Created case '{case.name}'.",
    )
    db.commit()
    db.refresh(case)
    return CaseOut(
        id=case.id,
        case_code=case.case_code,
        name=case.name,
        description=case.description,
        lead_investigator=case.lead_investigator,
        status=case.status,
        created_at=case.created_at,
        evidence_count=0,
    )


@router.get("/cases", response_model=list[CaseOut])
def list_cases(db: Session = Depends(get_db)) -> list[CaseOut]:
    rows = db.scalars(select(Case).options(selectinload(Case.evidences)).order_by(desc(Case.created_at))).all()
    return [
        CaseOut(
            id=c.id,
            case_code=c.case_code,
            name=c.name,
            description=c.description,
            lead_investigator=c.lead_investigator,
            status=c.status,
            created_at=c.created_at,
            evidence_count=len(c.evidences),
        )
        for c in rows
    ]


@router.post("/evidence/upload", response_model=EvidenceSummaryOut, status_code=201)
async def upload_evidence(
    file: UploadFile = File(...),
    case_name: str = Form(...),
    description: str = Form(default=""),
    source: str = Form(default="Direct Upload"),
    investigator_name: str = Form(default=""),
    db: Session = Depends(get_db),
) -> EvidenceSummaryOut:
    settings = get_settings()
    if not case_name.strip():
        raise HTTPException(status_code=400, detail="Case name is required.")

    # Read up to max_upload_bytes + 1 to enforce size limit safely
    max_bytes = settings.max_upload_bytes
    raw_bytes = await file.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the maximum allowed size of {settings.max_upload_mb} MB.",
        )

    try:
        ev = ingest_evidence(
            db,
            raw_bytes=raw_bytes,
            original_filename=file.filename or "unnamed",
            case_name=case_name,
            description=description,
            source=source,
            investigator_name=investigator_name or settings.default_investigator_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ev = _get_evidence_or_404(db, ev.id)
    return _serialize_evidence_summary(ev)


@router.get("/evidence", response_model=list[EvidenceSummaryOut])
def list_evidence(
    search: str | None = Query(default=None),
    evidence_type: str | None = Query(default=None),
    integrity_status: str | None = Query(default=None),
    analysis_status: str | None = Query(default=None),
    case_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[EvidenceSummaryOut]:
    stmt = (
        select(Evidence)
        .join(Case)
        .options(selectinload(Evidence.case), selectinload(Evidence.findings))
    )
    if evidence_type and evidence_type != "all":
        stmt = stmt.where(Evidence.evidence_type == evidence_type)
    if integrity_status and integrity_status != "all":
        stmt = stmt.where(Evidence.integrity_status == integrity_status)
    if analysis_status and analysis_status != "all":
        stmt = stmt.where(Evidence.analysis_status == analysis_status)
    if case_id is not None:
        stmt = stmt.where(Evidence.case_id == case_id)
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Evidence.evidence_code.ilike(q),
                Evidence.original_filename.ilike(q),
                Evidence.sha256_hash.ilike(q),
                Evidence.source.ilike(q),
                Case.name.ilike(q),
            )
        )
    stmt = stmt.order_by(desc(Evidence.uploaded_at))
    rows = db.scalars(stmt).all()
    return [_serialize_evidence_summary(e) for e in rows]


@router.get("/evidence/{evidence_id}", response_model=EvidenceDetailOut)
def get_evidence_detail(evidence_id: int, db: Session = Depends(get_db)) -> EvidenceDetailOut:
    ev = _get_evidence_or_404(db, evidence_id)
    base = _serialize_evidence_summary(ev).model_dump()
    sorted_jobs = sorted(ev.analysis_jobs, key=lambda j: j.started_at, reverse=True)
    latest_job = AnalysisJobOut.model_validate(sorted_jobs[0]) if sorted_jobs else None
    notes = [
        InvestigatorNoteOut.model_validate(n)
        for n in sorted(ev.notes, key=lambda n: n.created_at, reverse=True)
    ]
    findings = [_serialize_finding(f, ev.evidence_code) for f in sorted(ev.findings, key=lambda f: f.id)]
    return EvidenceDetailOut(
        **base,
        encryption_nonce_hex=ev.encryption_nonce_hex,
        extracted_metadata=ev.extracted_metadata,
        analysis_artifacts=ev.analysis_artifacts,
        notes=notes,
        latest_job=latest_job,
        findings=findings,
    )


@router.get("/evidence/{evidence_id}/preview")
def preview_evidence(evidence_id: int, db: Session = Depends(get_db)) -> Response:
    ev = _get_evidence_or_404(db, evidence_id)
    try:
        plaintext = get_decrypted_evidence_bytes(ev)
    except DecryptionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return Response(
        content=plaintext,
        media_type=ev.detected_mime,
        headers={
            "Content-Disposition": f'inline; filename="{ev.evidence_code}{ev.file_extension}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/evidence/{evidence_id}/artifacts/{artifact_path:path}")
def get_evidence_artifact(evidence_id: int, artifact_path: str, db: Session = Depends(get_db)) -> FileResponse:
    ev = _get_evidence_or_404(db, evidence_id)
    base_dir = get_evidence_artifacts_dir(ev).resolve()
    target = (base_dir / artifact_path).resolve()
    if not str(target).startswith(str(base_dir)) or not target.is_file():
        raise HTTPException(status_code=404, detail="Requested analysis artifact not found.")
    return FileResponse(target, headers={"Cache-Control": "no-store"})


@router.post("/evidence/{evidence_id}/verify", response_model=IntegrityVerificationOut)
def verify_evidence(evidence_id: int, db: Session = Depends(get_db)) -> IntegrityVerificationOut:
    ev = _get_evidence_or_404(db, evidence_id)
    result = verify_evidence_integrity(db, ev)
    return IntegrityVerificationOut(**result)


@router.post("/evidence/{evidence_id}/compare", response_model=ExternalComparisonOut)
async def compare_evidence_file(
    evidence_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> ExternalComparisonOut:
    ev = _get_evidence_or_404(db, evidence_id)
    settings = get_settings()
    raw = await file.read(settings.max_upload_bytes + 1)
    if len(raw) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail=f"Comparison file exceeds {settings.max_upload_mb} MB limit.")
    if len(raw) == 0:
        raise HTTPException(status_code=400, detail="Comparison file is empty.")
    result = compare_external_file(
        db,
        ev,
        external_bytes=raw,
        external_filename=file.filename or "external_file",
    )
    return ExternalComparisonOut(**result)


@router.post("/evidence/{evidence_id}/analyse")
def analyse_evidence(evidence_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    ev = _get_evidence_or_404(db, evidence_id)
    try:
        job, findings = run_forensic_analysis(db, ev)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {exc}") from exc

    ev = _get_evidence_or_404(db, evidence_id)
    return {
        "job": AnalysisJobOut.model_validate(job),
        "evidence": _serialize_evidence_summary(ev),
        "findings": [_serialize_finding(f, ev.evidence_code) for f in findings],
        "extracted_metadata": ev.extracted_metadata,
        "analysis_artifacts": ev.analysis_artifacts,
    }


@router.get("/evidence/{evidence_id}/findings", response_model=list[FindingOut])
def get_evidence_findings(evidence_id: int, db: Session = Depends(get_db)) -> list[FindingOut]:
    ev = _get_evidence_or_404(db, evidence_id)
    return [_serialize_finding(f, ev.evidence_code) for f in sorted(ev.findings, key=lambda x: x.id)]


@router.post("/findings/{finding_id}/review", response_model=FindingOut)
def review_finding(
    finding_id: int,
    payload: FindingReviewRequest,
    db: Session = Depends(get_db),
) -> FindingOut:
    finding = db.scalar(
        select(Finding)
        .options(selectinload(Finding.evidence).selectinload(Evidence.case))
        .where(Finding.id == finding_id)
    )
    if not finding:
        raise HTTPException(status_code=404, detail=f"Finding #{finding_id} not found.")

    settings = get_settings()
    actor = (payload.investigator_name or settings.default_investigator_name).strip()
    finding.review_status = payload.status
    finding.reviewed_by = actor
    finding.review_comment = payload.comment.strip() if payload.comment else None
    finding.reviewed_at = utcnow()

    record_audit_event(
        db,
        investigator=actor,
        action="Finding Reviewed",
        outcome="Success",
        evidence_code=finding.evidence.evidence_code,
        case_code=finding.evidence.case.case_code,
        details=f"{finding.finding_code} marked as '{payload.status}'."
        + (f" Comment: {payload.comment.strip()[:120]}" if payload.comment else ""),
    )
    db.commit()
    db.refresh(finding)
    return _serialize_finding(finding, finding.evidence.evidence_code)


@router.post("/evidence/{evidence_id}/notes", response_model=InvestigatorNoteOut, status_code=201)
def add_evidence_note(
    evidence_id: int,
    payload: InvestigatorNoteCreate,
    db: Session = Depends(get_db),
) -> InvestigatorNoteOut:
    ev = _get_evidence_or_404(db, evidence_id)
    settings = get_settings()
    actor = (payload.investigator_name or settings.default_investigator_name).strip()
    note = InvestigatorNote(
        evidence_id=ev.id,
        investigator_name=actor,
        content=payload.content.strip(),
    )
    db.add(note)
    db.flush()

    record_audit_event(
        db,
        investigator=actor,
        action="Notes Updated",
        outcome="Success",
        evidence_code=ev.evidence_code,
        case_code=ev.case.case_code,
        details=f"Added investigator note ({len(note.content)} chars).",
    )
    db.commit()
    db.refresh(note)
    return InvestigatorNoteOut.model_validate(note)


@router.get("/audit-logs")
def list_audit_logs(
    search: str | None = Query(default=None),
    action: str | None = Query(default=None),
    evidence_code: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    export: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(AuditEvent)
    if action and action != "all":
        stmt = stmt.where(AuditEvent.action == action)
    if evidence_code and evidence_code != "all":
        stmt = stmt.where(AuditEvent.evidence_code == evidence_code)
    if date_from:
        try:
            dt_from = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc)
            stmt = stmt.where(AuditEvent.timestamp_utc >= dt_from)
        except ValueError:
            pass
    if date_to:
        try:
            dt_to = datetime.fromisoformat(date_to).replace(tzinfo=timezone.utc) + timedelta(days=1)
            stmt = stmt.where(AuditEvent.timestamp_utc < dt_to)
        except ValueError:
            pass
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                AuditEvent.event_code.ilike(q),
                AuditEvent.evidence_code.ilike(q),
                AuditEvent.case_code.ilike(q),
                AuditEvent.investigator.ilike(q),
                AuditEvent.action.ilike(q),
                AuditEvent.details.ilike(q),
            )
        )
    stmt = stmt.order_by(desc(AuditEvent.timestamp_utc), desc(AuditEvent.id))
    events = db.scalars(stmt).all()

    if export == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Event ID", "Evidence ID", "Case ID", "Investigator", "Action", "Outcome", "UTC Timestamp", "Details"])
        for e in events:
            writer.writerow([
                e.event_code,
                e.evidence_code or "",
                e.case_code or "",
                e.investigator,
                e.action,
                e.outcome,
                e.timestamp_utc.isoformat(),
                e.details or "",
            ])
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="forensight_audit_logs.csv"'},
        )

    return [AuditEventOut.model_validate(e) for e in events]


@router.post("/reports/generate", response_model=ReportOut, status_code=201)
def generate_report(payload: ReportGenerateRequest, db: Session = Depends(get_db)) -> ReportOut:
    ev = _get_evidence_or_404(db, payload.evidence_id)
    report = generate_forensic_pdf_report(
        db,
        ev,
        title=payload.title,
        investigator_remarks=payload.investigator_remarks,
        generated_by=payload.generated_by,
    )
    return ReportOut(
        id=report.id,
        report_code=report.report_code,
        evidence_id=report.evidence_id,
        evidence_code=ev.evidence_code,
        case_name=ev.case.name,
        original_filename=ev.original_filename,
        title=report.title,
        generated_by=report.generated_by,
        file_size_bytes=report.file_size_bytes,
        sha256_hash=report.sha256_hash,
        investigator_remarks=report.investigator_remarks,
        generated_at=report.generated_at,
    )


@router.get("/reports", response_model=list[ReportOut])
def list_reports(db: Session = Depends(get_db)) -> list[ReportOut]:
    rows = db.scalars(
        select(Report)
        .options(selectinload(Report.evidence).selectinload(Evidence.case))
        .order_by(desc(Report.generated_at))
    ).all()
    return [
        ReportOut(
            id=r.id,
            report_code=r.report_code,
            evidence_id=r.evidence_id,
            evidence_code=r.evidence.evidence_code,
            case_name=r.evidence.case.name,
            original_filename=r.evidence.original_filename,
            title=r.title,
            generated_by=r.generated_by,
            file_size_bytes=r.file_size_bytes,
            sha256_hash=r.sha256_hash,
            investigator_remarks=r.investigator_remarks,
            generated_at=r.generated_at,
        )
        for r in rows
    ]


@router.get("/reports/{report_id}/download")
def download_report(report_id: int, db: Session = Depends(get_db)) -> FileResponse:
    report = db.scalar(select(Report).where(Report.id == report_id))
    if not report:
        raise HTTPException(status_code=404, detail=f"Report #{report_id} not found.")
    settings = get_settings()
    pdf_path = settings.resolve_path(settings.reports_dir) / report.file_ref
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Report PDF file missing from local storage.")
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"ForenSight_{report.report_code}.pdf",
    )
