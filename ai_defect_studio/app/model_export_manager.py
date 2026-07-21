from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ai_defect_studio.domain.model_export import ExportConfig, ModelPackage
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.services.model_export_service import ModelExportService


@dataclass
class ModelExportManager:
    project: Project
    export_service: ModelExportService = field(default_factory=ModelExportService)
    module_id: str | None = None
    task_type: TaskType | None = None
    roi: tuple[int, int, int, int] | None = None

    def export_default_package(self, package_name: str = "") -> ModelPackage:
        return self.export_service.create_release_package(
            self.project,
            ExportConfig(
                model_path=self.default_model_path(),
                module_id=self.module_id or "",
                task_type=self.task_type.value if self.task_type is not None else "",
                roi=self.roi,
                package_name=package_name,
            ),
        )

    def default_model_path(self) -> Path:
        if self.module_id is not None:
            return self.project.root / "modules" / self.module_id / "models" / "best.pt"
        return self.project.root / "models" / "best.pt"
