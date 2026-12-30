"""Document forensic analyzer using PyMuPDF (fitz).

Extracts:
- PDF metadata (title, author, subject, keywords, creator, producer, creationDate, modDate)
- Page count, embedded images count, embedded object references (annotations/links/forms/JS)
- Extractable text per page (with scanned-document OCR-required indicator)
- Font inventory & variation indicators
- Date inconsistency checks
- Renders high-clarity PNG page previews for the Analysis Workspace
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from app.analysis.base import AnalysisOutput, BaseForensicAnalyzer, FindingDraft


def _parse_pdf_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    m = re.match(r"D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?", raw.strip())
    if not m:
        return None
    year = int(m.group(1))
    month = int(m.group(2) or 1)
    day = int(m.group(3) or 1)
    hour = int(m.group(4) or 0)
    minute = int(m.group(5) or 0)
    second = int(m.group(6) or 0)
    try:
        return datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


def _format_pdf_date(raw: str | None) -> str | None:
    if not raw:
        return None
    dt = _parse_pdf_date(raw)
    if dt:
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    return raw


class DocumentForensicAnalyzer(BaseForensicAnalyzer):
    engine_name = "Document Forensic Analyzer (PyMuPDF)"

    def __init__(self, max_preview_pages: int = 12) -> None:
        self.max_preview_pages = max_preview_pages

    def analyze(
        self,
        file_path: Path,
        evidence_code: str,
        artifacts_dir: Path,
        original_filename: str,
    ) -> AnalysisOutput:
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        pages_dir = artifacts_dir / "pdf_pages"
        pages_dir.mkdir(parents=True, exist_ok=True)

        findings: list[FindingDraft] = []
        pages_info: list[dict[str, Any]] = []
        all_fonts: set[str] = set()
        total_images = 0
        total_text_chars = 0
        annotation_count = 0
        link_count = 0
        widget_count = 0
        has_javascript_hint = False

        with fitz.open(str(file_path)) as doc:
            meta_raw = doc.metadata or {}
            page_count = doc.page_count
            is_encrypted_pdf = bool(doc.is_encrypted)

            # Check PDF trailer/xref for embedded files & JS keywords safely
            embedded_files_count = doc.embfile_count()
            try:
                for xref in range(1, min(doc.xref_length(), 500)):
                    obj_str = doc.xref_object(xref, compressed=True) or ""
                    if "/JavaScript" in obj_str or "/JS " in obj_str or "/OpenAction" in obj_str:
                        has_javascript_hint = True
                        break
            except Exception:
                pass

            for idx in range(page_count):
                page = doc[idx]
                page_text = page.get_text("text") or ""
                total_text_chars += len(page_text.strip())

                images = page.get_images(full=True)
                total_images += len(images)

                fonts_on_page = set()
                for f in page.get_fonts(full=True):
                    if len(f) >= 4 and f[3]:
                        font_name = str(f[3]).split("+", 1)[-1]
                        fonts_on_page.add(font_name)
                        all_fonts.add(font_name)

                annots = list(page.annots() or [])
                annotation_count += len(annots)
                links = page.get_links() or []
                link_count += len(links)
                widgets = list(page.widgets() or [])
                widget_count += len(widgets)

                preview_rel = None
                if idx < self.max_preview_pages:
                    pix = page.get_pixmap(dpi=130, alpha=False)
                    preview_rel = f"pdf_pages/page_{idx + 1:03d}.png"
                    pix.save(str(artifacts_dir / preview_rel))

                pages_info.append({
                    "page_number": idx + 1,
                    "width": round(page.rect.width, 1),
                    "height": round(page.rect.height, 1),
                    "text_length": len(page_text.strip()),
                    "text_preview": page_text[:8000],
                    "image_count": len(images),
                    "fonts": sorted(fonts_on_page),
                    "annotation_count": len(annots),
                    "link_count": len(links),
                    "preview_image": preview_rel,
                })

        title = meta_raw.get("title") or None
        author = meta_raw.get("author") or None
        subject = meta_raw.get("subject") or None
        creator = meta_raw.get("creator") or None
        producer = meta_raw.get("producer") or None
        creation_raw = meta_raw.get("creationDate") or None
        mod_raw = meta_raw.get("modDate") or None
        creation_dt = _parse_pdf_date(creation_raw)
        mod_dt = _parse_pdf_date(mod_raw)

        is_likely_scanned = total_text_chars == 0 and total_images > 0

        metadata: dict[str, Any] = {
            "title": title,
            "author": author,
            "subject": subject,
            "creator": creator,
            "producer": producer,
            "creation_date": _format_pdf_date(creation_raw),
            "modification_date": _format_pdf_date(mod_raw),
            "creation_date_raw": creation_raw,
            "modification_date_raw": mod_raw,
            "page_count": page_count,
            "is_encrypted": is_encrypted_pdf,
            "total_text_chars": total_text_chars,
            "embedded_image_count": total_images,
            "embedded_files_count": embedded_files_count,
            "unique_font_count": len(all_fonts),
            "fonts": sorted(all_fonts),
            "annotation_count": annotation_count,
            "link_count": link_count,
            "form_widget_count": widget_count,
            "has_javascript_or_openaction": has_javascript_hint,
            "ocr_required": is_likely_scanned,
        }

        artifacts: dict[str, Any] = {
            "pages": pages_info,
        }

        # Baseline finding
        findings.append(
            FindingDraft(
                analysis_method="PyMuPDF Structure Extraction",
                category="Document Properties",
                observation=(
                    f"PDF with {page_count} page(s), {total_images} embedded image(s), "
                    f"{len(all_fonts)} unique font(s), {total_text_chars} extractable character(s)."
                ),
                severity="Informational",
                explanation="Structural metadata and object counts extracted from the verified PDF working copy.",
                known_limitations="PDF metadata fields can be altered or stripped using standard PDF editors.",
                recommended_action="Compare producer/creator details against the expected issuing system.",
            )
        )

        # Scanned PDF / OCR required
        if is_likely_scanned:
            findings.append(
                FindingDraft(
                    analysis_method="Text Extractability Check",
                    category="OCR Required",
                    observation="No extractable text layer was detected despite embedded images being present. This PDF appears to be scanned or image-based.",
                    severity="Low",
                    explanation="Because characters are stored as raster images rather than text objects, automated text extraction returned empty content.",
                    known_limitations="ForenSight AI MVP does not run OCR locally. Scanned documents require manual review or an OCR engine.",
                    recommended_action="Run a verified local OCR tool on a working copy if text inspection is required.",
                )
            )

        # Date inconsistency check
        if creation_dt and mod_dt:
            if mod_dt < creation_dt:
                findings.append(
                    FindingDraft(
                        analysis_method="PDF Timestamp Consistency Check",
                        category="Date Inconsistency",
                        observation=(
                            f"Modification date ({_format_pdf_date(mod_raw)}) precedes creation date "
                            f"({_format_pdf_date(creation_raw)})."
                        ),
                        severity="Medium",
                        explanation="A modification timestamp earlier than the creation timestamp indicates a metadata anomaly, clock mismatch, or manual metadata editing.",
                        known_limitations="Timezone differences or misconfigured system clocks can also produce inverted timestamps.",
                        recommended_action="Inspect document history and confirm originating system clock settings.",
                    )
                )
            elif abs((mod_dt - creation_dt).total_seconds()) > 60:
                findings.append(
                    FindingDraft(
                        analysis_method="PDF Timestamp Consistency Check",
                        category="Date Difference",
                        observation=(
                            f"Document was modified after creation (Created: {_format_pdf_date(creation_raw)}, "
                            f"Modified: {_format_pdf_date(mod_raw)})."
                        ),
                        severity="Low",
                        explanation="The PDF header indicates it was saved or edited at a later time than initial creation.",
                        known_limitations="Normal editing, form filling, signing, or printing to PDF commonly updates modDate and does not prove forgery.",
                        recommended_action="Evaluate whether post-creation modification aligns with expected document handling.",
                    )
                )

        # Font variation indicator
        if len(all_fonts) >= 6:
            findings.append(
                FindingDraft(
                    analysis_method="PDF Font Inventory Check",
                    category="Font Variation",
                    observation=f"Document uses {len(all_fonts)} distinct fonts: {', '.join(sorted(all_fonts)[:8])}.",
                    severity="Low",
                    explanation="An unusually large number of fonts can occasionally appear when text from another source is inserted into an existing document.",
                    known_limitations="Designed reports, brochures, invoices, and academic papers legitimately combine many font weights and families. This is not proof of forgery.",
                    recommended_action="Inspect rendered pages to check whether font changes correlate with altered numbers, dates, or names.",
                )
            )

        # Active/Embedded object indicators
        if has_javascript_hint:
            findings.append(
                FindingDraft(
                    analysis_method="PDF Object Dictionary Scan",
                    category="Active Content Indicator",
                    observation="Embedded /JavaScript, /JS, or /OpenAction dictionary key detected in PDF object stream.",
                    severity="High",
                    explanation="PDF files containing JavaScript or automatic open actions can execute code or redirect behavior inside certain viewers.",
                    known_limitations="Some legitimate enterprise forms include benign JavaScript for validation.",
                    recommended_action="Treat the file as potentially active content; open only in a sandboxed viewer without scripting enabled.",
                )
            )

        if embedded_files_count > 0:
            findings.append(
                FindingDraft(
                    analysis_method="PDF Embedded File Check",
                    category="Embedded Objects",
                    observation=f"PDF contains {embedded_files_count} embedded file attachment(s).",
                    severity="Medium",
                    explanation="Embedded attachments inside a PDF can carry supplementary documents or unexpected payloads.",
                    known_limitations="Portfolio PDFs and official invoices (e.g., XML receipts) legitimately embed files.",
                    recommended_action="Extract and inspect attachments only in an isolated forensic environment.",
                )
            )

        summary = (
            f"PDF inspection complete ({page_count} page(s), {total_images} image(s), {len(all_fonts)} font(s)). "
            + ("Scanned PDF — OCR required." if is_likely_scanned else f"{total_text_chars} characters extracted.")
        )

        return AnalysisOutput(
            engine_name=self.engine_name,
            summary=summary,
            metadata=metadata,
            artifacts=artifacts,
            findings=findings,
            parameters={"max_preview_pages": self.max_preview_pages},
        )
