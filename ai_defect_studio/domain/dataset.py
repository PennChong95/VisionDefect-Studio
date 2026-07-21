from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class DatasetBuildResult:
    root: Path
    yaml_path: Path
    split_counts: dict[str, int]
    annotation_count: int
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DatasetValidation:
    ready: bool
    errors: list[str]
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DatasetSplitPreview:
    strategy: str
    assignments: dict[str, str]
    total_count: int
    eligible_count: int
    train_count: int
    test_count: int
    unassigned_count: int
    class_distribution: dict[str, dict[str, int]] = field(default_factory=dict)
