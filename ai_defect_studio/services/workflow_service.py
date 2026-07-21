from __future__ import annotations

import json
from pathlib import Path

from ai_defect_studio.domain.project import Project, TaskType
from ai_defect_studio.domain.workflow import Workflow, WorkflowBranch, WorkflowModule
from ai_defect_studio.services.artifact_state_service import ArtifactStateService


MODULE_DIRECTORIES = (
    "annotations/internal",
    "configs",
    "dataset/images/train",
    "dataset/images/val",
    "dataset/images/test",
    "dataset/labels/train",
    "dataset/labels/val",
    "dataset/labels/test",
    "runs",
    "models",
    "inference",
)


class WorkflowService:
    def path(self, project: Project) -> Path:
        return project.root / "configs" / "workflow.json"

    def load_or_create(self, project: Project) -> Workflow:
        path = self.path(project)
        if path.is_file():
            with path.open("r", encoding="utf-8") as file:
                workflow = Workflow.from_dict(json.load(file))
        else:
            workflow = Workflow.default(project.task_type)
            self.save(project, workflow)
        self.ensure_module_directories(project, workflow)
        return workflow

    def save(self, project: Project, workflow: Workflow) -> None:
        path = self.path(project)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(workflow.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.ensure_module_directories(project, workflow)

    def module_root(self, project: Project, module_id: str) -> Path:
        return project.root / "modules" / module_id

    def ensure_module_directories(self, project: Project, workflow: Workflow) -> None:
        for branch in workflow.branches:
            for module in branch.modules:
                root = self.module_root(project, module.id)
                for relative_path in MODULE_DIRECTORIES:
                    (root / relative_path).mkdir(parents=True, exist_ok=True)
                module_path = root / "module.json"
                module_path.write_text(
                    json.dumps(module.to_dict(), ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )

    def find_module(self, workflow: Workflow, module_id: str) -> WorkflowModule:
        for branch in workflow.branches:
            for module in branch.modules:
                if module.id == module_id:
                    return module
        raise ValueError(f"Workflow module not found: {module_id}")

    def find_module_location(self, workflow: Workflow, module_id: str) -> tuple[int, int]:
        for branch_index, branch in enumerate(workflow.branches):
            for module_index, module in enumerate(branch.modules):
                if module.id == module_id:
                    return branch_index, module_index
        raise ValueError(f"Workflow module not found: {module_id}")

    def effective_roi(
        self,
        workflow: Workflow,
        module_id: str,
    ) -> tuple[int, int, int, int] | None:
        """Compose local view ROIs through a branch into original-image coordinates."""
        branch_index, module_index = self.find_module_location(workflow, module_id)
        effective: tuple[int, int, int, int] | None = None
        for module in workflow.branches[branch_index].modules[: module_index + 1]:
            if module.roi is None:
                continue
            local_x, local_y, local_width, local_height = (
                max(0, int(value)) for value in module.roi
            )
            local_width = max(1, local_width)
            local_height = max(1, local_height)
            if effective is None:
                effective = (local_x, local_y, local_width, local_height)
                continue
            parent_x, parent_y, parent_width, parent_height = effective
            local_x = min(local_x, max(parent_width - 1, 0))
            local_y = min(local_y, max(parent_height - 1, 0))
            local_width = min(local_width, max(parent_width - local_x, 1))
            local_height = min(local_height, max(parent_height - local_y, 1))
            effective = (
                parent_x + local_x,
                parent_y + local_y,
                local_width,
                local_height,
            )
        return effective

    def add_module(
        self,
        project: Project,
        workflow: Workflow,
        branch_index: int,
        name: str,
        insert_after: int | None = None,
    ) -> WorkflowModule:
        module = WorkflowModule.create(name)
        if not module.supported:
            raise ValueError(f"Unsupported workflow module: {name}")
        branch = workflow.branches[branch_index]
        if insert_after is None or insert_after >= len(branch.modules):
            branch.modules.append(module)
        else:
            branch.modules.insert(max(0, insert_after + 1), module)
        self.save(project, workflow)
        return module

    def add_branch(self, project: Project, workflow: Workflow, module_name: str) -> WorkflowBranch:
        branch = WorkflowBranch.create(module_name)
        if not branch.modules[0].supported:
            raise ValueError(f"Unsupported workflow module: {module_name}")
        workflow.branches.append(branch)
        self.save(project, workflow)
        return branch

    def remove_module(
        self,
        project: Project,
        workflow: Workflow,
        branch_index: int,
        module_index: int,
    ) -> WorkflowModule:
        if not 0 <= branch_index < len(workflow.branches):
            raise IndexError(f"Workflow branch index out of range: {branch_index}")
        branch = workflow.branches[branch_index]
        if not 0 <= module_index < len(branch.modules):
            raise IndexError(f"Workflow module index out of range: {module_index}")
        removed = branch.modules.pop(module_index)
        if not branch.modules:
            workflow.branches.pop(branch_index)
        self.save(project, workflow)
        return removed

    def set_roi(
        self,
        project: Project,
        workflow: Workflow,
        module_id: str,
        roi: tuple[int, int, int, int] | None,
    ) -> None:
        branch_index, module_index = self.find_module_location(workflow, module_id)
        module = workflow.branches[branch_index].modules[module_index]
        if module.roi == roi:
            return
        module.roi = roi
        self.save(project, workflow)
        state_service = ArtifactStateService()
        for downstream in workflow.branches[branch_index].modules[module_index:]:
            state_service.mark_data_changed(
                project,
                downstream.id,
                f"上游视图 ROI 已变更：{module.name}",
            )

    def set_detection_box_options(
        self,
        project: Project,
        workflow: Workflow,
        module_id: str,
        mode: str,
        width: int,
        height: int,
    ) -> None:
        module = self.find_module(workflow, module_id)
        if module.task_type != TaskType.DETECT:
            raise ValueError("Fixed detection boxes are only available for detect modules.")
        normalized_mode = str(mode).strip().lower()
        if normalized_mode not in {"free", "fixed"}:
            raise ValueError(f"Unsupported detection box mode: {mode}")
        normalized_size = (max(1, int(width)), max(1, int(height)))
        if (
            module.bbox_mode == normalized_mode
            and module.fixed_bbox_size == normalized_size
        ):
            return
        module.bbox_mode = normalized_mode
        module.fixed_bbox_size = normalized_size
        self.save(project, workflow)

    def set_segmentation_tool_options(
        self,
        project: Project,
        workflow: Workflow,
        module_id: str,
        tool: str,
        brush_size: int,
        eraser_shape: str | None = None,
    ) -> None:
        module = self.find_module(workflow, module_id)
        if module.task_type != TaskType.SEGMENT:
            raise ValueError("Segmentation tools are only available for segment modules.")
        normalized_tool = str(tool).strip().lower()
        if normalized_tool not in {"round_brush", "line_brush", "pen_fill", "eraser"}:
            raise ValueError(f"Unsupported segmentation tool: {tool}")
        normalized_size = max(1, min(200, int(brush_size)))
        normalized_eraser_shape = (
            module.segment_eraser_shape
            if eraser_shape is None
            else str(eraser_shape).strip().lower()
        )
        if normalized_eraser_shape not in {"circle", "rectangle"}:
            raise ValueError(f"Unsupported eraser shape: {eraser_shape}")
        if (
            module.segment_tool == normalized_tool
            and module.segment_brush_size == normalized_size
            and module.segment_eraser_shape == normalized_eraser_shape
        ):
            return
        module.segment_tool = normalized_tool
        module.segment_brush_size = normalized_size
        module.segment_eraser_shape = normalized_eraser_shape
        self.save(project, workflow)
