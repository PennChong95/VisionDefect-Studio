from __future__ import annotations

import json
from pathlib import Path

from ai_defect_studio.domain.project import Project, utc_now_iso
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.module_storage import module_path


class ModuleDatasetAssignmentService:
    FILE_NAME = "dataset_assignments.json"
    VALID_SPLITS = {"train", "test"}

    def path(self, project: Project, module_id: str) -> Path:
        return module_path(project, module_id, "configs", self.FILE_NAME)

    def load(self, project: Project, module_id: str) -> dict[str, str]:
        path = self.path(project, module_id)
        if not path.is_file():
            return {}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        assignments = payload.get("assignments", {}) if isinstance(payload, dict) else {}
        if not isinstance(assignments, dict):
            return {}
        return {
            str(image_id): str(split)
            for image_id, split in assignments.items()
            if str(split) in self.VALID_SPLITS
        }

    def assign(
        self,
        project: Project,
        module_id: str,
        image_ids: list[str] | set[str] | tuple[str, ...],
        split: str,
    ) -> dict[str, str]:
        if split not in {*self.VALID_SPLITS, "unassigned"}:
            raise ValueError(f"Unsupported dataset split: {split}")
        selected_ids = {str(image_id) for image_id in image_ids if str(image_id)}
        if not selected_ids:
            return self.load(project, module_id)
        available_ids = {
            image.image_id for image in DatasetService().load_index(project)
        }
        unknown_ids = sorted(selected_ids - available_ids)
        if unknown_ids:
            raise ValueError("包含工程中不存在的图片：" + "、".join(unknown_ids))

        assignments = self.load(project, module_id)
        before = {
            image_id: assignments.get(image_id, "unassigned")
            for image_id in selected_ids
        }
        for image_id in selected_ids:
            if split == "unassigned":
                assignments.pop(image_id, None)
            else:
                assignments[image_id] = split
        after = {
            image_id: assignments.get(image_id, "unassigned")
            for image_id in selected_ids
        }
        if before == after:
            return assignments

        path = self.path(project, module_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "module_id": module_id,
            "updated_at": utc_now_iso(),
            "assignments": dict(sorted(assignments.items())),
        }
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        affects_training = any(
            "train" in {before[image_id], after[image_id]}
            for image_id in selected_ids
            if before[image_id] != after[image_id]
        )
        labels = {"train": "训练集", "test": "测试集", "unassigned": "未划分"}
        ArtifactStateService().mark_dataset_selection_changed(
            project,
            module_id,
            f"调整了 {len(selected_ids)} 张图片的数据归属为{labels[split]}",
            affects_training=affects_training,
        )
        return assignments

    def replace(
        self,
        project: Project,
        module_id: str,
        assignments: dict[str, str],
        *,
        reason: str = "重新划分了训练集和测试集",
    ) -> dict[str, str]:
        available_ids = {
            image.image_id for image in DatasetService().load_index(project)
        }
        unknown_ids = sorted(set(assignments) - available_ids)
        if unknown_ids:
            raise ValueError("包含工程中不存在的图片：" + "、".join(unknown_ids))
        invalid_splits = sorted(set(assignments.values()) - self.VALID_SPLITS)
        if invalid_splits:
            raise ValueError("包含无效的数据集归属：" + "、".join(invalid_splits))
        normalized = {
            str(image_id): str(split)
            for image_id, split in assignments.items()
            if image_id in available_ids
        }
        previous = self.load(project, module_id)
        if previous == normalized:
            return normalized

        path = self.path(project, module_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "module_id": module_id,
            "updated_at": utc_now_iso(),
            "assignments": dict(sorted(normalized.items())),
        }
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        changed_ids = set(previous) | set(normalized)
        affects_training = any(
            "train"
            in {
                previous.get(image_id, "unassigned"),
                normalized.get(image_id, "unassigned"),
            }
            for image_id in changed_ids
            if previous.get(image_id) != normalized.get(image_id)
        )
        ArtifactStateService().mark_dataset_selection_changed(
            project,
            module_id,
            reason,
            affects_training=affects_training,
        )
        return normalized

    def image_ids(self, project: Project, module_id: str, split: str) -> set[str]:
        if split not in self.VALID_SPLITS:
            raise ValueError(f"Unsupported dataset split: {split}")
        return {
            image_id
            for image_id, assigned_split in self.load(project, module_id).items()
            if assigned_split == split
        }

    def counts(self, project: Project, module_id: str) -> dict[str, int]:
        assignments = self.load(project, module_id)
        available_ids = {
            image.image_id for image in DatasetService().load_index(project)
        }
        total = len(available_ids)
        train = sum(
            assignments.get(image_id) == "train" for image_id in available_ids
        )
        test = sum(
            assignments.get(image_id) == "test" for image_id in available_ids
        )
        return {
            "train": train,
            "test": test,
            "unassigned": max(0, total - train - test),
        }
