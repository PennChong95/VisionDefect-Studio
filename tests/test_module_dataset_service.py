from pathlib import Path
import json

from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.module_dataset_service import ModuleDatasetService
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.workflow_service import WorkflowService


def write_images(folder: Path, count: int = 10) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        Image.new("RGB", (100, 80), color=(index * 10, 0, 0)).save(folder / f"image_{index}.png")


def create_module_project(
    tmp_path: Path,
    task_type: TaskType = TaskType.DETECT,
    count: int = 10,
):
    project = ProjectService().create_project(tmp_path / "workspace", "Dataset", task_type)
    workflow = WorkflowService().load_or_create(project)
    module = workflow.branches[0].modules[0]
    source = tmp_path / "source"
    write_images(source, count=count)
    images = ImageBrowserModel(project).import_folder(source)
    tag = TagService().add_tag(project, "scratch", "划伤", module_id=module.id)
    return project, module, images, tag


def assign_train_and_test(project, module, images, test_count: int = 2) -> None:
    service = ModuleDatasetAssignmentService()
    boundary = len(images) - test_count if test_count else len(images)
    service.assign(
        project,
        module.id,
        [image.image_id for image in images[:boundary]],
        "train",
    )
    if test_count:
        service.assign(project, module.id, [image.image_id for image in images[boundary:]], "test")


def test_module_dataset_builds_deterministic_detect_splits_with_roi(tmp_path: Path) -> None:
    project, module, images, tag = create_module_project(tmp_path)
    annotation_service = AnnotationService()
    for image in images:
        annotation_service.add_bbox(
            project,
            image,
            tag,
            20,
            15,
            70,
            55,
            module_id=module.id,
        )
    assign_train_and_test(project, module, images)

    service = ModuleDatasetService()
    first = service.prepare(project, module.id, TaskType.DETECT, roi=(10, 10, 60, 50))
    first_manifest = (first.root / "manifest.json").read_text(encoding="utf-8")
    second = service.prepare(project, module.id, TaskType.DETECT, roi=(10, 10, 60, 50))

    assert second.split_counts == {"train": 6, "val": 2, "test": 2}
    assert second.annotation_count == 10
    assert (second.root / "dataset.yaml").is_file()
    assert first_manifest == (second.root / "manifest.json").read_text(encoding="utf-8")
    generated_image = next((second.root / "images/train").glob("*.png"))
    assert Image.open(generated_image).size == (60, 50)
    label = next((second.root / "labels/train").glob("*.txt")).read_text(encoding="utf-8")
    assert label.startswith("0 ")


def test_module_dataset_requires_explicit_training_selection(tmp_path: Path) -> None:
    project, module, images, tag = create_module_project(tmp_path, count=3)
    for image in images:
        AnnotationService().add_bbox(
            project, image, tag, 10, 10, 40, 40, module_id=module.id
        )

    validation = ModuleDatasetService().validate(
        project,
        module.id,
        TaskType.DETECT,
    )

    assert not validation.ready
    assert any("加入当前模块的训练集" in error for error in validation.errors)


def test_parallel_modules_keep_tags_and_annotations_isolated(tmp_path: Path) -> None:
    project, first_module, images, first_tag = create_module_project(tmp_path)
    workflow_service = WorkflowService()
    workflow = workflow_service.load_or_create(project)
    second_module = workflow_service.add_branch(project, workflow, "分类").modules[0]
    second_tag = TagService().add_tag(project, "OK", module_id=second_module.id)

    AnnotationService().add_bbox(
        project, images[0], first_tag, 1, 2, 20, 30, module_id=first_module.id
    )
    AnnotationService().add_classification(
        project, images[0], second_tag, module_id=second_module.id
    )

    assert [tag.name for tag in TagService().list_tags(project, module_id=first_module.id)] == ["scratch"]
    assert [tag.name for tag in TagService().list_tags(project, module_id=second_module.id)] == ["OK"]
    assert AnnotationService().list_annotations(project, images[0], module_id=first_module.id)[0].bbox
    assert (
        AnnotationService().list_annotations(project, images[0], module_id=second_module.id)[0].type.value
        == "classification"
    )


def test_detect_split_keeps_labeled_images_in_train_and_validation(tmp_path: Path) -> None:
    project, module, images, tag = create_module_project(tmp_path)
    service = AnnotationService()
    for image in images[:2]:
        service.add_bbox(project, image, tag, 10, 10, 40, 40, module_id=module.id)
    assign_train_and_test(project, module, images)

    result = ModuleDatasetService().prepare(project, module.id, TaskType.DETECT)
    manifest = json.loads((result.root / "manifest.json").read_text(encoding="utf-8"))

    assert manifest["split_annotation_counts"]["train"] > 0
    assert manifest["split_annotation_counts"]["val"] > 0
    for split in ("train", "val", "test"):
        for image_path in (result.root / "images" / split).glob("*"):
            assert (result.root / "labels" / split / f"{image_path.stem}.txt").is_file()


