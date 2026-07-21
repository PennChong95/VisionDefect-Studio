from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum

import darkdetect
import qdarktheme
from PyQt5.QtCore import QObject, QSettings, pyqtSignal
from PyQt5.QtGui import QFont, QFontDatabase
from PyQt5.QtWidgets import QApplication, QWidget

from ai_defect_studio.ui.module_visuals import (
    DEFAULT_MODULE_VISUAL,
    MODULE_VISUALS,
)


class ThemeMode(str, Enum):
    SYSTEM = "system"
    DARK = "dark"
    LIGHT = "light"


@dataclass(frozen=True)
class ThemePalette:
    background: str
    surface: str
    surface_alt: str
    raised: str
    border: str
    border_strong: str
    text: str
    text_muted: str
    disabled: str
    primary: str
    primary_hover: str
    primary_pressed: str
    module: str
    success: str
    warning: str
    error: str
    canvas: str


DARK_PALETTE = ThemePalette(
    background="#15181D",
    surface="#1D2229",
    surface_alt="#252B34",
    raised="#2B323C",
    border="#343C47",
    border_strong="#46515F",
    text="#EDF2F7",
    text_muted="#A7B0BE",
    disabled="#667181",
    primary="#3B82F6",
    primary_hover="#5794F7",
    primary_pressed="#2563D9",
    module="#20A7A0",
    success="#32A875",
    warning="#D9972F",
    error="#D95561",
    canvas="#101318",
)

LIGHT_PALETTE = ThemePalette(
    background="#F3F5F7",
    surface="#FFFFFF",
    surface_alt="#F8FAFC",
    raised="#EEF2F6",
    border="#D6DCE5",
    border_strong="#B9C2CF",
    text="#17202B",
    text_muted="#5E6978",
    disabled="#98A2B1",
    primary="#256FE5",
    primary_hover="#3B82F6",
    primary_pressed="#1F5FC5",
    module="#138F89",
    success="#23865B",
    warning="#B87517",
    error="#C43D4B",
    canvas="#E7EBF0",
)


def _module_visual_stylesheet(p: ThemePalette) -> str:
    visuals = {
        visual.tone: visual
        for visual in [*MODULE_VISUALS.values(), DEFAULT_MODULE_VISUAL]
    }
    rules: list[str] = []
    for tone, visual in visuals.items():
        card = f'QPushButton#ModuleCard[tone="{tone}"]'
        flow = f'QPushButton#FlowModuleButton[tone="{tone}"]'
        rules.extend(
            [
                f"{card}, {flow} {{ background: {visual.accent}; border-color: {visual.accent}; color: white; }}",
                f"{card}:hover, {flow}:hover {{ background: {visual.hover}; border-color: {visual.hover}; color: white; }}",
                f"{flow}:checked {{ background: {visual.hover}; border: 2px solid {p.text}; color: white; }}",
            ]
        )
    rules.extend(
        [
            f"QPushButton#ModuleCard:disabled {{ background: {p.raised}; border-color: {p.border}; color: {p.disabled}; }}",
            f'QPushButton#FlowModuleButton[supported="false"] {{ background: {p.raised}; border-color: {p.border_strong}; color: {p.disabled}; }}',
        ]
    )
    return "\n".join(rules)


