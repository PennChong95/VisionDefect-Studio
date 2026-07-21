from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.domain.project import Project
from ai_defect_studio.ui.widgets.design_components import ContentStateView


class WelcomePage(QWidget):
    def __init__(
        self,
        parent: QWidget | None = None,
        on_project_manager=None,
        projects: list[Project] | None = None,
        on_project_open=None,
        on_link=None,
    ) -> None:
        super().__init__(parent)
        self.on_project_manager = on_project_manager
        self.projects = projects or []
        self.on_project_open = on_project_open
        self.on_link = on_link
        self.setObjectName("WelcomePage")
        self._project_grids: list[tuple[QGridLayout, list[QPushButton]]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_hero())
        layout.addWidget(self._build_project_area(), 1)

    def _build_hero(self) -> QWidget:
        hero = QFrame()
        hero.setObjectName("WelcomeHero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(32, 24, 32, 22)
        hero_layout.setSpacing(28)

        copy = QVBoxLayout()
        copy.setSpacing(10)
        title = QLabel("VisionDefect Studio")
        title.setObjectName("WelcomeTitle")
        copy.addWidget(title)
        subtitle = QLabel("工业图像标注、训练与推理工作台")
        subtitle.setObjectName("WelcomeSubtitle")
        copy.addWidget(subtitle)

        project_manager_button = QPushButton("工程管理")
        project_manager_button.setObjectName("ProjectManagerButton")
        project_manager_button.setProperty("variant", "primary")
        project_manager_button.setMinimumSize(112, 36)
        declare_icon(project_manager_button, "project")
        project_manager_button.setProperty("iconOnPrimary", True)
        if self.on_project_manager is not None:
            project_manager_button.clicked.connect(self.on_project_manager)
        copy.addWidget(project_manager_button, alignment=Qt.AlignLeft)

        links = QGridLayout()
        links.setHorizontalSpacing(8)
        links.setVerticalSpacing(2)
        link_data = [
            ("快捷键", "fa5s.keyboard"),
            ("版本说明", "fa5s.history"),
            ("使用文档", "fa5s.book"),
            ("开发文档", "fa5s.code"),
            ("配置首选项", "settings"),
        ]
        for index, (text, icon_name) in enumerate(link_data):
            button = QPushButton(text)
            button.setObjectName("WelcomeLinkButton")
            declare_icon(button, icon_name)
            if self.on_link is not None:
                button.clicked.connect(lambda _checked=False, name=text: self.on_link(name))
            links.addWidget(button, 0, index)
        links.setColumnStretch(len(link_data), 1)
        copy.addLayout(links)
        hero_layout.addLayout(copy, 1)

        self.badge = QLabel("AI")
        self.badge.setObjectName("WelcomeAiBadge")
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.setFixedSize(148, 108)
        hero_layout.addWidget(self.badge, 0, Qt.AlignRight | Qt.AlignVCenter)
        return hero

    def _build_project_area(self) -> QWidget:
        area = QFrame()
        area.setObjectName("WelcomeProjectArea")
        layout = QVBoxLayout(area)
        layout.setContentsMargins(32, 22, 32, 24)
        layout.setSpacing(14)

        heading = QLabel("工程")
        heading.setObjectName("SectionTitle")
        layout.addWidget(heading)
        tabs = QTabWidget()
        tabs.setObjectName("WelcomeProjectTabs")
        tabs.addTab(self._recent_projects_page(), "最近打开")
        tabs.addTab(
            self._project_grid(
                [(name, None) for name in ["通用检测", "表面缺陷", "尺寸检测", "分割示例"]],
                enabled=False,
            ),
            "示例工程",
        )
        layout.addWidget(tabs, 1)
        return area

    def _recent_projects_page(self) -> QWidget:
        if not self.projects:
            state = ContentStateView(
                "暂无最近工程",
                "通过工程管理创建或打开工程后，将在这里快速访问。",
                "打开工程管理",
            )
            if self.on_project_manager is not None:
                state.actionTriggered.connect(self.on_project_manager)
            return state
        return self._project_grid([(project.name, project) for project in self.projects])

    def _project_grid(
        self,
        entries: list[tuple[str, Project | None]],
        *,
        enabled: bool = True,
    ) -> QWidget:
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 14, 8, 8)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        cards: list[QPushButton] = []
        for index, (name, project) in enumerate(entries):
            task_label = project.task_type.value.upper() if project is not None else "即将提供"
            card = QPushButton(f"{name}\n{task_label}")
            card.setObjectName("WelcomeProjectCard")
            card.setMinimumSize(180, 104)
            card.setMaximumWidth(260)
            card.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            card.setEnabled(enabled and project is not None)
            card.setToolTip(str(project.root) if project is not None else "示例工程模板将在后续版本提供")
            if project is not None:
                card.setProperty("projectPath", str(project.root))
                if self.on_project_open is not None:
                    card.clicked.connect(
                        lambda _checked=False, root=project.root: self.on_project_open(root)
                    )
            declare_icon(card, "image", 18)
            cards.append(card)
            grid.addWidget(card, index // 4, index % 4, Qt.AlignLeft | Qt.AlignTop)
        grid.setRowStretch((len(cards) + 3) // 4, 1)
        self._project_grids.append((grid, cards))

        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        return scroll

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.badge.setVisible(self.width() >= 1120)
        available = max(1, self.width() - 64)
        columns = max(2, min(5, available // 210))
        for grid, cards in self._project_grids:
            card_width = max(180, min(260, (available - (columns - 1) * 12) // columns))
            for index, card in enumerate(cards):
                card.setFixedWidth(card_width)
                grid.addWidget(
                    card,
                    index // columns,
                    index % columns,
                    Qt.AlignLeft | Qt.AlignTop,
                )
