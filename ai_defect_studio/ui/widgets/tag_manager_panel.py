from __future__ import annotations

from PyQt5.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel
from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.ui.widgets.design_components import ListPlaceholder, set_button_variant


class ColorPickerButton(QPushButton):
    colorChanged = pyqtSignal(str)

    def __init__(self, color: str = "#FF5C7A", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TagColorPickerButton")
        self.setMinimumHeight(34)
        self.setIconSize(QSize(22, 22))
        self.setToolTip("选择标签颜色")
        self.setAccessibleName("标签颜色选择器")
        self._color = "#FF5C7A"
        self.set_color(color, emit=False)
        self.clicked.connect(self.choose_color)

    def color(self) -> str:
        return self._color

    def text(self) -> str:
        return self._color

    def setText(self, color: str) -> None:
        self.set_color(color, emit=False)

    def set_color(self, color: str, *, emit: bool = True) -> None:
        selected = QColor(str(color))
        if not selected.isValid():
            selected = QColor("#FF5C7A")
        normalized = selected.name(QColor.HexRgb).upper()
        changed = normalized != self._color
        self._color = normalized
        super().setText(normalized)
        self._refresh_swatch(selected)
        if changed and emit:
            self.colorChanged.emit(normalized)

    def choose_color(self) -> None:
        selected = QColorDialog.getColor(
            QColor(self._color),
            self,
            "选择标签颜色",
            QColorDialog.DontUseNativeDialog,
        )
        if selected.isValid():
            self.set_color(selected.name(QColor.HexRgb))

    def _refresh_swatch(self, color: QColor) -> None:
        swatch = QPixmap(22, 22)
        swatch.fill(Qt.transparent)
        painter = QPainter(swatch)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#687386"), 1))
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(1, 1, 20, 20), 4, 4)
        painter.end()
        self.setIcon(QIcon(swatch))


