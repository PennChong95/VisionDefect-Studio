from __future__ import annotations

import json
from pathlib import Path

from ai_defect_studio.domain.project import Project, utc_now_iso
from ai_defect_studio.services.module_storage import module_path


class ArtifactStateService:
    FILE_NAME = "artifact_state.json"

    def path(self, project: Project, module_id: str) -> Path:
        return module_path(project, module_id, "configs", self.FILE_NAME)

    def load(self, project: Project, module_id: str) -> dict[str, object]:
        path = self.path(project, module_id)
        if not path.is_file():
            return {
                "module_id": module_id,
                "data_revision": 0,
                "dataset_revision": None,
                "model_revision": None,
                "inference_revision": None,
                "dataset_status": "unknown",
                "model_status": "unknown",
                "inference_status": "unknown",
            }
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {
                "module_id": module_id,
                "data_revision": 0,
                "dataset_status": "unknown",
                "model_status": "unknown",
                "inference_status": "unknown",
            }
        return payload if isinstance(payload, dict) else {}

    def save(
        self,
        project: Project,
        module_id: str,
        state: dict[str, object],
    ) -> dict[str, object]:
        path = self.path(project, module_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        state["module_id"] = module_id
        state["updated_at"] = utc_now_iso()
        path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return state

    def mark_data_changed(self, project: Project, module_id: str, reason: str) -> None:
        state = self.load(project, module_id)
        revision = int(state.get("data_revision", 0)) + 1
        model_exists = module_path(project, module_id, "models", "best.pt").is_file()
        state.update(
            {
                "data_revision": revision,
                "dataset_status": "stale",
                "model_status": "stale" if model_exists else "missing",
                "inference_status": "stale",
                "stale_reason": reason,
            }
        )
        history = list(state.get("change_history", []))
        history.append({"revision": revision, "reason": reason, "changed_at": utc_now_iso()})
        state["change_history"] = history[-20:]
        self.save(project, module_id, state)

    def mark_all_modules_data_changed(self, project: Project, reason: str) -> None:
        workflow_path = project.root / "configs" / "workflow.json"
        if not workflow_path.is_file():
            return
        try:
            payload = json.loads(workflow_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for branch in payload.get("branches", []):
            for module in branch.get("modules", []):
                module_id = str(module.get("id", ""))
                if module_id:
                    self.mark_data_changed(project, module_id, reason)

    def mark_dataset_selection_changed(
        self,
        project: Project,
        module_id: str,
        reason: str,
        *,
        affects_training: bool,
    ) -> None:
        if affects_training:
            self.mark_data_changed(project, module_id, reason)
            return
        state = self.load(project, module_id)
        state.update(
            {
                "dataset_status": "stale",
                "inference_status": "stale",
                "stale_reason": reason,
            }
        )
        self.save(project, module_id, state)

    def mark_dataset_ready(self, project: Project, module_id: str, manifest: Path) -> None:
        state = self.load(project, module_id)
        state.update(
            {
                "dataset_revision": int(state.get("data_revision", 0)),
                "dataset_status": "ready",
                "dataset_manifest": str(manifest),
            }
        )
        self.save(project, module_id, state)

    def mark_model_ready(self, project: Project, module_id: str, model_path: Path) -> None:
        state = self.load(project, module_id)
        revision = int(state.get("data_revision", 0))
        state.update(
            {
                "model_revision": revision,
                "model_status": "ready",
                "model_path": str(model_path),
                "inference_status": "stale",
            }
        )
        self.save(project, module_id, state)

    def mark_inference_ready(self, project: Project, module_id: str, run_dir: Path) -> None:
        state = self.load(project, module_id)
        state.update(
            {
                "inference_revision": int(state.get("data_revision", 0)),
                "inference_status": "ready",
                "inference_run": str(run_dir),
            }
        )
        self.save(project, module_id, state)

    def model_is_stale(self, project: Project, module_id: str) -> bool:
        state = self.load(project, module_id)
        return state.get("model_status") == "stale"

    def stale_reason(self, project: Project, module_id: str) -> str:
        return str(self.load(project, module_id).get("stale_reason", "数据已变化"))
