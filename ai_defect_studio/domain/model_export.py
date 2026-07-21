from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ExportConfig:
    model_path: Path
    module_id: str = ""
    task_type: str = ""
    roi: tuple[int, int, int, int] | None = None
    package_name: str = ""
    input_size: int = 640
    conf_threshold: float = 0.25
    iou_threshold: float = 0.45
    max_detections: int = 300
    opset: int = 12
    simplify: bool = True
    dynamic: bool = False


@dataclass(frozen=True)
class ModelPackage:
    root: Path
    model_pt: Path
    model_onnx: Path

    def read_json(self, relative_path: str) -> dict[str, Any]:
        with (self.root / relative_path).open("r", encoding="utf-8") as file:
            return json.load(file)

    def to_dict(self) -> dict[str, Any]:
        return {key: str(value) for key, value in asdict(self).items()}
