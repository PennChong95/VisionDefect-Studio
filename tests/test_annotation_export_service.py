from pathlib import Path

from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_export_service import AnnotationExportService
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService


def write_image(path: Path, size: tuple[int, int] = (100, 80)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color="red").save(path)
    return path


def create_project_image_tag(tmp_path: Path):
    source = tmp_path / "source"
    write_image(source / "a.png", size=(100, 80))
    project = ProjectService().create_project(tmp_path / "workspace", "ExportProject", TaskType.DETECT)
    image = ImageBrowserModel(project).import_folder(source)[0]
    tag = TagService().add_tag(project, name="scratch", display_name="划伤")
    return project, image, tag


def test_export_yolo_detect_writes_normalized_bbox_labels(tmp_path: Path) -> None:
    project, image, tag = create_project_image_tag(tmp_path)
    AnnotationService().add_bbox(project, image, tag, x1=10, y1=20, x2=50, y2=60)

    output_dir = AnnotationExportService().export_yolo_detect(project)

    label = (output_dir / "labels" / "a.txt").read_text(encoding="utf-8").strip()
    assert label == "0 0.300000 0.500000 0.400000 0.500000"


def test_export_yolo_segment_writes_normalized_polygon_labels(tmp_path: Path) -> None:
    project, image, tag = create_project_image_tag(tmp_path)
    AnnotationService().add_polygon(project, image, tag, points=[(0, 0), (50, 40), (100, 80)])

    output_dir = AnnotationExportService().export_yolo_segment(project)

    label = (output_dir / "labels" / "a.txt").read_text(encoding="utf-8").strip()
    assert label == "0 0.000000 0.000000 0.500000 0.500000 1.000000 1.000000"


def test_export_yolo_writes_dataset_yaml(tmp_path: Path) -> None:
    project, image, tag = create_project_image_tag(tmp_path)
    AnnotationService().add_bbox(project, image, tag, x1=10, y1=20, x2=50, y2=60)

    output_dir = AnnotationExportService().export_yolo_detect(project)

    dataset_yaml = (output_dir / "dataset.yaml").read_text(encoding="utf-8")
    assert "names:" in dataset_yaml
    assert "scratch" in dataset_yaml
