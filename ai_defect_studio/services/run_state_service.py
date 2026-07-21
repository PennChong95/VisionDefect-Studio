from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.module_storage import module_path


class RunStateService:
    FILE_NAME = "run_state.json"

    def write(self, run_dir: Path, status: str, **details: object) -> dict[str, object]:
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / self.FILE_NAME
        payload: dict[str, object] = {}
        if path.is_file():
            try:
                payload.update(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                payload = {}
        now = datetime.now(timezone.utc).isoformat()
        payload.setdefault("started_at", now)
        payload.update(details)
        payload["status"] = status
        if status == "running":
            payload["pid"] = os.getpid()
        payload["updated_at"] = now
        if status in {"completed", "failed", "interrupted"}:
            payload["finished_at"] = now
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return payload

    def mark_latest_interrupted(
        self,
        project: Project,
        module_id: str | None,
        run_prefix: str,
        reason: str = "用户停止任务",
    ) -> Path | None:
        runs_root = module_path(project, module_id, "runs")
        candidates = sorted(runs_root.glob(f"{run_prefix}_*"), reverse=True)
        for run_dir in candidates:
            state_path = run_dir / self.FILE_NAME
            if not state_path.is_file():
                continue
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if state.get("status") != "running":
                continue
            self.write(run_dir, "interrupted", error=reason)
            return run_dir
        return None

    def recover_abandoned_runs(self, project: Project) -> list[Path]:
        recovered: list[Path] = []
        state_paths = list((project.root / "runs").glob("*/run_state.json"))
        state_paths.extend((project.root / "modules").glob("*/runs/*/run_state.json"))
        for state_path in state_paths:
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if state.get("status") != "running":
                continue
            try:
                pid = int(state.get("pid", 0))
            except (TypeError, ValueError):
                pid = 0
            if pid > 0 and self._process_is_alive(pid):
                continue
            self.write(
                state_path.parent,
                "interrupted",
                error="应用恢复时发现上次任务未正常结束",
                recovered=True,
            )
            recovered.append(state_path.parent)
        return recovered

    @staticmethod
    def _process_is_alive(pid: int) -> bool:
        if pid == os.getpid():
            return True
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False
        return True
