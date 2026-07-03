import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from PyQt5.QtWidgets import QApplication, QCheckBox, QSpinBox, QTabWidget

from ai_defect_studio.domain.project import TaskType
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
