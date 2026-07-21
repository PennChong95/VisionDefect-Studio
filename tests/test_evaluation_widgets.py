import os
import json
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from PIL import Image
from PyQt5.QtWidgets import QApplication, QTableWidget

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.ui.widgets.evaluation_panel import EvaluationPanel


def application() -> QApplication:
    return QApplication.instance() or QApplication([])


def write_image(path: Path, size: tuple[int, int] = (100, 80)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color="red").save(path)
    return path


def create_evaluable_project(tmp_path: Path):
    source = tmp_path / "source"
    write_image(source / "a.png")
    project = ProjectService().create_project(tmp_path / "workspace", "EvalWidget", TaskType.DETECT)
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


def test_evaluation_panel_runs_evaluation_and_populates_tables(tmp_path: Path) -> None:
    app = application()
    panel = EvaluationPanel(create_evaluable_project(tmp_path))

    report = panel.run_evaluation()

    metric_table = panel.findChild(QTableWidget, "EvaluationMetricTable")
    matrix_table = panel.findChild(QTableWidget, "ConfusionMatrixTable")
    assert report.metrics.precision == 1.0
    assert metric_table.rowCount() >= 4
    assert matrix_table.rowCount() == 1
    assert "Precision" in metric_table.item(0, 0).text()
    app.processEvents()


def test_evaluation_panel_lists_error_samples_for_misses(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "miss.png")
    project = ProjectService().create_project(tmp_path / "workspace", "EvalMissWidget", TaskType.DETECT)
    image = ImageBrowserModel(project).import_folder(source)[0]
    tag = TagService().add_tag(project, name="NG", display_name="NG")
    AnnotationService().add_bbox(project, image, tag, x1=10, y1=10, x2=30, y2=30)
    panel = EvaluationPanel(project)

    panel.run_evaluation()

    assert panel.error_list.count() == 1
    assert "missed" in panel.error_list.item(0).text()
    app.processEvents()
