from __future__ import annotations

import json
import hashlib
import shutil
from pathlib import Path

from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.utils.image_utils import create_thumbnail, read_image_metadata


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
