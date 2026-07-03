from __future__ import annotations

from PyQt5.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel
from ai_defect_studio.domain.tag import Tag


class AnnotationManagerPanel(QWidget):
    def __init__(self, model: AnnotationManagerModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AnnotationManagerPanel")
        self.model = model
        self.tag_select = QComboBox()
        self.bbox_input = QLineEdit("10,10,80,80")
        self.polygon_input = QLineEdit("10,10;80,10;40,60")
        self.annotation_list = QListWidget()
        self.annotation_list.setObjectName("AnnotationList")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(QLabel("标注管理"))

        form = QFormLayout()
        form.addRow("当前标签", self.tag_select)
        form.addRow("矩形框 x1,y1,x2,y2", self.bbox_input)
        form.addRow("多边形 x,y;x,y;...", self.polygon_input)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        classify_button = QPushButton("分类标注")
        bbox_button = QPushButton("添加矩形框")
        polygon_button = QPushButton("添加多边形")
        export_detect_button = QPushButton("导出 Detect")
        export_segment_button = QPushButton("导出 Segment")
        classify_button.clicked.connect(self.add_classification)
        bbox_button.clicked.connect(self.add_bbox)
        polygon_button.clicked.connect(self.add_polygon)
        export_detect_button.clicked.connect(self.export_yolo_detect)
        export_segment_button.clicked.connect(self.export_yolo_segment)
        buttons.addWidget(classify_button)
        buttons.addWidget(bbox_button)
        buttons.addWidget(polygon_button)
        buttons.addWidget(export_detect_button)
        buttons.addWidget(export_segment_button)
        layout.addLayout(buttons)
        layout.addWidget(self.annotation_list)
        self.refresh()

    def refresh(self) -> None:
        current_id = self.current_tag().id if self.current_tag() is not None else None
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
            self.annotation_list.addItem(f"{annotation.type.value}  {annotation.class_name}")

    def current_tag(self) -> Tag | None:
        tag = self.tag_select.currentData()
        return tag if isinstance(tag, Tag) else None

    def add_classification(self) -> None:
        tag = self.current_tag()
        if tag is None:
            return
        self.model.add_classification(tag)
        self.refresh()

    def add_bbox(self) -> None:
        values = [int(part.strip()) for part in self.bbox_input.text().split(",")]
        self.add_bbox_from_fields(*values)

    def add_bbox_from_fields(self, x1: int, y1: int, x2: int, y2: int) -> None:
        tag = self.current_tag()
        if tag is None:
            return
        self.model.add_bbox(tag, x1, y1, x2, y2)
        self.refresh()

    def add_polygon(self) -> None:
        self.add_polygon_from_text(self.polygon_input.text())

    def add_polygon_from_text(self, text: str) -> None:
        tag = self.current_tag()
        if tag is None:
            return
        points: list[tuple[int, int]] = []
        for point_text in text.split(";"):
            x_text, y_text = point_text.split(",")
            points.append((int(x_text.strip()), int(y_text.strip())))
        self.model.add_polygon(tag, points)
        self.refresh()

    def export_yolo_detect(self):
        return self.model.export_yolo_detect()

    def export_yolo_segment(self):
        return self.model.export_yolo_segment()
