from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PyQt5.QtCore import QTimer, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QAction,
    QActionGroup,
    QApplication,
    QDockWidget,
    QFileDialog,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QToolBar,
)

from ai_defect_studio.app.app_context import AppContext
from ai_defect_studio.app.navigation import MAIN_MENUS
from ai_defect_studio.app.project_manager import ProjectManagerModel
from ai_defect_studio.domain.project import Project, utc_now_iso
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.workspace_service import WorkspaceService
from ai_defect_studio.ui.dialogs.project_manager_dialog import ProjectManagerDialog
from ai_defect_studio.ui.pages.project_workspace_page import ProjectWorkspacePage
from ai_defect_studio.ui.pages.welcome_page import WelcomePage
from ai_defect_studio.ui.theme import ThemeManager, ThemeMode


class MainWindow(QMainWindow):
    RECENT_PROJECTS_KEY = "ui/recentProjects"

    def __init__(self, context: AppContext | None = None) -> None:
        super().__init__()
        self.context = context or AppContext()
        self.theme_manager = ThemeManager(parent=self)
        self.actions: dict[str, QAction] = {}
        self.setWindowTitle("VisionDefect Studio")
        self.resize(1280, 820)
        self.setMinimumSize(1024, 700)
        self.theme_manager.apply()

        self._build_menus()
        self.show_welcome_page()
        self.theme_manager.refresh_widget_icons(self)
        self.statusBar().showMessage("就绪")

    def _build_menus(self) -> None:
        handlers = self._menu_handlers()
        unsupported = {
            "检查更新",
            "标注格式转换",
            "缩略图缓存",
            "删除图片",
        }
        settings_menu: QMenu | None = None
        for menu_definition in MAIN_MENUS:
            menu = self.menuBar().addMenu(menu_definition.label)
            if menu_definition.label.startswith("设置"):
                settings_menu = menu
            for action_label in menu_definition.actions:
                action = QAction(action_label, self)
                action.setObjectName(f"MenuAction_{action_label}")
                self.actions[action_label] = action
                handler = handlers.get(action_label)
                if handler is not None:
                    action.triggered.connect(lambda _checked=False, callback=handler: callback())
                elif action_label in unsupported:
                    action.setEnabled(False)
                    action.setStatusTip("该功能将在后续阶段提供")
                else:
                    action.setEnabled(False)
                    action.setStatusTip("当前页面暂不支持此命令")
                menu.addAction(action)

        if settings_menu is not None:
            settings_menu.addSeparator()
            theme_menu = settings_menu.addMenu("界面主题")
            theme_group = QActionGroup(self)
            theme_group.setExclusive(True)
            self.theme_actions: dict[ThemeMode, QAction] = {}
            for mode, label in (
                (ThemeMode.SYSTEM, "跟随系统"),
                (ThemeMode.DARK, "深色"),
                (ThemeMode.LIGHT, "浅色"),
            ):
                action = QAction(label, self, checkable=True)
                action.setObjectName(f"ThemeAction_{mode.value}")
                action.setChecked(self.theme_manager.mode == mode)
                action.triggered.connect(lambda _checked=False, selected=mode: self._set_theme(selected))
                theme_group.addAction(action)
                theme_menu.addAction(action)
                self.theme_actions[mode] = action

    def _menu_handlers(self) -> dict[str, object]:
        return {
            "工程管理": self.show_project_manager,
            "新建工程": self.show_new_project,
            "打开工程": self.open_project_folder,
            "保存工程": self.save_current_project,
            "退出": lambda: QApplication.instance().quit(),
            "当前版本更新说明": lambda: self.open_local_document(Path.cwd() / "README.md"),
            "快捷键学习": self.show_shortcuts,
            "导入图片": self.import_images,
            "导入文件夹": self.import_image_folder,
            "图片筛选": self.focus_image_filter,
            "训练参数": lambda: self.show_workspace_stage("training", "training"),
            "开始训练": self.start_training,
            "选择模型": self.select_inference_model,
            "批量推理": self.run_batch_inference,
            "模型管理": lambda: self.show_workspace_stage("training", "export"),
            "模型评估": lambda: self.show_workspace_stage("evaluation"),
            "导出 ONNX": lambda: self.show_workspace_stage("training", "export"),
            "生成 SDK": lambda: self.show_workspace_stage("training", "export"),
            "生成模型发布包": lambda: self.show_workspace_stage("training", "export"),
            "软件设置": self.show_settings_hint,
            "主题设置": self.show_settings_hint,
            "配置首选项": self.show_settings_hint,
            "欢迎页": self.show_welcome_page,
            "工程视图": self.show_project_workspace,
            "训练视图": lambda: self.show_workspace_stage("training", "training"),
            "使用文档": lambda: self.open_local_document(Path.cwd() / "README.md"),
            "开发文档": lambda: self.open_local_document(Path.cwd() / "docs" / "UI_DESIGN_SYSTEM.md"),
            "关于": self.show_about,
        }

    def _set_theme(self, mode: ThemeMode) -> None:
        self.theme_manager.set_mode(mode)
        self.theme_manager.refresh_widget_icons(self)
        self.statusBar().showMessage(f"界面主题：{self.theme_actions[mode].text()}", 2400)

    def show_project_manager(self) -> None:
        dialog = ProjectManagerDialog(
            ProjectManagerModel(self.context),
            self,
            on_project_open=lambda project: self.open_project(project.root),
        )
        dialog.exec_()

    def show_new_project(self) -> None:
        dialog = ProjectManagerDialog(
            ProjectManagerModel(self.context),
            self,
            on_project_open=lambda project: self.open_project(project.root),
        )
        QTimer.singleShot(0, dialog.show_new_project_dialog)
        dialog.exec_()

    def open_project_folder(self) -> None:
        initial = self.context.current_workspace.root if self.context.current_workspace else Path.cwd()
        selected = QFileDialog.getExistingDirectory(self, "打开工程", str(initial))
        if not selected:
            return
        project_root = Path(selected)
        if not (project_root / "project.json").is_file():
            QMessageBox.warning(self, "无法打开工程", "所选文件夹不是 VisionDefect Studio 工程。")
            return
        self.open_project(project_root)

    def open_project(self, project_root: Path) -> None:
        project = replace(self.context.open_project(project_root), updated_at=utc_now_iso())
        self.context.current_project = project
        self.context.project_service.save_project(project)
        self._record_recent_project(project.root)
        self._clear_legacy_project_chrome()
        self.setWindowTitle(f"VisionDefect Studio - {project.name}")
        self.setCentralWidget(ProjectWorkspacePage(project, self, on_project_manager=self.show_project_manager))
        self.theme_manager.refresh_widget_icons(self)
        self.statusBar().showMessage(f"当前工程: {project.name}")

    def save_current_project(self) -> None:
        project = self.context.current_project
        page = self.workspace_page()
        if project is None or page is None:
            self.statusBar().showMessage("当前没有打开的工程", 2400)
            return
        project = replace(project, updated_at=utc_now_iso())
        self.context.current_project = project
        self.context.project_service.save_project(project)
        page.workflow_service.save(project, page.workflow)
        self._record_recent_project(project.root)
        self.statusBar().showMessage("工程已保存", 2400)

    def show_welcome_page(self) -> None:
        self.setWindowTitle("VisionDefect Studio")
        page = WelcomePage(
            self,
            on_project_manager=self.show_project_manager,
            projects=self.recent_projects(),
            on_project_open=self.open_project,
            on_link=self.handle_welcome_link,
        )
        self.setCentralWidget(page)
        self.theme_manager.refresh_widget_icons(self)
        self.statusBar().showMessage("就绪")

    def show_project_workspace(self) -> None:
        if self.context.current_project is None:
            self.show_project_manager()
            return
        self.open_project(self.context.current_project.root)

    def workspace_page(self) -> ProjectWorkspacePage | None:
        page = self.centralWidget()
        return page if isinstance(page, ProjectWorkspacePage) else None

    def show_workspace_stage(self, stage: str, assistant_page: str = "") -> bool:
        page = self.workspace_page()
        if page is None:
            self.statusBar().showMessage("请先打开工程", 2400)
            return False
        if not page.has_flow_modules():
            self.statusBar().showMessage("请先点击输入右侧的 + 添加模块", 3200)
            return False
        if page.current_flow_mode() == "view":
            page.show_flow_module(page.current_view_index(), page.current_branch_index())
        page.show_stage(stage)
        if assistant_page == "training":
            page.model_assistant_panel.show_training_page()
        elif assistant_page == "export":
            page.model_assistant_panel.show_export_page()
        return True

    def import_images(self) -> None:
        page = self.workspace_page()
        if page is None:
            self.statusBar().showMessage("请先打开工程", 2400)
            return
        page.import_image_files()

    def import_image_folder(self) -> None:
        page = self.workspace_page()
        if page is None:
            self.statusBar().showMessage("请先打开工程", 2400)
            return
        page.import_image_folder()

    def focus_image_filter(self) -> None:
        page = self.workspace_page()
        if page is None:
            return
        search = page.findChild(QLineEdit, "ImageSearchInput")
        if search is not None:
            search.setFocus()

    def start_training(self) -> None:
        page = self.workspace_page()
        if page is None:
            self.statusBar().showMessage("请先打开工程", 2400)
            return
        if not self.show_workspace_stage("training", "training"):
            return
        page.model_assistant_panel.start_training_async()

    def select_inference_model(self) -> None:
        page = self.workspace_page()
        if page is None:
            self.statusBar().showMessage("请先打开工程", 2400)
            return
        if not self.show_workspace_stage("training"):
            return
        page.model_assistant_panel.show_inference_page()
        page.model_assistant_panel.select_inference_model()

    def run_batch_inference(self) -> None:
        page = self.workspace_page()
        if page is None:
            self.statusBar().showMessage("请先打开工程", 2400)
            return
        if not self.show_workspace_stage("training"):
            return
        page.model_assistant_panel.show_inference_page()
        page.model_assistant_panel.run_inference_async()

    def handle_welcome_link(self, name: str) -> None:
        if name == "快捷键":
            self.show_shortcuts()
        elif name == "版本说明":
            self.open_local_document(Path.cwd() / "README.md")
        elif name == "使用文档":
            self.open_local_document(Path.cwd() / "README.md")
        elif name == "开发文档":
            self.open_local_document(Path.cwd() / "docs" / "UI_DESIGN_SYSTEM.md")
        else:
            self.show_settings_hint()

    def show_shortcuts(self) -> None:
        QMessageBox.information(
            self,
            "常用快捷键",
            "Ctrl+S：保存当前标注\nS：保存并进入下一张\nD：标记 OK 并进入下一张\n"
            "Ctrl+Z：撤销标注\nCtrl+Shift+Z：重做标注\n"
            "Q / ←：上一张图片\nW / →：下一张图片\n"
            "V：选择编辑\nH：移动画布\nB：矩形框\n"
            "C：圆形掩膜\nP：多边形\nM：掩膜画笔\nE：橡皮擦\n"
            "[ / ]：减小 / 增大笔刷\n"
            "数字或自定义标签键：切换标签\nDelete：删除选中标注\n"
            "鼠标滚轮：缩放图像\n0：适应窗口\nEsc：取消绘制\nEnter：完成多边形",
        )

    def show_settings_hint(self) -> None:
        self.statusBar().showMessage("主题设置位于 设置(S) > 界面主题", 3200)

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "关于 VisionDefect Studio",
            "VisionDefect Studio\n工业图像标注、训练、推理与模型导出工作台",
        )

    def open_local_document(self, path: Path) -> None:
        if path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))
        else:
            self.statusBar().showMessage(f"未找到文档：{path}", 3200)

    def recent_projects(self) -> list[Project]:
        raw = self.theme_manager.settings.value(self.RECENT_PROJECTS_KEY, [])
        recent_paths = [raw] if isinstance(raw, str) else list(raw or [])
        candidates = [Path(path) for path in recent_paths]

        if self.context.current_workspace is not None:
            candidates.extend(project.root for project in self.context.list_projects())
        default_workspace = Path.cwd() / "Aidi_workspace_root"
        if (default_workspace / "workspace.json").is_file():
            candidates.extend(project.root for project in WorkspaceService().list_projects(default_workspace))

        projects: list[Project] = []
        seen: set[Path] = set()
        for root in candidates:
            normalized = root.resolve()
            if normalized in seen or not (normalized / "project.json").is_file():
                continue
            seen.add(normalized)
            try:
                projects.append(ProjectService().load_project(normalized))
            except (OSError, ValueError):
                continue
        return projects[:12]

    def _record_recent_project(self, project_root: Path) -> None:
        normalized = str(Path(project_root).resolve())
        current = [str(project.root.resolve()) for project in self.recent_projects()]
        ordered = [normalized, *[path for path in current if path != normalized]][:12]
        self.theme_manager.settings.setValue(self.RECENT_PROJECTS_KEY, ordered)

    def _clear_legacy_project_chrome(self) -> None:
        toolbar = self.findChild(QToolBar, "LeftAnnotationToolBar")
        if toolbar is not None:
            self.removeToolBar(toolbar)
            toolbar.deleteLater()

        dock = self.findChild(QDockWidget, "RightStepPanel")
        if dock is not None:
            self.removeDockWidget(dock)
            dock.deleteLater()
