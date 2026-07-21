from pathlib import Path
import json

from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.evaluation_service import EvaluationService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.workflow_service import WorkflowService


def write_image(path: Path, size: tuple[int, int] = (100, 80)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color="red").save(path)
    return path


def create_evaluation_project(tmp_path: Path):
    source = tmp_path / "source"
    write_image(source / "a.png")
    project = ProjectService().create_project(tmp_path / "workspace", "EvalProject", TaskType.DETECT)
    image = ImageBrowserModel(project).import_folder(source)[0]
    tag = TagService().add_tag(project, name="NG", display_name="NG")
    AnnotationService().add_bbox(project, image, tag, x1=25, y1=20, x2=50, y2=40)
    result_dir = project.root / "runs/infer_001/results"
    result_dir.mkdir(parents=True)
    (result_dir / "a.json").write_text(
        json.dumps(
            {
                "objects": [
                    {
                        "class_name": "NG",
                        "confidence": 0.95,
                        "bbox": {"x1": 25, "y1": 20, "x2": 50, "y2": 40},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return project


def test_evaluation_service_generates_report_metrics_and_files(tmp_path: Path) -> None:
    project = create_evaluation_project(tmp_path)

    report = EvaluationService().evaluate_latest_run(project)

    assert report.metrics.precision == 1.0
    assert report.metrics.recall == 1.0
    assert report.metrics.f1 == 1.0
    assert report.metrics.map50 == 1.0
    assert report.confusion_matrix == {"NG": {"NG": 1}}
    assert (report.report_dir / "evaluation_report.json").is_file()
    assert (report.report_dir / "confusion_matrix.csv").is_file()
    assert (report.report_dir / "pr_curve.csv").is_file()
    assert (report.report_dir / "f1_curve.csv").is_file()


def test_evaluation_service_records_false_negative_samples(tmp_path: Path) -> None:
    source = tmp_path / "source"
    write_image(source / "miss.png")
    project = ProjectService().create_project(tmp_path / "workspace", "MissProject", TaskType.DETECT)
    image = ImageBrowserModel(project).import_folder(source)[0]
    tag = TagService().add_tag(project, name="NG", display_name="NG")
    AnnotationService().add_bbox(project, image, tag, x1=10, y1=10, x2=40, y2=30)

    report = EvaluationService().evaluate_latest_run(project)

    assert report.metrics.false_negatives == 1
    assert report.error_samples[0].kind == "missed"
    assert report.error_samples[0].image_name == "miss.png"
    assert (report.report_dir / "error_samples.json").is_file()


def test_evaluation_service_fails_without_existing_project_images(tmp_path: Path) -> None:
    project = ProjectService().create_project(tmp_path / "workspace", "EmptyEval", TaskType.DETECT)

    try:
        EvaluationService().evaluate_latest_run(project)
    except ValueError as exc:
        assert "images" in str(exc).lower()
    else:
        raise AssertionError("Expected evaluating an empty project to fail")


def test_evaluation_service_includes_native_ultralytics_metrics(tmp_path: Path) -> None:
    project = create_evaluation_project(tmp_path)
    train_dir = project.root / "runs" / "train_001"
    train_dir.mkdir(parents=True)
    (train_dir / "results.csv").write_text(
        "epoch,metrics/precision(B),metrics/recall(B),metrics/mAP50(B),metrics/mAP50-95(B)\n"
        "1,0.8,0.7,0.6,0.5\n",
        encoding="utf-8",
    )
    (train_dir / "confusion_matrix.png").write_bytes(b"png")

    report = EvaluationService().evaluate_latest_run(
        project, task_type=TaskType.DETECT
    )

    assert report.native_metrics["mAP50"] == 0.6
    assert (report.report_dir / "ultralytics" / "confusion_matrix.png").is_file()


class FakeValidationResult:
    def __init__(self, save_dir: Path) -> None:
        self.save_dir = save_dir
        self.results_dict = {
            "metrics/precision(B)": 0.81,
            "metrics/recall(B)": 0.72,
            "metrics/mAP50(B)": 0.63,
            "metrics/mAP50-95(B)": 0.54,
        }


class FakeValidationModel:
    calls: list[dict[str, object]] = []

    def __init__(self, model_path: str) -> None:
        self.model_path = model_path

    def val(self, **kwargs):
        self.__class__.calls.append(kwargs)
        save_dir = Path(str(kwargs["project"])) / str(kwargs["name"])
        save_dir.mkdir(parents=True, exist_ok=True)
        (save_dir / "confusion_matrix.png").write_bytes(b"native")
        return FakeValidationResult(save_dir)


def test_evaluation_runs_native_module_validation_and_loads_report(tmp_path: Path) -> None:
    project = create_evaluation_project(tmp_path)
    module = WorkflowService().load_or_create(project).branches[0].modules[0]
    model_path = project.root / "modules" / module.id / "models" / "best.pt"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_bytes(b"model")
    dataset_root = project.root / "modules" / module.id / "dataset"
    (dataset_root / "images" / "test").mkdir(parents=True, exist_ok=True)
    write_image(dataset_root / "images" / "test" / "sample.png")
    (dataset_root / "dataset.yaml").write_text("path: .\n", encoding="utf-8")
    FakeValidationModel.calls.clear()

    service = EvaluationService(yolo_model_cls=FakeValidationModel)
    report = service.evaluate_latest_run(
        project,
        module_id=module.id,
        task_type=TaskType.DETECT,
    )

    assert report.native_metrics["mAP50"] == 0.63
    assert FakeValidationModel.calls[0]["split"] == "test"
    assert (report.report_dir / "ultralytics" / "confusion_matrix.png").is_file()
    loaded = service.latest_report(project, module_id=module.id)
    assert loaded is not None
    assert loaded.native_metrics == report.native_metrics
