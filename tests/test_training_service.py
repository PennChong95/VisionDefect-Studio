from pathlib import Path
import json

from PIL import Image

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.domain.training import TrainConfig
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.training_service import TrainingService


def create_project(tmp_path: Path):
    return ProjectService().create_project(tmp_path / "workspace", "TrainProject", TaskType.DETECT)


def write_training_image(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 32), color="blue").save(path)


def test_default_train_config_matches_parameter_panel_defaults() -> None:
    config = TrainConfig.default()

    assert config.epochs == 800
    assert config.batch_size == 4
    assert config.model_arch == "complex"
    assert config.image_size == 512
    assert config.split_train == 80
    assert config.split_val == 20
    assert config.split_test == 0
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


def test_training_service_rejects_training_when_dataset_is_not_ready(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    service = TrainingService()

    try:
        service.start_training(project, TrainConfig.default())
    except ValueError as exc:
        assert "dataset" in str(exc).lower() or "数据集" in str(exc)
    else:
        raise AssertionError("Expected incomplete training dataset to be rejected")

    assert not (project.root / "models/best.pt").exists()


def test_training_service_uses_ultralytics_when_dataset_is_ready(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    write_training_image(project.root / "images/train/a.png")
    write_training_image(project.root / "images/val/b.png")
    (project.root / "labels/train").mkdir(parents=True)
    (project.root / "labels/val").mkdir(parents=True)
    (project.root / "labels/train/a.txt").write_text("0 0.5 0.5 0.25 0.25\n", encoding="utf-8")
    (project.root / "labels/val/b.txt").write_text("0 0.5 0.5 0.25 0.25\n", encoding="utf-8")
    calls: list[dict[str, object]] = []

    class FakeYOLO:
        def __init__(self, model_name: str) -> None:
            calls.append({"model_name": model_name})

        def train(self, **kwargs):
            calls[-1]["train_kwargs"] = kwargs
            save_dir = Path(str(kwargs["project"])) / str(kwargs["name"])
            weights = save_dir / "weights"
            weights.mkdir(parents=True, exist_ok=True)
            (weights / "best.pt").write_text("fake-best\n", encoding="utf-8")
            (weights / "last.pt").write_text("fake-last\n", encoding="utf-8")
            (save_dir / "results.csv").write_text(
                "epoch,metrics/precision(B),metrics/recall(B),metrics/mAP50(B),metrics/mAP50-95(B)\n"
                "1,0.9,0.8,0.7,0.6\n",
                encoding="utf-8",
            )

            class Result:
                pass

            result = Result()
            result.save_dir = str(save_dir)
            return result

    config = TrainConfig.default()
    config.epochs = 1
    config.batch_size = 1
    config.image_size = 64
    config.device = "gpu"
    run = TrainingService(yolo_model_cls=FakeYOLO).start_training(project, config)

    assert run.status == "completed"
    assert calls[0]["model_name"] == "yolo11s.pt"
    train_kwargs = calls[0]["train_kwargs"]
    assert train_kwargs["epochs"] == 1
    assert train_kwargs["batch"] == 1
    assert train_kwargs["imgsz"] == 64
    assert train_kwargs["device"] == "0"
    assert (project.root / "models/best.pt").read_text(encoding="utf-8") == "fake-best\n"
    assert run.metrics == {
        "precision": 0.9,
        "recall": 0.8,
        "mAP50": 0.7,
        "mAP50-95": 0.6,
    }
    state = json.loads((project.root / "runs/train_001/run_state.json").read_text(encoding="utf-8"))
    assert state["status"] == "completed"
    assert state["best_model"].endswith("best.pt")


def test_training_service_marks_run_failed_when_best_model_is_missing(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    write_training_image(project.root / "images/train/a.png")
    write_training_image(project.root / "images/val/b.png")
    (project.root / "labels/train").mkdir(parents=True)
    (project.root / "labels/val").mkdir(parents=True)
    (project.root / "labels/train/a.txt").write_text("0 0.5 0.5 0.25 0.25\n", encoding="utf-8")
    (project.root / "labels/val/b.txt").write_text("0 0.5 0.5 0.25 0.25\n", encoding="utf-8")

    class FakeYOLOWithoutWeights:
        def __init__(self, _model_name: str) -> None:
            pass

        def train(self, **kwargs):
            save_dir = Path(str(kwargs["project"])) / str(kwargs["name"])
            save_dir.mkdir(parents=True, exist_ok=True)

            class Result:
                pass

            result = Result()
            result.save_dir = save_dir
            return result

    try:
        TrainingService(yolo_model_cls=FakeYOLOWithoutWeights).start_training(
            project, TrainConfig.default()
        )
    except RuntimeError as exc:
        assert "best.pt" in str(exc)
    else:
        raise AssertionError("Expected training without best.pt to fail")

    state = json.loads((project.root / "runs/train_001/run_state.json").read_text(encoding="utf-8"))
    assert state["status"] == "failed"
    assert "best.pt" in state["error"]
    assert not (project.root / "models/best.pt").exists()


def test_training_model_name_matches_task_and_pretrained_mode(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    service = TrainingService()
    config = TrainConfig.default()

    assert service.model_name_for(project, config, TaskType.DETECT) == "yolo11s.pt"
    assert service.model_name_for(project, config, TaskType.SEGMENT) == "yolo11s-seg.pt"
    assert service.model_name_for(project, config, TaskType.CLASSIFY) == "yolo11s-cls.pt"

    config.pretrained = False
    assert service.model_name_for(project, config, TaskType.CLASSIFY) == "yolo11s-cls.yaml"
