from __future__ import annotations

import json
import time
from contextlib import nullcontext
from pathlib import Path
from typing import Callable

from PIL import Image

from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.inference import InferenceConfig, InferenceObject, InferenceResult
from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.module_storage import module_path
from ai_defect_studio.services.run_state_service import RunStateService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.execution_lock import GpuExecutionLock


class InferenceService:
    def __init__(self, yolo_model_cls: type | None = None) -> None:
        self.yolo_model_cls = yolo_model_cls

    def save_config(
        self, project: Project, config: InferenceConfig, module_id: str | None = None
    ) -> None:
        path = self.config_path(project, module_id=module_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(config.to_dict(), file, ensure_ascii=False, indent=2)
            file.write("\n")

    def load_config(self, project: Project, module_id: str | None = None) -> InferenceConfig:
        path = self.config_path(project, module_id=module_id)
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
        module_id: str | None = None,
        task_type: TaskType | None = None,
        roi: tuple[int, int, int, int] | None = None,
        model=None,
    ) -> InferenceResult:
        start = time.perf_counter()
        self.save_config(project, config, module_id=module_id)
        owns_run = run_dir is None
        run_dir = run_dir or self.next_run_dir(project, module_id=module_id)
        results_dir = run_dir / "results"
        results_dir.mkdir(parents=True, exist_ok=True)

        model_path = Path(config.model_path) if config.model_path else self.default_model_path(project, module_id)
        if not model_path.is_file():
            raise FileNotFoundError(f"未找到可用模型：{model_path}")
        self.ensure_model_usable(project, module_id, model_path)
        config.model_path = str(model_path)
        state_service = RunStateService()
        if owns_run:
            state_service.write(
                run_dir,
                "running",
                kind="inference",
                module_id=module_id,
                task_type=(task_type or project.task_type).value,
                model_path=str(model_path),
                image_count=1,
            )
        try:
            lock_context = (
                self.execution_context(
                    project,
                    config.device,
                    f"单张推理 {module_id or project.name}",
                )
                if model is None
                else nullcontext()
            )
            with lock_context:
                result = self.run_ultralytics_single(
                    project,
                    image,
                    config,
                    results_dir,
                    start,
                    module_id=module_id,
                    task_type=task_type,
                    roi=roi,
                    model=model,
                )
            if owns_run:
                state_service.write(
                    run_dir,
                    "completed",
                    image_count=1,
                    ng_count=int(result.result == "NG"),
                )
                if module_id is not None:
                    ArtifactStateService().mark_inference_ready(project, module_id, run_dir)
            return result
        except Exception as exc:
            if owns_run:
                state_service.write(run_dir, "failed", error=str(exc))
            raise

    def run_ultralytics_single(
        self,
        project: Project,
        image: ImageItem,
        config: InferenceConfig,
        results_dir: Path,
        start: float,
        module_id: str | None = None,
        task_type: TaskType | None = None,
        roi: tuple[int, int, int, int] | None = None,
        model=None,
    ) -> InferenceResult:
        if model is None:
            model_cls = self.resolve_yolo_model_cls()
            model = model_cls(str(Path(config.model_path)))
        source_path, applied_roi = self.prepare_source(project, image, module_id, roi)
        predictions = model.predict(
            source=str(source_path),
            imgsz=config.input_size,
            conf=config.feature_threshold,
            iou=config.iou_threshold,
            device=self.device_arg(config.device),
            verbose=False,
            save=False,
        )
        effective_task_type = task_type or project.task_type
        objects = self.objects_from_yolo_result(
            project,
            predictions[0],
            config,
            module_id=module_id,
            task_type=effective_task_type,
            roi=applied_roi or (0, 0, int(image.width or 0), int(image.height or 0)),
        )
        result_value = self.result_value(effective_task_type, objects)
        result = InferenceResult(
            task_type=effective_task_type.value,
            result=result_value,
            image_name=image.file_name,
            image_width=image.width or 0,
            image_height=image.height or 0,
            inference_time_ms=round((time.perf_counter() - start) * 1000, 3),
            objects=objects,
            image_id=image.image_id,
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
        module_id: str | None = None,
        task_type: TaskType | None = None,
        roi: tuple[int, int, int, int] | None = None,
    ) -> list[InferenceObject]:
        effective_task_type = task_type or project.task_type
        if effective_task_type == TaskType.CLASSIFY:
            return self.classification_objects(
                project,
                yolo_result,
                config,
                module_id=module_id,
                roi=roi,
            )
        boxes = getattr(yolo_result, "boxes", None)
        if boxes is None:
            return []

        xyxy_rows = self.tensor_to_list(getattr(boxes, "xyxy", []))
        confidences = self.tensor_to_list(getattr(boxes, "conf", []))
        classes = self.tensor_to_list(getattr(boxes, "cls", []))
        names = getattr(yolo_result, "names", {}) or {}
        tags = TagService().list_tags(project, module_id=module_id)
        tags_by_id = {index: tag for index, tag in enumerate(tags)}
        tags_by_name = {tag.name: tag for tag in tags_by_id.values()}
        polygons = self.polygons_from_yolo_result(yolo_result)

        objects: list[InferenceObject] = []
        for index, xyxy in enumerate(xyxy_rows[: config.max_objects]):
            class_id = int(classes[index]) if index < len(classes) else 0
            confidence = float(confidences[index]) if index < len(confidences) else 0.0
            class_name = str(names.get(class_id, class_id))
            tag = tags_by_name.get(class_name) or tags_by_id.get(class_id)
            display_name = tag.display_name if tag else class_name
            if not self.passes_class_filter(config, class_name, xyxy):
                continue
            offset_x, offset_y = (roi[0], roi[1]) if roi is not None else (0, 0)
            x1, y1, x2, y2 = [int(round(float(value))) for value in xyxy]
            x1 += offset_x
            x2 += offset_x
            y1 += offset_y
            y2 += offset_y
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
                    polygon=[
                        [point[0] + offset_x, point[1] + offset_y]
                        for point in (polygons[index] if index < len(polygons) else [])
                    ],
                )
            )
        return objects

    def classification_objects(
        self,
        project: Project,
        yolo_result,
        config: InferenceConfig,
        module_id: str | None = None,
        roi: tuple[int, int, int, int] | None = None,
    ) -> list[InferenceObject]:
        probs = getattr(yolo_result, "probs", None)
        if probs is None:
            return []
        class_id = int(getattr(probs, "top1", 0))
        confidence_value = getattr(probs, "top1conf", 0.0)
        if hasattr(confidence_value, "item"):
            confidence_value = confidence_value.item()
        confidence = float(confidence_value)
        names = getattr(yolo_result, "names", {}) or {}
        class_name = str(names.get(class_id, class_id))
        if confidence < config.feature_threshold:
            return []
        if config.class_filter_enabled:
            class_filter = (config.class_filters or {}).get(class_name)
            if class_filter is None or not class_filter.enabled:
                return []
        tags = sorted(
            TagService().list_tags(project, module_id=module_id),
            key=lambda item: item.name,
        )
        tags_by_id = {index: tag for index, tag in enumerate(tags)}
        tag = next((item for item in tags if item.name == class_name), None)
        tag = tag or tags_by_id.get(class_id)
        display_name = tag.display_name if tag is not None else class_name
        x, y, width, height = roi or (0, 0, 0, 0)
        return [
            InferenceObject(
                class_id=class_id,
                class_name=class_name,
                display_name=display_name,
                confidence=round(confidence, 4),
                bbox={
                    "x1": x,
                    "y1": y,
                    "x2": x + width,
                    "y2": y + height,
                    "width": width,
                    "height": height,
                },
                area=width * height,
                polygon=[],
            )
        ]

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

    def run_batch(
        self,
        project: Project,
        config: InferenceConfig,
        module_id: str | None = None,
        task_type: TaskType | None = None,
        roi: tuple[int, int, int, int] | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
        image_ids: set[str] | None = None,
    ) -> list[InferenceResult]:
        run_dir = self.next_run_dir(project, module_id=module_id)
        images = DatasetService().load_index(project)
        if image_ids is not None:
            images = [image for image in images if image.image_id in image_ids]
        if not images:
            raise ValueError("没有可用于本次推理的图片。")
        model_path = Path(config.model_path) if config.model_path else self.default_model_path(project, module_id)
        if not model_path.is_file():
            raise FileNotFoundError(f"未找到可用模型：{model_path}")
        self.ensure_model_usable(project, module_id, model_path)
        config.model_path = str(model_path)
        self.save_config(project, config, module_id=module_id)
        effective_task_type = task_type or project.task_type
        state_service = RunStateService()
        state_service.write(
            run_dir,
            "running",
            kind="inference",
            module_id=module_id,
            task_type=effective_task_type.value,
            model_path=str(model_path),
            image_count=len(images),
        )
        try:
            lock_context = self.execution_context(
                project,
                config.device,
                f"批量推理 {module_id or project.name}",
                wait_callback=(
                    (lambda message: progress_callback(1, message))
                    if progress_callback is not None
                    else None
                ),
            )
            with lock_context:
                model = self.resolve_yolo_model_cls()(str(model_path))
                if progress_callback is not None:
                    progress_callback(2, f"已加载模型，准备推理 {len(images)} 张图片")
                results: list[InferenceResult] = []
                for index, image in enumerate(images, start=1):
                    results.append(
                        self.run_single(
                            project,
                            image,
                            config,
                            run_dir=run_dir,
                            module_id=module_id,
                            task_type=effective_task_type,
                            roi=roi,
                            model=model,
                        )
                    )
                    if progress_callback is not None:
                        progress_callback(
                            max(2, int(index / len(images) * 100)),
                            f"已完成 {index}/{len(images)} 张图片",
                        )
            payload = {
                "module_id": module_id,
                "task_type": effective_task_type.value,
                "model_path": config.model_path,
                "image_count": len(results),
                "ng_count": sum(1 for result in results if result.result == "NG"),
                "results": [result.to_dict() for result in results],
            }
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "summary.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            state_service.write(
                run_dir,
                "completed",
                image_count=len(results),
                ng_count=payload["ng_count"],
                summary=str(run_dir / "summary.json"),
            )
            if module_id is not None:
                ArtifactStateService().mark_inference_ready(project, module_id, run_dir)
            return results
        except Exception as exc:
            state_service.write(run_dir, "failed", error=str(exc))
            raise

    def config_path(self, project: Project, module_id: str | None = None) -> Path:
        return module_path(project, module_id, "configs", "infer_config.json")

    def next_run_dir(self, project: Project, module_id: str | None = None) -> Path:
        runs_root = module_path(project, module_id, "runs")
        runs_root.mkdir(parents=True, exist_ok=True)
        existing = [
            int(path.name.removeprefix("infer_"))
            for path in runs_root.glob("infer_*")
            if path.name.removeprefix("infer_").isdigit()
        ]
        next_index = max(existing, default=0) + 1
        return runs_root / f"infer_{next_index:03d}"

    def default_model_path(self, project: Project, module_id: str | None = None) -> Path:
        return module_path(project, module_id, "models", "best.pt")

    def ensure_model_usable(
        self,
        project: Project,
        module_id: str | None,
        model_path: Path,
    ) -> None:
        if module_id is None:
            return
        default_path = self.default_model_path(project, module_id).resolve()
        if model_path.resolve() != default_path:
            return
        state_service = ArtifactStateService()
        if state_service.model_is_stale(project, module_id):
            reason = state_service.stale_reason(project, module_id)
            raise RuntimeError(f"当前模块模型已过期（{reason}），请重新训练后再推理。")

    def execution_context(
        self,
        project: Project,
        device: str,
        operation: str,
        wait_callback: Callable[[str], None] | None = None,
    ):
        return (
            GpuExecutionLock(
                project,
                operation,
                wait_callback=wait_callback,
            )
            if self.device_arg(device) != "cpu"
            else nullcontext()
        )

    def prepare_source(
        self,
        project: Project,
        image: ImageItem,
        module_id: str | None,
        roi: tuple[int, int, int, int] | None,
    ) -> tuple[Path, tuple[int, int, int, int] | None]:
        source_path = project.root / image.relative_path
        if roi is None:
            return source_path, None
        image_width = int(image.width or 1)
        image_height = int(image.height or 1)
        x = max(0, min(int(roi[0]), image_width - 1))
        y = max(0, min(int(roi[1]), image_height - 1))
        width = max(1, min(int(roi[2]), image_width - x))
        height = max(1, min(int(roi[3]), image_height - y))
        applied_roi = (x, y, width, height)
        input_dir = module_path(project, module_id, "inference", "inputs")
        input_dir.mkdir(parents=True, exist_ok=True)
        destination = input_dir / f"{image.image_id}.png"
        with Image.open(source_path) as source:
            source.crop((x, y, x + width, y + height)).save(destination)
        return destination, applied_roi

    def result_value(self, task_type: TaskType, objects: list[InferenceObject]) -> str:
        if not objects:
            return "OK"
        if task_type == TaskType.CLASSIFY:
            normal_names = {"ok", "good", "normal", "pass", "合格", "正常"}
            return "OK" if objects[0].class_name.strip().lower() in normal_names else "NG"
        return "NG"
