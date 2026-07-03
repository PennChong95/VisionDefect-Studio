from __future__ import annotations

from dataclasses import dataclass, field

from ai_defect_studio.domain.annotation import Annotation
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.tag import Tag
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.annotation_export_service import AnnotationExportService
from ai_defect_studio.services.tag_service import TagService


@dataclass
class AnnotationManagerModel:
    project: Project
    tag_service: TagService = field(default_factory=TagService)
    annotation_service: AnnotationService = field(default_factory=AnnotationService)
    export_service: AnnotationExportService = field(default_factory=AnnotationExportService)
    selected_image: ImageItem | None = None

    def select_image(self, image: ImageItem) -> None:
        self.selected_image = image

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
        )

    def tags(self) -> list[Tag]:
        return self.tag_service.list_tags(self.project)

    def annotations(self) -> list[Annotation]:
        if self.selected_image is None:
            return []
        return self.annotation_service.list_annotations(self.project, self.selected_image)

    def add_classification(self, tag: Tag) -> Annotation:
        image = self._require_image()
        return self.annotation_service.add_classification(self.project, image, tag)

    def add_bbox(self, tag: Tag, x1: int, y1: int, x2: int, y2: int) -> Annotation:
        image = self._require_image()
        return self.annotation_service.add_bbox(self.project, image, tag, x1, y1, x2, y2)

    def add_polygon(self, tag: Tag, points: list[tuple[int, int]]) -> Annotation:
        image = self._require_image()
        return self.annotation_service.add_polygon(self.project, image, tag, points)

    def export_yolo_detect(self):
        return self.export_service.export_yolo_detect(self.project)

    def export_yolo_segment(self):
        return self.export_service.export_yolo_segment(self.project)

    def _require_image(self) -> ImageItem:
        if self.selected_image is None:
            raise RuntimeError("No image selected for annotation.")
        return self.selected_image
