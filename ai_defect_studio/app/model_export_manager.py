from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ai_defect_studio.domain.model_export import ExportConfig, ModelPackage
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.model_export_service import ModelExportService


@dataclass
class ModelExportManager:
    project: Project
    export_service: ModelExportService = field(default_factory=ModelExportService)

    def export_default_package(self, package_name: str = "") -> ModelPackage:
        return self.export_service.create_release_package(
            self.project,
            ExportConfig(
                model_path=self.default_model_path(),
                package_name=package_name,
            ),
        )

    def default_model_path(self) -> Path:
        return self.project.root / "models" / "best.pt"
