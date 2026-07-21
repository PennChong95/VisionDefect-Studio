from pathlib import Path

from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.annotation import AnnotationType
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService


def write_image(path: Path, size: tuple[int, int] = (100, 80)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color="red").save(path)
    return path


def create_project_with_image_and_tag(tmp_path: Path):
    source = tmp_path / "source"
    write_image(source / "a.png")
    project = ProjectService().create_project(tmp_path / "workspace", "AnnotationProject", TaskType.DETECT)
    image = ImageBrowserModel(project).import_folder(source)[0]
    tag = TagService().add_tag(project, name="scratch", display_name="划伤")
    return project, image, tag


def test_annotation_service_saves_classification_bbox_and_polygon(tmp_path: Path) -> None:
    project, image, tag = create_project_with_image_and_tag(tmp_path)
    service = AnnotationService()

    classification = service.add_classification(project, image, tag)
    bbox = service.add_bbox(project, image, tag, x1=10, y1=12, x2=40, y2=36)
    polygon = service.add_polygon(project, image, tag, points=[(1, 2), (30, 4), (10, 20)])

    annotations = service.list_annotations(project, image)

    assert [item.type for item in annotations] == [
        AnnotationType.CLASSIFICATION,
        AnnotationType.BBOX,
        AnnotationType.POLYGON,
    ]
    assert classification.class_id == tag.id
    assert bbox.bbox == [10, 12, 40, 36]
    assert polygon.points == [[1, 2], [30, 4], [10, 20]]
    assert (project.root / "annotations/internal/a.json").is_file()


def test_annotation_service_deletes_annotations(tmp_path: Path) -> None:
    project, image, tag = create_project_with_image_and_tag(tmp_path)
    service = AnnotationService()
    annotation = service.add_bbox(project, image, tag, x1=10, y1=12, x2=40, y2=36)

    service.delete_annotation(project, image, annotation.id)

    assert service.list_annotations(project, image) == []


def test_annotation_service_removes_image_annotation_file(tmp_path: Path) -> None:
    project, image, tag = create_project_with_image_and_tag(tmp_path)
    service = AnnotationService()
    service.add_bbox(project, image, tag, x1=10, y1=12, x2=40, y2=36)
    annotation_path = service.annotation_path(project, image)

    removed = service.remove_image_annotations(project, image)

    assert removed
    assert not annotation_path.exists()
    assert service.list_annotations(project, image) == []


def test_classification_annotation_replaces_previous_selection(tmp_path: Path) -> None:
    project, image, first_tag = create_project_with_image_and_tag(tmp_path)
    second_tag = TagService().add_tag(project, name="dent", display_name="凹陷")
    service = AnnotationService()

    service.add_classification(project, image, first_tag)
    service.add_bbox(project, image, first_tag, x1=5, y1=5, x2=20, y2=20)
    service.add_classification(project, image, second_tag)

    annotations = service.list_annotations(project, image)
    classifications = [item for item in annotations if item.type == AnnotationType.CLASSIFICATION]
    assert len(classifications) == 1
    assert classifications[0].class_id == second_tag.id
    assert any(item.type == AnnotationType.BBOX for item in annotations)


def test_annotation_service_validates_geometry(tmp_path: Path) -> None:
    project, image, tag = create_project_with_image_and_tag(tmp_path)
    service = AnnotationService()

    try:
        service.add_bbox(project, image, tag, x1=40, y1=12, x2=10, y2=36)
    except ValueError as exc:
        assert "bbox" in str(exc).lower()
    else:
        raise AssertionError("Expected invalid bbox to fail")

    try:
        service.add_polygon(project, image, tag, points=[(1, 2), (3, 4)])
    except ValueError as exc:
        assert "polygon" in str(exc).lower()
    else:
        raise AssertionError("Expected invalid polygon to fail")
