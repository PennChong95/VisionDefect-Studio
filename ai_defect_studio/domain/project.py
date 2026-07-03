from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ai_defect_studio.utils.enum_compat import StrEnum


class TaskType(StrEnum):
    CLASSIFY = "classify"
    DETECT = "detect"
    SEGMENT = "segment"
    SEMANTIC = "semantic"
    MIXED = "mixed"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(frozen=True)
class Project:
    root: Path
    name: str
    task_type: TaskType
    description: str = ""
    version: str = "1.0.0"
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "task_type": self.task_type.value,
            "description": self.description,
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, root: Path, data: dict[str, Any]) -> Project:
        return cls(
            root=root,
            name=str(data["name"]),
            task_type=TaskType(str(data["task_type"])),
            description=str(data.get("description", "")),
            version=str(data.get("version", "1.0.0")),
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
        )
