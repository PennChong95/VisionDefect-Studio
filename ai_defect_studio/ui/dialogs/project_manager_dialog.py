from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.project_manager import ProjectManagerModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.ui.widgets.design_components import ListPlaceholder, set_button_variant


PROJECT_TYPE_OPTIONS: tuple[tuple[str, TaskType], ...] = (
    ("常规图工程", TaskType.DETECT),
    ("带拼图工程", TaskType.MIXED),
    ("混合图工程", TaskType.MIXED),
    ("TIF工程", TaskType.DETECT),
)


class NewProjectDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("NewProjectDialog")
        self.setWindowTitle("新建工程")
        self.setModal(True)
        self.resize(414, 320)
        self.setMinimumSize(380, 300)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(18)

        header = QHBoxLayout()
        title = QLabel("新建工程")
        title.setObjectName("DialogTitle")
        close_button = QPushButton()
        close_button.setObjectName("DialogCloseButton")
        close_button.setFixedSize(26, 26)
        close_button.setToolTip("关闭")
        declare_icon(close_button, "close")
        close_button.clicked.connect(self.reject)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(close_button)
        layout.addLayout(header)

        layout.addWidget(QLabel("工程名称:"))
        self.name_input = QLineEdit()
        self.name_input.setObjectName("NewProjectName")
        self.name_input.setFixedHeight(34)
        layout.addWidget(self.name_input)

        layout.addWidget(QLabel("工程类型"))
        self.type_combo = QComboBox()
        self.type_combo.setObjectName("NewProjectType")
        self.type_combo.setFixedHeight(34)
        for label, task_type in PROJECT_TYPE_OPTIONS:
            self.type_combo.addItem(label, task_type)
        layout.addWidget(self.type_combo)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.confirm_button = QPushButton("确认")
        self.confirm_button.setObjectName("DialogConfirmButton")
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setObjectName("DialogCancelButton")
        self.confirm_button.setFixedSize(80, 34)
        self.cancel_button.setFixedSize(80, 34)
        self.confirm_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)
        set_button_variant(self.confirm_button, "primary")
        buttons.addWidget(self.confirm_button)
        buttons.addWidget(self.cancel_button)
        layout.addStretch(1)
        layout.addLayout(buttons)

    def project_name(self) -> str:
        return self.name_input.text().strip()

    def task_type(self) -> TaskType:
        return self.type_combo.currentData()


