from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Workspace:
    root: Path
    name: str
    version: str = "1.0.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
        }

    @classmethod
    def from_dict(cls, root: Path, data: dict[str, Any]) -> Workspace:
        return cls(
            root=root,
            name=str(data["name"]),
            version=str(data.get("version", "1.0.0")),
        )
