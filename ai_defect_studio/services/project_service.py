from __future__ import annotations

import json
from pathlib import Path

from ai_defect_studio.domain.project import Project, TaskType, utc_now_iso


PROJECT_DIRECTORIES = [
    "images/raw",
    "images/train",
    "images/val",
    "images/test",
    "annotations/internal",
    "annotations/yolo",
    "annotations/coco",
    "annotations/labelme",
    "labels/detect",
    "labels/segment",
    "labels/classify",
    "labels/semantic",
    "masks/semantic",
    "configs",
    "runs",
    "models",
    "exports",
    "modules",
]


class ProjectService:
    def create_project(
        self,
        workspace_root: Path,
        name: str,
        task_type: TaskType,
        description: str = "",
    ) -> Project:
        workspace_root = Path(workspace_root)
        project_root = workspace_root / name
        if project_root.exists():
            raise FileExistsError(f"Project already exists: {project_root}")

        for relative_path in PROJECT_DIRECTORIES:
            (project_root / relative_path).mkdir(parents=True, exist_ok=True)

        now = utc_now_iso()
        project = Project(
            root=project_root,
            name=name,
            task_type=task_type,
            description=description,
            created_at=now,
            updated_at=now,
        )
        self.save_project(project)
        return project

    def load_project(self, project_root: Path) -> Project:
        project_root = Path(project_root)
        metadata_path = project_root / "project.json"
        with metadata_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        project = Project.from_dict(project_root, data)
        from ai_defect_studio.services.run_state_service import RunStateService

        RunStateService().recover_abandoned_runs(project)
        return project

    def save_project(self, project: Project) -> None:
        metadata_path = project.root / "project.json"
        project.root.mkdir(parents=True, exist_ok=True)
        with metadata_path.open("w", encoding="utf-8") as file:
            json.dump(project.to_dict(), file, ensure_ascii=False, indent=2)
            file.write("\n")
