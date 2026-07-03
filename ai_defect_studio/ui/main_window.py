from __future__ import annotations

from pathlib import Path

from PyQt5.QtWidgets import QAction, QDockWidget, QMainWindow, QToolBar

from ai_defect_studio.app.app_context import AppContext
from ai_defect_studio.app.navigation import MAIN_MENUS
from ai_defect_studio.app.project_manager import ProjectManagerModel
from ai_defect_studio.ui.dialogs.project_manager_dialog import ProjectManagerDialog
from ai_defect_studio.ui.pages.project_workspace_page import ProjectWorkspacePage
from ai_defect_studio.ui.pages.welcome_page import WelcomePage
from ai_defect_studio.ui.theme import DARK_QSS


class MainWindow(QMainWindow):
    def __init__(self, context: AppContext | None = None) -> None:
        super().__init__()
        self.context = context or AppContext()
        self.setWindowTitle("AIDI_3.3.0stable")
        self.resize(1280, 820)
        self.setStyleSheet(DARK_QSS)

        self._build_menus()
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

    def show_project_manager(self) -> None:
        dialog = ProjectManagerDialog(
            ProjectManagerModel(self.context),
            self,
            on_project_open=lambda project: self.open_project(project.root),
        )
        dialog.exec_()

    def open_project(self, project_root: Path) -> None:
        project = self.context.open_project(project_root)
        self._clear_legacy_project_chrome()
        self.setWindowTitle(f"AI Defect Studio - {project.name}")
        self.setCentralWidget(ProjectWorkspacePage(project, self, on_project_manager=self.show_project_manager))
        self.statusBar().showMessage(f"当前工程: {project.name}")

    def _clear_legacy_project_chrome(self) -> None:
        toolbar = self.findChild(QToolBar, "LeftAnnotationToolBar")
        if toolbar is not None:
            self.removeToolBar(toolbar)
            toolbar.deleteLater()

        dock = self.findChild(QDockWidget, "RightStepPanel")
        if dock is not None:
            self.removeDockWidget(dock)
            dock.deleteLater()
