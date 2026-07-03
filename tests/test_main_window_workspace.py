import os

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from pathlib import Path

from PIL import Image
from PyQt5.QtWidgets import QApplication, QDockWidget, QLabel, QPushButton, QStackedWidget, QToolBar, QWidget

from ai_defect_studio.app.app_context import AppContext
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.ui.dialogs.add_module_dialog import AddModuleDialog
from ai_defect_studio.ui.main_window import MainWindow
from ai_defect_studio.ui.pages.project_workspace_page import ProjectWorkspacePage
from ai_defect_studio.ui.widgets.annotation_manager_panel import AnnotationManagerPanel
from ai_defect_studio.ui.widgets.evaluation_panel import EvaluationPanel
from ai_defect_studio.ui.widgets.image_canvas import ImageCanvas
from ai_defect_studio.ui.widgets.image_list_panel import ImageListPanel
from ai_defect_studio.ui.widgets.model_assistant_panel import ModelAssistantPanel
from ai_defect_studio.ui.widgets.tag_manager_panel import TagManagerPanel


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


def test_project_workspace_uses_aidi_workbench_layout(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("LayoutProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()

    assert page.findChild(QWidget, "ProjectWorkspaceTopBar") is not None
    assert page.findChild(QWidget, "ViewModeToolbar") is not None
    assert page.findChild(QWidget, "ModuleModeToolbar") is not None
    assert page.findChild(QWidget, "WorkspaceToolRail") is not None
    assert page.findChild(QWidget, "WorkspaceCanvasFrame") is not None
    assert page.findChild(QWidget, "WorkspaceImageQueryPanel") is not None
    assert page.findChild(QWidget, "WorkspaceRightPanel") is not None
    assert page.findChild(QWidget, "WorkspaceStageTabs") is not None
    assert window.findChild(QToolBar, "LeftAnnotationToolBar") is None
    assert window.findChild(QDockWidget, "RightStepPanel") is None
    window.close()
    app.processEvents()


def test_project_workspace_project_manager_button_opens_project_manager(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ManagerButtonProject", TaskType.DETECT)
    calls = []

    page = ProjectWorkspacePage(project, on_project_manager=lambda: calls.append("opened"))
    button = page.findChild(QPushButton, "ProjectManagerButton")
    assert button is not None

    button.click()

    assert calls == ["opened"]
    page.close()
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


def test_project_workspace_switches_right_stage_panels(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("StageProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()
    stack = page.findChild(QStackedWidget, "WorkspaceStageStack")
    assert stack is not None

    page.show_stage("training")
    assert stack.currentWidget().objectName() == "TrainingStagePanel"

    page.show_stage("evaluation")
    assert stack.currentWidget().objectName() == "EvaluationStagePanel"

    page.show_stage("annotation")
    assert stack.currentWidget().objectName() == "AnnotationStagePanel"
    window.close()
    app.processEvents()


def test_add_module_dialog_lists_aidi_modules() -> None:
    app = application()
    dialog = AddModuleDialog()

    labels = [button.text() for button in dialog.findChildren(QPushButton)]

    for module_name in [
        "分割",
        "定位",
        "分类",
        "非监督分割",
        "字符识别",
        "非监督分类",
        "检测",
        "装配检查",
        "综合判定节点",
        "区域计算工具",
        "区域建模",
    ]:
        assert any(module_name in label for label in labels)
    assert dialog.findChild(QWidget, "ModulePreviewPanel") is not None
    dialog.close()
    app.processEvents()


def test_add_module_dialog_emits_selected_module() -> None:
    app = application()
    dialog = AddModuleDialog()
    selected = []
    dialog.moduleSelected.connect(selected.append)

    module_button = next(
        button for button in dialog.findChildren(QPushButton) if "定位" in button.text()
    )
    module_button.click()

    assert selected == ["定位"]
    assert dialog.result() == AddModuleDialog.Accepted
    app.processEvents()


def test_project_workspace_adds_and_removes_flow_modules(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ModuleFlowProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()

    assert page.flow_module_names() == ["分割"]

    page.add_flow_module("定位")
    assert page.flow_module_names() == ["分割", "定位"]

    remove_buttons = page.findChildren(QPushButton, "FlowRemoveButton")
    remove_buttons[0].click()
    assert page.flow_module_names() == ["定位"]

    page.insert_flow_module_after(0, "检测")
    assert page.flow_module_names() == ["定位", "检测"]
    window.close()
    app.processEvents()


def test_project_workspace_renders_view_before_each_flow_module(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ViewFlowProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()
    page.add_flow_module("定位")

    view_buttons = page.findChildren(QPushButton, "FlowViewButton")

    assert len(view_buttons) == 2
    assert all(button.text() == "视图" for button in view_buttons)
    view_buttons[1].click()
    assert page.current_view_index() == 1
    window.close()
    app.processEvents()


def test_project_workspace_applies_roi_to_current_and_downstream_modules(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "roi.png", size=(100, 80))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("RoiProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()
    page.add_flow_module("检测")
    image_panel = window.findChild(ImageListPanel, "ImageListPanel")
    imported = image_panel.import_folder(source)
    image_panel.list_widget.setCurrentRow(0)

    original_path = project.root / imported[0].relative_path
    assert page.view_roi(0) == (0, 0, 100, 80)
    assert page.module_input_image_path(0) == original_path
    assert page.module_input_image_path(1) == original_path

    page.select_flow_view(0)
    page.set_current_view_roi(10, 20, 30, 40)
    applied_path = page.apply_current_view_roi()

    assert applied_path is not None
    assert applied_path.is_file()
    assert Image.open(applied_path).size == (30, 40)
    assert page.module_input_image_path(0) == applied_path
    assert page.module_input_image_path(1) == applied_path
    window.close()
    app.processEvents()


def test_project_workspace_switches_between_view_and_module_pages(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("FlowPageProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()
    stack = page.findChild(QStackedWidget, "FlowWorkPageStack")
    assert stack is not None

    view_button = page.findChildren(QPushButton, "FlowViewButton")[0]
    module_button = page.findChildren(QPushButton, "FlowModuleButton")[0]

    view_button.click()
    assert page.current_flow_mode() == "view"
    assert stack.currentWidget().objectName() == "ViewWorkPage"

    module_button.click()
    assert page.current_flow_mode() == "module"
    assert page.current_module_index() == 0
    assert stack.currentWidget().objectName() == "ModuleWorkPage"
    assert page.findChild(QWidget, "ModuleModeToolbar").isHidden() is False
    assert page.findChild(QWidget, "WorkspaceRightPanel").isHidden() is False
    window.close()
    app.processEvents()


def test_view_page_uses_lightweight_view_tools_only(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("LightViewProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()
    page.show_flow_view(0)

    view_page = page.findChild(QWidget, "ViewWorkPage")
    view_toolbar = page.findChild(QWidget, "ViewModeToolbar")
    module_toolbar = page.findChild(QWidget, "ModuleModeToolbar")
    right_panel = page.findChild(QWidget, "WorkspaceRightPanel")

    assert view_page is not None
    assert view_toolbar is not None
    assert not view_toolbar.isHidden()
    assert module_toolbar is not None
    assert module_toolbar.isHidden()
    assert right_panel is not None
    assert right_panel.isHidden()
    assert view_page.findChild(ImageCanvas, "ImageCanvas") is not None
    assert view_page.findChild(QLabel, "ImageInfoCard") is not None
    window.close()
    app.processEvents()


def test_project_workspace_apply_view_jumps_to_module_page(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "jump.png", size=(80, 60))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ApplyJumpProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()
    stack = page.findChild(QStackedWidget, "FlowWorkPageStack")
    image_panel = window.findChild(ImageListPanel, "ImageListPanel")
    image_panel.import_folder(source)
    image_panel.list_widget.setCurrentRow(0)

    page.select_flow_view(0)
    page.set_current_view_roi(5, 5, 20, 20)
    page.apply_current_view_roi()

    assert page.current_flow_mode() == "module"
    assert page.current_module_index() == 0
    assert stack.currentWidget().objectName() == "ModuleWorkPage"
    window.close()
    app.processEvents()


def test_project_workspace_input_plus_adds_parallel_branch(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ParallelProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()

    page.add_parallel_flow_branch("分类")

    assert page.flow_branch_module_names() == [["分割"], ["分类"]]
    assert len(page.findChildren(QWidget, "FlowBranchRow")) == 2
    assert len(page.findChildren(QPushButton, "FlowViewButton")) == 2
    window.close()
    app.processEvents()


def test_flow_branch_modules_are_aligned_with_connectors(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ConnectorProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()
    page.add_parallel_flow_branch("分类")

    rows = page.findChildren(QWidget, "FlowBranchRow")
    connectors = page.findChildren(QWidget, "FlowConnector")
    branch_connectors = page.findChildren(QWidget, "FlowBranchConnector")
    view_buttons = page.findChildren(QPushButton, "FlowViewButton")
    module_buttons = page.findChildren(QPushButton, "FlowModuleButton")

    assert len(rows) == 2
    assert len(connectors) == 2
    assert len(branch_connectors) == 2
    assert {row.minimumHeight() for row in rows} == {44}
    assert all(connector.property("direction") == "forward" for connector in connectors)
    assert all(connector.minimumWidth() == 34 for connector in connectors)
    assert all(connector.minimumWidth() == 32 for connector in branch_connectors)
    assert all(button.height() == 44 for button in view_buttons + module_buttons)
    window.close()
    app.processEvents()


def test_parallel_branches_keep_independent_view_outputs(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "parallel.png", size=(100, 80))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ParallelRoiProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()
    page.add_parallel_flow_branch("分类")
    image_panel = window.findChild(ImageListPanel, "ImageListPanel")
    imported = image_panel.import_folder(source)
    image_panel.list_widget.setCurrentRow(0)
    original_path = project.root / imported[0].relative_path

    page.select_flow_view(0, branch_index=0)
    page.set_current_view_roi(10, 10, 20, 20)
    branch_zero_path = page.apply_current_view_roi()

    assert branch_zero_path is not None
    assert page.module_input_image_path(0, branch_index=0) == branch_zero_path
    assert page.module_input_image_path(0, branch_index=1) == original_path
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
