from pathlib import Path

from ai_defect_studio.app.cli import main
from ai_defect_studio.app import cli
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService


def test_cli_prints_version(capsys) -> None:
    exit_code = main(["--version"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "AI Defect Studio" in captured.out


def test_cli_creates_project(tmp_path: Path) -> None:
    exit_code = main(
        [
            "create-project",
            str(tmp_path / "AIProjects"),
            "CliProject",
            "--task",
            "detect",
        ]
    )

    assert exit_code == 0
    assert (tmp_path / "AIProjects" / "CliProject" / "project.json").is_file()


def test_cli_starts_gui_when_no_command_is_given(monkeypatch) -> None:
    calls = []

    def fake_run_gui() -> int:
        calls.append("started")
        return 0

    monkeypatch.setattr(cli, "run_gui", fake_run_gui)

    exit_code = main([])

    assert exit_code == 0
    assert calls == ["started"]


def test_cli_exports_model_package(tmp_path: Path, monkeypatch, capsys) -> None:
    project = ProjectService().create_project(tmp_path / "workspace", "CliExportProject", TaskType.DETECT)
    model_path = project.root / "models" / "best.pt"
    model_path.write_text("fake-pt\n", encoding="utf-8")

    class FakeExportService:
        def create_release_package(self, loaded_project, config):
            assert loaded_project.root == project.root
            assert config.model_path == model_path
            assert config.package_name == "cli_package"

            class Package:
                root = project.root / "exports" / "cli_package"

            Package.root.mkdir(parents=True)
            return Package()

    monkeypatch.setattr(cli, "ModelExportService", FakeExportService)

    exit_code = main(
        [
            "export-model-package",
            str(project.root),
            "--model",
            str(model_path),
            "--name",
            "cli_package",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Model package created:" in captured.out
    assert "cli_package" in captured.out
