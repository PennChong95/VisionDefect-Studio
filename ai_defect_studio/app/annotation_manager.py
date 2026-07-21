from __future__ import annotations

from dataclasses import dataclass, field, replace
from uuid import uuid4

from ai_defect_studio.domain.annotation import Annotation
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.tag import Tag
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.annotation_review_service import AnnotationReviewService
from ai_defect_studio.services.annotation_export_service import AnnotationExportService
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.tag_service import TagService


@dataclass
class AnnotationManagerModel:
    project: Project
    tag_service: TagService = field(default_factory=TagService)
    annotation_service: AnnotationService = field(default_factory=AnnotationService)
    review_service: AnnotationReviewService = field(default_factory=AnnotationReviewService)
    export_service: AnnotationExportService = field(default_factory=AnnotationExportService)
    selected_image: ImageItem | None = None
    module_id: str | None = None
    _undo_stack: list[tuple[list[Annotation], set[str]]] = field(default_factory=list)
    _redo_stack: list[tuple[list[Annotation], set[str]]] = field(default_factory=list)
    _pending_annotation_ids: set[str] = field(default_factory=set)
    _dirty: bool = False

    def set_module_context(self, module_id: str | None) -> None:
        if self.module_id == module_id:
            return
        self.save()
        self.module_id = module_id
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._pending_annotation_ids.clear()
        self._dirty = False

    def select_image(self, image: ImageItem) -> None:
        if self.selected_image is not None and self.selected_image.image_id == image.image_id:
            self.selected_image = image
            return
        self.save()
        self.selected_image = image
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._pending_annotation_ids.clear()
        self._dirty = False

    def add_tag(
        self,
        name: str,
        display_name: str = "",
        color: str = "#FF5C7A",
        shortcut: str = "",
    ) -> Tag:
        return self.tag_service.add_tag(
            self.project,
            name=name,
            display_name=display_name,
            color=color,
            shortcut=shortcut,
            module_id=self.module_id,
        )

    def tags(self) -> list[Tag]:
        return self.tag_service.list_tags(self.project, module_id=self.module_id)

    def rename_tag(self, tag_id: int, name: str, display_name: str = "") -> Tag:
        renamed = self.tag_service.rename_tag(
            self.project,
            tag_id,
            name,
            display_name,
            module_id=self.module_id,
        )
        for image in DatasetService().load_index(self.project):
            annotations = self.annotation_service.list_annotations(
                self.project, image, module_id=self.module_id
            )
            updated = [
                replace(annotation, class_name=renamed.name)
                if annotation.class_id == tag_id
                else annotation
                for annotation in annotations
            ]
            if updated != annotations:
                self.annotation_service.save_annotations(
                    self.project, image, updated, module_id=self.module_id
                )
        return renamed

    def delete_tag(self, tag_id: int) -> None:
        for image in DatasetService().load_index(self.project):
            if any(
                annotation.class_id == tag_id
                for annotation in self.annotation_service.list_annotations(
                    self.project, image, module_id=self.module_id
                )
            ):
                raise ValueError("该标签仍被标注使用，请先删除相关标注。")
        self.tag_service.delete_tag(self.project, tag_id, module_id=self.module_id)

    def annotations(self) -> list[Annotation]:
        if self.selected_image is None:
            return []
        return self.annotation_service.list_annotations(
            self.project, self.selected_image, module_id=self.module_id
        )

    def add_classification(self, tag: Tag) -> Annotation:
        image = self._require_image()
        self._checkpoint()
        annotation = self.annotation_service.add_classification(
            self.project, image, tag, module_id=self.module_id
        )
        self._pending_annotation_ids.add(annotation.id)
        self._dirty = True
        return annotation

    def add_bbox(self, tag: Tag, x1: int, y1: int, x2: int, y2: int) -> Annotation:
        image = self._require_image()
        self._checkpoint()
        annotation = self.annotation_service.add_bbox(
            self.project, image, tag, x1, y1, x2, y2, module_id=self.module_id
        )
        self._pending_annotation_ids.add(annotation.id)
        self._dirty = True
        return annotation

    def add_polygon(self, tag: Tag, points: list[tuple[int, int]]) -> Annotation:
        image = self._require_image()
        self._checkpoint()
        annotation = self.annotation_service.add_polygon(
            self.project, image, tag, points, module_id=self.module_id
        )
        self._pending_annotation_ids.add(annotation.id)
        self._dirty = True
        return annotation

    def delete_annotation(self, annotation_id: str) -> None:
        image = self._require_image()
        self._checkpoint()
        self.annotation_service.delete_annotation(
            self.project, image, annotation_id, module_id=self.module_id
        )
        self._pending_annotation_ids.discard(annotation_id)
        self._dirty = True

    def update_geometry(self, annotation_id: str, geometry) -> Annotation:
        image = self._require_image()
        annotation = next(
            (item for item in self.annotations() if item.id == annotation_id),
            None,
        )
        if annotation is None:
            raise ValueError(f"Annotation not found: {annotation_id}")
        self._checkpoint()
        if annotation.bbox is not None:
            updated = replace(annotation, bbox=[int(value) for value in geometry])
        else:
            updated = replace(
                annotation,
                points=[[int(x), int(y)] for x, y in geometry],
            )
        updated = self.annotation_service.update_annotation(
            self.project,
            image,
            updated,
            module_id=self.module_id,
        )
        self._dirty = True
        return updated

    def replace_polygon_parts(
        self,
        annotation_id: str,
        polygons: list[list[list[int]]],
    ) -> int:
        image = self._require_image()
        annotations = self.annotations()
        original = next(
            (item for item in annotations if item.id == annotation_id),
            None,
        )
        if original is None:
            raise ValueError(f"Annotation not found: {annotation_id}")
        if not original.points:
            raise ValueError("Only polygon annotations can be split or erased.")
        normalized = [
            [[int(x), int(y)] for x, y in polygon]
            for polygon in polygons
            if len(polygon) >= 3
        ]
        self._checkpoint()
        output: list[Annotation] = []
        replacement_ids: set[str] = set()
        for annotation in annotations:
            if annotation.id != annotation_id:
                output.append(annotation)
                continue
            replacements = [
                replace(
                    annotation,
                    id=annotation.id if index == 0 else uuid4().hex,
                    points=points,
                )
                for index, points in enumerate(normalized)
            ]
            output.extend(replacements)
            replacement_ids.update(item.id for item in replacements)
        self.annotation_service.save_annotations(
            self.project,
            image,
            output,
            module_id=self.module_id,
        )
        if annotation_id in self._pending_annotation_ids:
            self._pending_annotation_ids.discard(annotation_id)
            self._pending_annotation_ids.update(replacement_ids)
        self._dirty = True
        return len(normalized)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        image = self._require_image()
        self._redo_stack.append(
            (self.annotations(), set(self._pending_annotation_ids))
        )
        previous, pending_ids = self._undo_stack.pop()
        self.annotation_service.save_annotations(
            self.project, image, previous, module_id=self.module_id
        )
        self._pending_annotation_ids = set(pending_ids)
        self._dirty = True
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        image = self._require_image()
        self._undo_stack.append(
            (self.annotations(), set(self._pending_annotation_ids))
        )
        next_annotations, pending_ids = self._redo_stack.pop()
        self.annotation_service.save_annotations(
            self.project, image, next_annotations, module_id=self.module_id
        )
        self._pending_annotation_ids = set(pending_ids)
        self._dirty = True
        return True

    def copy_previous_annotations(self) -> int:
        image = self._require_image()
        images = DatasetService().load_index(self.project)
        current_index = next(
            (index for index, item in enumerate(images) if item.image_id == image.image_id),
            -1,
        )
        if current_index <= 0:
            return 0
        previous = self.annotation_service.list_annotations(
            self.project, images[current_index - 1], module_id=self.module_id
        )
        self._checkpoint()
        copies = [replace(annotation, id=uuid4().hex) for annotation in previous]
        self.annotation_service.save_annotations(
            self.project,
            image,
            self.annotations() + copies,
            module_id=self.module_id,
        )
        self._pending_annotation_ids.update(annotation.id for annotation in copies)
        self._dirty = bool(copies) or self._dirty
        return len(copies)

    def pending_annotation_ids(self) -> set[str]:
        return set(self._pending_annotation_ids)

    def assign_pending_annotations(self, tag: Tag) -> int:
        if not self._pending_annotation_ids or self.selected_image is None:
            return 0
        annotations = self.annotations()
        updated = [
            replace(annotation, class_id=tag.id, class_name=tag.name)
            if annotation.id in self._pending_annotation_ids
            else annotation
            for annotation in annotations
        ]
        changed = sum(
            annotation.id in self._pending_annotation_ids
            and (annotation.class_id != tag.id or annotation.class_name != tag.name)
            for annotation in annotations
        )
        if changed:
            self.annotation_service.save_annotations(
                self.project,
                self.selected_image,
                updated,
                module_id=self.module_id,
            )
        self._dirty = True
        return len(self._pending_annotation_ids)

    def save(self) -> bool:
        if self.selected_image is None:
            return False
        if self._dirty:
            self.annotation_service.save_annotations(
                self.project,
                self.selected_image,
                self.annotations(),
                module_id=self.module_id,
            )
        self._pending_annotation_ids.clear()
        self._dirty = False
        return True

    def mark_current_image_ok(self) -> bool:
        if self.selected_image is None:
            return False
        self._checkpoint()
        self.annotation_service.save_annotations(
            self.project,
            self.selected_image,
            [],
            module_id=self.module_id,
        )
        self.review_service.mark_ok(
            self.project,
            self.selected_image,
            self.module_id,
            mark_changed=False,
        )
        self._pending_annotation_ids.clear()
        self._dirty = False
        return True

    def clear_current_annotations(self) -> bool:
        if self.selected_image is None:
            return False
        self._checkpoint()
        self.annotation_service.save_annotations(
            self.project,
            self.selected_image,
            [],
            module_id=self.module_id,
        )
        self._pending_annotation_ids.clear()
        self._dirty = False
        return True

    def is_dirty(self) -> bool:
        return self._dirty

    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def reset_history(self) -> None:
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._pending_annotation_ids.clear()
        self._dirty = False

    def _checkpoint(self) -> None:
        self._undo_stack.append(
            (self.annotations(), set(self._pending_annotation_ids))
        )
        if len(self._undo_stack) > 100:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def export_yolo_detect(self):
        return self.export_service.export_yolo_detect(self.project, module_id=self.module_id)

    def export_yolo_segment(self):
        return self.export_service.export_yolo_segment(self.project, module_id=self.module_id)

    def _require_image(self) -> ImageItem:
        if self.selected_image is None:
            raise RuntimeError("No image selected for annotation.")
        return self.selected_image
