from pathlib import Path

from ai_defect_studio.app.model_export_manager import ModelExportManager
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService


def test_model_export_manager_exports_default_best_model(tmp_path: Path) -> None:
    project = ProjectService().create_project(tmp_path / "workspace", "ExportManagerProject", TaskType.DETECT)
    model_path = project.root / "models" / "best.pt"
    model_path.write_text("fake-pt\n", encoding="utf-8")
    calls = []

    class FakeExportService:
        def create_release_package(self, received_project, config):
            calls.append((received_project, config))

            class Package:
                root = project.root / "exports" / config.package_name

            return Package()

    package = ModelExportManager(project, export_service=FakeExportService()).export_default_package(
        package_name="manager_package",
    )

    assert package.root == project.root / "exports" / "manager_package"
    assert calls[0][0] == project
    assert calls[0][1].model_path == model_path
    assert calls[0][1].package_name == "manager_package"
