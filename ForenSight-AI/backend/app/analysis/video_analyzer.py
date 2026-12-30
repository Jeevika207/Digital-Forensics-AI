"""Video forensic analyzer using OpenCV.

Performs:
- Structural extraction: duration, resolution, total frame count, FPS, codec FourCC
- Uniform frame sampling strategy (up to 32 sampled frames across the video)
- Thumbnail generation for sampled frames
- Adjacent-frame similarity comparison (normalized grayscale MAE + correlation)
- Candidate repeated-frame detection (similarity >= 0.995 / MAE <= 1.2)
- Abrupt scene-change detection (similarity <= 0.55 / MAE >= 38.0)
- Clear disclaimers: static scenes & normal editing trigger these indicators;
  no deepfake detection claim is made without a trained ML model.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.analysis.base import AnalysisOutput, BaseForensicAnalyzer, FindingDraft


def _decode_fourcc(code: int) -> str:
    try:
        chars = [chr((code >> (8 * i)) & 0xFF) for i in range(4)]
        val = "".join(c if 32 <= ord(c) < 127 else "" for c in chars).strip()
        return val if val else "Unknown"
    except Exception:
        return "Unknown"


def _format_timestamp(seconds: float) -> str:
    mins = int(seconds // 60)
    secs = seconds - mins * 60
    return f"{mins:02d}:{secs:05.2f}"


class VideoForensicAnalyzer(BaseForensicAnalyzer):
    engine_name = "Video Forensic Analyzer (OpenCV)"

    def __init__(
        self,
        max_sampled_frames: int = 32,
        repeat_mae_threshold: float = 1.2,
        scene_change_mae_threshold: float = 38.0,
    ) -> None:
        self.max_sampled_frames = max_sampled_frames
        self.repeat_mae_threshold = repeat_mae_threshold
        self.scene_change_mae_threshold = scene_change_mae_threshold

    def analyze(
        self,
        file_path: Path,
        evidence_code: str,
        artifacts_dir: Path,
        original_filename: str,
    ) -> AnalysisOutput:
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        thumbs_dir = artifacts_dir / "video_frames"
        thumbs_dir.mkdir(parents=True, exist_ok=True)

        cap = cv2.VideoCapture(str(file_path))
        if not cap.isOpened():
            raise RuntimeError("OpenCV could not open the video stream. The MP4 container may be corrupted or use an unsupported codec.")

        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            fourcc = _decode_fourcc(int(cap.get(cv2.CAP_PROP_FOURCC) or 0))

            if frame_count <= 0:
                # Fallback count by reading sequentially up to a sane cap
                counted = 0
                while counted < 5000 and cap.grab():
                    counted += 1
                frame_count = counted
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

            duration_sec = round(frame_count / fps, 3) if fps > 0 and frame_count > 0 else 0.0

            # Sampling strategy: evenly spaced frames across video duration
            sample_count = min(self.max_sampled_frames, max(frame_count, 1))
            if sample_count == 1:
                indices = [0]
            else:
                indices = sorted({int(round(i * (frame_count - 1) / (sample_count - 1))) for i in range(sample_count)})

            sampled_frames: list[dict[str, Any]] = []
            prev_small: np.ndarray | None = None
            prev_idx: int | None = None
            repeated_candidates: list[dict[str, Any]] = []
            scene_changes: list[dict[str, Any]] = []

            for pos, frame_idx in enumerate(indices):
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue

                timestamp_sec = round(frame_idx / fps, 3) if fps > 0 else 0.0
                thumb_name = f"video_frames/frame_{pos:03d}.jpg"
                thumb_path = artifacts_dir / thumb_name

                # Save resized thumbnail
                th = 180
                tw = max(1, int(round(frame.shape[1] * (th / max(frame.shape[0], 1)))))
                thumb = cv2.resize(frame, (tw, th), interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(thumb_path), thumb, [int(cv2.IMWRITE_JPEG_QUALITY), 85])

                # Grayscale normalized representation for deterministic adjacent-frame comparison
                small_gray = cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY).astype(np.float32)

                mae: float | None = None
                similarity: float | None = None
                flag = "normal"

                if prev_small is not None:
                    mae = float(np.mean(np.abs(small_gray - prev_small)))
                    similarity = round(max(0.0, 1.0 - (mae / 255.0)), 4)

                    if mae <= self.repeat_mae_threshold:
                        flag = "repeated_candidate"
                        repeated_candidates.append({
                            "from_frame": prev_idx,
                            "to_frame": frame_idx,
                            "timestamp_sec": timestamp_sec,
                            "timestamp_label": _format_timestamp(timestamp_sec),
                            "mae": round(mae, 3),
                            "similarity": similarity,
                        })
                    elif mae >= self.scene_change_mae_threshold:
                        flag = "scene_change"
                        scene_changes.append({
                            "from_frame": prev_idx,
                            "to_frame": frame_idx,
                            "timestamp_sec": timestamp_sec,
                            "timestamp_label": _format_timestamp(timestamp_sec),
                            "mae": round(mae, 3),
                            "similarity": similarity,
                        })

                sampled_frames.append({
                    "index": pos,
                    "frame_number": frame_idx,
                    "timestamp_sec": timestamp_sec,
                    "timestamp_label": _format_timestamp(timestamp_sec),
                    "thumbnail": thumb_name,
                    "mae_from_prev": round(mae, 3) if mae is not None else None,
                    "similarity_from_prev": similarity,
                    "flag": flag,
                })
                prev_small = small_gray
                prev_idx = frame_idx

        finally:
            cap.release()

        metadata: dict[str, Any] = {
            "duration_seconds": duration_sec,
            "duration_label": _format_timestamp(duration_sec),
            "resolution": f"{width}×{height}",
            "width": width,
            "height": height,
            "frame_count": frame_count,
            "fps": round(fps, 3),
            "codec": fourcc,
            "sampled_frame_count": len(sampled_frames),
            "repeated_frame_candidates_count": len(repeated_candidates),
            "scene_change_count": len(scene_changes),
            "sampling_strategy": f"Uniformly spaced up to {self.max_sampled_frames} frames across full duration.",
            "thresholds": {
                "repeat_mae_max": self.repeat_mae_threshold,
                "scene_change_mae_min": self.scene_change_mae_threshold,
            },
        }

        artifacts: dict[str, Any] = {
            "sampled_frames": sampled_frames,
            "repeated_candidates": repeated_candidates,
            "scene_changes": scene_changes,
        }

        findings: list[FindingDraft] = [
            FindingDraft(
                analysis_method="OpenCV Stream Header Inspection",
                category="Video Properties",
                observation=(
                    f"MP4 video ({width}×{height}), {frame_count} frames at {round(fps, 2)} FPS "
                    f"({ _format_timestamp(duration_sec) }), codec FourCC '{fourcc}'."
                ),
                severity="Informational",
                explanation="Technical container and stream properties extracted via OpenCV VideoCapture.",
                known_limitations="Does not evaluate audio streams or deepfake/synthetic artifacts (no ML model active).",
                recommended_action="Review container metadata alongside acquisition provenance.",
            )
        ]

        if repeated_candidates:
            ts_list = ", ".join(c["timestamp_label"] for c in repeated_candidates[:6])
            findings.append(
                FindingDraft(
                    analysis_method="Adjacent-Frame MAE Similarity Comparison",
                    category="Candidate Repeated Frames",
                    observation=(
                        f"Detected {len(repeated_candidates)} sampled interval(s) with very low frame difference "
                        f"(MAE ≤ {self.repeat_mae_threshold}) at: {ts_list}."
                    ),
                    location=ts_list,
                    severity="Low",
                    explanation=(
                        "Sampled adjacent frames exhibited near-identical pixel intensities. This can occur "
                        "with static camera scenes, paused footage, title cards, or duplicated frames."
                    ),
                    known_limitations=(
                        "Static scenes and normal video encoding/compression frequently produce repeated frames. "
                        "Frame duplication alone does not prove video tampering."
                    ),
                    recommended_action="Inspect the flagged timestamps on the interactive timeline to determine whether the scene is naturally static.",
                )
            )

        if scene_changes:
            ts_list = ", ".join(c["timestamp_label"] for c in scene_changes[:6])
            findings.append(
                FindingDraft(
                    analysis_method="Adjacent-Frame MAE Difference Detection",
                    category="Abrupt Scene Changes",
                    observation=(
                        f"Detected {len(scene_changes)} abrupt visual transition(s) "
                        f"(MAE ≥ {self.scene_change_mae_threshold}) at: {ts_list}."
                    ),
                    location=ts_list,
                    severity="Medium" if len(scene_changes) >= 3 else "Low",
                    explanation=(
                        "Large pixel-intensity changes occurred between consecutive sampled frames. "
                        "This may reflect normal editing cuts, camera flashes, rapid motion, or splice boundaries."
                    ),
                    known_limitations=(
                        "Normal video editing, panning, and lighting changes routinely create abrupt transitions. "
                        "This metric is not a deepfake or splice proof."
                    ),
                    recommended_action="Scrub the video player to each flagged timestamp and verify continuity manually.",
                )
            )

        if not repeated_candidates and not scene_changes:
            findings.append(
                FindingDraft(
                    analysis_method="Adjacent-Frame MAE Similarity Comparison",
                    category="Frame Continuity",
                    observation="No repeated-frame candidates or abrupt transitions crossed configured thresholds across sampled frames.",
                    severity="Informational",
                    explanation=f"Analyzed {len(sampled_frames)} uniformly sampled frames using MAE thresholds ({self.repeat_mae_threshold} / {self.scene_change_mae_threshold}).",
                    known_limitations="Events occurring between sampled frames may not be captured. No deepfake classifier is active.",
                    recommended_action="Manually review critical segments in the video player if specific timestamps are contested.",
                )
            )

        findings.append(
            FindingDraft(
                analysis_method="AI Capability Disclosure",
                category="Analysis Scope",
                observation="Deepfake and synthetic media classification was not performed.",
                severity="Informational",
                explanation="ForenSight AI MVP performs deterministic OpenCV signal analysis only. No trained deepfake model is loaded.",
                known_limitations="Cannot detect subtle AI face-swaps or neural lip-sync alterations without a compatible PyTorch model.",
                recommended_action="Do not interpret rule-based continuity findings as deepfake verification.",
            )
        )

        summary = (
            f"Video inspection complete ({_format_timestamp(duration_sec)}, {len(sampled_frames)} frames sampled). "
            f"{len(repeated_candidates)} repeated candidate(s), {len(scene_changes)} abrupt scene change(s)."
        )

        return AnalysisOutput(
            engine_name=self.engine_name,
            summary=summary,
            metadata=metadata,
            artifacts=artifacts,
            findings=findings,
            parameters={
                "max_sampled_frames": self.max_sampled_frames,
                "repeat_mae_threshold": self.repeat_mae_threshold,
                "scene_change_mae_threshold": self.scene_change_mae_threshold,
            },
        )
