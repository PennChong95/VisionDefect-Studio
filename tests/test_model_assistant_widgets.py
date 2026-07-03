import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from PyQt5.QtWidgets import QApplication, QCheckBox, QPushButton, QSpinBox, QTabWidget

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
    assert tabs.count() == 3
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
