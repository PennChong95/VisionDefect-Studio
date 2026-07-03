import os

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from pathlib import Path

from PIL import Image
from PyQt5.QtWidgets import QApplication, QDockWidget, QToolBar

from ai_defect_studio.app.app_context import AppContext
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.ui.main_window import MainWindow
from ai_defect_studio.ui.pages.project_workspace_page import ProjectWorkspacePage
from ai_defect_studio.ui.widgets.image_canvas import ImageCanvas
from ai_defect_studio.ui.widgets.image_list_panel import ImageListPanel
from ai_defect_studio.ui.widgets.annotation_manager_panel import AnnotationManagerPanel
from ai_defect_studio.ui.widgets.tag_manager_panel import TagManagerPanel
from ai_defect_studio.ui.widgets.model_assistant_panel import ModelAssistantPanel
from ai_defect_studio.ui.widgets.evaluation_panel import EvaluationPanel


def application() -> QApplication:
    return QApplication.instance() or QApplication([])


def write_image(path: Path, size: tuple[int, int] = (48, 24), color: str = "red") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=color).save(path)
    return path


def test_main_window_enters_project_workspace(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("UiProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)

    assert isinstance(window.centralWidget(), ProjectWorkspacePage)
    assert "UiProject" in window.windowTitle()
    assert window.statusBar().currentMessage() == "当前工程: UiProject"
    window.close()
    app.processEvents()


def test_project_workspace_has_left_toolbar_and_right_step_panel(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("LayoutProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)

    left_toolbars = [
        toolbar
        for toolbar in window.findChildren(QToolBar)
        if toolbar.objectName() == "LeftAnnotationToolBar"
    ]
    right_docks = [
        dock
        for dock in window.findChildren(QDockWidget)
        if dock.objectName() == "RightStepPanel"
    ]
    assert len(left_toolbars) == 1
    assert len(right_docks) == 1
    window.close()
    app.processEvents()


def test_project_workspace_imports_and_displays_selected_image(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "display.png", size=(48, 24))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("DisplayProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()
    panel = window.findChild(ImageListPanel, "ImageListPanel")
    canvas = page.findChild(ImageCanvas, "ImageCanvas")
    assert panel is not None
    assert canvas is not None

    imported = panel.import_folder(source)
    panel.list_widget.setCurrentRow(0)

    assert [item.file_name for item in imported] == ["display.png"]
    assert canvas.current_image_path == project.root / imported[0].relative_path
    assert canvas.image_size == (48, 24)
    assert "display.png" in page.image_info_label.text()
    window.close()
    app.processEvents()


def test_right_step_panel_contains_image_list(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("RightListProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    right_dock = window.findChild(QDockWidget, "RightStepPanel")
    image_panel = right_dock.findChild(ImageListPanel, "ImageListPanel")

    assert image_panel is not None
    window.close()
    app.processEvents()


def test_project_workspace_adds_tag_and_annotation_from_right_panel(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "annotate.png", size=(80, 40))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("AnnotateProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    panel = window.findChild(ImageListPanel, "ImageListPanel")
    tag_panel = window.findChild(TagManagerPanel, "TagManagerPanel")
    annotation_panel = window.findChild(AnnotationManagerPanel, "AnnotationManagerPanel")
    canvas = window.findChild(ImageCanvas, "ImageCanvas")
    assert panel is not None
    assert tag_panel is not None
    assert annotation_panel is not None
    assert canvas is not None

    imported = panel.import_folder(source)
    panel.list_widget.setCurrentRow(0)
    tag_panel.name_input.setText("scratch")
    tag_panel.display_name_input.setText("划伤")
    tag_panel.add_tag()
    annotation_panel.refresh()
    annotation_panel.tag_select.setCurrentIndex(0)
    annotation_panel.add_bbox_from_fields(10, 10, 40, 30)

    assert annotation_panel.annotation_list.count() == 1
    assert canvas.overlay_count() == 1
    assert (project.root / "annotations/internal/annotate.json").is_file()
    assert imported[0].image_id == "annotate"
    window.close()
    app.processEvents()


def test_project_workspace_runs_training_and_inference_from_model_assistant(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "infer.png", size=(100, 80))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("TrainInferProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    image_panel = window.findChild(ImageListPanel, "ImageListPanel")
    tag_panel = window.findChild(TagManagerPanel, "TagManagerPanel")
    assistant = window.findChild(ModelAssistantPanel, "ModelAssistantPanel")
    assert image_panel is not None
    assert tag_panel is not None
    assert assistant is not None

    image_panel.import_folder(source)
    tag_panel.name_input.setText("NG")
    tag_panel.display_name_input.setText("NG")
    tag_panel.add_tag()

    train_run = assistant.start_training()
    assistant.show_inference_page()
    infer_results = assistant.run_batch_inference()

    assert train_run.status == "completed"
    assert (project.root / "models/best.pt").is_file()
    assert len(infer_results) == 1
    assert (project.root / "runs/infer_001/results/infer.json").is_file()
    window.close()
    app.processEvents()


def test_project_workspace_runs_evaluation_from_right_panel(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "eval.png", size=(100, 80))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("EvalWorkspaceProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    image_panel = window.findChild(ImageListPanel, "ImageListPanel")
    tag_panel = window.findChild(TagManagerPanel, "TagManagerPanel")
    annotation_panel = window.findChild(AnnotationManagerPanel, "AnnotationManagerPanel")
    assistant = window.findChild(ModelAssistantPanel, "ModelAssistantPanel")
    evaluation_panel = window.findChild(EvaluationPanel, "EvaluationPanel")
    assert evaluation_panel is not None

    image_panel.import_folder(source)
    image_panel.list_widget.setCurrentRow(0)
    tag_panel.name_input.setText("NG")
    tag_panel.display_name_input.setText("NG")
    tag_panel.add_tag()
    annotation_panel.refresh()
    annotation_panel.tag_select.setCurrentIndex(0)
    annotation_panel.add_bbox_from_fields(25, 20, 50, 40)
    assistant.run_batch_inference()
    report = evaluation_panel.run_evaluation()

    assert report.metrics.precision == 1.0
    assert (project.root / "runs/eval_001/evaluation_report.json").is_file()
    window.close()
    app.processEvents()
