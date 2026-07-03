from __future__ import annotations

from PyQt5.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QVBoxLayout, QWidget

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel


class TagManagerPanel(QWidget):
    def __init__(self, model: AnnotationManagerModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TagManagerPanel")
        self.model = model
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("请输入标签")
        self.display_name_input = QLineEdit()
        self.color_input = QLineEdit("#FF5C7A")
        self.shortcut_input = QLineEdit()
        self.tag_list = QListWidget()
        self.tag_list.setObjectName("TagList")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(QLabel("标签管理"))

        form = QFormLayout()
        form.addRow("英文名", self.name_input)
        form.addRow("显示名", self.display_name_input)
        form.addRow("颜色", self.color_input)
        form.addRow("快捷键", self.shortcut_input)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        add_button = QPushButton("新增标签")
        add_button.clicked.connect(self.add_tag)
        buttons.addWidget(add_button)
        layout.addLayout(buttons)
        layout.addWidget(self.tag_list)
        self.refresh()

    def add_tag(self) -> None:
        name = self.name_input.text().strip()
        if not name:
            return
        self.model.add_tag(
            name=name,
            display_name=self.display_name_input.text().strip() or name,
            color=self.color_input.text().strip() or "#FF5C7A",
            shortcut=self.shortcut_input.text().strip(),
        )
        self.refresh()

    def refresh(self) -> None:
        self.tag_list.clear()
        for tag in self.model.tags():
            self.tag_list.addItem(f"{tag.id}  {tag.name}  {tag.display_name}")
