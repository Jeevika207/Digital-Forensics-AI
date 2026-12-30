"""Modular forensic analysis interfaces and future AI plugin contract.

All currently enabled analyzers are transparent, deterministic, rule-based
forensic methods. No fake AI confidence scores are generated.

Future research integration (e.g., PyTorch classifiers, Grad-CAM++ saliency maps)
should implement `ForensicAIModelAdapter` and be registered in the analysis runner.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class FindingDraft:
    analysis_method: str
    category: str
    observation: str
    severity: str  # Informational | Low | Medium | High
    explanation: str
    known_limitations: str
    recommended_action: str
    location: str | None = None
    finding_source_type: str = "Rule-Based Forensic Analysis"


@dataclass
class AnalysisOutput:
    engine_name: str
    summary: str
    metadata: dict[str, Any] = field(default_factory=dict)
    artifacts: dict[str, Any] = field(default_factory=dict)
    findings: list[FindingDraft] = field(default_factory=list)
    parameters: dict[str, Any] = field(default_factory=dict)


class BaseForensicAnalyzer(ABC):
    """Base contract for deterministic forensic evidence analyzers."""

    engine_name: str

    @abstractmethod
    def analyze(
        self,
        file_path: Path,
        evidence_code: str,
        artifacts_dir: Path,
        original_filename: str,
    ) -> AnalysisOutput:
        raise NotImplementedError


class ForensicAIModelAdapter(ABC):
    """Extension point for future trained AI models (PyTorch / Grad-CAM++)."""

    model_name: str
    model_version: str

    @abstractmethod
    def is_available(self) -> bool:
        """Returns True only when real trained weights are loaded locally."""
        raise NotImplementedError

    @abstractmethod
    def predict(self, file_path: Path, evidence_code: str, artifacts_dir: Path) -> list[FindingDraft]:
        """Runs model inference and returns explainable findings with real attribution maps."""
        raise NotImplementedError
