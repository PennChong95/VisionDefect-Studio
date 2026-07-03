from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ai_defect_studio.domain.annotation import Annotation, AnnotationType
from ai_defect_studio.domain.evaluation import ErrorSample, EvaluationMetrics, EvaluationReport
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.dataset_service import DatasetService


class EvaluationService:
    def evaluate_latest_run(self, project: Project) -> EvaluationReport:
        images = DatasetService().load_index(project)
        if not images:
            raise ValueError("Cannot evaluate project without images.")

        result_dir = self.latest_result_dir(project)
        report_dir = self.next_report_dir(project)
        report_dir.mkdir(parents=True, exist_ok=True)

        true_positives = 0
        false_positives = 0
        false_negatives = 0
        confusion_matrix: dict[str, dict[str, int]] = {}
        error_samples: list[ErrorSample] = []

        annotation_service = AnnotationService()
        for image in images:
            annotations = annotation_service.list_annotations(project, image)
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
            map50=round(precision * recall, 6),
            true_positives=true_positives,
            false_positives=false_positives,
            false_negatives=false_negatives,
        )
        report = EvaluationReport(
            report_dir=report_dir,
            metrics=metrics,
            confusion_matrix=confusion_matrix,
            error_samples=error_samples,
        )
        self._write_report(report)
        return report

    def latest_result_dir(self, project: Project) -> Path | None:
        infer_runs = sorted(project.root.glob("runs/infer_*"))
        if not infer_runs:
            return None
        result_dir = infer_runs[-1] / "results"
        return result_dir if result_dir.is_dir() else None

    def next_report_dir(self, project: Project) -> Path:
        runs_root = project.root / "runs"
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

    def _write_report(self, report: EvaluationReport) -> None:
        (report.report_dir / "evaluation_report.json").write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (report.report_dir / "error_samples.json").write_text(
            json.dumps([sample.to_dict() for sample in report.error_samples], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self._write_confusion_matrix(report)
        self._write_curve(report.report_dir / "pr_curve.csv", "precision", report.metrics.precision, report.metrics.recall)
        self._write_curve(report.report_dir / "f1_curve.csv", "f1", report.metrics.f1, report.metrics.f1)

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

    def _write_curve(self, path: Path, column_name: str, value: float, companion: float) -> None:
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["threshold", column_name, "companion"])
            for threshold in [0.25, 0.50, 0.75]:
                writer.writerow([threshold, value, companion])
