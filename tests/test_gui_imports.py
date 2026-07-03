def test_gui_modules_are_importable() -> None:
    from ai_defect_studio.ui.main_window import MainWindow
    from ai_defect_studio.ui.pages.welcome_page import WelcomePage

    assert MainWindow.__name__ == "MainWindow"
    assert WelcomePage.__name__ == "WelcomePage"


def test_qss_theme_contains_core_dark_palette() -> None:
    from ai_defect_studio.ui.theme import DARK_QSS

    assert "#2E2E36" in DARK_QSS
    assert "#6C5CE7" in DARK_QSS
    assert "QMainWindow" in DARK_QSS
