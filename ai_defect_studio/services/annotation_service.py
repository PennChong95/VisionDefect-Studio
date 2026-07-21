from __future__ import annotations

import json
from pathlib import Path

from ai_defect_studio.domain.annotation import Annotation
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.tag import Tag
from ai_defect_studio.services.module_storage import module_path
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.annotation_review_service import AnnotationReviewService


class AnnotationService:
    def add_classification(
        self, project: Project, image: ImageItem, tag: Tag, module_id: str | None = None
    ) -> Annotation:
        annotation = Annotation.create_classification(tag.id, tag.name)
        annotations = [
            item
            for item in self.list_annotations(project, image, module_id=module_id)
            if item.type.value != "classification"
        ]
        annotations.append(annotation)
        self.save_annotations(project, image, annotations, module_id=module_id)
        return annotation

    def add_bbox(
        self,
        project: Project,
        image: ImageItem,
        tag: Tag,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        module_id: str | None = None,
    ) -> Annotation:
        if x2 <= x1 or y2 <= y1:
            raise ValueError("Invalid bbox geometry")
        annotation = Annotation.create_bbox(tag.id, tag.name, [x1, y1, x2, y2])
        return self._append_annotation(project, image, annotation, module_id=module_id)

    def add_polygon(
        self,
        project: Project,
        image: ImageItem,
        tag: Tag,
        points: list[tuple[int, int]] | list[list[int]],
        module_id: str | None = None,
    ) -> Annotation:
        if len(points) < 3:
            raise ValueError("Invalid polygon geometry")
        normalized_points = [[int(x), int(y)] for x, y in points]
        annotation = Annotation.create_polygon(tag.id, tag.name, normalized_points)
        return self._append_annotation(project, image, annotation, module_id=module_id)

    def list_annotations(
        self, project: Project, image: ImageItem, module_id: str | None = None
    ) -> list[Annotation]:
        path = self.annotation_path(project, image, module_id=module_id)
        if module_id is not None and not path.exists():
            legacy_path = self.annotation_path(project, image)
            if legacy_path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(legacy_path.read_text(encoding="utf-8"), encoding="utf-8")
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return [Annotation.from_dict(item) for item in data.get("annotations", [])]

    def delete_annotation(
        self,
        project: Project,
        image: ImageItem,
        annotation_id: str,
        module_id: str | None = None,
    ) -> None:
        annotations = [
            annotation
            for annotation in self.list_annotations(project, image, module_id=module_id)
            if annotation.id != annotation_id
        ]
        self.save_annotations(project, image, annotations, module_id=module_id)

    def remove_image_annotations(
        self,
        project: Project,
        image: ImageItem,
        module_id: str | None = None,
        *,
        mark_changed: bool = True,
    ) -> bool:
        path = self.annotation_path(project, image, module_id=module_id)
        removed = path.is_file()
        if removed:
            path.unlink()
        AnnotationReviewService().clear(
            project,
            image,
            module_id,
            mark_changed=False,
        )
        if removed and mark_changed:
            if module_id is None:
                ArtifactStateService().mark_all_modules_data_changed(
                    project,
                    "工程图片标注已删除",
                )
            else:
                ArtifactStateService().mark_data_changed(
                    project,
                    module_id,
                    "模块图片标注已删除",
                )
        return removed

    def save_annotations(
        self,
        project: Project,
        image: ImageItem,
        annotations: list[Annotation],
        module_id: str | None = None,
        *,
        mark_changed: bool = True,
    ) -> None:
        path = self.annotation_path(project, image, module_id=module_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "image_name": image.file_name,
            "width": image.width,
            "height": image.height,
            "annotations": [annotation.to_dict() for annotation in annotations],
        }
        with path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)
            file.write("\n")
        AnnotationReviewService().clear(
            project,
            image,
            module_id,
            mark_changed=False,
        )
        if mark_changed:
            if module_id is None:
                ArtifactStateService().mark_all_modules_data_changed(project, "工程标注已变更")
            else:
                ArtifactStateService().mark_data_changed(project, module_id, "模块标注已变更")

    def annotation_path(
        self, project: Project, image: ImageItem, module_id: str | None = None
    ) -> Path:
        return module_path(project, module_id, "annotations", "internal", f"{image.image_id}.json")

    def update_annotation(
        self,
        project: Project,
        image: ImageItem,
        updated: Annotation,
        module_id: str | None = None,
    ) -> Annotation:
        annotations = self.list_annotations(project, image, module_id=module_id)
        replaced = False
        output: list[Annotation] = []
        for annotation in annotations:
            if annotation.id == updated.id:
                output.append(updated)
                replaced = True
            else:
                output.append(annotation)
        if not replaced:
            raise ValueError(f"Annotation not found: {updated.id}")
        self.save_annotations(project, image, output, module_id=module_id)
        return updated

    def _append_annotation(
        self,
        project: Project,
        image: ImageItem,
        annotation: Annotation,
        module_id: str | None = None,
    ) -> Annotation:
        annotations = self.list_annotations(project, image, module_id=module_id)
        annotations.append(annotation)
        self.save_annotations(project, image, annotations, module_id=module_id)
        return annotation
