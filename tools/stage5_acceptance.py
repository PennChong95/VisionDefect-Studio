from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import os
import platform
import sys
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from PIL import Image, ImageDraw

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.inference import InferenceConfig
from ai_defect_studio.domain.model_export import ExportConfig
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.domain.training import TrainConfig
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.model_export_service import ModelExportService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.run_state_service import RunStateService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.training_service import TrainingService
from ai_defect_studio.services.workflow_execution_service import WorkflowExecutionService
from ai_defect_studio.services.workflow_service import WorkflowService


TASK_LABELS = {
    TaskType.DETECT: "detect",
    TaskType.SEGMENT: "segment",
    TaskType.CLASSIFY: "classify",
}


def emit(message: str) -> None:
    print(f"[stage5] {message}", flush=True)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run real Stage 5 Detect/Segment/Classify acceptance checks."
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--weights-dir", type=Path)
    parser.add_argument("--device", default="gpu", choices=["auto", "gpu", "cpu"])
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--image-size", type=int, default=96)
    return parser.parse_args(argv)


def environment_payload() -> dict[str, Any]:
    import onnx
    import onnxruntime
    import torch
    import ultralytics

    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "torch": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_device": (
            torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu"
        ),
        "ultralytics": ultralytics.__version__,
        "onnx": onnx.__version__,
        "onnxruntime": onnxruntime.__version__,
    }


def create_source_images(source_dir: Path) -> None:
    source_dir.mkdir(parents=True, exist_ok=True)
    for index in range(8):
        is_ng = index % 2 == 1
        image = Image.new("RGB", (128, 128), (224, 228, 232))
        draw = ImageDraw.Draw(image)
        draw.rectangle((8, 8, 119, 119), outline=(52, 61, 72), width=3)
        offset = (index % 4) * 2
        color = (210, 55, 65) if is_ng else (45, 165, 105)
        draw.rectangle((38 + offset, 34, 88 + offset, 88), fill=color)
        draw.ellipse((52 + offset, 48, 74 + offset, 70), fill=(245, 245, 245))
        draw.text((12, 104), f"sample-{index}", fill=(30, 35, 40))
        image.save(source_dir / f"sample_{index}.png")


def configure_project(output_root: Path):
    project = ProjectService().create_project(
        output_root / "workspace",
        "Stage5Acceptance",
        TaskType.DETECT,
    )
    source_dir = output_root / "source"
    create_source_images(source_dir)
    images = ImageBrowserModel(project).import_folder(source_dir)

    workflow_service = WorkflowService()
    workflow = workflow_service.load_or_create(project)
    detect = workflow.branches[0].modules[0]
    segment = workflow_service.add_module(project, workflow, 0, "分割")
    classify = workflow_service.add_branch(project, workflow, "分类").modules[0]
    workflow_service.set_roi(project, workflow, detect.id, (8, 8, 112, 112))
    workflow_service.set_roi(project, workflow, segment.id, (0, 0, 112, 112))

    tags = TagService()
    annotations = AnnotationService()
    detect_tag = tags.add_tag(project, "defect", "Defect", module_id=detect.id)
    segment_tag = tags.add_tag(project, "defect", "Defect", module_id=segment.id)
    ok_tag = tags.add_tag(project, "ok", "OK", module_id=classify.id)
    ng_tag = tags.add_tag(project, "ng", "NG", module_id=classify.id)
    for index, image in enumerate(images):
        offset = (index % 4) * 2
        annotations.add_bbox(
            project,
            image,
            detect_tag,
            38 + offset,
            34,
            88 + offset,
            88,
            module_id=detect.id,
        )
        annotations.add_polygon(
            project,
            image,
            segment_tag,
            [
                (38 + offset, 34),
                (88 + offset, 34),
                (88 + offset, 88),
                (38 + offset, 88),
            ],
            module_id=segment.id,
        )
        annotations.add_classification(
            project,
            image,
            ng_tag if index % 2 else ok_tag,
            module_id=classify.id,
        )
    assignments = ModuleDatasetAssignmentService()
    for module in (detect, segment, classify):
        assignments.assign(
            project,
            module.id,
            [image.image_id for image in images[:6]],
            "train",
        )
        assignments.assign(
            project,
            module.id,
            [image.image_id for image in images[6:]],
            "test",
        )
    return project, workflow, images, (detect, segment, classify)


