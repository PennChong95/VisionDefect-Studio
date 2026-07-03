from pathlib import Path

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.domain.training import TrainConfig
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.training_service import TrainingService


def create_project(tmp_path: Path):
    return ProjectService().create_project(tmp_path / "workspace", "TrainProject", TaskType.DETECT)


def test_default_train_config_matches_parameter_panel_defaults() -> None:
    config = TrainConfig.default()

    assert config.epochs == 800
    assert config.batch_size == 4
    assert config.model_arch == "complex"
    assert config.image_size == 512
    assert config.augmentation.vertical_flip is True
    assert config.augmentation.horizontal_flip is True
    assert config.augmentation.center_symmetric_rotate is True
    assert config.augmentation.light_rotate is False
    assert config.augmentation.rotate_angle_min == -10.0
    assert config.augmentation.rotate_angle_max == 10.0


def test_training_service_saves_and_loads_config(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    service = TrainingService()
    config = TrainConfig.default()
    config.epochs = 12
    config.batch_size = 2

    service.save_config(project, config)
    loaded = service.load_config(project)

    assert loaded.epochs == 12
    assert loaded.batch_size == 2
    assert (project.root / "configs/train_config.json").is_file()


def test_training_service_prepares_dataset_yaml(tmp_path: Path) -> None:
    project = create_project(tmp_path)

    dataset_yaml = TrainingService().prepare_dataset_yaml(project)

    assert dataset_yaml == project.root / "configs/dataset.yaml"
    content = dataset_yaml.read_text(encoding="utf-8")
    assert "train:" in content
    assert "val:" in content
    assert "names:" in content


def test_training_service_start_training_creates_run_outputs(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    service = TrainingService()

    run = service.start_training(project, TrainConfig.default())

    assert run.status == "completed"
    assert run.run_dir.is_dir()
    assert (run.run_dir / "train.log").is_file()
    assert (run.run_dir / "results.csv").is_file()
    assert (project.root / "models/best.pt").is_file()
    assert (project.root / "models/last.pt").is_file()
    assert "mAP50" in run.metrics
