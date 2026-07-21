from pathlib import Path

from PIL import Image

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel
from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.workflow_service import WorkflowService


def test_annotation_edit_undo_redo_and_copy_previous(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    Image.new("RGB", (100, 80), color="red").save(source / "a.png")
    Image.new("RGB", (100, 80), color="blue").save(source / "b.png")
    project = ProjectService().create_project(
        tmp_path / "workspace", "AnnotationHistory", TaskType.DETECT
    )
    module = WorkflowService().load_or_create(project).branches[0].modules[0]
    images = ImageBrowserModel(project).import_folder(source)
    model = AnnotationManagerModel(project, module_id=module.id)
    tag = model.add_tag("scratch", "划伤")
    model.select_image(images[0])
    annotation = model.add_bbox(tag, 10, 12, 40, 36)
    assert model.pending_annotation_ids() == {annotation.id}

    model.update_geometry(annotation.id, [20, 22, 60, 56])
    assert model.annotations()[0].bbox == [20, 22, 60, 56]

    assert model.undo()
    assert model.annotations()[0].bbox == [10, 12, 40, 36]
    assert model.pending_annotation_ids() == {annotation.id}
    assert model.redo()
    assert model.annotations()[0].bbox == [20, 22, 60, 56]
    assert model.pending_annotation_ids() == {annotation.id}

    model.select_image(images[1])
    assert model.copy_previous_annotations() == 1
    copied = model.annotations()[0]
    assert copied.id != annotation.id
    assert copied.bbox == [20, 22, 60, 56]


def test_annotation_history_is_reset_when_module_changes(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    Image.new("RGB", (100, 80), color="red").save(source / "a.png")
    project = ProjectService().create_project(
        tmp_path / "workspace", "ModuleHistory", TaskType.DETECT
    )
    workflow_service = WorkflowService()
    workflow = workflow_service.load_or_create(project)
    first_module = workflow.branches[0].modules[0]
    second_module = workflow_service.add_branch(project, workflow, "检测").modules[0]
    image = ImageBrowserModel(project).import_folder(source)[0]
    model = AnnotationManagerModel(project, module_id=first_module.id)
    model.select_image(image)
    tag = model.add_tag("scratch")
    model.add_bbox(tag, 10, 10, 30, 30)

    model.set_module_context(second_module.id)

    assert not model.undo()
    assert model.annotations() == []


def test_annotation_save_state_is_explicit_and_image_switch_flushes_it(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    Image.new("RGB", (100, 80), color="red").save(source / "a.png")
    Image.new("RGB", (100, 80), color="blue").save(source / "b.png")
    project = ProjectService().create_project(
        tmp_path / "workspace", "AnnotationSaveState", TaskType.DETECT
    )
    module = WorkflowService().load_or_create(project).branches[0].modules[0]
    images = ImageBrowserModel(project).import_folder(source)
    model = AnnotationManagerModel(project, module_id=module.id)
    tag = model.add_tag("scratch")
    model.select_image(images[0])

    model.add_bbox(tag, 10, 10, 30, 30)
    assert model.is_dirty()
    assert model.save()
    assert not model.is_dirty()

    model.add_bbox(tag, 40, 40, 60, 60)
    assert model.is_dirty()
    model.select_image(images[1])
    assert not model.is_dirty()
    model.select_image(images[0])
    assert len(model.annotations()) == 2


def test_polygon_eraser_replaces_parts_in_one_undoable_operation(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    Image.new("RGB", (100, 80), color="red").save(source / "a.png")
    project = ProjectService().create_project(
        tmp_path / "workspace", "PolygonEraser", TaskType.SEGMENT
    )
    module = WorkflowService().load_or_create(project).branches[0].modules[0]
    image = ImageBrowserModel(project).import_folder(source)[0]
    model = AnnotationManagerModel(project, module_id=module.id)
    model.select_image(image)
    tag = model.add_tag("scratch")
    original = model.add_polygon(tag, [(10, 10), (90, 10), (90, 70), (10, 70)])
    model.save()

    part_count = model.replace_polygon_parts(
        original.id,
        [
            [[10, 10], [40, 10], [40, 70], [10, 70]],
            [[60, 10], [90, 10], [90, 70], [60, 70]],
        ],
    )

    assert part_count == 2
    assert len(model.annotations()) == 2
    assert {annotation.class_id for annotation in model.annotations()} == {tag.id}
    assert model.undo()
    assert len(model.annotations()) == 1
    assert model.annotations()[0].id == original.id
    assert model.annotations()[0].points == original.points
