from __future__ import annotations

import shutil
from pathlib import Path

from ai_defect_studio.domain.annotation import AnnotationType
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.module_dataset_service import ModuleDatasetService
from ai_defect_studio.services.tag_service import TagService


class AnnotationExportService:
    def __init__(self) -> None:
        self.annotation_service = AnnotationService()
        self.dataset_service = DatasetService()
        self.tag_service = TagService()

    def export_yolo_detect(
        self,
        project: Project,
        module_id: str | None = None,
        roi: tuple[int, int, int, int] | None = None,
    ) -> Path:
        if module_id is not None:
            from ai_defect_studio.domain.project import TaskType

            return ModuleDatasetService().prepare(
                project, module_id, TaskType.DETECT, roi=roi
            ).root
        output_dir = project.root / "annotations" / "yolo" / "detect"
        self._prepare_output_dir(output_dir)
        self._copy_images_and_write_labels(project, output_dir, AnnotationType.BBOX)
        self._write_dataset_yaml(project, output_dir)
        return output_dir

    def export_yolo_segment(
        self,
        project: Project,
        module_id: str | None = None,
        roi: tuple[int, int, int, int] | None = None,
    ) -> Path:
        if module_id is not None:
            from ai_defect_studio.domain.project import TaskType

            return ModuleDatasetService().prepare(
                project, module_id, TaskType.SEGMENT, roi=roi
            ).root
        output_dir = project.root / "annotations" / "yolo" / "segment"
        self._prepare_output_dir(output_dir)
        self._copy_images_and_write_labels(project, output_dir, AnnotationType.POLYGON)
        self._write_dataset_yaml(project, output_dir)
        return output_dir

    def _copy_images_and_write_labels(
        self,
        project: Project,
        output_dir: Path,
        annotation_type: AnnotationType,
    ) -> None:
        image_dir = output_dir / "images"
        label_dir = output_dir / "labels"
        image_dir.mkdir(parents=True, exist_ok=True)
        label_dir.mkdir(parents=True, exist_ok=True)

        for image in self.dataset_service.load_index(project):
            source_image = project.root / image.relative_path
            if source_image.is_file():
                shutil.copy2(source_image, image_dir / image.file_name)

            lines = self._label_lines(project, image, annotation_type)
            (label_dir / f"{image.image_id}.txt").write_text(
                "\n".join(lines) + ("\n" if lines else ""),
                encoding="utf-8",
            )

    def _label_lines(
        self,
        project: Project,
        image: ImageItem,
        annotation_type: AnnotationType,
    ) -> list[str]:
        lines: list[str] = []
        width = image.width or 1
        height = image.height or 1
        for annotation in self.annotation_service.list_annotations(project, image):
            if annotation.type != annotation_type:
                continue
            if annotation_type == AnnotationType.BBOX and annotation.bbox is not None:
                x1, y1, x2, y2 = annotation.bbox
                center_x = ((x1 + x2) / 2) / width
                center_y = ((y1 + y2) / 2) / height
                box_width = (x2 - x1) / width
                box_height = (y2 - y1) / height
                lines.append(
                    f"{annotation.class_id} {center_x:.6f} {center_y:.6f} "
                    f"{box_width:.6f} {box_height:.6f}"
                )
            if annotation_type == AnnotationType.POLYGON and annotation.points:
                normalized_points: list[str] = []
                for x, y in annotation.points:
                    normalized_points.extend([f"{x / width:.6f}", f"{y / height:.6f}"])
                lines.append(f"{annotation.class_id} {' '.join(normalized_points)}")
        return lines

    def _write_dataset_yaml(self, project: Project, output_dir: Path) -> None:
        tags = self.tag_service.list_tags(project)
        names = ", ".join(f"{tag.id}: {tag.name}" for tag in tags)
        content = "\n".join(
            [
                f"path: {output_dir.as_posix()}",
                "train: images",
                "val: images",
                f"names: {{{names}}}",
                "",
            ]
        )
        (output_dir / "dataset.yaml").write_text(content, encoding="utf-8")

    def _prepare_output_dir(self, output_dir: Path) -> None:
        if output_dir.exists():
            shutil.rmtree(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
