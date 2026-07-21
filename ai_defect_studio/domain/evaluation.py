from __future__ import annotations

from dataclasses import asdict, dataclass, field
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
    native_metrics: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "metrics": self.metrics.to_dict(),
            "confusion_matrix": self.confusion_matrix,
            "error_samples": [sample.to_dict() for sample in self.error_samples],
            "native_metrics": self.native_metrics,
        }

    @classmethod
    def from_dict(cls, report_dir: Path, data: dict[str, Any]) -> "EvaluationReport":
        metrics = data.get("metrics", {})
        return cls(
            report_dir=report_dir,
            metrics=EvaluationMetrics(
                precision=float(metrics.get("precision", 0.0)),
                recall=float(metrics.get("recall", 0.0)),
                f1=float(metrics.get("f1", 0.0)),
                map50=float(metrics.get("map50", 0.0)),
                true_positives=int(metrics.get("true_positives", 0)),
                false_positives=int(metrics.get("false_positives", 0)),
                false_negatives=int(metrics.get("false_negatives", 0)),
            ),
            confusion_matrix={
                str(actual): {
                    str(predicted): int(count)
                    for predicted, count in dict(values).items()
                }
                for actual, values in dict(data.get("confusion_matrix", {})).items()
            },
            error_samples=[
                ErrorSample(
                    kind=str(sample.get("kind", "unknown")),
                    image_name=str(sample.get("image_name", "")),
                    class_name=str(sample.get("class_name", "")),
                    confidence=float(sample.get("confidence", 0.0)),
                )
                for sample in data.get("error_samples", [])
                if isinstance(sample, dict)
            ],
            native_metrics={
                str(name): float(value)
                for name, value in dict(data.get("native_metrics", {})).items()
            },
        )