def test_module_dataset_builds_ultralytics_segment_structure(tmp_path: Path) -> None:
    project, module, images, tag = create_module_project(tmp_path, TaskType.SEGMENT)
    annotation_service = AnnotationService()
    for image in images:
        annotation_service.add_polygon(
            project,
            image,
            tag,
            [(20, 20), (80, 20), (80, 60), (20, 60)],
            module_id=module.id,
        )
    assign_train_and_test(project, module, images)

    result = ModuleDatasetService().prepare(
        project,
        module.id,
        TaskType.SEGMENT,
        roi=(10, 10, 80, 60),
    )

    line = next((result.root / "labels" / "train").glob("*.txt")).read_text(
        encoding="utf-8"
    ).strip()
    values = [float(value) for value in line.split()[1:]]
    assert len(values) >= 6
    assert all(0.0 <= value <= 1.0 for value in values)
    assert '"0": "scratch"' in result.yaml_path.read_text(encoding="utf-8")


def test_module_dataset_builds_ultralytics_classification_structure(tmp_path: Path) -> None:
    project, module, images, first_tag = create_module_project(
        tmp_path, TaskType.CLASSIFY, count=20
    )
    second_tag = TagService().add_tag(project, "ok", "良品", module_id=module.id)
    annotation_service = AnnotationService()
    for index, image in enumerate(images):
        annotation_service.add_classification(
            project,
            image,
            first_tag if index % 2 else second_tag,
            module_id=module.id,
        )
    assign_train_and_test(project, module, images, test_count=4)

    result = ModuleDatasetService().prepare(project, module.id, TaskType.CLASSIFY)

    assert result.split_counts == {"train": 13, "val": 3, "test": 4}
    assert result.annotation_count == len(images)
    assert any((result.root / "train" / "scratch").glob("*.png"))
    assert any((result.root / "train" / "ok").glob("*.png"))
    assert any((result.root / "val" / "scratch").glob("*.png"))
    assert any((result.root / "val" / "ok").glob("*.png"))
    assert any((result.root / "test" / "scratch").glob("*.png"))
    assert any((result.root / "test" / "ok").glob("*.png"))
    assert not (result.root / "images").exists()


def test_classification_validation_rejects_split_that_cannot_cover_all_classes(tmp_path: Path) -> None:
    project, module, images, first_tag = create_module_project(
        tmp_path, TaskType.CLASSIFY, count=10
    )
    second_tag = TagService().add_tag(project, "ok", "良品", module_id=module.id)
    annotation_service = AnnotationService()
    for index, image in enumerate(images):
        annotation_service.add_classification(
            project,
            image,
            first_tag if index % 2 else second_tag,
            module_id=module.id,
        )

    ModuleDatasetAssignmentService().assign(
        project,
        module.id,
        [image.image_id for image in images[:4]],
        "train",
    )
    validation = ModuleDatasetService().validate(
        project,
        module.id,
        TaskType.CLASSIFY,
        ratios=(70, 20, 10),
    )

    assert not validation.ready
    assert any("验证集容量不足" in error for error in validation.errors)


def test_unassigned_images_never_enter_module_dataset(tmp_path: Path) -> None:
    project, module, images, tag = create_module_project(tmp_path, count=6)
    annotation_service = AnnotationService()
    for image in images:
        annotation_service.add_bbox(
            project, image, tag, 10, 10, 40, 40, module_id=module.id
        )
    assignments = ModuleDatasetAssignmentService()
    assignments.assign(
        project,
        module.id,
        [image.image_id for image in images[:3]],
        "train",
    )
    assignments.assign(project, module.id, [images[3].image_id], "test")

    result = ModuleDatasetService().prepare(project, module.id, TaskType.DETECT)
    manifest = json.loads((result.root / "manifest.json").read_text(encoding="utf-8"))

    assert {item["image_id"] for item in manifest["images"]} == {
        image.image_id for image in images[:4]
    }
    assert not any((result.root / "images/train").glob(f"{images[3].image_id}.*"))
    assert not any((result.root / "images/val").glob(f"{images[3].image_id}.*"))
    assert any((result.root / "images/test").glob(f"{images[3].image_id}.*"))
    assert images[4].image_id not in {item["image_id"] for item in manifest["images"]}


def test_dataset_assignments_are_isolated_by_module(tmp_path: Path) -> None:
    project, first_module, images, _tag = create_module_project(tmp_path, count=3)
    workflow = WorkflowService().load_or_create(project)
    second_module = WorkflowService().add_branch(project, workflow, "分类").modules[0]
    service = ModuleDatasetAssignmentService()

    service.assign(project, first_module.id, [images[0].image_id], "train")
    service.assign(project, second_module.id, [images[0].image_id], "test")

    assert service.load(project, first_module.id) == {images[0].image_id: "train"}
    assert service.load(project, second_module.id) == {images[0].image_id: "test"}
