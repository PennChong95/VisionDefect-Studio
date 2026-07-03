import os

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from PyQt5.QtWidgets import QApplication, QPushButton, QTabWidget

from ai_defect_studio.ui.pages.welcome_page import WelcomePage


def test_welcome_page_matches_aidi_home_structure() -> None:
    app = QApplication.instance() or QApplication([])
    page = WelcomePage()

    project_button = page.findChild(QPushButton, "ProjectManagerButton")
    tabs = page.findChild(QTabWidget, "WelcomeProjectTabs")

    assert project_button is not None
    assert project_button.text() == "工程管理"
    assert tabs is not None
    assert tabs.count() == 2
    assert tabs.tabText(0) == "最近打开"
    assert tabs.tabText(1) == "示例工程"
    assert len(page.findChildren(QPushButton, "WelcomeProjectCard")) >= 4

    page.close()
    app.processEvents()
