import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from PyQt5.QtCore import QPoint, QPointF, Qt
from PyQt5.QtGui import QWheelEvent
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTabWidget,
    QStackedWidget,
)
from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.ui.widgets.model_assistant_panel import ModelAssistantPanel


def application() -> QApplication:
    return QApplication.instance() or QApplication([])


def create_project(tmp_path: Path):
    return ProjectService().create_project(tmp_path / "workspace", "AssistantProject", TaskType.DETECT)


def test_model_assistant_panel_has_training_and_inference_tabs(tmp_path: Path) -> None:
    app = application()
    panel = ModelAssistantPanel(create_project(tmp_path))

    tabs = panel.findChild(QTabWidget, "AssistantTabs")

    assert tabs is not None
    assert tabs.tabText(0) == "训练参数"
    assert tabs.tabText(1) == "推理参数"
    assert tabs.count() == 3
    app.processEvents()


def test_training_and_testing_actions_stay_in_visible_primary_bar(tmp_path: Path) -> None:
    app = application()
    panel = ModelAssistantPanel(create_project(tmp_path))
    panel.resize(420, 820)
    panel.show()
    app.processEvents()

    action_stack = panel.findChild(QStackedWidget, "AssistantPrimaryActionStack")
    assert action_stack is not None
    assert panel.tabs.tabBar().isHidden()
    assert panel.start_training_button.text() == "开始训练当前模块"
    assert not panel.tabs.isAncestorOf(panel.start_training_button)
    assert action_stack.currentIndex() == 0

    panel.show_inference_page()

    assert action_stack.currentIndex() == 1
    assert panel.run_inference_button.text() == "测试当前模块测试集"
    assert panel.run_single_inference_button.text() == "测试当前图片"
    assert panel.run_workflow_button.text() == "测试全部流程"
    assert not panel.tabs.isAncestorOf(panel.run_inference_button)
    panel.close()
    app.processEvents()


def test_parameter_controls_ignore_wheel_value_changes(tmp_path: Path) -> None:
    app = application()
    panel = ModelAssistantPanel(create_project(tmp_path))
    epochs = panel.findChild(QSpinBox, "TrainEpochs")
    model_arch = panel.findChild(QComboBox, "TrainModelArch")
    epochs_before = epochs.value()
    model_before = model_arch.currentIndex()

    def wheel_event() -> QWheelEvent:
        return QWheelEvent(
            QPointF(4, 4),
            QPointF(4, 4),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.NoButton,
            Qt.NoModifier,
            Qt.ScrollUpdate,
            False,
        )

    app.sendEvent(epochs, wheel_event())
    app.sendEvent(model_arch, wheel_event())

    assert epochs.value() == epochs_before
    assert model_arch.currentIndex() == model_before
    app.processEvents()


def test_training_parameter_page_uses_screenshot_defaults(tmp_path: Path) -> None:
    app = application()
    panel = ModelAssistantPanel(create_project(tmp_path))

    epochs = panel.findChild(QSpinBox, "TrainEpochs")
    batch = panel.findChild(QSpinBox, "TrainBatch")
    vertical_flip = panel.findChild(QCheckBox, "AugVerticalFlip")
    horizontal_flip = panel.findChild(QCheckBox, "AugHorizontalFlip")

    assert epochs.value() == 800
    assert batch.value() == 4
    assert vertical_flip.isChecked()
    assert horizontal_flip.isChecked()
    app.processEvents()


def test_inference_parameter_page_uses_screenshot_defaults(tmp_path: Path) -> None:
    app = application()
    panel = ModelAssistantPanel(create_project(tmp_path))
    panel.show_inference_page()

    max_objects = panel.findChild(QSpinBox, "InferMaxObjects")
    class_filter = panel.findChild(QCheckBox, "InferClassFilter")

    assert max_objects.value() == 500
    assert not class_filter.isChecked()
    assert panel.tabs.currentIndex() == 1
    app.processEvents()


def test_model_assistant_export_page_creates_release_package(tmp_path: Path) -> None:
    app = application()
    project = create_project(tmp_path)
    (project.root / "models" / "best.pt").write_text("fake-pt\n", encoding="utf-8")
    panel = ModelAssistantPanel(project)
    calls = []

    class FakeExportManager:
        def export_default_package(self, package_name: str = ""):
            calls.append(package_name)

            class Package:
                root = project.root / "exports" / (package_name or "model_package_001")

            return Package()

    panel.export_manager = FakeExportManager()
    panel.show_export_page()

    export_button = panel.findChild(QPushButton, "GenerateModelPackage")
    assert export_button is not None
    package = panel.generate_model_package()

    assert panel.tabs.currentIndex() == 2
    assert calls == ["model_package_001"]
    assert package.root == project.root / "exports" / "model_package_001"
    app.processEvents()


