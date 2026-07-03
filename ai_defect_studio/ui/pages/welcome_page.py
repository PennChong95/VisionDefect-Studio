from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget


class WelcomePage(QWidget):
    def __init__(
        self,
        parent: QWidget | None = None,
        on_project_manager=None,
    ) -> None:
        super().__init__(parent)
        self.on_project_manager = on_project_manager
        self.setObjectName("WelcomePage")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(18)

        title = QLabel("AI Defect Studio")
        title.setObjectName("TitleLabel")
        title.setAlignment(Qt.AlignLeft)

        subtitle = QLabel("AI 图像缺陷训练与推理开发平台")
        subtitle.setAlignment(Qt.AlignLeft)

        actions_panel = QFrame()
        actions_panel.setObjectName("Panel")
        actions_layout = QVBoxLayout(actions_panel)
        actions_layout.setContentsMargins(18, 18, 18, 18)
        actions_layout.setSpacing(10)

        project_manager_button = QPushButton("工程管理")
        if self.on_project_manager is not None:
            project_manager_button.clicked.connect(self.on_project_manager)
        actions_layout.addWidget(project_manager_button)

        new_project_button = QPushButton("新建工程")
        if self.on_project_manager is not None:
            new_project_button.clicked.connect(self.on_project_manager)
        actions_layout.addWidget(new_project_button)

        for text in ["快速创建数据集", "使用文档"]:
            actions_layout.addWidget(QPushButton(text))

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(actions_panel)
        layout.addStretch(1)
