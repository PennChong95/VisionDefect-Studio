from pathlib import Path

from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService


def write_image(path: Path, size: tuple[int, int] = (40, 20), color: str = "red") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=color).save(path)
    return path


def test_image_browser_model_imports_and_lists_project_images(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_image(source / "a.png")
    write_image(source / "nested" / "b.jpg", size=(16, 32), color="blue")
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "BrowserProject",
        TaskType.DETECT,
    )
    model = ImageBrowserModel(project)

    imported = model.import_folder(source)

    assert [item.file_name for item in imported] == ["a.png", "b.jpg"]
    assert [item.file_name for item in model.images()] == ["a.png", "b.jpg"]


def test_image_browser_model_selects_image_and_resolves_paths(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_image(source / "a.png", size=(40, 20))
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "SelectProject",
        TaskType.DETECT,
    )
    model = ImageBrowserModel(project)
    model.import_folder(source)

    selected = model.select_image("a")

    assert selected is not None
    assert selected.width == 40
    assert selected.height == 20
    assert model.selected_image == selected
    assert model.image_path(selected).is_file()
    assert model.thumbnail_path(selected).is_file()
