from pathlib import Path

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService


def create_project(tmp_path: Path):
    return ProjectService().create_project(tmp_path / "workspace", "TagProject", TaskType.DETECT)


def test_tag_service_adds_and_persists_tags(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    service = TagService()

    scratch = service.add_tag(
        project,
        name="scratch",
        display_name="划伤",
        color="#FF5C7A",
        shortcut="1",
    )
    dirty = service.add_tag(project, name="dirty", display_name="脏污")

    loaded = service.list_tags(project)

    assert scratch.id == 0
    assert dirty.id == 1
    assert [tag.name for tag in loaded] == ["scratch", "dirty"]
    assert loaded[0].display_name == "划伤"
    assert (project.root / "configs/classes.json").is_file()


def test_tag_service_renames_and_deletes_tags(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    service = TagService()
    tag = service.add_tag(project, name="scratch", display_name="划伤")

    renamed = service.rename_tag(project, tag.id, name="scratch_line", display_name="线状划伤")
    service.delete_tag(project, tag.id)

    assert renamed.name == "scratch_line"
    assert service.list_tags(project) == []


def test_tag_service_rejects_duplicate_tag_names(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    service = TagService()
    service.add_tag(project, name="scratch")

    try:
        service.add_tag(project, name="scratch")
    except ValueError as exc:
        assert "scratch" in str(exc)
    else:
        raise AssertionError("Expected duplicate tag name to fail")
