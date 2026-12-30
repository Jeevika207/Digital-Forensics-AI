"""Core evidence lifecycle service: ingest, verify, compare, preview, analyze."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.document_analyzer import DocumentForensicAnalyzer
from app.analysis.image_analyzer import ImageForensicAnalyzer
from app.analysis.video_analyzer import VideoForensicAnalyzer
from app.config import get_settings
from app.models.entities import AnalysisJob, Case, Evidence, Finding, InvestigatorNote, utcnow
from app.security.crypto import (
    DecryptionError,
    compute_sha256_bytes,
    decrypt_evidence_bytes,
    encrypt_evidence_bytes,
    write_encrypted_file,
)
from app.security.validation import (
    generate_storage_ref,
    sanitize_display_filename,
    validate_upload_file,
)
from app.services.audit import record_audit_event
from app.services.codes import (
    next_case_code,
    next_evidence_code,
    next_finding_code,
    next_job_code,
)


def _get_or_create_case(db: Session, case_name: str, investigator: str) -> Case:
    clean_name = case_name.strip()
    existing = db.scalar(select(Case).where(func.lower(Case.name) == clean_name.lower()))
    if existing:
        return existing
    case = Case(
        case_code=next_case_code(db),
        name=clean_name,
        description=f"Investigation case created during evidence ingestion.",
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
    return case


def ingest_evidence(
    db: Session,
    *,
    raw_bytes: bytes,
    original_filename: str,
    case_name: str,
    description: str | None,
    source: str,
    investigator_name: str,
) -> Evidence:
    settings = get_settings()
    safe_display_name = sanitize_display_filename(original_filename)
    file_size = len(raw_bytes)

    detected = validate_upload_file(
        raw_bytes[:64],
        safe_display_name,
        file_size,
        settings.max_upload_bytes,
    )

    clean_investigator = (investigator_name or settings.default_investigator_name).strip()
    case = _get_or_create_case(db, case_name, clean_investigator)

    evidence_code = next_evidence_code(db)
    sha256_hash = compute_sha256_bytes(raw_bytes)

    # Check duplicate within the same case (preserve separate submission records!)
    dup_evidence = db.scalar(
        select(Evidence)
        .where(Evidence.case_id == case.id, Evidence.sha256_hash == sha256_hash)
        .order_by(Evidence.id.asc())
    )
    is_duplicate = dup_evidence is not None
    duplicate_of_code = dup_evidence.evidence_code if dup_evidence else None

    # Encrypt original bytes with AES-256-GCM bound to evidence_code via AAD
    aad = f"{evidence_code}|{sha256_hash}".encode("utf-8")
    enc = encrypt_evidence_bytes(raw_bytes, associated_data=aad)

    storage_ref = generate_storage_ref(prefix=evidence_code.lower().replace("-", ""))
    storage_path = settings.resolve_path(settings.evidence_storage_dir) / storage_ref
    write_encrypted_file(storage_path, enc.ciphertext_envelope)

    now = utcnow()
    evidence = Evidence(
        evidence_code=evidence_code,
        case_id=case.id,
        original_filename=safe_display_name,
        description=description.strip() if description else None,
        source=source.strip() or "Direct Upload",
        investigator_name=clean_investigator,
        file_size_bytes=file_size,
        detected_mime=detected.mime_type,
        file_extension=detected.extension,
        evidence_type=detected.evidence_type,
        sha256_hash=sha256_hash,
        encrypted_storage_ref=storage_ref,
        encryption_algorithm=enc.algorithm,
        encryption_nonce_hex=enc.nonce_hex,
        encryption_key_id=enc.key_id,
        is_duplicate_in_case=is_duplicate,
        duplicate_of_code=duplicate_of_code,
        integrity_status="Verified",
        last_verified_at=now,
        last_verification_message="Acquisition SHA-256 recorded and encrypted with AES-256-GCM.",
        analysis_status="Pending",
        uploaded_at=now,
    )
    db.add(evidence)
    db.flush()

    # Audit events
    record_audit_event(
        db,
        investigator=clean_investigator,
        action="Evidence Uploaded",
        outcome="Warning" if is_duplicate else "Success",
        evidence_code=evidence_code,
        case_code=case.case_code,
        details=(
            f"Uploaded '{safe_display_name}' ({file_size} bytes, {detected.mime_type})."
            + (f" Duplicate SHA-256 detected matching {duplicate_of_code}." if is_duplicate else "")
        ),
    )
    record_audit_event(
        db,
        investigator=clean_investigator,
        action="Hash Generated",
        outcome="Success",
        evidence_code=evidence_code,
        case_code=case.case_code,
        details=f"SHA-256 acquisition hash computed: {sha256_hash[:16]}...",
    )
    record_audit_event(
        db,
        investigator=clean_investigator,
        action="Encryption Completed",
        outcome="Success",
        evidence_code=evidence_code,
        case_code=case.case_code,
        details=f"Original bytes encrypted with {enc.algorithm} (Key ID: {enc.key_id}).",
    )

    db.commit()
    db.refresh(evidence)
    return evidence


def _decrypt_to_bytes(evidence: Evidence) -> bytes:
    settings = get_settings()
    storage_path = settings.resolve_path(settings.evidence_storage_dir) / evidence.encrypted_storage_ref
    if not storage_path.exists():
        raise DecryptionError(f"Encrypted storage file missing for {evidence.evidence_code}.")
    envelope = storage_path.read_bytes()
    aad = f"{evidence.evidence_code}|{evidence.sha256_hash}".encode("utf-8")
    return decrypt_evidence_bytes(envelope, associated_data=aad)


def verify_evidence_integrity(
    db: Session,
    evidence: Evidence,
    investigator: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    actor = investigator or settings.default_investigator_name
    now = utcnow()
    recalculated: str | None = None
    encryption_ok = False
    match = False

    try:
        plaintext = _decrypt_to_bytes(evidence)
        encryption_ok = True
        recalculated = compute_sha256_bytes(plaintext)
        match = recalculated == evidence.sha256_hash
        if match:
            status = "Verified"
            message = "AES-256-GCM authentication succeeded and recalculated SHA-256 matches the acquisition hash."
            outcome = "Success"
        else:
            status = "Alert"
            message = "INTEGRITY ALERT: Decrypted file SHA-256 does NOT match the stored acquisition hash!"
            outcome = "Failed"
    except DecryptionError as exc:
        status = "Alert"
        message = f"INTEGRITY ALERT: {exc}"
        outcome = "Failed"

    evidence.integrity_status = status
    evidence.last_verified_at = now
    evidence.last_verification_message = message

    if not match:
        evidence.analysis_status = "Blocked"

    record_audit_event(
        db,
        investigator=actor,
        action="Integrity Verification",
        outcome=outcome,
        evidence_code=evidence.evidence_code,
        case_code=evidence.case.case_code,
        details=message,
    )
    db.commit()
    db.refresh(evidence)

    return {
        "evidence_id": evidence.id,
        "evidence_code": evidence.evidence_code,
        "integrity_status": status,
        "match": match,
        "stored_sha256": evidence.sha256_hash,
        "recalculated_sha256": recalculated,
        "encryption_authenticated": encryption_ok,
        "message": message,
        "verified_at": now,
    }


def compare_external_file(
    db: Session,
    evidence: Evidence,
    *,
    external_bytes: bytes,
    external_filename: str,
    investigator: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    actor = investigator or settings.default_investigator_name
    safe_name = sanitize_display_filename(external_filename)
    ext_hash = compute_sha256_bytes(external_bytes)
    match = ext_hash == evidence.sha256_hash
    now = utcnow()

    message = (
        f"MATCH: '{safe_name}' is bit-for-bit identical to preserved evidence {evidence.evidence_code}."
        if match
        else f"MISMATCH: '{safe_name}' has a different SHA-256 hash than preserved evidence {evidence.evidence_code}. Preserved original remains unchanged."
    )

    record_audit_event(
        db,
        investigator=actor,
        action="External File Comparison",
        outcome="Success" if match else "Warning",
        evidence_code=evidence.evidence_code,
        case_code=evidence.case.case_code,
        details=f"Compared '{safe_name}' ({ext_hash[:16]}...) vs stored ({evidence.sha256_hash[:16]}...): {'MATCH' if match else 'MISMATCH'}.",
    )
    db.commit()

    return {
        "evidence_id": evidence.id,
        "evidence_code": evidence.evidence_code,
        "external_filename": safe_name,
        "external_file_size_bytes": len(external_bytes),
        "stored_sha256": evidence.sha256_hash,
        "external_sha256": ext_hash,
        "match": match,
        "message": message,
        "compared_at": now,
    }


def get_decrypted_evidence_bytes(evidence: Evidence) -> bytes:
    """Decrypts and verifies hash before serving preview bytes."""
    plaintext = _decrypt_to_bytes(evidence)
    if compute_sha256_bytes(plaintext) != evidence.sha256_hash:
        raise DecryptionError("Integrity check failed: decrypted content hash mismatch.")
    return plaintext


def get_evidence_artifacts_dir(evidence: Evidence) -> Path:
    settings = get_settings()
    return settings.resolve_path(settings.artifacts_dir) / evidence.evidence_code


def run_forensic_analysis(
    db: Session,
    evidence: Evidence,
    investigator: str | None = None,
) -> tuple[AnalysisJob, list[Finding]]:
    settings = get_settings()
    actor = investigator or settings.default_investigator_name

    # Step 1: Mandatory integrity verification before analysis
    verify_result = verify_evidence_integrity(db, evidence, investigator=actor)
    if not verify_result["match"]:
        record_audit_event(
            db,
            investigator=actor,
            action="Analysis Blocked",
            outcome="Blocked",
            evidence_code=evidence.evidence_code,
            case_code=evidence.case.case_code,
            details="Forensic analysis blocked due to failed integrity verification.",
            commit=True,
        )
        raise ValueError(
            "Integrity verification failed. Analysis has been blocked to protect evidentiary soundness."
        )

    # Select modular analyzer
    if evidence.evidence_type == "image":
        analyzer = ImageForensicAnalyzer()
    elif evidence.evidence_type == "video":
        analyzer = VideoForensicAnalyzer()
    elif evidence.evidence_type == "document":
        analyzer = DocumentForensicAnalyzer()
    else:
        raise ValueError(f"No analyzer available for evidence type '{evidence.evidence_type}'.")

    job = AnalysisJob(
        job_code=next_job_code(db),
        evidence_id=evidence.id,
        engine_name=analyzer.engine_name,
        status="Running",
        progress_percent=10,
        started_at=utcnow(),
    )
    db.add(job)
    evidence.analysis_status = "Running"
    db.flush()

    record_audit_event(
        db,
        investigator=actor,
        action="Analysis Started",
        outcome="Success",
        evidence_code=evidence.evidence_code,
        case_code=evidence.case.case_code,
        details=f"Started {analyzer.engine_name} (Job {job.job_code}).",
    )
    db.commit()

    # Step 2: Create isolated temporary working copy from decrypted bytes and clean up always
    tmp_dir = settings.resolve_path(settings.temp_dir) / f"run_{uuid.uuid4().hex}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_file = tmp_dir / f"working_copy{evidence.file_extension}"
    artifacts_dir = get_evidence_artifacts_dir(evidence)

    try:
        plaintext = _decrypt_to_bytes(evidence)
        tmp_file.write_bytes(plaintext)

        # Clean previous artifacts directory safely before writing fresh outputs
        if artifacts_dir.exists():
            shutil.rmtree(artifacts_dir, ignore_errors=True)
        artifacts_dir.mkdir(parents=True, exist_ok=True)

        output = analyzer.analyze(
            file_path=tmp_file,
            evidence_code=evidence.evidence_code,
            artifacts_dir=artifacts_dir,
            original_filename=evidence.original_filename,
        )

        # Replace previous rule-based findings for this evidence with fresh analysis run
        # (preserving investigator review workflow cleanly for re-runs)
        existing_findings = db.scalars(select(Finding).where(Finding.evidence_id == evidence.id)).all()
        for f in existing_findings:
            db.delete(f)
        db.flush()

        created_findings: list[Finding] = []
        for draft in output.findings:
            finding = Finding(
                finding_code=next_finding_code(db),
                evidence_id=evidence.id,
                analysis_job_id=job.id,
                analysis_method=draft.analysis_method,
                finding_source_type=draft.finding_source_type,
                category=draft.category,
                observation=draft.observation,
                location=draft.location,
                severity=draft.severity,
                explanation=draft.explanation,
                known_limitations=draft.known_limitations,
                recommended_action=draft.recommended_action,
                review_status="Pending Review",
            )
            db.add(finding)
            db.flush()
            created_findings.append(finding)

        now = utcnow()
        evidence.extracted_metadata = output.metadata
        evidence.analysis_artifacts = output.artifacts
        evidence.analysis_status = "Completed"
        evidence.last_analysed_at = now

        job.status = "Completed"
        job.progress_percent = 100
        job.summary = output.summary
        job.parameters = output.parameters
        job.completed_at = now

        record_audit_event(
            db,
            investigator=actor,
            action="Analysis Completed",
            outcome="Success",
            evidence_code=evidence.evidence_code,
            case_code=evidence.case.case_code,
            details=f"{output.summary} Generated {len(created_findings)} rule-based finding(s).",
        )
        db.commit()
        db.refresh(job)
        return job, created_findings

    except Exception as exc:
        evidence.analysis_status = "Failed"
        job.status = "Failed"
        job.error_message = str(exc)
        job.completed_at = utcnow()
        record_audit_event(
            db,
            investigator=actor,
            action="Analysis Failed",
            outcome="Failed",
            evidence_code=evidence.evidence_code,
            case_code=evidence.case.case_code,
            details=f"Error during forensic analysis: {exc}",
        )
        db.commit()
        raise
    finally:
        # Always securely remove temporary decrypted working copy
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
