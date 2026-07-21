from __future__ import annotations

import faulthandler
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import platform
import sys
import threading


_LOGGER_NAME = "ai_defect_studio.runtime"
_INSTALL_LOCK = threading.Lock()
_installed = False
_fault_stream = None
_previous_excepthook = None
_previous_threading_excepthook = None
_previous_qt_message_handler = None


def runtime_log_directory() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return root / "VisionDefect Studio" / "logs"


def _configure_logger() -> logging.Logger:
    logger = logging.getLogger(_LOGGER_NAME)
    if logger.handlers:
        return logger

    log_directory = runtime_log_directory()
    log_directory.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_directory / "application.log",
        maxBytes=4 * 1024 * 1024,
        backupCount=4,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s [%(threadName)s] %(message)s",
            "%Y-%m-%d %H:%M:%S",
        )
    )
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def report_runtime_exception(context: str, error: BaseException) -> None:
    logger = _configure_logger()
    logger.error(
        "%s: %s",
        context,
        error,
        exc_info=(type(error), error, error.__traceback__),
    )


def install_runtime_diagnostics() -> Path:
    global _installed
    global _fault_stream
    global _previous_excepthook
    global _previous_threading_excepthook
    global _previous_qt_message_handler

    with _INSTALL_LOCK:
        log_directory = runtime_log_directory()
        if _installed:
            return log_directory

        logger = _configure_logger()
        fault_path = log_directory / "native-fault.log"
        _fault_stream = fault_path.open("a", encoding="utf-8", buffering=1)
        faulthandler.enable(file=_fault_stream, all_threads=True)

        _previous_excepthook = sys.excepthook

        def exception_hook(exc_type, exc_value, traceback) -> None:
            logger.critical(
                "Unhandled Python exception",
                exc_info=(exc_type, exc_value, traceback),
            )
            if _previous_excepthook is not None:
                _previous_excepthook(exc_type, exc_value, traceback)

        sys.excepthook = exception_hook

        if hasattr(threading, "excepthook"):
            _previous_threading_excepthook = threading.excepthook

            def threading_exception_hook(args) -> None:
                logger.critical(
                    "Unhandled exception in thread %s",
                    args.thread.name if args.thread is not None else "unknown",
                    exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
                )
                if _previous_threading_excepthook is not None:
                    _previous_threading_excepthook(args)

            threading.excepthook = threading_exception_hook

        try:
            from PyQt5.QtCore import QT_VERSION_STR, qInstallMessageHandler
            from PyQt5.Qt import PYQT_VERSION_STR

            qt_levels = {
                0: logging.DEBUG,
                1: logging.WARNING,
                2: logging.CRITICAL,
                3: logging.ERROR,
                4: logging.INFO,
            }

            def qt_message_handler(mode, context, message) -> None:
                source = getattr(context, "file", None) or "Qt"
                line = getattr(context, "line", 0) or 0
                logger.log(qt_levels.get(int(mode), logging.INFO), "%s:%s %s", source, line, message)

            _previous_qt_message_handler = qInstallMessageHandler(qt_message_handler)
            logger.info(
                "Runtime diagnostics started | Python %s | PyQt %s | Qt %s | %s",
                platform.python_version(),
                PYQT_VERSION_STR,
                QT_VERSION_STR,
                platform.platform(),
            )
        except (ImportError, RuntimeError) as error:
            logger.warning("Qt diagnostics could not be installed: %s", error)

        _installed = True
        return log_directory