def training_config(args: argparse.Namespace) -> TrainConfig:
    config = TrainConfig.default()
    config.model_arch = "simple"
    config.image_size = args.image_size
    config.epochs = args.epochs
    config.batch_size = 4
    config.device = args.device
    config.workers = 0
    config.early_stop_patience = 0
    config.split_train = 75
    config.split_val = 25
    config.split_test = 0
    config.split_seed = 42
    return config


def inference_config(args: argparse.Namespace) -> InferenceConfig:
    config = InferenceConfig.default()
    config.device = args.device
    config.input_size = args.image_size
    config.feature_threshold = 0.001
    config.iou_threshold = 0.45
    config.max_objects = 50
    return config


def load_sdk(package_root: Path, task_name: str):
    sdk_path = package_root / "sdk" / "python" / "ai_defect_runtime.py"
    spec = importlib.util.spec_from_file_location(
        f"stage5_runtime_{task_name}_{uuid4().hex}", sdk_path
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load generated SDK: {sdk_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.AiDefectRuntime(package_root)


def bbox_iou(first: dict[str, Any], second: dict[str, Any]) -> float:
    x1 = max(float(first["x1"]), float(second["x1"]))
    y1 = max(float(first["y1"]), float(second["y1"]))
    x2 = min(float(first["x2"]), float(second["x2"]))
    y2 = min(float(first["y2"]), float(second["y2"]))
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    first_area = max(0.0, float(first["x2"]) - float(first["x1"])) * max(
        0.0, float(first["y2"]) - float(first["y1"])
    )
    second_area = max(0.0, float(second["x2"]) - float(second["x1"])) * max(
        0.0, float(second["y2"]) - float(second["y1"])
    )
    union = first_area + second_area - intersection
    return intersection / union if union else 0.0


def compare_pt_and_onnx(
    task_type: TaskType,
    pt_result: dict[str, Any],
    onnx_result: dict[str, Any],
) -> dict[str, Any]:
    pt_objects = sorted(
        pt_result.get("objects", []),
        key=lambda item: float(item.get("confidence", 0.0)),
        reverse=True,
    )
    onnx_objects = sorted(
        onnx_result.get("objects", []),
        key=lambda item: float(item.get("confidence", 0.0)),
        reverse=True,
    )
    checks: dict[str, Any] = {
        "pt_result": pt_result.get("result"),
        "onnx_result": onnx_result.get("result"),
        "pt_object_count": len(pt_objects),
        "onnx_object_count": len(onnx_objects),
    }
    if pt_result.get("result") != onnx_result.get("result"):
        raise AssertionError(f"{task_type.value}: PT/ONNX result differs: {checks}")
    if bool(pt_objects) != bool(onnx_objects):
        raise AssertionError(f"{task_type.value}: PT/ONNX object presence differs: {checks}")
    if not pt_objects:
        checks["status"] = "consistent_empty_prediction"
        return checks

    pt_top = pt_objects[0]
    onnx_top = onnx_objects[0]
    checks["pt_top_class"] = pt_top.get("class_name")
    checks["onnx_top_class"] = onnx_top.get("class_name")
    checks["confidence_delta"] = round(
        abs(float(pt_top.get("confidence", 0.0)) - float(onnx_top.get("confidence", 0.0))),
        6,
    )
    if pt_top.get("class_name") != onnx_top.get("class_name"):
        raise AssertionError(f"{task_type.value}: top class differs: {checks}")
    if checks["confidence_delta"] > 0.05:
        raise AssertionError(f"{task_type.value}: confidence delta too large: {checks}")

    if task_type in {TaskType.DETECT, TaskType.SEGMENT}:
        pt_bbox = pt_top.get("bbox") or {}
        onnx_bbox = onnx_top.get("bbox") or {}
        checks["bbox_iou"] = round(bbox_iou(pt_bbox, onnx_bbox), 6)
        if checks["bbox_iou"] < 0.9:
            raise AssertionError(f"{task_type.value}: bbox IoU too small: {checks}")
        if task_type == TaskType.SEGMENT:
            checks["pt_polygon"] = bool(pt_top.get("polygon"))
            checks["onnx_polygon"] = bool(onnx_top.get("polygon"))
            if checks["pt_polygon"] != checks["onnx_polygon"]:
                raise AssertionError(f"segment: polygon presence differs: {checks}")
    checks["status"] = "consistent"
    return checks


def validate_persistence(project, workflow, images, modules) -> dict[str, Any]:
    reloaded_project = ProjectService().load_project(project.root)
    reloaded = WorkflowService().load_or_create(reloaded_project)
    original_ids = [module.id for branch in workflow.branches for module in branch.modules]
    reloaded_ids = [module.id for branch in reloaded.branches for module in branch.modules]
    if original_ids != reloaded_ids:
        raise AssertionError("Workflow module IDs changed after project reload")
    first_image = images[0]
    details: dict[str, Any] = {}
    for module in modules:
        restored = WorkflowService().find_module(reloaded, module.id)
        tags = TagService().list_tags(reloaded_project, module_id=module.id)
        annotations = AnnotationService().list_annotations(
            reloaded_project, first_image, module_id=module.id
        )
        model_path = reloaded_project.root / "modules" / module.id / "models" / "best.pt"
        infer_runs = sorted(
            (reloaded_project.root / "modules" / module.id / "runs").glob("infer_*")
        )
        manifest = reloaded_project.root / "modules" / module.id / "dataset" / "manifest.json"
        if not tags or not annotations or not model_path.is_file() or not infer_runs or not manifest.is_file():
            raise AssertionError(f"Module state was not fully restored: {module.id}")
        details[module.id] = {
            "task_type": restored.task_type.value,
            "roi": list(restored.roi) if restored.roi else None,
            "tag_count": len(tags),
            "annotation_count_first_image": len(annotations),
            "model": str(model_path),
            "latest_inference": str(infer_runs[-1]),
            "dataset_manifest": str(manifest),
        }
    return {"status": "passed", "modules": details}


def validate_interruption_and_recovery(project, module_id: str) -> dict[str, Any]:
    states = RunStateService()
    stopped_dir = project.root / "modules" / module_id / "runs" / "train_stop_acceptance"
    states.write(stopped_dir, "running", kind="training")
    interrupted = states.mark_latest_interrupted(project, module_id, "train")
    stopped_state = json.loads(
        (stopped_dir / "run_state.json").read_text(encoding="utf-8")
    )
    if interrupted != stopped_dir or stopped_state.get("status") != "interrupted":
        raise AssertionError("Training stop state was not persisted")

    abandoned_dir = project.root / "modules" / module_id / "runs" / "infer_abandoned"
    states.write(abandoned_dir, "running", kind="inference")
    abandoned_state_path = abandoned_dir / "run_state.json"
    abandoned_state = json.loads(abandoned_state_path.read_text(encoding="utf-8"))
    abandoned_state["pid"] = 99999999
    write_json(abandoned_state_path, abandoned_state)
    ProjectService().load_project(project.root)
    recovered = json.loads(abandoned_state_path.read_text(encoding="utf-8"))
    if recovered.get("status") != "interrupted" or not recovered.get("recovered"):
        raise AssertionError("Abandoned inference run was not recovered")
    return {
        "status": "passed",
        "stopped_run": str(stopped_dir),
        "recovered_run": str(abandoned_dir),
    }


def run_acceptance(args: argparse.Namespace) -> dict[str, Any]:
    started = time.perf_counter()
    output_root = args.output or (
        Path(tempfile.gettempdir())
        / f"visiondefect_stage5_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    )
    output_root = output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=False)
    report_path = (args.report or output_root / "stage5_acceptance_report.json").resolve()
    weights_dir = (args.weights_dir or output_root / "weights").resolve()
    weights_dir.mkdir(parents=True, exist_ok=True)
    previous_cwd = Path.cwd()
    os.chdir(weights_dir)
    report: dict[str, Any] = {
        "schema_version": 1,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "status": "running",
        "output_root": str(output_root),
        "environment": environment_payload(),
        "tasks": {},
    }
    try:
        if args.device == "gpu" and not report["environment"]["cuda_available"]:
            raise RuntimeError("GPU acceptance requested but CUDA is unavailable")
        emit(f"output: {output_root}")
        project, workflow, images, modules = configure_project(output_root)
        workflow_service = WorkflowService()
        train_config = training_config(args)
        inference_configs: dict[str, InferenceConfig] = {}
        inference_results: dict[str, list[Any]] = {}

        for module in modules:
            task_name = TASK_LABELS[module.task_type]
            effective_roi = workflow_service.effective_roi(workflow, module.id)
            emit(f"training {task_name} for {args.epochs} epoch(s)")
            run = TrainingService().start_training(
                project,
                train_config,
                module_id=module.id,
                task_type=module.task_type,
                roi=effective_roi,
                progress_callback=lambda percent, message, name=task_name: emit(
                    f"{name} train {percent}% {message}"
                ),
            )
            best_model = project.root / "modules" / module.id / "models" / "best.pt"
            if not best_model.is_file():
                raise AssertionError(f"{task_name}: real best.pt was not created")
            emit(f"batch inference {task_name}")
            module_infer_config = inference_config(args)
            results = InferenceService().run_batch(
                project,
                module_infer_config,
                module_id=module.id,
                task_type=module.task_type,
                roi=effective_roi,
            )
            if len(results) != len(images):
                raise AssertionError(f"{task_name}: batch result count mismatch")
            inference_configs[module.id] = module_infer_config
            inference_results[module.id] = results
            report["tasks"][task_name] = {
                "module_id": module.id,
                "effective_roi": list(effective_roi) if effective_roi else None,
                "train_run": str(run.run_dir),
                "train_metrics": run.metrics,
                "best_model": str(best_model),
                "batch_image_count": len(results),
                "batch_ng_count": sum(item.result == "NG" for item in results),
            }
            gc.collect()
            try:
                import torch

                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass

        emit("running complete workflow aggregation")
        workflow_payload = WorkflowExecutionService().run(project)
        if workflow_payload.get("status") != "completed":
            raise AssertionError("Complete workflow inference did not finish")
        report["workflow"] = {
            "execution_policy": workflow_payload["execution_policy"],
            "execution_order": workflow_payload["execution_order"],
            "summary": workflow_payload["summary"],
            "result_file": str(Path(workflow_payload["run_dir"]) / "workflow_results.json"),
        }

        sample_path = project.root / images[0].relative_path
        emit("exporting ONNX packages and comparing PT/ONNX results")
        for module in modules:
            task_name = TASK_LABELS[module.task_type]
            best_model = project.root / "modules" / module.id / "models" / "best.pt"
            effective_roi = workflow_service.effective_roi(workflow, module.id)
            module_infer_config = inference_configs[module.id]
            package = ModelExportService().create_release_package(
                project,
                ExportConfig(
                    model_path=best_model,
                    module_id=module.id,
                    task_type=module.task_type.value,
                    roi=effective_roi,
                    package_name=f"stage5_{task_name}",
                    input_size=args.image_size,
                    conf_threshold=module_infer_config.feature_threshold,
                    iou_threshold=module_infer_config.iou_threshold,
                    max_detections=module_infer_config.max_objects,
                    simplify=False,
                ),
            )
            runtime = load_sdk(package.root, task_name)
            onnx_result = runtime.predict(sample_path)
            pt_result = inference_results[module.id][0].to_dict()
            consistency = compare_pt_and_onnx(module.task_type, pt_result, onnx_result)
            report["tasks"][task_name]["package"] = str(package.root)
            report["tasks"][task_name]["onnx_model"] = str(package.model_onnx)
            report["tasks"][task_name]["consistency"] = consistency

        report["persistence"] = validate_persistence(project, workflow, images, modules)
        report["interruption_recovery"] = validate_interruption_and_recovery(
            project, modules[0].id
        )
        report["status"] = "passed"
        return report
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
        raise
    finally:
        os.chdir(previous_cwd)
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
        write_json(report_path, report)
        emit(f"report: {report_path}")
        emit(f"status: {report['status']}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        report = run_acceptance(args)
    except Exception as exc:
        emit(f"failed: {exc}")
        return 1
    print("STAGE5_ACCEPTANCE=" + json.dumps(report, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
