from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import qtawesome as qta
from PyQt5.QtCore import QPoint, QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QWheelEvent,
)
from PyQt5.QtWidgets import (
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)


class EditableRectItem(QGraphicsRectItem):
    HANDLE_SIZE = 8.0

    def __init__(self, rectangle: QRectF, pen: QPen) -> None:
        super().__init__(rectangle)
        self.setPen(pen)
        self._resize_corner: str | None = None

    def _handles(self) -> dict[str, QRectF]:
        half = self.HANDLE_SIZE / 2
        rectangle = self.rect()
        return {
            "top_left": QRectF(rectangle.topLeft().x() - half, rectangle.topLeft().y() - half, self.HANDLE_SIZE, self.HANDLE_SIZE),
            "top_right": QRectF(rectangle.topRight().x() - half, rectangle.topRight().y() - half, self.HANDLE_SIZE, self.HANDLE_SIZE),
            "bottom_left": QRectF(rectangle.bottomLeft().x() - half, rectangle.bottomLeft().y() - half, self.HANDLE_SIZE, self.HANDLE_SIZE),
            "bottom_right": QRectF(rectangle.bottomRight().x() - half, rectangle.bottomRight().y() - half, self.HANDLE_SIZE, self.HANDLE_SIZE),
        }

    def mousePressEvent(self, event) -> None:
        if self.isSelected():
            self._resize_corner = next(
                (name for name, handle in self._handles().items() if handle.contains(event.pos())),
                None,
            )
            if self._resize_corner is not None:
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._resize_corner is None:
            super().mouseMoveEvent(event)
            return
        rectangle = QRectF(self.rect())
        point = event.pos()
        if self._resize_corner == "top_left":
            rectangle.setTopLeft(point)
        elif self._resize_corner == "top_right":
            rectangle.setTopRight(point)
        elif self._resize_corner == "bottom_left":
            rectangle.setBottomLeft(point)
        else:
            rectangle.setBottomRight(point)
        rectangle = rectangle.normalized()
        if rectangle.width() >= 2 and rectangle.height() >= 2:
            self.setRect(rectangle)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._resize_corner = None
        super().mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        super().paint(painter, option, widget)
        if not self.isSelected():
            return
        painter.setPen(QPen(QColor("#FFFFFF"), 1))
        painter.setBrush(QBrush(QColor("#6C5CE7")))
        for handle in self._handles().values():
            painter.drawRect(handle)


class EditablePolygonItem(QGraphicsPolygonItem):
    HANDLE_SIZE = 8.0

    def __init__(self, polygon: QPolygonF, pen: QPen, brush: QBrush) -> None:
        super().__init__(polygon)
        self.setPen(pen)
        self.setBrush(brush)
        self._vertex_index: int | None = None

    def mousePressEvent(self, event) -> None:
        if self.isSelected():
            point = event.pos()
            half = self.HANDLE_SIZE / 2
            for index, vertex in enumerate(self.polygon()):
                if QRectF(vertex.x() - half, vertex.y() - half, self.HANDLE_SIZE, self.HANDLE_SIZE).contains(point):
                    self._vertex_index = index
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._vertex_index is None:
            super().mouseMoveEvent(event)
            return
        polygon = QPolygonF(self.polygon())
        polygon.replace(self._vertex_index, event.pos())
        self.setPolygon(polygon)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._vertex_index = None
        super().mouseReleaseEvent(event)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        super().paint(painter, option, widget)
        if not self.isSelected():
            return
        half = self.HANDLE_SIZE / 2
        painter.setPen(QPen(QColor("#FFFFFF"), 1))
        painter.setBrush(QBrush(QColor("#6C5CE7")))
        for vertex in self.polygon():
            painter.drawEllipse(vertex, half, half)