def test_model_assistant_parses_structured_worker_progress(tmp_path: Path) -> None:
    app = application()
    panel = ModelAssistantPanel(create_project(tmp_path))

    panel._handle_worker_line(
        '{"event":"progress","percent":42,"message":"训练轮次 4/10"}'
    )

    assert panel.job_progress.value() == 42
    assert panel.module_status_label.text() == "训练轮次 4/10"
    assert "训练轮次 4/10" in panel.run_log.toPlainText()
    app.processEvents()


def test_model_assistant_exposes_complete_training_configuration(tmp_path: Path) -> None:
    app = application()
    panel = ModelAssistantPanel(create_project(tmp_path))

    panel.findChild(QComboBox, "TrainDevice").setCurrentIndex(1)
    panel.findChild(QCheckBox, "TrainPretrained").setChecked(False)
    panel.findChild(QDoubleSpinBox, "TrainLearningRate").setValue(0.005)
    panel.findChild(QSpinBox, "TrainEarlyStop").setValue(12)
    panel._read_train_config()

    assert panel.train_config.device == "gpu"
    assert not panel.train_config.pretrained
    assert panel.train_config.learning_rate == 0.005
    assert panel.train_config.early_stop_patience == 12
    app.processEvents()


def test_model_assistant_lists_latest_module_model(tmp_path: Path) -> None:
    app = application()
    project = create_project(tmp_path)
    panel = ModelAssistantPanel(project)
    module_id = "module-detect"
    model_path = project.root / "modules" / module_id / "models" / "best.pt"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_bytes(b"model")

    panel.set_module_context(module_id, TaskType.DETECT, None)

    selector = panel.findChild(QComboBox, "InferenceModelSelector")
    assert selector.currentData() == str(model_path)
    assert "最近训练模型" in selector.currentText()
    assert panel.model_path_input.text() == str(model_path)
    app.processEvents()


def test_model_assistant_shows_dataset_preparation_and_test_scope(
    tmp_path: Path,
) -> None:
    app = application()
    project = create_project(tmp_path)
    module_id = "module-detect"
    source = tmp_path / "source" / "test.png"
    source.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 32), "blue").save(source)
    image = ImageBrowserModel(project).import_files([source])[0]
    ModuleDatasetAssignmentService().assign(
        project,
        module_id,
        [image.image_id],
        "test",
    )
    panel = ModelAssistantPanel(project)

    panel.set_module_context(module_id, TaskType.DETECT, None)

    split_button = panel.findChild(QPushButton, "OpenTrainingDatasetSplit")
    summary = panel.findChild(QTableWidget, "DatasetSplitSummary")
    test_scope = panel.findChild(QLabel, "InferenceTestScope")
    assert split_button is not None
    assert summary is not None
    assert test_scope is not None
    assert summary.rowCount() == 4
    assert summary.item(0, 0).text() == "训练池"
    assert summary.item(3, 0).text() == "测试集"
    assert summary.item(3, 1).text() == "1"
    assert "1 张" in test_scope.text()
    app.processEvents()


def test_model_assistant_disables_stale_default_model_but_allows_external_model(
    tmp_path: Path,
) -> None:
    app = application()
    project = create_project(tmp_path)
    panel = ModelAssistantPanel(project)
    module_id = "module-detect"
    model_path = project.root / "modules" / module_id / "models" / "best.pt"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_bytes(b"model")
    ArtifactStateService().mark_model_ready(project, module_id, model_path)
    ArtifactStateService().mark_data_changed(project, module_id, "ROI 已变更")
    source = tmp_path / "source" / "test.png"
    source.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 32), "blue").save(source)
    image = ImageBrowserModel(project).import_files([source])[0]
    ModuleDatasetAssignmentService().assign(
        project,
        module_id,
        [image.image_id],
        "test",
    )

    panel.set_module_context(module_id, TaskType.DETECT, None)

    assert not panel.run_inference_button.isEnabled()
    assert "模型已过期" in panel.module_status_label.text()

    external_model = tmp_path / "external.pt"
    external_model.write_bytes(b"external")
    panel.model_path_input.setText(str(external_model))

    assert panel.run_inference_button.isEnabled()
    assert "模型可用" in panel.module_status_label.text()
    app.processEvents()
