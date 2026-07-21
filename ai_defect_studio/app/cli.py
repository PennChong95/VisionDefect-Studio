from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ai_defect_studio import __version__
from ai_defect_studio.domain.model_export import ExportConfig
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.model_export_service import ModelExportService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.workspace_service import WorkspaceService


def run_gui() -> int:
    from ai_defect_studio.app.runtime_diagnostics import install_runtime_diagnostics
    from PyQt5.QtWidgets import QApplication

    from ai_defect_studio.ui.main_window import MainWindow

    install_runtime_diagnostics()
    application = QApplication.instance() or QApplication(sys.argv)
    application.setOrganizationName("VisionDefect")
    application.setApplicationName("VisionDefectStudio")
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

    export_parser = subparsers.add_parser("export-model-package")
    export_parser.add_argument("project")
    export_parser.add_argument("--model", required=True)
    export_parser.add_argument("--name", default="")
    export_parser.add_argument("--input-size", type=int, default=640)
    export_parser.add_argument("--conf", type=float, default=0.25)
    export_parser.add_argument("--iou", type=float, default=0.45)
    export_parser.add_argument("--max-detections", type=int, default=300)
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

    if args.command == "export-model-package":
        project = ProjectService().load_project(Path(args.project))
        package = ModelExportService().create_release_package(
            project,
            ExportConfig(
                model_path=Path(args.model),
                package_name=args.name,
                input_size=args.input_size,
                conf_threshold=args.conf,
                iou_threshold=args.iou,
                max_detections=args.max_detections,
            ),
        )
        print(f"Model package created: {package.root}")
        return 0

    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
