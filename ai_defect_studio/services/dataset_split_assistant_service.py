from __future__ import annotations

import random

from ai_defect_studio.domain.annotation import AnnotationType
from ai_defect_studio.domain.dataset import DatasetSplitPreview
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.annotation_review_service import AnnotationReviewService
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.tag_service import TagService


class DatasetSplitAssistantService:
    STRATEGIES = {"ratio", "count", "balanced"}

    def preview(
        self,
        project: Project,
        module_id: str,
        task_type: TaskType,
        *,
        strategy: str = "ratio",
        train_ratio: int = 80,
        train_count: int | None = None,
        seed: int = 42,
    ) -> DatasetSplitPreview:
        if strategy not in self.STRATEGIES:
            raise ValueError(f"Unsupported split strategy: {strategy}")
        images = DatasetService().load_index(project)
        expected_type = self.annotation_type(task_type)
        valid_tags = {
            tag.id: tag.display_name or tag.name
            for tag in TagService().list_tags(project, module_id=module_id)
        }
        annotation_service = AnnotationService()
        ok_image_ids = (
            set(AnnotationReviewService().load(project, module_id))
            if task_type in {TaskType.DETECT, TaskType.SEGMENT}
            else set()
        )
        classes_by_image: dict[str, set[int]] = {}
        for image in images:
            class_ids = {
                annotation.class_id
                for annotation in annotation_service.list_annotations(
                    project,
                    image,
                    module_id=module_id,
                )
                if annotation.type == expected_type
                and annotation.class_id in valid_tags
            }
            if class_ids or image.image_id in ok_image_ids:
                classes_by_image[image.image_id] = class_ids

        eligible_ids = sorted(classes_by_image)
        target_train = self.target_train_count(
            len(eligible_ids),
            strategy=strategy,
            train_ratio=train_ratio,
            train_count=train_count,
        )
        if strategy == "balanced":
            training_ids = self.balanced_training_ids(
                eligible_ids,
                classes_by_image,
                target_train,
                seed,
            )
        else:
            ordered = list(eligible_ids)
            random.Random(seed).shuffle(ordered)
            training_ids = set(ordered[:target_train])
        assignments = {
            image_id: "train" if image_id in training_ids else "test"
            for image_id in eligible_ids
        }
        distribution: dict[str, dict[str, int]] = {}
        for class_id, class_name in valid_tags.items():
            class_images = {
                image_id
                for image_id, class_ids in classes_by_image.items()
                if class_id in class_ids
            }
            distribution[class_name] = {
                "total": len(class_images),
                "train": len(class_images & training_ids),
                "test": len(class_images - training_ids),
            }
        reviewed_ok_ids = set(eligible_ids) & ok_image_ids
        if reviewed_ok_ids:
            distribution["OK（无缺陷）"] = {
                "total": len(reviewed_ok_ids),
                "train": len(reviewed_ok_ids & training_ids),
                "test": len(reviewed_ok_ids - training_ids),
            }
        return DatasetSplitPreview(
            strategy=strategy,
            assignments=assignments,
            total_count=len(images),
            eligible_count=len(eligible_ids),
            train_count=len(training_ids),
            test_count=len(eligible_ids) - len(training_ids),
            unassigned_count=len(images) - len(eligible_ids),
            class_distribution=distribution,
        )

    def apply(
        self,
        project: Project,
        module_id: str,
        preview: DatasetSplitPreview,
    ) -> dict[str, str]:
        labels = {
            "ratio": "按比例",
            "count": "按数量",
            "balanced": "类间均衡",
        }
        return ModuleDatasetAssignmentService().replace(
            project,
            module_id,
            preview.assignments,
            reason=f"使用{labels[preview.strategy]}重新划分了训练集和测试集",
        )

    def target_train_count(
        self,
        total: int,
        *,
        strategy: str,
        train_ratio: int,
        train_count: int | None,
    ) -> int:
        if total <= 0:
            return 0
        if strategy == "count" and train_count is not None:
            requested = int(train_count)
        else:
            requested = round(total * max(1, min(99, int(train_ratio))) / 100)
        if total <= 2:
            return total
        return max(2, min(total - 1, requested))

    def balanced_training_ids(
        self,
        eligible_ids: list[str],
        classes_by_image: dict[str, set[int]],
        target_train: int,
        seed: int,
    ) -> set[str]:
        rng = random.Random(seed)
        class_ids = sorted(
            {class_id for class_set in classes_by_image.values() for class_id in class_set}
        )
        candidates = {
            class_id: [
                image_id
                for image_id in eligible_ids
                if class_id in classes_by_image[image_id]
            ]
            for class_id in class_ids
        }
        for image_ids in candidates.values():
            rng.shuffle(image_ids)
        selected: set[str] = set()
        while len(selected) < target_train:
            changed = False
            for class_id in class_ids:
                candidate = next(
                    (
                        image_id
                        for image_id in candidates[class_id]
                        if image_id not in selected
                    ),
                    None,
                )
                if candidate is None:
                    continue
                selected.add(candidate)
                changed = True
                if len(selected) >= target_train:
                    break
            if not changed:
                break
        remaining = [image_id for image_id in eligible_ids if image_id not in selected]
        rng.shuffle(remaining)
        selected.update(remaining[: max(0, target_train - len(selected))])
        return selected

    def annotation_type(self, task_type: TaskType) -> AnnotationType:
        return {
            TaskType.CLASSIFY: AnnotationType.CLASSIFICATION,
            TaskType.DETECT: AnnotationType.BBOX,
            TaskType.SEGMENT: AnnotationType.POLYGON,
        }[task_type]
