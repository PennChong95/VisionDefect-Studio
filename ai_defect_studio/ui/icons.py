from __future__ import annotations

import qtawesome as qta
from PyQt5.QtCore import QSize
from PyQt5.QtGui import QPalette
from PyQt5.QtWidgets import QApplication, QAbstractButton, QAction, QWidget

from ai_defect_studio.ui.theme import ThemePalette


ICON_NAMES = {
    "project": "fa5s.folder-open",
    "add": "fa5s.plus",
    "remove": "fa5s.minus",
    "close": "fa5s.times",
    "search": "fa5s.search",
    "refresh": "fa5s.sync-alt",
    "apply": "fa5s.check",
    "view": "fa5s.crop-alt",
    "module": "fa5s.project-diagram",
    "module_detect": "fa5s.vector-square",
    "module_segment": "fa5s.draw-polygon",
    "module_classify": "fa5s.tags",
    "module_locate": "fa5s.crosshairs",
    "module_unsupervised_segment": "fa5s.magic",
    "module_ocr": "fa5s.font",
    "module_unsupervised_classify": "fa5s.object-group",
    "module_assembly": "fa5s.puzzle-piece",
    "module_decision": "fa5s.project-diagram",
    "module_measurement": "fa5s.ruler-combined",
    "module_region_model": "fa5s.layer-group",
    "select": "fa5s.mouse-pointer",
    "pan": "fa5s.hand-paper",
    "bbox": "fa5s.vector-square",
    "bbox_free": "fa5s.expand-alt",
    "bbox_fixed": "fa5s.crop-alt",
    "edit": "fa5s.edit",
    "circle": "fa5s.circle",
    "round_brush": "fa5s.circle",
    "line_brush": "fa5s.slash",
    "pen_fill": "fa5s.pen-nib",
    "polygon": "fa5s.draw-polygon",
    "brush": "fa5s.paint-brush",
    "eraser": "fa5s.eraser",
    "eraser_circle": "fa5s.circle",
    "eraser_rectangle": "fa5s.square",
    "undo": "fa5s.undo",
    "redo": "fa5s.redo",
    "save": "fa5s.save",
    "annotation": "fa5s.tags",
    "tag": "fa5s.tag",
    "training": "fa5s.brain",
    "test": "fa5s.play-circle",
    "evaluation": "fa5s.chart-line",
    "image": "fa5s.image",
    "import": "fa5s.file-import",
    "export": "fa5s.file-export",
    "delete": "fa5s.trash-alt",
    "rename": "fa5s.i-cursor",
    "confirm": "fa5s.clipboard-check",
    "settings": "fa5s.cog",
    "theme": "fa5s.adjust",
    "info": "fa5s.info-circle",
    "warning": "fa5s.exclamation-triangle",
    "error": "fa5s.times-circle",
    "success": "fa5s.check-circle",
    "empty": "fa5s.inbox",
    "collapse": "fa5s.chevron-right",
}


def declare_icon(target: QAbstractButton | QAction, name: str, size: int = 16) -> None:
    target.setProperty("iconName", name)
    target.setProperty("iconSizeValue", size)
    if isinstance(target, QAbstractButton):
        target.setIconSize(QSize(size, size))
        on_primary = bool(target.property("iconOnPrimary")) or target.property("variant") == "primary"
        app = QApplication.instance()
        text_color = app.palette().color(QPalette.Text).name() if app is not None else "#5E6978"
        color = "#FFFFFF" if on_primary else text_color
        target.setIcon(
            qta.icon(
                ICON_NAMES.get(name, name),
                color=color,
                color_disabled="#667181",
            )
        )
    else:
        target.setIcon(qta.icon(ICON_NAMES.get(name, name)))


def apply_declared_icon(target: QWidget | QAction, palette: ThemePalette) -> None:
    name = target.property("iconName")
    if not name or not hasattr(target, "setIcon"):
        return
    icon_name = ICON_NAMES.get(str(name), str(name))
    color = "#FFFFFF" if target.property("iconOnPrimary") else palette.text_muted
    active = palette.primary
    target.setIcon(
        qta.icon(
            icon_name,
            color=color,
            color_active=active,
            color_disabled=palette.disabled,
        )
    )


def set_button_icon(button: QAbstractButton, name: str, palette: ThemePalette, size: int = 16) -> None:
    declare_icon(button, name, size)
    apply_declared_icon(button, palette)
