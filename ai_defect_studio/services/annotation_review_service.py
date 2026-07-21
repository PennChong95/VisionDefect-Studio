from __future__ import annotations

import json
from collections.abc import Iterable

from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.artifact_state_service import ArtifactStateService
from ai_defect_studio.services.module_storage import module_path


class AnnotationReviewService:
    """Persist explicit review decisions that cannot be inferred from annotations."""

    FILE_NAME = "review_state.json"
    OK = "ok"
    UNREVIEWED = "unreviewed"

    def path(self, project: Project, module_id: str | None):
        return module_path(project, module_id, "annotations", self.FILE_NAME)

    def load(self, project: Project, module_id: str | None) -> dict[str, str]:
        path = self.path(project, module_id)
        if not path.is_file():
            return {}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        states = payload.get("images", {}) if isinstance(payload, dict) else {}
        if not isinstance(states, dict):
            return {}
        return {
            str(image_id): self.OK
            for image_id, state in states.items()
            if state == self.OK
        }

    def status(
        self,
        project: Project,
        image: ImageItem,
        module_id: str | None,
    ) -> str:
        return self.load(project, module_id).get(image.image_id, self.UNREVIEWED)

    def mark_ok(
        self,
        project: Project,
        images: ImageItem | Iterable[ImageItem],
        module_id: str | None,
        *,
        mark_changed: bool = True,
    ) -> int:
        image_list = [images] if isinstance(images, ImageItem) else list(images)
        if not image_list:
            return 0
        states = self.load(project, module_id)
        changed = 0
        for image in image_list:
            if states.get(image.image_id) != self.OK:
                states[image.image_id] = self.OK
                changed += 1
        if changed:
            self._save(project, module_id, states)
            if mark_changed:
                self._mark_artifacts_changed(project, module_id, "OK 图状态已变更")
        return changed

    def clear(
        self,
        project: Project,
        images: ImageItem | Iterable[ImageItem],
        module_id: str | None,
        *,
        mark_changed: bool = True,
    ) -> int:
        image_list = [images] if isinstance(images, ImageItem) else list(images)
        states = self.load(project, module_id)
        changed = 0
        for image in image_list:
            if states.pop(image.image_id, None) is not None:
                changed += 1
        if changed:
            self._save(project, module_id, states)
            if mark_changed:
                self._mark_artifacts_changed(project, module_id, "标注审核状态已变更")
        return changed

    def _save(
        self,
        project: Project,
        module_id: str | None,
        states: dict[str, str],
    ) -> None:
        path = self.path(project, module_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "module_id": module_id,
            "images": dict(sorted(states.items())),
        }
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @staticmethod
    def _mark_artifacts_changed(
        project: Project,
        module_id: str | None,
        reason: str,
    ) -> None:
        if module_id is None:
            ArtifactStateService().mark_all_modules_data_changed(project, reason)
        else:
            ArtifactStateService().mark_data_changed(project, module_id, reason)
