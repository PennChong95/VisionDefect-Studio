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
    QVBoxLayout,
    QWidget,
)


@dataclass(frozen=True)
class ModuleCard:
    name: str
    tone: str
    description: str


DEEP_LEARNING_MODULES = [
    ModuleCard("分割", "teal", "精确到像素级的特征检测工具，用于在图像中对复杂缺陷进行分割。"),
    ModuleCard("定位", "purple", "定位目标区域，适合先找位置再进行后续检测的流程。"),
    ModuleCard("分类", "rose", "按整图或区域给出类别结果，适合 OK/NG 或多类别判定。"),
    ModuleCard("非监督分割", "teal", "在缺少标注时发现异常区域，用于快速冷启动。"),
    ModuleCard("字符识别", "orange", "识别图像中的字符、编号、批次号等文本信息。"),
    ModuleCard("非监督分类", "rose", "基于样本特征自动聚类和分类，减少人工标签依赖。"),
    ModuleCard("检测", "magenta", "检测规则或不规则目标，输出目标位置与类别。"),
    ModuleCard("装配检查", "green", "检查部件是否缺失、错装或位置异常。"),
]

TOOL_MODULES = [
    ModuleCard("综合判定节点", "indigo", "汇总多个模块结果，生成最终 OK/NG 结论。"),
    ModuleCard("区域计算工具", "gold", "计算面积、长度、宽度、数量等区域指标。"),
    ModuleCard("区域建模", "gold", "建立固定检测区域或模板区域，辅助后续模块。"),
]


class AddModuleDialog(QDialog):
    moduleSelected = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AddModuleDialog")
        self.setWindowTitle("添加模块/工具")
        self.resize(1120, 650)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        title_bar = QFrame()
        title_bar.setObjectName("DialogTitleBar")
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(24, 16, 24, 16)
        title = QLabel("添加模块/工具")
        title.setObjectName("DialogTitle")
        close_button = QPushButton("×")
        close_button.setObjectName("DialogCloseButton")
        close_button.clicked.connect(self.reject)
        title_layout.addWidget(title)
        title_layout.addStretch(1)
        title_layout.addWidget(close_button)
        root.addWidget(title_bar)

        content = QHBoxLayout()
        content.setContentsMargins(24, 22, 24, 24)
        content.setSpacing(28)
        root.addLayout(content, 1)

        left = QVBoxLayout()
        left.setSpacing(24)
        content.addLayout(left, 1)

        left.addWidget(self._section_title("深度学习功能"))
        deep_grid = QGridLayout()
        deep_grid.setHorizontalSpacing(64)
        deep_grid.setVerticalSpacing(30)
        for index, module in enumerate(DEEP_LEARNING_MODULES):
            deep_grid.addWidget(self._module_button(module), index // 3, index % 3)
        left.addLayout(deep_grid)

        left.addWidget(self._section_title("工具"))
        tool_grid = QGridLayout()
        tool_grid.setHorizontalSpacing(64)
        tool_grid.setVerticalSpacing(30)
        for index, module in enumerate(TOOL_MODULES):
            tool_grid.addWidget(self._module_button(module), 0, index)
        left.addLayout(tool_grid)
        left.addStretch(1)

        content.addWidget(self._preview_panel(), 0)

    def _section_title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("ModuleSectionTitle")
        return label

    def _module_button(self, module: ModuleCard) -> QPushButton:
        button = QPushButton(f"{module.name}    +")
        button.setObjectName("ModuleCard")
        button.setProperty("tone", module.tone)
        button.setToolTip(module.description)
        button.setFixedSize(232, 80)
        button.clicked.connect(lambda _checked=False, name=module.name: self._select_module(name))
        return button

    def _select_module(self, module_name: str) -> None:
        self.moduleSelected.emit(module_name)
        self.accept()

    def _preview_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("ModulePreviewPanel")
        panel.setFixedWidth(380)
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
