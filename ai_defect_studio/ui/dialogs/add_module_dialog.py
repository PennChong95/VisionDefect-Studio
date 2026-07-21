from __future__ import annotations

from dataclasses import dataclass

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.ui.module_visuals import module_visual
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.domain.workflow import MODULE_TASK_TYPES


@dataclass(frozen=True)
class ModuleCard:
    name: str
    description: str


DEEP_LEARNING_MODULES = [
    ModuleCard("分割", "精确到像素级的特征检测工具，用于在图像中对复杂缺陷进行分割。"),
    ModuleCard("定位", "定位目标区域，适合先找位置再进行后续检测的流程。"),
    ModuleCard("分类", "按整图或区域给出类别结果，适合 OK/NG 或多类别判定。"),
    ModuleCard("非监督分割", "在缺少标注时发现异常区域，用于快速冷启动。"),
    ModuleCard("字符识别", "识别图像中的字符、编号、批次号等文本信息。"),
    ModuleCard("非监督分类", "基于样本特征自动聚类和分类，减少人工标签依赖。"),
    ModuleCard("检测", "检测规则或不规则目标，输出目标位置与类别。"),
    ModuleCard("装配检查", "检查部件是否缺失、错装或位置异常。"),
]

TOOL_MODULES = [
    ModuleCard("综合判定节点", "汇总多个模块结果，生成最终 OK/NG 结论。"),
    ModuleCard("区域计算工具", "计算面积、长度、宽度、数量等区域指标。"),
    ModuleCard("区域建模", "建立固定检测区域或模板区域，辅助后续模块。"),
]


class AddModuleDialog(QDialog):
    moduleSelected = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AddModuleDialog")
        self.setWindowTitle("添加模块/工具")
        self.resize(1120, 650)
        self.setMinimumSize(900, 560)
        self._module_grids: list[tuple[QGridLayout, list[QPushButton]]] = []
        self._module_columns = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        title_bar = QFrame()
        title_bar.setObjectName("DialogTitleBar")
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(24, 16, 24, 16)
        title = QLabel("添加模块/工具")
        title.setObjectName("DialogTitle")
        close_button = QPushButton()
        close_button.setObjectName("DialogCloseButton")
        close_button.setFixedSize(30, 30)
        close_button.setToolTip("关闭")
        declare_icon(close_button, "close")
        close_button.clicked.connect(self.reject)
        title_layout.addWidget(title)
        title_layout.addStretch(1)
        title_layout.addWidget(close_button)
        root.addWidget(title_bar)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setObjectName("AddModuleSplitter")
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter, 1)

        left_content = QWidget()
        left = QVBoxLayout(left_content)
        left.setContentsMargins(24, 20, 20, 24)
        left.setSpacing(24)

        left.addWidget(self._section_title("深度学习功能"))
        deep_grid = QGridLayout()
        deep_grid.setHorizontalSpacing(12)
        deep_grid.setVerticalSpacing(12)
        deep_buttons = [self._module_button(module) for module in DEEP_LEARNING_MODULES]
        self._module_grids.append((deep_grid, deep_buttons))
        left.addLayout(deep_grid)

        left.addWidget(self._section_title("工具"))
        tool_grid = QGridLayout()
        tool_grid.setHorizontalSpacing(12)
        tool_grid.setVerticalSpacing(12)
        tool_buttons = [self._module_button(module) for module in TOOL_MODULES]
        self._module_grids.append((tool_grid, tool_buttons))
        left.addLayout(tool_grid)
        left.addStretch(1)

        self.left_scroll = QScrollArea()
        self.left_scroll.setFrameShape(QFrame.NoFrame)
        self.left_scroll.setWidgetResizable(True)
        self.left_scroll.setWidget(left_content)
        splitter.addWidget(self.left_scroll)
        splitter.addWidget(self._preview_panel())
        splitter.setSizes([720, 360])
        splitter.setStretchFactor(0, 1)
        splitter.splitterMoved.connect(lambda *_args: self._update_module_columns())
        self._relayout_module_cards(2)

    def _section_title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("ModuleSectionTitle")
        return label

    def _module_button(self, module: ModuleCard) -> QPushButton:
        visual = module_visual(module.name)
        supported = MODULE_TASK_TYPES.get(module.name) in {
            TaskType.DETECT,
            TaskType.SEGMENT,
            TaskType.CLASSIFY,
        }
        button = QPushButton(module.name if supported else f"{module.name}\n暂未实现")
        button.setObjectName("ModuleCard")
        button.setProperty("moduleName", module.name)
        button.setProperty("tone", visual.tone)
        button.setProperty("moduleColor", visual.accent)
        button.setProperty("moduleIcon", visual.icon)
        button.setProperty("supported", supported)
        button.setToolTip(module.description if supported else f"{module.description}\n该模块将在后续版本提供。")
        button.setEnabled(supported)
        button.setMinimumSize(178, 68)
        button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        button.setProperty("iconOnPrimary", True)
        declare_icon(button, visual.icon, 19)
        if supported:
            button.clicked.connect(lambda _checked=False, name=module.name: self._select_module(name))
        return button

    def _select_module(self, module_name: str) -> None:
        self.moduleSelected.emit(module_name)
        self.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_module_columns()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._update_module_columns()

    def _update_module_columns(self) -> None:
        available = self.left_scroll.viewport().width() if hasattr(self, "left_scroll") else self.width()
        self._relayout_module_cards(3 if available >= 620 else 2)

    def _relayout_module_cards(self, columns: int) -> None:
        if columns == self._module_columns:
            return
        self._module_columns = columns
        for grid, buttons in self._module_grids:
            for index, button in enumerate(buttons):
                grid.addWidget(button, index // columns, index % columns)
            for column in range(3):
                grid.setColumnStretch(column, 1 if column < columns else 0)

    def _preview_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("ModulePreviewPanel")
        panel.setMinimumWidth(300)
        panel.setMaximumWidth(420)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        title = QLabel("分割")
        title.setObjectName("ModulePreviewTitle")
        description = QLabel(
            "模块介绍：精确到像素级的特征检测工具，用于在图像中对复杂缺陷进行分割，"
            "可用于输出检测结果的图形属性（如面积、长边、短边等）。\n"
            "应用场景：像素级 ROI 设定；不规则形状目标检测；小目标检测。"
        )
        description.setWordWrap(True)
        image = QLabel("AI")
        image.setObjectName("ModulePreviewImage")
        image.setAlignment(Qt.AlignCenter)
        image.setFixedHeight(166)

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(image)
        layout.addStretch(1)
        return panel
