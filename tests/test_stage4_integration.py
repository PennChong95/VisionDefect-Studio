from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.inference import InferenceConfig, InferenceResult
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.execution_lock import GpuExecutionLock
from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.run_state_service import RunStateService
from ai_defect_studio.services.workflow_execution_service import WorkflowExecutionService
from ai_defect_studio.services.workflow_service import WorkflowService


def create_project(tmp_path: Path):
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "Stage4Project",
        TaskType.DETECT,
    )
    source = tmp_path / "source"
    source.mkdir()
    Image.new("RGB", (100, 80), "red").save(source / "sample.png")
    image = ImageBrowserModel(project).import_folder(source)[0]
    return project, image


def test_effective_roi_composes_through_branch_and_invalidates_downstream(
    tmp_path: Path,
) -> None:
    project, _image = create_project(tmp_path)
    service = WorkflowService()
    workflow = service.load_or_create(project)
    first = workflow.branches[0].modules[0]
    second = service.add_module(project, workflow, 0, "分割")
    state_service = ArtifactStateService()
    for module in (first, second):
        model_path = project.root / "modules" / module.id / "models" / "best.pt"
        model_path.write_bytes(b"model")
        state_service.mark_model_ready(project, module.id, model_path)

    service.set_roi(project, workflow, first.id, (10, 12, 60, 50))
    service.set_roi(project, workflow, second.id, (5, 6, 20, 15))

    assert service.effective_roi(workflow, first.id) == (10, 12, 60, 50)
    assert service.effective_roi(workflow, second.id) == (15, 18, 20, 15)
    assert state_service.model_is_stale(project, first.id)
    assert state_service.model_is_stale(project, second.id)


def test_gpu_execution_lock_serializes_and_recovers_stale_owner(tmp_path: Path) -> None:
    project, _image = create_project(tmp_path)
    first = GpuExecutionLock(project, "first", timeout_seconds=0.1, poll_seconds=0.01)
    first.acquire()
    with pytest.raises(TimeoutError, match="GPU"):
        GpuExecutionLock(
            project,
            "second",
            timeout_seconds=0.03,
            poll_seconds=0.01,
        ).acquire()
    first.release()

    stale_path = project.root / "runtime" / "gpu_execution.lock"
    stale_path.write_text(
        json.dumps({"pid": 99999999, "token": "stale", "operation": "old"}),
        encoding="utf-8",
    )
    with GpuExecutionLock(project, "replacement", timeout_seconds=0.1) as replacement:
        assert replacement.owner()["operation"] == "replacement"
    assert not stale_path.exists()


def test_stale_default_model_is_blocked_before_inference(tmp_path: Path) -> None:
    project, image = create_project(tmp_path)
    module = WorkflowService().load_or_create(project).branches[0].modules[0]
    model_path = project.root / "modules" / module.id / "models" / "best.pt"
    model_path.write_bytes(b"model")
    states = ArtifactStateService()
    states.mark_model_ready(project, module.id, model_path)
    states.mark_data_changed(project, module.id, "ROI 已变更")

    with pytest.raises(RuntimeError, match="模型已过期"):
        InferenceService().run_single(
            project,
            image,
            InferenceConfig.default(),
            module_id=module.id,
            task_type=TaskType.DETECT,
        )


class FakeWorkflowInferenceService:
    def __init__(self, image) -> None:
        self.image = image
        self.calls: list[tuple[str, tuple[int, int, int, int] | None]] = []

    def load_config(self, project, module_id=None):
        return InferenceConfig.default()

    def default_model_path(self, project, module_id=None):
        return project.root / "modules" / str(module_id) / "models" / "best.pt"

    def run_batch(
        self,
        project,
        config,
        module_id=None,
        task_type=None,
        roi=None,
        progress_callback=None,
    ):
        self.calls.append((str(module_id), roi))
        if progress_callback is not None:
            progress_callback(50, "处理中")
        result = "NG" if task_type == TaskType.SEGMENT else "OK"
        return [
            InferenceResult(
                task_type=task_type.value,
                result=result,
                image_name=self.image.file_name,
                image_width=self.image.width,
                image_height=self.image.height,
                inference_time_ms=1.0,
                objects=[],
                image_id=self.image.image_id,
            )
        ]


class FailingWorkflowInferenceService(FakeWorkflowInferenceService):
    def run_batch(self, project, config, module_id=None, **kwargs):
        raise RuntimeError("model process failed")


def test_workflow_executes_branch_order_and_aggregates_module_details(tmp_path: Path) -> None:
    project, image = create_project(tmp_path)
    workflow_service = WorkflowService()
    workflow = workflow_service.load_or_create(project)
    detect = workflow.branches[0].modules[0]
    segment = workflow_service.add_module(project, workflow, 0, "分割")
    classify_branch = workflow_service.add_branch(project, workflow, "分类")
    classify = classify_branch.modules[0]
    workflow_service.set_roi(project, workflow, detect.id, (10, 10, 60, 50))
    workflow_service.set_roi(project, workflow, segment.id, (5, 6, 20, 15))
    for module in (detect, segment, classify):
        (project.root / "modules" / module.id / "models" / "best.pt").write_bytes(b"model")

    fake = FakeWorkflowInferenceService(image)
    progress: list[tuple[int, str]] = []
    payload = WorkflowExecutionService(fake).run(
        project,
        progress_callback=lambda percent, message: progress.append((percent, message)),
    )

    assert [module_id for module_id, _roi in fake.calls] == [detect.id, segment.id, classify.id]
    assert fake.calls[0][1] == (10, 10, 60, 50)
    assert fake.calls[1][1] == (15, 16, 20, 15)
    assert payload["execution_policy"] == "logical_parallel_single_gpu_serial"
    assert payload["summary"]["result"] == "NG"
    assert payload["summary"]["ng_count"] == 1
    assert len(payload["images"][0]["modules"]) == 3
    assert payload["status"] == "completed"
    assert progress[-1] == (100, "完整流程推理完成")
    state = json.loads(
        (Path(payload["run_dir"]) / "run_state.json").read_text(encoding="utf-8")
    )
    assert state["status"] == "completed"


def test_abandoned_run_is_recovered_as_interrupted(tmp_path: Path) -> None:
    project, _image = create_project(tmp_path)
    run_dir = project.root / "runs" / "workflow_infer_001"
    run_dir.mkdir(parents=True)
    state_path = run_dir / "run_state.json"
    state_path.write_text(
        json.dumps({"status": "running", "pid": 99999999}),
        encoding="utf-8",
    )

    recovered = RunStateService().recover_abandoned_runs(project)

    assert recovered == [run_dir]
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["status"] == "interrupted"
    assert state["recovered"] is True


def test_workflow_persists_failed_module_detail(tmp_path: Path) -> None:
    project, image = create_project(tmp_path)
    module = WorkflowService().load_or_create(project).branches[0].modules[0]
    (project.root / "modules" / module.id / "models" / "best.pt").write_bytes(b"model")

    with pytest.raises(RuntimeError, match="model process failed"):
        WorkflowExecutionService(FailingWorkflowInferenceService(image)).run(project)

    result_path = sorted((project.root / "runs").glob("workflow_infer_*"))[-1] / "workflow_results.json"
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    assert payload["modules"][0]["status"] == "failed"
    assert payload["modules"][0]["error"] == "model process failed"
