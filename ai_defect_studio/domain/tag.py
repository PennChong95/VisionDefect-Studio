from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Tag:
    id: int
    name: str
    display_name: str = ""
    color: str = "#FF5C7A"
    shortcut: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "display_name": self.display_name or self.name,
            "color": self.color,
            "shortcut": self.shortcut,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Tag:
        return cls(
            id=int(data["id"]),
            name=str(data["name"]),
            display_name=str(data.get("display_name") or data["name"]),
            color=str(data.get("color", "#FF5C7A")),
            shortcut=str(data.get("shortcut", "")),
        )
