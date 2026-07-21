from __future__ import annotations

import json
import hashlib
import shutil
from dataclasses import replace
from pathlib import Path

from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.utils.image_utils import create_thumbnail, read_image_metadata
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.image_metadata_service import ImageMetadataService


SUPPORTED_IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
}


class DatasetService:
    def import_folder(
        self,
        project: Project,
        folder: Path,
        recursive: bool = True,
    ) -> list[ImageItem]:
        folder = Path(folder)
        pattern = "**/*" if recursive else "*"
        files = sorted(
            (path for path in folder.glob(pattern) if path.is_file()),
            key=lambda path: str(path.relative_to(folder)).lower(),
        )
        return self.import_files(project, files)

    def import_files(self, project: Project, files: list[Path]) -> list[ImageItem]:
        raw_dir = project.root / "images" / "raw"
        thumbnail_dir = project.root / "images" / "thumbnails"
        raw_dir.mkdir(parents=True, exist_ok=True)
        thumbnail_dir.mkdir(parents=True, exist_ok=True)

        existing_items = self.load_index(project)
        imported_items: list[ImageItem] = []
        used_names = {item.file_name for item in existing_items}
        used_hashes = {item.content_hash for item in existing_items if item.content_hash}

        for source_path in files:
            source_path = Path(source_path)
            if not self.is_supported_image(source_path):
                continue

            metadata = read_image_metadata(source_path)
            if metadata is None:
                continue

            content_hash = self.content_hash(source_path)
            if content_hash in used_hashes:
                continue
            used_hashes.add(content_hash)

            file_name = self.unique_file_name(source_path.name, used_names)
            used_names.add(file_name)
            destination = raw_dir / file_name
            shutil.copy2(source_path, destination)
            thumbnail_name = f"{destination.stem}.jpg"
            thumbnail_path = thumbnail_dir / thumbnail_name
            create_thumbnail(destination, thumbnail_path)

            item = ImageItem(
                image_id=destination.stem,
                file_name=file_name,
                relative_path=str(Path("images") / "raw" / file_name),
                source_path=source_path,
                width=metadata.width,
                height=metadata.height,
                thumbnail_relative_path=str(Path("images") / "thumbnails" / thumbnail_name),
                content_hash=content_hash,
            )
            imported_items.append(item)

        self.save_index(project, existing_items + imported_items)
        if imported_items:
            ArtifactStateService().mark_all_modules_data_changed(
                project,
                f"导入了 {len(imported_items)} 张新图片",
            )
        return imported_items

    def load_index(self, project: Project) -> list[ImageItem]:
        index_path = self.index_path(project)
        if not index_path.exists():
            return []

        with index_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return [ImageItem.from_dict(item) for item in data.get("images", [])]

    def save_index(self, project: Project, images: list[ImageItem]) -> None:
        index_path = self.index_path(project)
        index_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"images": [item.to_dict() for item in images]}
        with index_path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)
            file.write("\n")

    def index_path(self, project: Project) -> Path:
        return project.root / "images" / "index.json"

    def rename_image(
        self,
        project: Project,
        image_id: str,
        new_name: str,
    ) -> ImageItem:
        images = self.load_index(project)
        image = next((item for item in images if item.image_id == image_id), None)
        if image is None:
            raise ValueError(f"Image not found: {image_id}")
        requested = str(new_name).strip()
        if not requested or Path(requested).name != requested:
            raise ValueError("图像名称不能为空，也不能包含路径字符。")
        requested_path = Path(requested)
        stem = requested_path.stem if requested_path.suffix else requested
        if not stem or stem in {".", ".."}:
            raise ValueError("请输入有效的图像名称。")
        suffix = Path(image.file_name).suffix
        file_name = f"{stem}{suffix}"
        used_names = {
            item.file_name.lower()
            for item in images
            if item.image_id != image_id
        }
        if file_name.lower() in used_names:
            raise ValueError(f"工程中已存在同名图像：{file_name}")
        if file_name == image.file_name:
            return image

        old_image_path = self._project_file(project, image.relative_path)
        new_image_path = old_image_path.with_name(file_name)
        old_image_path.rename(new_image_path)
        thumbnail_relative_path = image.thumbnail_relative_path
        if thumbnail_relative_path:
            old_thumbnail_path = self._project_file(
                project,
                thumbnail_relative_path,
            )
            if old_thumbnail_path.is_file():
                new_thumbnail_path = old_thumbnail_path.with_name(f"{stem}.jpg")
                if (
                    new_thumbnail_path != old_thumbnail_path
                    and new_thumbnail_path.exists()
                ):
                    new_thumbnail_path = old_thumbnail_path.with_name(
                        f"{stem}_{image.image_id[:8]}.jpg"
                    )
                old_thumbnail_path.rename(new_thumbnail_path)
                thumbnail_relative_path = str(
                    new_thumbnail_path.relative_to(project.root)
                )
        renamed = replace(
            image,
            file_name=file_name,
            relative_path=str(new_image_path.relative_to(project.root)),
            thumbnail_relative_path=thumbnail_relative_path,
        )
        self.save_index(
            project,
            [renamed if item.image_id == image_id else item for item in images],
        )
        ArtifactStateService().mark_all_modules_data_changed(
            project,
            f"图像 {image.file_name} 已重命名为 {file_name}",
        )
        return renamed

    def remove_images(
        self,
        project: Project,
        image_ids: set[str] | list[str] | tuple[str, ...],
    ) -> list[ImageItem]:
        selected_ids = {str(image_id) for image_id in image_ids if str(image_id)}
        images = self.load_index(project)
        removed = [image for image in images if image.image_id in selected_ids]
        if not removed:
            return []
        for image in removed:
            for relative_path in (image.relative_path, image.thumbnail_relative_path):
                if not relative_path:
                    continue
                path = self._project_file(project, relative_path)
                if path.is_file():
                    path.unlink()
        ImageMetadataService().remove_images(project, selected_ids)
        self.save_index(
            project,
            [image for image in images if image.image_id not in selected_ids],
        )
        ArtifactStateService().mark_all_modules_data_changed(
            project,
            f"从工程移除了 {len(removed)} 张图片",
        )
        return removed

    def is_supported_image(self, path: Path) -> bool:
        return path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS

    def unique_file_name(self, original_name: str, used_names: set[str]) -> str:
        path = Path(original_name)
        if original_name not in used_names:
            return original_name

        counter = 1
        while True:
            candidate = f"{path.stem}_{counter:03d}{path.suffix}"
            if candidate not in used_names:
                return candidate
            counter += 1

    def content_hash(self, path: Path) -> str:
        digest = hashlib.sha256()
        with Path(path).open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _project_file(project: Project, relative_path: str) -> Path:
        project_root = project.root.resolve()
        path = (project.root / relative_path).resolve()
        if not path.is_relative_to(project_root):
            raise ValueError("工程图片路径超出工程目录。")
        return path
