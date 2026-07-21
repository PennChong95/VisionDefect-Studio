from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image
from PyQt5.QtCore import QProcess
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.inference import InferenceConfig
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.domain.training import TrainConfig
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.run_state_service import RunStateService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.training_service import TrainingService
from ai_defect_studio.services.workflow_service import WorkflowService
from ai_defect_studio.ui.widgets.model_assistant_panel import ModelAssistantPanel


def application() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_project_reload_restores_complete_independent_module_state(tmp_path: Path) -> None:
    project = ProjectService().create_project(
        tmp_path / "workspace", "ReloadAcceptance", TaskType.DETECT
    )
    workflow_service = WorkflowService()
    workflow = workflow_service.load_or_create(project)
    detect = workflow.branches[0].modules[0]
    segment = workflow_service.add_module(project, workflow, 0, "分割")
    classify = workflow_service.add_branch(project, workflow, "分类").modules[0]
    workflow_service.set_roi(project, workflow, detect.id, (10, 10, 80, 60))
    workflow_service.set_roi(project, workflow, segment.id, (5, 5, 40, 30))

    source = tmp_path / "source"
    source.mkdir()
    Image.new("RGB", (100, 80), "white").save(source / "sample.png")
    image = ImageBrowserModel(project).import_folder(source)[0]
    tags = TagService()
    annotations = AnnotationService()
    detect_tag = tags.add_tag(project, "box", module_id=detect.id)
    segment_tag = tags.add_tag(project, "mask", module_id=segment.id)
    classify_tag = tags.add_tag(project, "ok", module_id=classify.id)
    annotations.add_bbox(
        project, image, detect_tag, 20, 20, 50, 45, module_id=detect.id
    )
    annotations.add_polygon(
        project,
        image,
        segment_tag,
        [(20, 20), (50, 20), (50, 45), (20, 45)],
        module_id=segment.id,
    )
    annotations.add_classification(
        project, image, classify_tag, module_id=classify.id
    )

    for module in (detect, segment, classify):
        TrainingService().save_config(
            project, TrainConfig.default(), module_id=module.id
        )
        InferenceService().save_config(
            project, InferenceConfig.default(), module_id=module.id
        )
        model_path = project.root / "modules" / module.id / "models" / "best.pt"
        model_path.write_bytes(b"model")
        ArtifactStateService().mark_model_ready(project, module.id, model_path)
        result_dir = project.root / "modules" / module.id / "runs" / "infer_001"
        RunStateService().write(result_dir, "completed", image_count=1)

    reopened = ProjectService().load_project(project.root)
    restored = workflow_service.load_or_create(reopened)

    assert [
        module.id for branch in restored.branches for module in branch.modules
    ] == [detect.id, segment.id, classify.id]
    assert workflow_service.effective_roi(restored, segment.id) == (15, 15, 40, 30)
    assert [tag.name for tag in tags.list_tags(reopened, module_id=detect.id)] == [
        "box"
    ]
    assert [tag.name for tag in tags.list_tags(reopened, module_id=segment.id)] == [
        "mask"
    ]
    assert [tag.name for tag in tags.list_tags(reopened, module_id=classify.id)] == [
        "ok"
    ]
    assert annotations.list_annotations(reopened, image, module_id=detect.id)[0].type.value == "bbox"
    assert annotations.list_annotations(reopened, image, module_id=segment.id)[0].type.value == "polygon"
    assert annotations.list_annotations(reopened, image, module_id=classify.id)[0].type.value == "classification"
    for module in (detect, segment, classify):
        assert TrainingService().config_path(reopened, module.id).is_file()
        assert InferenceService().config_path(reopened, module.id).is_file()
        assert ArtifactStateService().load(reopened, module.id)["model_status"] == "ready"
        state_path = reopened.root / "modules" / module.id / "runs" / "infer_001" / "run_state.json"
        assert json.loads(state_path.read_text(encoding="utf-8"))["status"] == "completed"


def test_model_assistant_stop_terminates_process_and_marks_training_interrupted(
    tmp_path: Path,
) -> None:
    app = application()
    project = ProjectService().create_project(
        tmp_path / "workspace", "StopAcceptance", TaskType.DETECT
    )
    module_id = WorkflowService().load_or_create(project).branches[0].modules[0].id
    run_dir = project.root / "modules" / module_id / "runs" / "train_001"
    RunStateService().write(run_dir, "running", kind="training")
    panel = ModelAssistantPanel(project)
    panel.module_id = module_id
    panel._worker_module_id = module_id
    panel._worker_action = "train"
    panel._worker_stop_requested = False
    process = QProcess(panel)
    process.setProcessChannelMode(QProcess.MergedChannels)
    process.finished.connect(panel._worker_finished)
    panel.worker_process = process
    process.start(sys.executable, ["-c", "import time; time.sleep(30)"])
    assert process.waitForStarted(5000)

    panel.stop_worker()

    QTest.qWait(3500)
    assert process.state() == QProcess.NotRunning
    app.processEvents()
    state = json.loads((run_dir / "run_state.json").read_text(encoding="utf-8"))
    assert state["status"] == "interrupted"
    assert state["error"] == "用户停止任务"
    panel.close()
    app.processEvents()
