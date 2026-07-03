from __future__ import annotations

import json
from pathlib import Path

from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.workspace import Workspace
from ai_defect_studio.services.project_service import ProjectService


class WorkspaceService:
    def create_workspace(self, root: Path, name: str | None = None) -> Workspace:
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        workspace = Workspace(root=root, name=name or root.name)
        self.save_workspace(workspace)
        return workspace

    def load_workspace(self, root: Path) -> Workspace:
        root = Path(root)
        metadata_path = root / "workspace.json"
        with metadata_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return Workspace.from_dict(root, data)

    def save_workspace(self, workspace: Workspace) -> None:
        metadata_path = workspace.root / "workspace.json"
        with metadata_path.open("w", encoding="utf-8") as file:
            json.dump(workspace.to_dict(), file, ensure_ascii=False, indent=2)
            file.write("\n")

    def list_projects(self, workspace_root: Path) -> list[Project]:
        workspace_root = Path(workspace_root)
        project_service = ProjectService()
        projects: list[Project] = []
        for child in sorted(workspace_root.iterdir(), key=lambda path: path.name.lower()):
            if not child.is_dir():
                continue
            if not (child / "project.json").is_file():
                continue
            projects.append(project_service.load_project(child))
        return projects
