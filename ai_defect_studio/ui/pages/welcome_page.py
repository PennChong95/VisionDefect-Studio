from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


class WelcomePage(QWidget):
    def __init__(
        self,
        parent: QWidget | None = None,
        on_project_manager=None,
    ) -> None:
        super().__init__(parent)
        self.on_project_manager = on_project_manager
        self.setObjectName("WelcomePage")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_hero())
        layout.addWidget(self._build_project_area(), 1)

    def _build_hero(self) -> QWidget:
        hero = QFrame()
        hero.setObjectName("WelcomeHero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(60, 34, 60, 26)
        hero_layout.setSpacing(32)

        copy = QVBoxLayout()
        copy.setSpacing(20)

        title = QLabel("欢迎使用AIDI")
        title.setObjectName("WelcomeTitle")
        title.setAlignment(Qt.AlignLeft)
        copy.addWidget(title)

        project_manager_button = QPushButton("工程管理")
        project_manager_button.setObjectName("ProjectManagerButton")
        project_manager_button.setFixedSize(106, 44)
        if self.on_project_manager is not None:
            project_manager_button.clicked.connect(self.on_project_manager)
        copy.addWidget(project_manager_button, alignment=Qt.AlignLeft)

        links = QHBoxLayout()
        links.setSpacing(22)
        for text in ["▦  快捷键学习", "⟳  当前版本更新说明", "▤  使用文档", "</>  开发文档", "⚙  配置首选项"]:
            button = QPushButton(text)
            button.setObjectName("WelcomeLinkButton")
            links.addWidget(button)
        links.addStretch(1)
        copy.addLayout(links)
        hero_layout.addLayout(copy, 1)

        badge = QLabel("AI")
        badge.setObjectName("WelcomeAiBadge")
        badge.setAlignment(Qt.AlignCenter)
        hero_layout.addWidget(badge, 0, Qt.AlignRight | Qt.AlignVCenter)
        return hero

    def _build_project_area(self) -> QWidget:
        area = QFrame()
        area.setObjectName("WelcomeProjectArea")
        layout = QVBoxLayout(area)
        layout.setContentsMargins(60, 34, 60, 34)
        layout.setSpacing(26)

        tabs = QTabWidget()
        tabs.setObjectName("WelcomeProjectTabs")
        tabs.addTab(self._project_grid(["EF焊点", "CD件侧边焊点", "B件焊点", "GH件焊点", "焊点", "EF焊点-检测", "7#压伤", "测试"]), "最近打开")
        tabs.addTab(self._project_grid(["通用检测", "表面缺陷", "尺寸检测", "分割示例"]), "示例工程")
        layout.addWidget(tabs, 0, Qt.AlignLeft)
        return area

    def _project_grid(self, names: list[str]) -> QWidget:
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 18, 0, 0)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(36)

        for index, name in enumerate(names):
            card = QPushButton(name)
            card.setObjectName("WelcomeProjectCard")
            card.setCheckable(True)
            card.setFixedSize(238, 134)
            card.setToolTip(name)
            grid.addWidget(card, index // 5, index % 5)
        return page
