from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ai_defect_studio.domain.dataset import DatasetSplitPreview
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.services.dataset_split_assistant_service import (
    DatasetSplitAssistantService,
)
from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.ui.widgets.design_components import set_button_variant


class DatasetSplitDialog(QDialog):
    assignmentsApplied = pyqtSignal()

    def __init__(
        self,
        project: Project,
        module_id: str,
        task_type: TaskType,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("DatasetSplitDialog")
        self.setWindowTitle("数据划分助手")
        self.resize(760, 600)
        self.setMinimumSize(640, 520)
        self.project = project
        self.module_id = module_id
        self.task_type = task_type
        self.service = DatasetSplitAssistantService()
        self.preview: DatasetSplitPreview | None = None
        self.strategy = "ratio"

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_title_bar())

        content = QVBoxLayout()
        content.setContentsMargins(24, 20, 24, 20)
        content.setSpacing(16)
        root.addLayout(content, 1)

        strategy_row = QHBoxLayout()
        strategy_row.setSpacing(6)
        self.strategy_group = QButtonGroup(self)
        self.strategy_group.setExclusive(True)
        self.strategy_buttons: dict[str, QPushButton] = {}
        for key, label in [
            ("ratio", "按比例"),
            ("count", "按数量"),
            ("balanced", "类间均衡"),
        ]:
            button = QPushButton(label)
            button.setCheckable(True)
            button.setProperty("segment", True)
            button.clicked.connect(
                lambda _checked=False, selected=key: self._set_strategy(selected)
            )
            self.strategy_group.addButton(button)
            self.strategy_buttons[key] = button
            strategy_row.addWidget(button)
        self.strategy_buttons["ratio"].setChecked(True)
        content.addLayout(strategy_row)

        parameter_frame = QFrame()
        parameter_frame.setObjectName("DatasetSplitParameters")
        parameter_form = QFormLayout(parameter_frame)
        parameter_form.setContentsMargins(0, 0, 0, 0)
        self.ratio_spin = QSpinBox()
        self.ratio_spin.setObjectName("DatasetTrainRatio")
        self.ratio_spin.setRange(1, 99)
        self.ratio_spin.setValue(80)
        self.ratio_spin.setSuffix(" %")
        self.count_spin = QSpinBox()
        self.count_spin.setObjectName("DatasetTrainCount")
        self.count_spin.setRange(0, 1000000)
        self.seed_spin = QSpinBox()
        self.seed_spin.setObjectName("DatasetSplitSeed")
        self.seed_spin.setRange(0, 999999)
        self.seed_spin.setValue(42)
        parameter_form.addRow("训练集比例", self.ratio_spin)
        parameter_form.addRow("训练集数量", self.count_spin)
        parameter_form.addRow("随机种子", self.seed_spin)
        content.addWidget(parameter_frame)

        self.summary_frame = QFrame()
        self.summary_frame.setObjectName("DatasetSplitSummary")
        summary_layout = QGridLayout(self.summary_frame)
        summary_layout.setContentsMargins(12, 10, 12, 10)
        summary_layout.setHorizontalSpacing(18)
        self.summary_values: dict[str, QLabel] = {}
        for column, (key, label) in enumerate(
            [
                ("total", "全部图片"),
                ("eligible", "已审核"),
                ("train", "训练集"),
                ("test", "测试集"),
                ("unassigned", "未划分"),
            ]
        ):
            title = QLabel(label)
            title.setProperty("muted", True)
            value = QLabel("0")
            value.setObjectName("DatasetSplitValue")
            value.setAlignment(Qt.AlignCenter)
            summary_layout.addWidget(title, 0, column, Qt.AlignCenter)
            summary_layout.addWidget(value, 1, column)
            summary_layout.setColumnStretch(column, 1)
            self.summary_values[key] = value
        content.addWidget(self.summary_frame)

        class_title = QLabel("类别分布")
        class_title.setObjectName("AssistantSection")
        content.addWidget(class_title)
        self.class_table = QTableWidget(0, 4)
        self.class_table.setObjectName("DatasetClassDistribution")
        self.class_table.setHorizontalHeaderLabels(
            ["标签", "已标注图片", "训练集", "测试集"]
        )
        self.class_table.verticalHeader().hide()
        self.class_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.class_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.class_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch
        )
        for column in range(1, 4):
            self.class_table.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeToContents
            )
        content.addWidget(self.class_table, 1)

        self.status_label = QLabel()
        self.status_label.setObjectName("InlineStatusLabel")
        self.status_label.setWordWrap(True)
        content.addWidget(self.status_label)

        actions = QHBoxLayout()
        actions.addStretch(1)
        refresh_button = QPushButton("重新预览")
        declare_icon(refresh_button, "refresh")
        refresh_button.clicked.connect(self.refresh_preview)
        self.apply_button = QPushButton("应用划分")
        self.apply_button.setObjectName("ApplyDatasetSplit")
        set_button_variant(self.apply_button, "primary")
        declare_icon(self.apply_button, "apply")
        self.apply_button.clicked.connect(self.apply_split)
        cancel_button = QPushButton("取消")
        cancel_button.clicked.connect(self.reject)
        actions.addWidget(refresh_button)
        actions.addWidget(self.apply_button)
        actions.addWidget(cancel_button)
        content.addLayout(actions)

        self.ratio_spin.valueChanged.connect(self.refresh_preview)
        self.count_spin.valueChanged.connect(self.refresh_preview)
        self.seed_spin.valueChanged.connect(self.refresh_preview)
        self._sync_controls()
        self.refresh_preview()

    def _build_title_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("DialogTitleBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(24, 14, 18, 14)
        title = QLabel("数据划分助手")
        title.setObjectName("DialogTitle")
        close_button = QPushButton()
        close_button.setObjectName("DialogCloseButton")
        close_button.setFixedSize(30, 30)
        close_button.setToolTip("关闭")
        declare_icon(close_button, "close")
        close_button.clicked.connect(self.reject)
        layout.addWidget(title)
        layout.addStretch(1)
        layout.addWidget(close_button)
        return bar

    def _set_strategy(self, strategy: str) -> None:
        self.strategy = strategy
        self._sync_controls()
        self.refresh_preview()

    def _sync_controls(self) -> None:
        self.ratio_spin.setEnabled(self.strategy in {"ratio", "balanced"})
        self.count_spin.setEnabled(self.strategy == "count")

    def refresh_preview(self, *_args) -> None:
        try:
            preview = self.service.preview(
                self.project,
                self.module_id,
                self.task_type,
                strategy=self.strategy,
                train_ratio=self.ratio_spin.value(),
                train_count=self.count_spin.value(),
                seed=self.seed_spin.value(),
            )
        except (KeyError, ValueError) as exc:
            self.preview = None
            self.status_label.setText(str(exc))
            self.status_label.setProperty("severity", "error")
            self.apply_button.setEnabled(False)
            return
        self.preview = preview
        if self.strategy != "count":
            self.count_spin.blockSignals(True)
            self.count_spin.setValue(preview.train_count)
            self.count_spin.blockSignals(False)
        values = {
            "total": preview.total_count,
            "eligible": preview.eligible_count,
            "train": preview.train_count,
            "test": preview.test_count,
            "unassigned": preview.unassigned_count,
        }
        for key, value in values.items():
            self.summary_values[key].setText(str(value))
        self.class_table.setRowCount(len(preview.class_distribution))
        for row, (class_name, counts) in enumerate(
            preview.class_distribution.items()
        ):
            for column, value in enumerate(
                [class_name, counts["total"], counts["train"], counts["test"]]
            ):
                item = QTableWidgetItem(str(value))
                if column:
                    item.setTextAlignment(Qt.AlignCenter)
                self.class_table.setItem(row, column, item)
        ready = preview.eligible_count >= 2 and preview.train_count >= 2
        if preview.eligible_count == 0:
            message = "当前模块没有已标注图片，无法生成划分建议。"
        elif preview.eligible_count < 2:
            message = "至少需要 2 张已标注图片才能建立训练集。"
        elif preview.test_count == 0:
            message = "当前已标注图片较少，建议增加图片后再建立独立测试集。"
        else:
            message = "划分预览已更新，应用后仍可在图片列表中手动调整。"
        self.status_label.setText(message)
        self.status_label.setProperty("severity", "success" if ready else "warning")
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        self.apply_button.setEnabled(ready)

    def apply_split(self) -> None:
        if self.preview is None:
            return
        self.service.apply(self.project, self.module_id, self.preview)
        self.assignmentsApplied.emit()
        self.accept()
