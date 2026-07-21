import os
import json

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from pathlib import Path

from PIL import Image
from PyQt5.QtCore import QPointF, Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QComboBox, QDockWidget, QFileDialog, QInputDialog, QLabel, QMessageBox, QPushButton, QSpinBox, QStackedWidget, QToolBar, QWidget

from ai_defect_studio.app.app_context import AppContext
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.annotation_review_service import AnnotationReviewService
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.image_metadata_service import ImageMetadataService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.ui.dialogs.add_module_dialog import AddModuleDialog
from ai_defect_studio.ui.main_window import MainWindow
from ai_defect_studio.ui.module_visuals import module_visual
from ai_defect_studio.ui.pages.project_workspace_page import ProjectWorkspacePage
from ai_defect_studio.ui.pages.welcome_page import WelcomePage
from ai_defect_studio.ui.widgets.annotation_manager_panel import AnnotationManagerPanel
from ai_defect_studio.ui.widgets.design_components import ContentState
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


def test_annotation_workspace_separates_canvas_tools_from_review_actions(
    tmp_path: Path,
) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("AnnotationToolLayout", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.annotation_model.add_tag("defect", "缺陷")
    page.show_flow_module(0)

    rail = page.findChild(QWidget, "WorkspaceToolRail")
    module_toolbar = page.findChild(QWidget, "ModuleModeToolbar")
    rail_tools = rail.findChildren(QPushButton, "RailToolButton")

    assert [button.text() for button in rail_tools] == [
        "V  选择",
        "H  移动",
        "B  矩形",
        "C  圆形笔",
        "L  线性笔",
        "P  钢笔",
        "E  橡皮擦",
    ]
    assert page.select_tool_button is page.rail_select_button
    assert page.bbox_tool_button.isChecked()
    assert page.bbox_free_mode_button.isChecked()
    assert not page.bbox_edit_mode_button.isChecked()
    assert not page.rail_bbox_button.isHidden()
    assert page.rail_circle_button.isHidden()
    assert page.rail_polygon_button.isHidden()
    assert page.rail_brush_button.isHidden()
    assert page.rail_eraser_button.isHidden()
    assert module_toolbar.findChildren(QPushButton, "RailToolButton") == []
    assert page.save_tool_button.text() == "Ctrl+S  保存"
    assert page.save_next_tool_button.text() == "S  保存并下一张"
    assert page.ok_next_tool_button.text() == "D  标记 OK"
    for button in [
        *rail_tools,
        page.save_tool_button,
        page.save_next_tool_button,
        page.ok_next_tool_button,
    ]:
        assert button.sizeHint().width() <= button.width()

    page.close()
    app.processEvents()


def test_annotation_tools_follow_detect_segment_and_classify_modules(
    tmp_path: Path,
) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")

    segment_project = context.create_project("SegmentTools", TaskType.SEGMENT)
    segment_page = ProjectWorkspacePage(segment_project)
    segment_page.resize(1280, 800)
    segment_page.show()
    segment_page.annotation_model.add_tag("defect", "缺陷")
    segment_page.show_flow_module(0)

    assert segment_page.rail_bbox_button.isHidden()
    assert not segment_page.rail_circle_button.isHidden()
    assert not segment_page.rail_polygon_button.isHidden()
    assert not segment_page.rail_brush_button.isHidden()
    assert not segment_page.rail_eraser_button.isHidden()
    assert not segment_page.brush_size_spin.isHidden()
    assert not segment_page.segment_options_toolbar.isHidden()
    assert segment_page.segment_round_mode_button.isChecked()
    assert segment_page.image_canvas.drawing_mode() == "brush"
    assert segment_page.ok_next_tool_button.text() == "标记 OK"
    segment_page.rail_circle_button.click()
    assert segment_page.image_canvas.drawing_mode() == "brush"
    segment_page.rail_brush_button.click()
    assert segment_page.image_canvas.drawing_mode() == "line_brush"
    segment_page.brush_size_spin.setValue(36)
    assert segment_page.image_canvas.brush_size() == 36
    assert segment_page.segment_brush_size_spin.value() == 36
    QTest.keyClick(segment_page.image_canvas, Qt.Key_A)
    assert segment_page.image_canvas.brush_size() == 40
    QTest.keyClick(segment_page.image_canvas, Qt.Key_D)
    assert segment_page.image_canvas.brush_size() == 36
    QTest.keyClick(segment_page.image_canvas, Qt.Key_C)
    assert segment_page.image_canvas.drawing_mode() == "brush"
    QTest.keyClick(segment_page.image_canvas, Qt.Key_L)
    assert segment_page.image_canvas.drawing_mode() == "line_brush"
    QTest.keyClick(segment_page.image_canvas, Qt.Key_M)
    assert segment_page.image_canvas.drawing_mode() == "brush"
    QTest.keyClick(segment_page.image_canvas, Qt.Key_P)
    assert segment_page.image_canvas.drawing_mode() == "polygon"
    assert not segment_page.segment_brush_size_spin.isEnabled()
    assert segment_page.ok_next_tool_button.text() == "D  标记 OK"
    QTest.keyClick(segment_page.image_canvas, Qt.Key_E)
    assert segment_page.image_canvas.drawing_mode() == "eraser"
    assert segment_page.image_canvas.eraser_shape() == "circle"
    assert segment_page.segment_circle_eraser_button.isChecked()
    assert segment_page.segment_brush_size_spin.isEnabled()
    assert segment_page.ok_next_tool_button.text() == "标记 OK"
    QTest.keyClick(segment_page.image_canvas, Qt.Key_A)
    assert segment_page.image_canvas.brush_size() == 40
    QTest.keyClick(segment_page.image_canvas, Qt.Key_D)
    assert segment_page.image_canvas.brush_size() == 36
    segment_page.segment_rectangle_eraser_button.click()
    assert segment_page.image_canvas.drawing_mode() == "eraser"
    assert segment_page.image_canvas.eraser_shape() == "rectangle"
    assert segment_page.segment_rectangle_eraser_button.isChecked()
    assert segment_page.current_workflow_module().segment_eraser_shape == "rectangle"
    QTest.keyClick(segment_page.image_canvas, Qt.Key_A)
    assert segment_page.image_canvas.brush_size() == 40
    QTest.keyClick(segment_page.image_canvas, Qt.Key_D)
    assert segment_page.image_canvas.brush_size() == 36
    QTest.keyClick(segment_page.image_canvas, Qt.Key_BracketRight)
    assert segment_page.image_canvas.brush_size() == 40
    segment_page.close()

    classify_project = context.create_project("ClassifyTools", TaskType.CLASSIFY)
    classify_page = ProjectWorkspacePage(classify_project)
    classify_page.show_flow_module(0)

    assert classify_page.rail_bbox_button.isHidden()
    assert classify_page.rail_circle_button.isHidden()
    assert classify_page.rail_polygon_button.isHidden()
    assert classify_page.rail_brush_button.isHidden()
    assert classify_page.rail_eraser_button.isHidden()
    assert classify_page.brush_size_spin.isHidden()
    classify_page.close()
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


def test_project_workspace_contains_image_selection_errors(
    tmp_path: Path,
    monkeypatch,
) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "broken-selection.png")
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("SelectionFailure", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.image_model.import_folder(source)
    page.image_panel.refresh()
    reported = []

    def raise_during_selection(_image) -> None:
        raise RuntimeError("selection failed")

    monkeypatch.setattr(page, "_display_image", raise_during_selection)
    monkeypatch.setattr(
        "ai_defect_studio.ui.pages.project_workspace_page.report_runtime_exception",
        lambda context, error: reported.append((context, str(error))),
    )

    page.image_panel.list_widget.setCurrentRow(0)

    assert page._image_switch_in_progress is False
    assert page.canvas_empty_state.state == ContentState.ERROR
    assert not page.canvas_empty_state.isHidden()
    assert reported and reported[0][1] == "selection failed"
    page.close()
    app.processEvents()


def test_project_workspace_visible_import_buttons_open_files_and_folders(
    tmp_path: Path,
    monkeypatch,
) -> None:
    app = application()
    file_image = write_image(tmp_path / "source" / "file.png")
    folder = tmp_path / "folder"
    write_image(folder / "folder.jpg", color="blue")
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("VisibleImportProject", TaskType.DETECT)
    window = MainWindow(context)
    window.open_project(project.root)
    page = window.centralWidget()

    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileNames",
        lambda *_args, **_kwargs: ([str(file_image)], ""),
    )
    page.findChild(QPushButton, "ImportImagesButton").click()
    assert page.image_panel.list_widget.count() == 1
    assert page.image_canvas.current_image_path is not None
    assert page.image_canvas.current_image_path.name == "file.png"

    monkeypatch.setattr(
        QFileDialog,
        "getExistingDirectory",
        lambda *_args, **_kwargs: str(folder),
    )
    page.findChild(QPushButton, "ImportFolderButton").click()
    assert page.image_panel.list_widget.count() == 2
    assert window.statusBar().currentMessage() == "已导入 1 张图片"
    window.close()
    app.processEvents()


