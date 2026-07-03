from pathlib import Path

from ai_defect_studio.app.app_context import AppContext
from ai_defect_studio.domain.project import TaskType


def test_app_context_opens_workspace_and_lists_projects(tmp_path: Path) -> None:
    context = AppContext()
    workspace = context.open_workspace(tmp_path / "AIProjects")
    context.create_project("DetectProject", TaskType.DETECT)

    projects = context.list_projects()

    assert workspace.root == tmp_path / "AIProjects"
    assert [project.name for project in projects] == ["DetectProject"]
    assert context.current_workspace == workspace


def test_app_context_tracks_current_project(tmp_path: Path) -> None:
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")

    project = context.create_project("SegmentProject", TaskType.SEGMENT)

    assert context.current_project == project
    assert project.task_type == TaskType.SEGMENT


def test_app_context_open_project_restores_parent_workspace(tmp_path: Path) -> None:
    setup = AppContext()
    workspace = setup.open_workspace(tmp_path / "AIProjects")
    project = setup.create_project("OpenDirectly", TaskType.DETECT)

    context = AppContext()
    opened = context.open_project(project.root)

    assert opened.name == "OpenDirectly"
    assert context.current_project == opened
    assert context.current_workspace == workspace


def test_app_context_requires_workspace_before_creating_project() -> None:
    context = AppContext()

    try:
        context.create_project("NoWorkspace", TaskType.DETECT)
    except RuntimeError as exc:
        assert "workspace" in str(exc).lower()
    else:
        raise AssertionError("Expected project creation without workspace to fail")
