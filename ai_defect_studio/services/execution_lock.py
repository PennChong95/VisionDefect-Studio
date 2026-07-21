from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Callable
from uuid import uuid4

from ai_defect_studio.domain.project import Project, utc_now_iso


class GpuExecutionLock:
    """Cross-process lock used to serialize access to a single local GPU."""

    def __init__(
        self,
        project: Project,
        operation: str,
        *,
        timeout_seconds: float = 3600.0,
        poll_seconds: float = 0.25,
        wait_callback: Callable[[str], None] | None = None,
    ) -> None:
        self.path = project.root / "runtime" / "gpu_execution.lock"
        self.operation = operation
        self.timeout_seconds = timeout_seconds
        self.poll_seconds = poll_seconds
        self.wait_callback = wait_callback
        self.token = uuid4().hex
        self._acquired = False

    def __enter__(self) -> "GpuExecutionLock":
        self.acquire()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.release()

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.timeout_seconds
        reported_wait = False
        while True:
            try:
                descriptor = os.open(
                    self.path,
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                )
            except FileExistsError:
                if self._remove_stale_lock():
                    continue
                if time.monotonic() >= deadline:
                    owner = self.owner()
                    operation = owner.get("operation", "其他任务") if owner else "其他任务"
                    raise TimeoutError(f"等待 GPU 超时，当前占用任务：{operation}")
                if not reported_wait and self.wait_callback is not None:
                    self.wait_callback("GPU 正被其他任务使用，已进入串行等待队列")
                    reported_wait = True
                time.sleep(self.poll_seconds)
                continue
            payload = {
                "pid": os.getpid(),
                "token": self.token,
                "operation": self.operation,
                "acquired_at": utc_now_iso(),
            }
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                json.dump(payload, file, ensure_ascii=False, indent=2)
                file.write("\n")
            self._acquired = True
            return

    def release(self) -> None:
        if not self._acquired:
            return
        owner = self.owner()
        if owner and owner.get("token") == self.token:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
        self._acquired = False

    def owner(self) -> dict[str, object]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def _remove_stale_lock(self) -> bool:
        owner = self.owner()
        try:
            pid = int(owner.get("pid", 0))
        except (TypeError, ValueError):
            pid = 0
        if pid > 0 and self._process_is_alive(pid):
            return False
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True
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
