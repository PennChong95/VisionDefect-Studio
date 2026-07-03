from __future__ import annotations

from pathlib import Path

from PIL import Image
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtGui import QColor, QPainter, QPen, QPolygon
from PyQt5.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel
from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.annotation import AnnotationType
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.ui.dialogs.add_module_dialog import AddModuleDialog
from ai_defect_studio.ui.widgets.annotation_manager_panel import AnnotationManagerPanel
from ai_defect_studio.ui.widgets.evaluation_panel import EvaluationPanel
from ai_defect_studio.ui.widgets.image_canvas import ImageCanvas
from ai_defect_studio.ui.widgets.image_list_panel import ImageListPanel
from ai_defect_studio.ui.widgets.model_assistant_panel import ModelAssistantPanel
from ai_defect_studio.ui.widgets.tag_manager_panel import TagManagerPanel


class FlowConnector(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FlowConnector")
        self.setProperty("direction", "forward")
        self.setMinimumWidth(34)
        self.setMaximumWidth(34)
        self.setFixedHeight(44)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        color = QColor("#8a8996")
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
        self.setMinimumWidth(32)
        self.setMaximumWidth(32)
        self.setFixedHeight(44)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        color = QColor("#777684")
        painter.setPen(QPen(color, 2))
        mid_y = self.height() // 2
        if self.branch_index == 0:
            painter.drawLine(0, mid_y, self.width(), mid_y)
        else:
            painter.drawLine(0, 0, 0, mid_y)
            painter.drawLine(0, mid_y, self.width(), mid_y)


class ProjectWorkspacePage(QWidget):
    def __init__(
        self,
        project: Project,
        parent: QWidget | None = None,
        on_project_manager=None,
    ) -> None:
        super().__init__(parent)
        self.project = project
        self.on_project_manager = on_project_manager
        self.image_model = ImageBrowserModel(project)
        self.annotation_model = AnnotationManagerModel(project)
        self.setObjectName("ProjectWorkspacePage")

        self._stage_indexes: dict[str, int] = {}
        self._stage_buttons: dict[str, QPushButton] = {}
        self._flow_modules: list[str] = ["分割"]
        self._flow_branches: list[list[str]] = [self._flow_modules]
        self._current_image: ImageItem | None = None
        self._current_branch_index = 0
        self._current_view_index = 0
        self._current_module_index = 0
        self._current_flow_mode = "view"
        self._view_rois: dict[tuple[int, int], tuple[int, int, int, int]] = {}
        self._applied_view_outputs: dict[tuple[int, int], Path] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_top_bar())
        root.addWidget(self._build_workbench(), 1)
        root.addWidget(self._build_status_bar())

        self.image_canvas.imageInfoChanged.connect(self.image_info_label.setText)
        self.image_panel.imageSelected.connect(self.display_image)
        self.image_panel.imagesImported.connect(self.image_panel.refresh)
        self.tag_panel.tag_list.model().rowsInserted.connect(lambda *_args: self.annotation_panel.refresh())
        self.annotation_panel.annotation_list.model().rowsInserted.connect(
            lambda *_args: self.refresh_annotation_overlays()
        )
        self.show_stage("annotation")
        self._sync_work_mode_chrome()
        self.image_panel.refresh()

    def _build_top_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("ProjectWorkspaceTopBar")
        bar.setFixedHeight(142)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 38, 8, 48)
        layout.setSpacing(6)

        project_button = QPushButton("▣ 工程管理")
        project_button.setObjectName("ProjectManagerButton")
        project_button.setFixedSize(150, 44)
        if self.on_project_manager is not None:
            project_button.clicked.connect(self.on_project_manager)
        selector = QComboBox()
        selector.setObjectName("ProjectModeSelector")
        selector.addItem(self.project.name)
        selector.setFixedSize(194, 44)
        input_button = QPushButton("输入")
        input_button.setObjectName("InputModeButton")
        input_button.setFixedSize(62, 44)
        add_button = QPushButton("+")
        add_button.setObjectName("ModuleAddButton")
        add_button.setFixedSize(34, 44)
        add_button.clicked.connect(lambda: self.show_add_module_dialog(parallel_branch=True))

        self.flow_container = QFrame()
        self.flow_container.setObjectName("FlowModuleStrip")
        self.flow_layout = QVBoxLayout(self.flow_container)
        self.flow_layout.setContentsMargins(0, 0, 0, 0)
        self.flow_layout.setSpacing(8)

        apply_button = QPushButton("应用")
        apply_button.setObjectName("ApplyModuleButton")
        apply_button.setFixedSize(92, 44)
        apply_button.clicked.connect(self.apply_current_view_roi)

        layout.addWidget(project_button)
        layout.addWidget(selector)
        layout.addWidget(input_button)
        layout.addWidget(add_button)
        layout.addSpacing(28)
        layout.addWidget(self.flow_container)
        layout.addStretch(1)
        layout.addWidget(apply_button)
        layout.addStretch(1)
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
        left_layout.addWidget(self.view_mode_toolbar)
        left_layout.addWidget(self.module_mode_toolbar)
        left_layout.addWidget(self._build_canvas_area(), 1)

        layout.addWidget(left, 1)
        layout.addWidget(self._build_image_query_panel(), 0)
        self.right_panel = self._build_right_panel()
        layout.addWidget(self.right_panel, 0)
        return workbench

    def _build_view_mode_toolbar(self) -> QFrame:
        toolbar = QFrame()
        toolbar.setObjectName("ViewModeToolbar")
        toolbar.setFixedHeight(40)
        layout = QHBoxLayout(toolbar)
        layout.setContentsMargins(4, 4, 8, 4)
        layout.setSpacing(8)

        info = QPushButton("i")
        info.setObjectName("IconToolButton")
        info.setFixedSize(34, 32)
        view_combo = QComboBox()
        view_combo.setObjectName("ViewPresetCombo")
        view_combo.addItems(["默认", "整图", "ROI"])
        view_combo.setFixedSize(128, 30)
        layout.addWidget(info)
        layout.addWidget(view_combo)
        layout.addWidget(QLabel("设置视图"))
        filter_button = QPushButton("过滤设置")
        filter_button.setObjectName("FilterSettingsButton")
        filter_button.setFixedSize(86, 32)
        layout.addWidget(filter_button)

        layout.addWidget(QPushButton("Z"))
        scale_combo = QComboBox()
        scale_combo.addItems(["按比例", "原始尺寸", "适应窗口"])
        scale_combo.setFixedSize(92, 30)
        layout.addWidget(scale_combo)
        for label, name in [
            ("腐蚀膨胀", "ViewMorph"),
            ("宽", "ViewWidth"),
            ("高", "ViewHeight"),
            ("横向偏移", "ViewOffsetX"),
            ("纵向偏移", "ViewOffsetY"),
            ("偏移角度", "ViewAngle"),
        ]:
            layout.addWidget(QLabel(label))
            spinbox = QDoubleSpinBox()
            spinbox.setObjectName(name)
            spinbox.setRange(-100000.0, 100000.0)
            spinbox.setDecimals(2)
            spinbox.setFixedWidth(96)
            layout.addWidget(spinbox)
        for text in ["划分", "↻", "⌫", "↶", "↷"]:
            button = QPushButton(text)
            button.setObjectName("IconToolButton")
            button.setFixedHeight(32)
            layout.addWidget(button)
        layout.addWidget(QLabel("当前变换:"))
        layout.addStretch(1)
        return toolbar

    def _build_mode_toolbar(self) -> QFrame:
        toolbar = QFrame()
        toolbar.setObjectName("ModuleModeToolbar")
        toolbar.setFixedHeight(44)
        layout = QHBoxLayout(toolbar)
        layout.setContentsMargins(4, 4, 8, 4)
        layout.setSpacing(6)

        for text in ["i", "o", "/", "P", "C", "<", "B"]:
            button = QPushButton(text)
            button.setObjectName("IconToolButton")
            button.setFixedSize(34, 34)
            layout.addWidget(button)

        brush_label = QLabel("画笔大小")
        brush_size = QComboBox()
        brush_size.addItems(["4", "6", "8"])
        brush_size.setFixedSize(64, 30)
        layout.addWidget(brush_label)
        layout.addWidget(brush_size)
        layout.addWidget(QLabel("ROI X"))
        self.roi_x_spin = self._roi_spinbox("RoiX")
        self.roi_y_spin = self._roi_spinbox("RoiY")
        self.roi_w_spin = self._roi_spinbox("RoiW")
        self.roi_h_spin = self._roi_spinbox("RoiH")
        for spinbox in [self.roi_x_spin, self.roi_y_spin, self.roi_w_spin, self.roi_h_spin]:
            layout.addWidget(spinbox)

        for text in ["T", "Z", "R", "<", ">"]:
            button = QPushButton(text)
            button.setObjectName("IconToolButton")
            button.setFixedSize(34, 34)
            layout.addWidget(button)

        default_tag = QCheckBox("启用默认标签")
        default_tag.setEnabled(False)
        tag_select = QComboBox()
        tag_select.setFixedSize(104, 30)
        refresh_button = QPushButton("↔")
        refresh_button.setObjectName("IconToolButton")
        refresh_button.setFixedSize(34, 34)
        layout.addWidget(default_tag)
        layout.addWidget(tag_select)
        layout.addWidget(refresh_button)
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
        layout.addWidget(self._build_tool_rail(), 0)

        frame = QFrame()
        frame.setObjectName("WorkspaceCanvasFrame")
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(4, 4, 10, 0)
        frame_layout.setSpacing(0)

        self.image_info_label = QLabel("导入路径：\n图像名称：\n原图信息：\n› 快捷键提示")
        self.image_info_label.setObjectName("ImageInfoCard")
        self.image_info_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.image_info_label.setFixedSize(340, 118)
        self.image_canvas = ImageCanvas(self)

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
        self.module_page_title.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.module_page_title.setFixedHeight(86)
        layout.addWidget(self.module_page_title)
        layout.addStretch(1)
        return page

    def _build_tool_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("WorkspaceToolRail")
        rail.setFixedWidth(42)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)
        for text in ["i", "↖", "Y", "H", "□"]:
            button = QPushButton(text)
            button.setObjectName("RailToolButton")
            button.setFixedSize(34, 34)
            layout.addWidget(button)
        layout.addStretch(1)
        return rail

    def _build_image_query_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("WorkspaceImageQueryPanel")
        panel.setFixedWidth(246)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        search_row = QHBoxLayout()
        search = QLineEdit()
        search.setPlaceholderText("输入查找图片ID,例如:2-1")
        search.setObjectName("ImageSearchInput")
        refresh = QPushButton("↻")
        refresh.setObjectName("IconToolButton")
        refresh.setFixedWidth(30)
        search_row.addWidget(search)
        search_row.addWidget(refresh)
        layout.addLayout(search_row)

        filter_row = QHBoxLayout()
        yes = QComboBox()
        yes.addItems(["是", "否"])
        all_images = QComboBox()
        all_images.addItems(["所有", "训练集", "测试集"])
        add = QPushButton("+")
        add.setObjectName("IconToolButton")
        add.setFixedWidth(30)
        filter_row.addWidget(yes)
        filter_row.addWidget(all_images, 1)
        filter_row.addWidget(add)
        layout.addLayout(filter_row)

        id_combo = QComboBox()
        id_combo.addItems(["ID", "名称", "Tag"])
        layout.addWidget(id_combo)

        select_all = QCheckBox("全选    0/0")
        layout.addWidget(select_all)

        self.image_panel = ImageListPanel(self.image_model, panel)
        self.image_panel.import_folder_button.hide()
        self.image_panel.summary_label.hide()
        layout.addWidget(self.image_panel, 1)

        pager = QHBoxLayout()
        pager.addStretch(1)
        pager.addWidget(QPushButton("-"))
        pager.addWidget(QLabel("1"))
        pager.addWidget(QPushButton("+"))
        layout.addLayout(pager)
        return panel

    def _build_right_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("WorkspaceRightPanel")
        panel.setFixedWidth(400)
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        content = QFrame()
        content.setObjectName("WorkspaceRightContent")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 12, 16, 12)
        content_layout.setSpacing(10)

        icon_row = QHBoxLayout()
        for text in ["+图", "+夹", "图"]:
            button = QPushButton(text)
            button.setObjectName("RightIconButton")
            button.setFixedSize(42, 34)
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
        layout.addWidget(self._build_stage_tabs(), 0)
        return panel

    def _build_stage_tabs(self) -> QFrame:
        tabs = QFrame()
        tabs.setObjectName("WorkspaceStageTabs")
        tabs.setFixedWidth(42)
        layout = QVBoxLayout(tabs)
        layout.setContentsMargins(0, 56, 0, 0)
        layout.setSpacing(0)
        group = QButtonGroup(tabs)
        group.setExclusive(True)
        for key, text in [
            ("annotation", "1\n标\n注\n管\n理"),
            ("training", "2\n训\n练\n推\n理"),
            ("evaluation", "3\n评\n估"),
        ]:
            button = QPushButton(text)
            button.setObjectName("StageTabButton")
            button.setCheckable(True)
            button.setFixedHeight(196 if key != "evaluation" else 150)
            button.clicked.connect(lambda _checked, stage=key: self.show_stage(stage))
            group.addButton(button)
            layout.addWidget(button)
            self._stage_buttons[key] = button
        layout.addStretch(1)
        return tabs

    def _build_annotation_stage(self) -> QFrame:
        stage = QFrame()
        stage.setObjectName("AnnotationStagePanel")
        layout = QVBoxLayout(stage)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        tab_row = QHBoxLayout()
        label_tab = QPushButton("标签管理")
        label_tab.setObjectName("RightSegmentActive")
        tag_tab = QPushButton("Tag管理")
        tag_tab.setObjectName("RightSegmentButton")
        tab_row.addWidget(label_tab)
        tab_row.addWidget(tag_tab)
        layout.addLayout(tab_row)

        self.tag_panel = TagManagerPanel(self.annotation_model, stage)
        self.annotation_panel = AnnotationManagerPanel(self.annotation_model, stage)
        layout.addWidget(self.tag_panel, 1)
        layout.addWidget(self.annotation_panel, 1)

        bottom = QHBoxLayout()
        bottom.addWidget(QPushButton("标注筛选"))
        bottom.addWidget(QPushButton("标注分布"))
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
        auto_row = QHBoxLayout()
        auto_row.addWidget(QLabel("自动刷新 ⓘ"))
        auto_row.addStretch(1)
        auto_row.addWidget(QCheckBox())
        layout.addLayout(auto_row)
        refresh = QPushButton("刷新")
        layout.addWidget(refresh)

        metrics = QTableWidget(2, 3)
        metrics.setObjectName("EvaluationSummaryTable")
        metrics.setHorizontalHeaderLabels(["", "召回率", "精确率"])
        metrics.setItem(0, 0, QTableWidgetItem("训练集"))
        metrics.setItem(1, 0, QTableWidgetItem("测试集"))
        layout.addWidget(metrics)

        invalid = QLabel("数据已失效，请单击刷新。")
        invalid.setObjectName("EvaluationInvalidLabel")
        invalid.setAlignment(Qt.AlignCenter)
        layout.addWidget(invalid)

        self.evaluation_panel = EvaluationPanel(self.project, stage)
        layout.addWidget(self.evaluation_panel, 1)
        return stage

    def _build_status_bar(self) -> QFrame:
        status = QFrame()
        status.setObjectName("WorkspaceStatusBar")
        status.setFixedHeight(26)
        layout = QHBoxLayout(status)
        layout.setContentsMargins(20, 0, 20, 0)
        layout.addWidget(QLabel("视图数量： 0   训练集： 0   测试集： 0"))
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

        for branch_index, modules in enumerate(self._flow_branches):
            row = QFrame()
            row.setObjectName("FlowBranchRow")
            row.setProperty("branchIndex", branch_index)
            row.setMinimumHeight(44)
            row.setMaximumHeight(44)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(0)
            row_layout.addWidget(FlowBranchConnector(branch_index, row))
            for module_index, module_name in enumerate(modules):
                row_layout.addWidget(self._build_flow_view(module_index, branch_index))
                row_layout.addWidget(self._build_flow_connector(branch_index, module_index))
                row_layout.addWidget(self._build_flow_module(module_index, module_name, branch_index))
            row_layout.addStretch(1)
            self.flow_layout.addWidget(row)

    def _build_flow_connector(self, branch_index: int, module_index: int) -> QFrame:
        connector = FlowConnector()
        connector.setProperty("branchIndex", branch_index)
        connector.setProperty("moduleIndex", module_index)
        return connector

    def _build_flow_view(self, index: int, branch_index: int = 0) -> QPushButton:
        button = QPushButton("视图")
        button.setObjectName("FlowViewButton")
        button.setProperty("viewIndex", index)
        button.setProperty("branchIndex", branch_index)
        button.setCheckable(True)
        button.setChecked(
            self._current_flow_mode == "view"
            and branch_index == self._current_branch_index
            and index == self._current_view_index
        )
        button.setFixedSize(74, 44)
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

        module_button = QPushButton(f"▧ {module_name}  ◉  ▶")
        module_button.setObjectName("FlowModuleButton")
        module_button.setProperty("moduleName", module_name)
        module_button.setProperty("moduleIndex", index)
        module_button.setProperty("branchIndex", branch_index)
        module_button.setCheckable(True)
        module_button.setChecked(
            self._current_flow_mode == "module"
            and branch_index == self._current_branch_index
            and index == self._current_module_index
        )
        module_button.setFixedSize(136, 44)
        module_button.clicked.connect(
            lambda _checked=False, module_index=index, current_branch=branch_index: self.show_flow_module(
                module_index,
                current_branch,
            )
        )
        add_button = QPushButton("+")
        add_button.setObjectName("FlowAddButton")
        add_button.setProperty("insertAfter", index)
        add_button.setProperty("branchIndex", branch_index)
        add_button.setFixedSize(24, 22)
        add_button.clicked.connect(
            lambda _checked=False, insert_after=index, current_branch=branch_index: self.show_add_module_dialog(
                insert_after,
                branch_index=current_branch,
            )
        )
        remove_button = QPushButton("-")
        remove_button.setObjectName("FlowRemoveButton")
        remove_button.setProperty("removeIndex", index)
        remove_button.setProperty("branchIndex", branch_index)
        remove_button.setFixedSize(24, 22)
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
        layout.addLayout(control_column)
        return item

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
            self._current_module_index = 0
            return
        self._current_branch_index = max(0, min(branch_index, len(self._flow_branches) - 1))
        self._current_module_index = max(0, min(index, len(modules) - 1))
        self._current_flow_mode = "module"
        if hasattr(self, "flow_work_stack"):
            self.flow_work_stack.setCurrentIndex(1)
        self._sync_work_mode_chrome()
        if hasattr(self, "module_page_title"):
            module_name = self._branch_modules(self._current_branch_index)[self._current_module_index]
            input_path = self.module_input_image_path(
                self._current_module_index,
                branch_index=self._current_branch_index,
            )
            input_name = input_path.name if input_path is not None else "未加载图片"
            self.module_page_title.setText(
                f"当前模块：{module_name}\n输入图像：{input_name}\n请在右侧完成该模块对应标注。"
            )
        self._render_flow_modules()

    def select_flow_view(self, index: int, branch_index: int | None = None) -> None:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        if not modules:
            self._current_view_index = 0
            return
        self._current_branch_index = max(0, min(branch_index, len(self._flow_branches) - 1))
        self._current_view_index = max(0, min(index, len(modules) - 1))
        self._current_flow_mode = "view"
        self._ensure_view_roi(self._current_view_index)
        self._sync_roi_controls()
        if hasattr(self, "flow_work_stack"):
            self.flow_work_stack.setCurrentIndex(0)
        self._sync_work_mode_chrome()
        self._render_flow_modules()

    def _sync_work_mode_chrome(self) -> None:
        is_view = self._current_flow_mode == "view"
        if hasattr(self, "view_mode_toolbar"):
            self.view_mode_toolbar.setVisible(is_view)
        if hasattr(self, "module_mode_toolbar"):
            self.module_mode_toolbar.setVisible(not is_view)
        if hasattr(self, "right_panel"):
            self.right_panel.setVisible(not is_view)

    def view_roi(self, index: int, branch_index: int | None = None) -> tuple[int, int, int, int]:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        return self._ensure_view_roi(index, branch_index=branch_index)

    def set_current_view_roi(self, x: int, y: int, width: int, height: int) -> None:
        self._view_rois[self._view_key()] = self._clamp_roi(
            self._source_image_path_for_view(self._current_view_index, self._current_branch_index),
            (x, y, width, height),
        )
        self._sync_roi_controls()

    def apply_current_view_roi(self) -> Path | None:
        if self._current_image is None:
            return None
        source_path = self._source_image_path_for_view(self._current_view_index, self._current_branch_index)
        if source_path is None:
            return None
        if hasattr(self, "roi_x_spin"):
            self._view_rois[self._view_key()] = self._read_roi_controls()
        roi = self._ensure_view_roi(self._current_view_index, self._current_branch_index)
        roi = self._clamp_roi(source_path, roi)
        x, y, width, height = roi

        with Image.open(source_path) as image:
            output_dir = self.project.root / "runtime" / "flow_views"
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / (
                f"{self._current_image.image_id}_branch_{self._current_branch_index}_view_{self._current_view_index}.png"
            )
            image.crop((x, y, x + width, y + height)).save(output_path)

        self._view_rois[self._view_key()] = roi
        self._applied_view_outputs[self._view_key()] = output_path
        self.image_canvas.load_image(output_path)
        self.image_info_label.setText(
            f"视图{self._current_view_index + 1} ROI：x={x}, y={y}, w={width}, h={height}\n"
            f"后续模块输入：{output_path.name}"
        )
        self.show_flow_module(self._current_view_index, self._current_branch_index)
        return output_path

    def module_input_image_path(self, module_index: int, branch_index: int | None = None) -> Path | None:
        if self._current_image is None:
            return None
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        for view_index in range(min(module_index, len(modules) - 1), -1, -1):
            output_path = self._applied_view_outputs.get((branch_index, view_index))
            if output_path is not None:
                return output_path
        return self.image_model.image_path(self._current_image)

    def add_flow_module(self, module_name: str, branch_index: int | None = None) -> None:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        modules.append(module_name)
        self._ensure_view_roi(len(modules) - 1, branch_index=branch_index)
        self._render_flow_modules()

    def add_parallel_flow_branch(self, module_name: str) -> None:
        self._flow_branches.append([module_name])
        self._current_branch_index = len(self._flow_branches) - 1
        self._current_view_index = 0
        self._current_module_index = 0
        self._current_flow_mode = "view"
        self._ensure_view_roi(0, branch_index=self._current_branch_index)
        self._render_flow_modules()

    def insert_flow_module_after(
        self,
        index: int,
        module_name: str,
        branch_index: int | None = None,
    ) -> None:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        if index < 0:
            insert_index = 0
            modules.insert(0, module_name)
        elif index >= len(modules):
            insert_index = len(modules)
            modules.append(module_name)
        else:
            insert_index = index + 1
            modules.insert(index + 1, module_name)
        self._shift_view_state_for_insert(insert_index, branch_index=branch_index)
        self._ensure_view_roi(insert_index, branch_index=branch_index)
        self._render_flow_modules()

    def remove_flow_module(self, index: int, branch_index: int | None = None) -> None:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        modules = self._branch_modules(branch_index)
        if 0 <= index < len(modules):
            modules.pop(index)
            self._shift_view_state_for_remove(index, branch_index=branch_index)
            if not modules and len(self._flow_branches) > 1:
                self._flow_branches.pop(branch_index)
                self._current_branch_index = min(self._current_branch_index, len(self._flow_branches) - 1)
            elif modules:
                self._current_branch_index = min(self._current_branch_index, len(self._flow_branches) - 1)
                self._current_view_index = min(self._current_view_index, len(modules) - 1)
                self._current_module_index = min(self._current_module_index, len(modules) - 1)
            else:
                self._current_view_index = 0
                self._current_module_index = 0
            self._render_flow_modules()

    def _branch_modules(self, branch_index: int | None = None) -> list[str]:
        branch_index = self._current_branch_index if branch_index is None else branch_index
        if not self._flow_branches:
            self._flow_branches.append(self._flow_modules)
        branch_index = max(0, min(branch_index, len(self._flow_branches) - 1))
        return self._flow_branches[branch_index]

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
        default_roi = self._default_view_roi()
        self._view_rois[key] = default_roi
        return default_roi

    def _default_view_roi(self) -> tuple[int, int, int, int]:
        if self._current_image is None:
            return (0, 0, 0, 0)
        return (0, 0, self._current_image.width, self._current_image.height)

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
        x, y, width, height = self._ensure_view_roi(self._current_view_index, self._current_branch_index)
        for spinbox, value in [
            (self.roi_x_spin, x),
            (self.roi_y_spin, y),
            (self.roi_w_spin, width),
            (self.roi_h_spin, height),
        ]:
            spinbox.blockSignals(True)
            spinbox.setValue(value)
            spinbox.blockSignals(False)

    def _read_roi_controls(self) -> tuple[int, int, int, int]:
        return (
            self.roi_x_spin.value(),
            self.roi_y_spin.value(),
            self.roi_w_spin.value(),
            self.roi_h_spin.value(),
        )

    def _shift_view_state_for_insert(self, insert_index: int, branch_index: int = 0) -> None:
        self._view_rois = {
            (
                key_branch,
                key_index + 1 if key_branch == branch_index and key_index >= insert_index else key_index,
            ): roi
            for (key_branch, key_index), roi in self._view_rois.items()
        }
        self._applied_view_outputs = {
            (
                key_branch,
                key_index + 1 if key_branch == branch_index and key_index >= insert_index else key_index,
            ): path
            for (key_branch, key_index), path in self._applied_view_outputs.items()
        }

    def _shift_view_state_for_remove(self, remove_index: int, branch_index: int = 0) -> None:
        self._view_rois = {
            (
                key_branch,
                key_index - 1 if key_branch == branch_index and key_index > remove_index else key_index,
            ): roi
            for (key_branch, key_index), roi in self._view_rois.items()
            if not (key_branch == branch_index and key_index == remove_index)
        }
        self._applied_view_outputs = {
            (
                key_branch,
                key_index - 1 if key_branch == branch_index and key_index > remove_index else key_index,
            ): path
            for (key_branch, key_index), path in self._applied_view_outputs.items()
            if not (key_branch == branch_index and key_index == remove_index)
        }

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
        self._current_image = image
        self._view_rois = {}
        self._applied_view_outputs = {}
        self.annotation_model.select_image(image)
        image_path = self.image_model.image_path(image)
        self.image_canvas.load_image(image_path)
        self._ensure_view_roi(self._current_view_index)
        self._sync_roi_controls()
        self.refresh_annotation_overlays()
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

    def refresh_annotation_overlays(self) -> None:
        self.image_canvas.clear_overlays()
        for annotation in self.annotation_model.annotations():
            if annotation.type == AnnotationType.BBOX and annotation.bbox is not None:
                self.image_canvas.add_bbox_overlay(annotation.bbox)
            if annotation.type == AnnotationType.POLYGON and annotation.points:
                self.image_canvas.add_polygon_overlay(annotation.points)
