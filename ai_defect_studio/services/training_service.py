from __future__ import annotations

import csv
import json
import shutil
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable

from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.domain.training import TrainConfig, TrainRun
from ai_defect_studio.services.dataset_service import SUPPORTED_IMAGE_EXTENSIONS
from ai_defect_studio.services.module_dataset_service import ModuleDatasetService
from ai_defect_studio.services.module_storage import module_path
from ai_defect_studio.services.run_state_service import RunStateService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.execution_lock import GpuExecutionLock


class TrainingService:
    def __init__(self, yolo_model_cls: type | None = None) -> None:
        self.yolo_model_cls = yolo_model_cls

    def save_config(
        self, project: Project, config: TrainConfig, module_id: str | None = None
    ) -> None:
        path = self.config_path(project, module_id=module_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(config.to_dict(), file, ensure_ascii=False, indent=2)
            file.write("\n")

    def load_config(self, project: Project, module_id: str | None = None) -> TrainConfig:
        path = self.config_path(project, module_id=module_id)
        if not path.exists():
            return TrainConfig.default()
        with path.open("r", encoding="utf-8") as file:
            return TrainConfig.from_dict(json.load(file))

    def prepare_dataset_yaml(
        self,
        project: Project,
        module_id: str | None = None,
        task_type: TaskType | None = None,
        roi: tuple[int, int, int, int] | None = None,
        config: TrainConfig | None = None,
    ) -> Path:
        if module_id is not None:
            split_config = config or TrainConfig.default()
            result = ModuleDatasetService().prepare(
                project,
                module_id,
                task_type or project.task_type,
                roi=roi,
                ratios=(
                    float(split_config.split_train),
                    float(split_config.split_val),
                    float(split_config.split_test),
                ),
                seed=int(split_config.split_seed),
            )
            return result.root if task_type == TaskType.CLASSIFY else result.yaml_path
        path = project.root / "configs" / "dataset.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        tags = TagService().list_tags(project)
        names = ", ".join(f"{tag.id}: {tag.name}" for tag in tags)
        if not names:
            names = "0: defect"
        content = "\n".join(
            [
                f"path: {project.root.as_posix()}",
                "train: images/train",
                "val: images/val",
                "test: images/test",
                f"names: {{{names}}}",
                "",
            ]
        )
        path.write_text(content, encoding="utf-8")
        return path

    def start_training(
        self,
        project: Project,
        config: TrainConfig,
        module_id: str | None = None,
        task_type: TaskType | None = None,
        roi: tuple[int, int, int, int] | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> TrainRun:
        effective_task_type = task_type or project.task_type
        self.save_config(project, config, module_id=module_id)
        if progress_callback is not None:
            progress_callback(2, "正在校验标注并生成训练数据集")
        dataset_yaml = self.prepare_dataset_yaml(
            project,
            module_id=module_id,
            task_type=effective_task_type,
            roi=roi,
            config=config,
        )
        run_dir = self.next_run_dir(project, module_id=module_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        if not self.is_ultralytics_dataset_ready(
            project,
            module_id=module_id,
            task_type=effective_task_type,
        ):
            raise ValueError("训练数据集未准备完成，请先检查标注和数据划分。")
        return self.start_ultralytics_training(
            project,
            config,
            run_dir,
            dataset_yaml=dataset_yaml,
            module_id=module_id,
            task_type=effective_task_type,
            progress_callback=progress_callback,
        )

    def start_ultralytics_training(
        self,
        project: Project,
        config: TrainConfig,
        run_dir: Path,
        dataset_yaml: Path | None = None,
        module_id: str | None = None,
        task_type: TaskType | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> TrainRun:
        effective_task_type = task_type or project.task_type
        model_name = self.model_name_for(project, config, task_type=effective_task_type)
        state_service = RunStateService()
        state_service.write(
            run_dir,
            "running",
            kind="training",
            module_id=module_id,
            task_type=effective_task_type.value,
            model=model_name,
            dataset=str(dataset_yaml or ""),
        )
        try:
            device = self.device_arg(config.device)
            lock_context = (
                GpuExecutionLock(
                    project,
                    f"训练 {module_id or project.name}",
                    wait_callback=(
                        (lambda message: progress_callback(5, message))
                        if progress_callback is not None
                        else None
                    ),
                )
                if device != "cpu"
                else nullcontext()
            )
            with lock_context:
                model_cls = self.resolve_yolo_model_cls()
                model = model_cls(model_name)
                if progress_callback is not None:
                    progress_callback(8, f"已加载模型 {model_name}")
                if progress_callback is not None and hasattr(model, "add_callback"):
                    def report_epoch(trainer) -> None:
                        epoch = int(getattr(trainer, "epoch", 0)) + 1
                        epochs = max(1, int(getattr(trainer, "epochs", config.epochs)))
                        percent = min(95, 8 + int(epoch / epochs * 87))
                        progress_callback(percent, f"训练轮次 {epoch}/{epochs}")

                    model.add_callback("on_train_epoch_end", report_epoch)

                augmentation = config.augmentation or TrainConfig.default().augmentation
                result = model.train(
                    data=str(dataset_yaml or self.prepare_dataset_yaml(project)),
                    imgsz=config.image_size,
                    epochs=config.epochs,
                    batch=config.batch_size,
                    device=device,
                    workers=config.workers,
                    lr0=config.learning_rate,
                    patience=config.early_stop_patience,
                    project=str(run_dir.parent),
                    name=run_dir.name,
                    exist_ok=True,
                    flipud=0.5 if augmentation.vertical_flip else 0.0,
                    fliplr=0.5 if augmentation.horizontal_flip else 0.0,
                    degrees=max(abs(augmentation.rotate_angle_min), abs(augmentation.rotate_angle_max))
                    if augmentation.light_rotate
                    else 0.0,
                    translate=max(augmentation.translate_x, augmentation.translate_y)
                    if augmentation.translate
                    else 0.0,
                    scale=max(abs(1.0 - augmentation.scale_min), abs(augmentation.scale_max - 1.0))
                    if augmentation.scale
                    else 0.0,
                )
            save_dir = Path(getattr(result, "save_dir", run_dir))
            metrics = self.read_ultralytics_metrics(
                save_dir / "results.csv", task_type=effective_task_type
            )

            models_dir = module_path(project, module_id, "models")
            models_dir.mkdir(parents=True, exist_ok=True)
            weights_dir = save_dir / "weights"
            for name in ["best.pt", "last.pt"]:
                source = weights_dir / name
                if source.exists():
                    shutil.copy2(source, models_dir / name)
            best_model = models_dir / "best.pt"
            if not best_model.is_file():
                raise RuntimeError("训练已结束，但 Ultralytics 未生成 best.pt。")
            if module_id is not None:
                ArtifactStateService().mark_model_ready(project, module_id, best_model)

            (run_dir / "train.log").write_text(
                "\n".join(
                    [
                        "AI Defect Studio Ultralytics training adapter",
                        f"model={model_name}",
                        f"epochs={config.epochs}",
                        f"batch_size={config.batch_size}",
                        f"device={self.device_arg(config.device)}",
                        "status=completed",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            state_service.write(
                run_dir,
                "completed",
                save_dir=str(save_dir),
                best_model=str(best_model),
                metrics=metrics,
            )
            if progress_callback is not None:
                progress_callback(100, "训练完成")
            return TrainRun(run_dir=save_dir, status="completed", metrics=metrics)
        except Exception as exc:
            state_service.write(run_dir, "failed", error=str(exc))
            raise

    def resolve_yolo_model_cls(self) -> type:
        if self.yolo_model_cls is not None:
            return self.yolo_model_cls
        from ultralytics import YOLO

        return YOLO

    def model_name_for(
        self,
        project: Project,
        config: TrainConfig,
        task_type: TaskType | None = None,
    ) -> str:
        size = {
            "simple": "yolo11n",
            "complex": "yolo11s",
            "custom": "yolo11n",
        }.get(config.model_arch, "yolo11n")
        suffix = {
            TaskType.DETECT: "",
            TaskType.SEGMENT: "-seg",
            TaskType.SEMANTIC: "-seg",
            TaskType.CLASSIFY: "-cls",
            TaskType.MIXED: "",
        }.get(task_type or project.task_type, "")
        extension = ".pt" if config.pretrained else ".yaml"
        return f"{size}{suffix}{extension}"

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

    def is_ultralytics_dataset_ready(
        self,
        project: Project,
        module_id: str | None = None,
        task_type: TaskType | None = None,
    ) -> bool:
        effective_task_type = task_type or project.task_type
        if module_id is not None and effective_task_type == TaskType.CLASSIFY:
            dataset_root = module_path(project, module_id, "dataset")
            return self.has_images(dataset_root / "train") and self.has_images(dataset_root / "val")
        if module_id is not None:
            dataset_root = module_path(project, module_id, "dataset")
            train_images = dataset_root / "images" / "train"
            val_images = dataset_root / "images" / "val"
            labels_root = dataset_root / "labels"
        else:
            train_images = project.root / "images" / "train"
            val_images = project.root / "images" / "val"
            labels_root = project.root / "labels"
        if not self.has_images(train_images) or not self.has_images(val_images):
            return False
        if effective_task_type in {TaskType.DETECT, TaskType.SEGMENT, TaskType.SEMANTIC, TaskType.MIXED}:
            return (labels_root / "train").is_dir() and (labels_root / "val").is_dir()
        return True

    def has_images(self, folder: Path) -> bool:
        if not folder.is_dir():
            return False
        return any(path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS for path in folder.rglob("*"))

    def read_ultralytics_metrics(
        self, path: Path, task_type: TaskType | None = None
    ) -> dict[str, float]:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        if not rows:
            return {}
        row: dict[str, Any] = rows[-1]
        if task_type == TaskType.CLASSIFY:
            return {
                "accuracy_top1": self.metric_value(row, "metrics/accuracy_top1"),
                "accuracy_top5": self.metric_value(row, "metrics/accuracy_top5"),
                "val_loss": self.metric_value(row, "val/loss"),
            }
        suffix = "M" if task_type in {TaskType.SEGMENT, TaskType.SEMANTIC} else "B"
        return {
            "precision": self.metric_value(row, f"metrics/precision({suffix})", "precision"),
            "recall": self.metric_value(row, f"metrics/recall({suffix})", "recall"),
            "mAP50": self.metric_value(row, f"metrics/mAP50({suffix})", "mAP50"),
            "mAP50-95": self.metric_value(row, f"metrics/mAP50-95({suffix})", "mAP50-95"),
        }

    def metric_value(self, row: dict[str, Any], *keys: str) -> float:
        for key in keys:
            value = row.get(key)
            if value not in {None, ""}:
                return float(value)
        return 0.0

    def config_path(self, project: Project, module_id: str | None = None) -> Path:
        return module_path(project, module_id, "configs", "train_config.json")

    def next_run_dir(self, project: Project, module_id: str | None = None) -> Path:
        runs_root = module_path(project, module_id, "runs")
        runs_root.mkdir(parents=True, exist_ok=True)
        existing = [
            int(path.name.removeprefix("train_"))
            for path in runs_root.glob("train_*")
            if path.name.removeprefix("train_").isdigit()
        ]
        next_index = max(existing, default=0) + 1
        return runs_root / f"train_{next_index:03d}"
