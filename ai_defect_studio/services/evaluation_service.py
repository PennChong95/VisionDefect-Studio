from __future__ import annotations

import csv
import json
import shutil
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable

from ai_defect_studio.domain.annotation import Annotation, AnnotationType
from ai_defect_studio.domain.evaluation import ErrorSample, EvaluationMetrics, EvaluationReport
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.execution_lock import GpuExecutionLock
from ai_defect_studio.services.module_storage import module_path
from ai_defect_studio.services.training_service import TrainingService


class EvaluationService:
    def __init__(self, yolo_model_cls: type | None = None) -> None:
        self.yolo_model_cls = yolo_model_cls

    def evaluate_latest_run(
        self,
        project: Project,
        module_id: str | None = None,
        task_type: TaskType | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> EvaluationReport:
        images = DatasetService().load_index(project)
        if not images:
            raise ValueError("Cannot evaluate project without images.")

        result_dir = self.latest_result_dir(project, module_id=module_id)
        report_dir = self.next_report_dir(project, module_id=module_id)
        report_dir.mkdir(parents=True, exist_ok=True)
        if progress_callback is not None:
            progress_callback(5, "正在对比标注与推理结果")

        true_positives = 0
        false_positives = 0
        false_negatives = 0
        confusion_matrix: dict[str, dict[str, int]] = {}
        error_samples: list[ErrorSample] = []
        scored_predictions: list[tuple[float, bool]] = []
        total_ground_truth = 0

        annotation_service = AnnotationService()
        for image in images:
            annotations = annotation_service.list_annotations(project, image, module_id=module_id)
            total_ground_truth += len(annotations)
            result = self._load_result(result_dir, image)
            predictions = result.get("objects", []) if result else []
            matched_prediction_indexes: set[int] = set()

            for annotation in annotations:
                matched_index = self._find_matching_prediction(annotation, predictions, matched_prediction_indexes)
                expected = annotation.class_name
                if matched_index is None:
                    false_negatives += 1
                    error_samples.append(ErrorSample(kind="missed", image_name=image.file_name, class_name=expected))
                    continue

                matched_prediction_indexes.add(matched_index)
                predicted = str(predictions[matched_index].get("class_name", "unknown"))
                confidence = float(predictions[matched_index].get("confidence", 0.0))
                confusion_matrix.setdefault(expected, {})
                confusion_matrix[expected][predicted] = confusion_matrix[expected].get(predicted, 0) + 1
                if predicted == expected:
                    true_positives += 1
                    scored_predictions.append((confidence, True))
                    if confidence < 0.5:
                        error_samples.append(
                            ErrorSample(
                                kind="low_confidence",
                                image_name=image.file_name,
                                class_name=predicted,
                                confidence=confidence,
                            )
                        )
                else:
                    false_positives += 1
                    false_negatives += 1
                    scored_predictions.append((confidence, False))
                    error_samples.append(
                        ErrorSample(
                            kind="class_error",
                            image_name=image.file_name,
                            class_name=predicted,
                            confidence=confidence,
                        )
                    )

            unmatched_predictions = [
                prediction
                for index, prediction in enumerate(predictions)
                if index not in matched_prediction_indexes
            ]
            for prediction in unmatched_predictions:
                false_positives += 1
                scored_predictions.append((float(prediction.get("confidence", 0.0)), False))
                error_samples.append(
                    ErrorSample(
                        kind="false_positive",
                        image_name=image.file_name,
                        class_name=str(prediction.get("class_name", "unknown")),
                        confidence=float(prediction.get("confidence", 0.0)),
                    )
                )

        precision = self._safe_divide(true_positives, true_positives + false_positives)
        recall = self._safe_divide(true_positives, true_positives + false_negatives)
        f1 = self._safe_divide(2 * precision * recall, precision + recall)
        metrics = EvaluationMetrics(
            precision=round(precision, 6),
            recall=round(recall, 6),
            f1=round(f1, 6),
            map50=round(self._average_precision(scored_predictions, total_ground_truth), 6),
            true_positives=true_positives,
            false_positives=false_positives,
            false_negatives=false_negatives,
        )
        if progress_callback is not None:
            progress_callback(35, "正在运行 Ultralytics 原生验证")
        native_metrics, native_artifact_dir = self.run_native_validation(
            project,
            report_dir,
            module_id=module_id,
            task_type=task_type,
            progress_callback=progress_callback,
        )
        report = EvaluationReport(
            report_dir=report_dir,
            metrics=metrics,
            confusion_matrix=confusion_matrix,
            error_samples=error_samples,
            native_metrics=native_metrics,
        )
        self._write_report(report, scored_predictions, total_ground_truth)
        self._copy_native_artifacts(
            project,
            report.report_dir,
            module_id=module_id,
            source_dir=native_artifact_dir,
        )
        if progress_callback is not None:
            progress_callback(100, "评估完成")
        return report

    def run_native_validation(
        self,
        project: Project,
        report_dir: Path,
        *,
        module_id: str | None,
        task_type: TaskType | None,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> tuple[dict[str, float], Path | None]:
        effective_task = task_type or project.task_type
        if module_id is None:
            return self.latest_native_metrics(project, task_type=effective_task), None
        model_path = module_path(project, module_id, "models", "best.pt")
        dataset_root = module_path(project, module_id, "dataset")
        dataset_path = (
            dataset_root
            if effective_task == TaskType.CLASSIFY
            else dataset_root / "dataset.yaml"
        )
        training_service = TrainingService()
        if not model_path.is_file() or not dataset_path.exists():
            return (
                self.latest_native_metrics(
                    project,
                    module_id=module_id,
                    task_type=effective_task,
                ),
                None,
            )
        artifact_state = ArtifactStateService().load(project, module_id)
        if artifact_state.get("model_status") == "stale":
            reason = str(artifact_state.get("stale_reason", "训练数据已变化"))
            raise RuntimeError(f"当前模块模型已过期：{reason}。请重新训练后再评估。")
        if artifact_state.get("dataset_status") == "stale":
            reason = str(artifact_state.get("stale_reason", "训练数据已变化"))
            raise RuntimeError(f"当前模块数据集已过期：{reason}。请重新检查数据。")

        config = training_service.load_config(project, module_id=module_id)
        device = training_service.device_arg(config.device)
        split = self.validation_split(dataset_root, effective_task)
        lock_context = (
            GpuExecutionLock(
                project,
                f"评估 {module_id}",
                wait_callback=(
                    (lambda message: progress_callback(40, message))
                    if progress_callback is not None
                    else None
                ),
            )
            if device != "cpu"
            else nullcontext()
        )
        with lock_context:
            model_cls = self.resolve_yolo_model_cls()
            model = model_cls(str(model_path))
            result = model.val(
                data=str(dataset_path),
                split=split,
                imgsz=config.image_size,
                batch=config.batch_size,
                device=device,
                workers=config.workers,
                project=str(report_dir / "ultralytics"),
                name="native_validation",
                exist_ok=True,
                plots=True,
                verbose=False,
            )
        result_dir = Path(getattr(result, "save_dir", report_dir / "ultralytics" / "native_validation"))
        return self.native_result_metrics(result, effective_task), result_dir

    def resolve_yolo_model_cls(self) -> type:
        if self.yolo_model_cls is not None:
            return self.yolo_model_cls
        from ultralytics import YOLO

        return YOLO

    def validation_split(self, dataset_root: Path, task_type: TaskType) -> str:
        if task_type == TaskType.CLASSIFY:
            test_root = dataset_root / "test"
            has_test = any(path.is_file() for path in test_root.rglob("*")) if test_root.is_dir() else False
        else:
            test_root = dataset_root / "images" / "test"
            has_test = any(path.is_file() for path in test_root.rglob("*")) if test_root.is_dir() else False
        return "test" if has_test else "val"

    def native_result_metrics(
        self,
        result: object,
        task_type: TaskType,
    ) -> dict[str, float]:
        raw = getattr(result, "results_dict", {})
        if not isinstance(raw, dict):
            return {}
        aliases = {
            "precision": ("metrics/precision(B)", "metrics/precision(M)"),
            "recall": ("metrics/recall(B)", "metrics/recall(M)"),
            "mAP50": ("metrics/mAP50(B)", "metrics/mAP50(M)"),
            "mAP50-95": ("metrics/mAP50-95(B)", "metrics/mAP50-95(M)"),
            "top1": ("metrics/accuracy_top1",),
            "top5": ("metrics/accuracy_top5",),
            "fitness": ("fitness",),
        }
        selected: dict[str, float] = {}
        for display_name, keys in aliases.items():
            for key in keys:
                if key in raw:
                    selected[display_name] = round(float(raw[key]), 6)
                    break
        return selected

    def latest_native_metrics(
        self,
        project: Project,
        module_id: str | None = None,
        task_type: TaskType | None = None,
    ) -> dict[str, float]:
        train_runs = sorted(module_path(project, module_id, "runs").glob("train_*"))
        for run_dir in reversed(train_runs):
            results_path = run_dir / "results.csv"
            if results_path.is_file():
                return TrainingService().read_ultralytics_metrics(
                    results_path, task_type=task_type or project.task_type
                )
        return {}

    def _copy_native_artifacts(
        self,
        project: Project,
        report_dir: Path,
        module_id: str | None = None,
        source_dir: Path | None = None,
    ) -> None:
        if source_dir is None:
            train_runs = sorted(module_path(project, module_id, "runs").glob("train_*"))
            if not train_runs:
                return
            source_dir = train_runs[-1]
        native_dir = report_dir / "ultralytics"
        artifact_names = {
            "results.png",
            "confusion_matrix.png",
            "confusion_matrix_normalized.png",
            "PR_curve.png",
            "P_curve.png",
            "R_curve.png",
            "F1_curve.png",
        }
        if not source_dir.is_dir():
            return
        for source in source_dir.iterdir():
            if source.is_file() and source.name in artifact_names:
                native_dir.mkdir(parents=True, exist_ok=True)
                destination = native_dir / source.name
                if source.resolve() != destination.resolve():
                    shutil.copy2(source, destination)

    def latest_report(
        self,
        project: Project,
        module_id: str | None = None,
    ) -> EvaluationReport | None:
        runs_root = module_path(project, module_id, "runs")
        report_dirs = sorted(runs_root.glob("eval_*"))
        for report_dir in reversed(report_dirs):
            report_path = report_dir / "evaluation_report.json"
            if report_path.is_file():
                data = json.loads(report_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return EvaluationReport.from_dict(report_dir, data)
        return None

    def latest_result_dir(self, project: Project, module_id: str | None = None) -> Path | None:
        infer_runs = sorted(module_path(project, module_id, "runs").glob("infer_*"))
        if not infer_runs:
            return None
        result_dir = infer_runs[-1] / "results"
        return result_dir if result_dir.is_dir() else None

    def next_report_dir(self, project: Project, module_id: str | None = None) -> Path:
        runs_root = module_path(project, module_id, "runs")
        runs_root.mkdir(parents=True, exist_ok=True)
        existing = [
            int(path.name.removeprefix("eval_"))
            for path in runs_root.glob("eval_*")
            if path.name.removeprefix("eval_").isdigit()
        ]
        next_index = max(existing, default=0) + 1
        return runs_root / f"eval_{next_index:03d}"

    def _load_result(self, result_dir: Path | None, image: ImageItem) -> dict[str, Any]:
        if result_dir is None:
            return {}
        path = result_dir / f"{image.image_id}.json"
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def _find_matching_prediction(
        self,
        annotation: Annotation,
        predictions: list[dict[str, Any]],
        used_indexes: set[int],
    ) -> int | None:
        for index, prediction in enumerate(predictions):
            if index in used_indexes:
                continue
            if annotation.type == AnnotationType.BBOX and annotation.bbox is not None:
                prediction_bbox = prediction.get("bbox", {})
                predicted_bbox = [
                    int(prediction_bbox.get("x1", 0)),
                    int(prediction_bbox.get("y1", 0)),
                    int(prediction_bbox.get("x2", 0)),
                    int(prediction_bbox.get("y2", 0)),
                ]
                if self._iou(annotation.bbox, predicted_bbox) >= 0.5:
                    return index
            elif str(prediction.get("class_name", "")) == annotation.class_name:
                return index
        return None

    def _iou(self, first: list[int], second: list[int]) -> float:
        x_left = max(first[0], second[0])
        y_top = max(first[1], second[1])
        x_right = min(first[2], second[2])
        y_bottom = min(first[3], second[3])
        if x_right <= x_left or y_bottom <= y_top:
            return 0.0
        intersection = (x_right - x_left) * (y_bottom - y_top)
        first_area = (first[2] - first[0]) * (first[3] - first[1])
        second_area = (second[2] - second[0]) * (second[3] - second[1])
        return self._safe_divide(intersection, first_area + second_area - intersection)

    def _safe_divide(self, numerator: float, denominator: float) -> float:
        return numerator / denominator if denominator else 0.0

    def _write_report(
        self,
        report: EvaluationReport,
        scored_predictions: list[tuple[float, bool]],
        total_ground_truth: int,
    ) -> None:
        (report.report_dir / "evaluation_report.json").write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (report.report_dir / "error_samples.json").write_text(
            json.dumps([sample.to_dict() for sample in report.error_samples], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self._write_confusion_matrix(report)
        self._write_curves(report.report_dir, scored_predictions, total_ground_truth)

    def _write_confusion_matrix(self, report: EvaluationReport) -> None:
        labels = sorted(
            set(report.confusion_matrix.keys())
            | {predicted for row in report.confusion_matrix.values() for predicted in row.keys()}
        )
        with (report.report_dir / "confusion_matrix.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["actual/predicted", *labels])
            for actual in labels:
                writer.writerow([actual, *[report.confusion_matrix.get(actual, {}).get(predicted, 0) for predicted in labels]])

    def _average_precision(
        self,
        scored_predictions: list[tuple[float, bool]],
        total_ground_truth: int,
    ) -> float:
        if total_ground_truth <= 0:
            return 0.0
        true_positives = 0
        false_positives = 0
        precision_sum = 0.0
        for _confidence, matched in sorted(scored_predictions, reverse=True):
            if matched:
                true_positives += 1
                precision_sum += true_positives / (true_positives + false_positives)
            else:
                false_positives += 1
        return precision_sum / total_ground_truth

    def _write_curves(
        self,
        report_dir: Path,
        scored_predictions: list[tuple[float, bool]],
        total_ground_truth: int,
    ) -> None:
        rows: list[tuple[float, float, float, float]] = []
        for index in range(21):
            threshold = index / 20
            selected = [matched for confidence, matched in scored_predictions if confidence >= threshold]
            tp = sum(1 for matched in selected if matched)
            fp = sum(1 for matched in selected if not matched)
            fn = max(0, total_ground_truth - tp)
            precision = self._safe_divide(tp, tp + fp)
            recall = self._safe_divide(tp, tp + fn)
            f1 = self._safe_divide(2 * precision * recall, precision + recall)
            rows.append((threshold, precision, recall, f1))
        with (report_dir / "pr_curve.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["threshold", "precision", "recall"])
            writer.writerows((threshold, precision, recall) for threshold, precision, recall, _f1 in rows)
        with (report_dir / "f1_curve.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["threshold", "f1"])
            writer.writerows((threshold, f1) for threshold, _precision, _recall, f1 in rows)
