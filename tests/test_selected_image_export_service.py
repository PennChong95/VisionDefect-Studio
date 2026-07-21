import json
from pathlib import Path

from PIL import Image

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.selected_image_export_service import (
    SelectedImageExportService,
)
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.workflow_service import WorkflowService


def write_image(path: Path, size: tuple[int, int] = (80, 50)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color="green").save(path)
    return path


def test_export_selected_images_annotations_and_roi_views(tmp_path: Path) -> None:
    source = write_image(tmp_path / "source" / "part.png")
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "SelectedExport",
        TaskType.DETECT,
    )
    workflow = WorkflowService().load_or_create(project)
    module = workflow.branches[0].modules[0]
    image = DatasetService().import_files(project, [source])[0]
    tag = TagService().add_tag(
        project,
        "scratch",
        "划伤",
        module_id=module.id,
    )
    AnnotationService().add_bbox(
        project,
        image,
        tag,
        10,
        8,
        40,
        30,
        module_id=module.id,
    )
    service = SelectedImageExportService()

    selected_dir = service.export(
        project,
        [image],
        tmp_path / "exports",
        module.id,
        include_images=True,
        include_annotations=True,
    )
    view_dir = service.export_views(
        project,
        [image],
        tmp_path / "exports",
        module.id,
        (5, 6, 30, 20),
    )

    assert (selected_dir / "images" / image.file_name).is_file()
    annotation_payload = json.loads(
        (selected_dir / "annotations" / f"{image.image_id}.json").read_text(
            encoding="utf-8"
        )
    )
    assert annotation_payload["module_id"] == module.id
    assert annotation_payload["annotations"][0]["bbox"] == [10, 8, 40, 30]
    manifest = json.loads(
        (selected_dir / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["image_count"] == 1
    with Image.open(view_dir / "views" / image.file_name) as exported_view:
        assert exported_view.size == (30, 20)
    view_manifest = json.loads(
        (view_dir / "manifest.json").read_text(encoding="utf-8")
    )
    assert view_manifest["images"][0]["roi"] == [5, 6, 30, 20]
