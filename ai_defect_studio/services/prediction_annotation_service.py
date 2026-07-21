from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ai_defect_studio.domain.annotation import Annotation
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.domain.tag import Tag
from ai_defect_studio.services.annotation_review_service import AnnotationReviewService
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.module_storage import module_path
from ai_defect_studio.services.tag_service import TagService


@dataclass(frozen=True)
class PredictionConversionResult:
    converted_images: int
    annotation_count: int
    skipped_images: int
    run_dir: Path


class PredictionAnnotationService:
    def convert_latest(
        self,
        project: Project,
        module_id: str,
        task_type: TaskType,
        images: list[ImageItem],
    ) -> PredictionConversionResult:
        if not images:
            raise ValueError("请先选择需要转换的图片。")
        run_dir = self.latest_run_dir(project, module_id)
        tags = TagService().list_tags(project, module_id=module_id)
        if not tags:
            raise ValueError("当前模块没有标签，无法将测试类别映射为人工标注。")
        annotation_service = AnnotationService()
        review_service = AnnotationReviewService()
        converted_images = 0
        annotation_count = 0
        skipped_images = 0
        for image in images:
            result_path = run_dir / "results" / f"{image.image_id}.json"
            if not result_path.is_file():
                skipped_images += 1
                continue
            try:
                payload = json.loads(result_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                skipped_images += 1
                continue
            annotations = self._annotations_from_result(payload, task_type, tags)
            result_value = str(payload.get("result", ""))
            if not annotations and result_value != "OK":
                skipped_images += 1
                continue
            annotation_service.save_annotations(
                project,
                image,
                annotations,
                module_id=module_id,
                mark_changed=False,
            )
            if annotations:
                review_service.clear(
                    project,
                    image,
                    module_id,
                    mark_changed=False,
                )
            else:
                review_service.mark_ok(
                    project,
                    image,
                    module_id,
                    mark_changed=False,
                )
            converted_images += 1
            annotation_count += len(annotations)
        if converted_images:
            ArtifactStateService().mark_data_changed(
                project,
                module_id,
                f"将最近测试结果转换为 {annotation_count} 条人工标注",
            )
        return PredictionConversionResult(
            converted_images=converted_images,
            annotation_count=annotation_count,
            skipped_images=skipped_images,
            run_dir=run_dir,
        )

    @staticmethod
    def latest_run_dir(project: Project, module_id: str) -> Path:
        state = ArtifactStateService().load(project, module_id)
        configured_value = str(state.get("inference_run", "")).strip()
        if configured_value:
            configured = Path(configured_value)
            if configured.is_dir():
                return configured
        runs_root = module_path(project, module_id, "runs")
        candidates = sorted(
            (path for path in runs_root.glob("infer_*") if path.is_dir()),
            reverse=True,
        )
        if not candidates:
            raise FileNotFoundError("当前模块还没有可转换的测试结果。")
        return candidates[0]

    def _annotations_from_result(
        self,
        payload: dict[str, object],
        task_type: TaskType,
        tags: list[Tag],
    ) -> list[Annotation]:
        objects = payload.get("objects", [])
        if not isinstance(objects, list):
            return []
        annotations: list[Annotation] = []
        for item in objects:
            if not isinstance(item, dict):
                continue
            tag = self._matching_tag(item, tags)
            if tag is None:
                continue
            if task_type == TaskType.CLASSIFY:
                return [Annotation.create_classification(tag.id, tag.name)]
            if task_type == TaskType.SEGMENT:
                points = item.get("polygon", [])
                if isinstance(points, list) and len(points) >= 3:
                    annotations.append(
                        Annotation.create_polygon(
                            tag.id,
                            tag.name,
                            [[int(x), int(y)] for x, y in points],
                        )
                    )
                continue
            bbox = item.get("bbox", {})
            if not isinstance(bbox, dict):
                continue
            try:
                coordinates = [
                    int(bbox[key])
                    for key in ("x1", "y1", "x2", "y2")
                ]
            except (KeyError, TypeError, ValueError):
                continue
            if coordinates[2] > coordinates[0] and coordinates[3] > coordinates[1]:
                annotations.append(
                    Annotation.create_bbox(tag.id, tag.name, coordinates)
                )
        return annotations

    @staticmethod
    def _matching_tag(item: dict[str, object], tags: list[Tag]) -> Tag | None:
        class_name = str(item.get("class_name", ""))
        display_name = str(item.get("display_name", ""))
        tag = next(
            (
                candidate
                for candidate in tags
                if candidate.name == class_name
                or candidate.display_name == display_name
            ),
            None,
        )
        if tag is not None:
            return tag
        try:
            index = int(item.get("class_id", -1))
        except (TypeError, ValueError):
            return None
        ordered = sorted(tags, key=lambda candidate: candidate.id)
        return ordered[index] if 0 <= index < len(ordered) else None
