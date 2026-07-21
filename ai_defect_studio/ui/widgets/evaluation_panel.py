from __future__ import annotations

import json
import sys

from PyQt5.QtCore import QProcess, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.domain.evaluation import EvaluationReport
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.services.evaluation_service import EvaluationService
from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.ui.widgets.design_components import ListPlaceholder, set_button_variant


class EvaluationPanel(QWidget):
    errorSampleSelected = pyqtSignal(str)

    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("EvaluationPanel")
        self.project = project
        self.service = EvaluationService()
        self.module_id: str | None = None
        self.task_type: TaskType | None = project.task_type
        self.worker_process: QProcess | None = None
        self._worker_output_buffer = ""
        self._worker_error_message = ""
        self.metric_table = QTableWidget(0, 2)
        self.metric_table.setObjectName("EvaluationMetricTable")
        self.metric_table.setHorizontalHeaderLabels(["指标", "值"])
        self.matrix_table = QTableWidget(0, 0)
        self.matrix_table.setObjectName("ConfusionMatrixTable")
        self.error_list = QListWidget()
        self.error_list.setObjectName("ErrorSampleList")
        self.error_list.itemDoubleClicked.connect(
            lambda item: self.errorSampleSelected.emit(str(item.data(Qt.UserRole)))
        )
        self.error_empty_state = ListPlaceholder(self.error_list, "暂无错误样本")
        self.report_label = QLabel("尚未评估")
        self.report_label.setObjectName("InlineStatusLabel")
        self.report_label.setProperty("severity", "info")
        self.report_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        title = QLabel("模型评估")
        title.setObjectName("AssistantSection")
        self.run_button = QPushButton("运行评估")
        self.run_button.clicked.connect(self.run_evaluation_safe)
        set_button_variant(self.run_button, "primary")
        declare_icon(self.run_button, "evaluation")

        layout.addWidget(title)
        layout.addWidget(self.run_button)
        layout.addWidget(QLabel("评估指标"))
        layout.addWidget(self.metric_table)
        layout.addWidget(QLabel("混淆矩阵"))
        layout.addWidget(self.matrix_table)
        layout.addWidget(QLabel("错误样本"))
        layout.addWidget(self.error_list)
        layout.addWidget(self.report_label)

    def set_module_context(self, module_id: str | None, task_type: TaskType | None) -> None:
        self.module_id = module_id
        self.task_type = task_type
        self.run_button.setEnabled(task_type is not None)
        if module_id is None:
            self.report_label.setText("尚未添加模块")
        else:
            self.report_label.setText(
                f"当前模块：{task_type.value if task_type is not None else '暂不支持'}  {module_id[:8]}"
            )

    def run_evaluation(self) -> EvaluationReport:
        if self.task_type is None:
            raise RuntimeError("请先添加并选择可评估模块。")
        report = self.service.evaluate_latest_run(
            self.project,
            module_id=self.module_id,
            task_type=self.task_type,
        )
        self.populate(report)
        return report

    def run_evaluation_safe(self) -> None:
        if self.task_type is None or self.module_id is None:
            QMessageBox.warning(self, "评估失败", "请先添加并选择可评估模块。")
            return
        if self.worker_process is not None and self.worker_process.state() != QProcess.NotRunning:
            return
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_worker_output)
        process.finished.connect(self._worker_finished)
        self.worker_process = process
        self._worker_output_buffer = ""
        self._worker_error_message = ""
        self.run_button.setEnabled(False)
        self.run_button.setText("评估中...")
        self.report_label.setText("正在后台运行原生验证...")
        self._set_report_severity("info")
        process.start(
            sys.executable,
            [
                "-m",
                "ai_defect_studio.worker",
                "evaluate",
                "--project",
                str(self.project.root),
                "--module",
                self.module_id,
            ],
        )

    def _read_worker_output(self) -> None:
        if self.worker_process is None:
            return
        output = bytes(self.worker_process.readAllStandardOutput()).decode(
            "utf-8", errors="replace"
        )
        self._worker_output_buffer += output.replace("\r\n", "\n").replace("\r", "\n")
        while "\n" in self._worker_output_buffer:
            line, self._worker_output_buffer = self._worker_output_buffer.split("\n", 1)
            self._handle_worker_line(line)

    def _handle_worker_line(self, line: str) -> None:
        try:
            payload = json.loads(line.strip())
        except (TypeError, ValueError):
            return
        if not isinstance(payload, dict):
            return
        event = str(payload.get("event", ""))
        if event == "progress":
            self.report_label.setText(str(payload.get("message", "正在评估...")))
        elif event == "error":
            self._worker_error_message = str(payload.get("message", "后台评估失败"))

    def _worker_finished(self, exit_code: int, _exit_status) -> None:
        self._read_worker_output()
        if self._worker_output_buffer.strip():
            self._handle_worker_line(self._worker_output_buffer)
        self._worker_output_buffer = ""
        self.run_button.setText("运行评估")
        self.run_button.setEnabled(self.task_type is not None)
        if exit_code == 0:
            report = self.service.latest_report(self.project, module_id=self.module_id)
            if report is not None:
                self.populate(report)
            else:
                self.report_label.setText("评估完成，但未找到评估报告。")
                self._set_report_severity("warning")
        else:
            detail = self._worker_error_message or f"后台进程退出码：{exit_code}"
            self.report_label.setText(f"评估失败：{detail}")
            self._set_report_severity("error")
        self.worker_process = None

    def _set_report_severity(self, severity: str) -> None:
        self.report_label.setProperty("severity", severity)
        self.report_label.style().unpolish(self.report_label)
        self.report_label.style().polish(self.report_label)

    def populate(self, report: EvaluationReport) -> None:
        metrics = [
            ("Precision", report.metrics.precision),
            ("Recall", report.metrics.recall),
            ("F1", report.metrics.f1),
            ("mAP50", report.metrics.map50),
            ("TP", report.metrics.true_positives),
            ("FP", report.metrics.false_positives),
            ("FN", report.metrics.false_negatives),
        ]
        metrics.extend(
            (f"Ultralytics {name}", value)
            for name, value in report.native_metrics.items()
        )
        self.metric_table.setRowCount(len(metrics))
        for row, (name, value) in enumerate(metrics):
            self.metric_table.setItem(row, 0, QTableWidgetItem(str(name)))
            self.metric_table.setItem(row, 1, QTableWidgetItem(str(value)))

        labels = sorted(
            set(report.confusion_matrix.keys())
            | {predicted for values in report.confusion_matrix.values() for predicted in values.keys()}
        )
        self.matrix_table.setRowCount(len(labels))
        self.matrix_table.setColumnCount(len(labels) + 1)
        self.matrix_table.setHorizontalHeaderLabels(["实际/预测", *labels])
        for row, actual in enumerate(labels):
            self.matrix_table.setItem(row, 0, QTableWidgetItem(actual))
            for column, predicted in enumerate(labels, start=1):
                value = report.confusion_matrix.get(actual, {}).get(predicted, 0)
                self.matrix_table.setItem(row, column, QTableWidgetItem(str(value)))

        self.error_list.clear()
        for sample in report.error_samples:
            item = QListWidgetItem(
                f"{sample.kind}  {sample.image_name}  {sample.class_name}  {sample.confidence}"
            )
            item.setData(Qt.UserRole, sample.image_name)
            self.error_list.addItem(item)
        self.error_empty_state.set_empty(self.error_list.count() == 0)
        self.report_label.setText(str(report.report_dir))
        self._set_report_severity("success")