def build_stylesheet(p: ThemePalette) -> str:
    return f"""
* {{
    font-size: 13px;
    letter-spacing: 0;
}}
QMainWindow, QDialog, QWidget#WelcomePage, QWidget#ProjectWorkspacePage {{
    background: {p.background};
    color: {p.text};
}}
QWidget {{ color: {p.text}; }}
QToolTip {{
    color: {p.text}; background: {p.raised}; border: 1px solid {p.border_strong};
    padding: 5px 8px;
}}
QMenuBar {{ background: {p.surface}; border-bottom: 1px solid {p.border}; padding: 2px 6px; }}
QMenuBar::item {{ padding: 5px 10px; border-radius: 4px; }}
QMenuBar::item:selected, QMenu::item:selected {{ background: {p.raised}; }}
QMenu {{ background: {p.surface}; border: 1px solid {p.border}; padding: 5px; }}
QMenu::item {{ padding: 7px 28px 7px 10px; border-radius: 4px; }}
QStatusBar {{ background: {p.surface}; border-top: 1px solid {p.border}; color: {p.text_muted}; }}
QStatusBar::item {{ border: 0; }}
QFrame[panel="true"], QFrame#ProjectManagerLeftPanel, QFrame#ModulePreviewPanel {{
    background: {p.surface}; border: 1px solid {p.border}; border-radius: 6px;
}}
QLabel#DialogTitle, QLabel#ProjectListTitle, QLabel#WorkspaceTitle,
QLabel#ModuleSectionTitle, QLabel#ModulePreviewTitle {{ font-size: 15px; font-weight: 600; }}
QLabel#SectionTitle {{ font-size: 15px; font-weight: 600; }}
QLabel[muted="true"] {{ color: {p.text_muted}; }}
QPushButton {{
    min-height: 28px; padding: 2px 12px; border: 1px solid {p.border_strong};
    border-radius: 4px; background: {p.surface_alt}; color: {p.text};
}}
QPushButton:hover {{ background: {p.raised}; border-color: {p.primary}; }}
QPushButton:pressed {{ background: {p.primary_pressed}; border-color: {p.primary_pressed}; color: white; }}
QPushButton:disabled {{ background: {p.surface_alt}; border-color: {p.border}; color: {p.disabled}; }}
QPushButton[variant="primary"], QPushButton#CreateProjectButton,
QPushButton#ProjectManagerButton, QPushButton#ApplyModuleButton {{
    background: {p.primary}; border-color: {p.primary}; color: white; font-weight: 600;
}}
QPushButton[variant="primary"]:hover, QPushButton#CreateProjectButton:hover,
QPushButton#ProjectManagerButton:hover, QPushButton#ApplyModuleButton:hover {{
    background: {p.primary_hover}; border-color: {p.primary_hover};
}}
QPushButton[variant="primary"]:disabled, QPushButton#CreateProjectButton:disabled,
QPushButton#ProjectManagerButton:disabled, QPushButton#ApplyModuleButton:disabled {{
    background: {p.raised}; border-color: {p.border}; color: {p.disabled};
}}
QPushButton[variant="danger"] {{ color: {p.error}; border-color: {p.error}; background: transparent; }}
QPushButton[variant="ghost"], QPushButton#DialogCloseButton, QPushButton#LinkButton,
QPushButton#WelcomeLinkButton, QPushButton#IconToolButton {{
    background: transparent; border-color: transparent; padding: 2px;
}}
QPushButton[variant="ghost"]:hover, QPushButton#DialogCloseButton:hover,
QPushButton#LinkButton:hover, QPushButton#WelcomeLinkButton:hover,
QPushButton#IconToolButton:hover {{ background: {p.raised}; border-color: {p.border}; }}
QPushButton[segment="true"] {{ border-color: transparent; background: transparent; color: {p.text_muted}; }}
QPushButton[segment="true"]:checked {{ background: {p.raised}; border-color: {p.border_strong}; color: {p.text}; }}
QPushButton#LinkButton, QPushButton#WelcomeLinkButton {{ color: {p.primary}; }}
QPushButton#IconToolButton:checked, QPushButton#RailToolButton:checked,
QPushButton#WorkspaceStageButton:checked {{ background: {p.primary}; border-color: {p.primary}; color: white; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit {{
    min-height: 28px; background: {p.surface_alt}; border: 1px solid {p.border};
    border-radius: 4px; padding: 1px 8px; selection-background-color: {p.primary};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QTextEdit:focus, QPlainTextEdit:focus {{ border-color: {p.primary}; }}
QComboBox::drop-down {{ width: 26px; border: 0; }}
QComboBox QAbstractItemView {{ background: {p.surface}; border: 1px solid {p.border_strong}; outline: 0; }}
QComboBox QAbstractItemView::item {{ min-height: 28px; padding: 2px 8px; }}
QComboBox QAbstractItemView::item:selected {{ background: {p.primary}; color: white; }}
QListWidget, QTreeWidget, QTableWidget {{
    background: {p.surface}; alternate-background-color: {p.surface_alt}; border: 1px solid {p.border};
    border-radius: 4px; outline: 0; gridline-color: {p.border};
}}
QListWidget::item, QTreeWidget::item {{ min-height: 28px; padding: 3px 6px; border-radius: 3px; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{ background: {p.primary}; color: white; }}
QHeaderView::section {{ background: {p.surface_alt}; color: {p.text_muted}; border: 0; border-bottom: 1px solid {p.border}; padding: 7px; }}
QTabWidget::pane {{ border: 0; }}
QTabBar::tab {{ min-height: 30px; padding: 2px 16px; color: {p.text_muted}; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {p.primary}; border-bottom-color: {p.primary}; }}
QScrollBar:vertical {{ width: 10px; background: transparent; margin: 2px; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; margin: 2px; }}
QScrollBar::handle {{ background: {p.border_strong}; min-height: 28px; min-width: 28px; border-radius: 4px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QSplitter::handle {{ background: {p.border}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}
QCheckBox, QRadioButton {{ spacing: 7px; }}
QProgressBar {{ min-height: 8px; max-height: 8px; border: 0; border-radius: 4px; background: {p.raised}; text-align: center; }}
QProgressBar::chunk {{ border-radius: 4px; background: {p.primary}; }}

QFrame#WelcomeHero {{ background: {p.surface}; border-bottom: 1px solid {p.border}; }}
QLabel#WelcomeTitle {{ font-size: 30px; font-weight: 700; }}
QLabel#WelcomeSubtitle {{ color: {p.text_muted}; font-size: 14px; }}
QLabel#WelcomeAiBadge {{ color: {p.primary}; font-size: 58px; font-weight: 700; background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: 8px; }}
QFrame#WelcomeProjectArea {{ background: {p.background}; }}
QPushButton#WelcomeProjectCard {{ min-width: 180px; min-height: 92px; text-align: left; padding: 12px; background: {p.surface}; border-color: {p.border}; }}
QPushButton#WelcomeProjectCard:hover {{ border-color: {p.primary}; background: {p.surface_alt}; }}

QFrame#ProjectWorkspaceTopBar {{ background: {p.surface}; border-bottom: 1px solid {p.border}; }}
QFrame#WorkspaceWorkbench, QFrame#WorkspaceMainArea {{ background: {p.background}; }}
QScrollArea#ViewModeToolbar, QScrollArea#ModuleModeToolbar,
QFrame#ViewModeToolbarContent, QFrame#ModuleModeToolbarContent {{ background: {p.surface}; border-bottom: 1px solid {p.border}; }}
QFrame#WorkspaceToolRail {{ background: {p.surface}; border-right: 1px solid {p.border}; }}
QPushButton#RailToolButton, QPushButton#RailUtilityButton {{
    background: transparent; border: 1px solid transparent; border-radius: 5px;
    color: {p.text_muted}; padding: 2px 6px; text-align: left;
}}
QPushButton#RailToolButton:hover, QPushButton#RailUtilityButton:hover {{ background: {p.raised}; border-color: {p.border}; color: {p.text}; }}
QPushButton#RailToolButton:checked {{ background: {p.primary}; border-color: {p.primary}; color: white; font-weight: 600; }}
QFrame#WorkspaceCanvasFrame, QFrame#ViewWorkPage, QFrame#ModuleWorkPage {{ background: {p.canvas}; }}
QFrame#WorkspaceImageQueryPanel, QFrame#WorkspaceRightPanel, QFrame#WorkspaceStageTabs {{ background: {p.surface}; border-left: 1px solid {p.border}; }}
QFrame#WorkspaceStatusBar {{ background: {p.surface}; border-top: 1px solid {p.border}; }}
QLabel#ImageInfoCard {{ background: {p.raised}; color: {p.text_muted}; border: 1px solid {p.border}; border-radius: 6px; padding: 10px; }}
QLabel#ModuleWorkPageTitle {{ background: {p.surface}; color: {p.text}; border-bottom: 1px solid {p.border}; padding: 0 14px; font-weight: 600; }}
QFrame#FlowModuleStrip, QFrame#FlowBranchRow {{ background: transparent; border: 0; }}
QPushButton#FlowViewButton, QPushButton#FlowModuleButton {{
    background: {p.surface_alt}; border: 1px solid {p.border_strong}; color: {p.text};
    font-weight: 600; padding: 3px 10px; text-align: left; border-radius: 5px;
}}
QPushButton#FlowViewButton:hover, QPushButton#FlowModuleButton:hover {{ background: {p.raised}; border-color: {p.primary}; }}
QPushButton#FlowViewButton:checked {{ background: {p.raised}; border: 2px solid {p.primary}; color: {p.primary}; }}
QPushButton#FlowViewButton[applied="true"] {{ border-left: 4px solid {p.success}; }}
QPushButton#FlowModuleButton {{ border-left: 4px solid {p.module}; }}
QPushButton#FlowModuleButton:checked {{ background: {p.module}; border-color: {p.module}; color: white; }}
QPushButton#FlowModuleButton[supported="false"] {{ background: {p.raised}; border-color: {p.border_strong}; color: {p.disabled}; }}
QPushButton#FlowModuleActionButton {{ padding: 2px 5px; background: {p.surface_alt}; border-color: {p.border_strong}; color: {p.text}; border-radius: 4px; }}
QPushButton#FlowModuleActionButton:hover {{ background: {p.raised}; border-color: {p.module}; color: {p.module}; }}
QPushButton#FlowModuleActionButton:disabled {{ background: {p.raised}; border-color: {p.border}; color: {p.disabled}; }}
QPushButton#FlowAddButton, QPushButton#FlowRemoveButton {{ min-width: 28px; max-width: 28px; padding: 0; background: {p.raised}; border-radius: 3px; }}
QFrame#FlowModuleItem {{ background: transparent; border: 0; }}
QLabel#ViewContextBanner {{ background: {p.surface}; color: {p.text}; border-bottom: 1px solid {p.border}; border-left: 3px solid {p.warning}; padding: 6px 12px; font-weight: 600; }}
QLabel#ViewContextBanner[applied="true"] {{ border-left-color: {p.success}; }}
QLabel#AnnotationSaveState {{ color: {p.warning}; padding: 0 6px; }}
QLabel#AnnotationSaveState[saved="true"] {{ color: {p.success}; }}
QLabel#AnnotationToolbarLabel {{ color: {p.text_muted}; }}
QFrame#AnnotationToolbarSeparator {{ background: {p.border}; border: 0; }}
QFrame#DetectionBBoxOptionsBar {{
    background: {p.surface_alt};
    border: 0;
    border-bottom: 1px solid {p.border};
}}
QFrame#SegmentationToolOptionsBar {{
    background: {p.surface_alt};
    border: 0;
    border-bottom: 1px solid {p.border};
}}
QLabel#DetectionBBoxOptionsTitle {{
    color: {p.text_muted};
    font-weight: 600;
}}
QLabel#SegmentationToolOptionsTitle,
QLabel#SegmentationBrushSizeLabel {{
    color: {p.text_muted};
    font-weight: 600;
}}
QPushButton#BBoxFreeModeButton, QPushButton#BBoxFixedModeButton,
QPushButton#BBoxEditModeButton {{
    min-width: 86px;
    padding: 0 12px;
    background: {p.surface};
    border: 1px solid {p.border};
    color: {p.text};
}}
QPushButton#BBoxFreeModeButton:hover, QPushButton#BBoxFixedModeButton:hover,
QPushButton#BBoxEditModeButton:hover {{
    border-color: {p.primary};
    background: {p.raised};
}}
QPushButton#BBoxFreeModeButton:checked, QPushButton#BBoxFixedModeButton:checked,
QPushButton#BBoxEditModeButton:checked {{
    border-color: {p.primary};
    background: {p.primary};
    color: #FFFFFF;
}}
QSpinBox#FixedBBoxWidth, QSpinBox#FixedBBoxHeight {{
    min-height: 32px;
}}
QPushButton#SegmentRoundBrushButton, QPushButton#SegmentLineBrushButton,
QPushButton#SegmentPenFillButton, QPushButton#SegmentCircleEraserButton,
QPushButton#SegmentRectangleEraserButton {{
    min-width: 94px;
    padding: 0 12px;
    background: {p.surface};
    border: 1px solid {p.border};
    color: {p.text};
}}
QPushButton#SegmentRoundBrushButton:hover, QPushButton#SegmentLineBrushButton:hover,
QPushButton#SegmentPenFillButton:hover, QPushButton#SegmentCircleEraserButton:hover,
QPushButton#SegmentRectangleEraserButton:hover {{
    border-color: {p.module};
    background: {p.raised};
}}
QPushButton#SegmentRoundBrushButton:checked, QPushButton#SegmentLineBrushButton:checked,
QPushButton#SegmentPenFillButton:checked, QPushButton#SegmentCircleEraserButton:checked,
QPushButton#SegmentRectangleEraserButton:checked {{
    border-color: {p.module};
    background: {p.module};
    color: #FFFFFF;
}}
QSpinBox#SegmentBrushSizeSpin {{ min-height: 32px; }}
QPushButton#AnnotationSaveButton {{ background: {p.surface_alt}; border-color: {p.border_strong}; }}
QPushButton#AnnotationOkNextButton {{ background: transparent; border-color: {p.success}; color: {p.success}; font-weight: 600; }}
QPushButton#AnnotationOkNextButton:hover {{ background: {p.success}; color: white; }}
QLabel#AnnotationReviewState {{ background: {p.surface_alt}; border: 1px solid {p.border}; border-left: 3px solid {p.disabled}; border-radius: 4px; padding: 7px 9px; font-weight: 600; }}
QLabel#AnnotationReviewState[state="annotated"] {{ border-left-color: {p.primary}; }}
QLabel#AnnotationReviewState[state="ok"] {{ border-left-color: {p.success}; color: {p.success}; }}
QLabel#AnnotationReviewState[state="unreviewed"] {{ border-left-color: {p.warning}; }}

QPushButton#WorkspaceStageButton {{ padding: 6px 8px; border-color: transparent; background: transparent; color: {p.text_muted}; }}
QPushButton#WorkspaceStageButton:checked {{ color: white; }}
QFrame#AnnotationStagePanel, QFrame#TrainingStagePanel, QFrame#EvaluationStagePanel {{ background: {p.surface}; }}
QWidget#ModelAssistantPanel {{ background: {p.surface}; }}
QLabel#AssistantTitle {{ font-size: 16px; font-weight: 600; color: {p.text}; }}
QLabel#ModuleContextStatus {{
    background: {p.surface_alt}; border: 1px solid {p.border};
    border-left: 3px solid {p.primary}; border-radius: 4px; padding: 7px 9px;
}}
QPushButton#AssistantTrainingMode, QPushButton#AssistantInferenceMode,
QPushButton#AssistantExportMode {{
    background: transparent; border-color: {p.border}; color: {p.text_muted};
    font-weight: 600; padding: 5px 8px;
}}
QPushButton#AssistantTrainingMode:checked, QPushButton#AssistantInferenceMode:checked,
QPushButton#AssistantExportMode:checked {{
    background: {p.raised}; border-color: {p.primary}; color: {p.primary};
}}
QScrollArea#AssistantParameterScroll {{ background: transparent; border: 0; }}
QWidget#AssistantPage {{ background: transparent; }}
QLabel#AssistantSection {{
    color: {p.text}; font-size: 14px; font-weight: 600;
    padding: 7px 0 5px 0; border-bottom: 1px solid {p.border};
}}
QFrame#TrainingAdvancedParameters {{
    background: transparent; border: 0; border-top: 1px solid {p.border};
}}
QFrame#AssistantPrimaryActionBar {{
    background: {p.surface_alt}; border: 1px solid {p.border};
    border-top: 3px solid {p.primary}; border-radius: 5px;
}}
QWidget#ModelJobMonitor {{ border-top: 1px solid {p.border}; padding-top: 4px; }}
QPushButton#StartTraining, QPushButton#RunBatchInference,
QPushButton#GenerateModelPackage {{ font-weight: 600; }}
QFrame#InlineBanner {{ border-radius: 5px; border: 1px solid {p.border}; background: {p.surface_alt}; }}
QFrame#InlineBanner[severity="success"] {{ border-left: 3px solid {p.success}; }}
QFrame#InlineBanner[severity="warning"] {{ border-left: 3px solid {p.warning}; }}
QFrame#InlineBanner[severity="error"] {{ border-left: 3px solid {p.error}; }}
QFrame#InlineBanner[severity="info"] {{ border-left: 3px solid {p.primary}; }}
QFrame#ContentStateView {{ background: transparent; border: 0; }}
QLabel#ContentStateIcon {{ color: {p.disabled}; font-size: 24px; }}
QLabel#ContentStateTitle {{ font-size: 14px; font-weight: 600; }}
QLabel#ContentStateMessage {{ color: {p.text_muted}; }}
QLabel#ListPlaceholder {{ color: {p.text_muted}; background: {p.surface}; padding: 12px; }}
QLabel#InlineStatusLabel {{ background: {p.surface_alt}; border: 1px solid {p.border}; border-left: 3px solid {p.primary}; border-radius: 4px; padding: 8px; }}
QLabel#InlineStatusLabel[severity="success"] {{ border-left-color: {p.success}; }}
QLabel#InlineStatusLabel[severity="warning"] {{ border-left-color: {p.warning}; }}
QLabel#InlineStatusLabel[severity="error"] {{ border-left-color: {p.error}; }}
QFrame#DatasetSplitParameters {{ border: 0; background: transparent; }}
QFrame#DatasetSplitSummary {{ background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: 4px; }}
QLabel#DatasetSplitValue {{ font-size: 16px; font-weight: 600; color: {p.text}; }}
QFrame#Toast {{ background: {p.raised}; border: 1px solid {p.border_strong}; border-radius: 6px; }}
QFrame#LoadingOverlay {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 6px; }}

QDialog#ProjectManagerDialog, QDialog#NewProjectDialog, QDialog#AddModuleDialog {{ background: {p.background}; }}
QFrame#ProjectManagerRightPanel {{ background: transparent; border: 0; }}
QPushButton#ModuleCard {{ min-width: 180px; min-height: 64px; text-align: left; padding: 8px 14px; color: white; background: {p.module}; border-color: {p.module}; font-weight: 600; }}
QPushButton#ModuleCard:hover {{ border-color: white; }}
QPushButton#ModuleCard:disabled {{ background: {p.raised}; border-color: {p.border}; color: {p.disabled}; }}
QLabel#ModulePreviewImage {{ background: {p.canvas}; color: {p.module}; border: 1px solid {p.border}; border-radius: 6px; font-size: 42px; font-weight: 700; }}
{_module_visual_stylesheet(p)}
"""


