from pathlib import Path

import pytest

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.workflow_service import WorkflowService


def test_workflow_persists_modules_branches_and_roi(tmp_path: Path) -> None:
    project = ProjectService().create_project(tmp_path / "workspace", "Flow", TaskType.DETECT)
    service = WorkflowService()
    workflow = service.load_or_create(project)

    first = workflow.branches[0].modules[0]
    assert first.name == "检测"
    service.set_roi(project, workflow, first.id, (10, 12, 40, 30))
    second = service.add_module(project, workflow, 0, "分割", insert_after=0)
    branch = service.add_branch(project, workflow, "分类")

    reloaded = service.load_or_create(project)

    assert [[module.name for module in item.modules] for item in reloaded.branches] == [
        ["检测", "分割"],
        ["分类"],
    ]
    assert reloaded.branches[0].modules[0].id == first.id
    assert reloaded.branches[0].modules[0].roi == (10, 12, 40, 30)
    assert reloaded.branches[0].modules[1].id == second.id
    assert reloaded.branches[1].id == branch.id
    assert (project.root / "configs/workflow.json").is_file()
    assert (project.root / "modules" / second.id / "models").is_dir()


def test_workflow_persists_detection_box_mode_and_size(tmp_path: Path) -> None:
    project = ProjectService().create_project(
        tmp_path / "workspace", "DetectionBoxOptions", TaskType.DETECT
    )
    service = WorkflowService()
    workflow = service.load_or_create(project)
    module = workflow.branches[0].modules[0]

    service.set_detection_box_options(
        project,
        workflow,
        module.id,
        "fixed",
        128,
        72,
    )
    reloaded = service.load_or_create(project)
    reloaded_module = reloaded.branches[0].modules[0]

    assert reloaded_module.bbox_mode == "fixed"
    assert reloaded_module.fixed_bbox_size == (128, 72)


def test_workflow_persists_segmentation_tool_and_brush_size(tmp_path: Path) -> None:
    project = ProjectService().create_project(
        tmp_path / "workspace", "SegmentationToolOptions", TaskType.SEGMENT
    )
    service = WorkflowService()
    workflow = service.load_or_create(project)
    module = workflow.branches[0].modules[0]

    service.set_segmentation_tool_options(
        project,
        workflow,
        module.id,
        "line_brush",
        48,
    )
    reloaded = service.load_or_create(project)
    reloaded_module = reloaded.branches[0].modules[0]

    assert reloaded_module.segment_tool == "line_brush"
    assert reloaded_module.segment_brush_size == 48

    service.set_segmentation_tool_options(
        project,
        reloaded,
        reloaded_module.id,
        "eraser",
        64,
        "rectangle",
    )
    reloaded = service.load_or_create(project)
    reloaded_module = reloaded.branches[0].modules[0]

    assert reloaded_module.segment_tool == "eraser"
    assert reloaded_module.segment_brush_size == 64
    assert reloaded_module.segment_eraser_shape == "rectangle"


def test_workflow_remove_is_persisted(tmp_path: Path) -> None:
    project = ProjectService().create_project(tmp_path / "workspace", "Remove", TaskType.DETECT)
    service = WorkflowService()
    workflow = service.load_or_create(project)
    service.add_module(project, workflow, 0, "分类")

    service.remove_module(project, workflow, 0, 0)

    reloaded = service.load_or_create(project)
    assert [module.name for module in reloaded.branches[0].modules] == ["分类"]


def test_workflow_rejects_modules_without_runtime_support(tmp_path: Path) -> None:
    project = ProjectService().create_project(tmp_path / "workspace", "Unsupported", TaskType.DETECT)
    service = WorkflowService()
    workflow = service.load_or_create(project)

    with pytest.raises(ValueError, match="Unsupported workflow module"):
        service.add_module(project, workflow, 0, "字符识别")
    with pytest.raises(ValueError, match="Unsupported workflow module"):
        service.add_branch(project, workflow, "区域建模")

    assert [module.name for module in workflow.branches[0].modules] == ["检测"]


def test_workflow_can_persist_an_empty_flow(tmp_path: Path) -> None:
    project = ProjectService().create_project(tmp_path / "workspace", "Minimum", TaskType.DETECT)
    service = WorkflowService()
    workflow = service.load_or_create(project)

    removed = service.remove_module(project, workflow, 0, 0)

    assert removed.name == "检测"
    assert workflow.branches == []
    assert service.load_or_create(project).branches == []
