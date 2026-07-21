from __future__ import annotations

import os
import tempfile
from pathlib import Path

settings_root = Path(tempfile.mkdtemp(prefix="visiondefect-tests-"))
os.environ["VISION_DEFECT_SETTINGS_PATH"] = str(settings_root / "settings.ini")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_qt_application = None


def pytest_sessionstart(session) -> None:
    global _qt_application
    from PyQt5.QtWidgets import QApplication

    _qt_application = QApplication.instance() or QApplication([])
