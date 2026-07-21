from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from ai_defect_studio.domain.project import TaskType


MODULE_TASK_TYPES: dict[str, TaskType | None] = {
    "分割": TaskType.SEGMENT,
    "定位": TaskType.DETECT,
    "分类": TaskType.CLASSIFY,
    "检测": TaskType.DETECT,
    "非监督分割": None,
    "字符识别": None,
    "非监督分类": None,
    "装配检查": None,
    "综合判定节点": None,
    "区域计算工具": None,
    "区域建模": None,
}


@dataclass
class WorkflowModule:
    id: str
    name: str
    task_type: TaskType | None
    enabled: bool = True
    roi: tuple[int, int, int, int] | None = None
    bbox_mode: str = "free"
    fixed_bbox_size: tuple[int, int] = (100, 100)
    segment_tool: str = "round_brush"
    segment_brush_size: int = 24
    segment_eraser_shape: str = "circle"

    @classmethod
    def create(cls, name: str) -> "WorkflowModule":
        return cls(id=uuid4().hex, name=name, task_type=MODULE_TASK_TYPES.get(name))

    @property
    def supported(self) -> bool:
        return self.task_type in {TaskType.DETECT, TaskType.SEGMENT, TaskType.CLASSIFY}

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "task_type": self.task_type.value if self.task_type is not None else None,
            "enabled": self.enabled,
            "view": {"roi": list(self.roi) if self.roi is not None else None},
            "annotation": {
                "bbox_mode": self.bbox_mode,
                "fixed_bbox_size": list(self.fixed_bbox_size),
                "segment_tool": self.segment_tool,
                "segment_brush_size": self.segment_brush_size,
                "segment_eraser_shape": self.segment_eraser_shape,
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WorkflowModule":
        raw_task_type = data.get("task_type")
        raw_roi = data.get("view", {}).get("roi")
        annotation_options = data.get("annotation", {})
        if not isinstance(annotation_options, dict):
            annotation_options = {}
        bbox_mode = str(annotation_options.get("bbox_mode", "free"))
        segment_tool = str(annotation_options.get("segment_tool", "round_brush"))
        segment_eraser_shape = str(
            annotation_options.get("segment_eraser_shape", "circle")
        )
        try:
            segment_brush_size = max(
                1,
                min(200, int(annotation_options.get("segment_brush_size", 24))),
            )
        except (TypeError, ValueError):
            segment_brush_size = 24
        raw_fixed_bbox_size = annotation_options.get("fixed_bbox_size", [100, 100])
        try:
            if not isinstance(raw_fixed_bbox_size, (list, tuple)):
                raise TypeError
            fixed_bbox_size = tuple(
                max(1, int(value)) for value in raw_fixed_bbox_size[:2]
            )
        except (TypeError, ValueError):
            fixed_bbox_size = (100, 100)
        if len(fixed_bbox_size) != 2:
            fixed_bbox_size = (100, 100)
        return cls(
            id=str(data.get("id") or uuid4().hex),
            name=str(data.get("name", "检测")),
            task_type=TaskType(str(raw_task_type)) if raw_task_type else MODULE_TASK_TYPES.get(str(data.get("name", ""))),
            enabled=bool(data.get("enabled", True)),
            roi=tuple(int(value) for value in raw_roi) if raw_roi is not None else None,
            bbox_mode=bbox_mode if bbox_mode in {"free", "fixed"} else "free",
            fixed_bbox_size=fixed_bbox_size,
            segment_tool=(
                segment_tool
                if segment_tool in {"round_brush", "line_brush", "pen_fill", "eraser"}
                else "round_brush"
            ),
            segment_brush_size=segment_brush_size,
            segment_eraser_shape=(
                segment_eraser_shape
                if segment_eraser_shape in {"circle", "rectangle"}
                else "circle"
            ),
        )


@dataclass
class WorkflowBranch:
    id: str
    modules: list[WorkflowModule] = field(default_factory=list)

    @classmethod
    def create(cls, module_name: str) -> "WorkflowBranch":
        return cls(id=uuid4().hex, modules=[WorkflowModule.create(module_name)])

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "modules": [module.to_dict() for module in self.modules]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WorkflowBranch":
        return cls(
            id=str(data.get("id") or uuid4().hex),
            modules=[WorkflowModule.from_dict(item) for item in data.get("modules", [])],
        )


@dataclass
class Workflow:
    version: int = 1
    branches: list[WorkflowBranch] = field(default_factory=list)

    @classmethod
    def default(cls, task_type: TaskType | None = None) -> "Workflow":
        module_name = {
            TaskType.DETECT: "检测",
            TaskType.SEGMENT: "分割",
            TaskType.SEMANTIC: "分割",
            TaskType.CLASSIFY: "分类",
        }.get(task_type, "检测")
        return cls(branches=[WorkflowBranch.create(module_name)])

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "branches": [branch.to_dict() for branch in self.branches],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Workflow":
        if "branches" not in data:
            return cls(version=int(data.get("version", 1)), branches=Workflow.default().branches)
        branches = [
            branch
            for item in data.get("branches", [])
            if (branch := WorkflowBranch.from_dict(item)).modules
        ]
        return cls(version=int(data.get("version", 1)), branches=branches)