def test_project_workspace_roi_canvas_and_numeric_controls_stay_in_sync(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "sync.png", size=(120, 90))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("RoiSyncProject", TaskType.DETECT)
    window = MainWindow(context)
    window.open_project(project.root)
    page = window.centralWidget()
    page.image_panel.import_folder(source)
    page.select_flow_view(0)

    page.image_canvas.roiChanged.emit((12, 14, 50, 30))
    assert page.view_roi(0) == (12, 14, 50, 30)
    assert page.findChild(QSpinBox, "RoiX").value() == 12
    assert page.findChild(QSpinBox, "RoiY").value() == 14
    assert page.findChild(QSpinBox, "RoiW").value() == 50
    assert page.findChild(QSpinBox, "RoiH").value() == 30

    page.findChild(QSpinBox, "RoiX").setValue(20)
    assert page.view_roi(0) == (20, 14, 50, 30)
    assert page.image_canvas.current_roi() == (20, 14, 50, 30)
    reloaded = page.workflow_service.load_or_create(project)
    assert reloaded.branches[0].modules[0].roi == (20, 14, 50, 30)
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


def test_project_workspace_filters_images_by_current_module_annotation_status(
    tmp_path: Path,
) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "labeled.png")
    write_image(source / "pending.png", color="blue")
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("FilterProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    images = page.image_panel.import_folder(source)
    tag = page.annotation_model.add_tag("scratch", "划伤")
    page.annotation_model.select_image(images[0])
    page.annotation_model.add_bbox(tag, 2, 2, 20, 18)
    page.refresh_status()

    annotation_filter = page.findChild(QComboBox, "ImageAnnotationFilter")
    annotation_filter.setCurrentText("未标注")

    visible = [
        page.image_panel.list_widget.item(row).text()
        for row in range(page.image_panel.list_widget.count())
        if not page.image_panel.list_widget.item(row).isHidden()
    ]
    assert len(visible) == 1
    assert "pending.png" in visible[0]
    assert page.image_filter_summary.text() == "显示 1 / 2"
    page.close()
    app.processEvents()


def test_project_workspace_switches_legal_canvas_tools_by_module_type(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ToolProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.annotation_model.add_tag("defect", "缺陷")
    page.annotation_panel.refresh()

    assert page.bbox_tool_button.isEnabled()
    assert page.rail_bbox_button.isEnabled()
    assert not page.polygon_tool_button.isEnabled()
    page.bbox_tool_button.click()
    assert page.image_canvas.drawing_mode() == "bbox"
    assert page.bbox_tool_button.isChecked()
    assert page.rail_bbox_button.isChecked()
    page.close()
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


def test_add_module_dialog_disables_modules_not_available_in_first_release() -> None:
    app = application()
    dialog = AddModuleDialog()
    buttons = dialog.findChildren(QPushButton, "ModuleCard")

    supported = next(button for button in buttons if button.text() == "检测")
    unsupported = next(button for button in buttons if "字符识别" in button.text())

    assert supported.isEnabled()
    assert supported.property("supported") is True
    assert not unsupported.isEnabled()
    assert unsupported.property("supported") is False
    assert "暂未实现" in unsupported.text()
    dialog.close()
    app.processEvents()


def test_add_module_dialog_uses_distinct_module_icons_and_colors() -> None:
    app = application()
    dialog = AddModuleDialog()
    buttons = dialog.findChildren(QPushButton, "ModuleCard")

    assert len(buttons) == 11
    assert len({button.property("tone") for button in buttons}) == len(buttons)
    assert len({button.property("moduleColor") for button in buttons}) == len(buttons)
    for button in buttons:
        module_name = str(button.property("moduleName"))
        visual = module_visual(module_name)
        assert button.property("tone") == visual.tone
        assert button.property("moduleColor") == visual.accent
        assert button.property("iconName") == visual.icon
        assert not button.icon().isNull()

    dialog.close()
    app.processEvents()


def test_main_menu_routes_between_welcome_and_current_project(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("MenuProject", TaskType.DETECT)
    window = MainWindow(context)
    window.open_project(project.root)

    assert window.actions["导入图片"].isEnabled()
    assert not window.actions["检查更新"].isEnabled()
    window.actions["欢迎页"].trigger()
    assert isinstance(window.centralWidget(), WelcomePage)
    recent_cards = [
        card
        for card in window.centralWidget().findChildren(QPushButton, "WelcomeProjectCard")
        if card.property("projectPath")
    ]
    assert any(Path(card.property("projectPath")) == project.root for card in recent_cards)

    window.actions["工程视图"].trigger()
    assert isinstance(window.centralWidget(), ProjectWorkspacePage)
    window.close()
    app.processEvents()


def test_project_workspace_adds_and_removes_flow_modules(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ModuleFlowProject", TaskType.DETECT)
    window = MainWindow(context)

    window.open_project(project.root)
    page = window.centralWidget()

    assert page.flow_module_names() == ["检测"]

    page.add_flow_module("定位")
    assert page.flow_module_names() == ["检测", "定位"]

    remove_buttons = page.findChildren(QPushButton, "FlowRemoveButton")
    remove_buttons[0].click()
    assert page.flow_module_names() == ["定位"]

    page.insert_flow_module_after(0, "检测")
    assert page.flow_module_names() == ["定位", "检测"]
    window.close()
    app.processEvents()


def test_flow_add_and_remove_buttons_keep_selection_and_context_consistent(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("InteractiveFlowProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.resize(1280, 800)
    page.show()
    app.processEvents()

    dialogs: list[AddModuleDialog] = []

    def choose_module(module_name: str) -> None:
        def choose() -> None:
            dialog = QApplication.activeModalWidget()
            if isinstance(dialog, AddModuleDialog):
                dialogs.append(dialog)
                button = next(
                    item
                    for item in dialog.findChildren(QPushButton, "ModuleCard")
                    if item.text() == module_name
                )
                button.click()

        QTimer.singleShot(0, choose)

    choose_module("分类")
    page.findChild(QPushButton, "ModuleAddButton").click()

    assert dialogs
    assert page.flow_branch_module_names() == [["检测"], ["分类"]]
    assert page.current_branch_index() == 1
    assert page.current_view_index() == 0
    assert page.current_module_index() == 0
    assert page.current_flow_mode() == "view"
    assert page.right_panel.isHidden()
    app.processEvents()
    rows = page.findChildren(QWidget, "FlowBranchRow")
    assert page.flow_container.width() > 0
    assert page.flow_container.height() > 0
    assert rows[1].y() >= rows[0].y() + rows[0].height()

    choose_module("分割")
    branch_add = next(
        button
        for button in page.findChildren(QPushButton, "FlowAddButton")
        if button.property("branchIndex") == 0 and button.property("insertAfter") == 0
    )
    branch_add.click()

    assert page.flow_branch_module_names() == [["检测", "分割"], ["分类"]]
    assert page.current_branch_index() == 0
    assert page.current_view_index() == 1
    assert page.current_module_index() == 1

    page.show_flow_module(1, branch_index=0)
    removed_id = page.current_module_id()
    remove_inserted = next(
        button
        for button in page.findChildren(QPushButton, "FlowRemoveButton")
        if button.property("branchIndex") == 0 and button.property("removeIndex") == 1
    )
    remove_inserted.click()

    assert page.flow_branch_module_names() == [["检测"], ["分类"]]
    assert page.current_module_id() != removed_id
    assert page.annotation_model.module_id == page.current_module_id()

    remove_parallel = next(
        button
        for button in page.findChildren(QPushButton, "FlowRemoveButton")
        if button.property("branchIndex") == 1 and button.property("removeIndex") == 0
    )
    remove_parallel.click()

    assert page.flow_branch_module_names() == [["检测"]]
    last_remove = page.findChild(QPushButton, "FlowRemoveButton")
    assert last_remove is not None
    assert last_remove.isEnabled()
    last_remove.click()
    assert page.flow_branch_module_names() == []
    assert page.current_flow_mode() == "empty"
    assert page.annotation_model.module_id is None
    assert page.findChild(QLabel, "FlowEmptyHint") is not None
    assert page.findChild(QWidget, "WorkspaceToolRail").isHidden()
    assert not page.findChild(QPushButton, "ApplyModuleButton").isEnabled()
    reloaded = page.workflow_service.load_or_create(project)
    assert reloaded.branches == []
    page.close()

    reopened = ProjectWorkspacePage(project)
    assert reopened.flow_branch_module_names() == []
    assert reopened.current_flow_mode() == "empty"
    choose_module("分类")
    reopened.findChild(QPushButton, "ModuleAddButton").click()
    assert reopened.flow_branch_module_names() == [["分类"]]
    assert reopened.current_flow_mode() == "view"
    assert reopened.current_module_id() == reopened.workflow.branches[0].modules[0].id
    assert not reopened.findChild(QWidget, "WorkspaceToolRail").isHidden()
    apply_button = reopened.findChild(QPushButton, "ApplyModuleButton")
    assert not apply_button.isEnabled()
    assert not apply_button.isHidden()
    reopened.close()
    app.processEvents()


def test_flow_remove_remaps_roi_state_by_module_identity(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "identity.png", size=(120, 90))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("FlowIdentityProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.image_panel.import_folder(source)

    first_id = page.current_module_id()
    page.select_flow_view(0, branch_index=0)
    page.set_current_view_roi(1, 2, 30, 20)
    page.add_flow_module("分类", branch_index=0)
    second_id = page.current_module_id()
    page.set_current_view_roi(10, 12, 40, 30)
    page.add_parallel_flow_branch("分割")
    third_id = page.current_module_id()
    page.set_current_view_roi(20, 22, 50, 40)

    assert len({first_id, second_id, third_id}) == 3
    assert page.remove_flow_module(0, branch_index=0)
    assert page.current_module_id() == third_id
    assert page.view_roi(0, branch_index=0) == (10, 12, 20, 8)
    assert page.view_roi(0, branch_index=1) == (20, 22, 50, 40)

    assert page.remove_flow_module(0, branch_index=0)
    assert page.flow_branch_module_names() == [["分割"]]
    assert page.current_branch_index() == 0
    assert page.current_module_id() == third_id
    assert page.view_roi(0, branch_index=0) == (20, 22, 50, 40)
    page.close()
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
    assert all(button.text().startswith("1  图像预处理  ·") for button in view_buttons)
    assert all("图像预处理" in button.toolTip() for button in view_buttons)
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


def test_flow_module_exposes_training_and_testing_actions(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ModuleActionsProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)

    actions = page.findChildren(QPushButton, "FlowModuleActionButton")
    train_button = next(button for button in actions if button.property("action") == "train")
    test_button = next(button for button in actions if button.property("action") == "test")

    assert train_button.property("iconName") == "training"
    assert test_button.property("iconName") == "test"
    train_button.click()
    assert page.current_flow_mode() == "module"
    assert page.stage_stack.currentIndex() == page._stage_indexes["training"]
    assert page.model_assistant_panel.tabs.currentIndex() == 0

    test_button = next(
        button
        for button in page.findChildren(QPushButton, "FlowModuleActionButton")
        if button.property("action") == "test"
    )
    test_button.click()
    assert page.model_assistant_panel.tabs.currentIndex() == 1
    page.close()
    app.processEvents()


def test_view_preprocessing_state_names_target_and_roi(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "preprocess.png", size=(100, 80))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ViewStateProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)
    page.select_flow_view(0)

    view_button = page.findChild(QPushButton, "FlowViewButton")
    assert view_button.text() == "1  图像预处理  ·  整图  ·  待应用"
    assert "图像预处理" in page.view_context_label.text()
    assert "→  检测" in page.view_context_label.text()
    assert page.apply_button.text() == "应用并进入检测"

    page.set_current_view_roi(10, 12, 40, 30)
    assert view_button.text() == "1  图像预处理  ·  ROI  ·  待应用"
    assert "ROI" in page.view_context_label.text()
    page.close()
    app.processEvents()


def test_detection_bbox_tool_draws_on_workspace_canvas(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "draw_bbox.png", size=(100, 80))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("DrawBboxProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.resize(1280, 800)
    page.show()
    page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)
    page.show_flow_module(0)
    page.annotation_model.add_tag("scratch", "划伤")
    page.annotation_panel.refresh()
    page.bbox_tool_button.click()
    app.processEvents()

    start = page.image_canvas.mapFromScene(QPointF(10, 12))
    end = page.image_canvas.mapFromScene(QPointF(60, 55))
    QTest.mousePress(page.image_canvas.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(page.image_canvas.viewport(), end)
    QTest.mouseRelease(page.image_canvas.viewport(), Qt.LeftButton, pos=end)

    annotations = page.annotation_model.annotations()
    assert len(annotations) == 1
    assert annotations[0].bbox == [10, 12, 60, 55]
    assert page.annotation_model.is_dirty()
    assert page.annotation_save_state_label.text() == "未保存"
    page.close()
    app.processEvents()


def test_segmentation_tools_create_round_line_and_pen_annotations(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "segment_tools.png", size=(120, 100))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("DrawSegmentTools", TaskType.SEGMENT)
    page = ProjectWorkspacePage(project)
    page.resize(1280, 800)
    page.show()
    page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)
    page.show_flow_module(0)
    page.annotation_model.add_tag("defect", "缺陷")
    page.annotation_panel.refresh()
    page.annotation_panel.use_default_tag_checkbox.setChecked(True)
    page.segment_brush_size_spin.setValue(16)
    app.processEvents()
    overlay_refreshes: list[None] = []
    original_refresh = page.refresh_annotation_overlays

    def counted_refresh() -> None:
        overlay_refreshes.append(None)
        original_refresh()

    page.refresh_annotation_overlays = counted_refresh

    page.segment_round_mode_button.click()
    start = page.image_canvas.mapFromScene(QPointF(20, 20))
    end = page.image_canvas.mapFromScene(QPointF(50, 30))
    QTest.mousePress(page.image_canvas.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(page.image_canvas.viewport(), end)
    QTest.mouseRelease(page.image_canvas.viewport(), Qt.LeftButton, pos=end)

    page.segment_line_mode_button.click()
    start = page.image_canvas.mapFromScene(QPointF(60, 20))
    end = page.image_canvas.mapFromScene(QPointF(100, 40))
    QTest.mousePress(page.image_canvas.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(page.image_canvas.viewport(), end)
    QTest.mouseRelease(page.image_canvas.viewport(), Qt.LeftButton, pos=end)

    page.segment_pen_mode_button.click()
    for point in (QPointF(30, 55), QPointF(90, 55), QPointF(60, 85)):
        QTest.mouseClick(
            page.image_canvas.viewport(),
            Qt.LeftButton,
            pos=page.image_canvas.mapFromScene(point),
        )
    QTest.mouseClick(
        page.image_canvas.viewport(),
        Qt.RightButton,
        pos=page.image_canvas.mapFromScene(QPointF(60, 85)),
    )

    annotations = page.annotation_model.annotations()
    assert len(annotations) == 3
    assert all(annotation.points for annotation in annotations)
    assert page.annotation_model.is_dirty()
    assert len(overlay_refreshes) == 3
    page.close()
    app.processEvents()


def test_detection_bbox_modes_switch_persist_and_open_edit_mode(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("DetectionBboxModes", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.resize(1280, 800)
    page.show()
    page.annotation_model.add_tag("defect", "缺陷")
    page.show_flow_module(0)
    app.processEvents()

    assert not page.bbox_options_toolbar.isHidden()
    assert page.bbox_free_mode_button.isChecked()
    assert not page.fixed_bbox_width_spin.isEnabled()
    assert not page.fixed_bbox_height_spin.isEnabled()

    page.bbox_fixed_mode_button.click()
    page.fixed_bbox_width_spin.setValue(128)
    page.fixed_bbox_height_spin.setValue(72)
    module = page.current_workflow_module()

    assert page.image_canvas.drawing_mode() == "fixed_bbox"
    assert page.fixed_bbox_width_spin.isEnabled()
    assert page.fixed_bbox_height_spin.isEnabled()
    assert module.bbox_mode == "fixed"
    assert module.fixed_bbox_size == (128, 72)
    QTest.keyClick(page.image_canvas, Qt.Key_B)
    assert page.image_canvas.drawing_mode() == "fixed_bbox"

    page.bbox_edit_mode_button.click()
    assert page.image_canvas.drawing_mode() == "select"
    assert page.bbox_edit_mode_button.isChecked()

    page.bbox_free_mode_button.click()
    assert page.image_canvas.drawing_mode() == "bbox"
    assert page.current_workflow_module().bbox_mode == "free"
    assert not page.bbox_edit_mode_button.isChecked()
    page.close()
    app.processEvents()


def test_annotation_tool_guides_user_to_create_tag_when_none_exists(
    tmp_path: Path,
) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("MissingTagGuidance", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.resize(1280, 800)
    page.show()
    page.show_flow_module(0)
    app.processEvents()

    page.bbox_tool_button.click()
    app.processEvents()

    assert page.image_canvas.drawing_mode() == "select"
    assert not page.annotation_guidance.isHidden()
    assert "请先创建标签" in page.annotation_guidance.message_label.text()
    assert page.annotation_management_tabs.currentWidget() is page.tag_panel

    page.annotation_model.add_tag("scratch", "划伤")
    page.tag_panel.refresh()
    app.processEvents()
    page.bbox_tool_button.click()

    assert page.annotation_guidance.isHidden()
    assert page.image_canvas.drawing_mode() == "bbox"
    page.close()
    app.processEvents()


def test_save_next_prompts_for_tag_and_restores_next_image_overlays(
    tmp_path: Path,
    monkeypatch,
) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "a.png", size=(100, 80))
    write_image(source / "b.png", size=(100, 80), color="blue")
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("PromptTagOnSave", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.resize(1280, 800)
    page.show()
    images = page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)
    page.show_flow_module(0)
    first_tag = page.annotation_model.add_tag("scratch", "划伤")
    second_tag = page.annotation_model.add_tag("dent", "凹痕")
    page.tag_panel.refresh()
    page.annotation_panel.refresh()
    page.annotation_panel.use_default_tag_checkbox.setChecked(False)
    AnnotationService().add_bbox(
        project,
        images[1],
        first_tag,
        15,
        18,
        45,
        48,
        module_id=page.current_module_id(),
    )
    page._add_canvas_bbox([10, 12, 60, 55])
    page.bbox_fixed_mode_button.click()
    QTest.mouseMove(
        page.image_canvas.viewport(),
        page.image_canvas.mapFromScene(QPointF(50, 40)),
    )
    assert page.image_canvas._preview_item is not None
    monkeypatch.setattr(
        QInputDialog,
        "getItem",
        staticmethod(lambda *_args, **_kwargs: ("凹痕  ·  dent", True)),
    )

    page._save_annotation_and_next()
    app.processEvents()

    assert page.image_panel.list_widget.currentRow() == 1
    assert page.annotation_model.selected_image.image_id == images[1].image_id
    assert page.image_canvas.overlay_count() == 1
    first_annotations = AnnotationService().list_annotations(
        project,
        images[0],
        module_id=page.current_module_id(),
    )
    assert len(first_annotations) == 1
    assert first_annotations[0].class_id == second_tag.id
    assert not page.annotation_model.pending_annotation_ids()
    page.bbox_free_mode_button.click()
    assert page.image_canvas.drawing_mode() == "bbox"
    page.close()
    app.processEvents()


def test_canceling_tag_choice_keeps_current_image_and_unsaved_annotation(
    tmp_path: Path,
    monkeypatch,
) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "a.png", size=(100, 80))
    write_image(source / "b.png", size=(100, 80), color="blue")
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("CancelTagChoice", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.resize(1280, 800)
    page.show()
    images = page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)
    page.show_flow_module(0)
    page.annotation_model.add_tag("scratch", "划伤")
    page.annotation_model.add_tag("dent", "凹痕")
    page.tag_panel.refresh()
    page.annotation_panel.refresh()
    page.annotation_panel.use_default_tag_checkbox.setChecked(False)
    page._add_canvas_bbox([10, 12, 60, 55])
    monkeypatch.setattr(
        QInputDialog,
        "getItem",
        staticmethod(lambda *_args, **_kwargs: ("", False)),
    )

    page.image_panel.list_widget.setCurrentRow(1)
    app.processEvents()

    assert page.image_panel.list_widget.currentRow() == 0
    assert page.annotation_model.selected_image.image_id == images[0].image_id
    assert page.annotation_model.is_dirty()
    assert page.annotation_model.pending_annotation_ids()
    assert "保存已取消" in page.annotation_panel.status_label.text()
    page.close()
    app.processEvents()


def test_detection_bbox_tool_restores_roi_offset_without_visual_shift(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "roi_bbox.png", size=(120, 100))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("RoiBboxProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.resize(1280, 800)
    page.show()
    page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)
    page.select_flow_view(0)
    page.set_current_view_roi(20, 10, 80, 70)
    page.apply_current_view_roi()
    page.annotation_model.add_tag("scratch", "划伤")
    page.annotation_panel.refresh()
    page.bbox_tool_button.click()
    app.processEvents()

    start = page.image_canvas.mapFromScene(QPointF(10, 12))
    end = page.image_canvas.mapFromScene(QPointF(60, 55))
    QTest.mousePress(page.image_canvas.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(page.image_canvas.viewport(), end)
    QTest.mouseRelease(page.image_canvas.viewport(), Qt.LeftButton, pos=end)

    annotation = page.annotation_model.annotations()[0]
    overlay = page.image_canvas._overlay_items[0]
    rectangle = overlay.mapRectToScene(overlay.rect())
    assert annotation.bbox == [30, 22, 80, 65]
    assert [round(rectangle.left()), round(rectangle.top())] == [10, 12]
    page.close()
    app.processEvents()


def test_annotation_shortcuts_save_undo_and_navigate_images(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "a.png", size=(100, 80))
    write_image(source / "b.png", size=(100, 80), color="blue")
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ShortcutProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)
    page.resize(1280, 800)
    page.show()
    page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)
    page.show_flow_module(0)
    page.annotation_model.add_tag("scratch", "划伤")
    page.annotation_panel.refresh()
    QTest.keyClick(page.image_canvas, Qt.Key_B)
    assert page.image_canvas.drawing_mode() == "bbox"
    QTest.keyClick(page.image_canvas, Qt.Key_V)
    assert page.image_canvas.drawing_mode() == "select"
    QTest.keyClick(page.image_canvas, Qt.Key_H)
    assert page.image_canvas.drawing_mode() == "pan"
    page._add_canvas_bbox([10, 12, 60, 55])
    assert page.annotation_model.is_dirty()

    QTest.keyClick(page.image_canvas, Qt.Key_Z, Qt.ControlModifier)
    assert page.annotation_model.annotations() == []
    page._add_canvas_bbox([10, 12, 60, 55])
    QTest.keyClick(page.image_canvas, Qt.Key_S, Qt.ControlModifier)
    assert not page.annotation_model.is_dirty()
    assert page.annotation_save_state_label.text() == "已保存"

    QTest.keyClick(page.image_canvas, Qt.Key_W)
    assert page.image_panel.list_widget.currentRow() == 1
    QTest.keyClick(page.image_canvas, Qt.Key_Q)
    assert page.image_panel.list_widget.currentRow() == 0
    QTest.keyClick(page.image_canvas, Qt.Key_Right)
    assert page.image_panel.list_widget.currentRow() == 1
    QTest.keyClick(page.image_canvas, Qt.Key_Left)
    assert page.image_panel.list_widget.currentRow() == 0
    page.close()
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

    assert page.flow_branch_module_names() == [["检测"], ["分类"]]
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
    assert {row.minimumHeight() for row in rows} == {52}
    assert all(connector.property("direction") == "forward" for connector in connectors)
    assert all(connector.minimumWidth() == 30 for connector in connectors)
    assert all(connector.minimumWidth() == 84 for connector in branch_connectors)
    assert all(button.height() == 52 for button in view_buttons + module_buttons)
    window.close()
    app.processEvents()


def test_selected_modules_keep_distinct_icons_and_colors_in_top_flow(
    tmp_path: Path,
) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("ModuleVisualProject", TaskType.DETECT)
    page = ProjectWorkspacePage(project)

    page.add_flow_module("分割", branch_index=0)
    page.add_parallel_flow_branch("分类")
    buttons = page.findChildren(QPushButton, "FlowModuleButton")
    by_name = {str(button.property("moduleName")): button for button in buttons}

    assert set(by_name) == {"检测", "分割", "分类"}
    assert len({button.property("moduleColor") for button in by_name.values()}) == 3
    for module_name, button in by_name.items():
        visual = module_visual(module_name)
        assert button.property("tone") == visual.tone
        assert button.property("moduleColor") == visual.accent
        assert button.property("iconName") == visual.icon
        assert not button.icon().isNull()

    page.close()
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
    page = window.centralWidget()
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
    assert (
        project.root
        / "modules"
        / page.current_module_id()
        / "annotations/internal/annotate.json"
    ).is_file()
    assert imported[0].image_id == "annotate"
    window.close()
    app.processEvents()


def test_annotation_ok_action_persists_status_and_advances_image(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "a.png")
    write_image(source / "b.png", color="blue")
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("AnnotationOkProject", TaskType.DETECT)
    window = MainWindow(context)
    window.open_project(project.root)
    page = window.centralWidget()
    images = page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)

    page.annotation_panel.ok_next_button.click()
    app.processEvents()

    assert page.image_panel.list_widget.currentRow() == 1
    assert page._image_annotation_status(images[0]) == "OK"
    assert page.image_panel.list_widget.item(0).text().startswith("✓")
    assert AnnotationReviewService().status(
        project,
        images[0],
        page.current_module_id(),
    ) == "ok"
    assert "OK：1" in page.status_summary_label.text()
    window.close()
    app.processEvents()


def test_annotation_tag_visibility_only_changes_canvas_display(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "visible.png", size=(80, 50))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("TagVisibilityProject", TaskType.DETECT)
    window = MainWindow(context)
    window.open_project(project.root)
    page = window.centralWidget()
    page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)
    page.tag_panel.name_input.setText("scratch")
    page.tag_panel.display_name_input.setText("划伤")
    page.tag_panel.add_tag()
    page.annotation_panel.refresh()
    page.annotation_panel.add_bbox_from_fields(10, 10, 40, 30)

    assert page.image_canvas.overlay_count() == 1
    tag_item = page.tag_panel.tag_list.item(0)
    tag_item.setCheckState(Qt.Unchecked)
    app.processEvents()

    assert page.image_canvas.overlay_count() == 0
    assert len(page.annotation_model.annotations()) == 1

    tag_item.setCheckState(Qt.Checked)
    app.processEvents()
    assert page.image_canvas.overlay_count() == 1
    window.close()
    app.processEvents()


def test_project_workspace_assigns_selected_images_to_train_and_test_sets(
    tmp_path: Path,
) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "train.png")
    write_image(source / "test.png", color="blue")
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("DatasetSelectionProject", TaskType.DETECT)
    window = MainWindow(context)
    window.open_project(project.root)
    page = window.centralWidget()
    imported = page.image_panel.import_folder(source)

    first_item = page.image_panel.list_widget.item(0)
    second_item = page.image_panel.list_widget.item(1)
    first_item.setSelected(True)
    page.assign_train_button.click()
    first_item = page.image_panel.list_widget.item(0)
    first_item.setSelected(False)
    second_item = page.image_panel.list_widget.item(1)
    second_item.setSelected(True)
    page.assign_test_button.click()

    assignments = ModuleDatasetAssignmentService().load(
        project,
        page.current_module_id(),
    )
    assert assignments[imported[0].image_id] == "train"
    assert assignments[imported[1].image_id] == "test"
    assert "训练集：1" in page.status_summary_label.text()
    assert "测试集：1" in page.status_summary_label.text()
    assert "[训练]" in page.image_panel.list_widget.item(0).text()
    assert "[测试]" in page.image_panel.list_widget.item(1).text()
    assert page.image_panel.list_widget.contextMenuPolicy() == Qt.CustomContextMenu
    assert page.dataset_split_assistant_button.text() == "数据划分"

    page.image_panel.datasetAssignmentRequested.emit(
        "unassigned",
        [imported[0].image_id],
    )
    assert imported[0].image_id not in ModuleDatasetAssignmentService().load(
        project,
        page.current_module_id(),
    )

    window.close()
    app.processEvents()


def test_project_workspace_blocks_training_and_inference_until_ready(tmp_path: Path) -> None:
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

    try:
        assistant.start_training()
    except ValueError:
        pass
    else:
        raise AssertionError("Expected training without annotations to fail")

    try:
        assistant.run_batch_inference()
    except (FileNotFoundError, ValueError):
        pass
    else:
        raise AssertionError("Expected inference without a trained model to fail")

    assert not any(project.root.rglob("best.pt"))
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
    page = window.centralWidget()
    module_id = page.current_module_id()
    result_dir = project.root / "modules" / module_id / "runs/infer_001/results"
    result_dir.mkdir(parents=True)
    (result_dir / "eval.json").write_text(
        '{"objects":[{"class_name":"NG","confidence":0.95,'
        '"bbox":{"x1":25,"y1":20,"x2":50,"y2":40}}]}',
        encoding="utf-8",
    )
    report = evaluation_panel.run_evaluation()

    assert report.metrics.precision == 1.0
    assert (
        project.root / "modules" / module_id / "runs/eval_001/evaluation_report.json"
    ).is_file()
    window.close()
    app.processEvents()


def test_project_workspace_displays_aggregated_workflow_result(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "workflow.png", size=(100, 80))
    context = AppContext()
    context.open_workspace(tmp_path / "AIProjects")
    project = context.create_project("WorkflowResultProject", TaskType.DETECT)
    window = MainWindow(context)
    window.open_project(project.root)
    page = window.centralWidget()
    imported = page.image_panel.import_folder(source)
    page.image_panel.list_widget.setCurrentRow(0)
    page.add_parallel_flow_branch("分类")
    modules = [branch.modules[0] for branch in page.workflow.branches]
    run_dir = project.root / "runs" / "workflow_infer_001"
    run_dir.mkdir(parents=True)
    (run_dir / "workflow_results.json").write_text(
        json.dumps(
            {
                "status": "completed",
                "images": [
                    {
                        "image_id": imported[0].image_id,
                        "image_name": imported[0].file_name,
                        "result": "NG",
                        "modules": [
                            {
                                "module_id": modules[0].id,
                                "module_name": modules[0].name,
                                "result": {
                                    "result": "NG",
                                    "objects": [
                                        {
                                            "display_name": "scratch",
                                            "confidence": 0.91,
                                            "bbox": {"x1": 10, "y1": 10, "x2": 30, "y2": 30},
                                        }
                                    ],
                                },
                            },
                            {
                                "module_id": modules[1].id,
                                "module_name": modules[1].name,
                                "result": {"result": "OK", "objects": []},
                            },
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    page.show_latest_workflow_result()

    assert page.image_canvas.current_image_path == project.root / imported[0].relative_path
    assert page.image_canvas.overlay_count() == 1
    assert "完整流程结果：NG" in page.image_info_label.text()
    assert modules[0].name in page.image_info_label.text()
    assert modules[1].name in page.image_info_label.text()
    window.close()
    app.processEvents()


def test_image_list_delete_action_cleans_module_data_but_keeps_source(
    tmp_path: Path,
    monkeypatch,
) -> None:
    app = application()
    source = write_image(tmp_path / "source" / "delete.png", size=(100, 80))
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "DeleteFromList",
        TaskType.DETECT,
    )
    page = ProjectWorkspacePage(project)
    image = page.image_panel.import_files([source])[0]
    module_id = page.current_module_id()
    tag = page.annotation_model.add_tag("scratch", "划伤")
    annotation = page.annotation_model.add_bbox(tag, 10, 12, 40, 36)
    ModuleDatasetAssignmentService().assign(
        project,
        module_id,
        {image.image_id},
        "train",
    )
    annotation_path = AnnotationService().annotation_path(
        project,
        image,
        module_id=module_id,
    )
    project_image_path = project.root / image.relative_path
    assert annotation.id
    assert annotation_path.is_file()
    assert project_image_path.is_file()
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.Yes,
    )

    page._handle_image_list_action("delete", [image.image_id])

    assert source.is_file()
    assert not project_image_path.exists()
    assert not annotation_path.exists()
    assert page.image_model.images() == []
    assert ModuleDatasetAssignmentService().load(project, module_id) == {}
    assert page.image_canvas.current_image_path is None
    page.close()
    app.processEvents()


def test_image_list_tag_actions_persist_global_and_module_metadata(
    tmp_path: Path,
    monkeypatch,
) -> None:
    app = application()
    source = write_image(tmp_path / "source" / "tagged.png")
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "TagFromList",
        TaskType.DETECT,
    )
    page = ProjectWorkspacePage(project)
    image = page.image_panel.import_files([source])[0]
    responses = iter(
        [
            ("批次-A, 夜班", True),
            ("边缘, 反光", True),
        ]
    )
    monkeypatch.setattr(
        QInputDialog,
        "getText",
        lambda *_args, **_kwargs: next(responses),
    )

    page._handle_image_list_action("set_image_tags", [image.image_id])
    page._handle_image_list_action("set_view_tags", [image.image_id])

    service = ImageMetadataService()
    assert service.image_tags(project, image.image_id) == ["批次-A", "夜班"]
    assert service.view_tags(
        project,
        page.current_module_id(),
        image.image_id,
    ) == ["边缘", "反光"]
    tooltip = page.image_panel.list_widget.item(0).toolTip()
    assert "图像 Tag：批次-A、夜班" in tooltip
    assert "视图 Tag：边缘、反光" in tooltip
    page.close()
    app.processEvents()
