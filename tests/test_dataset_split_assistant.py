from pathlib import Path

from PIL import Image
from PyQt5.QtWidgets import QApplication

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.annotation_review_service import AnnotationReviewService
from ai_defect_studio.services.dataset_split_assistant_service import (
    DatasetSplitAssistantService,
)
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.workflow_service import WorkflowService
from ai_defect_studio.ui.dialogs.dataset_split_dialog import DatasetSplitDialog


def application() -> QApplication:
    return QApplication.instance() or QApplication([])


def create_annotated_project(tmp_path: Path):
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "SplitAssistant",
        TaskType.DETECT,
    )
    module = WorkflowService().load_or_create(project).branches[0].modules[0]
    source = tmp_path / "source"
    source.mkdir()
    for index in range(12):
        Image.new("RGB", (64, 48), (index * 10, 20, 30)).save(
            source / f"image_{index:02d}.png"
        )
    images = ImageBrowserModel(project).import_folder(source)
    first_tag = TagService().add_tag(
        project,
        "scratch",
        "划伤",
        module_id=module.id,
    )
    second_tag = TagService().add_tag(
        project,
        "dent",
        "凹陷",
        module_id=module.id,
    )
    annotations = AnnotationService()
    for index, image in enumerate(images[:10]):
        annotations.add_bbox(
            project,
            image,
            first_tag if index < 5 else second_tag,
            10,
            10,
            30,
            30,
            module_id=module.id,
        )
    return project, module, images


def test_split_assistant_uses_only_annotated_images_and_is_deterministic(
    tmp_path: Path,
) -> None:
    project, module, images = create_annotated_project(tmp_path)
    service = DatasetSplitAssistantService()

    first = service.preview(
        project,
        module.id,
        TaskType.DETECT,
        strategy="ratio",
        train_ratio=80,
        seed=42,
    )
    second = service.preview(
        project,
        module.id,
        TaskType.DETECT,
        strategy="ratio",
        train_ratio=80,
        seed=42,
    )

    assert first.assignments == second.assignments
    assert first.total_count == 12
    assert first.eligible_count == 10
    assert first.train_count == 8
    assert first.test_count == 2
    assert first.unassigned_count == 2
    assert images[10].image_id not in first.assignments


def test_balanced_split_preserves_both_classes_in_train_and_test(
    tmp_path: Path,
) -> None:
    project, module, _images = create_annotated_project(tmp_path)

    preview = DatasetSplitAssistantService().preview(
        project,
        module.id,
        TaskType.DETECT,
        strategy="balanced",
        train_ratio=80,
        seed=42,
    )

    assert preview.class_distribution["划伤"] == {
        "total": 5,
        "train": 4,
        "test": 1,
    }
    assert preview.class_distribution["凹陷"] == {
        "total": 5,
        "train": 4,
        "test": 1,
    }


def test_count_split_applies_module_assignments_in_one_operation(tmp_path: Path) -> None:
    project, module, images = create_annotated_project(tmp_path)
    service = DatasetSplitAssistantService()
    preview = service.preview(
        project,
        module.id,
        TaskType.DETECT,
        strategy="count",
        train_count=6,
        seed=7,
    )

    service.apply(project, module.id, preview)
    assignments = ModuleDatasetAssignmentService().load(project, module.id)

    assert sum(split == "train" for split in assignments.values()) == 6
    assert sum(split == "test" for split in assignments.values()) == 4
    assert images[10].image_id not in assignments


def test_split_assistant_includes_reviewed_ok_images_as_negative_samples(
    tmp_path: Path,
) -> None:
    project, module, images = create_annotated_project(tmp_path)
    AnnotationReviewService().mark_ok(project, images[10], module.id)

    preview = DatasetSplitAssistantService().preview(
        project,
        module.id,
        TaskType.DETECT,
        strategy="ratio",
        train_ratio=80,
        seed=42,
    )

    assert preview.eligible_count == 11
    assert images[10].image_id in preview.assignments
    assert preview.class_distribution["OK（无缺陷）"]["total"] == 1
    assert images[11].image_id not in preview.assignments


def test_dataset_split_dialog_previews_and_applies_balanced_strategy(
    tmp_path: Path,
) -> None:
    app = application()
    project, module, _images = create_annotated_project(tmp_path)
    dialog = DatasetSplitDialog(project, module.id, TaskType.DETECT)
    applied: list[bool] = []
    dialog.assignmentsApplied.connect(lambda: applied.append(True))

    dialog.strategy_buttons["balanced"].click()

    assert dialog.preview is not None
    assert dialog.preview.strategy == "balanced"
    assert dialog.summary_values["eligible"].text() == "10"
    assert dialog.class_table.rowCount() == 2
    assert dialog.apply_button.isEnabled()

    dialog.apply_split()

    assert applied == [True]
    assert dialog.result() == dialog.Accepted
    assert len(ModuleDatasetAssignmentService().load(project, module.id)) == 10
    dialog.close()
    app.processEvents()
