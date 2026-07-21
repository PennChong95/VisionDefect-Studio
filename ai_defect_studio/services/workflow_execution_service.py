from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from ai_defect_studio.domain.project import Project
from ai_defect_studio.domain.workflow import Workflow, WorkflowModule
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.run_state_service import RunStateService
from ai_defect_studio.services.workflow_service import WorkflowService


class WorkflowExecutionService:
    def __init__(self, inference_service: InferenceService | None = None) -> None:
        self.inference_service = inference_service or InferenceService()

    def validate(self, project: Project, workflow: Workflow | None = None) -> list[str]:
        workflow = workflow or WorkflowService().load_or_create(project)
        errors: list[str] = []
        if not DatasetService().load_index(project):
            errors.append("工程中没有可推理图片。")
        active_modules = self.active_modules(workflow)
        if not active_modules:
            errors.append("流程中没有已启用且可运行的模块。")
        state_service = ArtifactStateService()
        for branch_index, module_index, module in active_modules:
            config = self.inference_service.load_config(project, module_id=module.id)
            model_path = (
                Path(config.model_path)
                if config.model_path
                else self.inference_service.default_model_path(project, module.id)
            )
            location = f"分支 {branch_index + 1} / 模块 {module_index + 1}（{module.name}）"
            if not model_path.is_file():
                errors.append(f"{location}缺少模型：{model_path}")
            elif (
                model_path.resolve()
                == self.inference_service.default_model_path(project, module.id).resolve()
                and state_service.model_is_stale(project, module.id)
            ):
                errors.append(
                    f"{location}模型已过期：{state_service.stale_reason(project, module.id)}"
                )
        return errors

    def run(
        self,
        project: Project,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> dict[str, object]:
        workflow_service = WorkflowService()
        workflow = workflow_service.load_or_create(project)
        run_dir = self.next_run_dir(project)
        run_dir.mkdir(parents=True, exist_ok=True)
        state_service = RunStateService()
        state_service.write(
            run_dir,
            "running",
            kind="workflow_inference",
            execution_policy="logical_parallel_single_gpu_serial",
        )
        errors = self.validate(project, workflow)
        if errors:
            message = "完整流程启动失败：\n" + "\n".join(f"- {item}" for item in errors)
            state_service.write(run_dir, "failed", error=message, validation_errors=errors)
            raise ValueError(message)

        active_modules = self.active_modules(workflow)
        image_results: dict[str, dict[str, object]] = {}
        module_summaries: list[dict[str, object]] = []
        execution_order: list[str] = []
        payload = self._payload(
            run_dir,
            workflow,
            module_summaries,
            image_results,
            execution_order,
            status="running",
        )
        self._write_payload(run_dir, payload)

        try:
            for execution_index, (branch_index, module_index, module) in enumerate(
                active_modules
            ):
                config = self.inference_service.load_config(project, module_id=module.id)
                effective_roi = workflow_service.effective_roi(workflow, module.id)
                prefix = f"分支 {branch_index + 1} / {module.name}"
                if progress_callback is not None:
                    progress_callback(
                        max(1, int(execution_index / len(active_modules) * 100)),
                        f"正在执行 {prefix}",
                    )

                def module_progress(percent: int, message: str) -> None:
                    if progress_callback is None:
                        return
                    overall = int(
                        (execution_index + max(0, min(100, percent)) / 100)
                        / len(active_modules)
                        * 100
                    )
                    progress_callback(min(99, overall), f"{prefix}：{message}")

                try:
                    results = self.inference_service.run_batch(
                        project,
                        config,
                        module_id=module.id,
                        task_type=module.task_type,
                        roi=effective_roi,
                        progress_callback=module_progress,
                    )
                except Exception as module_error:
                    execution_order.append(module.id)
                    module_summaries.append(
                        {
                            "module_id": module.id,
                            "module_name": module.name,
                            "task_type": module.task_type.value,
                            "branch_index": branch_index,
                            "module_index": module_index,
                            "execution_index": execution_index,
                            "effective_roi": list(effective_roi) if effective_roi else None,
                            "status": "failed",
                            "error": str(module_error),
                            "image_count": 0,
                            "ok_count": 0,
                            "ng_count": 0,
                        }
                    )
                    raise
                execution_order.append(module.id)
                module_summaries.append(
                    {
                        "module_id": module.id,
                        "module_name": module.name,
                        "task_type": module.task_type.value,
                        "branch_index": branch_index,
                        "module_index": module_index,
                        "execution_index": execution_index,
                        "effective_roi": list(effective_roi) if effective_roi else None,
                        "status": "completed",
                        "image_count": len(results),
                        "ok_count": sum(1 for result in results if result.result == "OK"),
                        "ng_count": sum(1 for result in results if result.result == "NG"),
                    }
                )
                for result in results:
                    image_key = result.image_id or result.image_name
                    aggregate = image_results.setdefault(
                        image_key,
                        {
                            "image_id": result.image_id,
                            "image_name": result.image_name,
                            "result": "OK",
                            "modules": [],
                        },
                    )
                    aggregate["modules"].append(
                        {
                            "module_id": module.id,
                            "module_name": module.name,
                            "task_type": module.task_type.value,
                            "branch_index": branch_index,
                            "module_index": module_index,
                            "effective_roi": list(effective_roi) if effective_roi else None,
                            "result": result.to_dict(),
                        }
                    )
                    if result.result == "NG":
                        aggregate["result"] = "NG"
                payload = self._payload(
                    run_dir,
                    workflow,
                    module_summaries,
                    image_results,
                    execution_order,
                    status="running",
                )
                self._write_payload(run_dir, payload)

            payload = self._payload(
                run_dir,
                workflow,
                module_summaries,
                image_results,
                execution_order,
                status="completed",
            )
            self._write_payload(run_dir, payload)
            state_service.write(
                run_dir,
                "completed",
                image_count=payload["summary"]["image_count"],
                ng_count=payload["summary"]["ng_count"],
                module_count=len(module_summaries),
                results=str(run_dir / "workflow_results.json"),
            )
            if progress_callback is not None:
                progress_callback(100, "完整流程推理完成")
            return payload
        except Exception as exc:
            payload = self._payload(
                run_dir,
                workflow,
                module_summaries,
                image_results,
                execution_order,
                status="failed",
                error=str(exc),
            )
            self._write_payload(run_dir, payload)
            state_service.write(
                run_dir,
                "failed",
                error=str(exc),
                completed_module_count=len(module_summaries),
                results=str(run_dir / "workflow_results.json"),
            )
            raise

    def active_modules(
        self,
        workflow: Workflow,
    ) -> list[tuple[int, int, WorkflowModule]]:
        return [
            (branch_index, module_index, module)
            for branch_index, branch in enumerate(workflow.branches)
            for module_index, module in enumerate(branch.modules)
            if module.enabled and module.supported and module.task_type is not None
        ]

    def _payload(
        self,
        run_dir: Path,
        workflow: Workflow,
        modules: list[dict[str, object]],
        image_results: dict[str, dict[str, object]],
        execution_order: list[str],
        *,
        status: str,
        error: str = "",
    ) -> dict[str, object]:
        images = list(image_results.values())
        branches = [
            {
                "branch_id": branch.id,
                "branch_index": branch_index,
                "module_ids": [module.id for module in branch.modules if module.enabled],
            }
            for branch_index, branch in enumerate(workflow.branches)
        ]
        return {
            "run_dir": str(run_dir),
            "status": status,
            "error": error,
            "execution_policy": "logical_parallel_single_gpu_serial",
            "execution_order": list(execution_order),
            "branches": branches,
            "modules": list(modules),
            "images": images,
            "summary": {
                "result": "NG" if any(item["result"] == "NG" for item in images) else "OK",
                "image_count": len(images),
                "ok_count": sum(1 for item in images if item["result"] == "OK"),
                "ng_count": sum(1 for item in images if item["result"] == "NG"),
                "completed_module_count": len(modules),
            },
        }

    def _write_payload(self, run_dir: Path, payload: dict[str, object]) -> None:
        (run_dir / "workflow_results.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def next_run_dir(self, project: Project) -> Path:
        runs_root = project.root / "runs"
        runs_root.mkdir(parents=True, exist_ok=True)
        existing = [
            int(path.name.removeprefix("workflow_infer_"))
            for path in runs_root.glob("workflow_infer_*")
            if path.name.removeprefix("workflow_infer_").isdigit()
        ]
        return runs_root / f"workflow_infer_{max(existing, default=0) + 1:03d}"
