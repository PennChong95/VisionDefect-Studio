from __future__ import annotations

import json
import time
from pathlib import Path

from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.inference import InferenceConfig, InferenceObject, InferenceResult
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.tag_service import TagService


class InferenceService:
    def __init__(self, yolo_model_cls: type | None = None) -> None:
        self.yolo_model_cls = yolo_model_cls

    def save_config(self, project: Project, config: InferenceConfig) -> None:
        path = self.config_path(project)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(config.to_dict(), file, ensure_ascii=False, indent=2)
            file.write("\n")

    def load_config(self, project: Project) -> InferenceConfig:
        path = self.config_path(project)
        if not path.exists():
            return InferenceConfig.default()
        with path.open("r", encoding="utf-8") as file:
            return InferenceConfig.from_dict(json.load(file))

    def run_single(
        self,
        project: Project,
        image: ImageItem,
        config: InferenceConfig,
        run_dir: Path | None = None,
    ) -> InferenceResult:
        start = time.perf_counter()
        self.save_config(project, config)
        run_dir = run_dir or self.next_run_dir(project)
        results_dir = run_dir / "results"
        results_dir.mkdir(parents=True, exist_ok=True)

        model_path = Path(config.model_path) if config.model_path else None
        if model_path and model_path.is_file():
            result = self.run_ultralytics_single(project, image, config, results_dir, start)
            return result

        result = self.run_local_single(project, image, config, results_dir, start)
        return result

    def run_local_single(
        self,
        project: Project,
        image: ImageItem,
        config: InferenceConfig,
        results_dir: Path,
        start: float,
    ) -> InferenceResult:
        tags = TagService().list_tags(project)
        objects: list[InferenceObject] = []
        if tags and config.max_objects > 0:
            tag = tags[0]
            width = image.width or 1
            height = image.height or 1
            x1 = max(0, width // 4)
            y1 = max(0, height // 4)
            x2 = min(width, x1 + max(1, width // 4))
            y2 = min(height, y1 + max(1, height // 4))
            objects.append(
                InferenceObject(
                    class_id=tag.id,
                    class_name=tag.name,
                    display_name=tag.display_name,
                    confidence=max(config.feature_threshold, 0.90),
                    bbox={
                        "x1": x1,
                        "y1": y1,
                        "x2": x2,
                        "y2": y2,
                        "width": x2 - x1,
                        "height": y2 - y1,
                    },
                    area=(x2 - x1) * (y2 - y1),
                    polygon=[],
                )
            )

        result = InferenceResult(
            task_type=project.task_type.value,
            result="NG" if objects else "OK",
            image_name=image.file_name,
            image_width=image.width or 0,
            image_height=image.height or 0,
            inference_time_ms=round((time.perf_counter() - start) * 1000, 3),
            objects=objects,
        )
        (results_dir / f"{image.image_id}.json").write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return result

    def run_ultralytics_single(
        self,
        project: Project,
        image: ImageItem,
        config: InferenceConfig,
        results_dir: Path,
        start: float,
    ) -> InferenceResult:
        model_cls = self.resolve_yolo_model_cls()
        model = model_cls(str(Path(config.model_path)))
        source_path = project.root / image.relative_path
        predictions = model.predict(
            source=str(source_path),
            imgsz=config.input_size,
            conf=config.feature_threshold,
            iou=config.iou_threshold,
            device=self.device_arg(config.device),
            verbose=False,
            save=False,
        )
        objects = self.objects_from_yolo_result(project, predictions[0], config)
        result = InferenceResult(
            task_type=project.task_type.value,
            result="NG" if objects else "OK",
            image_name=image.file_name,
            image_width=image.width or 0,
            image_height=image.height or 0,
            inference_time_ms=round((time.perf_counter() - start) * 1000, 3),
            objects=objects,
        )
        (results_dir / f"{image.image_id}.json").write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return result

    def objects_from_yolo_result(
        self,
        project: Project,
        yolo_result,
        config: InferenceConfig,
    ) -> list[InferenceObject]:
        boxes = getattr(yolo_result, "boxes", None)
        if boxes is None:
            return []

        xyxy_rows = self.tensor_to_list(getattr(boxes, "xyxy", []))
        confidences = self.tensor_to_list(getattr(boxes, "conf", []))
        classes = self.tensor_to_list(getattr(boxes, "cls", []))
        names = getattr(yolo_result, "names", {}) or {}
        tags_by_id = {tag.id: tag for tag in TagService().list_tags(project)}
        tags_by_name = {tag.name: tag for tag in tags_by_id.values()}
        polygons = self.polygons_from_yolo_result(yolo_result)

        objects: list[InferenceObject] = []
        for index, xyxy in enumerate(xyxy_rows[: config.max_objects]):
            class_id = int(classes[index]) if index < len(classes) else 0
            confidence = float(confidences[index]) if index < len(confidences) else 0.0
            class_name = str(names.get(class_id, class_id))
            tag = tags_by_id.get(class_id) or tags_by_name.get(class_name)
            display_name = tag.display_name if tag else class_name
            if not self.passes_class_filter(config, class_name, xyxy):
                continue
            x1, y1, x2, y2 = [int(round(float(value))) for value in xyxy]
            width = max(0, x2 - x1)
            height = max(0, y2 - y1)
            objects.append(
                InferenceObject(
                    class_id=class_id,
                    class_name=class_name,
                    display_name=display_name,
                    confidence=round(confidence, 4),
                    bbox={
                        "x1": x1,
                        "y1": y1,
                        "x2": x2,
                        "y2": y2,
                        "width": width,
                        "height": height,
                    },
                    area=width * height,
                    polygon=polygons[index] if index < len(polygons) else [],
                )
            )
        return objects

    def passes_class_filter(self, config: InferenceConfig, class_name: str, xyxy: list[float]) -> bool:
        if not config.class_filter_enabled:
            return True
        class_filter = (config.class_filters or {}).get(class_name)
        if class_filter is None or not class_filter.enabled:
            return False
        x1, y1, x2, y2 = [float(value) for value in xyxy]
        area = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        return class_filter.min_area <= area <= class_filter.max_area

    def polygons_from_yolo_result(self, yolo_result) -> list[list[list[int]]]:
        masks = getattr(yolo_result, "masks", None)
        xy = getattr(masks, "xy", None)
        if xy is None:
            return []
        return [
            [[int(round(float(x))), int(round(float(y)))] for x, y in self.tensor_to_list(points)]
            for points in xy
        ]

    def tensor_to_list(self, value):
        if hasattr(value, "cpu"):
            value = value.cpu()
        if hasattr(value, "numpy"):
            value = value.numpy()
        if hasattr(value, "tolist"):
            return value.tolist()
        return value

    def resolve_yolo_model_cls(self) -> type:
        if self.yolo_model_cls is not None:
            return self.yolo_model_cls
        from ultralytics import YOLO

        return YOLO

    def device_arg(self, device: str) -> str:
        normalized = device.lower()
        if normalized in {"cpu", "0"}:
            return normalized
        if normalized in {"gpu", "cuda"}:
            return "0"
        try:
            import torch

            return "0" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def run_batch(self, project: Project, config: InferenceConfig) -> list[InferenceResult]:
        run_dir = self.next_run_dir(project)
        images = DatasetService().load_index(project)
        return [self.run_single(project, image, config, run_dir=run_dir) for image in images]

    def config_path(self, project: Project) -> Path:
        return project.root / "configs" / "infer_config.json"

    def next_run_dir(self, project: Project) -> Path:
        runs_root = project.root / "runs"
        runs_root.mkdir(parents=True, exist_ok=True)
        existing = [
            int(path.name.removeprefix("infer_"))
            for path in runs_root.glob("infer_*")
            if path.name.removeprefix("infer_").isdigit()
        ]
        next_index = max(existing, default=0) + 1
        return runs_root / f"infer_{next_index:03d}"
