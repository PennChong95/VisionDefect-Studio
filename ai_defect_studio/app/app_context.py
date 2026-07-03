from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.domain.workspace import Workspace
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.workspace_service import WorkspaceService


@dataclass
class AppContext:
    workspace_service: WorkspaceService = field(default_factory=WorkspaceService)
    project_service: ProjectService = field(default_factory=ProjectService)
    current_workspace: Workspace | None = None
    current_project: Project | None = None

    def open_workspace(self, root: Path) -> Workspace:
        root = Path(root)
        if (root / "workspace.json").is_file():
            workspace = self.workspace_service.load_workspace(root)
        else:
            workspace = self.workspace_service.create_workspace(root)
        self.current_workspace = workspace
        self.current_project = None
        return workspace

    def create_project(
        self,
        name: str,
        task_type: TaskType,
        description: str = "",
    ) -> Project:
        if self.current_workspace is None:
            raise RuntimeError("A workspace must be opened before creating a project.")

        project = self.project_service.create_project(
            workspace_root=self.current_workspace.root,
            name=name,
            task_type=task_type,
            description=description,
        )
        self.current_project = project
        return project

    def open_project(self, project_root: Path) -> Project:
        project_root = Path(project_root)
        project = self.project_service.load_project(project_root)
        workspace_root = project_root.parent
        if (workspace_root / "workspace.json").is_file():
            self.current_workspace = self.workspace_service.load_workspace(workspace_root)
        self.current_project = project
        return project

    def list_projects(self) -> list[Project]:
        if self.current_workspace is None:
            return []
        return self.workspace_service.list_projects(self.current_workspace.root)
