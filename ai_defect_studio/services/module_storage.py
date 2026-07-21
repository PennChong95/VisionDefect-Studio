from __future__ import annotations

from pathlib import Path

from ai_defect_studio.domain.project import Project


def module_root(project: Project, module_id: str | None) -> Path:
    return project.root if not module_id else project.root / "modules" / module_id


def module_path(project: Project, module_id: str | None, *parts: str) -> Path:
    return module_root(project, module_id).joinpath(*parts)
