from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class ClassFilter:
    enabled: bool = True
    min_area: int = 0
    max_area: int = 999999

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ClassFilter:
        return cls(
            enabled=bool(data.get("enabled", True)),
            min_area=int(data.get("min_area", 0)),
            max_area=int(data.get("max_area", 999999)),
        )


@dataclass
class InferenceConfig:
    mode: str = "quick"
    model_path: str = ""
    device: str = "auto"
    input_size: int = 512
    max_objects: int = 500
    class_filter_enabled: bool = False
    iou_threshold: float = 0.20
    feature_threshold: float = 0.50
    class_filters: dict[str, ClassFilter] | None = None

    @classmethod
    def default(cls) -> InferenceConfig:
        return cls(
            class_filters={
                "NG": ClassFilter(enabled=True),
                "OK": ClassFilter(enabled=True),
            }
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["class_filters"] = {
            name: asdict(class_filter)
            for name, class_filter in (self.class_filters or {}).items()
        }
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InferenceConfig:
        return cls(
            mode=str(data.get("mode", "quick")),
            model_path=str(data.get("model_path", "")),
            device=str(data.get("device", "auto")),
            input_size=int(data.get("input_size", 512)),
            max_objects=int(data.get("max_objects", 500)),
            class_filter_enabled=bool(data.get("class_filter_enabled", False)),
            iou_threshold=float(data.get("iou_threshold", 0.20)),
            feature_threshold=float(data.get("feature_threshold", 0.50)),
            class_filters={
                name: ClassFilter.from_dict(value)
                for name, value in data.get("class_filters", {}).items()
            }
            or InferenceConfig.default().class_filters,
        )


@dataclass(frozen=True)
class InferenceObject:
    class_id: int
    class_name: str
    display_name: str
    confidence: float
    bbox: dict[str, int]
    area: int
    polygon: list[list[int]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class InferenceResult:
    task_type: str
    result: str
    image_name: str
    image_width: int
    image_height: int
    inference_time_ms: float
    objects: list[InferenceObject]
    image_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_type": self.task_type,
            "result": self.result,
            "image_name": self.image_name,
            "image_id": self.image_id,
            "image_width": self.image_width,
            "image_height": self.image_height,
            "inference_time_ms": self.inference_time_ms,
            "objects": [item.to_dict() for item in self.objects],
        }
