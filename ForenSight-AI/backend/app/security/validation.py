"""File signature (magic bytes) validation and safe filename handling."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DetectedFileInfo:
    extension: str
    mime_type: str
    evidence_type: str  # image | video | document


ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".mp4", ".pdf"}


def sanitize_display_filename(filename: str | None) -> str:
    """Strips directory paths and unsafe characters while keeping readability."""
    if not filename:
        return "unnamed_evidence"
    name = Path(filename.replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]+", "", name).strip()
    return name[:255] if name else "unnamed_evidence"


def generate_storage_ref(prefix: str = "ev") -> str:
    """Never uses user-provided filenames as storage paths."""
    return f"{prefix}_{uuid.uuid4().hex}.enc"


def detect_file_type_by_signature(header: bytes, original_filename: str) -> DetectedFileInfo | None:
    """Validates actual file magic bytes against supported forensic evidence types."""
    ext = Path(original_filename).suffix.lower()

    # JPEG: FF D8 FF
    if len(header) >= 3 and header[:3] == b"\xff\xd8\xff":
        normalized_ext = ".jpeg" if ext == ".jpeg" else ".jpg"
        return DetectedFileInfo(extension=normalized_ext, mime_type="image/jpeg", evidence_type="image")

    # PNG: 89 50 4E 47 0D 0A 1A 0A
    if len(header) >= 8 and header[:8] == b"\x89PNG\r\n\x1a\n":
        return DetectedFileInfo(extension=".png", mime_type="image/png", evidence_type="image")

    # PDF: %PDF-
    if len(header) >= 5 and header[:5] == b"%PDF-":
        return DetectedFileInfo(extension=".pdf", mime_type="application/pdf", evidence_type="document")

    # MP4 / ISO BMFF: bytes 4..8 == b"ftyp"
    if len(header) >= 12 and header[4:8] == b"ftyp":
        brand = header[8:12]
        mp4_brands = {
            b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"dash", b"M4V ", b"M4A ", b"MSNV", b"qt  ", b"3gp4", b"3gp5",
        }
        if brand in mp4_brands or ext == ".mp4":
            return DetectedFileInfo(extension=".mp4", mime_type="video/mp4", evidence_type="video")

    return None


def validate_upload_file(header: bytes, original_filename: str, file_size: int, max_bytes: int) -> DetectedFileInfo:
    if file_size <= 0:
        raise ValueError("Uploaded file is empty (0 bytes).")
    if file_size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"File exceeds the maximum allowed size of {max_mb} MB.")

    ext = Path(original_filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file extension '{ext or '(none)'}'. "
            "Supported formats are: JPG, JPEG, PNG, MP4, and PDF."
        )

    detected = detect_file_type_by_signature(header, original_filename)
    if detected is None:
        raise ValueError(
            f"File signature does not match any supported format (JPG, JPEG, PNG, MP4, PDF). "
            f"The file '{original_filename}' may be disguised or corrupted."
        )

    # Reject mismatched extension vs actual signature category
    if ext in {".jpg", ".jpeg"} and detected.mime_type != "image/jpeg":
        raise ValueError("Extension indicates JPEG, but file signature does not match JPEG.")
    if ext == ".png" and detected.mime_type != "image/png":
        raise ValueError("Extension indicates PNG, but file signature does not match PNG.")
    if ext == ".mp4" and detected.mime_type != "video/mp4":
        raise ValueError("Extension indicates MP4, but file signature does not match MP4.")
    if ext == ".pdf" and detected.mime_type != "application/pdf":
        raise ValueError("Extension indicates PDF, but file signature does not match PDF.")

    return detected
