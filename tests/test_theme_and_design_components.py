import os

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from pathlib import Path

from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import QApplication, QListWidget

from ai_defect_studio.app.app_context import AppContext
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.ui.main_window import MainWindow
from ai_defect_studio.ui.module_visuals import MODULE_VISUALS
from ai_defect_studio.ui.theme import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    ThemeManager,
    ThemeMode,
    build_stylesheet,
)
from ai_defect_studio.ui.widgets.design_components import ContentState, ContentStateView, ListPlaceholder

_APP = None


def application() -> QApplication:
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def test_theme_manager_persists_explicit_selection(tmp_path: Path) -> None:
    application()
    settings = QSettings(str(tmp_path / "theme.ini"), QSettings.IniFormat)
    manager = ThemeManager(settings=settings)

    manager.set_mode(ThemeMode.DARK)
    restored = ThemeManager(settings=settings)

    assert restored.mode == ThemeMode.DARK
    assert manager.resolved_mode == ThemeMode.DARK
    assert manager.palette.primary == "#3B82F6"


def test_theme_manager_accepts_light_and_recovers_invalid_setting(tmp_path: Path) -> None:
    application()
    settings = QSettings(str(tmp_path / "theme.ini"), QSettings.IniFormat)
    manager = ThemeManager(settings=settings)
    assert manager.set_mode(ThemeMode.LIGHT) == ThemeMode.LIGHT

    settings.setValue(ThemeManager.SETTINGS_KEY, "invalid")
    assert ThemeManager(settings=settings).mode == ThemeMode.SYSTEM


def test_content_and_list_empty_states_are_available() -> None:
    application()
    state = ContentStateView("暂无模型", "训练完成后将在此显示", state=ContentState.EMPTY)
    assert state.title_label.text() == "暂无模型"

    list_widget = QListWidget()
    placeholder = ListPlaceholder(list_widget, "暂无数据")
    placeholder.set_empty(True)
    assert not placeholder.isHidden()
    placeholder.set_empty(False)
    assert placeholder.isHidden()


def test_module_visual_rules_are_available_in_dark_and_light_themes() -> None:
    for palette in (DARK_PALETTE, LIGHT_PALETTE):
        stylesheet = build_stylesheet(palette)
        for visual in MODULE_VISUALS.values():
            assert f'tone="{visual.tone}"' in stylesheet
            assert visual.accent in stylesheet
            assert visual.hover in stylesheet


def test_workspace_adapts_at_compact_and_wide_widths(tmp_path: Path) -> None:
    app = application()
    context = AppContext()
    context.open_workspace(tmp_path / "workspace")
    project = context.create_project("ResponsiveProject", TaskType.DETECT)
    window = MainWindow(context)
    window.open_project(project.root)
    page = window.centralWidget()
    page.show_flow_module(0)

    window.resize(1024, 720)
    window.show()
    app.processEvents()
    assert page.right_panel.isVisible()
    assert not page.image_query_panel.isVisible()
    assert page.workspace_splitter.sizes()[2] >= 300

    page.show_flow_view(0)
    app.processEvents()
    assert page.image_query_panel.isVisible()
    assert not page.right_panel.isVisible()

    window.resize(1440, 900)
    page.show_flow_module(0)
    app.processEvents()
    assert page.image_query_panel.isVisible()
    assert page.workspace_splitter.sizes()[1] >= 200
    window.close()
