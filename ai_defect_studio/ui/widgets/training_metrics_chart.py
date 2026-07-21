from __future__ import annotations

import csv
from pathlib import Path

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QWidget


class TrainingMetricsChart(QWidget):
    """Small dependency-free chart for Ultralytics epoch metrics."""

    METRIC_CANDIDATES = (
        ("mAP50", ("metrics/mAP50(B)", "metrics/mAP50(M)"), "#2DBE8C"),
        ("Top-1", ("metrics/accuracy_top1",), "#2F80ED"),
        ("Precision", ("metrics/precision(B)", "metrics/precision(M)"), "#F2C94C"),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TrainingMetricsChart")
        self.setMinimumHeight(150)
        self._series: list[tuple[str, list[float], QColor]] = []
        self._message = "完成一次训练后显示真实指标曲线"

    def load_results(self, path: Path | None) -> None:
        self._series = []
        if path is None or not path.is_file():
            self._message = "完成一次训练后显示真实指标曲线"
            self.update()
            return
        try:
            with path.open("r", encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))
        except (OSError, ValueError):
            self._message = "指标文件无法读取"
            self.update()
            return
        for label, keys, color in self.METRIC_CANDIDATES:
            values: list[float] = []
            for row in rows:
                raw = next((row.get(key) for key in keys if row.get(key) not in {None, ""}), None)
                if raw is None:
                    continue
                try:
                    values.append(float(raw))
                except ValueError:
                    continue
            if values:
                self._series.append((label, values, QColor(color)))
        self._message = "指标文件中暂无可显示数据" if not self._series else ""
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(12, 10, -12, -12)
        border = self.palette().color(self.foregroundRole())
        border.setAlpha(55)
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(bounds, 4, 4)
        if not self._series:
            muted = self.palette().color(self.foregroundRole())
            muted.setAlpha(145)
            painter.setPen(muted)
            painter.drawText(bounds, Qt.AlignCenter, self._message)
            return

        plot = bounds.adjusted(34, 24, -10, -20)
        grid = self.palette().color(self.foregroundRole())
        grid.setAlpha(35)
        painter.setPen(QPen(grid, 1, Qt.DashLine))
        for index in range(5):
            y = plot.top() + plot.height() * index / 4
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))

        legend_x = bounds.left() + 8
        for label, values, color in self._series:
            painter.setPen(QPen(color, 2))
            painter.drawLine(QPointF(legend_x, bounds.top() + 10), QPointF(legend_x + 14, bounds.top() + 10))
            painter.drawText(QPointF(legend_x + 18, bounds.top() + 14), label)
            legend_x += 82
            maximum_index = max(1, len(values) - 1)
            path = QPainterPath()
            for index, value in enumerate(values):
                point = QPointF(
                    plot.left() + plot.width() * index / maximum_index,
                    plot.bottom() - plot.height() * max(0.0, min(1.0, value)),
                )
                path.moveTo(point) if index == 0 else path.lineTo(point)
            painter.drawPath(path)