class ProjectManagerDialog(QDialog):
    workspace_tree_object_name = "WorkspaceTree"

    def __init__(
        self,
        model: ProjectManagerModel | None = None,
        parent: QWidget | None = None,
        on_project_open=None,
    ) -> None:
        super().__init__(parent)
        self.model = model or ProjectManagerModel()
        self.on_project_open = on_project_open
        if self.model.context.current_workspace is None:
            self.model.open_workspace(Path.cwd() / "Aidi_workspace_root")
        self.setObjectName("ProjectManagerDialog")
        self.setWindowTitle("工程管理")
        self.resize(960, 640)
        self.setMinimumSize(760, 520)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("WorkspaceSearchInput")
        self.search_input.setPlaceholderText("搜索")
        self.workspace_path = QLineEdit()
        self.workspace_path.setObjectName("WorkspacePathInput")
        self.project_name = QLineEdit()
        self.task_type = QComboBox()
        for label, task_type in PROJECT_TYPE_OPTIONS:
            self.task_type.addItem(label, task_type)

        self.workspace_tree = QTreeWidget()
        self.workspace_tree.setObjectName(self.workspace_tree_object_name)
        self.workspace_tree.setHeaderHidden(True)
        self.project_list = QListWidget()
        self.project_list.setObjectName("ProjectList")
        self.project_empty_state = ListPlaceholder(self.project_list, "暂无工程\n新建工程后将在此显示")

        self._build_layout()
        self.project_list.itemDoubleClicked.connect(lambda _item: self.open_selected_project())
        self.search_input.textChanged.connect(self.apply_project_filter)
        self.refresh_projects()

    def _build_layout(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(24, 18, 24, 18)
        title = QLabel("工程管理")
        title.setObjectName("DialogTitle")
        close_button = QPushButton()
        close_button.setObjectName("DialogCloseButton")
        close_button.setFixedSize(28, 28)
        close_button.setToolTip("关闭")
        declare_icon(close_button, "close")
        close_button.clicked.connect(self.reject)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(close_button)
        root.addLayout(header)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setObjectName("ProjectManagerSplitter")
        splitter.setContentsMargins(24, 20, 24, 24)
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter, 1)

        left_panel = QFrame()
        left_panel.setObjectName("ProjectManagerLeftPanel")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(16, 16, 16, 16)
        left_layout.setSpacing(14)
        left_layout.addWidget(self.search_input)

        local_row = QHBoxLayout()
        local_label = QLabel("▦  本地工作区管理  ⟳")
        local_label.setObjectName("ProjectManagerSection")
        load_button = QPushButton("加载其他")
        load_button.setObjectName("LinkButton")
        load_button.clicked.connect(self.open_workspace)
        local_row.addWidget(local_label)
        local_row.addStretch(1)
        local_row.addWidget(load_button)
        left_layout.addLayout(local_row)
        left_layout.addWidget(self.workspace_tree, 1)
        splitter.addWidget(left_panel)

        right_panel = QFrame()
        right_panel.setObjectName("ProjectManagerRightPanel")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(18)

        workspace_header = QHBoxLayout()
        self.workspace_title = QLabel("工作区: 未选择")
        self.workspace_title.setObjectName("WorkspaceTitle")
        workspace_header.addWidget(self.workspace_title)
        workspace_header.addStretch(1)
        right_layout.addLayout(workspace_header)

        create_button = QPushButton("+ 新建工程")
        create_button.setObjectName("CreateProjectButton")
        create_button.setFixedSize(124, 34)
        create_button.setProperty("iconOnPrimary", True)
        declare_icon(create_button, "add")
        create_button.clicked.connect(self.show_new_project_dialog)
        right_layout.addWidget(create_button, alignment=Qt.AlignLeft)

        list_label = QLabel("工程列表  <span style='color:#8d8b9d;font-size:11px'>单击打开工程</span>")
        list_label.setObjectName("ProjectListTitle")
        right_layout.addWidget(list_label)
        right_layout.addWidget(self.project_list)

        open_project_button = QPushButton("打开全部")
        open_project_button.setObjectName("OpenAllProjectsButton")
        open_project_button.clicked.connect(self.open_selected_project)
        right_layout.addWidget(open_project_button, alignment=Qt.AlignLeft)
        right_layout.addStretch(1)
        splitter.addWidget(right_panel)
        splitter.setSizes([360, 520])

    def open_workspace(self) -> None:
        workspace_text = self.workspace_path.text().strip()
        if not workspace_text:
            return

        self.model.open_workspace(Path(workspace_text))
        self.refresh_projects()

    def show_new_project_dialog(self) -> None:
        dialog = NewProjectDialog(self)
        if dialog.exec_() != QDialog.Accepted:
            return
        self.create_project(dialog.project_name(), dialog.task_type())

    def create_project(self, name: str | None = None, task_type: TaskType | None = None) -> None:
        project_name = (name or self.project_name.text()).strip()
        if not project_name:
            return

        project = self.model.create_project(project_name, task_type or self.task_type.currentData())
        self.refresh_projects()
        self._notify_project_opened(project)

    def refresh_projects(self) -> None:
        self.apply_project_filter()
        self.refresh_workspace_tree()
        workspace = self.model.context.current_workspace
        if workspace is not None:
            self.workspace_title.setText(f"工作区: {workspace.root.name}")

    def apply_project_filter(self) -> None:
        filter_text = self.search_input.text().strip().lower()
        self.project_list.clear()
        self._filtered_projects = [
            project
            for project in self.model.projects()
            if not filter_text or filter_text in project.name.lower()
        ]
        for project in self._filtered_projects:
            self.project_list.addItem(f"▧  {project.name}")
        self.project_empty_state.set_empty(self.project_list.count() == 0)

    def refresh_workspace_tree(self) -> None:
        self.workspace_tree.clear()
        try:
            tree = self.model.workspace_tree()
        except RuntimeError:
            return

        root_item = QTreeWidgetItem([tree.root.name])
        self.workspace_tree.addTopLevelItem(root_item)
        for project in tree.projects:
            root_item.addChild(QTreeWidgetItem([f"▧  {project.name}"]))
        root_item.setExpanded(True)

    def open_selected_project(self) -> None:
        selected_row = self.project_list.currentRow()
        if selected_row < 0:
            return

        projects = getattr(self, "_filtered_projects", self.model.projects())
        if selected_row >= len(projects):
            return

        project = self.model.open_project(projects[selected_row].root)
        self._notify_project_opened(project)

    def _notify_project_opened(self, project) -> None:
        if self.on_project_open is not None:
            self.on_project_open(project)
