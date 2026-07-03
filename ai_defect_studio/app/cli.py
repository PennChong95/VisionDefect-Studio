from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ai_defect_studio import __version__
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.workspace_service import WorkspaceService


def run_gui() -> int:
    from PyQt5.QtWidgets import QApplication

    from ai_defect_studio.ui.main_window import MainWindow

    application = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return int(application.exec_())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai-defect-studio")
    parser.add_argument(
        "--version",
        action="store_true",
        help="Print application version and exit.",
    )
    subparsers = parser.add_subparsers(dest="command")

    workspace_parser = subparsers.add_parser("init-workspace")
    workspace_parser.add_argument("path")

    project_parser = subparsers.add_parser("create-project")
    project_parser.add_argument("workspace")
    project_parser.add_argument("name")
    project_parser.add_argument(
        "--task",
        choices=[task.value for task in TaskType],
        default=TaskType.DETECT.value,
    )
    project_parser.add_argument("--description", default="")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"AI Defect Studio {__version__}")
        return 0

    if args.command == "init-workspace":
        workspace = WorkspaceService().create_workspace(Path(args.path))
        print(f"Workspace created: {workspace.root}")
        return 0

    if args.command == "create-project":
        workspace = WorkspaceService().create_workspace(Path(args.workspace))
        project = ProjectService().create_project(
            workspace_root=workspace.root,
            name=args.name,
            task_type=TaskType(args.task),
            description=args.description,
        )
        print(f"Project created: {project.root}")
        return 0

    return run_gui()
