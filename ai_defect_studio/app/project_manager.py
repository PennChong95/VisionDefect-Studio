from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ai_defect_studio.app.app_context import AppContext
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.domain.workspace import Workspace


@dataclass(frozen=True)
class ProjectTreeNode:
    name: str
    root: Path
    task_type: TaskType


@dataclass(frozen=True)
class WorkspaceTree:
    root: Path
    projects: tuple[ProjectTreeNode, ...]


@dataclass
class ProjectManagerModel:
    context: AppContext = field(default_factory=AppContext)

    def open_workspace(self, root: Path) -> Workspace:
        return self.context.open_workspace(root)

    def create_project(
        self,
        name: str,
        task_type: TaskType,
        description: str = "",
    ) -> Project:
        return self.context.create_project(name, task_type, description)

    def projects(self) -> list[Project]:
        return self.context.list_projects()

    def open_project(self, project_root: Path) -> Project:
        return self.context.open_project(project_root)

    def workspace_tree(self) -> WorkspaceTree:
        if self.context.current_workspace is None:
            raise RuntimeError("A workspace must be opened before reading the workspace tree.")

        return WorkspaceTree(
            root=self.context.current_workspace.root,
            projects=tuple(
                ProjectTreeNode(
                    name=project.name,
                    root=project.root,
                    task_type=project.task_type,
                )
                for project in self.projects()
            ),
        )
