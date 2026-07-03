from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QPoint, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QPen, QPixmap, QWheelEvent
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
        self._overlay_items: list[object] = []
        self._zoom_factor = 1.0

    def load_image(self, image_path: Path) -> None:
        image_path = Path(image_path)
        pixmap = QPixmap(str(image_path))
        if pixmap.isNull():
            raise ValueError(f"Cannot load image: {image_path}")

        self.scene().clear()
        self._overlay_items = []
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

    def clear_overlays(self) -> None:
        for item in self._overlay_items:
            self.scene().removeItem(item)
        self._overlay_items = []

    def add_bbox_overlay(self, bbox: list[int], color: str = "#FF5C7A") -> None:
        x1, y1, x2, y2 = bbox
        pen = QPen(QColor(color))
        pen.setWidth(2)
        item = self.scene().addRect(x1, y1, x2 - x1, y2 - y1, pen)
        self._overlay_items.append(item)

    def add_polygon_overlay(self, points: list[list[int]], color: str = "#33FFC9") -> None:
        if not points:
            return
        from PyQt5.QtGui import QPolygonF
        from PyQt5.QtCore import QPointF

        polygon = QPolygonF([QPointF(x, y) for x, y in points])
        pen = QPen(QColor(color))
        pen.setWidth(2)
        brush = QBrush(QColor(51, 255, 201, 40))
        item = self.scene().addPolygon(polygon, pen, brush)
        self._overlay_items.append(item)

    def overlay_count(self) -> int:
        return len(self._overlay_items)
