from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class EvaluationMetrics:
    precision: float
    recall: float
    f1: float
    map50: float
    true_positives: int
    false_positives: int
    false_negatives: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ErrorSample:
    kind: str
    image_name: str
    class_name: str
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvaluationReport:
    report_dir: Path
    metrics: EvaluationMetrics
    confusion_matrix: dict[str, dict[str, int]]
    error_samples: list[ErrorSample]

    def to_dict(self) -> dict[str, Any]:
        return {
            "metrics": self.metrics.to_dict(),
            "confusion_matrix": self.confusion_matrix,
            "error_samples": [sample.to_dict() for sample in self.error_samples],
        }