class ImageCanvas(QGraphicsView):
    imageInfoChanged = pyqtSignal(str)
    bboxCreated = pyqtSignal(object)
    polygonCreated = pyqtSignal(object)
    annotationDeleteRequested = pyqtSignal(str)
    annotationGeometryChanged = pyqtSignal(str, object)
    annotationPartsChanged = pyqtSignal(str, object)
    roiChanged = pyqtSignal(object)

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
        self._overlay_label_items: list[QGraphicsSimpleTextItem] = []
        self._zoom_factor = 1.0
        self._drawing_mode = "pan"
        self._draw_start: QPointF | None = None
        self._preview_item = None
        self._polygon_vertex_items: list[object] = []
        self._tool_cursor_item = None
        self._tool_cursor_label_background = None
        self._tool_cursor_label_item: QGraphicsSimpleTextItem | None = None
        self._tool_cursor_shape: str | None = None
        self._last_pointer_scene_pos: QPointF | None = None
        self._pen_cursor: QCursor | None = None
        self._polygon_points: list[QPointF] = []
        self._stroke_points: list[QPointF] = []
        self._brush_size = 24
        self._eraser_shape = "circle"
        self._eraser_preview_items: list[object] = []
        self._eraser_source_items: list[tuple[object, QPainterPath]] = []
        self._fixed_bbox_size = (100, 100)
        self._coordinate_offset = (0, 0)
        self._roi_item: EditableRectItem | None = None
        self._roi_visible = False

    def set_drawing_mode(self, mode: str) -> None:
        if mode not in {
            "pan",
            "select",
            "bbox",
            "fixed_bbox",
            "circle",
            "polygon",
            "brush",
            "line_brush",
            "eraser",
            "roi",
        }:
            raise ValueError(f"Unsupported drawing mode: {mode}")
        self.cancel_drawing()
        self._remove_tool_cursor()
        self._drawing_mode = mode
        self.setDragMode(QGraphicsView.ScrollHandDrag if mode == "pan" else QGraphicsView.NoDrag)
        self._apply_viewport_cursor()
        self._update_overlay_interaction()

    def drawing_mode(self) -> str:
        return self._drawing_mode

    def set_brush_size(self, size: int) -> None:
        self._brush_size = max(1, min(int(size), 200))
        if self._last_pointer_scene_pos is not None:
            self._update_tool_cursor(self._last_pointer_scene_pos)
        if self._stroke_points:
            if self._drawing_mode == "eraser":
                self._update_eraser_live_preview(
                    self._eraser_fill_path(self._stroke_points)
                )
            elif self._drawing_mode in {"brush", "line_brush"}:
                self._update_stroke_preview(
                    self._stroke_points,
                    color="#33FFC9",
                )

    def brush_size(self) -> int:
        return self._brush_size

    def set_eraser_shape(self, shape: str) -> None:
        normalized = str(shape).strip().lower()
        if normalized not in {"circle", "rectangle"}:
            raise ValueError(f"Unsupported eraser shape: {shape}")
        if self._eraser_shape == normalized:
            return
        pointer = (
            QPointF(self._last_pointer_scene_pos)
            if self._last_pointer_scene_pos is not None
            else None
        )
        self.cancel_drawing()
        self._eraser_shape = normalized
        self._remove_tool_cursor()
        if pointer is not None:
            self._update_tool_cursor(pointer)

    def eraser_shape(self) -> str:
        return self._eraser_shape

    def set_fixed_bbox_size(self, width: int, height: int) -> None:
        self._fixed_bbox_size = (max(1, int(width)), max(1, int(height)))

    def fixed_bbox_size(self) -> tuple[int, int]:
        return self._fixed_bbox_size

    def fit_image(self) -> None:
        if self._pixmap_item is None:
            return
        self._zoom_factor = 1.0
        self.resetTransform()
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def set_coordinate_offset(self, x: int, y: int) -> None:
        self._coordinate_offset = (int(x), int(y))

    def load_image(self, image_path: Path) -> None:
        image_path = Path(image_path)
        self.viewport().setUpdatesEnabled(False)
        try:
            # Large industrial images can occupy hundreds of MB once decoded. Release
            # the previous scene before allocating the next pixmap to limit peak use.
            self._reset_scene_content()
            pixmap = QPixmap(str(image_path))
            if pixmap.isNull():
                raise ValueError(f"Cannot load image: {image_path}")

            self._pixmap_item = self.scene().addPixmap(pixmap)
            self.scene().setSceneRect(self._pixmap_item.boundingRect())
            self.current_image_path = image_path
            self.image_size = (pixmap.width(), pixmap.height())
            self._zoom_factor = 1.0
            self.resetTransform()
            self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)
            self._apply_viewport_cursor()
        finally:
            self.viewport().setUpdatesEnabled(True)
            self.viewport().update()
        self.imageInfoChanged.emit(f"{image_path.name}  {pixmap.width()}x{pixmap.height()}")

    def clear_image(self) -> None:
        self.viewport().setUpdatesEnabled(False)
        try:
            self._reset_scene_content()
        finally:
            self.viewport().setUpdatesEnabled(True)
            self.viewport().update()

    def _reset_scene_content(self) -> None:
        self.cancel_drawing()
        self._remove_tool_cursor()
        self._overlay_items = []
        self._overlay_label_items = []
        self._roi_item = None
        self._pixmap_item = None
        self.scene().clear()
        self.scene().setSceneRect(0, 0, 1, 1)
        self.current_image_path = None
        self.image_size = None
        self._zoom_factor = 1.0
        self.resetTransform()
        self._apply_viewport_cursor()

    def set_roi(self, roi: tuple[int, int, int, int] | None, *, visible: bool = True) -> None:
        self._roi_visible = visible
        if self._roi_item is not None and self._roi_item.scene() is not None:
            self.scene().removeItem(self._roi_item)
        self._roi_item = None
        if roi is None or self.image_size is None:
            return
        x, y, width, height = self._clamp_roi_rect(roi)
        pen = QPen(QColor("#F2B84B"), 2)
        brush = QBrush(QColor(242, 184, 75, 28))
        item = EditableRectItem(QRectF(x, y, width, height), pen)
        item.setBrush(brush)
        item.setData(1, "roi")
        item.setZValue(50)
        self.scene().addItem(item)
        self._roi_item = item
        self._update_overlay_interaction()
        item.setVisible(visible)

    def set_roi_visible(self, visible: bool) -> None:
        self._roi_visible = visible
        if self._roi_item is not None:
            self._roi_item.setVisible(visible)

    def current_roi(self) -> tuple[int, int, int, int] | None:
        if self._roi_item is None or self._roi_item.scene() is None:
            return None
        rectangle = self._roi_item.mapRectToScene(self._roi_item.rect()).normalized()
        return self._clamp_roi_rect(
            (
                int(round(rectangle.x())),
                int(round(rectangle.y())),
                int(round(rectangle.width())),
                int(round(rectangle.height())),
            )
        )

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self._pixmap_item is None:
            super().wheelEvent(event)
            return

        anchor_before = self.mapToScene(event.pos())
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self._zoom_factor *= factor
        self.scale(factor, factor)
        scaled_anchor = self.transform().map(anchor_before)
        self.horizontalScrollBar().setValue(
            round(scaled_anchor.x() - event.pos().x())
        )
        self.verticalScrollBar().setValue(
            round(scaled_anchor.y() - event.pos().y())
        )
        event.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._pixmap_item is not None and abs(self._zoom_factor - 1.0) < 0.001:
            self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def mouseMoveEvent(self, event) -> None:
        hover_point = self._scene_point_inside_image(event.pos())
        self._update_tool_cursor(hover_point)
        if self._pixmap_item is not None and self.current_image_path is not None:
            point = self.mapToScene(event.pos())
            x = int(point.x())
            y = int(point.y())
            width, height = self.image_size or (0, 0)
            if 0 <= x < width and 0 <= y < height:
                self.imageInfoChanged.emit(self.describe_point(x, y))
        if self._drawing_mode in {"bbox", "circle", "roi"} and self._draw_start is not None:
            current = self._bounded_scene_point(event.pos())
            if current is not None:
                if self._drawing_mode == "circle":
                    self._update_circle_preview(self._draw_start, current)
                else:
                    self._update_bbox_preview(
                        self._draw_start,
                        current,
                        color="#F2B84B" if self._drawing_mode == "roi" else "#FF5C7A",
                    )
        elif self._drawing_mode == "polygon" and self._polygon_points:
            current = self._bounded_scene_point(event.pos())
            if current is not None:
                self._update_polygon_preview(self._polygon_points + [current])
        elif self._drawing_mode in {"brush", "eraser"} and self._stroke_points:
            current = self._bounded_scene_point(event.pos())
            if current is not None and self._should_sample_stroke_point(current):
                self._stroke_points.append(current)
                if self._drawing_mode == "eraser":
                    self._update_eraser_live_preview(
                        self._eraser_fill_path(self._stroke_points)
                    )
                else:
                    self._update_stroke_preview(
                        self._stroke_points,
                        color="#33FFC9",
                    )
        elif self._drawing_mode == "line_brush" and self._stroke_points:
            current = self._bounded_scene_point(event.pos())
            if current is not None:
                self._stroke_points = [self._stroke_points[0], current]
                self._update_stroke_preview(self._stroke_points, color="#33FFC9")
        elif self._drawing_mode == "fixed_bbox":
            current = self._bounded_scene_point(event.pos())
            if current is not None:
                rectangle = self._fixed_bbox_rect(current)
                self._update_bbox_preview(
                    rectangle.topLeft(),
                    rectangle.bottomRight(),
                )
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._update_tool_cursor(None)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        point = self._bounded_scene_point(event.pos())
        self._update_tool_cursor(self._scene_point_inside_image(event.pos()))
        if self._drawing_mode == "roi" and self._roi_item is not None:
            clicked_item = self.itemAt(event.pos())
            if clicked_item is self._roi_item:
                super().mousePressEvent(event)
                return
        if point is not None and self._drawing_mode == "roi" and event.button() == Qt.LeftButton:
            self._draw_start = point
            self._update_bbox_preview(point, point, color="#F2B84B")
            event.accept()
            return
        if point is not None and self._drawing_mode == "bbox" and event.button() == Qt.LeftButton:
            self._draw_start = point
            self._update_bbox_preview(point, point)
            event.accept()
            return
        if (
            point is not None
            and self._drawing_mode == "fixed_bbox"
            and event.button() == Qt.LeftButton
        ):
            rectangle = self._fixed_bbox_rect(point)
            self.cancel_drawing()
            offset_x, offset_y = self._coordinate_offset
            self.bboxCreated.emit(
                [
                    int(round(rectangle.left())) + offset_x,
                    int(round(rectangle.top())) + offset_y,
                    int(round(rectangle.right())) + offset_x,
                    int(round(rectangle.bottom())) + offset_y,
                ]
            )
            event.accept()
            return
        if point is not None and self._drawing_mode == "circle" and event.button() == Qt.LeftButton:
            self._draw_start = point
            self._update_circle_preview(point, point)
            event.accept()
            return
        if point is not None and self._drawing_mode == "polygon":
            if event.button() == Qt.LeftButton:
                self._polygon_points.append(point)
                self._update_polygon_preview(self._polygon_points)
                event.accept()
                return
            if event.button() == Qt.RightButton:
                self.finish_polygon()
                event.accept()
                return
        if (
            point is not None
            and self._drawing_mode in {"brush", "line_brush", "eraser"}
            and event.button() == Qt.LeftButton
        ):
            self._stroke_points = [point]
            if self._drawing_mode == "eraser":
                self._begin_eraser_live_preview()
                self._update_eraser_live_preview(
                    self._eraser_fill_path(self._stroke_points)
                )
            else:
                self._update_stroke_preview(self._stroke_points, color="#33FFC9")
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._drawing_mode == "roi" and self._draw_start is not None and event.button() == Qt.LeftButton:
            end = self._bounded_scene_point(event.pos())
            start = self._draw_start
            self.cancel_drawing()
            if end is not None:
                roi = self._clamp_roi_rect(
                    (
                        int(round(min(start.x(), end.x()))),
                        int(round(min(start.y(), end.y()))),
                        int(round(abs(end.x() - start.x()))),
                        int(round(abs(end.y() - start.y()))),
                    )
                )
                if roi[2] >= 2 and roi[3] >= 2:
                    self.set_roi(roi, visible=True)
                    self.roiChanged.emit(roi)
            event.accept()
            return
        if self._drawing_mode == "bbox" and self._draw_start is not None and event.button() == Qt.LeftButton:
            end = self._bounded_scene_point(event.pos())
            start = self._draw_start
            self.cancel_drawing()
            if end is not None:
                x1 = int(round(min(start.x(), end.x())))
                y1 = int(round(min(start.y(), end.y())))
                x2 = int(round(max(start.x(), end.x())))
                y2 = int(round(max(start.y(), end.y())))
                if x2 > x1 and y2 > y1:
                    offset_x, offset_y = self._coordinate_offset
                    self.bboxCreated.emit([x1 + offset_x, y1 + offset_y, x2 + offset_x, y2 + offset_y])
            event.accept()
            return
        if self._drawing_mode == "circle" and self._draw_start is not None and event.button() == Qt.LeftButton:
            end = self._bounded_scene_point(event.pos())
            start = self._draw_start
            self.cancel_drawing()
            if end is not None:
                rectangle = QRectF(start, end).normalized()
                if rectangle.width() >= 2 and rectangle.height() >= 2:
                    self.polygonCreated.emit(self._ellipse_polygon(rectangle))
            event.accept()
            return
        if (
            self._drawing_mode in {"brush", "line_brush", "eraser"}
            and self._stroke_points
            and event.button() == Qt.LeftButton
        ):
            end = self._bounded_scene_point(event.pos())
            points = list(self._stroke_points)
            if end is not None and (
                not points or self._point_distance_squared(points[-1], end) > 0.01
            ):
                points.append(end)
            mode = self._drawing_mode
            points = self._simplify_stroke_points(points)
            stroke_path = (
                self._eraser_fill_path(points, merge=True)
                if mode == "eraser"
                else self._stroke_fill_path(points, merge=True)
            )
            self.cancel_drawing()
            if mode in {"brush", "line_brush"}:
                polygons = self._path_polygons(stroke_path)
                if polygons:
                    self.polygonCreated.emit(max(polygons, key=self._polygon_area))
            else:
                self._erase_polygons(stroke_path)
            event.accept()
            return
        super().mouseReleaseEvent(event)
        if self._drawing_mode == "select":
            self._emit_selected_geometry_changes()
        elif self._drawing_mode == "roi" and self._roi_item is not None:
            roi = self.current_roi()
            if roi is not None:
                self.set_roi(roi, visible=True)
                self.roiChanged.emit(roi)

    def mouseDoubleClickEvent(self, event) -> None:
        if self._drawing_mode == "polygon" and event.button() == Qt.LeftButton:
            self.finish_polygon()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.cancel_drawing()
            return
        if event.key() in {Qt.Key_Delete, Qt.Key_Backspace}:
            for item in self.scene().selectedItems():
                annotation_id = item.data(0)
                if annotation_id:
                    self.annotationDeleteRequested.emit(str(annotation_id))
            return
        if event.key() in {Qt.Key_Return, Qt.Key_Enter} and self._drawing_mode == "polygon":
            self.finish_polygon()
            return
        super().keyPressEvent(event)

    def viewport_center(self) -> QPoint:
        return self.viewport().rect().center()

    def describe_point(self, x: int, y: int) -> str:
        if self.current_image_path is None or self.image_size is None:
            return f"x={x}, y={y}"
        width, height = self.image_size
        return f"{self.current_image_path.name}  {width}x{height}  x={x}, y={y}"

    def clear_overlays(self) -> None:
        self._clear_eraser_live_preview()
        for item in [*self._overlay_items, *self._overlay_label_items]:
            try:
                if item.scene() is not None:
                    self.scene().removeItem(item)
            except RuntimeError:
                pass
        self._overlay_items = []
        self._overlay_label_items = []

    def add_bbox_overlay(
        self,
        bbox: list[int],
        color: str = "#FF5C7A",
        annotation_id: str = "",
        label: str = "",
    ) -> None:
        x1, y1, x2, y2 = bbox
        offset_x, offset_y = self._coordinate_offset
        pen = QPen(QColor(color))
        pen.setWidth(2)
        item = EditableRectItem(
            QRectF(x1 - offset_x, y1 - offset_y, x2 - x1, y2 - y1), pen
        )
        self.scene().addItem(item)
        item.setData(0, annotation_id)
        item.setData(1, "bbox")
        self._overlay_items.append(item)
        if label:
            self._add_overlay_label(label, x1 - offset_x, y1 - offset_y, color)
        self._update_overlay_interaction()

    def add_polygon_overlay(
        self,
        points: list[list[int]],
        color: str = "#33FFC9",
        annotation_id: str = "",
        label: str = "",
    ) -> None:
        if not points:
            return
        offset_x, offset_y = self._coordinate_offset
        polygon = QPolygonF([QPointF(x - offset_x, y - offset_y) for x, y in points])
        pen = QPen(QColor(color))
        pen.setWidth(2)
        fill_color = QColor(color)
        fill_color.setAlpha(42)
        brush = QBrush(fill_color)
        item = EditablePolygonItem(polygon, pen, brush)
        self.scene().addItem(item)
        item.setData(0, annotation_id)
        item.setData(1, "polygon")
        self._overlay_items.append(item)
        if label:
            self._add_overlay_label(
                label,
                min(point.x() for point in polygon),
                min(point.y() for point in polygon),
                color,
            )
        self._update_overlay_interaction()

    def _add_overlay_label(self, text: str, x: float, y: float, color: str) -> None:
        label_item = self.scene().addSimpleText(text)
        label_item.setBrush(QBrush(QColor(color)))
        label_item.setPos(max(0.0, x + 3), max(0.0, y - 20))
        label_item.setZValue(20)
        self._overlay_label_items.append(label_item)

    def overlay_count(self) -> int:
        return len(self._overlay_items)

    def finish_polygon(self) -> None:
        points = list(self._polygon_points)
        self.cancel_drawing()
        if len(points) < 3:
            return
        offset_x, offset_y = self._coordinate_offset
        self.polygonCreated.emit(
            [[int(round(point.x())) + offset_x, int(round(point.y())) + offset_y] for point in points]
        )

    def cancel_drawing(self) -> None:
        self._clear_eraser_live_preview()
        self._draw_start = None
        self._polygon_points = []
        self._stroke_points = []
        try:
            if self._preview_item is not None and self._preview_item.scene() is not None:
                self.scene().removeItem(self._preview_item)
        except RuntimeError:
            pass
        self._preview_item = None
        for item in self._polygon_vertex_items:
            try:
                if item.scene() is not None:
                    self.scene().removeItem(item)
            except RuntimeError:
                pass
        self._polygon_vertex_items = []

    def _scene_point_inside_image(self, viewport_point: QPoint) -> QPointF | None:
        if self._pixmap_item is None or self.image_size is None:
            return None
        point = self.mapToScene(viewport_point)
        width, height = self.image_size
        if 0.0 <= point.x() <= float(width) and 0.0 <= point.y() <= float(height):
            return point
        return None

    def _bounded_scene_point(self, viewport_point: QPoint) -> QPointF | None:
        if self._pixmap_item is None or self.image_size is None:
            return None
        point = self.mapToScene(viewport_point)
        width, height = self.image_size
        return QPointF(
            max(0.0, min(point.x(), float(width))),
            max(0.0, min(point.y(), float(height))),
        )

    def _update_bbox_preview(self, start: QPointF, end: QPointF, color: str = "#FF5C7A") -> None:
        rectangle = QRectF(start, end).normalized()
        pen = QPen(QColor(color), 2, Qt.DashLine)
        if self._preview_item is None:
            self._preview_item = self.scene().addRect(rectangle, pen)
        else:
            self._preview_item.setRect(rectangle)

    def _fixed_bbox_rect(self, center: QPointF) -> QRectF:
        image_width, image_height = self.image_size or self._fixed_bbox_size
        width = min(self._fixed_bbox_size[0], image_width)
        height = min(self._fixed_bbox_size[1], image_height)
        left = max(0.0, min(center.x() - width / 2.0, image_width - width))
        top = max(0.0, min(center.y() - height / 2.0, image_height - height))
        return QRectF(left, top, width, height)

    def _update_polygon_preview(self, points: list[QPointF]) -> None:
        pen = QPen(QColor("#33FFC9"), 2, Qt.SolidLine)
        pen.setCosmetic(True)
        fill = QColor("#33FFC9")
        fill.setAlpha(72 if len(points) >= 3 else 0)
        polygon = QPolygonF(points)
        if self._preview_item is None:
            self._preview_item = self.scene().addPolygon(polygon, pen, QBrush(fill))
            self._preview_item.setZValue(200)
            self._preview_item.setAcceptedMouseButtons(Qt.NoButton)
        else:
            self._preview_item.setPolygon(polygon)
            self._preview_item.setPen(pen)
            self._preview_item.setBrush(QBrush(fill))
        self._sync_polygon_vertex_preview()

    def _update_circle_preview(self, start: QPointF, end: QPointF) -> None:
        rectangle = QRectF(start, end).normalized()
        pen = QPen(QColor("#33FFC9"), 2, Qt.DashLine)
        if self._preview_item is None:
            self._preview_item = self.scene().addEllipse(rectangle, pen)
        else:
            self._preview_item.setRect(rectangle)

    def _update_stroke_preview(self, points: list[QPointF], color: str) -> None:
        path = self._stroke_fill_path(points)
        pen = QPen(Qt.NoPen)
        fill = QColor(color)
        fill.setAlpha(84)
        if self._preview_item is None:
            self._preview_item = self.scene().addPath(path, pen, QBrush(fill))
            self._preview_item.setZValue(200)
            self._preview_item.setAcceptedMouseButtons(Qt.NoButton)
        else:
            self._preview_item.setPath(path)
            self._preview_item.setPen(pen)
            self._preview_item.setBrush(QBrush(fill))

    def _sync_polygon_vertex_preview(self) -> None:
        while len(self._polygon_vertex_items) < len(self._polygon_points):
            marker = self.scene().addEllipse(
                QRectF(-4, -4, 8, 8),
                QPen(QColor("#FFFFFF"), 1),
                QBrush(QColor("#16C79A")),
            )
            marker.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            marker.setAcceptedMouseButtons(Qt.NoButton)
            marker.setZValue(220)
            self._polygon_vertex_items.append(marker)
        for marker, point in zip(self._polygon_vertex_items, self._polygon_points):
            marker.setPos(point)

    def _apply_viewport_cursor(self) -> None:
        if self._pixmap_item is None:
            self.setCursor(Qt.ArrowCursor)
            return
        if self._drawing_mode in {"brush", "line_brush", "eraser"}:
            self.setCursor(Qt.BlankCursor)
            return
        if self._drawing_mode == "polygon":
            if self._pen_cursor is None:
                try:
                    pixmap = qta.icon("fa5s.pen-nib", color="#16C79A").pixmap(30, 30)
                    self._pen_cursor = QCursor(pixmap, 4, 25)
                except (KeyError, RuntimeError):
                    self._pen_cursor = QCursor(Qt.PointingHandCursor)
            self.setCursor(self._pen_cursor)
            return
        if self._drawing_mode in {"bbox", "fixed_bbox", "circle", "roi"}:
            self.setCursor(Qt.CrossCursor)
            return
        self.setCursor(Qt.ArrowCursor)

    def _update_tool_cursor(self, point: QPointF | None) -> None:
        segmentation_modes = {"brush", "line_brush", "polygon", "eraser"}
        if point is None or self._drawing_mode not in segmentation_modes:
            self._last_pointer_scene_pos = None
            if self._tool_cursor_item is not None:
                self._tool_cursor_item.hide()
            if self._tool_cursor_label_background is not None:
                self._tool_cursor_label_background.hide()
            return

        self._last_pointer_scene_pos = QPointF(point)
        outline = "#FF7868" if self._drawing_mode == "eraser" else "#20E3A2"
        if self._drawing_mode in {"brush", "line_brush", "eraser"}:
            radius = self._brush_size / 2.0
            cursor_shape = (
                "rectangle"
                if self._drawing_mode == "eraser"
                and self._eraser_shape == "rectangle"
                else "circle"
            )
            if (
                self._tool_cursor_item is not None
                and self._tool_cursor_shape != cursor_shape
            ):
                try:
                    if self._tool_cursor_item.scene() is not None:
                        self.scene().removeItem(self._tool_cursor_item)
                except RuntimeError:
                    pass
                self._tool_cursor_item = None
            if self._tool_cursor_item is None:
                self._tool_cursor_item = (
                    self.scene().addRect(QRectF())
                    if cursor_shape == "rectangle"
                    else self.scene().addEllipse(QRectF())
                )
                self._tool_cursor_item.setAcceptedMouseButtons(Qt.NoButton)
                self._tool_cursor_item.setZValue(300)
                self._tool_cursor_shape = cursor_shape
            pen = QPen(QColor(outline), 2)
            pen.setCosmetic(True)
            self._tool_cursor_item.setPen(pen)
            if self._drawing_mode == "eraser":
                self._tool_cursor_item.setBrush(QBrush(Qt.NoBrush))
            else:
                fill = QColor("#F4F7FA")
                fill.setAlpha(105)
                self._tool_cursor_item.setBrush(QBrush(fill))
            self._tool_cursor_item.setRect(
                point.x() - radius,
                point.y() - radius,
                float(self._brush_size),
                float(self._brush_size),
            )
            self._tool_cursor_item.show()
        elif self._tool_cursor_item is not None:
            self._tool_cursor_item.hide()

        self._update_tool_cursor_label(point)

    def _update_tool_cursor_label(self, point: QPointF) -> None:
        if self._tool_cursor_label_background is None:
            background = self.scene().addRect(QRectF())
            background.setPen(QPen(Qt.NoPen))
            background.setBrush(QBrush(QColor(38, 43, 52, 218)))
            background.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            background.setAcceptedMouseButtons(Qt.NoButton)
            background.setZValue(310)
            label = QGraphicsSimpleTextItem("", background)
            label.setBrush(QBrush(QColor("#F7FAFC")))
            label.setPos(6, 3)
            label.setAcceptedMouseButtons(Qt.NoButton)
            self._tool_cursor_label_background = background
            self._tool_cursor_label_item = label

        offset_x, offset_y = self._coordinate_offset
        text = f"x:{int(round(point.x())) + offset_x}  y:{int(round(point.y())) + offset_y}"
        if self._drawing_mode in {"brush", "line_brush", "eraser"}:
            size_prefix = (
                "s"
                if self._drawing_mode == "eraser"
                and self._eraser_shape == "rectangle"
                else "d"
            )
            text += f"  {size_prefix}:{self._brush_size}"
        self._tool_cursor_label_item.setText(text)
        text_rect = self._tool_cursor_label_item.boundingRect()
        self._tool_cursor_label_background.setRect(
            0,
            0,
            text_rect.width() + 12,
            text_rect.height() + 6,
        )
        radius = self._brush_size / 2.0 if self._drawing_mode != "polygon" else 8.0
        self._tool_cursor_label_background.setPos(point.x() + radius + 8, point.y() + 5)
        self._tool_cursor_label_background.show()

    def _remove_tool_cursor(self) -> None:
        cursor_item = self._tool_cursor_item
        label_background = self._tool_cursor_label_background
        self._tool_cursor_item = None
        self._tool_cursor_label_item = None
        self._tool_cursor_label_background = None
        self._tool_cursor_shape = None
        self._last_pointer_scene_pos = None
        for item in (cursor_item, label_background):
            if item is None:
                continue
            try:
                if item.scene() is not None:
                    self.scene().removeItem(item)
            except RuntimeError:
                pass

    def _stroke_fill_path(
        self,
        points: list[QPointF],
        *,
        merge: bool = False,
        cap_style=Qt.RoundCap,
        join_style=Qt.RoundJoin,
    ) -> QPainterPath:
        if not points:
            return QPainterPath()
        radius = self._brush_size / 2.0
        if len(points) == 1 or all(point == points[0] for point in points[1:]):
            path = QPainterPath()
            if cap_style == Qt.SquareCap:
                path.addRect(
                    QRectF(
                        points[0].x() - radius,
                        points[0].y() - radius,
                        float(self._brush_size),
                        float(self._brush_size),
                    )
                )
            else:
                path.addEllipse(points[0], radius, radius)
            return path
        centerline = QPainterPath(points[0])
        for point in points[1:]:
            centerline.lineTo(point)
        stroker = QPainterPathStroker()
        stroker.setWidth(float(self._brush_size))
        stroker.setCapStyle(cap_style)
        stroker.setJoinStyle(join_style)
        outline = stroker.createStroke(centerline)
        outline.setFillRule(Qt.WindingFill)
        # Merging on every mouse move is expensive. Input points are simplified
        # first, so one final merge is fast and removes the stroker's inner loops.
        return outline.simplified() if merge else outline

    def _eraser_fill_path(
        self,
        points: list[QPointF],
        *,
        merge: bool = False,
    ) -> QPainterPath:
        if self._eraser_shape == "rectangle":
            return self._stroke_fill_path(
                points,
                merge=merge,
                cap_style=Qt.SquareCap,
                join_style=Qt.MiterJoin,
            )
        return self._stroke_fill_path(points, merge=merge)

    def _should_sample_stroke_point(self, point: QPointF) -> bool:
        if not self._stroke_points:
            return True
        spacing = self._stroke_sample_spacing()
        return self._point_distance_squared(self._stroke_points[-1], point) >= spacing**2

    def _stroke_sample_spacing(self) -> float:
        transform = self.transform()
        viewport_scale = max(abs(transform.m11()), abs(transform.m22()), 0.001)
        scene_pixels_per_viewport_pixel = 1.0 / viewport_scale
        return max(
            1.0,
            2.5 * scene_pixels_per_viewport_pixel,
            self._brush_size * 0.08,
        )

    def _simplify_stroke_points(self, points: list[QPointF]) -> list[QPointF]:
        if len(points) <= 2:
            return list(points)
        epsilon = max(0.75, min(3.0, self._brush_size * 0.05))
        coordinates = np.asarray(
            [(point.x(), point.y()) for point in points],
            dtype=np.float32,
        ).reshape((-1, 1, 2))
        simplified = cv2.approxPolyDP(coordinates, epsilon, False)
        if len(simplified) < 2:
            return [points[0], points[-1]]
        return [
            QPointF(float(coordinate[0]), float(coordinate[1]))
            for coordinate in simplified[:, 0]
        ]

    @staticmethod
    def _point_distance_squared(first: QPointF, second: QPointF) -> float:
        delta_x = second.x() - first.x()
        delta_y = second.y() - first.y()
        return delta_x * delta_x + delta_y * delta_y

    def _ellipse_polygon(self, rectangle: QRectF) -> list[list[int]]:
        from math import cos, pi, sin

        offset_x, offset_y = self._coordinate_offset
        center = rectangle.center()
        radius_x = rectangle.width() / 2.0
        radius_y = rectangle.height() / 2.0
        return [
            [
                int(round(center.x() + radius_x * cos(2 * pi * index / 48))) + offset_x,
                int(round(center.y() + radius_y * sin(2 * pi * index / 48))) + offset_y,
            ]
            for index in range(48)
        ]

    def _path_polygons(self, path: QPainterPath) -> list[list[list[int]]]:
        offset_x, offset_y = self._coordinate_offset
        polygons: list[list[list[int]]] = []
        for polygon in path.toFillPolygons():
            coordinates = np.asarray(
                [(point.x(), point.y()) for point in polygon],
                dtype=np.float32,
            ).reshape((-1, 1, 2))
            if len(coordinates) >= 4:
                epsilon = max(0.75, min(2.0, self._brush_size * 0.025))
                coordinates = cv2.approxPolyDP(coordinates, epsilon, True)
            points = [
                [int(round(float(point[0]))) + offset_x, int(round(float(point[1]))) + offset_y]
                for point in coordinates[:, 0]
            ]
            if len(points) > 1 and points[0] == points[-1]:
                points.pop()
            if len(points) >= 3 and self._polygon_area(points) >= 2:
                polygons.append(points)
        return polygons

    @staticmethod
    def _polygon_area(points: list[list[int]]) -> float:
        return abs(
            sum(
                points[index][0] * points[(index + 1) % len(points)][1]
                - points[(index + 1) % len(points)][0] * points[index][1]
                for index in range(len(points))
            )
        ) / 2.0

    def _begin_eraser_live_preview(self) -> None:
        self._clear_eraser_live_preview()
        self._eraser_source_items = [
            (item, self._polygon_item_path(item))
            for item in self._overlay_items
            if item.data(0) and item.data(1) == "polygon"
        ]

    def _update_eraser_live_preview(self, eraser_path: QPainterPath) -> None:
        if not self._eraser_source_items:
            self._begin_eraser_live_preview()
        self._clear_eraser_live_preview(reset_sources=False)
        eraser_bounds = eraser_path.boundingRect()
        for item, source_path in self._eraser_source_items:
            if not source_path.boundingRect().intersects(eraser_bounds):
                continue
            if not source_path.intersects(eraser_path):
                continue
            remaining = source_path.subtracted(eraser_path)
            try:
                item.hide()
                if remaining.isEmpty():
                    continue
                preview = self.scene().addPath(
                    remaining,
                    QPen(item.pen()),
                    QBrush(item.brush()),
                )
                preview.setAcceptedMouseButtons(Qt.NoButton)
                preview.setZValue(item.zValue())
                self._eraser_preview_items.append(preview)
            except RuntimeError:
                continue

    def _clear_eraser_live_preview(self, *, reset_sources: bool = True) -> None:
        for preview in self._eraser_preview_items:
            try:
                if preview.scene() is not None:
                    self.scene().removeItem(preview)
            except RuntimeError:
                pass
        self._eraser_preview_items = []
        for item, _source_path in self._eraser_source_items:
            try:
                if item.scene() is not None:
                    item.show()
            except RuntimeError:
                pass
        if reset_sources:
            self._eraser_source_items = []

    @staticmethod
    def _polygon_item_path(item) -> QPainterPath:
        polygon = item.mapToScene(item.polygon())
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        path.addPolygon(polygon)
        path.closeSubpath()
        return path

    def _erase_polygons(self, eraser_path: QPainterPath) -> None:
        changes: list[tuple[str, list[list[list[int]]]]] = []
        for item in list(self._overlay_items):
            annotation_id = item.data(0)
            if not annotation_id or item.data(1) != "polygon":
                continue
            source_path = self._polygon_item_path(item)
            if not source_path.intersects(eraser_path):
                continue
            changes.append(
                (str(annotation_id), self._path_polygons(source_path.subtracted(eraser_path)))
            )
        for annotation_id, polygons in changes:
            self.annotationPartsChanged.emit(annotation_id, polygons)

    def _emit_selected_geometry_changes(self) -> None:
        offset_x, offset_y = self._coordinate_offset
        for item in self.scene().selectedItems():
            annotation_id = item.data(0)
            annotation_type = item.data(1)
            if not annotation_id:
                continue
            if annotation_type == "bbox":
                rectangle = item.mapRectToScene(item.rect())
                geometry = [
                    int(round(rectangle.left())) + offset_x,
                    int(round(rectangle.top())) + offset_y,
                    int(round(rectangle.right())) + offset_x,
                    int(round(rectangle.bottom())) + offset_y,
                ]
            else:
                geometry = [
                    [int(round(point.x())) + offset_x, int(round(point.y())) + offset_y]
                    for point in item.mapToScene(item.polygon())
                ]
            self.annotationGeometryChanged.emit(str(annotation_id), geometry)

    def _update_overlay_interaction(self) -> None:
        for item in self._overlay_items:
            editable = self._drawing_mode == "select" and bool(item.data(0))
            flags = (
                QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemIsMovable
                if editable
                else QGraphicsItem.GraphicsItemFlags()
            )
            item.setFlags(flags)
        if self._roi_item is not None:
            roi_flags = (
                QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemIsMovable
                if self._drawing_mode == "roi" and self._roi_visible
                else QGraphicsItem.GraphicsItemFlags()
            )
            self._roi_item.setFlags(roi_flags)
            self._roi_item.setVisible(self._roi_visible)

    def _clamp_roi_rect(self, roi: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        x, y, width, height = (int(value) for value in roi)
        image_width, image_height = self.image_size or (max(1, width), max(1, height))
        width = max(1, min(width, image_width))
        height = max(1, min(height, image_height))
        x = max(0, min(x, image_width - width))
        y = max(0, min(y, image_height - height))
        return (x, y, width, height)