DARK_QSS = build_stylesheet(DARK_PALETTE)
LIGHT_QSS = build_stylesheet(LIGHT_PALETTE)


class ThemeManager(QObject):
    themeChanged = pyqtSignal(str)
    SETTINGS_KEY = "ui/themeMode"

    def __init__(self, settings: QSettings | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        settings_path = os.environ.get("VISION_DEFECT_SETTINGS_PATH")
        if settings is not None:
            self.settings = settings
        elif settings_path:
            self.settings = QSettings(settings_path, QSettings.IniFormat)
        else:
            self.settings = QSettings("VisionDefect", "VisionDefectStudio")
        self._mode = self._read_mode()
        self._resolved_mode = ThemeMode.DARK

    @property
    def mode(self) -> ThemeMode:
        return self._mode

    @property
    def resolved_mode(self) -> ThemeMode:
        return self._resolved_mode

    @property
    def palette(self) -> ThemePalette:
        return DARK_PALETTE if self._resolved_mode == ThemeMode.DARK else LIGHT_PALETTE

    def apply(self, mode: ThemeMode | str | None = None, *, persist: bool = False) -> ThemeMode:
        if mode is not None:
            self._mode = self._coerce_mode(mode)
        if persist:
            self.settings.setValue(self.SETTINGS_KEY, self._mode.value)

        self._resolved_mode = self._resolve(self._mode)
        palette = DARK_PALETTE if self._resolved_mode == ThemeMode.DARK else LIGHT_PALETTE
        if QApplication.instance() is not None:
            qdarktheme.setup_theme(
                self._resolved_mode.value,
                corner_shape="rounded",
                custom_colors={"primary": palette.primary},
                additional_qss=build_stylesheet(palette),
            )
            QApplication.instance().setFont(self._application_font())
            self.refresh_widget_icons()
        self.themeChanged.emit(self._resolved_mode.value)
        return self._resolved_mode

    @staticmethod
    def _application_font() -> QFont:
        available = set(QFontDatabase().families())
        for family in (
            "Microsoft YaHei UI",
            "Noto Sans CJK SC",
            "Noto Sans SC",
            "PingFang SC",
            "Segoe UI",
            "Arial",
        ):
            if family in available:
                font = QFont(family)
                font.setPointSize(9)
                return font
        return QFont()

    def set_mode(self, mode: ThemeMode | str) -> ThemeMode:
        return self.apply(mode, persist=True)

    def refresh_system_theme(self) -> None:
        if self._mode == ThemeMode.SYSTEM:
            self.apply()

    def refresh_widget_icons(self, root: QWidget | None = None) -> None:
        app = QApplication.instance()
        if app is None:
            return
        from ai_defect_studio.ui.icons import apply_declared_icon

        widgets = [root] if root is not None else app.topLevelWidgets()
        for top_level in widgets:
            if top_level is None:
                continue
            apply_declared_icon(top_level, self.palette)
            for widget in top_level.findChildren(QWidget):
                apply_declared_icon(widget, self.palette)

    def _read_mode(self) -> ThemeMode:
        return self._coerce_mode(self.settings.value(self.SETTINGS_KEY, ThemeMode.SYSTEM.value))

    @staticmethod
    def _coerce_mode(mode: ThemeMode | str) -> ThemeMode:
        try:
            return mode if isinstance(mode, ThemeMode) else ThemeMode(str(mode))
        except ValueError:
            return ThemeMode.SYSTEM

    @staticmethod
    def _resolve(mode: ThemeMode) -> ThemeMode:
        if mode != ThemeMode.SYSTEM:
            return mode
        return ThemeMode.DARK if darkdetect.isDark() else ThemeMode.LIGHT
