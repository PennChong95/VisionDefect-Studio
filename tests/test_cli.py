from pathlib import Path

from ai_defect_studio.app.cli import main
from ai_defect_studio.app import cli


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
