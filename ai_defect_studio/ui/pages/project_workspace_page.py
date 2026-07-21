from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from PyQt5.QtCore import QEvent, QPoint, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPalette, QPen, QPixmap, QPolygon
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel
from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.app.runtime_diagnostics import report_runtime_exception
from ai_defect_studio.domain.annotation import AnnotationType
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.domain.workflow import WorkflowModule
from ai_defect_studio.services.workflow_service import WorkflowService
from ai_defect_studio.services.annotation_review_service import AnnotationReviewService
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.image_metadata_service import ImageMetadataService
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.prediction_annotation_service import (
    PredictionAnnotationService,
)
from ai_defect_studio.services.selected_image_export_service import (
    SelectedImageExportService,
)
from ai_defect_studio.ui.dialogs.add_module_dialog import AddModuleDialog
from ai_defect_studio.ui.dialogs.dataset_split_dialog import DatasetSplitDialog
from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.ui.module_visuals import module_visual
from ai_defect_studio.ui.widgets.annotation_manager_panel import AnnotationManagerPanel
from ai_defect_studio.ui.widgets.evaluation_panel import EvaluationPanel
from ai_defect_studio.ui.widgets.image_canvas import ImageCanvas
from ai_defect_studio.ui.widgets.image_list_panel import ImageListPanel
from ai_defect_studio.ui.widgets.model_assistant_panel import ModelAssistantPanel
from ai_defect_studio.ui.widgets.tag_manager_panel import TagManagerPanel
from ai_defect_studio.ui.widgets.design_components import (
    ContentState,
    ContentStateView,
    InlineBanner,
    set_button_variant,
)


