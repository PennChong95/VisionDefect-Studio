from __future__ import annotations

from pathlib import Path

from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.project_manager import ProjectManagerModel
from ai_defect_studio.domain.project import TaskType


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
        self.setWindowTitle("工程管理")
        self.resize(760, 480)

        self.workspace_path = QLineEdit()
        self.project_name = QLineEdit()
        self.task_type = QComboBox()
        self.workspace_tree = QTreeWidget()
        self.project_list = QListWidget()
        self.workspace_tree.setObjectName(self.workspace_tree_object_name)
        self.workspace_tree.setHeaderLabels(["工作区 / 工程"])

        for task in TaskType:
            self.task_type.addItem(task.value, task)

        self._build_layout()
        self.project_list.itemDoubleClicked.connect(lambda _item: self.open_selected_project())

    def _build_layout(self) -> None:
        root_layout = QHBoxLayout(self)
        left_layout = QVBoxLayout()
        right_layout = QVBoxLayout()

        workspace_form = QFormLayout()
        workspace_form.addRow("工作区路径", self.workspace_path)
        open_workspace_button = QPushButton("打开工作区")
        open_workspace_button.clicked.connect(self.open_workspace)
        left_layout.addLayout(workspace_form)
        left_layout.addWidget(open_workspace_button)
        left_layout.addWidget(QLabel("工作区树"))
        left_layout.addWidget(self.workspace_tree)
        left_layout.addWidget(QLabel("工程列表"))
        left_layout.addWidget(self.project_list)
        open_project_button = QPushButton("打开工程")
        open_project_button.clicked.connect(self.open_selected_project)
        left_layout.addWidget(open_project_button)

        project_form = QFormLayout()
        project_form.addRow("工程名称", self.project_name)
        project_form.addRow("任务类型", self.task_type)
        create_project_button = QPushButton("新建工程")
        create_project_button.clicked.connect(self.create_project)
        right_layout.addLayout(project_form)
        right_layout.addWidget(create_project_button)
        right_layout.addStretch(1)

        root_layout.addLayout(left_layout, 2)
        root_layout.addLayout(right_layout, 1)

    def open_workspace(self) -> None:
        workspace_text = self.workspace_path.text().strip()
        if not workspace_text:
            return

        self.model.open_workspace(Path(workspace_text))
        self.refresh_projects()

    def create_project(self) -> None:
        name = self.project_name.text().strip()
        if not name:
            return

        task_type = self.task_type.currentData()
        project = self.model.create_project(name, task_type)
        self.refresh_projects()
        self._notify_project_opened(project)

    def refresh_projects(self) -> None:
        self.project_list.clear()
        projects = self.model.projects()
        for project in projects:
            self.project_list.addItem(f"{project.name}  [{project.task_type.value}]")
        self.refresh_workspace_tree()

    def refresh_workspace_tree(self) -> None:
        self.workspace_tree.clear()
        try:
            tree = self.model.workspace_tree()
        except RuntimeError:
            return

        root_item = QTreeWidgetItem([str(tree.root)])
        self.workspace_tree.addTopLevelItem(root_item)
        for project in tree.projects:
            root_item.addChild(QTreeWidgetItem([f"{project.name}  [{project.task_type.value}]"]))
        root_item.setExpanded(True)

    def open_selected_project(self) -> None:
        selected_row = self.project_list.currentRow()
        if selected_row < 0:
            return

        projects = self.model.projects()
        if selected_row >= len(projects):
            return

        project = self.model.open_project(projects[selected_row].root)
        self._notify_project_opened(project)

    def _notify_project_opened(self, project) -> None:
        if self.on_project_open is not None:
            self.on_project_open(project)
