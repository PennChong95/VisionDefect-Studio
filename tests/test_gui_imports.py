def test_gui_modules_are_importable() -> None:
    from ai_defect_studio.ui.main_window import MainWindow
    from ai_defect_studio.ui.pages.welcome_page import WelcomePage

    assert MainWindow.__name__ == "MainWindow"
    assert WelcomePage.__name__ == "WelcomePage"


def test_qss_theme_contains_core_dark_palette() -> None:
    from ai_defect_studio.ui.theme import DARK_QSS, LIGHT_QSS

    assert "#15181D" in DARK_QSS
    assert "#3B82F6" in DARK_QSS
    assert "#F3F5F7" in LIGHT_QSS
    assert "QMainWindow" in DARK_QSS
