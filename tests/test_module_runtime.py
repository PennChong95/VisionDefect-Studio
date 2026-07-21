from pathlib import Path

from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.inference import InferenceConfig
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.domain.training import TrainConfig
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.training_service import TrainingService
from ai_defect_studio.services.workflow_service import WorkflowService


class FakeTensor:
    def __init__(self, values):
        self.values = values

    def cpu(self):
        return self

    def numpy(self):
        return self

    def tolist(self):
        return self.values


class FakeBoxes:
    xyxy = FakeTensor([[10, 10, 30, 30]])
    conf = FakeTensor([0.9])
    cls = FakeTensor([0])


class FakePrediction:
    boxes = FakeBoxes()
    masks = None
    names = {0: "scratch"}


class FakeYOLO:
    def __init__(self, model_path: str) -> None:
        self.model_path = model_path

    def train(self, **kwargs):
        save_dir = Path(kwargs["project"]) / kwargs["name"]
        weights = save_dir / "weights"
        weights.mkdir(parents=True, exist_ok=True)
        (weights / "best.pt").write_text("fake-best", encoding="utf-8")
        (weights / "last.pt").write_text("fake-last", encoding="utf-8")
        (save_dir / "results.csv").write_text(
            "epoch,metrics/precision(B),metrics/recall(B),metrics/mAP50(B),metrics/mAP50-95(B)\n"
            "1,0.9,0.8,0.7,0.6\n",
            encoding="utf-8",
        )

        class Result:
            pass

        result = Result()
        result.save_dir = save_dir
        return result

    def predict(self, **_kwargs):
        return [FakePrediction()]


def test_module_training_and_inference_use_independent_runtime_paths(tmp_path: Path) -> None:
    project = ProjectService().create_project(tmp_path / "workspace", "Runtime", TaskType.DETECT)
    workflow_service = WorkflowService()
    workflow = workflow_service.load_or_create(project)
    module = workflow.branches[0].modules[0]
    workflow_service.set_roi(project, workflow, module.id, (10, 10, 60, 50))
    source = tmp_path / "source"
    source.mkdir()
    for index in range(2):
        Image.new("RGB", (100, 80), color=(index * 20, 0, 0)).save(source / f"{index}.png")
    images = ImageBrowserModel(project).import_folder(source)
    tag = TagService().add_tag(project, "scratch", module_id=module.id)
    for image in images:
        AnnotationService().add_bbox(
            project, image, tag, 20, 20, 50, 45, module_id=module.id
        )
    ModuleDatasetAssignmentService().assign(
        project,
        module.id,
        [image.image_id for image in images],
        "train",
    )

    train_config = TrainConfig.default()
    train_config.epochs = 1
    run = TrainingService(yolo_model_cls=FakeYOLO).start_training(
        project,
        train_config,
        module_id=module.id,
        task_type=TaskType.DETECT,
        roi=module.roi,
    )

    assert run.metrics["mAP50"] == 0.7
    model_path = project.root / "modules" / module.id / "models/best.pt"
    assert model_path.is_file()

    results = InferenceService(yolo_model_cls=FakeYOLO).run_batch(
        project,
        InferenceConfig.default(),
        module_id=module.id,
        task_type=TaskType.DETECT,
        roi=module.roi,
    )

    assert len(results) == 2
    assert results[0].objects[0].bbox["x1"] == 20
    assert results[0].objects[0].bbox["y1"] == 20
    assert (project.root / "modules" / module.id / "runs/infer_001/results/0.json").is_file()
    assert (project.root / "modules" / module.id / "runs/infer_001/summary.json").is_file()


def test_training_metrics_use_task_specific_ultralytics_columns(tmp_path: Path) -> None:
    service = TrainingService()
    classification_csv = tmp_path / "classification.csv"
    classification_csv.write_text(
        "epoch,metrics/accuracy_top1,metrics/accuracy_top5,val/loss\n"
        "1,0.75,1.0,0.25\n",
        encoding="utf-8",
    )
    segmentation_csv = tmp_path / "segmentation.csv"
    segmentation_csv.write_text(
        "epoch,metrics/precision(M),metrics/recall(M),metrics/mAP50(M),metrics/mAP50-95(M)\n"
        "1,0.6,0.7,0.8,0.5\n",
        encoding="utf-8",
    )

    assert service.read_ultralytics_metrics(
        classification_csv, task_type=TaskType.CLASSIFY
    ) == {"accuracy_top1": 0.75, "accuracy_top5": 1.0, "val_loss": 0.25}
    assert service.read_ultralytics_metrics(
        segmentation_csv, task_type=TaskType.SEGMENT
    )["mAP50"] == 0.8
