from __future__ import annotations

import json
import sys
from pathlib import Path

from PyQt5.QtCore import QProcess, QTimer, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QButtonGroup,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.model_export_manager import ModelExportManager
from ai_defect_studio.domain.inference import ClassFilter, InferenceConfig
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.domain.training import TrainConfig
from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.module_dataset_service import ModuleDatasetService
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.run_state_service import RunStateService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.training_service import TrainingService
from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.ui.dialogs.dataset_split_dialog import DatasetSplitDialog
from ai_defect_studio.ui.widgets.design_components import set_button_variant
from ai_defect_studio.ui.widgets.training_metrics_chart import TrainingMetricsChart


class WheelSafeSpinBox(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class WheelSafeDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class WheelSafeComboBox(QComboBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class ModelAssistantPanel(QWidget):
    jobFinished = pyqtSignal(str, bool)
    datasetAssignmentsChanged = pyqtSignal()

    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ModelAssistantPanel")
        self.project = project
        self.training_service = TrainingService()
        self.inference_service = InferenceService()
        self.export_manager = ModelExportManager(project)
        self.module_id: str | None = None
        self.task_type: TaskType | None = project.task_type
        self.roi: tuple[int, int, int, int] | None = None
        self.current_image: ImageItem | None = None
        self.worker_process: QProcess | None = None
        self._worker_action = ""
        self._worker_module_id: str | None = None
        self._worker_output_buffer = ""
        self._worker_error_message = ""
        self._worker_stop_requested = False
        self.train_config = self.training_service.load_config(project)
        self.infer_config = self.inference_service.load_config(project)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        heading = QHBoxLayout()
        title = QLabel("训练与测试")
        title.setObjectName("AssistantTitle")
        heading.addWidget(title)
        heading.addStretch(1)
        self.reset_button = QPushButton("还原参数")
        self.reset_button.setObjectName("ResetParameters")
        self.reset_button.clicked.connect(self.reset_parameters)
        set_button_variant(self.reset_button, "ghost")
        declare_icon(self.reset_button, "refresh")
        heading.addWidget(self.reset_button)
        root.addLayout(heading)

        self.module_status_label = QLabel("请选择流程模块")
        self.module_status_label.setObjectName("ModuleContextStatus")
        self.module_status_label.setProperty("muted", True)
        self.module_status_label.setWordWrap(True)
        root.addWidget(self.module_status_label)

        mode_bar = QHBoxLayout()
        mode_bar.setSpacing(4)
        self.train_button = QPushButton("训练配置")
        self.train_button.setObjectName("AssistantTrainingMode")
        self.infer_button = QPushButton("模型测试")
        self.infer_button.setObjectName("AssistantInferenceMode")
        self.export_button = QPushButton("模型导出")
        self.export_button.setObjectName("AssistantExportMode")
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        for button, icon_name in [
            (self.train_button, "training"),
            (self.infer_button, "fa5s.play-circle"),
            (self.export_button, "fa5s.file-export"),
        ]:
            button.setCheckable(True)
            button.setProperty("segment", True)
            button.setMinimumHeight(40)
            declare_icon(button, icon_name)
            self.mode_group.addButton(button)
        self.train_button.setChecked(True)
        self.train_button.clicked.connect(self.show_training_page)
        self.infer_button.clicked.connect(self.show_inference_page)
        self.export_button.clicked.connect(self.show_export_page)
        mode_bar.addWidget(self.train_button, 1)
        mode_bar.addWidget(self.infer_button, 1)
        mode_bar.addWidget(self.export_button, 1)
        root.addLayout(mode_bar)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("AssistantTabs")
        self.tabs.addTab(self._build_train_page(), "训练参数")
        self.tabs.addTab(self._build_infer_page(), "推理参数")
        self.tabs.addTab(self._build_export_page(), "导出 / SDK")
        self.tabs.tabBar().hide()
        root.addWidget(self.tabs, 1)
        root.addWidget(self._build_primary_action_stack())
        root.addWidget(self._build_job_monitor())
        self.tabs.currentChanged.connect(self._sync_mode_page)
        self._sync_mode_page(0)

    def show_training_page(self) -> None:
        self.tabs.setCurrentIndex(0)

    def show_inference_page(self) -> None:
        self.tabs.setCurrentIndex(1)

    def show_export_page(self) -> None:
        self.tabs.setCurrentIndex(2)

    def reset_parameters(self) -> None:
        self.train_config = TrainConfig.default()
        self.infer_config = InferenceConfig.default()
        self._apply_train_config()
        self._apply_infer_config()

    def set_module_context(
        self,
        module_id: str | None,
        task_type: TaskType | None,
        roi: tuple[int, int, int, int] | None,
    ) -> None:
        self.module_id = module_id
        self.export_manager.module_id = module_id
        self.export_manager.task_type = task_type
        self.export_manager.roi = roi
        self.task_type = task_type
        self.roi = roi
        supported = module_id is not None and task_type in {
            TaskType.DETECT,
            TaskType.SEGMENT,
            TaskType.CLASSIFY,
        }
        self.start_training_button.setEnabled(supported)
        self.run_inference_button.setEnabled(supported)
        self.run_single_inference_button.setEnabled(supported and self.current_image is not None)
        self.run_workflow_button.setEnabled(supported)
        if not supported:
            self.module_status_label.setText(
                "尚未添加模块。" if module_id is None else "当前模块暂不支持训练。"
            )
            if hasattr(self, "test_scope_label"):
                self.test_scope_label.setText("测试范围：当前模块测试集（0 张）")
            self._refresh_dataset_summary()
            self._refresh_training_metrics()
            return
        self.train_config = self.training_service.load_config(self.project, module_id=module_id)
        self.infer_config = self.inference_service.load_config(self.project, module_id=module_id)
        default_model = self.inference_service.default_model_path(self.project, module_id)
        if not self.infer_config.model_path and default_model.is_file():
            self.infer_config.model_path = str(default_model)
        self.module_status_label.setText(f"当前模块：{task_type.value}  {module_id[:8]}")
        self._apply_train_config()
        self._apply_infer_config()
        self._refresh_model_choices()
        self._populate_filter_table()
        self._refresh_dataset_summary()
        self._refresh_training_metrics()
        self._refresh_artifact_status()

    def set_current_image(self, image: ImageItem | None) -> None:
        self.current_image = image
        self._refresh_artifact_status()

    def start_training(self):
        if self.module_id is None or self.task_type is None:
            raise RuntimeError("请先选择可训练模块。")
        self._read_train_config()
        self.run_log.appendPlainText("正在检查数据并启动真实训练...")
        run = self.training_service.start_training(
            self.project,
            self.train_config,
            module_id=self.module_id,
            task_type=self.task_type,
            roi=self.roi,
        )
        self.run_log.appendPlainText(f"训练完成：{run.run_dir}")
        default_model = self.inference_service.default_model_path(self.project, self.module_id)
        if default_model.is_file():
            self.model_path_input.setText(str(default_model))
        return run

    def run_batch_inference(self):
        if self.module_id is None or self.task_type is None:
            raise RuntimeError("请先选择可推理模块。")
        self._read_infer_config()
        test_image_ids = ModuleDatasetAssignmentService().image_ids(
            self.project,
            self.module_id,
            "test",
        )
        if not test_image_ids:
            raise ValueError("当前模块没有测试集图片，请先在图片列表中选择并加入测试集。")
        self.run_log.appendPlainText("正在对测试集执行批量推理...")
        results = self.inference_service.run_batch(
            self.project,
            self.infer_config,
            module_id=self.module_id,
            task_type=self.task_type,
            roi=self.roi,
            image_ids=test_image_ids,
        )
        self.run_log.appendPlainText(f"测试完成：{len(results)} 张图片")
        return results

    def validate_dataset(self):
        if self.module_id is None or self.task_type is None:
            raise RuntimeError("请先选择可训练模块。")
        self._read_train_config()
        validation = ModuleDatasetService().validate(
            self.project,
            self.module_id,
            self.task_type,
            ratios=(
                float(self.train_config.split_train),
                float(self.train_config.split_val),
                float(self.train_config.split_test),
            ),
        )
        messages = list(validation.errors)
        if validation.ready:
            dataset_path = self.training_service.prepare_dataset_yaml(
                self.project,
                module_id=self.module_id,
                task_type=self.task_type,
                roi=self.roi,
                config=self.train_config,
            )
            messages.append(f"数据检查通过：{dataset_path}")
        messages.extend(validation.warnings)
        self.dataset_status_label.setText("\n".join(messages))
        self.dataset_status_label.setProperty("severity", "success" if validation.ready else "error")
        self.dataset_status_label.style().unpolish(self.dataset_status_label)
        self.dataset_status_label.style().polish(self.dataset_status_label)
        self._refresh_dataset_summary()
        return validation

    def _run_with_dialog(self, callback) -> None:
        try:
            callback()
        except Exception as exc:
            self.run_log.appendPlainText(f"失败：{exc}")
            QMessageBox.warning(self, "运行失败", str(exc))

    def start_training_async(self) -> None:
        if self.module_id is None or self.task_type is None:
            self._run_with_dialog(lambda: (_ for _ in ()).throw(RuntimeError("请先选择可训练模块。")))
            return
        try:
            self._read_train_config()
        except (TypeError, ValueError) as exc:
            self._run_with_dialog(lambda: (_ for _ in ()).throw(exc))
            return
        self.training_service.save_config(
            self.project,
            self.train_config,
            module_id=self.module_id,
        )
        validation = self.validate_dataset()
        if not validation.ready:
            QMessageBox.warning(self, "数据未准备完成", "\n".join(validation.errors))
            return
        self._start_worker("train")

    def run_inference_async(self) -> None:
        if self.module_id is None or self.task_type is None:
            self._run_with_dialog(lambda: (_ for _ in ()).throw(RuntimeError("请先选择可推理模块。")))
            return
        try:
            self._read_infer_config()
            self._require_inference_model()
        except (OSError, TypeError, ValueError) as exc:
            self._run_with_dialog(lambda: (_ for _ in ()).throw(exc))
            return
        self.inference_service.save_config(
            self.project,
            self.infer_config,
            module_id=self.module_id,
        )
        self._start_worker("infer")

    def run_single_inference_async(self) -> None:
        if self.module_id is None or self.task_type is None or self.current_image is None:
            self._run_with_dialog(
                lambda: (_ for _ in ()).throw(RuntimeError("请先选择模块和图片。"))
            )
            return
        try:
            self._read_infer_config()
            self._require_inference_model()
        except (OSError, TypeError, ValueError) as exc:
            self._run_with_dialog(lambda: (_ for _ in ()).throw(exc))
            return
        self.inference_service.save_config(
            self.project,
            self.infer_config,
            module_id=self.module_id,
        )
        self._start_worker("infer-single")

    def run_workflow_async(self) -> None:
        self._start_worker("workflow-infer")

    def _start_worker(self, action: str) -> None:
        if self.worker_process is not None and self.worker_process.state() != QProcess.NotRunning:
            QMessageBox.information(self, "任务运行中", "请等待当前任务结束或先停止任务。")
            return
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_worker_output)
        process.finished.connect(self._worker_finished)
        process.errorOccurred.connect(lambda _error: self.run_log.appendPlainText(process.errorString()))
        self.worker_process = process
        self._worker_action = action
        self._worker_module_id = self.module_id
        self._worker_output_buffer = ""
        self._worker_error_message = ""
        self._worker_stop_requested = False
        self.start_training_button.setEnabled(False)
        self.run_inference_button.setEnabled(False)
        self.run_single_inference_button.setEnabled(False)
        self.run_workflow_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.job_progress.setRange(0, 100)
        self.job_progress.setValue(0)
        self.job_progress.setFormat("%p%")
        action_label = {
            "train": "训练",
            "infer": "模块批量推理",
            "infer-single": "单张推理",
            "workflow-infer": "全部流程推理",
        }[action]
        self.run_log.appendPlainText(f"启动后台{action_label}任务...")
        self.module_status_label.setText(f"正在运行：{action_label}")
        arguments = [
            "-m",
            "ai_defect_studio.worker",
            action,
            "--project",
            str(self.project.root),
        ]
        if action != "workflow-infer":
            arguments.extend(["--module", str(self.module_id)])
        if action == "infer-single" and self.current_image is not None:
            arguments.extend(["--image", self.current_image.image_id])
        process.start(
            sys.executable,
            arguments,
        )

    def stop_worker(self) -> None:
        if self.worker_process is None or self.worker_process.state() == QProcess.NotRunning:
            return
        self._worker_stop_requested = True
        self.run_log.appendPlainText("正在停止任务...")
        self.worker_process.terminate()
        QTimer.singleShot(3000, self._kill_worker_if_running)

    def _kill_worker_if_running(self) -> None:
        if self.worker_process is not None and self.worker_process.state() != QProcess.NotRunning:
            self.worker_process.kill()

    def _read_worker_output(self) -> None:
        if self.worker_process is None:
            return
        output = bytes(self.worker_process.readAllStandardOutput()).decode("utf-8", errors="replace")
        if not output:
            return
        self._worker_output_buffer += output.replace("\r\n", "\n").replace("\r", "\n")
        while "\n" in self._worker_output_buffer:
            line, self._worker_output_buffer = self._worker_output_buffer.split("\n", 1)
            self._handle_worker_line(line)

    def _handle_worker_line(self, line: str) -> None:
        line = line.strip()
        if not line:
            return
        try:
            payload = json.loads(line)
        except ValueError:
            self.run_log.appendPlainText(line)
            return
        if not isinstance(payload, dict) or "event" not in payload:
            self.run_log.appendPlainText(line)
            return
        event = str(payload.get("event"))
        if event == "progress":
            percent = max(0, min(100, int(payload.get("percent", 0))))
            self.job_progress.setValue(percent)
            message = str(payload.get("message", ""))
            if message:
                self.run_log.appendPlainText(message)
                self.module_status_label.setText(message)
            return
        if event == "error":
            self._worker_error_message = str(payload.get("message", "后台任务执行失败"))
            self.run_log.appendPlainText(f"失败：{self._worker_error_message}")
            return
        if event == "completed":
            self.job_progress.setValue(100)
            self.run_log.appendPlainText("后台任务已返回结果。")
            return
        if event == "started":
            return
        self.run_log.appendPlainText(line)

    def _worker_finished(self, exit_code: int, _exit_status) -> None:
        self._read_worker_output()
        if self._worker_output_buffer.strip():
            self._handle_worker_line(self._worker_output_buffer)
        self._worker_output_buffer = ""
        stopped = self._worker_stop_requested
        succeeded = exit_code == 0 and not stopped
        if stopped:
            prefix = {
                "train": "train",
                "infer": "infer",
                "infer-single": "infer",
                "workflow-infer": "workflow_infer",
            }.get(self._worker_action)
            if prefix is not None:
                RunStateService().mark_latest_interrupted(
                    self.project,
                    None if self._worker_action == "workflow-infer" else self._worker_module_id,
                    prefix,
                )
            self.run_log.appendPlainText("任务已停止。")
        elif succeeded:
            self.run_log.appendPlainText("任务完成。")
        else:
            detail = self._worker_error_message or f"退出码：{exit_code}"
            self.run_log.appendPlainText(f"任务失败，{detail}")
        supported = self.task_type in {TaskType.DETECT, TaskType.SEGMENT, TaskType.CLASSIFY}
        self.start_training_button.setEnabled(supported)
        self.run_inference_button.setEnabled(supported)
        self.run_single_inference_button.setEnabled(
            supported and self.current_image is not None
        )
        self.run_workflow_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.job_progress.setRange(0, 100)
        self.job_progress.setValue(100 if succeeded else 0)
        self.job_progress.setFormat("已完成" if succeeded else "已停止" if stopped else "失败")
        if stopped:
            self.module_status_label.setText("任务已停止")
        elif succeeded:
            self.module_status_label.setText("任务已完成")
        else:
            self.module_status_label.setText(self._worker_error_message or f"任务失败，退出码：{exit_code}")
        if self.module_id is not None:
            default_model = self.inference_service.default_model_path(self.project, self.module_id)
            if default_model.is_file():
                self.model_path_input.setText(str(default_model))
                self._refresh_model_choices()
        if self._worker_action == "train":
            self._refresh_training_metrics()
            self._refresh_dataset_summary()
        self._refresh_artifact_status()
        self.jobFinished.emit(self._worker_action, succeeded)
        self.worker_process = None

    def generate_model_package(self):
        return self.export_manager.export_default_package(package_name="model_package_001")

    def _build_train_page(self) -> QWidget:
        page = self._scroll_page()
        content = page.widget()
        layout = content.layout()
        layout.addWidget(self._section_label("数据准备"))
        dataset_actions = QHBoxLayout()
        split_button = QPushButton("数据划分")
        split_button.setObjectName("OpenTrainingDatasetSplit")
        declare_icon(split_button, "module")
        split_button.clicked.connect(self.show_dataset_split_dialog)
        check_button = QPushButton("检查并生成")
        check_button.setObjectName("ValidateDataset")
        declare_icon(check_button, "success")
        check_button.clicked.connect(
            lambda: self._run_with_dialog(self.validate_dataset)
        )
        dataset_actions.addWidget(split_button)
        dataset_actions.addWidget(check_button)
        layout.addLayout(dataset_actions)
        self.dataset_status_label = QLabel("尚未检查数据")
        self.dataset_status_label.setObjectName("InlineStatusLabel")
        self.dataset_status_label.setProperty("severity", "info")
        self.dataset_status_label.setWordWrap(True)
        layout.addWidget(self.dataset_status_label)

        self.dataset_summary_table = QTableWidget(4, 3)
        self.dataset_summary_table.setObjectName("DatasetSplitSummary")
        self.dataset_summary_table.setHorizontalHeaderLabels(
            ["数据集", "图片数", "标注数"]
        )
        self.dataset_summary_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.dataset_summary_table.setMaximumHeight(158)
        layout.addWidget(self.dataset_summary_table)

        layout.addWidget(self._section_label("基本训练参数"))
        train_form = QFormLayout()
        self.epochs_spin = self._spinbox("TrainEpochs", 1, 10000, self.train_config.epochs)
        self.batch_spin = self._spinbox("TrainBatch", 1, 1024, self.train_config.batch_size)
        self.model_arch_combo = WheelSafeComboBox()
        self.model_arch_combo.setObjectName("TrainModelArch")
        self.model_arch_combo.addItem("轻量模型（YOLO11n）", "simple")
        self.model_arch_combo.addItem("标准模型（YOLO11s）", "complex")
        self.model_arch_combo.addItem("自定义轻量模型", "custom")
        self.image_size_spin = self._spinbox("TrainImageSize", 32, 4096, self.train_config.image_size)
        self.workers_spin = self._spinbox("TrainWorkers", 0, 32, self.train_config.workers)
        self.device_combo = WheelSafeComboBox()
        self.device_combo.setObjectName("TrainDevice")
        self.device_combo.addItem("自动选择", "auto")
        self.device_combo.addItem("GPU / CUDA", "gpu")
        self.device_combo.addItem("CPU", "cpu")
        self.pretrained_checkbox = QCheckBox("使用官方预训练权重")
        self.pretrained_checkbox.setObjectName("TrainPretrained")
        self.learning_rate_spin = self._double_spinbox(
            "TrainLearningRate", 0.000001, 1.0, self.train_config.learning_rate, decimals=6
        )
        self.learning_rate_spin.setSingleStep(0.001)
        self.early_stop_spin = self._spinbox(
            "TrainEarlyStop", 0, 10000, self.train_config.early_stop_patience
        )
        self.split_train_spin = self._spinbox("SplitTrain", 1, 98, self.train_config.split_train)
        self.split_val_spin = self._spinbox("SplitVal", 1, 98, self.train_config.split_val)
        self.split_test_spin = self._spinbox("SplitTest", 0, 0, 0)
        self.split_seed_spin = self._spinbox("SplitSeed", 0, 999999, self.train_config.split_seed)
        train_form.addRow("训练轮数", self.epochs_spin)
        train_form.addRow("训练批次", self.batch_spin)
        train_form.addRow("训练模式", self.model_arch_combo)
        train_form.addRow("计算设备", self.device_combo)
        train_form.addRow("", self.pretrained_checkbox)
        train_form.addRow("初始学习率", self.learning_rate_spin)
        train_form.addRow("早停等待轮数", self.early_stop_spin)
        train_form.addRow("最大边长", self.image_size_spin)
        train_form.addRow("数据加载进程", self.workers_spin)
        train_form.addRow("训练子集权重", self.split_train_spin)
        train_form.addRow("验证子集权重", self.split_val_spin)
        train_form.addRow("划分随机种子", self.split_seed_spin)
        layout.addLayout(train_form)

        self.advanced_parameters_toggle = QCheckBox("显示数据增强参数")
        self.advanced_parameters_toggle.setObjectName("ToggleAdvancedTrainingParameters")
        layout.addWidget(self.advanced_parameters_toggle)
        self.advanced_parameters_panel = QFrame()
        self.advanced_parameters_panel.setObjectName("TrainingAdvancedParameters")
        advanced_layout = QVBoxLayout(self.advanced_parameters_panel)
        advanced_layout.setContentsMargins(0, 4, 0, 4)
        advanced_layout.setSpacing(8)
        advanced_layout.addWidget(self._section_label("数据变换"))
        advanced_layout.addWidget(QLabel("几何增广"))
        self.vertical_flip = QCheckBox("垂直翻转")
        self.vertical_flip.setObjectName("AugVerticalFlip")
        self.horizontal_flip = QCheckBox("水平翻转")
        self.horizontal_flip.setObjectName("AugHorizontalFlip")
        self.vertical_rotate = QCheckBox("垂直旋转")
        self.center_rotate = QCheckBox("中心对称旋转")
        self.light_rotate = QCheckBox("轻微旋转")
        self.rotate_min = self._double_spinbox("AugRotateMin", -180.0, 180.0, self.train_config.augmentation.rotate_angle_min)
        self.rotate_max = self._double_spinbox("AugRotateMax", -180.0, 180.0, self.train_config.augmentation.rotate_angle_max)
        self.rotate_interval = self._spinbox("AugRotateInterval", 1, 360, self.train_config.augmentation.rotate_interval)
        self.translate = QCheckBox("平移")
        self.translate_x = self._double_spinbox("AugTranslateX", 0.0, 1.0, self.train_config.augmentation.translate_x, decimals=3)
        self.translate_y = self._double_spinbox("AugTranslateY", 0.0, 1.0, self.train_config.augmentation.translate_y, decimals=3)
        self.scale = QCheckBox("缩放")
        self.scale_min = self._double_spinbox("AugScaleMin", 0.1, 10.0, self.train_config.augmentation.scale_min)
        self.scale_max = self._double_spinbox("AugScaleMax", 0.1, 10.0, self.train_config.augmentation.scale_max)
        self.brightness = QCheckBox("光照强度")
        self.contrast = QCheckBox("对比度")
        self.brightness_min = self._double_spinbox("AugBrightnessMin", 0.1, 10.0, self.train_config.augmentation.brightness_min)
        self.brightness_max = self._double_spinbox("AugBrightnessMax", 0.1, 10.0, self.train_config.augmentation.brightness_max)
        self.contrast_min = self._double_spinbox("AugContrastMin", 0.1, 10.0, self.train_config.augmentation.contrast_min)
        self.contrast_max = self._double_spinbox("AugContrastMax", 0.1, 10.0, self.train_config.augmentation.contrast_max)

        grid = QGridLayout()
        for row, widget in enumerate(
            [
                self.vertical_flip,
                self.horizontal_flip,
                self.vertical_rotate,
                self.center_rotate,
                self.light_rotate,
                self.translate,
                self.scale,
                self.brightness,
                self.contrast,
            ]
        ):
            grid.addWidget(widget, row, 0)
        grid.addWidget(QLabel("角度范围"), 4, 1)
        grid.addWidget(self.rotate_min, 4, 2)
        grid.addWidget(QLabel("~"), 4, 3)
        grid.addWidget(self.rotate_max, 4, 4)
        grid.addWidget(QLabel("转动间隔"), 5, 1)
        grid.addWidget(self.rotate_interval, 5, 2, 1, 3)
        grid.addWidget(QLabel("水平移动"), 6, 1)
        grid.addWidget(self.translate_x, 6, 2, 1, 3)
        grid.addWidget(QLabel("垂直移动"), 7, 1)
        grid.addWidget(self.translate_y, 7, 2, 1, 3)
        grid.addWidget(QLabel("缩放比例范围"), 8, 1)
        grid.addWidget(self.scale_min, 8, 2)
        grid.addWidget(QLabel("~"), 8, 3)
        grid.addWidget(self.scale_max, 8, 4)
        advanced_layout.addLayout(grid)
        self.advanced_parameters_panel.setVisible(False)
        self.advanced_parameters_toggle.toggled.connect(
            self.advanced_parameters_panel.setVisible
        )
        layout.addWidget(self.advanced_parameters_panel)

        layout.addWidget(self._section_label("训练指标"))
        self.metrics_chart = TrainingMetricsChart()
        layout.addWidget(self.metrics_chart)

        layout.addStretch(1)
        self._apply_train_config()
        return page

    def _build_infer_page(self) -> QWidget:
        page = self._scroll_page()
        content = page.widget()
        layout = content.layout()
        self.test_scope_label = QLabel("测试范围：当前模块测试集（0 张）")
        self.test_scope_label.setObjectName("InferenceTestScope")
        self.test_scope_label.setProperty("muted", True)
        layout.addWidget(self.test_scope_label)
        layout.addWidget(self._section_label("基础推理参数"))
        infer_form = QFormLayout()
        self.infer_mode_combo = WheelSafeComboBox()
        self.infer_mode_combo.setObjectName("InferMode")
        self.infer_mode_combo.addItem("快速", "quick")
        self.infer_mode_combo.addItem("精确", "accurate")
        self.infer_mode_combo.addItem("自定义", "custom")
        self.max_objects_spin = self._spinbox("InferMaxObjects", 1, 10000, self.infer_config.max_objects)
        self.infer_device_combo = WheelSafeComboBox()
        self.infer_device_combo.setObjectName("InferDevice")
        self.infer_device_combo.addItem("自动选择", "auto")
        self.infer_device_combo.addItem("GPU / CUDA", "gpu")
        self.infer_device_combo.addItem("CPU", "cpu")
        self.infer_input_size_spin = self._spinbox(
            "InferInputSize", 32, 4096, self.infer_config.input_size
        )
        self.class_filter_checkbox = QCheckBox("按类别过滤")
        self.class_filter_checkbox.setObjectName("InferClassFilter")
        self.iou_spin = self._double_spinbox("InferIouThreshold", 0.0, 1.0, self.infer_config.iou_threshold)
        self.feature_spin = self._double_spinbox("InferFeatureThreshold", 0.0, 1.0, self.infer_config.feature_threshold)
        infer_form.addRow("推理模式", self.infer_mode_combo)
        self.model_selector_combo = WheelSafeComboBox()
        self.model_selector_combo.setObjectName("InferenceModelSelector")
        self.model_selector_combo.currentIndexChanged.connect(self._model_choice_changed)
        infer_form.addRow("可用模型", self.model_selector_combo)
        self.model_path_input = QLineEdit(self.infer_config.model_path)
        self.model_path_input.setObjectName("InferModelPath")
        self.model_path_input.setPlaceholderText("默认使用当前模块 models/best.pt")
        self.model_path_input.textChanged.connect(self._refresh_artifact_status)
        model_path_row = QWidget()
        model_path_layout = QHBoxLayout(model_path_row)
        model_path_layout.setContentsMargins(0, 0, 0, 0)
        model_path_layout.addWidget(self.model_path_input, 1)
        browse_model_button = QPushButton("选择")
        browse_model_button.setObjectName("SelectInferenceModel")
        declare_icon(browse_model_button, "project")
        browse_model_button.clicked.connect(self.select_inference_model)
        model_path_layout.addWidget(browse_model_button)
        infer_form.addRow("模型路径", model_path_row)
        infer_form.addRow("计算设备", self.infer_device_combo)
        infer_form.addRow("输入尺寸", self.infer_input_size_spin)
        infer_form.addRow("最大目标数", self.max_objects_spin)
        infer_form.addRow("", self.class_filter_checkbox)
        infer_form.addRow("目标交叠率", self.iou_spin)
        infer_form.addRow("特征阈值", self.feature_spin)
        layout.addLayout(infer_form)

        layout.addWidget(self._section_label("类别过滤"))
        self.filter_table = QTableWidget(0, 4)
        self.filter_table.setObjectName("InferClassFilterTable")
        self.filter_table.setHorizontalHeaderLabels(["启用过滤", "类别名称", "面积下限", "面积上限"])
        self.class_filter_checkbox.toggled.connect(self.filter_table.setEnabled)
        self._populate_filter_table()
        layout.addWidget(self.filter_table)

        layout.addStretch(1)
        self._apply_infer_config()
        return page

    def _build_primary_action_stack(self) -> QStackedWidget:
        self.primary_action_stack = QStackedWidget()
        self.primary_action_stack.setObjectName("AssistantPrimaryActionStack")
        self.primary_action_stack.setMinimumHeight(96)
        self.primary_action_stack.setMaximumHeight(108)

        training_bar = QFrame()
        training_bar.setObjectName("AssistantPrimaryActionBar")
        training_layout = QVBoxLayout(training_bar)
        training_layout.setContentsMargins(8, 7, 8, 7)
        training_layout.setSpacing(5)
        training_hint = QLabel("自动检查数据后启动当前模块训练")
        training_hint.setProperty("muted", True)
        training_layout.addWidget(training_hint)
        self.start_training_button = QPushButton("开始训练当前模块")
        self.start_training_button.setObjectName("StartTraining")
        self.start_training_button.setMinimumHeight(42)
        set_button_variant(self.start_training_button, "primary")
        declare_icon(self.start_training_button, "training")
        self.start_training_button.setProperty("iconOnPrimary", True)
        self.start_training_button.clicked.connect(self.start_training_async)
        training_layout.addWidget(self.start_training_button)
        self.primary_action_stack.addWidget(training_bar)

        inference_bar = QFrame()
        inference_bar.setObjectName("AssistantPrimaryActionBar")
        inference_layout = QVBoxLayout(inference_bar)
        inference_layout.setContentsMargins(8, 7, 8, 7)
        inference_layout.setSpacing(5)
        self.run_inference_button = QPushButton("测试当前模块测试集")
        self.run_inference_button.setObjectName("RunBatchInference")
        self.run_inference_button.setMinimumHeight(40)
        set_button_variant(self.run_inference_button, "primary")
        declare_icon(self.run_inference_button, "fa5s.images")
        self.run_inference_button.clicked.connect(self.run_inference_async)
        inference_layout.addWidget(self.run_inference_button)
        secondary_actions = QHBoxLayout()
        secondary_actions.setSpacing(6)
        self.run_single_inference_button = QPushButton("测试当前图片")
        self.run_single_inference_button.setObjectName("RunSingleInference")
        self.run_single_inference_button.setEnabled(False)
        declare_icon(self.run_single_inference_button, "image")
        self.run_single_inference_button.clicked.connect(self.run_single_inference_async)
        secondary_actions.addWidget(self.run_single_inference_button)
        self.run_workflow_button = QPushButton("测试全部流程")
        self.run_workflow_button.setObjectName("RunWorkflowInference")
        declare_icon(self.run_workflow_button, "module")
        self.run_workflow_button.clicked.connect(self.run_workflow_async)
        secondary_actions.addWidget(self.run_workflow_button)
        inference_layout.addLayout(secondary_actions)
        self.primary_action_stack.addWidget(inference_bar)

        export_bar = QFrame()
        export_bar.setObjectName("AssistantPrimaryActionBar")
        export_layout = QVBoxLayout(export_bar)
        export_layout.setContentsMargins(8, 7, 8, 7)
        export_layout.setSpacing(5)
        export_hint = QLabel("导出当前模块最近一次可用模型")
        export_hint.setProperty("muted", True)
        export_layout.addWidget(export_hint)
        self.generate_model_button = QPushButton("生成模型发布包")
        self.generate_model_button.setObjectName("GenerateModelPackage")
        self.generate_model_button.setMinimumHeight(42)
        set_button_variant(self.generate_model_button, "primary")
        declare_icon(self.generate_model_button, "fa5s.file-archive")
        self.generate_model_button.clicked.connect(self.generate_model_package)
        export_layout.addWidget(self.generate_model_button)
        self.primary_action_stack.addWidget(export_bar)
        return self.primary_action_stack

    def _sync_mode_page(self, index: int) -> None:
        index = max(0, min(int(index), 2))
        for button_index, button in enumerate(
            [self.train_button, self.infer_button, self.export_button]
        ):
            button.setChecked(button_index == index)
        if hasattr(self, "primary_action_stack"):
            self.primary_action_stack.setCurrentIndex(index)

    def _build_job_monitor(self) -> QWidget:
        monitor = QWidget()
        monitor.setObjectName("ModelJobMonitor")
        layout = QVBoxLayout(monitor)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        header = QHBoxLayout()
        title = QLabel("任务运行状态")
        title.setObjectName("AssistantSection")
        header.addWidget(title)
        header.addStretch(1)
        clear_log_button = QPushButton("清空日志")
        set_button_variant(clear_log_button, "ghost")
        clear_log_button.clicked.connect(lambda: self.run_log.clear())
        header.addWidget(clear_log_button)
        self.stop_button = QPushButton("停止任务")
        self.stop_button.setObjectName("StopModelJob")
        set_button_variant(self.stop_button, "danger")
        declare_icon(self.stop_button, "fa5s.stop-circle")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_worker)
        header.addWidget(self.stop_button)
        layout.addLayout(header)
        self.job_progress = QProgressBar()
        self.job_progress.setObjectName("ModelJobProgress")
        self.job_progress.setRange(0, 100)
        self.job_progress.setValue(0)
        self.job_progress.setTextVisible(False)
        layout.addWidget(self.job_progress)
        self.run_log = QPlainTextEdit()
        self.run_log.setObjectName("ModelRunLog")
        self.run_log.setReadOnly(True)
        self.run_log.setMaximumBlockCount(1000)
        self.run_log.setMaximumHeight(120)
        self.run_log.setPlaceholderText("训练和推理日志将在这里实时显示")
        layout.addWidget(self.run_log)
        return monitor

    def select_inference_model(self) -> None:
        initial = Path(self.model_path_input.text()).parent if self.model_path_input.text() else self.project.root
        selected, _filter = QFileDialog.getOpenFileName(
            self,
            "选择推理模型",
            str(initial),
            "模型文件 (*.pt *.onnx);;所有文件 (*)",
        )
        if selected:
            self.model_path_input.setText(selected)
            self._refresh_model_choices()

    def _refresh_model_choices(self) -> None:
        if not hasattr(self, "model_selector_combo"):
            return
        selected_path = self.model_path_input.text().strip()
        paths: list[Path] = []
        if self.module_id is not None:
            models_root = self.project.root / "modules" / self.module_id / "models"
            paths.extend(sorted(models_root.glob("*.pt"), reverse=True))
            paths.extend(sorted(models_root.glob("*.onnx"), reverse=True))
        if selected_path:
            selected = Path(selected_path)
            if selected not in paths:
                paths.insert(0, selected)
        self.model_selector_combo.blockSignals(True)
        self.model_selector_combo.clear()
        if not paths:
            self.model_selector_combo.addItem("暂无可用模型", "")
        else:
            for path in paths:
                label = "最近训练模型（best.pt）" if path.name == "best.pt" else path.name
                self.model_selector_combo.addItem(label, str(path))
            selected_index = self.model_selector_combo.findData(selected_path)
            self.model_selector_combo.setCurrentIndex(max(0, selected_index))
        self.model_selector_combo.blockSignals(False)

    def _model_choice_changed(self, index: int) -> None:
        path = str(self.model_selector_combo.itemData(index) or "")
        if path:
            self.model_path_input.setText(path)
        self._refresh_artifact_status()

    def _require_inference_model(self) -> Path:
        model_path = (
            Path(self.infer_config.model_path)
            if self.infer_config.model_path
            else self.inference_service.default_model_path(self.project, self.module_id)
        )
        if not model_path.is_file():
            raise FileNotFoundError(f"未找到可用模型：{model_path}")
        self.inference_service.ensure_model_usable(
            self.project,
            self.module_id,
            model_path,
        )
        return model_path

    def _refresh_artifact_status(self) -> None:
        if not hasattr(self, "run_inference_button"):
            return
        supported = self.module_id is not None and self.task_type in {
            TaskType.DETECT,
            TaskType.SEGMENT,
            TaskType.CLASSIFY,
        }
        if not supported:
            self.run_inference_button.setEnabled(False)
            self.run_single_inference_button.setEnabled(False)
            return
        state = ArtifactStateService().load(self.project, self.module_id)
        default_model = self.inference_service.default_model_path(
            self.project, self.module_id
        )
        selected_text = (
            self.model_path_input.text().strip()
            if hasattr(self, "model_path_input")
            else ""
        )
        selected = Path(selected_text) if selected_text else default_model
        using_default = selected.resolve() == default_model.resolve()
        stale = using_default and state.get("model_status") == "stale"
        model_ready = selected.is_file() and not stale
        test_image_ids = ModuleDatasetAssignmentService().image_ids(
            self.project,
            self.module_id,
            "test",
        )
        test_image_count = len(test_image_ids)
        has_test_images = bool(test_image_ids)
        if hasattr(self, "test_scope_label"):
            self.test_scope_label.setText(
                f"测试范围：当前模块测试集（{test_image_count} 张）"
            )
        self.run_inference_button.setEnabled(model_ready and has_test_images)
        self.run_inference_button.setToolTip(
            "对当前模块测试集执行批量推理"
            if has_test_images
            else "请先在图片列表中选择图片并加入测试集"
        )
        self.run_single_inference_button.setEnabled(
            model_ready and self.current_image is not None
        )
        if stale:
            reason = str(state.get("stale_reason", "训练数据已变化"))
            self.module_status_label.setText(f"模型已过期：{reason}。请重新训练或选择其他模型。")
            if hasattr(self, "dataset_status_label"):
                self.dataset_status_label.setText(
                    f"训练数据已变化：{reason}\n需要重新检查数据并训练模型。"
                )
                self.dataset_status_label.setProperty("severity", "warning")
                self.dataset_status_label.style().unpolish(self.dataset_status_label)
                self.dataset_status_label.style().polish(self.dataset_status_label)
        elif not selected.is_file():
            self.module_status_label.setText(
                f"当前模块：{self.task_type.value}  {self.module_id[:8]}，尚无可用模型"
            )
        elif not has_test_images:
            self.module_status_label.setText(
                f"当前模块：{self.task_type.value}  {self.module_id[:8]}，模型可用，测试集为空"
            )
        else:
            self.module_status_label.setText(
                f"当前模块：{self.task_type.value}  {self.module_id[:8]}，模型可用"
            )

    def refresh_dataset_state(self) -> None:
        self._refresh_dataset_summary()
        self._refresh_artifact_status()

    def show_dataset_split_dialog(self) -> None:
        if self.module_id is None or self.task_type not in {
            TaskType.DETECT,
            TaskType.SEGMENT,
            TaskType.CLASSIFY,
        }:
            QMessageBox.information(self, "数据划分", "请先选择可训练模块。")
            return
        dialog = DatasetSplitDialog(
            self.project,
            self.module_id,
            self.task_type,
            self,
        )
        dialog.assignmentsApplied.connect(self._dataset_assignments_applied)
        dialog.exec_()

    def _dataset_assignments_applied(self) -> None:
        self.refresh_dataset_state()
        self.datasetAssignmentsChanged.emit()

    def _refresh_dataset_summary(self) -> None:
        if not hasattr(self, "dataset_summary_table"):
            return
        counts = {"train": 0, "val": 0, "test": 0}
        annotation_counts = {"train": 0, "val": 0, "test": 0}
        selection_counts = {"train": 0, "test": 0}
        dataset_ready = False
        if self.module_id is not None:
            selection_counts.update(
                ModuleDatasetAssignmentService().counts(
                    self.project,
                    self.module_id,
                )
            )
            dataset_ready = (
                ArtifactStateService().load(self.project, self.module_id).get(
                    "dataset_status"
                )
                == "ready"
            )
            manifest_path = (
                self.project.root
                / "modules"
                / self.module_id
                / "dataset"
                / "manifest.json"
            )
            if dataset_ready and manifest_path.is_file():
                try:
                    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
                    counts.update(payload.get("split_counts", {}))
                    annotation_counts.update(payload.get("split_annotation_counts", {}))
                except (OSError, ValueError):
                    pass
        rows = [
            (
                "训练池",
                selection_counts["train"],
                (
                    annotation_counts["train"] + annotation_counts["val"]
                    if dataset_ready
                    else "-"
                ),
            ),
            (
                "训练子集",
                counts["train"] if dataset_ready else "-",
                annotation_counts["train"] if dataset_ready else "-",
            ),
            (
                "验证子集",
                counts["val"] if dataset_ready else "-",
                annotation_counts["val"] if dataset_ready else "-",
            ),
            (
                "测试集",
                selection_counts["test"],
                annotation_counts["test"] if dataset_ready else "-",
            ),
        ]
        for row, (label, image_count, annotation_count) in enumerate(rows):
            self.dataset_summary_table.setItem(row, 0, QTableWidgetItem(label))
            self.dataset_summary_table.setItem(
                row, 1, QTableWidgetItem(str(image_count))
            )
            self.dataset_summary_table.setItem(
                row, 2, QTableWidgetItem(str(annotation_count))
            )

    def _refresh_training_metrics(self) -> None:
        if not hasattr(self, "metrics_chart"):
            return
        results_path: Path | None = None
        if self.module_id is not None:
            runs_root = self.project.root / "modules" / self.module_id / "runs"
            candidates = sorted(runs_root.glob("train_*/results.csv"), reverse=True)
            if not candidates:
                candidates = sorted(runs_root.glob("train_*/*/results.csv"), reverse=True)
            results_path = candidates[0] if candidates else None
        self.metrics_chart.load_results(results_path)

    def _build_export_page(self) -> QWidget:
        page = self._scroll_page()
        content = page.widget()
        layout = content.layout()
        layout.addWidget(self._section_label("模型导出与 SDK"))

        self.export_status_label = QLabel(str(self.project.root / "exports"))
        self.export_status_label.setObjectName("ExportPackageStatus")
        layout.addWidget(self.export_status_label)

        layout.addStretch(1)
        return page

    def _scroll_page(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setObjectName("AssistantParameterScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("AssistantPage")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        scroll.setWidget(content)
        return scroll

    def _section_label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("AssistantSection")
        return label

    def _spinbox(self, object_name: str, minimum: int, maximum: int, value: int) -> QSpinBox:
        spinbox = WheelSafeSpinBox()
        spinbox.setObjectName(object_name)
        spinbox.setRange(minimum, maximum)
        spinbox.setValue(value)
        return spinbox

    def _double_spinbox(
        self,
        object_name: str,
        minimum: float,
        maximum: float,
        value: float,
        decimals: int = 2,
    ) -> QDoubleSpinBox:
        spinbox = WheelSafeDoubleSpinBox()
        spinbox.setObjectName(object_name)
        spinbox.setDecimals(decimals)
        spinbox.setRange(minimum, maximum)
        spinbox.setValue(value)
        spinbox.setSingleStep(0.01)
        return spinbox

    def _apply_train_config(self) -> None:
        aug = self.train_config.augmentation
        self.epochs_spin.setValue(self.train_config.epochs)
        self.batch_spin.setValue(self.train_config.batch_size)
        model_index = self.model_arch_combo.findData(self.train_config.model_arch)
        self.model_arch_combo.setCurrentIndex(max(0, model_index))
        device_index = self.device_combo.findData(self.train_config.device)
        self.device_combo.setCurrentIndex(max(0, device_index))
        self.pretrained_checkbox.setChecked(self.train_config.pretrained)
        self.learning_rate_spin.setValue(self.train_config.learning_rate)
        self.early_stop_spin.setValue(self.train_config.early_stop_patience)
        self.image_size_spin.setValue(self.train_config.image_size)
        self.workers_spin.setValue(self.train_config.workers)
        self.split_train_spin.setValue(self.train_config.split_train)
        self.split_val_spin.setValue(self.train_config.split_val)
        self.split_test_spin.setValue(self.train_config.split_test)
        self.split_seed_spin.setValue(self.train_config.split_seed)
        self.vertical_flip.setChecked(aug.vertical_flip)
        self.horizontal_flip.setChecked(aug.horizontal_flip)
        self.vertical_rotate.setChecked(aug.vertical_rotate)
        self.center_rotate.setChecked(aug.center_symmetric_rotate)
        self.light_rotate.setChecked(aug.light_rotate)
        self.translate.setChecked(aug.translate)
        self.scale.setChecked(aug.scale)
        self.brightness.setChecked(aug.brightness)
        self.contrast.setChecked(aug.contrast)

    def _apply_infer_config(self) -> None:
        mode_index = self.infer_mode_combo.findData(self.infer_config.mode)
        self.infer_mode_combo.setCurrentIndex(max(0, mode_index))
        device_index = self.infer_device_combo.findData(self.infer_config.device)
        self.infer_device_combo.setCurrentIndex(max(0, device_index))
        self.infer_input_size_spin.setValue(self.infer_config.input_size)
        self.max_objects_spin.setValue(self.infer_config.max_objects)
        self.class_filter_checkbox.setChecked(self.infer_config.class_filter_enabled)
        self.iou_spin.setValue(self.infer_config.iou_threshold)
        self.feature_spin.setValue(self.infer_config.feature_threshold)
        self.model_path_input.setText(self.infer_config.model_path)
        self.filter_table.setEnabled(self.infer_config.class_filter_enabled)

    def _read_train_config(self) -> None:
        self.train_config.epochs = self.epochs_spin.value()
        self.train_config.batch_size = self.batch_spin.value()
        self.train_config.model_arch = str(self.model_arch_combo.currentData())
        self.train_config.device = str(self.device_combo.currentData())
        self.train_config.pretrained = self.pretrained_checkbox.isChecked()
        self.train_config.learning_rate = self.learning_rate_spin.value()
        self.train_config.early_stop_patience = self.early_stop_spin.value()
        self.train_config.image_size = self.image_size_spin.value()
        self.train_config.workers = self.workers_spin.value()
        self.train_config.split_train = self.split_train_spin.value()
        self.train_config.split_val = self.split_val_spin.value()
        self.train_config.split_test = self.split_test_spin.value()
        self.train_config.split_seed = self.split_seed_spin.value()
        if self.train_config.split_train + self.train_config.split_val + self.train_config.split_test <= 0:
            raise ValueError("数据集划分比例之和必须大于 0。")
        aug = self.train_config.augmentation
        aug.vertical_flip = self.vertical_flip.isChecked()
        aug.horizontal_flip = self.horizontal_flip.isChecked()
        aug.vertical_rotate = self.vertical_rotate.isChecked()
        aug.center_symmetric_rotate = self.center_rotate.isChecked()
        aug.light_rotate = self.light_rotate.isChecked()
        aug.translate = self.translate.isChecked()
        aug.scale = self.scale.isChecked()
        aug.brightness = self.brightness.isChecked()
        aug.contrast = self.contrast.isChecked()
        aug.rotate_angle_min = self.rotate_min.value()
        aug.rotate_angle_max = self.rotate_max.value()
        aug.rotate_interval = self.rotate_interval.value()
        aug.translate_x = self.translate_x.value()
        aug.translate_y = self.translate_y.value()
        aug.scale_min = self.scale_min.value()
        aug.scale_max = self.scale_max.value()
        aug.brightness_min = self.brightness_min.value()
        aug.brightness_max = self.brightness_max.value()
        aug.contrast_min = self.contrast_min.value()
        aug.contrast_max = self.contrast_max.value()

    def _read_infer_config(self) -> None:
        self.infer_config.mode = str(self.infer_mode_combo.currentData())
        self.infer_config.device = str(self.infer_device_combo.currentData())
        self.infer_config.input_size = self.infer_input_size_spin.value()
        self.infer_config.max_objects = self.max_objects_spin.value()
        self.infer_config.class_filter_enabled = self.class_filter_checkbox.isChecked()
        self.infer_config.iou_threshold = self.iou_spin.value()
        self.infer_config.feature_threshold = self.feature_spin.value()
        self.infer_config.model_path = self.model_path_input.text().strip()
        filters: dict[str, ClassFilter] = {}
        for row in range(self.filter_table.rowCount()):
            enabled_widget = self.filter_table.cellWidget(row, 0)
            class_name_item = self.filter_table.item(row, 1)
            minimum_item = self.filter_table.item(row, 2)
            maximum_item = self.filter_table.item(row, 3)
            if class_name_item is None:
                continue
            try:
                minimum = int(minimum_item.text()) if minimum_item is not None else 0
                maximum = int(maximum_item.text()) if maximum_item is not None else 999999
            except ValueError as exc:
                raise ValueError(f"类别 {class_name_item.text()} 的面积范围必须是整数。") from exc
            if minimum < 0 or maximum < minimum:
                raise ValueError(f"类别 {class_name_item.text()} 的面积范围无效。")
            filters[class_name_item.text()] = ClassFilter(
                enabled=enabled_widget.isChecked() if isinstance(enabled_widget, QCheckBox) else True,
                min_area=minimum,
                max_area=maximum,
            )
        self.infer_config.class_filters = filters

    def _populate_filter_table(self) -> None:
        if not hasattr(self, "filter_table"):
            return
        tags = TagService().list_tags(self.project, module_id=self.module_id)
        self.filter_table.setRowCount(len(tags))
        for row, tag in enumerate(tags):
            saved = (self.infer_config.class_filters or {}).get(tag.name, ClassFilter())
            enabled = QCheckBox()
            enabled.setChecked(saved.enabled)
            self.filter_table.setCellWidget(row, 0, enabled)
            self.filter_table.setItem(row, 1, QTableWidgetItem(tag.name))
            self.filter_table.setItem(row, 2, QTableWidgetItem(str(saved.min_area)))
            self.filter_table.setItem(row, 3, QTableWidgetItem(str(saved.max_area)))
