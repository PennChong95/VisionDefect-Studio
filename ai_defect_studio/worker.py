from __future__ import annotations

import argparse
import json
from pathlib import Path

from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.module_dataset_assignment_service import (
    ModuleDatasetAssignmentService,
)
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.evaluation_service import EvaluationService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.training_service import TrainingService
from ai_defect_studio.services.workflow_service import WorkflowService
from ai_defect_studio.services.workflow_execution_service import WorkflowExecutionService


def emit(event: str, **payload: object) -> None:
    print(json.dumps({"event": event, **payload}, ensure_ascii=False), flush=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai-defect-worker")
    parser.add_argument(
        "action",
        choices=["train", "infer", "infer-single", "workflow-infer", "evaluate"],
    )
    parser.add_argument("--project", required=True)
    parser.add_argument("--module")
    parser.add_argument("--image")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    project = ProjectService().load_project(Path(args.project))
    workflow_service = WorkflowService()
    workflow = workflow_service.load_or_create(project)
    if args.action == "workflow-infer":
        emit("progress", percent=2, message="正在执行完整流程推理")
        payload = WorkflowExecutionService().run(
            project,
            progress_callback=lambda percent, message: emit(
                "progress",
                action=args.action,
                percent=percent,
                message=message,
            ),
        )
        emit("completed", action=args.action, percent=100, **payload)
        return 0
    if not args.module:
        raise ValueError("--module is required for train and infer")
    module = workflow_service.find_module(workflow, args.module)
    if module.task_type is None:
        raise ValueError(f"Unsupported workflow module: {module.name}")
    effective_roi = workflow_service.effective_roi(workflow, module.id)

    emit("started", action=args.action, module_id=module.id, percent=0)
    progress = lambda percent, message: emit(
        "progress",
        action=args.action,
        module_id=module.id,
        percent=percent,
        message=message,
    )
    if args.action == "evaluate":
        report = EvaluationService().evaluate_latest_run(
            project,
            module_id=module.id,
            task_type=module.task_type,
            progress_callback=progress,
        )
        payload = {
            "event": "completed",
            "action": "evaluate",
            "report_dir": str(report.report_dir),
            "metrics": report.metrics.to_dict(),
            "native_metrics": report.native_metrics,
        }
    elif args.action == "train":
        service = TrainingService()
        config = service.load_config(project, module_id=module.id)
        run = service.start_training(
            project,
            config,
            module_id=module.id,
            task_type=module.task_type,
            roi=effective_roi,
            progress_callback=progress,
        )
        payload = {
            "event": "completed",
            "action": "train",
            "run_dir": str(run.run_dir),
            "metrics": run.metrics,
        }
    elif args.action == "infer":
        service = InferenceService()
        config = service.load_config(project, module_id=module.id)
        test_image_ids = ModuleDatasetAssignmentService().image_ids(
            project,
            module.id,
            "test",
        )
        if not test_image_ids:
            raise ValueError("当前模块没有测试集图片，请先选择图片并加入测试集。")
        results = service.run_batch(
            project,
            config,
            module_id=module.id,
            task_type=module.task_type,
            roi=effective_roi,
            progress_callback=progress,
            image_ids=test_image_ids,
        )
        payload = {
            "event": "completed",
            "action": "infer",
            "image_count": len(results),
            "ng_count": sum(1 for result in results if result.result == "NG"),
        }
    else:
        if not args.image:
            raise ValueError("--image is required for infer-single")
        image = next(
            (
                item
                for item in DatasetService().load_index(project)
                if item.image_id == args.image
            ),
            None,
        )
        if image is None:
            raise ValueError(f"Image not found: {args.image}")
        service = InferenceService()
        config = service.load_config(project, module_id=module.id)
        progress(5, f"正在推理 {image.file_name}")
        result = service.run_single(
            project,
            image,
            config,
            module_id=module.id,
            task_type=module.task_type,
            roi=effective_roi,
        )
        payload = {
            "event": "completed",
            "action": "infer-single",
            "image_count": 1,
            "ng_count": int(result.result == "NG"),
            "result": result.to_dict(),
        }
        progress(100, "单张推理完成")
    emit(**payload)
    return 0


def run_cli() -> int:
    try:
        return main()
    except Exception as exc:
        emit("error", message=str(exc), error_type=type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(run_cli())
