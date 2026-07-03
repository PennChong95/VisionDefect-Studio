from __future__ import annotations

from PyQt5.QtWidgets import (
    QLabel,
    QListWidget,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.domain.evaluation import EvaluationReport
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.evaluation_service import EvaluationService


class EvaluationPanel(QWidget):
    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("EvaluationPanel")
        self.project = project
        self.service = EvaluationService()
        self.metric_table = QTableWidget(0, 2)
        self.metric_table.setObjectName("EvaluationMetricTable")
        self.metric_table.setHorizontalHeaderLabels(["指标", "值"])
        self.matrix_table = QTableWidget(0, 0)
        self.matrix_table.setObjectName("ConfusionMatrixTable")
        self.error_list = QListWidget()
        self.error_list.setObjectName("ErrorSampleList")
        self.report_label = QLabel("尚未评估")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        title = QLabel("模型评估")
        title.setObjectName("AssistantSection")
        run_button = QPushButton("运行评估")
        run_button.clicked.connect(self.run_evaluation)

        layout.addWidget(title)
        layout.addWidget(run_button)
        layout.addWidget(QLabel("评估指标"))
        layout.addWidget(self.metric_table)
        layout.addWidget(QLabel("混淆矩阵"))
        layout.addWidget(self.matrix_table)
        layout.addWidget(QLabel("错误样本"))
        layout.addWidget(self.error_list)
        layout.addWidget(self.report_label)

    def run_evaluation(self) -> EvaluationReport:
        report = self.service.evaluate_latest_run(self.project)
        self.populate(report)
        return report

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
            self.error_list.addItem(
                f"{sample.kind}  {sample.image_name}  {sample.class_name}  {sample.confidence}"
            )
        self.report_label.setText(str(report.report_dir))
