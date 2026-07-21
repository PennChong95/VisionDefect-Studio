from pathlib import Path

from PIL import Image

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.image_metadata_service import ImageMetadataService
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


def test_rename_and_remove_image_only_change_the_project_copy(tmp_path: Path) -> None:
    source = write_image(tmp_path / "source" / "original.png", color="green")
    project = ProjectService().create_project(
        workspace_root=tmp_path / "workspace",
        name="ImageMaintenance",
        task_type=TaskType.DETECT,
    )
    service = DatasetService()
    imported = service.import_files(project, [source])[0]
    old_project_path = project.root / imported.relative_path
    old_thumbnail_path = project.root / imported.thumbnail_relative_path

    renamed = service.rename_image(project, imported.image_id, "renamed")

    assert renamed.image_id == imported.image_id
    assert renamed.file_name == "renamed.png"
    assert not old_project_path.exists()
    assert not old_thumbnail_path.exists()
    assert (project.root / renamed.relative_path).is_file()
    assert (project.root / renamed.thumbnail_relative_path).is_file()
    assert source.is_file()
    ImageMetadataService().set_image_tags(
        project,
        [renamed.image_id],
        ["batch-a"],
    )

    removed = service.remove_images(project, [renamed.image_id])

    assert removed == [renamed]
    assert service.load_index(project) == []
    assert not (project.root / renamed.relative_path).exists()
    assert not (project.root / renamed.thumbnail_relative_path).exists()
    assert source.is_file()
    assert ImageMetadataService().image_tags(project, renamed.image_id) == []


def test_rename_image_avoids_overwriting_an_existing_thumbnail(tmp_path: Path) -> None:
    first = write_image(tmp_path / "source" / "alpha.png", color="red")
    second = write_image(tmp_path / "source" / "beta.jpg", color="blue")
    project = ProjectService().create_project(
        workspace_root=tmp_path / "workspace",
        name="ThumbnailCollision",
        task_type=TaskType.DETECT,
    )
    service = DatasetService()
    alpha, beta = service.import_files(project, [first, second])
    alpha_thumbnail = project.root / alpha.thumbnail_relative_path
    alpha_thumbnail_bytes = alpha_thumbnail.read_bytes()

    renamed = service.rename_image(project, beta.image_id, "alpha")

    renamed_thumbnail = project.root / renamed.thumbnail_relative_path
    assert renamed.file_name == "alpha.jpg"
    assert renamed_thumbnail != alpha_thumbnail
    assert renamed_thumbnail.is_file()
    assert alpha_thumbnail.read_bytes() == alpha_thumbnail_bytes
