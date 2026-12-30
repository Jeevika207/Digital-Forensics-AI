"""Clean professional white forensic PDF report generator using ReportLab."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.entities import AuditEvent, Evidence, Finding, InvestigatorNote, Report, utcnow
from app.security.crypto import compute_sha256_file
from app.services.audit import record_audit_event
from app.services.codes import next_report_code
from app.services.evidence_service import get_evidence_artifacts_dir

DISCLAIMER_TEXT = (
    "Automated findings are investigative indicators and require independent human verification."
)


def _fmt_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.2f} MB"


def _fmt_dt(dt: Any) -> str:
    if not dt:
        return "N/A"
    try:
        return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    except Exception:
        return str(dt)


def _severity_color(sev: str) -> colors.Color:
    mapping = {
        "High": colors.HexColor("#B91C1C"),
        "Medium": colors.HexColor("#B45309"),
        "Low": colors.HexColor("#0369A1"),
        "Informational": colors.HexColor("#475569"),
    }
    return mapping.get(sev, colors.HexColor("#475569"))


def generate_forensic_pdf_report(
    db: Session,
    evidence: Evidence,
    *,
    title: str | None = None,
    investigator_remarks: str | None = None,
    generated_by: str | None = None,
) -> Report:
    settings = get_settings()
    actor = (generated_by or settings.default_investigator_name).strip()
    report_code = next_report_code(db)
    report_title = (title or f"Forensic Investigation Report — {evidence.evidence_code}").strip()
    now = utcnow()

    reports_dir = settings.resolve_path(settings.reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    file_ref = f"{report_code.lower()}_{uuid.uuid4().hex[:8]}.pdf"
    pdf_path = reports_dir / file_ref

    findings = db.scalars(
        select(Finding).where(Finding.evidence_id == evidence.id).order_by(Finding.id.asc())
    ).all()
    notes = db.scalars(
        select(InvestigatorNote).where(InvestigatorNote.evidence_id == evidence.id).order_by(InvestigatorNote.created_at.asc())
    ).all()
    audit_events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.evidence_code == evidence.evidence_code)
        .order_by(AuditEvent.timestamp_utc.asc())
    ).all()

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0F172A")
    accent = colors.HexColor("#0284C7")
    slate = colors.HexColor("#475569")
    border_col = colors.HexColor("#CBD5E1")
    bg_soft = colors.HexColor("#F8FAFC")

    s_brand = ParagraphStyle("Brand", parent=styles["Heading1"], fontSize=18, textColor=navy, spaceAfter=2)
    s_tagline = ParagraphStyle("Tagline", parent=styles["Normal"], fontSize=9, textColor=accent, spaceAfter=8)
    s_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12, textColor=navy, spaceBefore=12, spaceAfter=6)
    s_body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#1E293B"), leading=13)
    s_small = ParagraphStyle("Small", parent=styles["Normal"], fontSize=8, textColor=slate, leading=11)
    s_mono = ParagraphStyle("Mono", parent=styles["Normal"], fontName="Courier", fontSize=7.5, textColor=navy, leading=10)
    s_disc = ParagraphStyle(
        "Disclaimer",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#92400E"),
        leading=12,
    )

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=report_title,
        author=actor,
    )

    story: list[Any] = []

    # Header Branding
    story.append(Paragraph("ForenSight AI", s_brand))
    story.append(Paragraph("Preserve Evidence. Explain Findings. — Digital Forensic Examination Report", s_tagline))
    story.append(HRFlowable(width="100%", thickness=1.5, color=accent, spaceAfter=8))

    # Disclaimer banner
    disc_tbl = Table([[Paragraph(f"<b>IMPORTANT DISCLAIMER:</b> {DISCLAIMER_TEXT}", s_disc)]], colWidths=[7.1 * inch])
    disc_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFBEB")),
        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#F59E0B")),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(disc_tbl)
    story.append(Spacer(1, 10))

    # 1. Case & Report Overview
    story.append(Paragraph("1. Report & Evidence Identification", s_h2))
    summary_rows = [
        ["Report ID", report_code, "Generated UTC", _fmt_dt(now)],
        ["Case Name", f"{evidence.case.name} ({evidence.case.case_code})", "Lead Investigator", actor],
        ["Evidence ID", evidence.evidence_code, "Evidence Type", evidence.evidence_type.upper()],
        ["Original Filename", evidence.original_filename, "File Size", _fmt_bytes(evidence.file_size_bytes)],
        ["Detected MIME", evidence.detected_mime, "Source", evidence.source],
        ["Acquisition UTC", _fmt_dt(evidence.uploaded_at), "Integrity Status", evidence.integrity_status],
        ["Encryption", f"{evidence.encryption_algorithm} (Key {evidence.encryption_key_id})", "Analysis Status", evidence.analysis_status],
    ]
    tbl = Table(summary_rows, colWidths=[1.35 * inch, 2.3 * inch, 1.3 * inch, 2.15 * inch])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), bg_soft),
        ("BACKGROUND", (2, 0), (2, -1), bg_soft),
        ("TEXTCOLOR", (0, 0), (-1, -1), navy),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, border_col),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 6))

    hash_tbl = Table(
        [
            [Paragraph("<b>SHA-256 Acquisition Hash:</b>", s_small), Paragraph(evidence.sha256_hash, s_mono)],
        ],
        colWidths=[1.8 * inch, 5.3 * inch],
    )
    hash_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg_soft),
        ("BOX", (0, 0), (-1, -1), 0.5, border_col),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(hash_tbl)

    if evidence.is_duplicate_in_case:
        story.append(Spacer(1, 4))
        story.append(
            Paragraph(
                f"<i>Duplicate Note:</i> Identical SHA-256 hash also recorded in this case under evidence ID <b>{evidence.duplicate_of_code}</b>.",
                s_small,
            )
        )

    # 2. Extracted Metadata Summary
    story.append(Paragraph("2. Extracted Technical Metadata", s_h2))
    meta = evidence.extracted_metadata or {}
    if meta:
        meta_rows = []
        for k, v in meta.items():
            if k in {"exif", "png_text_chunks", "ela", "thresholds", "fonts"}:
                continue
            meta_rows.append([str(k).replace("_", " ").title(), str(v)[:180]])
        if isinstance(meta.get("ela"), dict):
            for ek, ev in meta["ela"].items():
                meta_rows.append([f"ELA — {ek.replace('_', ' ').title()}", str(ev)[:180]])
        if meta_rows:
            mtbl = Table(meta_rows[:24], colWidths=[2.3 * inch, 4.8 * inch])
            mtbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (0, -1), bg_soft),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, border_col),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(mtbl)
    else:
        story.append(Paragraph("No forensic analysis metadata recorded yet. Run analysis to populate technical properties.", s_body))

    # 3. Supporting Visualizations (Image ELA side-by-side / PDF first page / Video sample)
    artifacts_dir = get_evidence_artifacts_dir(evidence)
    artifacts = evidence.analysis_artifacts or {}
    visual_added = False
    candidate_imgs: list[tuple[str, Path]] = []
    if evidence.evidence_type == "image":
        if artifacts.get("ela_side_by_side"):
            candidate_imgs.append(("Original vs. Error Level Analysis (ELA Heatmap)", artifacts_dir / artifacts["ela_side_by_side"]))
        elif artifacts.get("original_preview"):
            candidate_imgs.append(("Evidence Preview (Normalized)", artifacts_dir / artifacts["original_preview"]))
    elif evidence.evidence_type == "document":
        pages = artifacts.get("pages") or []
        if pages and pages[0].get("preview_image"):
            candidate_imgs.append(("Document Page 1 Preview", artifacts_dir / pages[0]["preview_image"]))
    elif evidence.evidence_type == "video":
        frames = artifacts.get("sampled_frames") or []
        if frames and frames[0].get("thumbnail"):
            candidate_imgs.append(("Sampled Frame #1", artifacts_dir / frames[0]["thumbnail"]))

    for caption, img_path in candidate_imgs:
        if img_path.exists():
            if not visual_added:
                story.append(Paragraph("3. Supporting Forensic Visualizations", s_h2))
                visual_added = True
            try:
                rl_img = RLImage(str(img_path))
                max_w = 6.8 * inch
                max_h = 2.8 * inch
                ratio = min(max_w / rl_img.imageWidth, max_h / rl_img.imageHeight, 1.0)
                rl_img.drawWidth = rl_img.imageWidth * ratio
                rl_img.drawHeight = rl_img.imageHeight * ratio
                story.append(Paragraph(f"<b>{caption}</b>", s_small))
                story.append(Spacer(1, 3))
                story.append(rl_img)
                story.append(Spacer(1, 6))
            except Exception:
                pass

    # 4. Explainable Forensic Findings
    sec_num = 4 if visual_added else 3
    story.append(Paragraph(f"{sec_num}. Rule-Based Forensic Findings", s_h2))
    story.append(
        Paragraph(
            "All findings below were derived deterministically using documented rule-based forensic methods. "
            "No unverified AI confidence scores are included.",
            s_small,
        )
    )
    story.append(Spacer(1, 5))

    if findings:
        for f in findings:
            sev_hex = _severity_color(f.severity).hexval().replace("0x", "#")
            header_p = Paragraph(
                f"<b>{f.finding_code}</b> &nbsp;|&nbsp; <font color='{sev_hex}'><b>{f.severity.upper()}</b></font> "
                f"&nbsp;|&nbsp; {f.category} &nbsp;|&nbsp; <i>Status: {f.review_status}</i>",
                s_body,
            )
            detail_p = Paragraph(
                f"<b>Method:</b> {f.analysis_method}<br/>"
                f"<b>Observation:</b> {f.observation}<br/>"
                f"<b>Explanation:</b> {f.explanation}<br/>"
                f"<b>Known Limitations:</b> {f.known_limitations}<br/>"
                f"<b>Recommended Action:</b> {f.recommended_action}"
                + (f"<br/><b>Location/Timestamp:</b> {f.location}" if f.location else "")
                + (f"<br/><b>Reviewer Note:</b> {f.review_comment}" if f.review_comment else ""),
                s_small,
            )
            ftbl = Table([[header_p], [detail_p]], colWidths=[7.1 * inch])
            ftbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (0, 0), bg_soft),
                ("BOX", (0, 0), (-1, -1), 0.6, border_col),
                ("LINEBELOW", (0, 0), (0, 0), 0.4, border_col),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(ftbl)
            story.append(Spacer(1, 6))
    else:
        story.append(Paragraph("No forensic findings recorded for this evidence item.", s_body))

    # 5. Investigator Remarks & Notes
    sec_num += 1
    story.append(Paragraph(f"{sec_num}. Investigator Remarks & Case Notes", s_h2))
    if investigator_remarks and investigator_remarks.strip():
        story.append(Paragraph(f"<b>Report Remarks:</b> {investigator_remarks.strip()}", s_body))
        story.append(Spacer(1, 4))
    if notes:
        for n in notes:
            story.append(
                Paragraph(
                    f"<b>[{_fmt_dt(n.created_at)}] {n.investigator_name}:</b> {n.content}",
                    s_small,
                )
            )
            story.append(Spacer(1, 2))
    elif not (investigator_remarks and investigator_remarks.strip()):
        story.append(Paragraph("No investigator notes recorded.", s_small))

    # 6. Chain-of-Custody History
    sec_num += 1
    story.append(Paragraph(f"{sec_num}. Chain-of-Custody Audit History", s_h2))
    if audit_events:
        rows = [["Event ID", "UTC Timestamp", "Action", "Outcome", "Investigator"]]
        for ev in audit_events:
            rows.append([ev.event_code, _fmt_dt(ev.timestamp_utc), ev.action, ev.outcome, ev.investigator])
        atbl = Table(rows, colWidths=[0.9 * inch, 1.65 * inch, 1.85 * inch, 0.85 * inch, 1.85 * inch], repeatRows=1)
        atbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("GRID", (0, 0), (-1, -1), 0.4, border_col),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, bg_soft]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(atbl)
    else:
        story.append(Paragraph("No audit events found for this evidence.", s_small))

    # 7. Analysis Limitations Footer
    sec_num += 1
    story.append(Paragraph(f"{sec_num}. Analysis Limitations & Verification Notice", s_h2))
    story.append(
        Paragraph(
            "ForenSight AI MVP relies exclusively on deterministic, rule-based forensic checks (Pillow, NumPy, OpenCV, "
            "and PyMuPDF). No trained machine learning or deepfake detection model is active in this release. "
            "Error Level Analysis, metadata inspection, frame similarity thresholds, and PDF structure checks can produce "
            "both false positives and false negatives depending on compression history and normal editing workflows. "
            f"<b>{DISCLAIMER_TEXT}</b>",
            s_small,
        )
    )

    doc.build(story)

    file_size = pdf_path.stat().st_size
    pdf_hash = compute_sha256_file(pdf_path)

    report = Report(
        report_code=report_code,
        evidence_id=evidence.id,
        title=report_title,
        generated_by=actor,
        file_ref=file_ref,
        file_size_bytes=file_size,
        sha256_hash=pdf_hash,
        investigator_remarks=investigator_remarks.strip() if investigator_remarks else None,
        generated_at=now,
    )
    db.add(report)
    db.flush()

    record_audit_event(
        db,
        investigator=actor,
        action="Report Generated",
        outcome="Success",
        evidence_code=evidence.evidence_code,
        case_code=evidence.case.case_code,
        details=f"Generated PDF report {report_code} ({_fmt_bytes(file_size)}, SHA-256: {pdf_hash[:16]}...).",
    )
    db.commit()
    db.refresh(report)
    return report
