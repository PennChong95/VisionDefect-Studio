from pathlib import Path

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService


def test_create_project_builds_expected_directory_layout(tmp_path: Path) -> None:
    service = ProjectService()

    project = service.create_project(
        workspace_root=tmp_path,
        name="EF焊点",
        task_type=TaskType.DETECT,
        description="weld defect inspection",
    )

    assert project.name == "EF焊点"
    assert project.task_type == TaskType.DETECT
    assert project.root == tmp_path / "EF焊点"
    assert (project.root / "project.json").is_file()
    for relative_path in [
        "images/raw",
        "images/train",
        "images/val",
        "images/test",
        "annotations/internal",
        "annotations/yolo",
        "configs",
        "runs",
        "models",
        "exports",
    ]:
        assert (project.root / relative_path).is_dir()


def test_load_project_round_trips_project_metadata(tmp_path: Path) -> None:
    service = ProjectService()
    created = service.create_project(
        workspace_root=tmp_path,
        name="ScratchProject",
        task_type=TaskType.SEGMENT,
        description="surface scratches",
    )

    loaded = service.load_project(created.root)

    assert loaded.name == created.name
    assert loaded.task_type == TaskType.SEGMENT
    assert loaded.description == "surface scratches"
    assert loaded.root == created.root


def test_create_project_rejects_existing_project_directory(tmp_path: Path) -> None:
    service = ProjectService()
    service.create_project(tmp_path, "Duplicate", TaskType.CLASSIFY)

    try:
        service.create_project(tmp_path, "Duplicate", TaskType.CLASSIFY)
    except FileExistsError as exc:
        assert "Duplicate" in str(exc)
    else:
        raise AssertionError("Expected duplicate project creation to fail")
