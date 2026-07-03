DARK_QSS = """
QMainWindow {
    background-color: #2E2E36;
}

QWidget {
    color: #FFFFFF;
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
}

QMenuBar,
QMenu {
    background-color: #25252C;
    color: #FFFFFF;
}

QMenuBar::item:selected,
QMenu::item:selected {
    background-color: #3A3A44;
}

QToolBar {
    background-color: #25252C;
    border: 0;
    spacing: 6px;
    padding: 6px;
}

QPushButton {
    background-color: #6C5CE7;
    border: 1px solid #7467F0;
    border-radius: 4px;
    padding: 6px 12px;
}

QPushButton:hover {
    background-color: #7D6CFF;
}

QLabel#TitleLabel {
    font-size: 24px;
    font-weight: 600;
}

QFrame#Panel {
    background-color: #3A3A44;
    border: 1px solid #4A4A55;
    border-radius: 6px;
}

QFrame#ImageCanvasPlaceholder {
    background-color: #202027;
    border: 1px solid #4A4A55;
    border-radius: 6px;
}

QDockWidget {
    background-color: #3A3A44;
    titlebar-close-icon: none;
    titlebar-normal-icon: none;
}

QListWidget,
QTreeWidget,
QLineEdit,
QComboBox {
    background-color: #25252C;
    border: 1px solid #4A4A55;
    border-radius: 4px;
    padding: 4px;
}

QStatusBar {
    background-color: #25252C;
    color: #B8B8C8;
}

QLabel#AssistantTitle {
    background-color: #777684;
    border-radius: 4px;
    padding: 8px;
    font-weight: 600;
}

QLabel#AssistantSection {
    color: #FFFFFF;
    font-weight: 600;
    margin-top: 6px;
}

QTabWidget::pane {
    border: 0;
    background-color: #303039;
}

QTabBar::tab {
    background-color: #202027;
    color: #B8B8C8;
    padding: 8px 24px;
    border-radius: 4px;
}

QTabBar::tab:selected {
    background-color: #777684;
    color: #FFFFFF;
}

QSpinBox,
QDoubleSpinBox,
QTableWidget {
    background-color: #202027;
    border: 1px solid #3A3A44;
    border-radius: 4px;
    padding: 4px;
}

QCheckBox {
    spacing: 8px;
}
"""
