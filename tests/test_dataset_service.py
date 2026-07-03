from pathlib import Path

from PIL import Image

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.project_service import ProjectService


def write_file(path: Path, content: bytes = b"not an image") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def write_image(path: Path, size: tuple[int, int] = (20, 10), color: str = "red") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=color).save(path)
    return path


def test_import_images_copies_supported_files_and_creates_index(tmp_path: Path) -> None:
    source = tmp_path / "source"
    jpg = write_image(source / "a.jpg", size=(32, 16))
    png = write_image(source / "nested" / "b.png", size=(12, 24), color="blue")
    write_file(source / "notes.txt", b"not an image")

    project = ProjectService().create_project(
        workspace_root=tmp_path / "workspace",
        name="ImportProject",
        task_type=TaskType.DETECT,
    )

    imported = DatasetService().import_folder(project, source, recursive=True)

    assert [item.file_name for item in imported] == ["a.jpg", "b.png"]
    assert [(item.width, item.height) for item in imported] == [(32, 16), (12, 24)]
    assert (project.root / "images/raw/a.jpg").is_file()
    assert (project.root / "images/raw/b.png").is_file()
    assert (project.root / "images/index.json").is_file()
    assert (project.root / imported[0].thumbnail_relative_path).is_file()
    assert (project.root / imported[1].thumbnail_relative_path).is_file()
    assert imported[0].source_path == jpg
    assert imported[1].source_path == png


def test_import_images_uniquifies_duplicate_file_names(tmp_path: Path) -> None:
    first = write_image(tmp_path / "first" / "part.png", color="red")
    second = write_image(tmp_path / "second" / "part.png", color="blue")
    project = ProjectService().create_project(
        workspace_root=tmp_path / "workspace",
        name="DuplicateImages",
        task_type=TaskType.DETECT,
    )

    imported = DatasetService().import_files(project, [first, second])

    assert [item.file_name for item in imported] == ["part.png", "part_001.png"]
    assert (project.root / "images/raw/part.png").is_file()
    assert (project.root / "images/raw/part_001.png").is_file()


def test_import_images_skips_corrupt_and_duplicate_content(tmp_path: Path) -> None:
    first = write_image(tmp_path / "source" / "first.png", color="green")
    duplicate = write_file(
        tmp_path / "source" / "duplicate.png",
        first.read_bytes(),
    )
    corrupt = write_file(tmp_path / "source" / "broken.png", b"broken-image")
    project = ProjectService().create_project(
        workspace_root=tmp_path / "workspace",
        name="CleanImport",
        task_type=TaskType.DETECT,
    )

    imported = DatasetService().import_files(project, [first, duplicate, corrupt])

    assert [item.file_name for item in imported] == ["first.png"]
    assert not (project.root / "images/raw/duplicate.png").exists()
    assert not (project.root / "images/raw/broken.png").exists()
