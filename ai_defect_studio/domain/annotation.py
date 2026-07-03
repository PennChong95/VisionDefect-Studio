from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from ai_defect_studio.utils.enum_compat import StrEnum


class AnnotationType(StrEnum):
    CLASSIFICATION = "classification"
    BBOX = "bbox"
    POLYGON = "polygon"


@dataclass(frozen=True)
class Annotation:
    id: str
    type: AnnotationType
    class_id: int
    class_name: str
    bbox: list[int] | None = None
    points: list[list[int]] = field(default_factory=list)

    @classmethod
    def create_classification(cls, class_id: int, class_name: str) -> Annotation:
        return cls(
            id=uuid4().hex,
            type=AnnotationType.CLASSIFICATION,
            class_id=class_id,
            class_name=class_name,
        )

    @classmethod
    def create_bbox(
        cls,
        class_id: int,
        class_name: str,
        bbox: list[int],
    ) -> Annotation:
        return cls(
            id=uuid4().hex,
            type=AnnotationType.BBOX,
            class_id=class_id,
            class_name=class_name,
            bbox=bbox,
        )

    @classmethod
    def create_polygon(
        cls,
        class_id: int,
        class_name: str,
        points: list[list[int]],
    ) -> Annotation:
        return cls(
            id=uuid4().hex,
            type=AnnotationType.POLYGON,
            class_id=class_id,
            class_name=class_name,
            points=points,
        )

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "type": self.type.value,
            "class_id": self.class_id,
            "class_name": self.class_name,
        }
        if self.bbox is not None:
            payload["bbox"] = self.bbox
        if self.points:
            payload["points"] = self.points
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Annotation:
        return cls(
            id=str(data["id"]),
            type=AnnotationType(str(data["type"])),
            class_id=int(data["class_id"]),
            class_name=str(data["class_name"]),
            bbox=list(data["bbox"]) if data.get("bbox") is not None else None,
            points=[list(point) for point in data.get("points", [])],
        )