class FlowConnector(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FlowConnector")
        self.setProperty("direction", "forward")
        self.setMinimumWidth(30)
        self.setMaximumWidth(30)
        self.setFixedHeight(52)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        color = self.palette().color(QPalette.Mid)
        pen = QPen(color, 2)
        painter.setPen(pen)
        mid_y = self.height() // 2
        painter.drawLine(0, mid_y, self.width() - 8, mid_y)
        painter.setBrush(color)
        painter.drawPolygon(
            QPolygon(
                [
                    QPoint(self.width() - 8, mid_y - 5),
                    QPoint(self.width() - 1, mid_y),
                    QPoint(self.width() - 8, mid_y + 5),
                ]
            )
        )


class FlowBranchConnector(QFrame):
    def __init__(self, branch_index: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.branch_index = branch_index
        self.setObjectName("FlowBranchConnector")
        self.setProperty("branchIndex", branch_index)
        self.setToolTip("主流程" if branch_index == 0 else f"并行分支 {branch_index + 1}")
        self.setMinimumWidth(84)
        self.setMaximumWidth(84)
        self.setFixedHeight(52)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        line_color = self.palette().color(QPalette.Mid)
        text_color = self.palette().color(QPalette.Text)
        fill_color = self.palette().color(QPalette.AlternateBase)
        painter.setPen(QPen(line_color, 2))
        mid_y = self.height() // 2
        line_start = 68
        if self.branch_index > 0:
            painter.drawLine(5, 0, 5, mid_y)
            painter.drawLine(5, mid_y, 12, mid_y)
        badge = self.rect().adjusted(8, 12, -16, -12)
        painter.setPen(QPen(line_color, 1))
        painter.setBrush(fill_color)
        painter.drawRoundedRect(badge, 4, 4)
        painter.setPen(text_color)
        branch_code = (
            chr(ord("A") + self.branch_index)
            if self.branch_index < 26
            else str(self.branch_index + 1)
        )
        painter.drawText(
            badge,
            Qt.AlignCenter,
            f"{branch_code}  {'主线' if self.branch_index == 0 else '并行'}",
        )
        painter.setPen(QPen(line_color, 2))
        painter.drawLine(line_start, mid_y, self.width(), mid_y)


class ToolOptionSpinBox(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class ProjectWorkspacePage(QWidget):
    def __init__(
        self,
        project: Project,
        parent: QWidget | None = None,
        on_project_manager=None,
    ) -> None:
        super().__init__(parent)
        self.project = project
        self.setAcceptDrops(True)
        self.on_project_manager = on_project_manager
        self.workflow_service = WorkflowService()
        self.workflow = self.workflow_service.load_or_create(project)
        self.image_model = ImageBrowserModel(project)
        initial_module = (
            self.workflow.branches[0].modules[0]
            if self.workflow.branches and self.workflow.branches[0].modules
            else None
        )
        self.annotation_model = AnnotationManagerModel(
            project,
            module_id=initial_module.id if initial_module is not None else None,
        )
        self.setObjectName("ProjectWorkspacePage")

        self._stage_indexes: dict[str, int] = {}
        self._stage_buttons: dict[str, QPushButton] = {}
        self._flow_modules: list[str] = []
        self._flow_branches: list[list[str]] = []
        self._flow_module_ids: list[list[str]] = []
        self._sync_flow_cache()
        self._current_image: ImageItem | None = None
        self._current_branch_index = 0
        self._current_view_index = 0
        self._current_module_index = 0
        self._current_flow_mode = "view" if initial_module is not None else "empty"
        self._view_rois: dict[tuple[int, int], tuple[int, int, int, int]] = {}
        self._applied_view_outputs: dict[tuple[int, int], Path] = {}
        self._image_panel_override: bool | None = None
        self._dataset_assignment_cache: tuple[str, dict[str, str]] | None = None
        self._annotation_review_cache: tuple[str, dict[str, str]] | None = None
        self._image_metadata_cache: dict[str, object] | None = None
        self._responsive_bucket = ""
        self._bbox_options_syncing = False
        self._segment_options_syncing = False
        self._image_switch_in_progress = False
        self._load_persisted_rois()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_top_bar())
        root.addWidget(self._build_workbench(), 1)
        root.addWidget(self._build_status_bar())

        self.image_canvas.imageInfoChanged.connect(self.image_info_label.setText)
        self.image_canvas.bboxCreated.connect(self._add_canvas_bbox)
        self.image_canvas.polygonCreated.connect(self._add_canvas_polygon)
        self.image_canvas.annotationDeleteRequested.connect(self._delete_canvas_annotation)
        self.image_canvas.annotationGeometryChanged.connect(self._update_canvas_annotation)
        self.image_canvas.annotationPartsChanged.connect(self._replace_canvas_annotation_parts)
        self.image_canvas.roiChanged.connect(self._canvas_roi_changed)
        self.rail_select_button.clicked.connect(lambda: self._activate_canvas_tool("select"))
        self.rail_bbox_button.clicked.connect(self._activate_detection_bbox_tool)
        self.rail_circle_button.clicked.connect(
            lambda: self._set_segmentation_tool_mode("round_brush")
        )
        self.rail_brush_button.clicked.connect(
            lambda: self._set_segmentation_tool_mode("line_brush")
        )
        self.rail_polygon_button.clicked.connect(
            lambda: self._set_segmentation_tool_mode("pen_fill")
        )
        self.rail_eraser_button.clicked.connect(self._activate_segmentation_eraser_tool)
        self.rail_pan_button.clicked.connect(lambda: self._activate_canvas_tool("pan"))
        self.brush_size_spin.valueChanged.connect(
            self._segmentation_brush_size_changed
        )
        self.rail_info_button.clicked.connect(
            lambda: self.image_info_label.setVisible(not self.image_info_label.isVisible())
        )
        self.fit_canvas_button.clicked.connect(self.image_canvas.fit_image)
        self.refresh_canvas_button.clicked.connect(self._refresh_current_image)
        self.undo_tool_button.clicked.connect(self._undo_annotation)
        self.redo_tool_button.clicked.connect(self._redo_annotation)
        self.save_next_tool_button.clicked.connect(self._save_annotation_and_next)
        self.ok_next_tool_button.clicked.connect(self._mark_current_image_ok_and_next)
        self._activate_canvas_tool("pan")
        self.image_panel.imageSelected.connect(self.display_image)
        self.image_panel.imagesImported.connect(self._images_imported)
        self.image_panel.set_annotation_status_provider(self._image_annotation_status)
        self.image_panel.set_dataset_split_provider(self._image_dataset_split)
        self.image_panel.set_metadata_tag_provider(self._image_metadata_tags)
        self.image_panel.annotationActionRequested.connect(
            self._handle_annotation_image_action
        )
        self.tag_panel.tag_list.model().rowsInserted.connect(self._tags_changed)
        self.tag_panel.tag_list.model().rowsRemoved.connect(self._tags_changed)
        self.tag_panel.tagVisibilityChanged.connect(
            lambda *_args: self.refresh_annotation_overlays()
        )
        self.tag_panel.tagSelected.connect(self.annotation_panel.select_tag)
        self.annotation_panel.annotation_list.model().rowsInserted.connect(
            lambda *_args: self.refresh_annotation_overlays()
        )
        self.annotation_panel.annotationsChanged.connect(self._annotation_changed)
        self.annotation_panel.saveRequested.connect(self._save_annotation)
        self.annotation_panel.saveAndNextRequested.connect(self._save_annotation_and_next)
        self.annotation_panel.markOkAndNextRequested.connect(
            self._mark_current_image_ok_and_next
        )
        self.annotation_panel.clearRequested.connect(self._clear_current_annotations)
        self.toolbar_default_tag_checkbox.toggled.connect(
            self.annotation_panel.use_default_tag_checkbox.setChecked
        )
        self.annotation_panel.use_default_tag_checkbox.toggled.connect(
            self.toolbar_default_tag_checkbox.setChecked
        )
        self.toolbar_tag_combo.currentIndexChanged.connect(
            self._toolbar_tag_selected
        )
        self.annotation_panel.tag_select.currentIndexChanged.connect(
            self._refresh_toolbar_tag_selector
        )
        self._refresh_toolbar_tag_selector()
        if initial_module is not None:
            self.annotation_panel.set_task_type(initial_module.task_type)
            self._set_annotation_tools_for_task(initial_module.task_type)
            self._sync_bbox_tool_options(initial_module)
            self._sync_segmentation_tool_options(initial_module)
            self.model_assistant_panel.set_module_context(
                initial_module.id,
                initial_module.task_type,
                self.workflow_service.effective_roi(self.workflow, initial_module.id),
            )
            self.evaluation_panel.set_module_context(initial_module.id, initial_module.task_type)
        else:
            self._clear_module_context()
        self.model_assistant_panel.jobFinished.connect(self._model_job_finished)
        self.model_assistant_panel.datasetAssignmentsChanged.connect(
            self._dataset_split_applied
        )
        self.evaluation_panel.errorSampleSelected.connect(self.select_image_by_name)
        self.show_stage("annotation")
        self._sync_work_mode_chrome()
        self.image_panel.refresh()
        self.refresh_status()
        self._apply_responsive_layout(force=True)
        for widget in [self, *self.findChildren(QWidget)]:
            widget.installEventFilter(self)

    def _build_top_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("ProjectWorkspaceTopBar")
        bar.setMinimumHeight(86)
        bar.setMaximumHeight(158)
        self.project_top_bar = bar
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        project_button = QPushButton("工程管理")
        project_button.setObjectName("ProjectManagerButton")
        project_button.setMinimumSize(124, 40)
        declare_icon(project_button, "project")
        project_button.setProperty("iconOnPrimary", True)
        if self.on_project_manager is not None:
            project_button.clicked.connect(self.on_project_manager)
        selector = QComboBox()
        selector.setObjectName("ProjectModeSelector")
        selector.addItem(self.project.name)
        selector.setMinimumSize(160, 40)
        selector.setMaximumWidth(220)
        self.input_button = QPushButton("输入")
        self.input_button.setObjectName("InputModeButton")
        self.input_button.setFixedSize(62, 40)
        self.input_button.setToolTip("导入图片文件夹")
        self.input_button.clicked.connect(self.import_image_folder)
        add_button = QPushButton()
        add_button.setObjectName("ModuleAddButton")
        add_button.setFixedSize(36, 40)
        add_button.setToolTip("添加并行检测分支")
        declare_icon(add_button, "add")
        add_button.clicked.connect(lambda: self.show_add_module_dialog(parallel_branch=True))

        self.flow_container = QFrame()
        self.flow_container.setObjectName("FlowModuleStrip")
        self.flow_layout = QVBoxLayout(self.flow_container)
        self.flow_layout.setContentsMargins(0, 0, 0, 0)
        self.flow_layout.setSpacing(8)
        self.flow_layout.setSizeConstraint(QLayout.SetFixedSize)

        self.flow_scroll = QScrollArea()
        self.flow_scroll.setObjectName("FlowModuleScroll")
        self.flow_scroll.setFrameShape(QFrame.NoFrame)
        self.flow_scroll.setWidgetResizable(False)
        self.flow_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.flow_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.flow_scroll.setMinimumWidth(260)
        self.flow_scroll.setMinimumHeight(66)
        self.flow_scroll.setMaximumHeight(138)
        self.flow_scroll.setWidget(self.flow_container)

        self.apply_button = QPushButton("应用并进入模块")
        self.apply_button.setObjectName("ApplyModuleButton")
        self.apply_button.setFixedSize(142, 40)
        declare_icon(self.apply_button, "apply")
        self.apply_button.setProperty("iconOnPrimary", True)
        self.apply_button.clicked.connect(self.apply_current_view_roi)

        layout.addWidget(project_button)
        layout.addWidget(selector)
        layout.addWidget(self.input_button)
        layout.addWidget(add_button)
        layout.addSpacing(10)
        layout.addWidget(self.flow_scroll, 1)
        layout.addWidget(self.apply_button)
        self._render_flow_modules()
        return bar

    def _build_workbench(self) -> QFrame:
        workbench = QFrame()
        workbench.setObjectName("WorkspaceWorkbench")
        layout = QHBoxLayout(workbench)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        left = QFrame()
        left.setObjectName("WorkspaceMainArea")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        self.view_mode_toolbar = self._build_view_mode_toolbar()
        self.module_mode_toolbar = self._build_mode_toolbar()
        self.bbox_options_toolbar = self._build_bbox_options_toolbar()
        self.segment_options_toolbar = self._build_segment_options_toolbar()
        left_layout.addWidget(self.view_mode_toolbar)
        left_layout.addWidget(self.module_mode_toolbar)
        left_layout.addWidget(self.bbox_options_toolbar)
        left_layout.addWidget(self.segment_options_toolbar)
        left_layout.addWidget(self._build_canvas_area(), 1)

        left.setMinimumWidth(560)
        self.image_query_panel = self._build_image_query_panel()
        self.right_panel = self._build_right_panel()

        self.workspace_splitter = QSplitter(Qt.Horizontal)
        self.workspace_splitter.setObjectName("WorkspaceSplitter")
        self.workspace_splitter.setChildrenCollapsible(True)
        self.workspace_splitter.addWidget(left)
        self.workspace_splitter.addWidget(self.image_query_panel)
        self.workspace_splitter.addWidget(self.right_panel)
        self.workspace_splitter.setStretchFactor(0, 1)
        self.workspace_splitter.setStretchFactor(1, 0)
        self.workspace_splitter.setStretchFactor(2, 0)
        layout.addWidget(self.workspace_splitter)
        return workbench

    def _build_view_mode_toolbar(self) -> QWidget:
        toolbar = QScrollArea()
        toolbar.setObjectName("ViewModeToolbar")
        toolbar.setFrameShape(QFrame.NoFrame)
        toolbar.setWidgetResizable(False)
        toolbar.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        toolbar.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        toolbar.setFixedHeight(46)
        content = QFrame()
        content.setObjectName("ViewModeToolbarContent")
        layout = QHBoxLayout(content)
        layout.setContentsMargins(4, 4, 8, 4)
        layout.setSpacing(8)

        info = QPushButton()
        info.setObjectName("IconToolButton")
        info.setFixedSize(34, 32)
        info.setToolTip("图像信息")
        declare_icon(info, "info")
        view_combo = QComboBox()
        view_combo.setObjectName("ViewPresetCombo")
        view_combo.addItems(["默认", "整图", "ROI"])
        view_combo.setFixedSize(92, 30)
        view_combo.currentTextChanged.connect(self._view_preset_changed)
        layout.addWidget(info)
        layout.addWidget(view_combo)
        layout.addWidget(QLabel("ROI"))

        self.roi_draw_button = QPushButton("绘制")
        self.roi_draw_button.setObjectName("RoiDrawButton")
        self.roi_draw_button.setCheckable(True)
        self.roi_draw_button.setChecked(True)
        self.roi_draw_button.setToolTip("在画布上拖动绘制 ROI；选中后可移动和缩放")
        declare_icon(self.roi_draw_button, "view")
        self.roi_draw_button.clicked.connect(lambda: self.image_canvas.set_drawing_mode("roi"))
        layout.addWidget(self.roi_draw_button)

        full_image_button = QPushButton("整图")
        full_image_button.setObjectName("RoiFullImageButton")
        full_image_button.setToolTip("将当前视图恢复为整幅图像")
        declare_icon(full_image_button, "fa5s.expand")
        full_image_button.clicked.connect(self.reset_current_view_roi)
        layout.addWidget(full_image_button)

        scale_combo = QComboBox()
        scale_combo.addItems(["按比例", "原始尺寸", "适应窗口"])
        scale_combo.setFixedSize(92, 30)
        layout.addWidget(scale_combo)
        for label, name, attribute in [
            ("X", "RoiX", "roi_x_spin"),
            ("Y", "RoiY", "roi_y_spin"),
            ("宽", "RoiW", "roi_w_spin"),
            ("高", "RoiH", "roi_h_spin"),
        ]:
            layout.addWidget(QLabel(label))
            spinbox = self._roi_spinbox(name)
            spinbox.setFixedWidth(82)
            setattr(self, attribute, spinbox)
            spinbox.valueChanged.connect(self._view_roi_controls_changed)
            layout.addWidget(spinbox)
        self.roi_summary_label = QLabel("整图")
        self.roi_summary_label.setProperty("muted", True)
        layout.addWidget(self.roi_summary_label)
        layout.addStretch(1)
        content.adjustSize()
        toolbar.setWidget(content)
        return toolbar

    def _build_mode_toolbar(self) -> QWidget:
        toolbar = QScrollArea()
        toolbar.setObjectName("ModuleModeToolbar")
        toolbar.setFrameShape(QFrame.NoFrame)
        toolbar.setWidgetResizable(True)
        toolbar.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        toolbar.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        toolbar.setFixedHeight(56)
        content = QFrame()
        content.setObjectName("ModuleModeToolbarContent")
        content.setMinimumWidth(960)
        layout = QHBoxLayout(content)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(8)

        self.toolbar_tag_combo = QComboBox()
        self.toolbar_tag_combo.setObjectName("ToolbarAnnotationTag")
        self.toolbar_tag_combo.setMinimumWidth(120)
        self.toolbar_tag_combo.setMaximumWidth(180)
        self.toolbar_tag_combo.setToolTip("选择下一条标注使用的标签")
        layout.addWidget(self.toolbar_tag_combo)
        self.toolbar_default_tag_checkbox = QCheckBox("连续使用")
        self.toolbar_default_tag_checkbox.setObjectName("ToolbarDefaultAnnotationTag")
        self.toolbar_default_tag_checkbox.setToolTip(
            "开启后连续使用当前标签；关闭时，多标签工程会在保存前确认标签"
        )
        layout.addWidget(self.toolbar_default_tag_checkbox)
        layout.addWidget(self._toolbar_separator())

        self.fit_canvas_button = QPushButton()
        self.fit_canvas_button.setObjectName("IconToolButton")
        self.fit_canvas_button.setFixedSize(34, 34)
        self.fit_canvas_button.setToolTip("适应窗口 (0)")
        declare_icon(self.fit_canvas_button, "fa5s.expand")
        layout.addWidget(self.fit_canvas_button)
        self.refresh_canvas_button = QPushButton()
        self.refresh_canvas_button.setObjectName("IconToolButton")
        self.refresh_canvas_button.setFixedSize(34, 34)
        self.refresh_canvas_button.setToolTip("刷新当前图片和标注")
        declare_icon(self.refresh_canvas_button, "refresh")
        layout.addWidget(self.refresh_canvas_button)
        self.image_panel_toggle = QPushButton()
        self.image_panel_toggle.setObjectName("IconToolButton")
        self.image_panel_toggle.setFixedSize(34, 34)
        self.image_panel_toggle.setToolTip("显示或隐藏图片列表")
        declare_icon(self.image_panel_toggle, "image")
        self.image_panel_toggle.clicked.connect(self._toggle_image_panel)
        layout.addWidget(self.image_panel_toggle)
        layout.addWidget(self._toolbar_separator())

        self.undo_tool_button = QPushButton()
        self.undo_tool_button.setObjectName("IconToolButton")
        self.undo_tool_button.setFixedSize(34, 34)
        self.undo_tool_button.setToolTip("撤销标注 (Ctrl+Z)")
        declare_icon(self.undo_tool_button, "undo")
        layout.addWidget(self.undo_tool_button)
        self.redo_tool_button = QPushButton()
        self.redo_tool_button.setObjectName("IconToolButton")
        self.redo_tool_button.setFixedSize(34, 34)
        self.redo_tool_button.setToolTip("重做标注 (Ctrl+Shift+Z)")
        declare_icon(self.redo_tool_button, "redo")
        layout.addWidget(self.redo_tool_button)
        layout.addStretch(1)

        self.annotation_save_state_label = QLabel("已保存")
        self.annotation_save_state_label.setObjectName("AnnotationSaveState")
        self.annotation_save_state_label.setProperty("saved", True)
        layout.addWidget(self.annotation_save_state_label)
        self.save_tool_button = QPushButton("Ctrl+S  保存")
        self.save_tool_button.setObjectName("AnnotationSaveButton")
        self.save_tool_button.setFixedSize(130, 34)
        self.save_tool_button.setToolTip("保存当前图片标注 (Ctrl+S)")
        declare_icon(self.save_tool_button, "save")
        self.save_tool_button.clicked.connect(self._save_annotation)
        self.save_next_tool_button = QPushButton("S  保存并下一张")
        self.save_next_tool_button.setObjectName("AnnotationSaveNextButton")
        self.save_next_tool_button.setFixedSize(170, 34)
        set_button_variant(self.save_next_tool_button, "primary")
        self.save_next_tool_button.setToolTip("保存当前标注并跳转下一张 (S)")
        declare_icon(self.save_next_tool_button, "fa5s.file-export")
        self.ok_next_tool_button = QPushButton("D  标记 OK")
        self.ok_next_tool_button.setObjectName("AnnotationOkNextButton")
        self.ok_next_tool_button.setFixedSize(140, 34)
        self.ok_next_tool_button.setToolTip("将当前图片确认为 OK 并跳转下一张 (D)")
        declare_icon(self.ok_next_tool_button, "success")
        layout.addWidget(self.save_tool_button)
        layout.addWidget(self.save_next_tool_button)
        layout.addWidget(self.ok_next_tool_button)
        content.adjustSize()
        toolbar.setWidget(content)
        return toolbar

    @staticmethod
    def _toolbar_separator() -> QFrame:
        separator = QFrame()
        separator.setObjectName("AnnotationToolbarSeparator")
        separator.setFrameShape(QFrame.VLine)
        separator.setFixedSize(1, 28)
        return separator

    def _build_bbox_options_toolbar(self) -> QFrame:
        toolbar = QFrame()
        toolbar.setObjectName("DetectionBBoxOptionsBar")
        toolbar.setFixedHeight(46)
        layout = QHBoxLayout(toolbar)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(7)

        title = QLabel("矩形模式")
        title.setObjectName("DetectionBBoxOptionsTitle")
        layout.addWidget(title)
        mode_group = QButtonGroup(toolbar)
        mode_group.setExclusive(True)
        self.bbox_free_mode_button = QPushButton("自由框")
        self.bbox_free_mode_button.setObjectName("BBoxFreeModeButton")
        self.bbox_free_mode_button.setCheckable(True)
        self.bbox_free_mode_button.setChecked(True)
        self.bbox_free_mode_button.setFixedHeight(34)
        self.bbox_free_mode_button.setToolTip("按住鼠标左键拖动，自由确定矩形框尺寸")
        declare_icon(self.bbox_free_mode_button, "bbox_free")
        self.bbox_fixed_mode_button = QPushButton("标准框")
        self.bbox_fixed_mode_button.setObjectName("BBoxFixedModeButton")
        self.bbox_fixed_mode_button.setCheckable(True)
        self.bbox_fixed_mode_button.setFixedHeight(34)
        self.bbox_fixed_mode_button.setToolTip("单击画布，按设定宽高放置固定尺寸矩形框")
        declare_icon(self.bbox_fixed_mode_button, "bbox_fixed")
        mode_group.addButton(self.bbox_free_mode_button)
        mode_group.addButton(self.bbox_fixed_mode_button)
        self.bbox_free_mode_button.clicked.connect(
            lambda: self._set_detection_bbox_mode("free")
        )
        self.bbox_fixed_mode_button.clicked.connect(
            lambda: self._set_detection_bbox_mode("fixed")
        )
        layout.addWidget(self.bbox_free_mode_button)
        layout.addWidget(self.bbox_fixed_mode_button)
        layout.addWidget(self._toolbar_separator())

        layout.addWidget(QLabel("宽"))
        self.fixed_bbox_width_spin = ToolOptionSpinBox()
        self.fixed_bbox_width_spin.setObjectName("FixedBBoxWidth")
        self.fixed_bbox_width_spin.setRange(1, 10000)
        self.fixed_bbox_width_spin.setValue(100)
        self.fixed_bbox_width_spin.setSuffix(" px")
        self.fixed_bbox_width_spin.setFixedWidth(88)
        self.fixed_bbox_width_spin.setToolTip("标准框宽度")
        layout.addWidget(self.fixed_bbox_width_spin)
        layout.addWidget(QLabel("高"))
        self.fixed_bbox_height_spin = ToolOptionSpinBox()
        self.fixed_bbox_height_spin.setObjectName("FixedBBoxHeight")
        self.fixed_bbox_height_spin.setRange(1, 10000)
        self.fixed_bbox_height_spin.setValue(100)
        self.fixed_bbox_height_spin.setSuffix(" px")
        self.fixed_bbox_height_spin.setFixedWidth(88)
        self.fixed_bbox_height_spin.setToolTip("标准框高度")
        layout.addWidget(self.fixed_bbox_height_spin)
        self.bbox_edit_mode_button = QPushButton("修改框")
        self.bbox_edit_mode_button.setObjectName("BBoxEditModeButton")
        self.bbox_edit_mode_button.setCheckable(True)
        self.bbox_edit_mode_button.setFixedHeight(34)
        self.bbox_edit_mode_button.setToolTip(
            "选择已有矩形框，拖动框体移动，拖动四角修改宽高"
        )
        declare_icon(self.bbox_edit_mode_button, "edit")
        self.bbox_edit_mode_button.clicked.connect(
            lambda: self._activate_canvas_tool("select")
        )
        mode_group.addButton(self.bbox_edit_mode_button)
        layout.addWidget(self.bbox_edit_mode_button)
        self.fixed_bbox_width_spin.valueChanged.connect(
            self._detection_bbox_size_changed
        )
        self.fixed_bbox_height_spin.valueChanged.connect(
            self._detection_bbox_size_changed
        )
        layout.addStretch(1)
        return toolbar

    def _build_segment_options_toolbar(self) -> QFrame:
        toolbar = QFrame()
        toolbar.setObjectName("SegmentationToolOptionsBar")
        toolbar.setFixedHeight(46)
        layout = QHBoxLayout(toolbar)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(7)

        title = QLabel("分割绘制")
        title.setObjectName("SegmentationToolOptionsTitle")
        layout.addWidget(title)
        tool_group = QButtonGroup(toolbar)
        tool_group.setExclusive(True)
        self.segment_round_mode_button = QPushButton("圆形笔")
        self.segment_round_mode_button.setObjectName("SegmentRoundBrushButton")
        self.segment_round_mode_button.setCheckable(True)
        self.segment_round_mode_button.setFixedHeight(34)
        self.segment_round_mode_button.setToolTip(
            "按住鼠标左键连续涂抹；A 增大，D 缩小"
        )
        declare_icon(self.segment_round_mode_button, "round_brush")
        self.segment_line_mode_button = QPushButton("线性笔")
        self.segment_line_mode_button.setObjectName("SegmentLineBrushButton")
        self.segment_line_mode_button.setCheckable(True)
        self.segment_line_mode_button.setFixedHeight(34)
        self.segment_line_mode_button.setToolTip(
            "按住鼠标左键拖出定宽直线区域；A 增大，D 缩小"
        )
        declare_icon(self.segment_line_mode_button, "line_brush")
        self.segment_pen_mode_button = QPushButton("钢笔填充")
        self.segment_pen_mode_button.setObjectName("SegmentPenFillButton")
        self.segment_pen_mode_button.setCheckable(True)
        self.segment_pen_mode_button.setFixedHeight(34)
        self.segment_pen_mode_button.setToolTip(
            "左键添加轮廓节点，双击、右键或 Enter 封闭并填充"
        )
        declare_icon(self.segment_pen_mode_button, "pen_fill")
        self.segment_circle_eraser_button = QPushButton("圆形擦除")
        self.segment_circle_eraser_button.setObjectName("SegmentCircleEraserButton")
        self.segment_circle_eraser_button.setCheckable(True)
        self.segment_circle_eraser_button.setFixedHeight(34)
        self.segment_circle_eraser_button.setToolTip(
            "按住左键以圆形笔迹擦除；A 增大，D 缩小"
        )
        declare_icon(self.segment_circle_eraser_button, "eraser_circle")
        self.segment_rectangle_eraser_button = QPushButton("矩形擦除")
        self.segment_rectangle_eraser_button.setObjectName(
            "SegmentRectangleEraserButton"
        )
        self.segment_rectangle_eraser_button.setCheckable(True)
        self.segment_rectangle_eraser_button.setFixedHeight(34)
        self.segment_rectangle_eraser_button.setToolTip(
            "按住左键以矩形笔迹擦除；A 增大，D 缩小"
        )
        declare_icon(self.segment_rectangle_eraser_button, "eraser_rectangle")
        for button in [
            self.segment_round_mode_button,
            self.segment_line_mode_button,
            self.segment_pen_mode_button,
            self.segment_circle_eraser_button,
            self.segment_rectangle_eraser_button,
        ]:
            tool_group.addButton(button)
            layout.addWidget(button)
        self.segment_round_mode_button.clicked.connect(
            lambda: self._set_segmentation_tool_mode("round_brush")
        )
        self.segment_line_mode_button.clicked.connect(
            lambda: self._set_segmentation_tool_mode("line_brush")
        )
        self.segment_pen_mode_button.clicked.connect(
            lambda: self._set_segmentation_tool_mode("pen_fill")
        )
        self.segment_circle_eraser_button.clicked.connect(
            lambda: self._set_segmentation_tool_mode("circle_eraser")
        )
        self.segment_rectangle_eraser_button.clicked.connect(
            lambda: self._set_segmentation_tool_mode("rectangle_eraser")
        )
        layout.addWidget(self._toolbar_separator())
        size_label = QLabel("工具尺寸")
        size_label.setObjectName("SegmentationBrushSizeLabel")
        layout.addWidget(size_label)
        self.segment_brush_size_spin = ToolOptionSpinBox()
        self.segment_brush_size_spin.setObjectName("SegmentBrushSizeSpin")
        self.segment_brush_size_spin.setRange(1, 200)
        self.segment_brush_size_spin.setValue(24)
        self.segment_brush_size_spin.setSuffix(" px")
        self.segment_brush_size_spin.setFixedWidth(92)
        self.segment_brush_size_spin.setToolTip(
            "圆形笔直径、线性笔线宽或橡皮擦尺寸"
        )
        self.segment_brush_size_spin.valueChanged.connect(
            self._segmentation_brush_size_changed
        )
        layout.addWidget(self.segment_brush_size_spin)
        layout.addStretch(1)
        return toolbar

    def _roi_spinbox(self, object_name: str) -> QSpinBox:
        spinbox = QSpinBox()
        spinbox.setObjectName(object_name)
        spinbox.setRange(0, 100000)
        spinbox.setFixedWidth(66)
        return spinbox

    def _build_canvas_area(self) -> QFrame:
        area = QFrame()
        area.setObjectName("WorkspaceCanvasArea")
        layout = QHBoxLayout(area)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.tool_rail = self._build_tool_rail()
        layout.addWidget(self.tool_rail, 0)

        frame = QFrame()
        frame.setObjectName("WorkspaceCanvasFrame")
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(4, 4, 10, 0)
        frame_layout.setSpacing(0)

        self.image_info_label = QLabel("导入路径：\n图像名称：\n原图信息：\n› 快捷键提示")
        self.image_info_label.setObjectName("ImageInfoCard")
        self.image_info_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.image_info_label.setMinimumSize(260, 88)
        self.image_info_label.setMaximumSize(460, 118)
        self.image_info_label.setWordWrap(True)
        self.image_canvas = ImageCanvas(self)
        self.canvas_empty_state = ContentStateView(
            "尚未加载图像",
            "从图片列表导入或选择一张图像后即可设置 ROI 和标注。",
            parent=self.image_canvas,
        )

        self.flow_work_stack = QStackedWidget()
        self.flow_work_stack.setObjectName("FlowWorkPageStack")
        self.flow_work_stack.addWidget(self._build_view_work_page())
        self.flow_work_stack.addWidget(self._build_module_work_page())

        frame_layout.addWidget(self.flow_work_stack, 1)
        layout.addWidget(frame, 1)
        return area

    def _build_view_work_page(self) -> QFrame:
        page = QFrame()
        page.setObjectName("ViewWorkPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.view_canvas_layout = layout
        self.view_context_label = QLabel("图像预处理")
        self.view_context_label.setObjectName("ViewContextBanner")
        self.view_context_label.setFixedHeight(38)
        layout.addWidget(self.view_context_label)
        layout.addWidget(self.image_info_label, 0, Qt.AlignLeft | Qt.AlignTop)
        layout.addWidget(self.image_canvas, 1)
        return page

    def _build_module_work_page(self) -> QFrame:
        page = QFrame()
        page.setObjectName("ModuleWorkPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.module_page_title = QLabel("模块页面")
        self.module_page_title.setObjectName("ModuleWorkPageTitle")
        self.module_page_title.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.module_page_title.setFixedHeight(46)
        layout.addWidget(self.module_page_title)
        self.module_canvas_layout = layout
        return page

    def _build_tool_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("WorkspaceToolRail")
        rail.setFixedWidth(104)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(6, 8, 6, 8)
        layout.setSpacing(4)
        for attribute, icon_name, text, tooltip in [
            ("rail_select_button", "select", "V  选择", "选择、移动或调整标注 (V)"),
            ("rail_pan_button", "pan", "H  移动", "平移画布 (H)"),
            ("rail_bbox_button", "bbox", "B  矩形", "绘制矩形框 (B)"),
            ("rail_circle_button", "round_brush", "C  圆形笔", "按住拖动连续涂抹 (C)"),
            ("rail_brush_button", "line_brush", "L  线性笔", "按住拖动绘制定宽直线 (L)"),
            ("rail_polygon_button", "pen_fill", "P  钢笔", "连续添加节点并封闭填充 (P)"),
            (
                "rail_eraser_button",
                "eraser",
                "E  橡皮擦",
                "使用已选圆形或矩形橡皮擦局部擦除掩膜 (E)",
            ),
        ]:
            button = QPushButton(text)
            button.setObjectName("RailToolButton")
            button.setFixedSize(92, 42)
            button.setToolTip(tooltip)
            declare_icon(button, icon_name)
            button.setCheckable(True)
            setattr(self, attribute, button)
            layout.addWidget(button)
        self.brush_size_label = QLabel("工具尺寸")
        self.brush_size_label.setObjectName("BrushSizeLabel")
        self.brush_size_label.setProperty("muted", True)
        self.brush_size_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        layout.addWidget(self.brush_size_label)
        self.brush_size_spin = ToolOptionSpinBox()
        self.brush_size_spin.setObjectName("BrushSizeSpin")
        self.brush_size_spin.setRange(1, 200)
        self.brush_size_spin.setValue(24)
        self.brush_size_spin.setSuffix(" px")
        self.brush_size_spin.setFixedSize(92, 32)
        self.brush_size_spin.setToolTip(
            "圆形笔、线性笔及橡皮擦尺寸；对应工具下可用 A / D 调整"
        )
        layout.addWidget(self.brush_size_spin)
        layout.addStretch(1)
        self.rail_info_button = QPushButton("信息")
        self.rail_info_button.setObjectName("RailUtilityButton")
        self.rail_info_button.setFixedSize(92, 38)
        self.rail_info_button.setToolTip("显示或隐藏图像信息")
        declare_icon(self.rail_info_button, "info")
        layout.addWidget(self.rail_info_button)

        # Keep the established public attributes while using one visual tool palette.
        self.select_tool_button = self.rail_select_button
        self.pan_tool_button = self.rail_pan_button
        self.bbox_tool_button = self.rail_bbox_button
        self.circle_tool_button = self.rail_circle_button
        self.polygon_tool_button = self.rail_polygon_button
        self.brush_tool_button = self.rail_brush_button
        self.eraser_tool_button = self.rail_eraser_button
        return rail

    def _build_image_query_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("WorkspaceImageQueryPanel")
        panel.setMinimumWidth(200)
        panel.setMaximumWidth(320)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        search_row = QHBoxLayout()
        self.image_search_input = QLineEdit()
        self.image_search_input.setPlaceholderText("搜索图片名称或 ID")
        self.image_search_input.setObjectName("ImageSearchInput")
        self.image_search_input.textChanged.connect(self._filter_image_list)
        refresh = QPushButton()
        refresh.setObjectName("IconToolButton")
        refresh.setFixedWidth(30)
        refresh.setToolTip("刷新图片")
        declare_icon(refresh, "refresh")
        refresh.clicked.connect(self.refresh_images)
        search_row.addWidget(self.image_search_input)
        search_row.addWidget(refresh)
        layout.addLayout(search_row)

        filter_row = QHBoxLayout()
        self.annotation_filter_combo = QComboBox()
        self.annotation_filter_combo.setObjectName("ImageAnnotationFilter")
        self.annotation_filter_combo.addItems(["全部状态", "未标注", "已标注", "OK"])
        self.dataset_split_filter_combo = QComboBox()
        self.dataset_split_filter_combo.setObjectName("ImageDatasetSplitFilter")
        self.dataset_split_filter_combo.addItems(
            ["全部数据", "训练集", "测试集", "未划分"]
        )
        self.annotation_filter_combo.currentIndexChanged.connect(self._apply_image_filters)
        self.dataset_split_filter_combo.currentIndexChanged.connect(self._apply_image_filters)
        filter_row.addWidget(self.annotation_filter_combo)
        filter_row.addWidget(self.dataset_split_filter_combo, 1)
        layout.addLayout(filter_row)

        self.image_filter_summary = QLabel("显示 0 / 0")
        self.image_filter_summary.setObjectName("ImageFilterSummary")
        self.image_filter_summary.setProperty("muted", True)
        layout.addWidget(self.image_filter_summary)

        self.select_all_images = QCheckBox("选择当前筛选结果")
        self.select_all_images.toggled.connect(self._select_visible_images)
        layout.addWidget(self.select_all_images)

        assignment_row = QHBoxLayout()
        assignment_row.setSpacing(6)
        self.assign_train_button = QPushButton("训练集")
        self.assign_train_button.setObjectName("AssignTrainingImages")
        self.assign_train_button.setToolTip("将选中图片加入当前模块训练集")
        declare_icon(self.assign_train_button, "training")
        self.assign_train_button.clicked.connect(
            lambda: self._assign_selected_images("train")
        )
        self.assign_test_button = QPushButton("测试集")
        self.assign_test_button.setObjectName("AssignTestImages")
        self.assign_test_button.setToolTip("将选中图片加入当前模块测试集")
        declare_icon(self.assign_test_button, "test")
        self.assign_test_button.clicked.connect(
            lambda: self._assign_selected_images("test")
        )
        self.unassign_images_button = QPushButton()
        self.unassign_images_button.setObjectName("UnassignDatasetImages")
        self.unassign_images_button.setFixedWidth(34)
        self.unassign_images_button.setToolTip("将选中图片移出训练集或测试集")
        declare_icon(self.unassign_images_button, "remove")
        self.unassign_images_button.clicked.connect(
            lambda: self._assign_selected_images("unassigned")
        )
        assignment_row.addWidget(self.assign_train_button)
        assignment_row.addWidget(self.assign_test_button)
        assignment_row.addWidget(self.unassign_images_button)
        layout.addLayout(assignment_row)

        self.dataset_split_assistant_button = QPushButton("数据划分")
        self.dataset_split_assistant_button.setObjectName("OpenDatasetSplitAssistant")
        self.dataset_split_assistant_button.setToolTip("按已标注图片生成训练集和测试集划分建议")
        declare_icon(self.dataset_split_assistant_button, "module")
        self.dataset_split_assistant_button.clicked.connect(
            self.show_dataset_split_dialog
        )
        layout.addWidget(self.dataset_split_assistant_button)

        self.image_panel = ImageListPanel(self.image_model, panel)
        self.image_panel.list_widget.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.image_panel.import_folder_button.hide()
        self.image_panel.summary_label.hide()
        self.image_panel.datasetAssignmentRequested.connect(
            self._assign_image_ids
        )
        self.image_panel.imageActionRequested.connect(
            self._handle_image_list_action
        )
        import_row = QHBoxLayout()
        import_images_button = QPushButton("图片")
        import_images_button.setObjectName("ImportImagesButton")
        declare_icon(import_images_button, "image")
        import_images_button.clicked.connect(self.import_image_files)
        import_folder_button = QPushButton("文件夹")
        import_folder_button.setObjectName("ImportFolderButton")
        declare_icon(import_folder_button, "import")
        import_folder_button.clicked.connect(self.import_image_folder)
        import_row.addWidget(import_images_button)
        import_row.addWidget(import_folder_button)
        layout.addLayout(import_row)
        layout.addWidget(self.image_panel, 1)

        return panel

    def _build_right_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("WorkspaceRightPanel")
        panel.setMinimumWidth(300)
        panel.setMaximumWidth(460)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        content = QFrame()
        content.setObjectName("WorkspaceRightContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 12, 16, 12)
        content_layout.setSpacing(10)

        layout.addWidget(self._build_stage_tabs(), 0)

        icon_row = QHBoxLayout()
        for index, (icon_name, tooltip) in enumerate([("image", "导入图片"), ("import", "导入文件夹"), ("refresh", "刷新")]):
            button = QPushButton()
            button.setObjectName("RightIconButton")
            button.setFixedSize(34, 32)
            button.setToolTip(tooltip)
            declare_icon(button, icon_name)
            if index == 0:
                button.clicked.connect(self.import_image_files)
            elif index == 1:
                button.clicked.connect(self.import_image_folder)
            else:
                button.clicked.connect(self.refresh_images)
            icon_row.addWidget(button)
        icon_row.addStretch(1)
        content_layout.addLayout(icon_row)

        self.stage_stack = QStackedWidget()
        self.stage_stack.setObjectName("WorkspaceStageStack")
        self._add_stage("annotation", self._build_annotation_stage())
        self._add_stage("training", self._build_training_stage())
        self._add_stage("evaluation", self._build_evaluation_stage())
        content_layout.addWidget(self.stage_stack, 1)

        layout.addWidget(content, 1)
        return panel

    def _build_stage_tabs(self) -> QFrame:
        tabs = QFrame()
        tabs.setObjectName("WorkspaceStageTabs")
        tabs.setFixedHeight(42)
        layout = QHBoxLayout(tabs)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(4)
        group = QButtonGroup(tabs)
        group.setExclusive(True)
        for key, text, icon_name in [
            ("annotation", "标注", "annotation"),
            ("training", "训练推理", "training"),
            ("evaluation", "评估", "evaluation"),
        ]:
            button = QPushButton(text)
            button.setObjectName("WorkspaceStageButton")
            button.setCheckable(True)
            button.setMinimumHeight(32)
            declare_icon(button, icon_name)
            button.clicked.connect(lambda _checked, stage=key: self.show_stage(stage))
            group.addButton(button)
            layout.addWidget(button)
            self._stage_buttons[key] = button
        return tabs

    def _build_annotation_stage(self) -> QFrame:
        stage = QFrame()
        stage.setObjectName("AnnotationStagePanel")
        layout = QVBoxLayout(stage)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.tag_panel = TagManagerPanel(self.annotation_model, stage)
        self.annotation_panel = AnnotationManagerPanel(self.annotation_model, stage)
        self.annotation_guidance = InlineBanner(parent=stage)
        self.annotation_guidance.setObjectName("AnnotationGuidanceBanner")
        self.annotation_guidance.setVisible(False)
        self.create_tag_hint_button = QPushButton("创建标签")
        self.create_tag_hint_button.setObjectName("CreateTagHintButton")
        set_button_variant(self.create_tag_hint_button, "primary")
        declare_icon(self.create_tag_hint_button, "add")
        self.create_tag_hint_button.clicked.connect(self._focus_tag_creation)
        self.annotation_guidance.layout().addWidget(self.create_tag_hint_button)
        layout.addWidget(self.annotation_guidance)
        self.annotation_management_tabs = QTabWidget()
        self.annotation_management_tabs.setObjectName("AnnotationManagementTabs")
        self.annotation_management_tabs.addTab(self.tag_panel, "标签管理")
        self.annotation_management_tabs.addTab(self.annotation_panel, "标注管理")
        layout.addWidget(self.annotation_management_tabs, 1)

        bottom = QHBoxLayout()
        filter_button = QPushButton("查看未标注")
        filter_button.clicked.connect(lambda: self.annotation_filter_combo.setCurrentText("未标注"))
        distribution_button = QPushButton("刷新统计")
        distribution_button.clicked.connect(self.refresh_status)
        bottom.addWidget(filter_button)
        bottom.addWidget(distribution_button)
        layout.addLayout(bottom)
        return stage

    def _build_training_stage(self) -> QFrame:
        stage = QFrame()
        stage.setObjectName("TrainingStagePanel")
        layout = QVBoxLayout(stage)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.model_assistant_panel = ModelAssistantPanel(self.project, stage)
        layout.addWidget(self.model_assistant_panel, 1)
        return stage

    def _build_evaluation_stage(self) -> QFrame:
        stage = QFrame()
        stage.setObjectName("EvaluationStagePanel")
        layout = QVBoxLayout(stage)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.evaluation_panel = EvaluationPanel(self.project, stage)
        layout.addWidget(self.evaluation_panel, 1)
        return stage

    def _build_status_bar(self) -> QFrame:
        status = QFrame()
        status.setObjectName("WorkspaceStatusBar")
        status.setFixedHeight(26)
        layout = QHBoxLayout(status)
        layout.setContentsMargins(20, 0, 20, 0)
        self.status_summary_label = QLabel(
            "图片：0   已标注：0   训练集：0   测试集：0   未划分：0"
        )
        layout.addWidget(self.status_summary_label)
        layout.addStretch(1)
        return status

    def _add_stage(self, key: str, widget: QWidget) -> None:
        self._stage_indexes[key] = self.stage_stack.addWidget(widget)

    def _render_flow_modules(self) -> None:
        while self.flow_layout.count():
            item = self.flow_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

        if not self.has_flow_modules():
            empty_hint = QLabel("尚未添加模块，请点击输入右侧的 +")
            empty_hint.setObjectName("FlowEmptyHint")
            empty_hint.setProperty("muted", True)
            empty_hint.setAlignment(Qt.AlignCenter)
            empty_hint.setFixedSize(260, 44)
            self.flow_layout.addWidget(empty_hint)

        for branch_index, modules in enumerate(self._flow_branches):
            row = QFrame()
            row.setObjectName("FlowBranchRow")
            row.setProperty("branchIndex", branch_index)
            row.setMinimumHeight(52)
            row.setMaximumHeight(52)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(0)
            row_layout.addWidget(FlowBranchConnector(branch_index, row))
            for module_index, module_name in enumerate(modules):
                if module_index > 0:
                    row_layout.addWidget(self._build_flow_connector(branch_index, module_index - 1))
                row_layout.addWidget(self._build_flow_view(module_index, branch_index))
                row_layout.addWidget(self._build_flow_connector(branch_index, module_index))
                row_layout.addWidget(self._build_flow_module(module_index, module_name, branch_index))
            row_layout.addStretch(1)
            self.flow_layout.addWidget(row)
        self.flow_layout.invalidate()
        self.flow_layout.activate()
        content_size = self.flow_layout.sizeHint()
        self.flow_container.setFixedSize(content_size)
        visible_rows = min(max(len(self._flow_branches), 1), 2)
        row_content_height = visible_rows * 52 + max(visible_rows - 1, 0) * 8
        scroll_height = row_content_height + 14
        self.flow_scroll.setFixedHeight(scroll_height)
        self.project_top_bar.setFixedHeight(scroll_height + 20)
        self.flow_container.show()

    def _build_flow_connector(self, branch_index: int, module_index: int) -> QFrame:
        connector = FlowConnector()
        connector.setProperty("branchIndex", branch_index)
        connector.setProperty("moduleIndex", module_index)
        return connector

    def _view_mode_name(self, index: int, branch_index: int) -> str:
        module = self.workflow.branches[branch_index].modules[index]
        roi = self._view_rois.get(self._view_key(index, branch_index), module.roi)
        if roi is None:
            return "整图"
        source_path = self._source_image_path_for_view(index, branch_index)
        if source_path is not None and source_path.is_file():
            with Image.open(source_path) as image:
                width, height = image.size
            if self._clamp_roi(source_path, roi) == (0, 0, width, height):
                return "整图"
        return "ROI"

    def _update_flow_view_buttons(self) -> None:
        for button in self.findChildren(QPushButton, "FlowViewButton"):
            index = int(button.property("viewIndex"))
            branch_index = int(button.property("branchIndex"))
            mode = self._view_mode_name(index, branch_index)
            applied = self._view_key(index, branch_index) in self._applied_view_outputs
            module_name = self._branch_modules(branch_index)[index]
            state = "已应用" if applied else "待应用"
            button.setText(f"1  图像预处理  ·  {mode}  ·  {state}")
            button.setProperty("viewMode", mode.lower())
            button.setProperty("applied", applied)
            button.setToolTip(
                f"{module_name} 的图像预处理：当前使用{mode}；点击设置后应用进入模块"
            )
            button.style().unpolish(button)
            button.style().polish(button)
        if hasattr(self, "view_context_label"):
            self._sync_view_context()

    def _build_flow_view(self, index: int, branch_index: int = 0) -> QPushButton:
        mode = self._view_mode_name(index, branch_index)
        applied = self._view_key(index, branch_index) in self._applied_view_outputs
        state = "已应用" if applied else "待应用"
        button = QPushButton(f"1  图像预处理  ·  {mode}  ·  {state}")
        button.setObjectName("FlowViewButton")
        button.setProperty("viewIndex", index)
        button.setProperty("branchIndex", branch_index)
        button.setProperty("viewMode", mode.lower())
        button.setProperty("applied", applied)
        button.setCheckable(True)
        button.setChecked(
            self._current_flow_mode == "view"
            and branch_index == self._current_branch_index
            and index == self._current_view_index
        )
        button.setFixedSize(228, 52)
        module_name = self._branch_modules(branch_index)[index]
        button.setToolTip(
            f"{module_name} 的图像预处理：当前使用{mode}；点击设置后应用进入模块"
        )
        button.clicked.connect(
            lambda _checked=False, view_index=index, current_branch=branch_index: self.show_flow_view(
                view_index,
                current_branch,
            )
        )
        return button

    def _build_flow_module(self, index: int, module_name: str, branch_index: int = 0) -> QFrame:
        item = QFrame()
        item.setObjectName("FlowModuleItem")
        item.setProperty("branchIndex", branch_index)
        item.setProperty("moduleIndex", index)
        layout = QHBoxLayout(item)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        workflow_module = self.workflow.branches[branch_index].modules[index]
        visual = module_visual(module_name)
        module_button = QPushButton(
            f"2  {module_name}  ·  标注"
            if workflow_module.supported
            else f"2  {module_name}  ·  暂未实现"
        )
        module_button.setObjectName("FlowModuleButton")
        module_button.setProperty("moduleName", module_name)
        module_button.setProperty("tone", visual.tone)
        module_button.setProperty("moduleColor", visual.accent)
        module_button.setProperty("moduleIcon", visual.icon)
        module_button.setProperty("moduleIndex", index)
        module_button.setProperty("branchIndex", branch_index)
        module_button.setCheckable(True)
        module_button.setProperty("supported", workflow_module.supported)
        module_button.setProperty("iconOnPrimary", True)
        declare_icon(module_button, visual.icon, 17)
        if not workflow_module.supported:
            module_button.setToolTip("该模块仅保留流程位置，当前版本不支持标注、训练或推理。")
        module_button.setChecked(
            self._current_flow_mode == "module"
            and branch_index == self._current_branch_index
            and index == self._current_module_index
        )
        module_button.setFixedSize(220 if not workflow_module.supported else 180, 52)
        module_button.clicked.connect(
            lambda _checked=False, module_index=index, current_branch=branch_index: self.show_flow_module(
                module_index,
                current_branch,
            )
        )
        train_button = QPushButton("训练")
        train_button.setObjectName("FlowModuleActionButton")
        train_button.setProperty("action", "train")
        train_button.setProperty("branchIndex", branch_index)
        train_button.setProperty("moduleIndex", index)
        train_button.setFixedSize(58, 52)
        train_button.setToolTip(f"打开 {module_name} 训练")
        train_button.setEnabled(workflow_module.supported)
        declare_icon(train_button, "training", 16)
        train_button.clicked.connect(
            lambda _checked=False, module_index=index, current_branch=branch_index: self.show_module_training(
                module_index, current_branch
            )
        )
        test_button = QPushButton("测试")
        test_button.setObjectName("FlowModuleActionButton")
        test_button.setProperty("action", "test")
        test_button.setProperty("branchIndex", branch_index)
        test_button.setProperty("moduleIndex", index)
        test_button.setFixedSize(58, 52)
        test_button.setToolTip(f"打开 {module_name} 测试 / 推理")
        test_button.setEnabled(workflow_module.supported)
        declare_icon(test_button, "test", 16)
        test_button.clicked.connect(
            lambda _checked=False, module_index=index, current_branch=branch_index: self.show_module_testing(
                module_index, current_branch
            )
        )
        add_button = QPushButton()
        add_button.setObjectName("FlowAddButton")
        add_button.setProperty("insertAfter", index)
        add_button.setProperty("branchIndex", branch_index)
        add_button.setFixedSize(28, 26)
        add_button.setToolTip("在此模块后添加模块")
        declare_icon(add_button, "add", 12)
        add_button.clicked.connect(
            lambda _checked=False, insert_after=index, current_branch=branch_index: self.show_add_module_dialog(
                insert_after,
                branch_index=current_branch,
            )
        )
        remove_button = QPushButton()
        remove_button.setObjectName("FlowRemoveButton")
        remove_button.setProperty("removeIndex", index)
        remove_button.setProperty("branchIndex", branch_index)
        remove_button.setFixedSize(28, 26)
        remove_button.setToolTip("删除此模块")
        declare_icon(remove_button, "remove", 12)
        remove_button.clicked.connect(
            lambda _checked=False, remove_index=index, current_branch=branch_index: self.remove_flow_module(
                remove_index,
                branch_index=current_branch,
            )
        )

        control_column = QVBoxLayout()
        control_column.setContentsMargins(0, 0, 0, 0)
        control_column.setSpacing(0)
        control_column.addWidget(add_button)
        control_column.addWidget(remove_button)

        layout.addWidget(module_button)
        layout.addWidget(train_button)
        layout.addWidget(test_button)
        layout.addLayout(control_column)
        return item

    def show_module_training(self, index: int, branch_index: int) -> None:
        self.show_flow_module(index, branch_index)
        if not self.current_workflow_module().supported:
            return
        self.show_stage("training")
        self.model_assistant_panel.show_training_page()
        self._show_status_message(f"已打开 {self.current_workflow_module().name} 训练参数")

    def show_module_testing(self, index: int, branch_index: int) -> None:
        self.show_flow_module(index, branch_index)
        if not self.current_workflow_module().supported:
            return
        self.show_stage("training")
        self.model_assistant_panel.show_inference_page()
        self._show_status_message(f"已打开 {self.current_workflow_module().name} 测试 / 推理")

    def flow_module_names(self) -> list[str]:
        return list(self._flow_modules)

    def flow_branch_module_names(self) -> list[list[str]]:
        return [list(branch) for branch in self._flow_branches]

    def current_branch_index(self) -> int:
        return self._current_branch_index

    def current_view_index(self) -> int:
        return self._current_view_index

    def current_module_index(self) -> int:
        return self._current_module_index

    def current_flow_mode(self) -> str:
        return self._current_flow_mode

    def show_flow_view(self, index: int, branch_index: int | None = None) -> None:
        self.select_flow_view(index, branch_index=branch_index)

    def show_flow_module(self, index: int, branch_index: int | None = None) -> None:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        if not modules:
            self._enter_empty_flow_state()
            return
        self._current_branch_index = max(0, min(branch_index, len(self._flow_branches) - 1))
        self._current_module_index = max(0, min(index, len(modules) - 1))
        self._current_view_index = self._current_module_index
        self._current_flow_mode = "module"
        module = self.current_workflow_module()
        self.annotation_model.set_module_context(module.id)
        self._materialize_module_view(module, self._current_module_index, self._current_branch_index)
        self.tag_panel.refresh()
        self.annotation_panel.set_task_type(module.task_type)
        self.annotation_panel.refresh()
        self._set_annotation_tools_for_task(module.task_type)
        self._sync_bbox_tool_options(module)
        self._sync_segmentation_tool_options(module)
        self.model_assistant_panel.set_module_context(
            module.id,
            module.task_type,
            self.workflow_service.effective_roi(self.workflow, module.id),
        )
        self.evaluation_panel.set_module_context(module.id, module.task_type)
        if hasattr(self, "flow_work_stack"):
            self.flow_work_stack.setCurrentIndex(1)
        self._sync_work_mode_chrome()
        if module.task_type == TaskType.DETECT:
            self._activate_detection_bbox_tool()
        elif module.task_type == TaskType.SEGMENT:
            self._activate_segmentation_tool()
        else:
            self._activate_canvas_tool("select")
        if hasattr(self, "module_page_title"):
            module_name = self._branch_modules(self._current_branch_index)[self._current_module_index]
            input_path = self.module_input_image_path(
                self._current_module_index,
                branch_index=self._current_branch_index,
            )
            input_name = input_path.name if input_path is not None else "未加载图片"
            suffix = "" if module.supported else "  ·  暂未实现"
            self.module_page_title.setText(
                f"{module_name}{suffix}    |    {input_name}"
            )
        self.refresh_annotation_overlays()
        self._sync_annotation_save_state()
        self._render_flow_modules()

    def select_flow_view(self, index: int, branch_index: int | None = None) -> None:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        if not modules:
            self._enter_empty_flow_state()
            return
        self._current_branch_index = max(0, min(branch_index, len(self._flow_branches) - 1))
        self._current_view_index = max(0, min(index, len(modules) - 1))
        self._current_module_index = self._current_view_index
        self._current_flow_mode = "view"
        self._ensure_view_roi(self._current_view_index)
        source_path = self._source_image_path_for_view(
            self._current_view_index,
            self._current_branch_index,
        )
        if source_path is not None and source_path.is_file():
            self.image_canvas.set_coordinate_offset(0, 0)
            self.image_canvas.load_image(source_path)
        self._sync_roi_controls()
        if hasattr(self, "flow_work_stack"):
            self.flow_work_stack.setCurrentIndex(0)
        self._sync_work_mode_chrome()
        self._render_flow_modules()
        self.refresh_status()

    def _sync_work_mode_chrome(self) -> None:
        is_empty = not self.has_flow_modules()
        is_view = self._current_flow_mode == "view" and not is_empty
        is_module = self._current_flow_mode == "module" and not is_empty
        task_type = self.current_workflow_module().task_type if is_module else None
        if hasattr(self, "view_canvas_layout") and hasattr(self, "module_canvas_layout"):
            target_layout = self.view_canvas_layout if is_view or is_empty else self.module_canvas_layout
            target_layout.addWidget(self.image_canvas, 1)
        if hasattr(self, "view_mode_toolbar"):
            self.view_mode_toolbar.setVisible(is_view)
        if hasattr(self, "module_mode_toolbar"):
            self.module_mode_toolbar.setVisible(is_module)
        if hasattr(self, "bbox_options_toolbar"):
            self.bbox_options_toolbar.setVisible(
                is_module and task_type == TaskType.DETECT
            )
        if hasattr(self, "segment_options_toolbar"):
            self.segment_options_toolbar.setVisible(
                is_module and task_type == TaskType.SEGMENT
            )
        if hasattr(self, "right_panel"):
            self.right_panel.setVisible(is_module)
        if hasattr(self, "tool_rail"):
            self.tool_rail.setVisible(not is_empty)
        if hasattr(self, "apply_button"):
            self.apply_button.setVisible(is_view)
            self.apply_button.setEnabled(is_view and self._current_image is not None)
        for attribute, visible in [
            ("rail_select_button", is_module),
            ("rail_bbox_button", is_module and task_type == TaskType.DETECT),
            ("rail_circle_button", is_module and task_type == TaskType.SEGMENT),
            ("rail_polygon_button", is_module and task_type == TaskType.SEGMENT),
            ("rail_brush_button", is_module and task_type == TaskType.SEGMENT),
            ("rail_eraser_button", is_module and task_type == TaskType.SEGMENT),
            ("brush_size_label", is_module and task_type == TaskType.SEGMENT),
            ("brush_size_spin", is_module and task_type == TaskType.SEGMENT),
        ]:
            button = getattr(self, attribute, None)
            if button is not None:
                button.setVisible(visible)
        if hasattr(self, "image_canvas"):
            self.image_canvas.set_roi_visible(is_view)
            if is_view:
                self.image_canvas.set_drawing_mode("roi")
            elif self.image_canvas.drawing_mode() == "roi":
                self.image_canvas.set_drawing_mode("pan")
        if hasattr(self, "canvas_empty_state"):
            if is_empty:
                self.canvas_empty_state.set_state(
                    ContentState.EMPTY,
                    "尚未添加模块",
                    "点击输入右侧的 +，选择检测、分割或分类模块。",
                )
            else:
                self.canvas_empty_state.set_state(
                    ContentState.EMPTY,
                    "尚未加载图像",
                    "从图片列表导入或选择一张图像后即可设置 ROI 和标注。",
                )
            self.canvas_empty_state.setVisible(self._current_image is None)
            if self._current_image is None:
                self.canvas_empty_state.raise_()
        self._sync_view_context()
        self._sync_annotation_save_state()
        self._apply_responsive_layout(force=True)

    def _sync_view_context(self) -> None:
        if not self.has_flow_modules():
            return
        branch_index = self._current_branch_index
        index = self._current_view_index
        module_name = self._branch_modules(branch_index)[index]
        mode = self._view_mode_name(index, branch_index)
        applied = self._view_key(index, branch_index) in self._applied_view_outputs
        if hasattr(self, "view_context_label"):
            state = "已应用" if applied else "待应用"
            self.view_context_label.setText(
                f"步骤 1/2  ·  图像预处理  ·  {mode}  →  {module_name}  ·  {state}"
            )
            self.view_context_label.setProperty("applied", applied)
            self.view_context_label.style().unpolish(self.view_context_label)
            self.view_context_label.style().polish(self.view_context_label)
        if hasattr(self, "apply_button"):
            self.apply_button.setText(f"应用并进入{module_name}")

    def _sync_annotation_save_state(self) -> None:
        if not hasattr(self, "save_tool_button"):
            return
        has_image = self.annotation_model.selected_image is not None
        dirty = self.annotation_model.is_dirty()
        self.save_tool_button.setEnabled(has_image)
        self.save_next_tool_button.setEnabled(has_image)
        self.ok_next_tool_button.setEnabled(
            has_image
            and self.has_flow_modules()
            and self.current_workflow_module().task_type
            in {TaskType.DETECT, TaskType.SEGMENT}
        )
        self.undo_tool_button.setEnabled(self.annotation_model.can_undo())
        self.redo_tool_button.setEnabled(self.annotation_model.can_redo())
        self.annotation_save_state_label.setText("未保存" if dirty else "已保存")
        self.annotation_save_state_label.setProperty("saved", not dirty)
        self.annotation_save_state_label.style().unpolish(self.annotation_save_state_label)
        self.annotation_save_state_label.style().polish(self.annotation_save_state_label)

    def eventFilter(self, watched, event) -> bool:
        if event.type() != QEvent.KeyPress or not isinstance(watched, QWidget):
            return super().eventFilter(watched, event)
        if watched is not self and not self.isAncestorOf(watched):
            return super().eventFilter(watched, event)
        focus = QApplication.focusWidget()
        editing = isinstance(
            focus,
            (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox),
        )
        modifiers = event.modifiers()
        if event.key() == Qt.Key_S and modifiers & Qt.ControlModifier:
            self._save_annotation()
            return True
        if not editing and event.key() == Qt.Key_Z and modifiers & Qt.ControlModifier:
            if modifiers & Qt.ShiftModifier:
                self._redo_annotation()
            else:
                self._undo_annotation()
            return True
        if not editing and modifiers == Qt.NoModifier and event.key() == Qt.Key_S:
            self._save_annotation_and_next()
            return True
        if (
            not editing
            and modifiers == Qt.NoModifier
            and event.key() in {Qt.Key_A, Qt.Key_D}
            and self._segmentation_brush_mode_active()
        ):
            self._adjust_segmentation_brush_size(
                4 if event.key() == Qt.Key_A else -4
            )
            return True
        if not editing and modifiers == Qt.NoModifier and event.key() == Qt.Key_D:
            self._mark_current_image_ok_and_next()
            return True
        if not editing and modifiers == Qt.NoModifier and event.key() in {Qt.Key_Q, Qt.Key_W}:
            self._navigate_image(-1 if event.key() == Qt.Key_Q else 1)
            return True
        if not editing and modifiers == Qt.NoModifier and event.key() in {Qt.Key_Left, Qt.Key_Right}:
            self._navigate_image(-1 if event.key() == Qt.Key_Left else 1)
            return True
        if not editing and modifiers == Qt.NoModifier and event.key() == Qt.Key_0:
            self.image_canvas.fit_image()
            return True
        if not editing and modifiers == Qt.NoModifier and event.key() in {
            Qt.Key_BracketLeft,
            Qt.Key_BracketRight,
        }:
            step = -4 if event.key() == Qt.Key_BracketLeft else 4
            self._adjust_segmentation_brush_size(step)
            return True
        if not editing and modifiers == Qt.NoModifier and event.key() == Qt.Key_B:
            self._activate_detection_bbox_tool()
            return True
        if not editing and modifiers == Qt.NoModifier and event.key() in {
            Qt.Key_V,
            Qt.Key_H,
            Qt.Key_C,
            Qt.Key_L,
            Qt.Key_P,
            Qt.Key_M,
            Qt.Key_E,
        }:
            if event.key() in {Qt.Key_C, Qt.Key_M}:
                self._set_segmentation_tool_mode("round_brush")
            elif event.key() == Qt.Key_L:
                self._set_segmentation_tool_mode("line_brush")
            elif event.key() == Qt.Key_P:
                self._set_segmentation_tool_mode("pen_fill")
            elif event.key() == Qt.Key_E:
                self._activate_segmentation_eraser_tool()
            else:
                tool = {
                    Qt.Key_V: "select",
                    Qt.Key_H: "pan",
                }[event.key()]
                self._activate_canvas_tool(tool)
            return True
        if (
            not editing
            and modifiers == Qt.NoModifier
            and self.annotation_panel.select_tag_by_shortcut(event.text())
        ):
            self.show_stage("annotation")
            return True
        return super().eventFilter(watched, event)

    def _navigate_image(self, step: int) -> None:
        if (
            self.annotation_model.is_dirty()
            or self.annotation_model.pending_annotation_ids()
        ) and not self._save_annotation(quiet=True):
            return
        if self.image_panel.select_relative(step):
            self._show_status_message("上一张图片" if step < 0 else "下一张图片")
        else:
            self._show_status_message("已经是第一张图片" if step < 0 else "已经是最后一张图片")

    def _toggle_image_panel(self) -> None:
        if not hasattr(self, "image_query_panel"):
            return
        self._image_panel_override = not self.image_query_panel.isVisible()
        self.image_query_panel.setVisible(self._image_panel_override)
        self._apply_responsive_layout(force=True)

    def _apply_responsive_layout(self, force: bool = False) -> None:
        if not hasattr(self, "workspace_splitter"):
            return
        width = max(self.width(), 1024)
        bucket = "wide" if width >= 1440 else "medium" if width >= 1180 else "compact"
        if not force and bucket == self._responsive_bucket:
            return
        self._responsive_bucket = bucket

        default_images_visible = bucket != "compact" or self._current_flow_mode != "module"
        images_visible = (
            default_images_visible if self._image_panel_override is None else self._image_panel_override
        )
        self.image_query_panel.setVisible(images_visible)
        self.right_panel.setVisible(self._current_flow_mode == "module" and self.has_flow_modules())

        image_width = 220 if bucket == "wide" else 200
        right_width = 380 if bucket == "wide" else 340 if bucket == "medium" else 320
        center_width = max(560, width - (image_width if images_visible else 0) - right_width)
        self.workspace_splitter.setSizes(
            [
                center_width,
                image_width if images_visible else 0,
                right_width if self._current_flow_mode != "view" else 0,
            ]
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_responsive_layout()
        if hasattr(self, "canvas_empty_state"):
            margin = 24
            self.canvas_empty_state.setGeometry(
                self.image_canvas.rect().adjusted(margin, margin, -margin, -margin)
            )
            self.canvas_empty_state.raise_()

    def view_roi(self, index: int, branch_index: int | None = None) -> tuple[int, int, int, int]:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        return self._ensure_view_roi(index, branch_index=branch_index)

    def set_current_view_roi(self, x: int, y: int, width: int, height: int) -> None:
        self._view_rois[self._view_key()] = self._clamp_roi(
            self._source_image_path_for_view(self._current_view_index, self._current_branch_index),
            (x, y, width, height),
        )
        self._invalidate_applied_view_outputs()
        self._persist_current_roi()
        self._sync_roi_controls()
        self._update_flow_view_buttons()

    def _view_roi_controls_changed(self) -> None:
        if self._current_image is None or not all(
            hasattr(self, name)
            for name in ["roi_x_spin", "roi_y_spin", "roi_w_spin", "roi_h_spin"]
        ):
            return
        roi = self._clamp_roi(
            self._source_image_path_for_view(self._current_view_index, self._current_branch_index),
            self._read_roi_controls(),
        )
        self._view_rois[self._view_key()] = roi
        self._invalidate_applied_view_outputs()
        self._persist_current_roi()
        self._sync_roi_controls()
        self._update_flow_view_buttons()

    def _canvas_roi_changed(self, roi: tuple[int, int, int, int]) -> None:
        if self._current_flow_mode == "view" and self._current_image is not None:
            self.set_current_view_roi(*roi)

    def reset_current_view_roi(self) -> None:
        source_path = self._source_image_path_for_view(
            self._current_view_index,
            self._current_branch_index,
        )
        if source_path is None or not source_path.is_file():
            return
        with Image.open(source_path) as image:
            width, height = image.size
        key = self._view_key()
        self._view_rois[key] = (0, 0, width, height)
        self._invalidate_applied_view_outputs()
        self.workflow_service.set_roi(
            self.project,
            self.workflow,
            self._flow_module_ids[key[0]][key[1]],
            None,
        )
        self._sync_roi_controls()
        self._update_flow_view_buttons()
        self._sync_view_context()

    def _view_preset_changed(self, preset: str) -> None:
        if preset in {"默认", "整图"}:
            self.reset_current_view_roi()
        elif preset == "ROI":
            self.image_canvas.set_drawing_mode("roi")

    def apply_current_view_roi(self) -> Path | None:
        if self._current_image is None or not self.has_flow_modules():
            return None
        if hasattr(self, "roi_x_spin"):
            self._view_rois[self._view_key()] = self._read_roi_controls()
        source_path = self._source_image_path_for_view(
            self._current_view_index,
            self._current_branch_index,
        )
        if source_path is None:
            return None
        roi = self._clamp_roi(
            source_path,
            self._ensure_view_roi(self._current_view_index, self._current_branch_index),
        )
        self._view_rois[self._view_key()] = roi
        self._invalidate_applied_view_outputs()
        self._persist_current_roi()
        self.show_flow_module(self._current_view_index, self._current_branch_index)
        output_path = self._applied_view_outputs.get(self._view_key())
        effective_roi = self.workflow_service.effective_roi(
            self.workflow,
            self.current_module_id(),
        )
        if effective_roi is not None and output_path is not None:
            x, y, width, height = effective_roi
            self.image_info_label.setText(
                f"视图{self._current_view_index + 1} 有效 ROI：x={x}, y={y}, w={width}, h={height}\n"
                f"后续模块输入：{output_path.name}"
            )
        self._update_flow_view_buttons()
        return output_path

    def module_input_image_path(self, module_index: int, branch_index: int | None = None) -> Path | None:
        if self._current_image is None:
            return None
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        if not modules:
            return self.image_model.image_path(self._current_image)
        module_index = max(0, min(module_index, len(modules) - 1))
        return self._materialize_effective_view(module_index, branch_index)

    def _materialize_module_view(
        self,
        module: WorkflowModule,
        module_index: int,
        branch_index: int,
    ) -> Path | None:
        if self._current_image is None:
            return None
        path = self._materialize_effective_view(module_index, branch_index)
        effective_roi = self.workflow_service.effective_roi(self.workflow, module.id)
        offset_x, offset_y = effective_roi[:2] if effective_roi is not None else (0, 0)
        self.image_canvas.set_coordinate_offset(offset_x, offset_y)
        if path is not None:
            self.image_canvas.load_image(path)
        return path

    def _materialize_effective_view(
        self,
        module_index: int,
        branch_index: int,
    ) -> Path | None:
        if self._current_image is None:
            return None
        branch = self.workflow.branches[branch_index]
        module = branch.modules[module_index]
        source_path = self.image_model.image_path(self._current_image)
        if module.roi is None and module_index > 0:
            upstream = self._materialize_effective_view(module_index - 1, branch_index)
            if upstream is not None:
                self._applied_view_outputs[(branch_index, module_index)] = upstream
            return upstream
        effective_roi = self.workflow_service.effective_roi(self.workflow, module.id)
        if effective_roi is None:
            self._applied_view_outputs.pop((branch_index, module_index), None)
            return source_path
        roi = self._clamp_roi(source_path, effective_roi)
        x, y, width, height = roi
        output_dir = self.project.root / "runtime" / "flow_views"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{self._current_image.image_id}_{module.id}.png"
        with Image.open(source_path) as image:
            image.crop((x, y, x + width, y + height)).save(output_path)
        self._applied_view_outputs[(branch_index, module_index)] = output_path
        return output_path

    def _invalidate_applied_view_outputs(self) -> None:
        branch_index, module_index = self._view_key()
        for key in list(self._applied_view_outputs):
            if key[0] == branch_index and key[1] >= module_index:
                self._applied_view_outputs.pop(key, None)

    def add_flow_module(self, module_name: str, branch_index: int | None = None) -> None:
        if not self.workflow.branches:
            self.add_parallel_flow_branch(module_name)
            return
        branch_index = self._current_branch_index if branch_index is None else branch_index
        runtime_state = self._flow_runtime_state_by_module_id()
        module = self.workflow_service.add_module(
            self.project,
            self.workflow,
            branch_index,
            module_name,
        )
        self._sync_flow_cache()
        self._restore_flow_runtime_state(runtime_state)
        location = self._module_location(module.id)
        if location is not None:
            self.select_flow_view(location[1], branch_index=location[0])

    def add_parallel_flow_branch(self, module_name: str) -> None:
        runtime_state = self._flow_runtime_state_by_module_id()
        branch = self.workflow_service.add_branch(self.project, self.workflow, module_name)
        self._sync_flow_cache()
        self._restore_flow_runtime_state(runtime_state)
        location = self._module_location(branch.modules[0].id)
        if location is not None:
            self.select_flow_view(location[1], branch_index=location[0])

    def insert_flow_module_after(
        self,
        index: int,
        module_name: str,
        branch_index: int | None = None,
    ) -> None:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        insert_index = 0 if index < 0 else min(index + 1, len(modules))
        runtime_state = self._flow_runtime_state_by_module_id()
        module = self.workflow_service.add_module(
            self.project,
            self.workflow,
            branch_index,
            module_name,
            insert_after=index,
        )
        self._sync_flow_cache()
        self._restore_flow_runtime_state(runtime_state)
        self._ensure_view_roi(insert_index, branch_index=branch_index)
        location = self._module_location(module.id)
        if location is not None:
            self.select_flow_view(location[1], branch_index=location[0])

    def remove_flow_module(self, index: int, branch_index: int | None = None) -> bool:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        if not 0 <= index < len(modules):
            return False
        previous_mode = self._current_flow_mode
        selected_module_id = self.current_module_id()
        selected_branch_id = self.workflow.branches[self._current_branch_index].id
        removed_branch_id = self.workflow.branches[branch_index].id
        removed_module_id = self.workflow.branches[branch_index].modules[index].id
        runtime_state = self._flow_runtime_state_by_module_id()
        self.workflow_service.remove_module(
            self.project,
            self.workflow,
            branch_index,
            index,
        )
        self._sync_flow_cache()
        self._restore_flow_runtime_state(runtime_state)

        if not self.has_flow_modules():
            self._enter_empty_flow_state()
            self._show_status_message("模块已从流程中删除")
            return True

        location = None if selected_module_id == removed_module_id else self._module_location(selected_module_id)
        if location is None:
            remaining_branch = next(
                (
                    (candidate_index, branch)
                    for candidate_index, branch in enumerate(self.workflow.branches)
                    if branch.id in {selected_branch_id, removed_branch_id}
                ),
                None,
            )
            if remaining_branch is None:
                target_branch = min(branch_index, len(self.workflow.branches) - 1)
            else:
                target_branch = remaining_branch[0]
            target_index = min(index, len(self.workflow.branches[target_branch].modules) - 1)
            location = (target_branch, target_index)

        if previous_mode == "module":
            self.show_flow_module(location[1], branch_index=location[0])
        else:
            self.select_flow_view(location[1], branch_index=location[0])
        self._show_status_message("模块已从流程中删除")
        return True

    def _branch_modules(self, branch_index: int | None = None) -> list[str]:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        if not self._flow_branches:
            return []
        branch_index = max(0, min(branch_index, len(self._flow_branches) - 1))
        return self._flow_branches[branch_index]

    def _sync_flow_cache(self) -> None:
        self._flow_branches = [
            [module.name for module in branch.modules]
            for branch in self.workflow.branches
        ]
        self._flow_module_ids = [
            [module.id for module in branch.modules]
            for branch in self.workflow.branches
        ]
        self._flow_modules = self._flow_branches[0] if self._flow_branches else []

    def has_flow_modules(self) -> bool:
        return any(branch.modules for branch in self.workflow.branches)

    def _clear_module_context(self) -> None:
        self.annotation_model.set_module_context(None)
        if hasattr(self, "annotation_panel"):
            self.annotation_panel.set_task_type(None)
        self._set_annotation_tools_for_task(None)
        if hasattr(self, "model_assistant_panel"):
            self.model_assistant_panel.set_module_context(None, None, None)
        if hasattr(self, "evaluation_panel"):
            self.evaluation_panel.set_module_context(None, None)

    def _sync_bbox_tool_options(self, module: WorkflowModule) -> None:
        if not hasattr(self, "fixed_bbox_width_spin"):
            return
        self._bbox_options_syncing = True
        try:
            mode = module.bbox_mode if module.bbox_mode in {"free", "fixed"} else "free"
            width, height = module.fixed_bbox_size
            self.bbox_free_mode_button.setChecked(mode == "free")
            self.bbox_fixed_mode_button.setChecked(mode == "fixed")
            self.fixed_bbox_width_spin.setValue(max(1, int(width)))
            self.fixed_bbox_height_spin.setValue(max(1, int(height)))
            self.fixed_bbox_width_spin.setEnabled(mode == "fixed")
            self.fixed_bbox_height_spin.setEnabled(mode == "fixed")
            self.image_canvas.set_fixed_bbox_size(width, height)
        finally:
            self._bbox_options_syncing = False

    def _set_detection_bbox_mode(self, mode: str) -> None:
        if not self.has_flow_modules():
            return
        module = self.current_workflow_module()
        if module.task_type != TaskType.DETECT:
            return
        normalized_mode = "fixed" if mode == "fixed" else "free"
        self.bbox_free_mode_button.setChecked(normalized_mode == "free")
        self.bbox_fixed_mode_button.setChecked(normalized_mode == "fixed")
        self.fixed_bbox_width_spin.setEnabled(normalized_mode == "fixed")
        self.fixed_bbox_height_spin.setEnabled(normalized_mode == "fixed")
        self.image_canvas.set_fixed_bbox_size(
            self.fixed_bbox_width_spin.value(),
            self.fixed_bbox_height_spin.value(),
        )
        self.workflow_service.set_detection_box_options(
            self.project,
            self.workflow,
            module.id,
            normalized_mode,
            self.fixed_bbox_width_spin.value(),
            self.fixed_bbox_height_spin.value(),
        )
        self._activate_canvas_tool(
            "fixed_bbox" if normalized_mode == "fixed" else "bbox"
        )

    def _detection_bbox_size_changed(self, _value: int) -> None:
        if self._bbox_options_syncing or not self.has_flow_modules():
            return
        module = self.current_workflow_module()
        if module.task_type != TaskType.DETECT:
            return
        width = self.fixed_bbox_width_spin.value()
        height = self.fixed_bbox_height_spin.value()
        self.image_canvas.set_fixed_bbox_size(width, height)
        mode = "fixed" if self.bbox_fixed_mode_button.isChecked() else "free"
        self.workflow_service.set_detection_box_options(
            self.project,
            self.workflow,
            module.id,
            mode,
            width,
            height,
        )

    def _activate_detection_bbox_tool(self, *_args) -> None:
        if not self.has_flow_modules():
            return
        module = self.current_workflow_module()
        if module.task_type != TaskType.DETECT:
            self._activate_canvas_tool("bbox")
            return
        fixed = module.bbox_mode == "fixed"
        self.bbox_free_mode_button.setChecked(not fixed)
        self.bbox_fixed_mode_button.setChecked(fixed)
        mode = "fixed_bbox" if fixed else "bbox"
        self._activate_canvas_tool(mode)

    def _sync_segmentation_tool_options(self, module: WorkflowModule) -> None:
        if not hasattr(self, "segment_brush_size_spin"):
            return
        tool = (
            module.segment_tool
            if module.segment_tool
            in {"round_brush", "line_brush", "pen_fill", "eraser"}
            else "round_brush"
        )
        eraser_shape = (
            module.segment_eraser_shape
            if module.segment_eraser_shape in {"circle", "rectangle"}
            else "circle"
        )
        size = max(1, min(200, int(module.segment_brush_size)))
        self._segment_options_syncing = True
        try:
            self.segment_round_mode_button.setChecked(tool == "round_brush")
            self.segment_line_mode_button.setChecked(tool == "line_brush")
            self.segment_pen_mode_button.setChecked(tool == "pen_fill")
            self.segment_circle_eraser_button.setChecked(
                tool == "eraser" and eraser_shape == "circle"
            )
            self.segment_rectangle_eraser_button.setChecked(
                tool == "eraser" and eraser_shape == "rectangle"
            )
            self.segment_brush_size_spin.setValue(size)
            self.brush_size_spin.setValue(size)
            size_enabled = tool != "pen_fill"
            self.segment_brush_size_spin.setEnabled(size_enabled)
            self.brush_size_spin.setEnabled(size_enabled)
            self.image_canvas.set_brush_size(size)
            self.image_canvas.set_eraser_shape(eraser_shape)
        finally:
            self._segment_options_syncing = False

    @staticmethod
    def _segmentation_canvas_mode(tool: str) -> str:
        return {
            "round_brush": "brush",
            "line_brush": "line_brush",
            "pen_fill": "polygon",
            "eraser": "eraser",
        }[tool]

    def _set_segmentation_tool_mode(self, tool: str) -> None:
        if not self.has_flow_modules():
            return
        module = self.current_workflow_module()
        if module.task_type != TaskType.SEGMENT:
            return
        requested_tool = str(tool).strip().lower()
        if requested_tool in {"circle_eraser", "rectangle_eraser", "eraser"}:
            normalized_tool = "eraser"
            eraser_shape = (
                "rectangle"
                if requested_tool == "rectangle_eraser"
                else "circle"
                if requested_tool == "circle_eraser"
                else module.segment_eraser_shape
            )
        else:
            normalized_tool = (
                requested_tool
                if requested_tool in {"round_brush", "line_brush", "pen_fill"}
                else "round_brush"
            )
            eraser_shape = module.segment_eraser_shape
        if eraser_shape not in {"circle", "rectangle"}:
            eraser_shape = "circle"
        self.segment_round_mode_button.setChecked(normalized_tool == "round_brush")
        self.segment_line_mode_button.setChecked(normalized_tool == "line_brush")
        self.segment_pen_mode_button.setChecked(normalized_tool == "pen_fill")
        self.segment_circle_eraser_button.setChecked(
            normalized_tool == "eraser" and eraser_shape == "circle"
        )
        self.segment_rectangle_eraser_button.setChecked(
            normalized_tool == "eraser" and eraser_shape == "rectangle"
        )
        size_enabled = normalized_tool != "pen_fill"
        self.segment_brush_size_spin.setEnabled(size_enabled)
        self.brush_size_spin.setEnabled(size_enabled)
        self.image_canvas.set_eraser_shape(eraser_shape)
        self.workflow_service.set_segmentation_tool_options(
            self.project,
            self.workflow,
            module.id,
            normalized_tool,
            self.segment_brush_size_spin.value(),
            eraser_shape,
        )
        self._activate_canvas_tool(self._segmentation_canvas_mode(normalized_tool))

    def _activate_segmentation_tool(self, *_args) -> None:
        if not self.has_flow_modules():
            return
        module = self.current_workflow_module()
        if module.task_type != TaskType.SEGMENT:
            return
        tool = (
            module.segment_tool
            if module.segment_tool
            in {"round_brush", "line_brush", "pen_fill", "eraser"}
            else "round_brush"
        )
        requested_tool = (
            f"{module.segment_eraser_shape}_eraser"
            if tool == "eraser"
            else tool
        )
        self._set_segmentation_tool_mode(requested_tool)

    def _activate_segmentation_eraser_tool(self, *_args) -> None:
        if not self.has_flow_modules():
            return
        module = self.current_workflow_module()
        if module.task_type != TaskType.SEGMENT:
            return
        shape = (
            module.segment_eraser_shape
            if module.segment_eraser_shape in {"circle", "rectangle"}
            else "circle"
        )
        self._set_segmentation_tool_mode(f"{shape}_eraser")

    def _segmentation_brush_size_changed(self, value: int) -> None:
        if self._segment_options_syncing:
            return
        size = max(1, min(200, int(value)))
        self._segment_options_syncing = True
        try:
            self.segment_brush_size_spin.setValue(size)
            self.brush_size_spin.setValue(size)
            self.image_canvas.set_brush_size(size)
        finally:
            self._segment_options_syncing = False
        if not self.has_flow_modules():
            return
        module = self.current_workflow_module()
        if module.task_type != TaskType.SEGMENT:
            return
        tool = (
            module.segment_tool
            if module.segment_tool
            in {"round_brush", "line_brush", "pen_fill", "eraser"}
            else "round_brush"
        )
        self.workflow_service.set_segmentation_tool_options(
            self.project,
            self.workflow,
            module.id,
            tool,
            size,
            module.segment_eraser_shape,
        )

    def _segmentation_brush_mode_active(self) -> bool:
        return (
            self.has_flow_modules()
            and self.current_workflow_module().task_type == TaskType.SEGMENT
            and self.image_canvas.drawing_mode() in {"brush", "line_brush", "eraser"}
        )

    def _adjust_segmentation_brush_size(self, delta: int) -> None:
        if (
            not self.has_flow_modules()
            or self.current_workflow_module().task_type != TaskType.SEGMENT
        ):
            return
        size = max(1, min(200, self.image_canvas.brush_size() + int(delta)))
        self.segment_brush_size_spin.setValue(size)
        tool_name = (
            "橡皮擦尺寸"
            if self.image_canvas.drawing_mode() == "eraser"
            else "画笔直径 / 线宽"
        )
        self._show_status_message(f"{tool_name}：{size} px")

    def _set_annotation_tools_for_task(self, task_type: TaskType | None) -> None:
        bbox_enabled = task_type == TaskType.DETECT
        mask_enabled = task_type == TaskType.SEGMENT
        for attribute, enabled in [
            ("bbox_tool_button", bbox_enabled),
            ("rail_bbox_button", bbox_enabled),
            ("circle_tool_button", mask_enabled),
            ("rail_circle_button", mask_enabled),
            ("polygon_tool_button", mask_enabled),
            ("rail_polygon_button", mask_enabled),
            ("brush_tool_button", mask_enabled),
            ("rail_brush_button", mask_enabled),
            ("eraser_tool_button", mask_enabled),
            ("rail_eraser_button", mask_enabled),
            ("brush_size_spin", mask_enabled),
            ("segment_brush_size_spin", mask_enabled),
            ("segment_circle_eraser_button", mask_enabled),
            ("segment_rectangle_eraser_button", mask_enabled),
        ]:
            button = getattr(self, attribute, None)
            if button is not None:
                button.setEnabled(enabled)
        if hasattr(self, "ok_next_tool_button"):
            self.ok_next_tool_button.setVisible(
                task_type in {TaskType.DETECT, TaskType.SEGMENT}
            )
        if hasattr(self, "toolbar_tag_combo"):
            enabled = task_type in {
                TaskType.DETECT,
                TaskType.SEGMENT,
                TaskType.CLASSIFY,
            }
            has_tags = (
                self.toolbar_tag_combo.count() > 0
                and self.toolbar_tag_combo.itemData(0) is not None
            )
            self.toolbar_tag_combo.setEnabled(enabled and has_tags)
            self.toolbar_default_tag_checkbox.setEnabled(enabled)
        if hasattr(self, "image_canvas"):
            mode = self.image_canvas.drawing_mode()
            if (mode in {"bbox", "fixed_bbox"} and not bbox_enabled) or (
                mode in {"circle", "polygon", "brush", "line_brush", "eraser"}
                and not mask_enabled
            ):
                self.image_canvas.set_drawing_mode("pan")

    def _tags_changed(self, *_args) -> None:
        if not hasattr(self, "annotation_panel"):
            return
        self.annotation_panel.refresh()
        self._refresh_toolbar_tag_selector()
        if self.annotation_model.tags() and hasattr(self, "annotation_guidance"):
            self.annotation_guidance.hide()

    def _focus_tag_creation(self) -> None:
        self.show_stage("annotation")
        if hasattr(self, "annotation_management_tabs"):
            self.annotation_management_tabs.setCurrentIndex(0)
        self.tag_panel.name_input.setFocus(Qt.ShortcutFocusReason)

    def _show_missing_tag_guidance(self) -> None:
        self.show_stage("annotation")
        self.annotation_guidance.set_message(
            "当前模块还没有标签。请先创建标签，再使用标注工具。",
            "warning",
        )
        self.create_tag_hint_button.setText("创建标签")
        self.annotation_guidance.show()
        self.annotation_guidance.raise_()
        self.annotation_panel._set_status(
            "请先在标签管理中创建并选择标签。",
            "warning",
        )
        self._focus_tag_creation()

    def _resolve_pending_annotation_tag(self) -> bool:
        pending_ids = self.annotation_model.pending_annotation_ids()
        if not pending_ids:
            return True
        tags = self.annotation_model.tags()
        if not tags:
            self._show_missing_tag_guidance()
            return False
        if self.annotation_panel.use_default_tag() or len(tags) == 1:
            return True

        labels = [f"{tag.display_name or tag.name}  ·  {tag.name}" for tag in tags]
        current = self.annotation_panel.current_tag()
        current_index = next(
            (index for index, tag in enumerate(tags) if current and tag.id == current.id),
            0,
        )
        selected, accepted = QInputDialog.getItem(
            self,
            "选择保存标签",
            f"请选择本次 {len(pending_ids)} 条新标注的标签：",
            labels,
            current_index,
            False,
        )
        if not accepted:
            self.annotation_panel._set_status(
                "保存已取消：请选择标签后再保存或切换图片。",
                "warning",
            )
            return False
        tag = tags[labels.index(selected)]
        assigned = self.annotation_model.assign_pending_annotations(tag)
        self.annotation_panel.select_tag(tag.id)
        self.annotation_panel.refresh()
        self._refresh_toolbar_tag_selector()
        self.refresh_annotation_overlays()
        self.annotation_panel._set_status(
            f"已将 {assigned} 条新标注保存为：{tag.display_name or tag.name}",
            "success",
        )
        return True

    def _refresh_toolbar_tag_selector(self, *_args) -> None:
        if not hasattr(self, "toolbar_tag_combo") or not hasattr(self, "annotation_panel"):
            return
        current = self.annotation_panel.current_tag()
        current_id = current.id if current is not None else None
        self.toolbar_tag_combo.blockSignals(True)
        self.toolbar_tag_combo.clear()
        tags = self.annotation_model.tags()
        for tag in tags:
            swatch = QPixmap(12, 12)
            swatch.fill(QColor(tag.color))
            self.toolbar_tag_combo.addItem(
                QIcon(swatch),
                tag.display_name or tag.name,
                tag.id,
            )
        if not tags:
            self.toolbar_tag_combo.addItem("尚未创建标签", None)
        if current_id is not None:
            index = self.toolbar_tag_combo.findData(current_id)
            if index >= 0:
                self.toolbar_tag_combo.setCurrentIndex(index)
        self.toolbar_tag_combo.blockSignals(False)
        self.toolbar_tag_combo.setEnabled(bool(tags))
        self.toolbar_default_tag_checkbox.blockSignals(True)
        self.toolbar_default_tag_checkbox.setChecked(
            self.annotation_panel.use_default_tag()
        )
        self.toolbar_default_tag_checkbox.blockSignals(False)

    def _toolbar_tag_selected(self, index: int) -> None:
        tag_id = self.toolbar_tag_combo.itemData(index)
        if tag_id is not None:
            self.annotation_panel.select_tag(int(tag_id))

    def _activate_canvas_tool(self, mode: str) -> None:
        if not hasattr(self, "image_canvas"):
            return
        annotation_modes = {
            "bbox",
            "fixed_bbox",
            "circle",
            "polygon",
            "brush",
            "line_brush",
            "eraser",
        }
        if mode in annotation_modes and self.has_flow_modules():
            module = self.current_workflow_module()
            required_task = (
                TaskType.DETECT
                if mode in {"bbox", "fixed_bbox"}
                else TaskType.SEGMENT
            )
            if module.task_type != required_task:
                self.annotation_panel._set_status(
                    "矩形框仅用于检测模块。"
                    if mode in {"bbox", "fixed_bbox"}
                    else "圆形笔、线性笔、钢笔填充和橡皮擦仅用于分割模块。",
                    "warning",
                )
                return
            self.show_stage("annotation")
            if mode != "eraser" and not self.annotation_model.tags():
                for attribute in [
                    "bbox_free_mode_button",
                    "bbox_fixed_mode_button",
                    "segment_round_mode_button",
                    "segment_line_mode_button",
                    "segment_pen_mode_button",
                ]:
                    button = getattr(self, attribute, None)
                    if button is not None:
                        button.setChecked(False)
                self.image_canvas.set_drawing_mode("select")
                self._show_missing_tag_guidance()
                return
            if hasattr(self, "annotation_guidance"):
                self.annotation_guidance.hide()
        self.image_canvas.set_drawing_mode(mode)
        button_attributes = {
            "pan": ("pan_tool_button", "rail_pan_button"),
            "select": (
                "select_tool_button",
                "rail_select_button",
                "bbox_edit_mode_button",
            ),
            "bbox": ("bbox_tool_button", "rail_bbox_button"),
            "fixed_bbox": ("bbox_tool_button", "rail_bbox_button"),
            "circle": (),
            "polygon": (
                "polygon_tool_button",
                "rail_polygon_button",
                "segment_pen_mode_button",
            ),
            "brush": (
                "circle_tool_button",
                "rail_circle_button",
                "segment_round_mode_button",
            ),
            "line_brush": (
                "brush_tool_button",
                "rail_brush_button",
                "segment_line_mode_button",
            ),
            "eraser": ("eraser_tool_button", "rail_eraser_button"),
        }
        active = set(button_attributes.get(mode, ()))
        for attributes in button_attributes.values():
            for attribute in attributes:
                button = getattr(self, attribute, None)
                if button is not None:
                    button.setChecked(attribute in active)
        eraser_shape = self.image_canvas.eraser_shape()
        for attribute, shape in [
            ("segment_circle_eraser_button", "circle"),
            ("segment_rectangle_eraser_button", "rectangle"),
        ]:
            button = getattr(self, attribute, None)
            if button is not None:
                button.setChecked(mode == "eraser" and eraser_shape == shape)
        self._sync_ok_shortcut_hint(mode)
        if mode in annotation_modes:
            tool_name = {
                "bbox": "自由框",
                "fixed_bbox": "标准框",
                "circle": "圆形区域",
                "polygon": "钢笔填充",
                "brush": "圆形笔",
                "line_brush": "线性笔",
                "eraser": (
                    "矩形橡皮擦"
                    if self.image_canvas.eraser_shape() == "rectangle"
                    else "圆形橡皮擦"
                ),
            }[mode]
            if self._current_image is None:
                message = f"{tool_name}工具已启用，请先导入或选择图片。"
                severity = "warning"
            elif mode != "eraser" and self.annotation_panel.current_tag() is None:
                message = f"{tool_name}工具已启用，请先创建并选择标签。"
                severity = "warning"
            else:
                message = {
                    "bbox": "自由框已启用，在图像上按住左键拖动确定宽高。",
                    "fixed_bbox": (
                        "标准框已启用，单击图像放置 "
                        f"{self.fixed_bbox_width_spin.value()} × "
                        f"{self.fixed_bbox_height_spin.value()} px 矩形框。"
                    ),
                    "circle": "圆形区域工具已启用，拖动绘制圆形或椭圆掩膜。",
                    "polygon": "钢笔填充已启用。",
                    "brush": (
                        f"圆形笔已启用 · 直径 {self.image_canvas.brush_size()} px"
                    ),
                    "line_brush": (
                        f"线性笔已启用 · 线宽 {self.image_canvas.brush_size()} px"
                    ),
                    "eraser": (
                        f"{tool_name}已启用 · 尺寸 {self.image_canvas.brush_size()} px，"
                        "按住左键实时擦除，A 增大，D 缩小。"
                    ),
                }[mode]
                severity = "success"
            self.annotation_panel._set_status(message, severity)

    def _sync_ok_shortcut_hint(self, mode: str) -> None:
        if not hasattr(self, "ok_next_tool_button"):
            return
        if mode in {"brush", "line_brush", "eraser"}:
            self.ok_next_tool_button.setText("标记 OK")
            self.ok_next_tool_button.setToolTip(
                "当前画笔或橡皮擦模式下 D 用于缩小工具；点击此按钮标记 OK 并跳转"
            )
        else:
            self.ok_next_tool_button.setText("D  标记 OK")
            self.ok_next_tool_button.setToolTip(
                "将当前图片确认为 OK 并跳转下一张 (D)"
            )

    def _enter_empty_flow_state(self) -> None:
        self._current_branch_index = 0
        self._current_view_index = 0
        self._current_module_index = 0
        self._current_flow_mode = "empty"
        self._view_rois = {}
        self._applied_view_outputs = {}
        self._clear_module_context()
        if hasattr(self, "flow_work_stack"):
            self.flow_work_stack.setCurrentIndex(0)
        if hasattr(self, "module_page_title"):
            self.module_page_title.setText("尚未添加模块")
        if hasattr(self, "image_canvas"):
            self.image_canvas.clear_overlays()
        self._sync_work_mode_chrome()
        self._render_flow_modules()
        self.refresh_status()

    def _module_location(self, module_id: str) -> tuple[int, int] | None:
        for branch_index, branch in enumerate(self.workflow.branches):
            for module_index, module in enumerate(branch.modules):
                if module.id == module_id:
                    return (branch_index, module_index)
        return None

    def _flow_runtime_state_by_module_id(
        self,
    ) -> dict[str, tuple[tuple[int, int, int, int] | None, Path | None]]:
        state: dict[str, tuple[tuple[int, int, int, int] | None, Path | None]] = {}
        for branch_index, branch in enumerate(self.workflow.branches):
            for module_index, module in enumerate(branch.modules):
                key = (branch_index, module_index)
                state[module.id] = (
                    self._view_rois.get(key),
                    self._applied_view_outputs.get(key),
                )
        return state

    def _restore_flow_runtime_state(
        self,
        state: dict[str, tuple[tuple[int, int, int, int] | None, Path | None]],
    ) -> None:
        self._view_rois = {}
        self._applied_view_outputs = {}
        for branch_index, branch in enumerate(self.workflow.branches):
            for module_index, module in enumerate(branch.modules):
                roi, output = state.get(module.id, (module.roi, None))
                key = (branch_index, module_index)
                if roi is not None:
                    self._view_rois[key] = roi
                if output is not None:
                    self._applied_view_outputs[key] = output

    def _show_status_message(self, message: str) -> None:
        window = self.window()
        if hasattr(window, "statusBar"):
            window.statusBar().showMessage(message, 3200)

    def current_module_id(self) -> str:
        if not self._flow_module_ids:
            raise ValueError("当前流程尚未添加模块。")
        branch_index = max(0, min(self._current_branch_index, len(self._flow_module_ids) - 1))
        module_ids = self._flow_module_ids[branch_index]
        if not module_ids:
            raise ValueError("当前流程分支没有模块。")
        module_index = max(0, min(self._current_module_index, len(module_ids) - 1))
        return module_ids[module_index]

    def current_workflow_module(self) -> WorkflowModule:
        return self.workflow_service.find_module(self.workflow, self.current_module_id())

    def _load_persisted_rois(self) -> None:
        self._view_rois = {}
        for branch_index, branch in enumerate(self.workflow.branches):
            for module_index, module in enumerate(branch.modules):
                if module.roi is not None:
                    self._view_rois[(branch_index, module_index)] = module.roi

    def _persist_current_roi(self) -> None:
        if not self.has_flow_modules():
            return
        key = self._view_key()
        roi = self._view_rois.get(key)
        self.workflow_service.set_roi(
            self.project,
            self.workflow,
            self._flow_module_ids[key[0]][key[1]],
            roi,
        )

    def _view_key(
        self,
        index: int | None = None,
        branch_index: int | None = None,
    ) -> tuple[int, int]:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        index = self._current_view_index if index is None else index
        return (branch_index, index)

    def _ensure_view_roi(
        self,
        index: int,
        branch_index: int | None = None,
    ) -> tuple[int, int, int, int]:
        key = self._view_key(index, branch_index)
        if key in self._view_rois:
            return self._view_rois[key]
        default_roi = self._default_view_roi(index, branch_index)
        if self._current_image is not None:
            self._view_rois[key] = default_roi
        return default_roi

    def _default_view_roi(
        self,
        index: int | None = None,
        branch_index: int | None = None,
    ) -> tuple[int, int, int, int]:
        if self._current_image is None:
            return (0, 0, 0, 0)
        index = self._current_view_index if index is None else index
        branch_index = self._current_branch_index if branch_index is None else branch_index
        source_path = self._source_image_path_for_view(index, branch_index)
        if source_path is not None and source_path.is_file():
            with Image.open(source_path) as image:
                width, height = image.size
            return (0, 0, width, height)
        return (0, 0, int(self._current_image.width or 0), int(self._current_image.height or 0))

    def _source_image_path_for_view(self, index: int, branch_index: int | None = None) -> Path | None:
        if self._current_image is None:
            return None
        if index <= 0:
            return self.image_model.image_path(self._current_image)
        upstream = self.module_input_image_path(index - 1, branch_index=branch_index)
        return upstream if upstream is not None else self.image_model.image_path(self._current_image)

    def _clamp_roi(
        self,
        source_path: Path | None,
        roi: tuple[int, int, int, int],
    ) -> tuple[int, int, int, int]:
        x, y, width, height = roi
        if source_path is None or not source_path.is_file():
            return (max(0, x), max(0, y), max(0, width), max(0, height))
        with Image.open(source_path) as image:
            image_width, image_height = image.size
        x = max(0, min(x, max(image_width - 1, 0)))
        y = max(0, min(y, max(image_height - 1, 0)))
        width = max(1, min(width, image_width - x))
        height = max(1, min(height, image_height - y))
        return (x, y, width, height)

    def _sync_roi_controls(self) -> None:
        if not all(hasattr(self, name) for name in ["roi_x_spin", "roi_y_spin", "roi_w_spin", "roi_h_spin"]):
            return
        source_path = self._source_image_path_for_view(
            self._current_view_index,
            self._current_branch_index,
        )
        if source_path is None or not source_path.is_file():
            for spinbox in [self.roi_x_spin, self.roi_y_spin, self.roi_w_spin, self.roi_h_spin]:
                spinbox.blockSignals(True)
                spinbox.setValue(0)
                spinbox.blockSignals(False)
            self.roi_summary_label.setText("未加载图像")
            self.image_canvas.set_roi(None, visible=False)
            return
        roi = self._clamp_roi(
            source_path,
            self._ensure_view_roi(self._current_view_index, self._current_branch_index),
        )
        self._view_rois[self._view_key()] = roi
        x, y, width, height = roi
        image_width = max(x + width, 1)
        image_height = max(y + height, 1)
        if source_path is not None and source_path.is_file():
            with Image.open(source_path) as image:
                image_width, image_height = image.size
        for spinbox, value in [
            (self.roi_x_spin, x),
            (self.roi_y_spin, y),
            (self.roi_w_spin, width),
            (self.roi_h_spin, height),
        ]:
            spinbox.blockSignals(True)
            spinbox.setMaximum(max(image_width, image_height))
            spinbox.setValue(value)
            spinbox.blockSignals(False)
        if hasattr(self, "roi_summary_label"):
            self.roi_summary_label.setText(f"{width} × {height}")
        if self._current_flow_mode == "view":
            self.image_canvas.set_roi(roi, visible=True)

    def _read_roi_controls(self) -> tuple[int, int, int, int]:
        return (
            self.roi_x_spin.value(),
            self.roi_y_spin.value(),
            self.roi_w_spin.value(),
            self.roi_h_spin.value(),
        )

    def show_stage(self, stage: str) -> None:
        index = self._stage_indexes.get(stage)
        if index is None:
            return
        self.stage_stack.setCurrentIndex(index)
        for key, button in self._stage_buttons.items():
            button.setChecked(key == stage)

    def show_add_module_dialog(
        self,
        insert_after: int | None = None,
        branch_index: int | None = None,
        parallel_branch: bool = False,
    ) -> None:
        dialog = AddModuleDialog(self)
        dialog.moduleSelected.connect(
            lambda module_name: self._add_selected_module(
                module_name,
                insert_after,
                branch_index,
                parallel_branch,
            )
        )
        dialog.exec_()

    def _add_selected_module(
        self,
        module_name: str,
        insert_after: int | None,
        branch_index: int | None,
        parallel_branch: bool,
    ) -> None:
        if parallel_branch:
            self.add_parallel_flow_branch(module_name)
        elif insert_after is None:
            self.add_flow_module(module_name, branch_index=branch_index)
        else:
            self.insert_flow_module_after(insert_after, module_name, branch_index=branch_index)

    def display_image(self, image: ImageItem) -> None:
        if self._image_switch_in_progress:
            return
        self._image_switch_in_progress = True
        try:
            self._display_image(image)
        except Exception as error:
            report_runtime_exception(
                f"Failed to select image {image.image_id} ({image.file_name})",
                error,
            )
            try:
                self.image_canvas.clear_image()
            except RuntimeError:
                pass
            self.canvas_empty_state.set_state(
                ContentState.ERROR,
                "图像加载失败",
                f"无法打开 {image.file_name}，请检查文件是否完整。错误已写入运行日志。",
            )
            self.canvas_empty_state.show()
            self.canvas_empty_state.raise_()
            self._show_status_message(f"图像加载失败：{image.file_name}")
        finally:
            self._image_switch_in_progress = False

    def _display_image(self, image: ImageItem) -> None:
        previous_image = self._current_image
        if (
            previous_image is not None
            and previous_image.image_id != image.image_id
            and (
                self.annotation_model.is_dirty()
                or self.annotation_model.pending_annotation_ids()
            )
            and not self._save_annotation(quiet=True)
        ):
            self._restore_image_list_selection(previous_image.image_id)
            return
        self._current_image = image
        self.canvas_empty_state.hide()
        self.model_assistant_panel.set_current_image(image)
        self._applied_view_outputs = {}
        self.annotation_model.select_image(image)
        self.annotation_panel.refresh()
        image_path = self.image_model.image_path(image)
        self.image_canvas.set_coordinate_offset(0, 0)
        self.image_canvas.load_image(image_path)
        self._ensure_view_roi(self._current_view_index)
        self._sync_roi_controls()
        self.refresh_annotation_overlays()
        self._sync_annotation_save_state()
        self._sync_view_context()
        self.image_info_label.setText(
            "\n".join(
                [
                    f"导入路径：{image.source_path}",
                    f"图像名称：{image.file_name}",
                    f"原图信息：{image.width}x{image.height}  {image.dataset_split}",
                    "› 快捷键提示",
                ]
            )
        )
        if self._current_flow_mode == "module" and hasattr(self, "module_page_title"):
            module = self.current_workflow_module()
            module_name = self._branch_modules(self._current_branch_index)[
                self._current_module_index
            ]
            suffix = "" if module.supported else "  ·  暂未实现"
            self.module_page_title.setText(
                f"{module_name}{suffix}    |    {image.file_name}"
            )
        self.refresh_status()

    def _restore_image_list_selection(self, image_id: str) -> None:
        for row in range(self.image_panel.list_widget.count()):
            item = self.image_panel.list_widget.item(row)
            if item is None or str(item.data(Qt.UserRole)) != image_id:
                continue
            self.image_panel.list_widget.blockSignals(True)
            try:
                self.image_panel.list_widget.setCurrentRow(row)
                self.image_panel.list_widget.scrollToItem(item)
            finally:
                self.image_panel.list_widget.blockSignals(False)
            return

    def import_image_files(self) -> list[ImageItem]:
        selected, _filter = QFileDialog.getOpenFileNames(
            self,
            "导入图片",
            "",
            "图片文件 (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp);;所有文件 (*)",
        )
        if not selected:
            return []
        return self.image_panel.import_files([Path(path) for path in selected])

    def import_image_folder(self) -> list[ImageItem]:
        folder = QFileDialog.getExistingDirectory(self, "导入图片文件夹")
        if not folder:
            return []
        return self.image_panel.import_folder(Path(folder))

    def import_paths(self, paths: list[Path]) -> list[ImageItem]:
        return self.image_panel.import_paths(paths)

    def refresh_images(self) -> None:
        self.image_panel.refresh()
        self._apply_image_filters()
        self.refresh_status()

    def _filter_image_list(self, text: str) -> None:
        self._apply_image_filters()

    def _module_split_assignments(self) -> dict[str, str]:
        if not self.has_flow_modules():
            return {}
        module_id = self.current_module_id()
        if (
            self._dataset_assignment_cache is not None
            and self._dataset_assignment_cache[0] == module_id
        ):
            return self._dataset_assignment_cache[1]
        assignments = ModuleDatasetAssignmentService().load(self.project, module_id)
        self._dataset_assignment_cache = (module_id, assignments)
        return assignments

    def _apply_image_filters(self, *_args) -> None:
        if not hasattr(self, "image_panel"):
            return
        query = self.image_search_input.text().strip().lower()
        annotation_filter = self.annotation_filter_combo.currentText()
        split_filter = self.dataset_split_filter_combo.currentText()
        split_value = {
            "训练集": "train",
            "测试集": "test",
            "未划分": "unassigned",
        }.get(split_filter)
        assignments = self._module_split_assignments()
        images = {image.image_id: image for image in self.image_model.images()}
        visible = 0
        for row in range(self.image_panel.list_widget.count()):
            item = self.image_panel.list_widget.item(row)
            image_id = str(item.data(Qt.UserRole))
            image = images.get(image_id)
            status = str(item.data(Qt.UserRole + 1) or "未标注")
            assigned_split = assignments.get(image_id, "unassigned")
            matches_query = (
                not query
                or query in item.text().lower()
                or query in image_id.lower()
                or query in item.toolTip().lower()
            )
            matches_annotation = annotation_filter == "全部状态" or status == annotation_filter
            matches_split = split_value is None or assigned_split == split_value
            item.setHidden(not (matches_query and matches_annotation and matches_split))
            visible += 0 if item.isHidden() else 1
        self.image_filter_summary.setText(
            f"显示 {visible} / {self.image_panel.list_widget.count()}"
        )
        self.select_all_images.blockSignals(True)
        self.select_all_images.setChecked(False)
        self.select_all_images.blockSignals(False)

    def _select_visible_images(self, checked: bool) -> None:
        for row in range(self.image_panel.list_widget.count()):
            item = self.image_panel.list_widget.item(row)
            if not item.isHidden():
                item.setSelected(checked)

    def _assign_selected_images(self, split: str) -> None:
        if not self.has_flow_modules():
            self._show_status_message("请先添加并选择流程模块")
            return
        selected_ids = {
            str(item.data(Qt.UserRole))
            for item in self.image_panel.list_widget.selectedItems()
        }
        if not selected_ids:
            self._show_status_message("请先在图片列表中选择图片")
            return
        self._assign_image_ids(split, selected_ids)

    def _assign_image_ids(self, split: str, image_ids) -> None:
        selected_ids = {str(image_id) for image_id in image_ids if str(image_id)}
        if not self.has_flow_modules():
            self._show_status_message("请先添加并选择流程模块")
            return
        if not selected_ids:
            self._show_status_message("请先在图片列表中选择图片")
            return
        ModuleDatasetAssignmentService().assign(
            self.project,
            self.current_module_id(),
            selected_ids,
            split,
        )
        self._dataset_assignment_cache = None
        labels = {"train": "训练集", "test": "测试集", "unassigned": "未划分"}
        self.refresh_status()
        if hasattr(self, "model_assistant_panel"):
            self.model_assistant_panel.refresh_dataset_state()
        self._show_status_message(
            f"已将 {len(selected_ids)} 张图片设置为{labels[split]}"
        )

    def _handle_annotation_image_action(self, action: str, image_ids) -> None:
        if action not in {"mark_ok", "clear"}:
            return
        if not self.has_flow_modules():
            self._show_status_message("请先添加并选择流程模块")
            return
        module = self.current_workflow_module()
        if action == "mark_ok" and module.task_type == TaskType.CLASSIFY:
            self._show_status_message("分类模块请通过类别标签确认图片")
            return
        selected_ids = {str(image_id) for image_id in image_ids if str(image_id)}
        images = [
            image
            for image in self.image_model.images()
            if image.image_id in selected_ids
        ]
        if not images:
            self._show_status_message("请先在图片列表中选择图片")
            return
        annotation_service = AnnotationService()
        contains_annotations = any(
            annotation_service.list_annotations(
                self.project,
                image,
                module_id=module.id,
            )
            for image in images
        )
        if contains_annotations:
            prompt = (
                "选中图片中包含缺陷标注。标记为 OK 将清除这些标注，是否继续？"
                if action == "mark_ok"
                else "将清除选中图片的全部人工标注，是否继续？"
            )
            if QMessageBox.question(
                self,
                "确认批量操作",
                prompt,
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            ) != QMessageBox.Yes:
                return
        for image in images:
            annotation_service.save_annotations(
                self.project,
                image,
                [],
                module_id=module.id,
                mark_changed=False,
            )
        review_service = AnnotationReviewService()
        if action == "mark_ok":
            review_service.mark_ok(
                self.project,
                images,
                module.id,
                mark_changed=False,
            )
            message = f"已将 {len(images)} 张图片确认为 OK"
        elif action == "clear":
            review_service.clear(
                self.project,
                images,
                module.id,
                mark_changed=False,
            )
            message = f"已清除 {len(images)} 张图片的标注"
        ArtifactStateService().mark_data_changed(
            self.project,
            module.id,
            "批量标注审核状态已变更",
        )
        self._annotation_review_cache = None
        self.annotation_model.reset_history()
        self.annotation_panel.refresh()
        self.refresh_annotation_overlays()
        self._sync_annotation_save_state()
        self._show_status_message(message)

    def _handle_image_list_action(self, action: str, image_ids) -> None:
        selected_ids = {str(image_id) for image_id in image_ids if str(image_id)}
        images = [
            image
            for image in self.image_model.images()
            if image.image_id in selected_ids
        ]
        if not images:
            self._show_status_message("请先在图片列表中选择图片")
            return
        if action == "save":
            self._save_annotation()
        elif action in {
            "export_images",
            "export_annotations",
            "export_all",
            "export_views",
        }:
            self._export_selected_images(action, images)
        elif action == "delete":
            self._delete_selected_images(images)
        elif action == "rename":
            self._rename_selected_image(images)
        elif action in {"set_view_tags", "set_image_tags"}:
            self._set_selected_metadata_tags(action, images)
        elif action == "test_current":
            self._test_selected_image(images)
        elif action == "predictions_to_annotations":
            self._convert_predictions_to_annotations(images)

    def _export_selected_images(
        self,
        action: str,
        images: list[ImageItem],
    ) -> None:
        if not self.has_flow_modules():
            self._show_status_message("请先添加并选择流程模块")
            return
        destination = QFileDialog.getExistingDirectory(self, "选择导出目录")
        if not destination:
            return
        service = SelectedImageExportService()
        try:
            if action == "export_views":
                output_dir = service.export_views(
                    self.project,
                    images,
                    Path(destination),
                    self.current_module_id(),
                    self.workflow_service.effective_roi(
                        self.workflow,
                        self.current_module_id(),
                    ),
                )
            else:
                output_dir = service.export(
                    self.project,
                    images,
                    Path(destination),
                    self.current_module_id(),
                    include_images=action in {"export_images", "export_all"},
                    include_annotations=action
                    in {"export_annotations", "export_all"},
                )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
            return
        self._show_status_message(
            f"已导出 {len(images)} 张图片的选中内容：{output_dir}"
        )

    def _delete_selected_images(self, images: list[ImageItem]) -> None:
        if QMessageBox.question(
            self,
            "确认删除图片",
            (
                f"将从当前工程删除 {len(images)} 张图片及其模块标注。\n"
                "不会删除最初导入位置的源文件，是否继续？"
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        image_ids = {image.image_id for image in images}
        annotation_service = AnnotationService()
        assignment_service = ModuleDatasetAssignmentService()
        review_service = AnnotationReviewService()
        for branch in self.workflow.branches:
            for module in branch.modules:
                assignment_service.assign(
                    self.project,
                    module.id,
                    image_ids,
                    "unassigned",
                )
                for image in images:
                    annotation_service.remove_image_annotations(
                        self.project,
                        image,
                        module_id=module.id,
                        mark_changed=False,
                    )
                review_service.clear(
                    self.project,
                    images,
                    module.id,
                    mark_changed=False,
                )
        current_deleted = (
            self._current_image is not None
            and self._current_image.image_id in image_ids
        )
        removed = self.image_model.remove_images(image_ids)
        self._dataset_assignment_cache = None
        self._annotation_review_cache = None
        self._image_metadata_cache = None
        if current_deleted:
            self._current_image = None
            self.annotation_model.selected_image = None
            self.annotation_model.reset_history()
            self.model_assistant_panel.set_current_image(None)
            self.image_canvas.clear_image()
            self.image_info_label.setText(
                "导入路径：\n图像名称：\n原图信息：\n› 快捷键提示"
            )
        self.image_panel.refresh()
        self._apply_image_filters()
        if current_deleted and self.image_panel.list_widget.count() > 0:
            self.image_panel.list_widget.setCurrentRow(0)
        self._sync_work_mode_chrome()
        self.refresh_status()
        self._show_status_message(f"已从工程删除 {len(removed)} 张图片")

    def _rename_selected_image(self, images: list[ImageItem]) -> None:
        if len(images) != 1:
            self._show_status_message("重命名时只能选择一张图片")
            return
        image = images[0]
        new_name, accepted = QInputDialog.getText(
            self,
            "修改图像名称",
            "新名称：",
            text=Path(image.file_name).stem,
        )
        if not accepted:
            return
        try:
            renamed = self.image_model.rename_image(image.image_id, new_name)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "重命名失败", str(exc))
            return
        self.image_panel.refresh()
        self._apply_image_filters()
        if self._current_image is not None and self._current_image.image_id == renamed.image_id:
            self._current_image = renamed
            self.annotation_model.select_image(renamed)
            self.model_assistant_panel.set_current_image(renamed)
            self.display_image(renamed)
        self._show_status_message(f"图像已重命名为 {renamed.file_name}")

    def _set_selected_metadata_tags(
        self,
        action: str,
        images: list[ImageItem],
    ) -> None:
        is_view_tag = action == "set_view_tags"
        if is_view_tag and not self.has_flow_modules():
            self._show_status_message("设置视图 Tag 前请先添加并选择流程模块")
            return
        service = ImageMetadataService()
        payload = service.load(self.project)
        module_id = self.current_module_id() if is_view_tag else ""
        existing = [
            (
                service.view_tags(
                    self.project,
                    module_id,
                    image.image_id,
                    payload=payload,
                )
                if is_view_tag
                else service.image_tags(
                    self.project,
                    image.image_id,
                    payload=payload,
                )
            )
            for image in images
        ]
        common_tags = set(existing[0]) if existing else set()
        for tags in existing[1:]:
            common_tags.intersection_update(tags)
        tag_type = "视图 Tag" if is_view_tag else "图像 Tag"
        value, accepted = QInputDialog.getText(
            self,
            f"设置{tag_type}",
            "输入标签，多个标签用逗号分隔；将统一覆盖所选图片，留空可清除：",
            text=", ".join(sorted(common_tags)),
        )
        if not accepted:
            return
        tags = [
            token.strip()
            for token in value.replace("，", ",")
            .replace("；", ",")
            .replace(";", ",")
            .split(",")
            if token.strip()
        ]
        if not tags and any(existing) and QMessageBox.question(
            self,
            f"清除{tag_type}",
            f"将清除所选 {len(images)} 张图片的{tag_type}，是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        if is_view_tag:
            normalized = service.set_view_tags(
                self.project,
                module_id,
                (image.image_id for image in images),
                tags,
            )
        else:
            normalized = service.set_image_tags(
                self.project,
                (image.image_id for image in images),
                tags,
            )
        self._image_metadata_cache = None
        self.image_panel.refresh_annotation_states()
        self._apply_image_filters()
        message = (
            f"已为 {len(images)} 张图片设置{tag_type}：{'、'.join(normalized)}"
            if normalized
            else f"已清除 {len(images)} 张图片的{tag_type}"
        )
        self._show_status_message(message)

    def _test_selected_image(self, images: list[ImageItem]) -> None:
        if len(images) != 1:
            self._show_status_message("测试当前视图时只能选择一张图片")
            return
        image = images[0]
        if self._current_image is None or self._current_image.image_id != image.image_id:
            self._select_image_by_id(image.image_id)
            if self._current_image is None or self._current_image.image_id != image.image_id:
                return
        self.show_module_testing(
            self._current_module_index,
            self._current_branch_index,
        )
        self.model_assistant_panel.run_single_inference_async()

    def _convert_predictions_to_annotations(self, images: list[ImageItem]) -> None:
        if not self.has_flow_modules():
            self._show_status_message("请先添加并选择流程模块")
            return
        module = self.current_workflow_module()
        if module.task_type not in {
            TaskType.DETECT,
            TaskType.SEGMENT,
            TaskType.CLASSIFY,
        }:
            self._show_status_message("当前模块不支持将测试结果转换为标注")
            return
        if (
            self._current_image is not None
            and any(image.image_id == self._current_image.image_id for image in images)
            and (
                self.annotation_model.is_dirty()
                or self.annotation_model.pending_annotation_ids()
            )
            and not self._save_annotation(quiet=True)
        ):
            return
        annotation_service = AnnotationService()
        has_annotations = any(
            annotation_service.list_annotations(
                self.project,
                image,
                module_id=module.id,
            )
            for image in images
        )
        if has_annotations and QMessageBox.question(
            self,
            "覆盖人工标注",
            "选中图片已有人工标注。转换测试结果将覆盖这些标注，是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        try:
            result = PredictionAnnotationService().convert_latest(
                self.project,
                module.id,
                module.task_type,
                images,
            )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "转换失败", str(exc))
            return
        self._annotation_review_cache = None
        self.annotation_model.reset_history()
        self.annotation_panel.refresh()
        self.refresh_annotation_overlays()
        self._sync_annotation_save_state()
        self.refresh_status()
        self._show_status_message(
            f"已将测试结果转换为 {result.annotation_count} 条标注，"
            f"覆盖 {result.converted_images} 张图片，跳过 {result.skipped_images} 张"
        )

    def show_dataset_split_dialog(self) -> None:
        if not self.has_flow_modules():
            self._show_status_message("请先添加并选择流程模块")
            return
        module = self.current_workflow_module()
        if module.task_type not in {
            TaskType.DETECT,
            TaskType.SEGMENT,
            TaskType.CLASSIFY,
        }:
            self._show_status_message("当前模块暂不支持数据划分")
            return
        dialog = DatasetSplitDialog(
            self.project,
            module.id,
            module.task_type,
            self,
        )
        dialog.assignmentsApplied.connect(self._dataset_split_applied)
        dialog.exec_()

    def _dataset_split_applied(self) -> None:
        self._dataset_assignment_cache = None
        self.refresh_status()
        self.model_assistant_panel.refresh_dataset_state()
        self._show_status_message("训练集和测试集划分已更新")

    def _refresh_current_image(self) -> None:
        if self._current_image is None:
            self.refresh_images()
            return
        self.display_image(self._current_image)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dropEvent(self, event) -> None:
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.import_paths(paths)
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def select_image_by_name(self, image_name: str) -> None:
        for row, image in enumerate(self.image_model.images()):
            if image.file_name != image_name:
                continue
            if self.image_panel.list_widget.currentRow() == row:
                self.display_image(image)
            else:
                self.image_panel.list_widget.setCurrentRow(row)
            return

    def _select_image_by_id(self, image_id: str) -> None:
        for row in range(self.image_panel.list_widget.count()):
            item = self.image_panel.list_widget.item(row)
            if item is None or str(item.data(Qt.UserRole)) != image_id:
                continue
            if self.image_panel.list_widget.currentRow() == row:
                image = self.image_model.select_image(image_id)
                if image is not None:
                    self.display_image(image)
            else:
                self.image_panel.list_widget.setCurrentRow(row)
            return

    def refresh_annotation_overlays(self) -> None:
        self.image_canvas.clear_overlays()
        if not self.has_flow_modules():
            self.refresh_status()
            return
        tags_by_id = {tag.id: tag for tag in self.annotation_model.tags()}
        visible_tag_ids = self.tag_panel.visible_tag_ids()
        if self.tag_panel.tag_list.count() == 0 and tags_by_id:
            visible_tag_ids = set(tags_by_id)
        for annotation in self.annotation_model.annotations():
            if annotation.class_id not in visible_tag_ids:
                continue
            tag = tags_by_id.get(annotation.class_id)
            color = tag.color if tag is not None else "#FF5C7A"
            label = (
                (tag.display_name or tag.name)
                if tag is not None
                else annotation.class_name
            )
            if annotation.type == AnnotationType.BBOX and annotation.bbox is not None:
                self.image_canvas.add_bbox_overlay(
                    annotation.bbox,
                    annotation_id=annotation.id,
                    color=color,
                    label=label,
                )
            if annotation.type == AnnotationType.POLYGON and annotation.points:
                self.image_canvas.add_polygon_overlay(
                    annotation.points,
                    annotation_id=annotation.id,
                    color=color,
                    label=label,
                )
        self.refresh_status()

    def _model_job_finished(self, action: str, succeeded: bool) -> None:
        if not succeeded or action not in {"infer", "infer-single", "workflow-infer"}:
            return
        if action == "workflow-infer":
            self.show_latest_workflow_result()
        else:
            self.show_latest_inference_result()

    def show_latest_workflow_result(self) -> None:
        if self._current_image is None:
            return
        runs_root = self.project.root / "runs"
        result_payload = None
        for run_dir in reversed(sorted(runs_root.glob("workflow_infer_*"))):
            result_path = run_dir / "workflow_results.json"
            if not result_path.is_file():
                continue
            candidate = json.loads(result_path.read_text(encoding="utf-8"))
            if candidate.get("status") == "completed":
                result_payload = candidate
                break
        if result_payload is None:
            return
        image_result = next(
            (
                item
                for item in result_payload.get("images", [])
                if item.get("image_id") == self._current_image.image_id
                or item.get("image_name") == self._current_image.file_name
            ),
            None,
        )
        if image_result is None:
            return

        original_path = self.image_model.image_path(self._current_image)
        self.image_canvas.set_coordinate_offset(0, 0)
        self.image_canvas.load_image(original_path)
        self.image_canvas.clear_overlays()
        colors = ["#FFD166", "#00D1FF", "#FF6B8A", "#5EE6A8", "#B59CFF", "#FF9F43"]
        status_lines: list[str] = []
        total_objects = 0
        for index, module_detail in enumerate(image_result.get("modules", [])):
            result = module_detail.get("result", {})
            module_name = str(module_detail.get("module_name", f"模块 {index + 1}"))
            module_status = str(result.get("result", "未知"))
            objects = result.get("objects", [])
            total_objects += len(objects)
            status_lines.append(f"{module_name}: {module_status} ({len(objects)})")
            color = colors[index % len(colors)]
            for prediction in objects:
                display_name = (
                    prediction.get("display_name")
                    or prediction.get("class_name")
                    or "目标"
                )
                confidence = float(prediction.get("confidence", 0.0))
                prediction_label = f"{module_name} / {display_name}  {confidence:.1%}"
                bbox = prediction.get("bbox", {})
                if bbox:
                    self.image_canvas.add_bbox_overlay(
                        [
                            bbox.get("x1", 0),
                            bbox.get("y1", 0),
                            bbox.get("x2", 0),
                            bbox.get("y2", 0),
                        ],
                        color=color,
                        label=prediction_label,
                    )
                polygon = prediction.get("polygon", [])
                if polygon:
                    self.image_canvas.add_polygon_overlay(
                        polygon,
                        color=color,
                        label=prediction_label if not bbox else "",
                    )
        overall = str(image_result.get("result", "未知"))
        self.image_info_label.setText(
            f"完整流程结果：{overall}  模块数：{len(status_lines)}  目标数：{total_objects}\n"
            + " | ".join(status_lines)
        )

    def show_latest_inference_result(self) -> None:
        if self._current_image is None or not self.has_flow_modules():
            return
        module_id = self.current_module_id()
        runs_root = self.project.root / "modules" / module_id / "runs"
        infer_runs = sorted(runs_root.glob("infer_*"))
        if not infer_runs:
            return
        result_path = infer_runs[-1] / "results" / f"{self._current_image.image_id}.json"
        if not result_path.is_file():
            return
        result = json.loads(result_path.read_text(encoding="utf-8"))
        self.refresh_annotation_overlays()
        for prediction in result.get("objects", []):
            display_name = prediction.get("display_name") or prediction.get("class_name") or "目标"
            confidence = float(prediction.get("confidence", 0.0))
            prediction_label = f"{display_name}  {confidence:.1%}"
            bbox = prediction.get("bbox", {})
            if bbox:
                self.image_canvas.add_bbox_overlay(
                    [bbox.get("x1", 0), bbox.get("y1", 0), bbox.get("x2", 0), bbox.get("y2", 0)],
                    color="#FFD166",
                    label=prediction_label,
                )
            polygon = prediction.get("polygon", [])
            if polygon:
                self.image_canvas.add_polygon_overlay(
                    polygon,
                    color="#00D1FF",
                    label=prediction_label if not bbox else "",
                )
        self.image_info_label.setText(
            f"推理结果：{result.get('result', '未知')}  "
            f"目标数：{len(result.get('objects', []))}  "
            f"耗时：{result.get('inference_time_ms', 0)} ms"
        )

    def _add_canvas_bbox(self, bbox: list[int]) -> None:
        tag = self.annotation_panel.current_tag()
        if tag is None:
            self.annotation_panel._set_status("请先在标签管理中创建并选择标签。", "warning")
            return
        self.annotation_model.add_bbox(tag, *bbox)
        self.annotation_panel.refresh()
        self.annotation_panel._set_status("矩形框已添加。", "success")
        self._annotation_changed()
        if not self.annotation_panel.use_default_tag():
            self._activate_canvas_tool("select")

    def _add_canvas_polygon(self, points: list[list[int]]) -> None:
        tag = self.annotation_panel.current_tag()
        if tag is None:
            self.annotation_panel._set_status("请先在标签管理中创建并选择标签。", "warning")
            return
        source_mode = self.image_canvas.drawing_mode()
        self.annotation_model.add_polygon(tag, [(x, y) for x, y in points])
        self.annotation_panel.refresh()
        annotation_name = {
            "circle": "圆形掩膜",
            "brush": "圆形笔标注",
            "line_brush": "线性笔标注",
            "polygon": "钢笔填充标注",
        }.get(source_mode, "分割标注")
        self.annotation_panel._set_status(f"{annotation_name}已添加。", "success")
        self._annotation_changed()
        if not self.annotation_panel.use_default_tag():
            self._activate_canvas_tool("select")

    def _delete_canvas_annotation(self, annotation_id: str) -> None:
        self.annotation_model.delete_annotation(annotation_id)
        self.annotation_panel.refresh()
        self.annotation_panel._set_status("已删除选中标注。", "success")
        self._annotation_changed()

    def _update_canvas_annotation(self, annotation_id: str, geometry) -> None:
        self.annotation_model.update_geometry(annotation_id, geometry)
        self.annotation_panel.refresh()
        self.annotation_panel._set_status("标注位置已更新。", "success")
        self._annotation_changed()

    def _replace_canvas_annotation_parts(
        self,
        annotation_id: str,
        polygons: list[list[list[int]]],
    ) -> None:
        part_count = self.annotation_model.replace_polygon_parts(annotation_id, polygons)
        self.annotation_panel.refresh()
        self.annotation_panel._set_status(
            "标注已完全擦除。" if part_count == 0 else "掩膜已局部擦除。",
            "success",
        )
        self._annotation_changed()

    def _annotation_changed(self) -> None:
        self._annotation_review_cache = None
        self.refresh_annotation_overlays()
        self._sync_annotation_save_state()

    def _save_annotation(self, quiet: bool = False) -> bool:
        if not self._resolve_pending_annotation_tag():
            self._sync_annotation_save_state()
            return False
        saved = self.annotation_model.save()
        self.annotation_panel.refresh()
        self._sync_annotation_save_state()
        self.refresh_status()
        if not quiet:
            self.annotation_panel._set_status(
                "当前图片标注已保存。" if saved else "请先选择需要保存的图片。",
                "success" if saved else "warning",
            )
        return saved

    def _save_annotation_and_next(self) -> None:
        if self.annotation_model.selected_image is None:
            self.annotation_panel._set_status("请先选择需要保存的图片。", "warning")
            return
        if not self._save_annotation(quiet=True):
            return
        self.annotation_panel._set_status("标注已保存，正在进入下一张图片。", "success")
        self._navigate_image(1)

    def _mark_current_image_ok_and_next(self) -> None:
        if not self.has_flow_modules() or self.annotation_model.selected_image is None:
            self.annotation_panel._set_status("请先选择需要确认的图片。", "warning")
            return
        if self.current_workflow_module().task_type == TaskType.CLASSIFY:
            self.annotation_panel._set_status("分类模块请直接选择类别标签，不能标记为空白 OK 图。", "warning")
            return
        if self.annotation_model.annotations() and QMessageBox.question(
            self,
            "确认标记为 OK",
            "当前图片已有缺陷标注。标记为 OK 将清除这些标注，是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        if not self.annotation_model.mark_current_image_ok():
            return
        self._annotation_review_cache = None
        self.annotation_panel.refresh()
        self.refresh_annotation_overlays()
        self._sync_annotation_save_state()
        self.annotation_panel._set_status("当前图片已确认 OK，正在进入下一张。", "success")
        self._navigate_image(1)

    def _clear_current_annotations(self) -> None:
        if self.annotation_model.selected_image is None:
            self.annotation_panel._set_status("请先选择图片。", "warning")
            return
        if self.annotation_model.annotations() and QMessageBox.question(
            self,
            "清除当前标注",
            "将删除当前图片的全部人工标注，并恢复为未标注状态。是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        self.annotation_model.clear_current_annotations()
        self._annotation_review_cache = None
        self.annotation_panel.refresh()
        self.refresh_annotation_overlays()
        self._sync_annotation_save_state()
        self.annotation_panel._set_status("当前图片标注已清除。", "success")

    def _undo_annotation(self) -> None:
        if self.annotation_model.undo():
            self.annotation_panel.refresh()
            self.annotation_panel._set_status("已撤销上一次标注操作。", "success")
            self._annotation_changed()

    def _redo_annotation(self) -> None:
        if self.annotation_model.redo():
            self.annotation_panel.refresh()
            self.annotation_panel._set_status("已重做标注操作。", "success")
            self._annotation_changed()

    def _images_imported(self) -> None:
        self.image_panel.refresh()
        self._apply_image_filters()
        self.refresh_status()
        window = self.window()
        if hasattr(window, "statusBar"):
            count = len(self.image_panel.last_imported)
            message = f"已导入 {count} 张图片" if count else "没有新增图片，文件可能重复或格式不受支持"
            window.statusBar().showMessage(message, 3200)

    def refresh_status(self) -> None:
        if not hasattr(self, "status_summary_label"):
            return
        images = self.image_model.images()
        labeled = 0
        ok_count = 0
        if self.has_flow_modules():
            module_id = self.current_module_id()
            annotation_service = AnnotationService()
            labeled = sum(
                1
                for image in images
                if annotation_service.list_annotations(self.project, image, module_id=module_id)
            )
            review_states = self._module_review_states()
            ok_count = sum(
                1
                for image in images
                if image.image_id in review_states
                and not annotation_service.list_annotations(
                    self.project,
                    image,
                    module_id=module_id,
                )
            )
        counts = {"train": 0, "test": 0, "unassigned": len(images)}
        if self.has_flow_modules():
            counts.update(
                ModuleDatasetAssignmentService().counts(
                    self.project,
                    self.current_module_id(),
                )
            )
        self.status_summary_label.setText(
            f"图片：{len(images)}   已标注：{labeled}   OK：{ok_count}   "
            f"训练集：{counts['train']}   测试集：{counts['test']}   "
            f"未划分：{counts['unassigned']}"
        )
        if self._current_image is not None:
            self.annotation_panel.set_review_status(
                self._image_annotation_status(self._current_image)
            )
        else:
            self.annotation_panel.set_review_status("未配置")
        self.image_panel.refresh_annotation_states()
        self._apply_image_filters()

    def _module_review_states(self) -> dict[str, str]:
        if not self.has_flow_modules():
            return {}
        module_id = self.current_module_id()
        if (
            self._annotation_review_cache is not None
            and self._annotation_review_cache[0] == module_id
        ):
            return self._annotation_review_cache[1]
        states = AnnotationReviewService().load(self.project, module_id)
        self._annotation_review_cache = (module_id, states)
        return states

    def _image_annotation_status(self, image: ImageItem) -> str:
        if not self.has_flow_modules():
            return "未配置"
        module = self.current_workflow_module()
        if module.task_type is None:
            return "未配置"
        expected_type = {
            TaskType.DETECT: AnnotationType.BBOX,
            TaskType.SEGMENT: AnnotationType.POLYGON,
            TaskType.CLASSIFY: AnnotationType.CLASSIFICATION,
        }.get(module.task_type)
        if expected_type is None:
            return "未配置"
        annotations = AnnotationService().list_annotations(
            self.project,
            image,
            module_id=module.id,
        )
        if any(item.type == expected_type for item in annotations):
            return "已标注"
        if self._module_review_states().get(image.image_id) == AnnotationReviewService.OK:
            return "OK"
        return "未标注"

    def _image_dataset_split(self, image: ImageItem) -> str:
        if not self.has_flow_modules():
            return "unassigned"
        return self._module_split_assignments().get(image.image_id, "unassigned")

    def _image_metadata_tags(self, image: ImageItem) -> tuple[list[str], list[str]]:
        service = ImageMetadataService()
        if self._image_metadata_cache is None:
            self._image_metadata_cache = service.load(self.project)
        image_tags = service.image_tags(
            self.project,
            image.image_id,
            payload=self._image_metadata_cache,
        )
        view_tags = (
            service.view_tags(
                self.project,
                self.current_module_id(),
                image.image_id,
                payload=self._image_metadata_cache,
            )
            if self.has_flow_modules()
            else []
        )
        return image_tags, view_tags
