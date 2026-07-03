from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QLabel, QVBoxLayout, QWidget

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel
from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.annotation import AnnotationType
from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.ui.widgets.image_canvas import ImageCanvas


class ProjectWorkspacePage(QWidget):
    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.project = project
        self.image_model = ImageBrowserModel(project)
        self.annotation_model = AnnotationManagerModel(project)
        self.setObjectName("ProjectWorkspacePage")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        header = QLabel(f"{project.name} / {project.task_type.value}")
        header.setObjectName("TitleLabel")

        self.image_info_label = QLabel("未选择图片")
        self.image_info_label.setAlignment(Qt.AlignLeft)
        self.image_canvas = ImageCanvas(self)

        self.image_canvas.imageInfoChanged.connect(self.image_info_label.setText)

        layout.addWidget(header)
        layout.addWidget(self.image_info_label)
        layout.addWidget(self.image_canvas, 1)

    def display_image(self, image: ImageItem) -> None:
        self.annotation_model.select_image(image)
        image_path = self.image_model.image_path(image)
        self.image_canvas.load_image(image_path)
        self.refresh_annotation_overlays()
        self.image_info_label.setText(
            f"{image.file_name}  {image.width}x{image.height}  {image.dataset_split}"
        )

    def refresh_annotation_overlays(self) -> None:
        self.image_canvas.clear_overlays()
        for annotation in self.annotation_model.annotations():
            if annotation.type == AnnotationType.BBOX and annotation.bbox is not None:
                self.image_canvas.add_bbox_overlay(annotation.bbox)
            if annotation.type == AnnotationType.POLYGON and annotation.points:
                self.image_canvas.add_polygon_overlay(annotation.points)
