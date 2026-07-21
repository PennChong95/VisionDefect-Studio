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

    def import_files(self, files: list[Path]) -> list[ImageItem]:
        imported = self.dataset_service.import_files(self.project, [Path(path) for path in files])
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

    def rename_image(self, image_id: str, new_name: str) -> ImageItem:
        renamed = self.dataset_service.rename_image(self.project, image_id, new_name)
        if self.selected_image is not None and self.selected_image.image_id == image_id:
            self.selected_image = renamed
        return renamed

    def remove_images(self, image_ids) -> list[ImageItem]:
        removed = self.dataset_service.remove_images(self.project, image_ids)
        removed_ids = {image.image_id for image in removed}
        if self.selected_image is not None and self.selected_image.image_id in removed_ids:
            self.selected_image = None
        return removed
