from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QFileDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.image_item import ImageItem


class ImageListPanel(QWidget):
    imageSelected = pyqtSignal(object)
    imagesImported = pyqtSignal()

    def __init__(self, model: ImageBrowserModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ImageListPanel")
        self.model = model
        self.import_folder_button = QPushButton("导入文件夹")
        self.summary_label = QLabel("图片数: 0")
        self.list_widget = QListWidget()
        self.list_widget.setObjectName("ImageList")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(self.import_folder_button)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.list_widget, 1)

        self.import_folder_button.clicked.connect(self.choose_and_import_folder)
        self.list_widget.currentRowChanged.connect(self._select_row)

    def choose_and_import_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "导入图片文件夹")
        if not folder:
            return
        self.import_folder(Path(folder))

    def import_folder(self, folder: Path) -> list[ImageItem]:
        imported = self.model.import_folder(folder, recursive=True)
        self.refresh()
        self.imagesImported.emit()
        return imported

    def refresh(self) -> None:
        self.list_widget.clear()
        images = self.model.images()
        for image in images:
            item = QListWidgetItem(f"{image.file_name}  {image.width}x{image.height}")
            thumbnail_path = self.model.thumbnail_path(image)
            if thumbnail_path.is_file():
                item.setIcon(QIcon(str(thumbnail_path)))
            item.setToolTip(
                "\n".join(
                    [
                        f"文件: {image.file_name}",
                        f"尺寸: {image.width}x{image.height}",
                        f"来源: {image.source_path}",
                        f"划分: {image.dataset_split}",
                    ]
                )
            )
            item.setData(256, image.image_id)
            self.list_widget.addItem(item)
        self.summary_label.setText(f"图片数: {len(images)}")

    def _select_row(self, row: int) -> None:
        if row < 0:
            return
        item = self.list_widget.item(row)
        if item is None:
            return
        image = self.model.select_image(str(item.data(256)))
        if image is not None:
            self.imageSelected.emit(image)
