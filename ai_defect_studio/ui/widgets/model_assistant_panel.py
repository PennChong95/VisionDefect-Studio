from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.model_export_manager import ModelExportManager
from ai_defect_studio.domain.inference import InferenceConfig
from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.training import TrainConfig
from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.training_service import TrainingService


class ModelAssistantPanel(QWidget):
    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ModelAssistantPanel")
        self.project = project
        self.training_service = TrainingService()
        self.inference_service = InferenceService()
        self.export_manager = ModelExportManager(project)
        self.train_config = self.training_service.load_config(project)
        self.infer_config = self.inference_service.load_config(project)

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(10)

        mode_bar = QHBoxLayout()
        self.train_button = QPushButton("训练")
        self.infer_button = QPushButton("推理")
        self.export_button = QPushButton("\u5bfc\u51fa")
        self.train_button.clicked.connect(self.show_training_page)
        self.infer_button.clicked.connect(self.show_inference_page)
        self.export_button.clicked.connect(self.show_export_page)
        mode_bar.addWidget(self.train_button)
        mode_bar.addWidget(self.infer_button)
        mode_bar.addWidget(self.export_button)
        root.addLayout(mode_bar)

        title = QLabel("模型训练助手")
        title.setObjectName("AssistantTitle")
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)

        reset_button = QPushButton("↺ 还原参数")
        reset_button.setObjectName("ResetParameters")
        reset_button.clicked.connect(self.reset_parameters)
        root.addWidget(reset_button, alignment=Qt.AlignLeft)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("AssistantTabs")
        self.tabs.addTab(self._build_train_page(), "训练参数")
        self.tabs.addTab(self._build_infer_page(), "推理参数")
        self.tabs.addTab(self._build_export_page(), "\u5bfc\u51fa / SDK")
        root.addWidget(self.tabs, 1)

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

    def start_training(self):
        self._read_train_config()
        return self.training_service.start_training(self.project, self.train_config)

    def run_batch_inference(self):
        self._read_infer_config()
        return self.inference_service.run_batch(self.project, self.infer_config)

    def generate_model_package(self):
        return self.export_manager.export_default_package(package_name="model_package_001")

    def _build_train_page(self) -> QWidget:
        page = self._scroll_page()
        content = page.widget()
        layout = content.layout()
        layout.addWidget(self._section_label("基本训练参数"))
        train_form = QFormLayout()
        self.epochs_spin = self._spinbox("TrainEpochs", 1, 10000, self.train_config.epochs)
        self.batch_spin = self._spinbox("TrainBatch", 1, 1024, self.train_config.batch_size)
        self.model_arch_combo = QComboBox()
        self.model_arch_combo.setObjectName("TrainModelArch")
        self.model_arch_combo.addItems(["simple", "complex", "custom"])
        self.model_arch_combo.setCurrentText(self.train_config.model_arch)
        self.image_size_spin = self._spinbox("TrainImageSize", 32, 4096, self.train_config.image_size)
        train_form.addRow("训练轮数", self.epochs_spin)
        train_form.addRow("训练批次", self.batch_spin)
        train_form.addRow("模型架构", self.model_arch_combo)
        train_form.addRow("最大边长", self.image_size_spin)
        layout.addLayout(train_form)

        layout.addWidget(self._section_label("几何增广"))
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
        layout.addLayout(grid)

        start_button = QPushButton("开始训练")
        start_button.setObjectName("StartTraining")
        start_button.clicked.connect(self.start_training)
        layout.addWidget(start_button)
        layout.addStretch(1)
        self._apply_train_config()
        return page

    def _build_infer_page(self) -> QWidget:
        page = self._scroll_page()
        content = page.widget()
        layout = content.layout()
        layout.addWidget(self._section_label("基础推理参数"))
        infer_form = QFormLayout()
        self.infer_mode_combo = QComboBox()
        self.infer_mode_combo.setObjectName("InferMode")
        self.infer_mode_combo.addItems(["quick", "accurate", "custom"])
        self.infer_mode_combo.setCurrentText(self.infer_config.mode)
        self.max_objects_spin = self._spinbox("InferMaxObjects", 1, 10000, self.infer_config.max_objects)
        self.class_filter_checkbox = QCheckBox("按类别过滤")
        self.class_filter_checkbox.setObjectName("InferClassFilter")
        self.iou_spin = self._double_spinbox("InferIouThreshold", 0.0, 1.0, self.infer_config.iou_threshold)
        self.feature_spin = self._double_spinbox("InferFeatureThreshold", 0.0, 1.0, self.infer_config.feature_threshold)
        infer_form.addRow("推理模式", self.infer_mode_combo)
        infer_form.addRow("最大目标数", self.max_objects_spin)
        infer_form.addRow("", self.class_filter_checkbox)
        infer_form.addRow("目标交叠率", self.iou_spin)
        infer_form.addRow("特征阈值", self.feature_spin)
        layout.addLayout(infer_form)

        layout.addWidget(self._section_label("类别过滤"))
        self.filter_table = QTableWidget(2, 4)
        self.filter_table.setObjectName("InferClassFilterTable")
        self.filter_table.setHorizontalHeaderLabels(["启用过滤", "类别名称", "面积下限", "面积上限"])
        for row, class_name in enumerate(["NG", "OK"]):
            enabled = QCheckBox()
            enabled.setChecked(True)
            self.filter_table.setCellWidget(row, 0, enabled)
            self.filter_table.setItem(row, 1, QTableWidgetItem(class_name))
            self.filter_table.setItem(row, 2, QTableWidgetItem("0"))
            self.filter_table.setItem(row, 3, QTableWidgetItem("999999"))
        layout.addWidget(self.filter_table)

        run_button = QPushButton("批量推理")
        run_button.setObjectName("RunBatchInference")
        run_button.clicked.connect(self.run_batch_inference)
        layout.addWidget(run_button)
        layout.addStretch(1)
        self._apply_infer_config()
        return page

    def _build_export_page(self) -> QWidget:
        page = self._scroll_page()
        content = page.widget()
        layout = content.layout()
        layout.addWidget(self._section_label("\u6a21\u578b\u5bfc\u51fa\u4e0e SDK"))

        self.export_status_label = QLabel(str(self.project.root / "exports"))
        self.export_status_label.setObjectName("ExportPackageStatus")
        layout.addWidget(self.export_status_label)

        generate_button = QPushButton("\u751f\u6210\u6a21\u578b\u53d1\u5e03\u5305")
        generate_button.setObjectName("GenerateModelPackage")
        generate_button.clicked.connect(self.generate_model_package)
        layout.addWidget(generate_button)
        layout.addStretch(1)
        return page

    def _scroll_page(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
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
        spinbox = QSpinBox()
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
        spinbox = QDoubleSpinBox()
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
        self.model_arch_combo.setCurrentText(self.train_config.model_arch)
        self.image_size_spin.setValue(self.train_config.image_size)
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
        self.infer_mode_combo.setCurrentText(self.infer_config.mode)
        self.max_objects_spin.setValue(self.infer_config.max_objects)
        self.class_filter_checkbox.setChecked(self.infer_config.class_filter_enabled)
        self.iou_spin.setValue(self.infer_config.iou_threshold)
        self.feature_spin.setValue(self.infer_config.feature_threshold)

    def _read_train_config(self) -> None:
        self.train_config.epochs = self.epochs_spin.value()
        self.train_config.batch_size = self.batch_spin.value()
        self.train_config.model_arch = self.model_arch_combo.currentText()
        self.train_config.image_size = self.image_size_spin.value()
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

    def _read_infer_config(self) -> None:
        self.infer_config.mode = self.infer_mode_combo.currentText()
        self.infer_config.max_objects = self.max_objects_spin.value()
        self.infer_config.class_filter_enabled = self.class_filter_checkbox.isChecked()
        self.infer_config.iou_threshold = self.iou_spin.value()
        self.infer_config.feature_threshold = self.feature_spin.value()
