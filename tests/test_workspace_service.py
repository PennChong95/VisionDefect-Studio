from pathlib import Path

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.workspace_service import WorkspaceService


def test_create_workspace_writes_metadata(tmp_path: Path) -> None:
    workspace = WorkspaceService().create_workspace(tmp_path / "AIProjects")

    assert workspace.root == tmp_path / "AIProjects"
    assert workspace.name == "AIProjects"
    assert (workspace.root / "workspace.json").is_file()


def test_list_projects_returns_loadable_projects(tmp_path: Path) -> None:
    workspace = WorkspaceService().create_workspace(tmp_path / "AIProjects")
    ProjectService().create_project(workspace.root, "DetectProject", TaskType.DETECT)
    ProjectService().create_project(workspace.root, "ClassifyProject", TaskType.CLASSIFY)
    (workspace.root / "not-a-project").mkdir()

    projects = WorkspaceService().list_projects(workspace.root)

    assert [project.name for project in projects] == ["ClassifyProject", "DetectProject"]
    assert [project.task_type for project in projects] == [
        TaskType.CLASSIFY,
        TaskType.DETECT,
    ]
