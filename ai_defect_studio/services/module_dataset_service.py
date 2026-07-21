from __future__ import annotations

import json
import random
import shutil
from pathlib import Path

from PIL import Image

from ai_defect_studio.domain.annotation import Annotation, AnnotationType
from ai_defect_studio.domain.dataset import DatasetBuildResult, DatasetValidation
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.module_storage import module_path
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.artifact_state_service import ArtifactStateService


class ModuleDatasetService:
    SPLITS = ("train", "val", "test")

    def validate(
        self,
        project: Project,
        module_id: str,
        task_type: TaskType,
        ratios: tuple[float, float, float] = (0.8, 0.2, 0.0),
    ) -> DatasetValidation:
        images = DatasetService().load_index(project)
        assignments = ModuleDatasetAssignmentService().load(project, module_id)
        training_images = [
            image for image in images if assignments.get(image.image_id) == "train"
        ]
        test_images = [
            image for image in images if assignments.get(image.image_id) == "test"
        ]
        tags = TagService().list_tags(project, module_id=module_id)
        errors: list[str] = []
        warnings: list[str] = []
        if (
            len(ratios) != 3
            or any(value < 0 for value in ratios)
            or sum(ratios[:2]) <= 0
        ):
            errors.append("训练集和验证集的划分比例无效。")
            ratios = (0.8, 0.2, 0.0)
        if not images:
            errors.append("请先导入图片。")
        elif not training_images:
            errors.append("请先选择图片并加入当前模块的训练集。")
        if not test_images:
            warnings.append("当前模块尚未加入测试集图片。")
        if not tags:
            errors.append("请先为当前模块创建标签。")
        invalid_tag_names = [
            tag.name
            for tag in tags
            if not tag.name.strip()
            or tag.name in {".", ".."}
            or any(character in tag.name for character in '<>:"/\\|?*')
        ]
        if invalid_tag_names:
            errors.append(
                "以下标签名称不能用于训练目录，请重命名："
                + "、".join(invalid_tag_names)
            )

        relevant_count = 0
        labeled_images = 0
        classification_counts = {tag.id: 0 for tag in tags}
        annotation_service = AnnotationService()
        expected_type = self.annotation_type(task_type)
        valid_class_ids = {tag.id for tag in tags}
        test_without_annotations = 0
        for image in training_images + test_images:
            if not (project.root / image.relative_path).is_file():
                errors.append(f"图片文件不存在：{image.file_name}")
                continue
            annotations = annotation_service.list_annotations(project, image, module_id=module_id)
            relevant = [
                item
                for item in annotations
                if item.type == expected_type and item.class_id in valid_class_ids
            ]
            is_training_image = assignments.get(image.image_id) == "train"
            if relevant and is_training_image:
                labeled_images += 1
                relevant_count += len(relevant)
                if task_type == TaskType.CLASSIFY:
                    classification_counts[relevant[0].class_id] += 1
            elif not relevant and not is_training_image:
                test_without_annotations += 1
            orphaned = [
                item for item in annotations if item.type == expected_type and item.class_id not in valid_class_ids
            ]
            if orphaned:
                message = f"图片 {image.file_name} 含有已删除标签对应的标注。"
                (errors if is_training_image else warnings).append(message)
            if task_type == TaskType.CLASSIFY and len(relevant) > 1 and is_training_image:
                errors.append(f"图片 {image.file_name} 只能有一个分类标签。")
        if test_without_annotations:
            warnings.append(
                f"测试集中有 {test_without_annotations} 张图片未标注，可执行推理但不计入评估指标。"
            )
        if relevant_count == 0:
            errors.append(f"当前模块没有可用于{self.task_label(task_type)}训练的标注。")
        if task_type == TaskType.CLASSIFY and labeled_images != len(training_images):
            errors.append("分类训练要求训练集中的每张图片都具有一个分类标签。")
        if task_type == TaskType.CLASSIFY:
            training_ratios = (ratios[0], ratios[1], 0.0)
            split_counts = self.calculate_split_counts(
                len(training_images), training_ratios
            )
            required_splits = [
                split
                for split, ratio, count in zip(self.SPLITS, training_ratios, split_counts)
                if ratio > 0 and count > 0
            ]
            class_count = len(tags)
            undersized_splits = [
                split
                for split, ratio, count in zip(self.SPLITS, training_ratios, split_counts)
                if ratio > 0 and count < class_count
            ]
            if undersized_splits and class_count:
                split_labels = {"train": "训练集", "val": "验证集", "test": "测试集"}
                errors.append(
                    "、".join(split_labels[split] for split in undersized_splits)
                    + f"容量不足以覆盖全部 {class_count} 个标签，请增加图片或调整划分比例。"
                )
            insufficient_tags = [
                tag.name
                for tag in tags
                if classification_counts.get(tag.id, 0) < len(required_splits)
            ]
            if insufficient_tags:
                errors.append(
                    f"分类训练要求每个标签至少有 {len(required_splits)} 张图片，以覆盖已启用的数据集："
                    + "、".join(insufficient_tags)
                )
        if task_type in {TaskType.DETECT, TaskType.SEGMENT} and labeled_images < 2:
            errors.append("检测或分割训练至少需要 2 张包含有效标注的图片。")
        if len(training_images) < 2:
            errors.append("训练集至少需要 2 张图片，以便生成训练子集和验证子集。")
        elif len(training_images) < 10:
            warnings.append("训练集图片数量较少，指标仅适合功能验证。")
        return DatasetValidation(ready=not errors, errors=errors, warnings=warnings)

    def prepare(
        self,
        project: Project,
        module_id: str,
        task_type: TaskType,
        roi: tuple[int, int, int, int] | None = None,
        ratios: tuple[float, float, float] = (0.8, 0.2, 0.0),
        seed: int = 42,
    ) -> DatasetBuildResult:
        validation = self.validate(project, module_id, task_type, ratios=ratios)
        if not validation.ready:
            raise ValueError("\n".join(validation.errors))
        if len(ratios) != 3 or any(value < 0 for value in ratios) or sum(ratios[:2]) <= 0:
            raise ValueError("Invalid dataset split ratios")

        root = module_path(project, module_id, "dataset")
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True, exist_ok=True)

        images = DatasetService().load_index(project)
        source_assignments = ModuleDatasetAssignmentService().load(project, module_id)
        training_images = [
            image for image in images if source_assignments.get(image.image_id) == "train"
        ]
        test_images = [
            image for image in images if source_assignments.get(image.image_id) == "test"
        ]
        selected_images = training_images + test_images
        training_ratios = (ratios[0], ratios[1], 0.0)
        assignments = self.assign_splits(
            training_images,
            ratios=training_ratios,
            seed=seed,
        )
        assignments.update({image.image_id: "test" for image in test_images})
        tags = TagService().list_tags(project, module_id=module_id)
        class_index = {tag.id: index for index, tag in enumerate(tags)}
        if task_type == TaskType.CLASSIFY:
            annotation_service = AnnotationService()
            class_by_image: dict[str, int] = {}
            for image in training_images:
                classification = next(
                    (
                        item
                        for item in annotation_service.list_annotations(
                            project, image, module_id=module_id
                        )
                        if item.type == AnnotationType.CLASSIFICATION
                    ),
                    None,
                )
                if classification is not None:
                    class_by_image[image.image_id] = classification.class_id
            assignments = self.assign_classification_splits(
                training_images,
                class_by_image,
                ratios=training_ratios,
                seed=seed,
            )
            assignments.update({image.image_id: "test" for image in test_images})
        if task_type in {TaskType.DETECT, TaskType.SEGMENT}:
            annotation_service = AnnotationService()
            expected_type = self.annotation_type(task_type)
            labeled_image_ids = {
                image.image_id
                for image in training_images
                if any(
                    annotation.type == expected_type and annotation.class_id in class_index
                    for annotation in annotation_service.list_annotations(
                        project, image, module_id=module_id
                    )
                )
            }
            assignments = self.ensure_labeled_splits(
                assignments,
                labeled_image_ids,
                required_splits=("train", "val"),
            )
        annotation_count = 0
        split_annotation_counts = {split: 0 for split in self.SPLITS}
        manifest_images: list[dict[str, object]] = []

        for image in selected_images:
            split = assignments[image.image_id]
            annotations = AnnotationService().list_annotations(project, image, module_id=module_id)
            source_path = project.root / image.relative_path
            output_name = f"{image.image_id}{source_path.suffix.lower()}"
            crop_roi = self.clamp_roi(roi, image)
            exported = True
            if task_type == TaskType.CLASSIFY:
                classification = next(
                    (item for item in annotations if item.type == AnnotationType.CLASSIFICATION),
                    None,
                )
                if classification is None:
                    exported = False
                else:
                    tag_name = next(tag.name for tag in tags if tag.id == classification.class_id)
                    destination = root / split / tag_name / output_name
                    self.write_cropped_image(source_path, destination, crop_roi)
                    annotation_count += 1
                    split_annotation_counts[split] += 1
            else:
                destination = root / "images" / split / output_name
                self.write_cropped_image(source_path, destination, crop_roi)
                label_path = root / "labels" / split / f"{image.image_id}.txt"
                label_path.parent.mkdir(parents=True, exist_ok=True)
                lines = self.label_lines(annotations, task_type, crop_roi, class_index)
                label_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
                annotation_count += len(lines)
                split_annotation_counts[split] += len(lines)
            manifest_images.append(
                {
                    "image_id": image.image_id,
                    "file_name": output_name,
                    "split": split,
                    "source_assignment": (
                        "test" if source_assignments.get(image.image_id) == "test" else "train"
                    ),
                    "exported": exported,
                    "roi": list(crop_roi),
                }
            )

        if task_type in {TaskType.DETECT, TaskType.SEGMENT}:
            empty_required = [
                split for split in ("train", "val") if split_annotation_counts[split] == 0
            ]
            if empty_required:
                shutil.rmtree(root, ignore_errors=True)
                names = "、".join("训练集" if split == "train" else "验证集" for split in empty_required)
                raise ValueError(f"{names}在当前 ROI 内没有有效标注，请调整 ROI 或补充标注。")

        yaml_path = root / "dataset.yaml"
        yaml_path.write_text(self.dataset_yaml(root, task_type, tags), encoding="utf-8")
        split_counts = {
            split: sum(1 for assigned in assignments.values() if assigned == split)
            for split in self.SPLITS
        }
        manifest = {
            "module_id": module_id,
            "task_type": task_type.value,
            "seed": seed,
            "ratios": list(ratios),
            "training_ratios": list(training_ratios),
            "assignment_mode": "manual",
            "selection_counts": {
                "train": len(training_images),
                "test": len(test_images),
            },
            "split_counts": split_counts,
            "annotation_count": annotation_count,
            "split_annotation_counts": split_annotation_counts,
            "images": manifest_images,
        }
        (root / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        ArtifactStateService().mark_dataset_ready(
            project,
            module_id,
            root / "manifest.json",
        )
        return DatasetBuildResult(
            root=root,
            yaml_path=yaml_path,
            split_counts=split_counts,
            annotation_count=annotation_count,
            warnings=validation.warnings,
        )

    def assign_splits(
        self,
        images: list[ImageItem],
        ratios: tuple[float, float, float] = (0.8, 0.2, 0.0),
        seed: int = 42,
    ) -> dict[str, str]:
        ordered = sorted(images, key=lambda item: item.image_id)
        random.Random(seed).shuffle(ordered)
        total = len(ordered)
        if total == 0:
            return {}
        counts = self.calculate_split_counts(total, ratios)
        assignments: dict[str, str] = {}
        cursor = 0
        for split, count in zip(self.SPLITS, counts):
            for image in ordered[cursor : cursor + count]:
                assignments[image.image_id] = split
            cursor += count
        return assignments

    def calculate_split_counts(
        self,
        total: int,
        ratios: tuple[float, float, float],
    ) -> tuple[int, int, int]:
        if total <= 0:
            return (0, 0, 0)
        ratio_sum = sum(ratios)
        if ratio_sum <= 0:
            return (total, 0, 0)
        normalized = [value / ratio_sum for value in ratios]
        raw_counts = [total * value for value in normalized]
        counts = [int(value) for value in raw_counts]
        positive_indexes = [index for index, value in enumerate(ratios) if value > 0]
        if total >= len(positive_indexes):
            for index in positive_indexes:
                counts[index] = max(1, counts[index])
        while sum(counts) > total:
            candidates = [
                index
                for index in positive_indexes
                if counts[index] > (1 if total >= len(positive_indexes) else 0)
            ]
            if not candidates:
                break
            index = max(candidates, key=lambda item: counts[item] - raw_counts[item])
            counts[index] -= 1
        while sum(counts) < total:
            index = max(
                positive_indexes,
                key=lambda item: raw_counts[item] - counts[item],
            )
            counts[index] += 1
        return tuple(counts)  # type: ignore[return-value]

    def ensure_labeled_splits(
        self,
        assignments: dict[str, str],
        labeled_image_ids: set[str],
        required_splits: tuple[str, ...],
    ) -> dict[str, str]:
        balanced = dict(assignments)
        available = [image_id for image_id in sorted(labeled_image_ids) if image_id in balanced]
        desired_by_split: dict[str, str] = {}
        for target_split in required_splits:
            preferred = next(
                (image_id for image_id in available if balanced[image_id] == target_split),
                None,
            )
            desired = preferred or (available[0] if available else None)
            if desired is None:
                continue
            desired_by_split[target_split] = desired
            available.remove(desired)

        reserved_ids = set(desired_by_split.values())
        for target_split, donor_id in desired_by_split.items():
            if balanced[donor_id] == target_split:
                continue
            target_ids = [image_id for image_id, split in balanced.items() if split == target_split]
            replacement_id = next(
                (image_id for image_id in target_ids if image_id not in reserved_ids),
                None,
            )
            if replacement_id is None:
                continue
            donor_split = balanced[donor_id]
            balanced[donor_id] = target_split
            balanced[replacement_id] = donor_split
        return balanced

    def assign_classification_splits(
        self,
        images: list[ImageItem],
        class_by_image: dict[str, int],
        ratios: tuple[float, float, float],
        seed: int,
    ) -> dict[str, str]:
        base = self.assign_splits(images, ratios=ratios, seed=seed)
        capacities = {
            split: sum(1 for value in base.values() if value == split)
            for split in self.SPLITS
        }
        class_ids = sorted(set(class_by_image.values()))
        split_labels = {"train": "训练集", "val": "验证集", "test": "测试集"}
        required_splits = [split for split in self.SPLITS if capacities[split] > 0]
        for split in required_splits:
            if capacities[split] < len(class_ids):
                raise ValueError(
                    f"{split_labels[split]}容量不足以覆盖全部 {len(class_ids)} 个分类标签，"
                    "请增加图片或调整数据集比例。"
                )

        grouped: dict[int, list[str]] = {class_id: [] for class_id in class_ids}
        for image_id, class_id in class_by_image.items():
            grouped[class_id].append(image_id)
        for class_id, image_ids in grouped.items():
            random.Random(f"{seed}:{class_id}").shuffle(image_ids)
            if len(image_ids) < len(required_splits):
                raise ValueError(
                    f"每个分类标签至少需要 {len(required_splits)} 张图片。"
                )

        assignments: dict[str, str] = {}
        for split in required_splits:
            for class_id in class_ids:
                image_id = grouped[class_id].pop()
                assignments[image_id] = split
                capacities[split] -= 1

        remaining = [
            image.image_id for image in sorted(images, key=lambda item: item.image_id)
            if image.image_id not in assignments
        ]
        random.Random(seed).shuffle(remaining)
        cursor = 0
        for split in self.SPLITS:
            count = capacities[split]
            for image_id in remaining[cursor : cursor + count]:
                assignments[image_id] = split
            cursor += count
        return assignments

    def label_lines(
        self,
        annotations: list[Annotation],
        task_type: TaskType,
        roi: tuple[int, int, int, int],
        class_index: dict[int, int],
    ) -> list[str]:
        x, y, width, height = roi
        lines: list[str] = []
        for annotation in annotations:
            if annotation.class_id not in class_index:
                continue
            if task_type == TaskType.DETECT and annotation.type == AnnotationType.BBOX and annotation.bbox:
                clipped = self.clip_bbox(annotation.bbox, roi)
                if clipped is None:
                    continue
                x1, y1, x2, y2 = clipped
                cx = ((x1 + x2) / 2 - x) / width
                cy = ((y1 + y2) / 2 - y) / height
                box_width = (x2 - x1) / width
                box_height = (y2 - y1) / height
                lines.append(
                    f"{class_index[annotation.class_id]} {cx:.6f} {cy:.6f} {box_width:.6f} {box_height:.6f}"
                )
            if task_type == TaskType.SEGMENT and annotation.type == AnnotationType.POLYGON:
                clipped_points = self.clip_polygon(annotation.points, roi)
                if len(clipped_points) < 3:
                    continue
                values: list[str] = []
                for point_x, point_y in clipped_points:
                    values.extend([f"{(point_x - x) / width:.6f}", f"{(point_y - y) / height:.6f}"])
                lines.append(f"{class_index[annotation.class_id]} {' '.join(values)}")
        return lines

    def write_cropped_image(
        self,
        source_path: Path,
        destination: Path,
        roi: tuple[int, int, int, int],
    ) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        x, y, width, height = roi
        with Image.open(source_path) as image:
            image.crop((x, y, x + width, y + height)).save(destination)

    def clamp_roi(
        self,
        roi: tuple[int, int, int, int] | None,
        image: ImageItem,
    ) -> tuple[int, int, int, int]:
        image_width = max(1, int(image.width or 1))
        image_height = max(1, int(image.height or 1))
        if roi is None:
            return (0, 0, image_width, image_height)
        x, y, width, height = roi
        x = max(0, min(int(x), image_width - 1))
        y = max(0, min(int(y), image_height - 1))
        width = max(1, min(int(width), image_width - x))
        height = max(1, min(int(height), image_height - y))
        return (x, y, width, height)

    def clip_bbox(
        self,
        bbox: list[int],
        roi: tuple[int, int, int, int],
    ) -> list[int] | None:
        x, y, width, height = roi
        x1 = max(int(bbox[0]), x)
        y1 = max(int(bbox[1]), y)
        x2 = min(int(bbox[2]), x + width)
        y2 = min(int(bbox[3]), y + height)
        return [x1, y1, x2, y2] if x2 > x1 and y2 > y1 else None

    def clip_polygon(
        self,
        points: list[list[int]],
        roi: tuple[int, int, int, int],
    ) -> list[list[float]]:
        x, y, width, height = roi
        polygon = [[float(px), float(py)] for px, py in points]
        boundaries = (
            (0, float(x), lambda point, value: point[0] >= value),
            (0, float(x + width), lambda point, value: point[0] <= value),
            (1, float(y), lambda point, value: point[1] >= value),
            (1, float(y + height), lambda point, value: point[1] <= value),
        )
        for axis, value, inside in boundaries:
            if not polygon:
                break
            output: list[list[float]] = []
            previous = polygon[-1]
            for current in polygon:
                current_inside = inside(current, value)
                previous_inside = inside(previous, value)
                if current_inside != previous_inside:
                    delta = current[axis] - previous[axis]
                    ratio = 0.0 if delta == 0 else (value - previous[axis]) / delta
                    intersection = [
                        previous[0] + ratio * (current[0] - previous[0]),
                        previous[1] + ratio * (current[1] - previous[1]),
                    ]
                    intersection[axis] = value
                    output.append(intersection)
                if current_inside:
                    output.append(current)
                previous = current
            polygon = output
        return polygon

    def dataset_yaml(self, root: Path, task_type: TaskType, tags) -> str:
        if task_type == TaskType.CLASSIFY:
            return f"path: {json.dumps(root.as_posix(), ensure_ascii=False)}\ntrain: train\nval: val\ntest: test\n"
        names = json.dumps(
            {index: tag.name for index, tag in enumerate(tags)},
            ensure_ascii=False,
        )
        return "\n".join(
            [
                f"path: {json.dumps(root.as_posix(), ensure_ascii=False)}",
                "train: images/train",
                "val: images/val",
                "test: images/test",
                f"names: {names}",
                "",
            ]
        )

    def annotation_type(self, task_type: TaskType) -> AnnotationType:
        return {
            TaskType.CLASSIFY: AnnotationType.CLASSIFICATION,
            TaskType.DETECT: AnnotationType.BBOX,
            TaskType.SEGMENT: AnnotationType.POLYGON,
        }[task_type]

    def task_label(self, task_type: TaskType) -> str:
        return {
            TaskType.CLASSIFY: "分类",
            TaskType.DETECT: "检测",
            TaskType.SEGMENT: "分割",
        }[task_type]
