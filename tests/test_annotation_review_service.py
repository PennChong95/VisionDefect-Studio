from pathlib import Path

from PIL import Image

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel
from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_review_service import AnnotationReviewService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.workflow_service import WorkflowService


def create_review_project(tmp_path: Path):
    source = tmp_path / "source"
    source.mkdir()
    Image.new("RGB", (80, 60), "white").save(source / "a.png")
    Image.new("RGB", (80, 60), "black").save(source / "b.png")
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "AnnotationReview",
        TaskType.DETECT,
    )
    module = WorkflowService().load_or_create(project).branches[0].modules[0]
    images = ImageBrowserModel(project).import_folder(source)
    return project, module, images


def test_ok_review_is_module_scoped_and_persists(tmp_path: Path) -> None:
    project, module, images = create_review_project(tmp_path)
    workflow_service = WorkflowService()
    workflow = workflow_service.load_or_create(project)
    second_module = workflow_service.add_branch(project, workflow, "检测").modules[0]
    service = AnnotationReviewService()

    service.mark_ok(project, images[0], module.id)

    assert service.status(project, images[0], module.id) == service.OK
    assert service.status(project, images[0], second_module.id) == service.UNREVIEWED
    assert service.path(project, module.id).is_file()


def test_adding_annotation_replaces_ok_review_state(tmp_path: Path) -> None:
    project, module, images = create_review_project(tmp_path)
    model = AnnotationManagerModel(project, module_id=module.id)
    tag = model.add_tag("scratch", "划伤")
    model.select_image(images[0])

    assert model.mark_current_image_ok()
    assert AnnotationReviewService().status(project, images[0], module.id) == "ok"

    model.add_bbox(tag, 10, 10, 30, 30)

    assert AnnotationReviewService().status(project, images[0], module.id) == "unreviewed"
    assert len(model.annotations()) == 1


def test_ok_review_survives_image_navigation_save(tmp_path: Path) -> None:
    project, module, images = create_review_project(tmp_path)
    model = AnnotationManagerModel(project, module_id=module.id)
    model.select_image(images[0])
    model.mark_current_image_ok()

    model.select_image(images[1])
    model.select_image(images[0])

    assert AnnotationReviewService().status(project, images[0], module.id) == "ok"
    assert model.annotations() == []
