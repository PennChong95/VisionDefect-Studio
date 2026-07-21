from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from PIL import Image

from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.annotation_service import AnnotationService


class SelectedImageExportService:
    def __init__(self) -> None:
        self.annotation_service = AnnotationService()

    def export(
        self,
        project: Project,
        images: list[ImageItem],
        destination: Path,
        module_id: str,
        *,
        include_images: bool,
        include_annotations: bool,
    ) -> Path:
        if not images:
            raise ValueError("请先选择需要导出的图片。")
        output_dir = self._next_output_dir(project, destination, "selected")
        image_dir = output_dir / "images"
        annotation_dir = output_dir / "annotations"
        if include_images:
            image_dir.mkdir(parents=True, exist_ok=True)
        if include_annotations:
            annotation_dir.mkdir(parents=True, exist_ok=True)

        manifest_images: list[dict[str, object]] = []
        for image in images:
            source = project.root / image.relative_path
            if include_images and source.is_file():
                shutil.copy2(source, image_dir / image.file_name)
            annotations = self.annotation_service.list_annotations(
                project,
                image,
                module_id=module_id,
            )
            if include_annotations:
                payload = {
                    "module_id": module_id,
                    "image_id": image.image_id,
                    "image_name": image.file_name,
                    "image_width": image.width,
                    "image_height": image.height,
                    "annotations": [item.to_dict() for item in annotations],
                }
                (annotation_dir / f"{image.image_id}.json").write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            manifest_images.append(
                {
                    "image_id": image.image_id,
                    "image_name": image.file_name,
                    "annotation_count": len(annotations),
                }
            )
        self._write_manifest(
            output_dir,
            project,
            module_id,
            "selected",
            manifest_images,
        )
        return output_dir

    def export_views(
        self,
        project: Project,
        images: list[ImageItem],
        destination: Path,
        module_id: str,
        roi: tuple[int, int, int, int] | None,
    ) -> Path:
        if not images:
            raise ValueError("请先选择需要导出的图片。")
        output_dir = self._next_output_dir(project, destination, "views")
        view_dir = output_dir / "views"
        view_dir.mkdir(parents=True, exist_ok=True)
        manifest_images: list[dict[str, object]] = []
        for image in images:
            source = project.root / image.relative_path
            if not source.is_file():
                continue
            with Image.open(source) as source_image:
                applied_roi = self._clamp_roi(source_image.size, roi)
                if applied_roi is None:
                    output_image = source_image.copy()
                else:
                    x, y, width, height = applied_roi
                    output_image = source_image.crop((x, y, x + width, y + height))
                output_image.save(view_dir / image.file_name)
            manifest_images.append(
                {
                    "image_id": image.image_id,
                    "image_name": image.file_name,
                    "roi": list(applied_roi) if applied_roi is not None else None,
                }
            )
        self._write_manifest(
            output_dir,
            project,
            module_id,
            "views",
            manifest_images,
        )
        return output_dir

    @staticmethod
    def _clamp_roi(
        image_size: tuple[int, int],
        roi: tuple[int, int, int, int] | None,
    ) -> tuple[int, int, int, int] | None:
        if roi is None:
            return None
        image_width, image_height = image_size
        x, y, width, height = (int(value) for value in roi)
        width = max(1, min(width, image_width))
        height = max(1, min(height, image_height))
        x = max(0, min(x, image_width - width))
        y = max(0, min(y, image_height - height))
        if (x, y, width, height) == (0, 0, image_width, image_height):
            return None
        return x, y, width, height

    @staticmethod
    def _next_output_dir(
        project: Project,
        destination: Path,
        suffix: str,
    ) -> Path:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"{project.name}_{suffix}_{timestamp}"
        output_dir = destination / base_name
        counter = 1
        while output_dir.exists():
            output_dir = destination / f"{base_name}_{counter:02d}"
            counter += 1
        output_dir.mkdir(parents=True)
        return output_dir

    @staticmethod
    def _write_manifest(
        output_dir: Path,
        project: Project,
        module_id: str,
        export_type: str,
        images: list[dict[str, object]],
    ) -> None:
        payload = {
            "project": project.name,
            "module_id": module_id,
            "export_type": export_type,
            "image_count": len(images),
            "images": images,
        }
        (output_dir / "manifest.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
