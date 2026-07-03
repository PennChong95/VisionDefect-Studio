from pathlib import Path

from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.inference import InferenceConfig
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.evaluation_service import EvaluationService
from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService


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
    InferenceService().run_batch(project, InferenceConfig.default())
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
