from __future__ import annotations

from PyQt5.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt5.QtWidgets import QCheckBox, QComboBox, QGridLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.domain.tag import Tag
from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.ui.widgets.design_components import ListPlaceholder, set_button_variant


class AnnotationManagerPanel(QWidget):
    annotationsChanged = pyqtSignal()
    saveRequested = pyqtSignal()
    saveAndNextRequested = pyqtSignal()
    markOkAndNextRequested = pyqtSignal()
    clearRequested = pyqtSignal()

    def __init__(self, model: AnnotationManagerModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AnnotationManagerPanel")
        self.model = model
        self.task_type: TaskType | None = None
        self.use_default_tag_checkbox = QCheckBox("使用默认标签")
        self.use_default_tag_checkbox.setObjectName("UseDefaultAnnotationTag")
        self.use_default_tag_checkbox.setChecked(True)
        self.use_default_tag_checkbox.setToolTip(
            "开启后新标注直接使用当前标签并保持绘制工具；关闭时，多标签工程会在保存前确认标签"
        )
        self.tag_select = QComboBox()
        self.tag_select.setObjectName("CurrentAnnotationTag")
        self.bbox_input = QLineEdit("10,10,80,80")
        self.polygon_input = QLineEdit("10,10;80,10;40,60")
        self.annotation_list = QListWidget()
        self.annotation_list.setObjectName("AnnotationList")
        self.empty_state = ListPlaceholder(self.annotation_list, "暂无标注\n在画布上使用当前任务对应的标注工具")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(QLabel("标注管理"))

        self.review_state_label = QLabel("当前图片：未选择")
        self.review_state_label.setObjectName("AnnotationReviewState")
        self.review_state_label.setProperty("state", "none")
        layout.addWidget(self.review_state_label)

        current_tag_label = QLabel("当前标签")
        current_tag_label.setProperty("muted", True)
        layout.addWidget(current_tag_label)
        layout.addWidget(self.tag_select)
        layout.addWidget(self.use_default_tag_checkbox)
        self.coordinate_input_toggle = QPushButton("精确坐标输入")
        self.coordinate_input_toggle.setObjectName("AnnotationCoordinateInputToggle")
        self.coordinate_input_toggle.setCheckable(True)
        self.coordinate_input_toggle.setToolTip("展开后可通过数值坐标创建标注；常规标注请直接使用画布工具")
        declare_icon(self.coordinate_input_toggle, "fa5s.keyboard")
        self.coordinate_input_toggle.toggled.connect(self._update_available_actions)
        layout.addWidget(self.coordinate_input_toggle)
        self.bbox_input.setPlaceholderText("矩形框：x1, y1, x2, y2")
        self.bbox_input.setToolTip("高级坐标输入；也可直接在画布上绘制矩形框")
        self.polygon_input.setPlaceholderText("多边形：x,y; x,y; ...")
        self.polygon_input.setToolTip("高级坐标输入；也可直接在画布上绘制多边形")
        layout.addWidget(self.bbox_input)
        layout.addWidget(self.polygon_input)

        buttons = QGridLayout()
        self.classify_button = QPushButton("分类标注")
        self.bbox_button = QPushButton("添加矩形框")
        self.polygon_button = QPushButton("添加多边形")
        self.export_detect_button = QPushButton("导出 Detect")
        self.export_segment_button = QPushButton("导出 Segment")
        delete_button = QPushButton("删除选中")
        self.save_button = QPushButton("保存")
        self.save_next_button = QPushButton("保存并下一张")
        self.ok_next_button = QPushButton("OK 并下一张")
        self.clear_button = QPushButton("清除当前标注")
        self.undo_button = QPushButton("撤销")
        self.redo_button = QPushButton("重做")
        copy_button = QPushButton("复制上一张")
        set_button_variant(self.classify_button, "primary")
        set_button_variant(self.bbox_button, "primary")
        set_button_variant(self.polygon_button, "primary")
        set_button_variant(self.save_next_button, "primary")
        set_button_variant(delete_button, "danger")
        set_button_variant(self.clear_button, "danger")
        for button, icon_name in [
            (self.classify_button, "annotation"),
            (self.bbox_button, "bbox"),
            (self.polygon_button, "polygon"),
            (delete_button, "fa5s.trash-alt"),
            (self.save_button, "save"),
            (self.save_next_button, "fa5s.save"),
            (self.ok_next_button, "success"),
            (self.clear_button, "fa5s.eraser"),
            (self.undo_button, "undo"),
            (self.redo_button, "redo"),
            (copy_button, "fa5s.copy"),
            (self.export_detect_button, "fa5s.file-export"),
            (self.export_segment_button, "fa5s.file-export"),
        ]:
            declare_icon(button, icon_name)
        self.classify_button.clicked.connect(self.add_classification)
        self.bbox_button.clicked.connect(self.add_bbox)
        self.polygon_button.clicked.connect(self.add_polygon)
        self.export_detect_button.clicked.connect(self.export_yolo_detect)
        self.export_segment_button.clicked.connect(self.export_yolo_segment)
        delete_button.clicked.connect(self.delete_selected)
        self.save_button.clicked.connect(self.saveRequested.emit)
        self.save_next_button.clicked.connect(self.saveAndNextRequested.emit)
        self.ok_next_button.clicked.connect(self.markOkAndNextRequested.emit)
        self.clear_button.clicked.connect(self.clearRequested.emit)
        self.undo_button.clicked.connect(self.undo)
        self.redo_button.clicked.connect(self.redo)
        copy_button.clicked.connect(self.copy_previous)
        self.save_button.setToolTip("保存当前图片标注 (Ctrl+S)")
        self.save_next_button.setToolTip("保存当前标注并跳转下一张 (S)")
        self.ok_next_button.setToolTip("清除缺陷标注，将当前图片确认为 OK 并跳转 (D)")
        self.clear_button.setToolTip("清除当前图片全部标注或 OK 状态，并恢复为未标注")
        self.undo_button.setToolTip("撤销上一次标注操作 (Ctrl+Z)")
        self.redo_button.setToolTip("重做标注操作 (Ctrl+Shift+Z)")
        for index, button in enumerate(
            [
                self.classify_button,
                self.bbox_button,
                self.polygon_button,
                delete_button,
                self.save_button,
                self.save_next_button,
                self.ok_next_button,
                self.clear_button,
                self.undo_button,
                self.redo_button,
                copy_button,
                self.export_detect_button,
                self.export_segment_button,
            ]
        ):
            buttons.addWidget(button, index // 2, index % 2)
        layout.addLayout(buttons)
        layout.addWidget(self.annotation_list)
        self.status_label = QLabel("请选择图片和标签后开始标注")
        self.status_label.setObjectName("InlineStatusLabel")
        self.status_label.setProperty("severity", "info")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.refresh()

    def set_task_type(self, task_type: TaskType | None) -> None:
        self.task_type = task_type
        self._update_available_actions()

    def refresh(self) -> None:
        current_id = self.current_tag().id if self.current_tag() is not None else None
        tag_blocker = QSignalBlocker(self.tag_select)
        annotation_blocker = QSignalBlocker(self.annotation_list.model())
        try:
            self.tag_select.clear()
            for tag in self.model.tags():
                self.tag_select.addItem(f"{tag.name} / {tag.display_name}", tag)
            if current_id is not None:
                for index in range(self.tag_select.count()):
                    tag = self.tag_select.itemData(index)
                    if tag.id == current_id:
                        self.tag_select.setCurrentIndex(index)
                        break

            self.annotation_list.clear()
            for annotation in self.model.annotations():
                item = QListWidgetItem(f"{annotation.type.value}  {annotation.class_name}")
                item.setData(Qt.UserRole, annotation.id)
                self.annotation_list.addItem(item)
        finally:
            del annotation_blocker
            del tag_blocker
        self.empty_state.set_empty(self.annotation_list.count() == 0)
        self._update_available_actions()

    def _update_available_actions(self, *_args) -> None:
        ready = self.model.selected_image is not None and self.tag_select.count() > 0
        self.classify_button.setEnabled(ready and self.task_type == TaskType.CLASSIFY)
        self.bbox_button.setEnabled(ready and self.task_type == TaskType.DETECT)
        self.polygon_button.setEnabled(ready and self.task_type == TaskType.SEGMENT)
        precise = self.coordinate_input_toggle.isChecked()
        self.coordinate_input_toggle.setVisible(
            self.task_type in {TaskType.DETECT, TaskType.SEGMENT}
        )
        self.bbox_input.setVisible(precise and self.task_type == TaskType.DETECT)
        self.polygon_input.setVisible(precise and self.task_type == TaskType.SEGMENT)
        self.bbox_button.setVisible(precise and self.task_type == TaskType.DETECT)
        self.polygon_button.setVisible(precise and self.task_type == TaskType.SEGMENT)
        self.classify_button.setVisible(self.task_type == TaskType.CLASSIFY)
        self.export_detect_button.setVisible(self.task_type == TaskType.DETECT)
        self.export_segment_button.setVisible(self.task_type == TaskType.SEGMENT)
        self.save_button.setEnabled(self.model.selected_image is not None)
        self.save_next_button.setEnabled(self.model.selected_image is not None)
        self.ok_next_button.setEnabled(
            self.model.selected_image is not None
            and self.task_type in {TaskType.DETECT, TaskType.SEGMENT}
        )
        self.ok_next_button.setVisible(self.task_type != TaskType.CLASSIFY)
        self.clear_button.setEnabled(self.model.selected_image is not None)
        self.undo_button.setEnabled(self.model.can_undo())
        self.redo_button.setEnabled(self.model.can_redo())

    def _set_status(self, text: str, severity: str = "info") -> None:
        self.status_label.setText(text)
        self.status_label.setProperty("severity", severity)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _require_ready(self) -> Tag | None:
        if self.model.selected_image is None:
            self._set_status("请先从左侧选择一张图片。", "warning")
            return None
        tag = self.current_tag()
        if tag is None:
            self._set_status("请先在标签管理中创建并选择标签。", "warning")
            return None
        return tag

    def current_tag(self) -> Tag | None:
        tag = self.tag_select.currentData()
        return tag if isinstance(tag, Tag) else None

    def use_default_tag(self) -> bool:
        return self.use_default_tag_checkbox.isChecked()

    def select_tag(self, tag_id: int) -> bool:
        for index in range(self.tag_select.count()):
            tag = self.tag_select.itemData(index)
            if isinstance(tag, Tag) and tag.id == tag_id:
                self.tag_select.setCurrentIndex(index)
                return True
        return False

    def select_tag_by_shortcut(self, key: str) -> bool:
        normalized = key.strip().lower()
        if not normalized:
            return False
        for index in range(self.tag_select.count()):
            tag = self.tag_select.itemData(index)
            if isinstance(tag, Tag) and tag.shortcut.strip().lower() == normalized:
                self.tag_select.setCurrentIndex(index)
                self._set_status(f"当前标签：{tag.display_name or tag.name}", "success")
                return True
        return False

    def set_review_status(self, status: str) -> None:
        labels = {
            "已标注": "当前图片：已标注",
            "OK": "当前图片：已确认 OK",
            "未标注": "当前图片：未标注",
            "未配置": "当前图片：模块未配置",
        }
        state = {
            "已标注": "annotated",
            "OK": "ok",
            "未标注": "unreviewed",
        }.get(status, "none")
        self.review_state_label.setText(labels.get(status, "当前图片：未选择"))
        self.review_state_label.setProperty("state", state)
        self.review_state_label.style().unpolish(self.review_state_label)
        self.review_state_label.style().polish(self.review_state_label)

    def add_classification(self) -> None:
        tag = self._require_ready()
        if tag is None:
            return
        self.model.add_classification(tag)
        self.refresh()
        self._set_status(f"已标注分类：{tag.display_name or tag.name}", "success")
        self.annotationsChanged.emit()

    def add_bbox(self) -> None:
        try:
            values = [int(part.strip()) for part in self.bbox_input.text().split(",")]
            if len(values) != 4:
                raise ValueError
            self.add_bbox_from_fields(*values)
        except ValueError:
            self._set_status("矩形框坐标格式应为 x1, y1, x2, y2。", "error")

    def add_bbox_from_fields(self, x1: int, y1: int, x2: int, y2: int) -> None:
        tag = self._require_ready()
        if tag is None:
            return
        if x2 <= x1 or y2 <= y1:
            self._set_status("矩形框右下角必须位于左上角之后。", "error")
            return
        self.model.add_bbox(tag, x1, y1, x2, y2)
        self.refresh()
        self._set_status("矩形框已添加。", "success")
        self.annotationsChanged.emit()

    def add_polygon(self) -> None:
        try:
            self.add_polygon_from_text(self.polygon_input.text())
        except ValueError:
            self._set_status("多边形坐标格式应为 x,y; x,y; ...，且至少包含 3 个点。", "error")

    def add_polygon_from_text(self, text: str) -> None:
        tag = self._require_ready()
        if tag is None:
            return
        points: list[tuple[int, int]] = []
        for point_text in text.split(";"):
            x_text, y_text = point_text.split(",")
            points.append((int(x_text.strip()), int(y_text.strip())))
        if len(points) < 3:
            raise ValueError("Polygon requires at least three points")
        self.model.add_polygon(tag, points)
        self.refresh()
        self._set_status("多边形已添加。", "success")
        self.annotationsChanged.emit()

    def export_yolo_detect(self):
        return self.model.export_yolo_detect()

    def export_yolo_segment(self):
        return self.model.export_yolo_segment()

    def delete_selected(self) -> None:
        item = self.annotation_list.currentItem()
        if item is None:
            return
        self.model.delete_annotation(str(item.data(Qt.UserRole)))
        self.refresh()
        self._set_status("已删除选中标注。", "success")
        self.annotationsChanged.emit()

    def save_annotations(self) -> bool:
        saved = self.model.save()
        self.refresh()
        self._set_status("当前图片标注已保存。", "success" if saved else "warning")
        return saved

    def undo(self) -> None:
        if self.model.undo():
            self.refresh()
            self._set_status("已撤销上一次标注操作。", "success")
            self.annotationsChanged.emit()

    def redo(self) -> None:
        if self.model.redo():
            self.refresh()
            self._set_status("已重做标注操作。", "success")
            self.annotationsChanged.emit()

    def copy_previous(self) -> None:
        copied = self.model.copy_previous_annotations()
        self.refresh()
        self._set_status(
            f"已复制上一张图片的 {copied} 条标注。" if copied else "上一张图片没有可复制的标注。",
            "success" if copied else "warning",
        )
        if copied:
            self.annotationsChanged.emit()