class TagManagerPanel(QWidget):
    tagVisibilityChanged = pyqtSignal(object)
    tagSelected = pyqtSignal(int)

    def __init__(self, model: AnnotationManagerModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TagManagerPanel")
        self.model = model
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("请输入标签")
        self.display_name_input = QLineEdit()
        self.color_input = ColorPickerButton("#FF5C7A")
        self.shortcut_input = QLineEdit()
        self.tag_list = QListWidget()
        self.tag_list.setObjectName("TagList")
        self._displayed_module_id: str | None = None
        self._hidden_tag_ids: dict[str, set[int]] = {}
        self.empty_state = ListPlaceholder(self.tag_list, "暂无标签\n先创建标签，再开始标注")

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
        rename_button = QPushButton("重命名")
        delete_button = QPushButton("删除")
        set_button_variant(add_button, "primary")
        set_button_variant(delete_button, "danger")
        declare_icon(add_button, "add")
        declare_icon(rename_button, "fa5s.pen")
        declare_icon(delete_button, "fa5s.trash-alt")
        add_button.clicked.connect(self.add_tag)
        rename_button.clicked.connect(self.rename_tag)
        delete_button.clicked.connect(self.delete_tag)
        buttons.addWidget(add_button)
        buttons.addWidget(rename_button)
        buttons.addWidget(delete_button)
        layout.addLayout(buttons)
        self.show_all_checkbox = QCheckBox("显示全部标签标注")
        self.show_all_checkbox.setObjectName("ShowAllAnnotationTags")
        self.show_all_checkbox.setChecked(True)
        self.show_all_checkbox.setToolTip("仅控制画布上的标注显隐，不会删除标注数据")
        self.show_all_checkbox.toggled.connect(self._set_all_tags_visible)
        layout.addWidget(self.show_all_checkbox)
        layout.addWidget(self.tag_list)
        self.status_label = QLabel("标签仅作用于当前流程模块")
        self.status_label.setObjectName("InlineStatusLabel")
        self.status_label.setProperty("severity", "info")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.tag_list.itemChanged.connect(self._tag_check_state_changed)
        self.tag_list.currentItemChanged.connect(self._current_tag_changed)
        self.refresh()

    def _set_status(self, text: str, severity: str = "info") -> None:
        self.status_label.setText(text)
        self.status_label.setProperty("severity", severity)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def add_tag(self) -> None:
        name = self.name_input.text().strip()
        if not name:
            self._set_status("请输入标签英文名。", "warning")
            return
        try:
            self.model.add_tag(
                name=name,
                display_name=self.display_name_input.text().strip() or name,
                color=self.color_input.text().strip() or "#FF5C7A",
                shortcut=self.shortcut_input.text().strip(),
            )
        except ValueError as exc:
            self._set_status(str(exc), "error")
            return
        self.refresh()
        self._set_status(f"标签 {name} 已创建。", "success")

    def refresh(self) -> None:
        self._remember_hidden_tags()
        selected_item = self.tag_list.currentItem()
        selected_id = int(selected_item.data(Qt.UserRole)) if selected_item is not None else None
        module_key = self.model.module_id or "__legacy__"
        hidden_ids = self._hidden_tag_ids.get(module_key, set())
        self.tag_list.blockSignals(True)
        self.tag_list.clear()
        for tag in self.model.tags():
            display_name = tag.display_name or tag.name
            shortcut = f"  [{tag.shortcut}]" if tag.shortcut else ""
            item = QListWidgetItem(f"{display_name}  ·  {tag.name}{shortcut}")
            item.setData(Qt.UserRole, tag.id)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked if tag.id in hidden_ids else Qt.Checked)
            swatch = QPixmap(14, 14)
            swatch.fill(QColor(tag.color))
            item.setIcon(QIcon(swatch))
            self.tag_list.addItem(item)
            if tag.id == selected_id:
                self.tag_list.setCurrentItem(item)
        self.tag_list.blockSignals(False)
        self._displayed_module_id = self.model.module_id
        self._sync_show_all_checkbox()
        self.empty_state.set_empty(self.tag_list.count() == 0)
        self.tagVisibilityChanged.emit(self.visible_tag_ids())

    def visible_tag_ids(self) -> set[int]:
        return {
            int(self.tag_list.item(row).data(Qt.UserRole))
            for row in range(self.tag_list.count())
            if self.tag_list.item(row).checkState() == Qt.Checked
        }

    def _remember_hidden_tags(self) -> None:
        if self._displayed_module_id is None and self.tag_list.count() == 0:
            return
        module_key = self._displayed_module_id or "__legacy__"
        self._hidden_tag_ids[module_key] = {
            int(self.tag_list.item(row).data(Qt.UserRole))
            for row in range(self.tag_list.count())
            if self.tag_list.item(row).checkState() != Qt.Checked
        }

    def _tag_check_state_changed(self, _item: QListWidgetItem) -> None:
        self._remember_hidden_tags()
        self._sync_show_all_checkbox()
        self.tagVisibilityChanged.emit(self.visible_tag_ids())

    def _set_all_tags_visible(self, checked: bool) -> None:
        self.tag_list.blockSignals(True)
        for row in range(self.tag_list.count()):
            self.tag_list.item(row).setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.tag_list.blockSignals(False)
        self._remember_hidden_tags()
        self.tagVisibilityChanged.emit(self.visible_tag_ids())

    def _sync_show_all_checkbox(self) -> None:
        all_visible = all(
            self.tag_list.item(row).checkState() == Qt.Checked
            for row in range(self.tag_list.count())
        )
        self.show_all_checkbox.blockSignals(True)
        self.show_all_checkbox.setChecked(all_visible)
        self.show_all_checkbox.blockSignals(False)

    def _current_tag_changed(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        tag_id = int(item.data(Qt.UserRole))
        tag = next((candidate for candidate in self.model.tags() if candidate.id == tag_id), None)
        if tag is not None:
            self.name_input.setText(tag.name)
            self.display_name_input.setText(tag.display_name)
            self.color_input.setText(tag.color)
            self.shortcut_input.setText(tag.shortcut)
        self.tagSelected.emit(tag_id)

    def rename_tag(self) -> None:
        item = self.tag_list.currentItem()
        name = self.name_input.text().strip()
        if item is None:
            self._set_status("请先选择需要重命名的标签。", "warning")
            return
        if not name:
            self._set_status("请输入新的标签英文名。", "warning")
            return
        try:
            self.model.rename_tag(
                int(item.data(Qt.UserRole)),
                name,
                self.display_name_input.text().strip() or name,
            )
        except ValueError as exc:
            self._set_status(str(exc), "error")
            return
        self.refresh()
        self._set_status(f"标签已重命名为 {name}。", "success")

    def delete_tag(self) -> None:
        item = self.tag_list.currentItem()
        if item is None:
            self._set_status("请先选择需要删除的标签。", "warning")
            return
        try:
            self.model.delete_tag(int(item.data(Qt.UserRole)))
        except ValueError as exc:
            QMessageBox.warning(self, "无法删除标签", str(exc))
            self._set_status(str(exc), "error")
            return
        self.refresh()
        self._set_status("标签已删除。", "success")
