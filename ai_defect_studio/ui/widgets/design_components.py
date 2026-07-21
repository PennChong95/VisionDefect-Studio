from __future__ import annotations

from enum import Enum

from PyQt5.QtCore import QEvent, QEasingCurve, QPropertyAnimation, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QPainter
from PyQt5.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ContentState(str, Enum):
    EMPTY = "empty"
    LOADING = "loading"
    ERROR = "error"


def set_button_variant(button: QPushButton, variant: str) -> QPushButton:
    button.setProperty("variant", variant)
    button.style().unpolish(button)
    button.style().polish(button)
    return button


class SectionHeader(QWidget):
    def __init__(self, title: str, description: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        title_label = QLabel(title)
        title_label.setObjectName("SectionTitle")
        layout.addWidget(title_label)
        if description:
            description_label = QLabel(description)
            description_label.setProperty("muted", True)
            description_label.setWordWrap(True)
            layout.addWidget(description_label)


class InlineBanner(QFrame):
    def __init__(self, text: str = "", severity: str = "info", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("InlineBanner")
        self.setProperty("severity", severity)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        self.message_label = QLabel(text)
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label, 1)

    def set_message(self, text: str, severity: str = "info") -> None:
        self.message_label.setText(text)
        self.setProperty("severity", severity)
        self.style().unpolish(self)
        self.style().polish(self)


class ContentStateView(QFrame):
    actionTriggered = pyqtSignal()

    def __init__(
        self,
        title: str,
        message: str = "",
        action_text: str = "",
        state: ContentState = ContentState.EMPTY,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ContentStateView")
        self.state = state
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(8)
        layout.addStretch(1)
        self.icon_label = QLabel(self._state_symbol(state))
        self.icon_label.setObjectName("ContentStateIcon")
        self.icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon_label)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("ContentStateTitle")
        self.title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title_label)
        self.message_label = QLabel(message)
        self.message_label.setObjectName("ContentStateMessage")
        self.message_label.setAlignment(Qt.AlignCenter)
        self.message_label.setWordWrap(True)
        layout.addWidget(self.message_label)
        self.action_button = QPushButton(action_text)
        set_button_variant(self.action_button, "primary")
        self.action_button.clicked.connect(self.actionTriggered)
        self.action_button.setVisible(bool(action_text))
        layout.addWidget(self.action_button, 0, Qt.AlignHCenter)
        layout.addStretch(1)

    def set_state(self, state: ContentState, title: str, message: str = "") -> None:
        self.state = state
        self.icon_label.setText(self._state_symbol(state))
        self.title_label.setText(title)
        self.message_label.setText(message)

    @staticmethod
    def _state_symbol(state: ContentState) -> str:
        return {ContentState.EMPTY: "□", ContentState.LOADING: "…", ContentState.ERROR: "!"}[state]


class ListPlaceholder(QLabel):
    def __init__(self, list_widget, text: str) -> None:
        super().__init__(text, list_widget.viewport())
        self.setObjectName("ListPlaceholder")
        self.setProperty("muted", True)
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        list_widget.viewport().installEventFilter(self)
        self.setGeometry(list_widget.viewport().rect().adjusted(12, 12, -12, -12))

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Resize:
            self.setGeometry(watched.rect().adjusted(12, 12, -12, -12))
        return super().eventFilter(watched, event)

    def set_empty(self, empty: bool) -> None:
        self.setVisible(empty)
        if empty:
            self.raise_()


class LoadingOverlay(QFrame):
    def __init__(self, parent: QWidget | None = None, message: str = "正在处理…") -> None:
        super().__init__(parent)
        self.setObjectName("LoadingOverlay")
        self.setVisible(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(10)
        self.label = QLabel(message)
        self.label.setAlignment(Qt.AlignCenter)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        layout.addWidget(self.label)
        layout.addWidget(self.progress)

    def show_for(self, parent: QWidget, message: str = "正在处理…") -> None:
        self.setParent(parent)
        self.label.setText(message)
        self.setGeometry(parent.rect().adjusted(24, 24, -24, -24))
        self.raise_()
        self.show()


class Toast(QFrame):
    def __init__(self, parent: QWidget, message: str, duration: int = 2400) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WA_DeleteOnClose)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.addWidget(QLabel(message))
        self.adjustSize()
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._effect.setOpacity(0.0)
        self._animation = QPropertyAnimation(self._effect, b"opacity", self)
        self._animation.setDuration(140)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        QTimer.singleShot(duration, self._fade_out)

    @classmethod
    def show_message(cls, parent: QWidget, message: str, duration: int = 2400) -> "Toast":
        toast = cls(parent, message, duration)
        toast.adjustSize()
        x = max(16, parent.width() - toast.width() - 20)
        toast.move(x, 20)
        toast.show()
        toast.raise_()
        toast._animation.start()
        return toast

    def _fade_out(self) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._effect.opacity())
        self._animation.setEndValue(0.0)
        self._animation.finished.connect(self.close)
        self._animation.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        super().paintEvent(event)
