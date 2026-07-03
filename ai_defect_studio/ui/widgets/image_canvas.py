from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QPoint, Qt, pyqtSignal
from PyQt5.QtGui import QPixmap, QWheelEvent
from PyQt5.QtWidgets import QGraphicsPixmapItem, QGraphicsScene, QGraphicsView


class ImageCanvas(QGraphicsView):
    imageInfoChanged = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("ImageCanvas")
        self.setScene(QGraphicsScene(self))
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setMouseTracking(True)
        self.current_image_path: Path | None = None
        self.image_size: tuple[int, int] | None = None
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._zoom_factor = 1.0

    def load_image(self, image_path: Path) -> None:
        image_path = Path(image_path)
        pixmap = QPixmap(str(image_path))
        if pixmap.isNull():
            raise ValueError(f"Cannot load image: {image_path}")

        self.scene().clear()
        self._pixmap_item = self.scene().addPixmap(pixmap)
        self.scene().setSceneRect(self._pixmap_item.boundingRect())
        self.current_image_path = image_path
        self.image_size = (pixmap.width(), pixmap.height())
        self._zoom_factor = 1.0
        self.resetTransform()
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)
        self.imageInfoChanged.emit(f"{image_path.name}  {pixmap.width()}x{pixmap.height()}")

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self._pixmap_item is None:
            super().wheelEvent(event)
            return

        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self._zoom_factor *= factor
        self.scale(factor, factor)

    def mouseMoveEvent(self, event) -> None:
        if self._pixmap_item is not None and self.current_image_path is not None:
            point = self.mapToScene(event.pos())
            x = int(point.x())
            y = int(point.y())
            width, height = self.image_size or (0, 0)
            if 0 <= x < width and 0 <= y < height:
                self.imageInfoChanged.emit(self.describe_point(x, y))
        super().mouseMoveEvent(event)

    def viewport_center(self) -> QPoint:
        return self.viewport().rect().center()

    def describe_point(self, x: int, y: int) -> str:
        if self.current_image_path is None or self.image_size is None:
            return f"x={x}, y={y}"
        width, height = self.image_size
        return f"{self.current_image_path.name}  {width}x{height}  x={x}, y={y}"
