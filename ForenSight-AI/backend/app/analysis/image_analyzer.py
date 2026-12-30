"""Image forensic analyzer using Pillow, NumPy, and OpenCV.

Performs:
- Structural inspection (dimensions, format, color mode, bit depth, file entropy)
- EXIF metadata extraction (camera make/model, timestamps, editing software, GPS presence)
- Real JPEG Error Level Analysis (ELA) at configurable JPEG quality & amplification scale
- Generates original preview, recompressed comparison, ELA heatmap/visualization, and side-by-side image
- Explains limitations clearly for both JPEG and PNG inputs
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import ExifTags, Image, ImageChops, ImageEnhance

from app.analysis.base import AnalysisOutput, BaseForensicAnalyzer, FindingDraft

EDITING_SOFTWARE_HINTS = (
    "photoshop", "gimp", "lightroom", "canva", "affinity", "pixlr",
    "paint.net", "snapseed", "illustrator", "corel", "inkscape",
    "figma", "picsart", "photopea", "adobe", "darktable",
)


def _safe_str(val: Any) -> str:
    if isinstance(val, bytes):
        try:
            return val.decode("utf-8", errors="replace").strip("\x00 ")
        except Exception:
            return repr(val)[:120]
    return str(val).strip("\x00 ")


def _extract_exif(img: Image.Image) -> dict[str, Any]:
    exif_dict: dict[str, Any] = {}
    try:
        raw_exif = img.getexif()
        if not raw_exif:
            return exif_dict
        for tag_id, value in raw_exif.items():
            tag_name = ExifTags.TAGS.get(tag_id, f"Tag_{tag_id}")
            if isinstance(value, (bytes, bytearray)) and len(value) > 128:
                exif_dict[tag_name] = f"<binary {len(value)} bytes>"
            elif tag_name == "GPSInfo":
                exif_dict["GPSInfoPresent"] = True
            else:
                exif_dict[tag_name] = _safe_str(value)[:240]
        # Sub-IFD ExifOffset (common camera tags like DateTimeOriginal)
        if 34665 in raw_exif:
            try:
                sub = raw_exif.get_ifd(34665)
                for sub_id, sub_val in sub.items():
                    sub_name = ExifTags.TAGS.get(sub_id, f"ExifTag_{sub_id}")
                    if isinstance(sub_val, (bytes, bytearray)) and len(sub_val) > 64:
                        continue
                    exif_dict[sub_name] = _safe_str(sub_val)[:240]
            except Exception:
                pass
    except Exception:
        return exif_dict
    return exif_dict


def _compute_entropy(file_bytes: bytes) -> float:
    if not file_bytes:
        return 0.0
    counts = np.bincount(np.frombuffer(file_bytes, dtype=np.uint8), minlength=256)
    probs = counts[counts > 0] / len(file_bytes)
    return float(-np.sum(probs * np.log2(probs)))


class ImageForensicAnalyzer(BaseForensicAnalyzer):
    engine_name = "Image Forensic Analyzer (Pillow + NumPy + OpenCV)"

    def __init__(self, ela_quality: int = 90, ela_scale: int = 18) -> None:
        self.ela_quality = ela_quality
        self.ela_scale = ela_scale

    def analyze(
        self,
        file_path: Path,
        evidence_code: str,
        artifacts_dir: Path,
        original_filename: str,
    ) -> AnalysisOutput:
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        raw_bytes = file_path.read_bytes()
        entropy = round(_compute_entropy(raw_bytes), 4)

        findings: list[FindingDraft] = []
        artifacts: dict[str, Any] = {}

        with Image.open(file_path) as img:
            img_format = (img.format or "UNKNOWN").upper()
            width, height = img.size
            color_mode = img.mode
            exif = _extract_exif(img)
            rgb_img = img.convert("RGB")

            camera_make = exif.get("Make")
            camera_model = exif.get("Model")
            creation_time = exif.get("DateTimeOriginal") or exif.get("DateTimeDigitized") or exif.get("DateTime")
            modified_time = exif.get("DateTime")
            software = exif.get("Software")
            has_gps = bool(exif.get("GPSInfoPresent") or exif.get("GPSInfo"))

            # Always save a normalized original preview PNG/JPG for reliable browser viewing
            orig_preview_name = "image_original_preview.jpg"
            preview_copy = rgb_img.copy()
            preview_copy.thumbnail((1400, 1400))
            preview_copy.save(artifacts_dir / orig_preview_name, format="JPEG", quality=92)
            artifacts["original_preview"] = orig_preview_name

            metadata: dict[str, Any] = {
                "format": img_format,
                "width": width,
                "height": height,
                "megapixels": round((width * height) / 1_000_000, 2),
                "color_mode": color_mode,
                "byte_entropy": entropy,
                "camera_make": camera_make,
                "camera_model": camera_model,
                "creation_timestamp": creation_time,
                "modification_timestamp": modified_time,
                "editing_software": software,
                "has_gps_metadata": has_gps,
                "exif_tag_count": len(exif),
                "exif": exif,
            }

            # Finding: Image Properties
            findings.append(
                FindingDraft(
                    analysis_method="Pillow Image Header Inspection",
                    category="Image Properties",
                    observation=f"{img_format} image, {width}×{height} px ({color_mode} mode), entropy {entropy} bits/byte.",
                    severity="Informational",
                    explanation="Baseline structural parameters extracted directly from the verified working copy.",
                    known_limitations="Dimensions and color mode alone do not indicate authenticity or manipulation.",
                    recommended_action="Record properties alongside hash verification in the case file.",
                )
            )

            # Finding: EXIF Metadata inspection
            if len(exif) == 0:
                findings.append(
                    FindingDraft(
                        analysis_method="EXIF Metadata Extraction",
                        category="Metadata Presence",
                        observation="No EXIF metadata tags were found in the image file.",
                        severity="Low",
                        explanation=(
                            "Camera-original images frequently contain EXIF fields such as make, model, "
                            "and capture timestamp. Absence can occur when images are exported from editing "
                            "software, downloaded from messaging/social platforms, or captured as screenshots."
                        ),
                        known_limitations=(
                            "Missing EXIF metadata is extremely common in legitimate web images and screenshots "
                            "and cannot be treated as proof of tampering."
                        ),
                        recommended_action="Corroborate provenance using the acquisition source and chain of custody.",
                    )
                )
            else:
                camera_desc = " ".join(p for p in (camera_make, camera_model) if p) or "Not specified"
                findings.append(
                    FindingDraft(
                        analysis_method="EXIF Metadata Extraction",
                        category="Metadata Inspection",
                        observation=(
                            f"Found {len(exif)} EXIF tag(s). Camera: {camera_desc}. "
                            f"Capture timestamp: {creation_time or 'Not present'}."
                        ),
                        severity="Informational",
                        explanation="Embedded EXIF metadata provides contextual information written by the capture device or software.",
                        known_limitations="EXIF metadata can be easily modified, stripped, or fabricated using standard utilities.",
                        recommended_action="Verify metadata consistency against external corroborating evidence.",
                    )
                )

            # Finding: Editing software hint
            if software:
                sw_lower = software.lower()
                is_editor = any(hint in sw_lower for hint in EDITING_SOFTWARE_HINTS)
                findings.append(
                    FindingDraft(
                        analysis_method="EXIF Software Field Rule Check",
                        category="Software Attribution",
                        observation=f"Software metadata reports: '{software}'.",
                        severity="Medium" if is_editor else "Informational",
                        explanation=(
                            "The embedded Software tag references a known image editing or graphics tool. "
                            "This indicates the file may have been resaved or post-processed after capture."
                            if is_editor
                            else "The Software tag identifies the firmware or application that saved the image."
                        ),
                        known_limitations=(
                            "Post-processing may include benign actions such as resizing, cropping, color correction, "
                            "or format conversion. It does not prove deceptive alteration."
                        ),
                        recommended_action=(
                            "Inspect Error Level Analysis (if JPEG) and compare with original source device if available."
                            if is_editor
                            else "No immediate action required; retain as contextual metadata."
                        ),
                    )
                )

            if creation_time and modified_time and creation_time != modified_time:
                findings.append(
                    FindingDraft(
                        analysis_method="EXIF Timestamp Consistency Check",
                        category="Metadata Inconsistency",
                        observation=f"Original capture timestamp ('{creation_time}') differs from file timestamp ('{modified_time}').",
                        severity="Low",
                        explanation="A difference between DateTimeOriginal and DateTime suggests the image was modified or resaved after capture.",
                        known_limitations="Clock drift, timezone adjustments, or benign rotation/export can cause timestamp differences.",
                        recommended_action="Verify device clock settings and cross-reference with submission timeline.",
                    )
                )

            # JPEG Error Level Analysis (ELA)
            if img_format == "JPEG":
                ela_metrics = self._run_jpeg_ela(rgb_img, artifacts_dir)
                metadata["ela"] = ela_metrics
                artifacts["ela_recompressed"] = "ela_recompressed.jpg"
                artifacts["ela_visualization"] = "ela_visualization.png"
                artifacts["ela_side_by_side"] = "ela_side_by_side.jpg"

                mean_err = ela_metrics["mean_error"]
                max_err = ela_metrics["max_error"]
                high_pct = ela_metrics["high_difference_percent"]
                std_err = ela_metrics["std_error"]
                uniformity_ratio = ela_metrics["block_variance_ratio"]

                if high_pct >= 2.5 or uniformity_ratio >= 3.2:
                    severity = "Medium"
                    obs = (
                        f"Localized compression error differences detected (mean={mean_err}, std={std_err}, "
                        f"high-diff pixels={high_pct}%, max block ratio={uniformity_ratio}x)."
                    )
                    expl = (
                        "Some regions have different compression characteristics compared to the rest of the image. "
                        "This may result from editing, splicing, recompression, or normal image processing such as "
                        "sharp edges, text overlays, or high-contrast textures."
                    )
                    rec = "Manually inspect highlighted ELA regions in the side-by-side comparison and corroborate with source provenance."
                elif high_pct >= 0.8 or std_err >= 4.0:
                    severity = "Low"
                    obs = (
                        f"Moderate compression variance observed across image regions (mean={mean_err}, "
                        f"std={std_err}, high-diff pixels={high_pct}%)."
                    )
                    expl = (
                        "Some localized error-level variation exists. High-frequency detail, edges, or a prior "
                        "JPEG save cycle commonly produce moderate ELA contrast."
                    )
                    rec = "Review the ELA map visually; no strong localized anomaly indicator was triggered by the threshold rule."
                else:
                    severity = "Informational"
                    obs = (
                        f"Uniform JPEG error distribution observed (mean={mean_err}, std={std_err}, "
                        f"high-diff pixels={high_pct}%)."
                    )
                    expl = "Compression error levels appear relatively consistent across the image at quality level 90."
                    rec = "Uniform ELA does not guarantee authenticity, especially after repeated social-media recompression."

                findings.append(
                    FindingDraft(
                        analysis_method=f"JPEG Error Level Analysis (Q={self.ela_quality}, scale={self.ela_scale}x)",
                        category="Compression Consistency",
                        observation=obs,
                        severity=severity,
                        explanation=expl,
                        known_limitations=(
                            "ELA cannot independently prove image manipulation. Multiple recompressions, "
                            "high-contrast edges, graphics, screenshots, and camera noise reduction all alter error levels."
                        ),
                        recommended_action=rec,
                    )
                )
                summary = f"JPEG inspection complete ({width}×{height}). ELA mean error {mean_err}, {high_pct}% elevated-difference pixels."
            else:
                # PNG or non-JPEG: explicitly explain why JPEG-based ELA is not applicable
                metadata["ela"] = {
                    "supported": False,
                    "reason": (
                        f"JPEG-based Error Level Analysis is not applicable to lossless {img_format} files "
                        "because PNG does not use lossy DCT block quantization."
                    ),
                }
                findings.append(
                    FindingDraft(
                        analysis_method="Format Applicability Check",
                        category="ELA Limitation",
                        observation=f"JPEG Error Level Analysis was skipped because this evidence is lossless {img_format}.",
                        severity="Informational",
                        explanation=(
                            "Error Level Analysis measures differences in lossy JPEG DCT quantization error. "
                            "PNG files use lossless DEFLATE compression, so resaving a PNG as JPEG produces "
                            "misleading edge artifacts unrelated to tampering."
                        ),
                        known_limitations="Metadata and lossless pixel structure checks alone cannot detect all PNG manipulations.",
                        recommended_action="Examine PNG metadata chunks, color profile, dimensions, and acquisition provenance.",
                    )
                )
                # Inspect PNG text chunks (e.g., Software, Author, Description)
                png_info = {k: _safe_str(v)[:200] for k, v in (img.info or {}).items() if isinstance(v, (str, bytes))}
                if png_info:
                    metadata["png_text_chunks"] = png_info
                    findings.append(
                        FindingDraft(
                            analysis_method="PNG Chunk Metadata Inspection",
                            category="Metadata Inspection",
                            observation=f"Extracted {len(png_info)} PNG text metadata field(s): {', '.join(list(png_info.keys())[:6])}.",
                            severity="Informational",
                            explanation="PNG files store ancillary text chunks (tEXt/iTXt/zTXt) that may identify authoring software or export settings.",
                            known_limitations="PNG text chunks are optional and trivially editable.",
                            recommended_action="Review reported fields for consistency with the documented evidence source.",
                        )
                    )
                summary = f"{img_format} inspection complete ({width}×{height}). Lossless format — JPEG ELA skipped with explanation."

        return AnalysisOutput(
            engine_name=self.engine_name,
            summary=summary,
            metadata=metadata,
            artifacts=artifacts,
            findings=findings,
            parameters={"ela_quality": self.ela_quality, "ela_scale": self.ela_scale},
        )

    def _run_jpeg_ela(self, rgb_img: Image.Image, artifacts_dir: Path) -> dict[str, Any]:
        # Recompress at known quality in memory
        buf = io.BytesIO()
        rgb_img.save(buf, format="JPEG", quality=self.ela_quality)
        buf.seek(0)
        recompressed = Image.open(buf).convert("RGB")

        # Raw pixel difference
        diff = ImageChops.difference(rgb_img, recompressed)
        diff_arr = np.asarray(diff, dtype=np.float32)
        gray_diff = np.mean(diff_arr, axis=2)

        mean_err = float(np.mean(gray_diff))
        std_err = float(np.std(gray_diff))
        max_err = float(np.max(gray_diff))
        p99 = float(np.percentile(gray_diff, 99))

        # Threshold: pixels whose error exceeds mean + 3*std and a minimum noise floor of 8.0
        threshold = max(8.0, mean_err + 3.0 * std_err)
        high_diff_pct = float(np.mean(gray_diff >= threshold) * 100.0)

        # Compute 8x8 macro-grid mean variance ratio to spot localized regions
        h, w = gray_diff.shape
        gh, gw = max(1, h // 8), max(1, w // 8)
        block_means = []
        for r in range(8):
            for c in range(8):
                patch = gray_diff[r * gh : (r + 1) * gh if r < 7 else h, c * gw : (c + 1) * gw if c < 7 else w]
                if patch.size > 0:
                    block_means.append(float(np.mean(patch)))
        global_median = float(np.median(block_means)) if block_means else 0.0
        max_block = float(np.max(block_means)) if block_means else 0.0
        block_variance_ratio = round(max_block / max(global_median, 0.5), 2)

        # Enhanced ELA image + colormap heatmap for clear visual inspection
        scaled = np.clip(gray_diff * self.ela_scale, 0, 255).astype(np.uint8)
        heatmap_bgr = cv2.applyColorMap(scaled, cv2.COLORMAP_INFERNO)
        ela_vis_rgb = cv2.cvtColor(heatmap_bgr, cv2.COLOR_BGR2RGB)
        ela_vis_img = Image.fromarray(ela_vis_rgb)

        # Save artifacts (resized consistently for web display)
        max_dim = 1200
        orig_disp = rgb_img.copy()
        orig_disp.thumbnail((max_dim, max_dim))
        recomp_disp = recompressed.copy()
        recomp_disp.thumbnail((max_dim, max_dim))
        ela_disp = ela_vis_img.copy()
        ela_disp.thumbnail((max_dim, max_dim))

        recomp_disp.save(artifacts_dir / "ela_recompressed.jpg", format="JPEG", quality=92)
        ela_disp.save(artifacts_dir / "ela_visualization.png", format="PNG")

        # Side-by-side comparison (Original | ELA Heatmap)
        ow, oh = orig_disp.size
        sbs = Image.new("RGB", (ow * 2 + 8, oh), (17, 27, 43))
        sbs.paste(orig_disp, (0, 0))
        sbs.paste(ela_disp.resize((ow, oh)), (ow + 8, 0))
        sbs.save(artifacts_dir / "ela_side_by_side.jpg", format="JPEG", quality=90)

        # Also save a subtle brightness-boosted raw ELA diff if needed
        _ = ImageEnhance.Brightness(diff).enhance(1.0)

        return {
            "supported": True,
            "quality": self.ela_quality,
            "scale": self.ela_scale,
            "mean_error": round(mean_err, 3),
            "std_error": round(std_err, 3),
            "max_error": round(max_err, 3),
            "p99_error": round(p99, 3),
            "high_diff_threshold": round(threshold, 2),
            "high_difference_percent": round(high_diff_pct, 3),
            "block_variance_ratio": block_variance_ratio,
        }
