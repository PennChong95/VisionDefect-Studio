from __future__ import annotations

import json
from pathlib import Path

from ai_defect_studio.domain.annotation import Annotation
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.tag import Tag


class AnnotationService:
    def add_classification(self, project: Project, image: ImageItem, tag: Tag) -> Annotation:
        annotation = Annotation.create_classification(tag.id, tag.name)
        return self._append_annotation(project, image, annotation)

    def add_bbox(
        self,
        project: Project,
        image: ImageItem,
        tag: Tag,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
    ) -> Annotation:
        if x2 <= x1 or y2 <= y1:
            raise ValueError("Invalid bbox geometry")
        annotation = Annotation.create_bbox(tag.id, tag.name, [x1, y1, x2, y2])
        return self._append_annotation(project, image, annotation)

    def add_polygon(
        self,
        project: Project,
        image: ImageItem,
        tag: Tag,
        points: list[tuple[int, int]] | list[list[int]],
    ) -> Annotation:
        if len(points) < 3:
            raise ValueError("Invalid polygon geometry")
        normalized_points = [[int(x), int(y)] for x, y in points]
        annotation = Annotation.create_polygon(tag.id, tag.name, normalized_points)
        return self._append_annotation(project, image, annotation)

    def list_annotations(self, project: Project, image: ImageItem) -> list[Annotation]:
        path = self.annotation_path(project, image)
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return [Annotation.from_dict(item) for item in data.get("annotations", [])]

    def delete_annotation(self, project: Project, image: ImageItem, annotation_id: str) -> None:
        annotations = [
            annotation
            for annotation in self.list_annotations(project, image)
            if annotation.id != annotation_id
        ]
        self.save_annotations(project, image, annotations)

    def save_annotations(
        self,
        project: Project,
        image: ImageItem,
        annotations: list[Annotation],
    ) -> None:
        path = self.annotation_path(project, image)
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

    def annotation_path(self, project: Project, image: ImageItem) -> Path:
        return project.root / "annotations" / "internal" / f"{image.image_id}.json"

    def _append_annotation(
        self,
        project: Project,
        image: ImageItem,
        annotation: Annotation,
    ) -> Annotation:
        annotations = self.list_annotations(project, image)
        annotations.append(annotation)
        self.save_annotations(project, image, annotations)
        return annotation
