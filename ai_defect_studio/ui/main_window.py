from __future__ import annotations

from PyQt5.QtCore import Qt
from pathlib import Path

from PyQt5.QtWidgets import (
    QAction,
    QDockWidget,
    QLabel,
    QListWidget,
    QMainWindow,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.app_context import AppContext
from ai_defect_studio.app.navigation import MAIN_MENUS, WORKFLOW_STEPS
from ai_defect_studio.app.project_manager import ProjectManagerModel
from ai_defect_studio.ui.dialogs.project_manager_dialog import ProjectManagerDialog
from ai_defect_studio.ui.pages.project_workspace_page import ProjectWorkspacePage
from ai_defect_studio.ui.pages.welcome_page import WelcomePage
from ai_defect_studio.ui.theme import DARK_QSS
from ai_defect_studio.ui.widgets.image_list_panel import ImageListPanel
from ai_defect_studio.ui.widgets.annotation_manager_panel import AnnotationManagerPanel
from ai_defect_studio.ui.widgets.tag_manager_panel import TagManagerPanel
from ai_defect_studio.ui.widgets.model_assistant_panel import ModelAssistantPanel
from ai_defect_studio.ui.widgets.evaluation_panel import EvaluationPanel


class MainWindow(QMainWindow):
    def __init__(self, context: AppContext | None = None) -> None:
        super().__init__()
        self.context = context or AppContext()
        self.setWindowTitle("AI Defect Studio")
        self.resize(1280, 820)
        self.setStyleSheet(DARK_QSS)

        self._build_menus()
        self._build_workflow_toolbar()
        self.setCentralWidget(WelcomePage(self, on_project_manager=self.show_project_manager))
        self.statusBar().showMessage("就绪")

    def _build_menus(self) -> None:
        menu_bar = self.menuBar()
        for menu_definition in MAIN_MENUS:
            menu = menu_bar.addMenu(menu_definition.label)
            for action_label in menu_definition.actions:
                action = QAction(action_label, self)
                if action_label == "工程管理":
                    action.triggered.connect(self.show_project_manager)
                menu.addAction(action)

    def _build_workflow_toolbar(self) -> None:
        toolbar = QToolBar("工程流程")
        toolbar.setMovable(False)
        toolbar.setAllowedAreas(Qt.TopToolBarArea)
        self.addToolBar(Qt.TopToolBarArea, toolbar)

        for step in WORKFLOW_STEPS:
            label = QLabel(f"  {step.label}  ")
            label.setToolTip(step.status)
            toolbar.addWidget(label)

    def show_project_manager(self) -> None:
        dialog = ProjectManagerDialog(
            ProjectManagerModel(self.context),
            self,
            on_project_open=lambda project: self.open_project(project.root),
        )
        dialog.exec_()

    def open_project(self, project_root: Path) -> None:
        project = self.context.open_project(project_root)
        self.setWindowTitle(f"AI Defect Studio - {project.name}")
        page = ProjectWorkspacePage(project, self)
        self.setCentralWidget(page)
        self._build_left_annotation_toolbar()
        self._build_right_step_panel(page)
        self.statusBar().showMessage(f"当前工程: {project.name}")

    def _build_left_annotation_toolbar(self) -> None:
        existing = self.findChild(QToolBar, "LeftAnnotationToolBar")
        if existing is not None:
            self.removeToolBar(existing)

        toolbar = QToolBar("标注工具")
        toolbar.setObjectName("LeftAnnotationToolBar")
        toolbar.setMovable(False)
        toolbar.setAllowedAreas(Qt.LeftToolBarArea)
        for label in ["选择", "移动", "适应", "矩形", "多边形"]:
            toolbar.addAction(QAction(label, self))
        self.addToolBar(Qt.LeftToolBarArea, toolbar)

    def _build_right_step_panel(self, page: ProjectWorkspacePage | None = None) -> None:
        existing = self.findChild(QDockWidget, "RightStepPanel")
        if existing is not None:
            self.removeDockWidget(existing)
            existing.deleteLater()

        dock = QDockWidget("流程步骤", self)
        dock.setObjectName("RightStepPanel")
        dock.setAllowedAreas(Qt.RightDockWidgetArea)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        steps = QListWidget()
        steps.setObjectName("RightStepList")
        for label in ["1 数据/标注", "2 训练/推理", "3 评估/导出"]:
            steps.addItem(label)
        layout.addWidget(steps)

        if page is not None:
            image_panel = ImageListPanel(page.image_model, container)
            image_panel.imageSelected.connect(page.display_image)
            image_panel.refresh()
            layout.addWidget(image_panel, 1)

            tag_panel = TagManagerPanel(page.annotation_model, container)
            annotation_panel = AnnotationManagerPanel(page.annotation_model, container)

            image_panel.imageSelected.connect(lambda _image: annotation_panel.refresh())
            tag_panel.tag_list.model().rowsInserted.connect(lambda *_args: annotation_panel.refresh())
            annotation_panel.annotation_list.model().rowsInserted.connect(lambda *_args: page.refresh_annotation_overlays())
            layout.addWidget(tag_panel)
            layout.addWidget(annotation_panel, 1)
            layout.addWidget(ModelAssistantPanel(page.project, container), 2)
            layout.addWidget(EvaluationPanel(page.project, container), 2)

        dock.setWidget(container)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
