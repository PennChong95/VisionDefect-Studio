from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.dataset_service import DatasetService


@dataclass
class ImageBrowserModel:
    project: Project
    dataset_service: DatasetService = field(default_factory=DatasetService)
    selected_image: ImageItem | None = None

    def import_folder(self, folder: Path, recursive: bool = True) -> list[ImageItem]:
        imported = self.dataset_service.import_folder(self.project, folder, recursive=recursive)
        if imported and self.selected_image is None:
            self.selected_image = imported[0]
        return imported

    def images(self) -> list[ImageItem]:
        return self.dataset_service.load_index(self.project)

    def select_image(self, image_id: str) -> ImageItem | None:
        for image in self.images():
            if image.image_id == image_id:
                self.selected_image = image
                return image
        return None

    def image_path(self, image: ImageItem) -> Path:
        return self.project.root / image.relative_path

    def thumbnail_path(self, image: ImageItem) -> Path:
        return self.project.root / image.thumbnail_relative_path
