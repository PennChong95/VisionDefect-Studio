from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ImageItem:
    image_id: str
    file_name: str
    relative_path: str
    source_path: Path
    width: int | None = None
    height: int | None = None
    thumbnail_relative_path: str = ""
    content_hash: str = ""
    dataset_split: str = "unassigned"
    annotation_status: str = "unlabeled"

    def to_dict(self) -> dict[str, Any]:
        return {
            "image_id": self.image_id,
            "file_name": self.file_name,
            "relative_path": self.relative_path,
            "source_path": str(self.source_path),
            "width": self.width,
            "height": self.height,
            "thumbnail_relative_path": self.thumbnail_relative_path,
            "content_hash": self.content_hash,
            "dataset_split": self.dataset_split,
            "annotation_status": self.annotation_status,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ImageItem:
        return cls(
            image_id=str(data["image_id"]),
            file_name=str(data["file_name"]),
            relative_path=str(data["relative_path"]),
            source_path=Path(str(data["source_path"])),
            width=data.get("width"),
            height=data.get("height"),
            thumbnail_relative_path=str(data.get("thumbnail_relative_path", "")),
            content_hash=str(data.get("content_hash", "")),
            dataset_split=str(data.get("dataset_split", "unassigned")),
            annotation_status=str(data.get("annotation_status", "unlabeled")),
        )
