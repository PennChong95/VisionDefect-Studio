from pathlib import Path

from ai_defect_studio.app.project_manager import ProjectManagerModel
from ai_defect_studio.domain.project import TaskType


def test_project_manager_model_creates_workspace_and_project(tmp_path: Path) -> None:
    model = ProjectManagerModel()
    workspace = model.open_workspace(tmp_path / "AIProjects")

    project = model.create_project("VisionProject", TaskType.DETECT)

    assert workspace.root == tmp_path / "AIProjects"
    assert project.name == "VisionProject"
    assert model.projects()[0].name == "VisionProject"


def test_project_manager_model_can_reopen_existing_workspace(tmp_path: Path) -> None:
    model = ProjectManagerModel()
    model.open_workspace(tmp_path / "AIProjects")
    model.create_project("ClassifyProject", TaskType.CLASSIFY)

    reopened = ProjectManagerModel()
    reopened.open_workspace(tmp_path / "AIProjects")

    assert [project.name for project in reopened.projects()] == ["ClassifyProject"]


def test_project_manager_model_opens_existing_project(tmp_path: Path) -> None:
    model = ProjectManagerModel()
    model.open_workspace(tmp_path / "AIProjects")
    created = model.create_project("OpenProject", TaskType.DETECT)

    reopened = ProjectManagerModel()
    project = reopened.open_project(created.root)

    assert project.name == "OpenProject"
    assert reopened.context.current_project == project


def test_project_manager_model_returns_workspace_tree(tmp_path: Path) -> None:
    model = ProjectManagerModel()
    workspace = model.open_workspace(tmp_path / "AIProjects")
    model.create_project("DetectProject", TaskType.DETECT)
    model.create_project("ClassifyProject", TaskType.CLASSIFY)

    tree = model.workspace_tree()

    assert tree.root == workspace.root
    assert [node.name for node in tree.projects] == ["ClassifyProject", "DetectProject"]
    assert [node.task_type for node in tree.projects] == [TaskType.CLASSIFY, TaskType.DETECT]
