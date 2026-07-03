from pathlib import Path

from PIL import Image

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.inference import InferenceConfig
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.inference_service import InferenceService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService


def write_image(path: Path, size: tuple[int, int] = (100, 80)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color="red").save(path)
    return path


def create_project_with_image(tmp_path: Path):
    source = tmp_path / "source"
    write_image(source / "a.png")
    project = ProjectService().create_project(tmp_path / "workspace", "InferProject", TaskType.DETECT)
    image = ImageBrowserModel(project).import_folder(source)[0]
    TagService().add_tag(project, name="NG", display_name="NG")
    TagService().add_tag(project, name="OK", display_name="OK")
    return project, image


def test_default_inference_config_matches_parameter_panel_defaults() -> None:
    config = InferenceConfig.default()

    assert config.mode == "quick"
    assert config.max_objects == 500
    assert config.class_filter_enabled is False
    assert config.iou_threshold == 0.20
    assert config.feature_threshold == 0.50
    assert config.class_filters["NG"].enabled is True
    assert config.class_filters["OK"].enabled is True


def test_inference_service_saves_and_loads_config(tmp_path: Path) -> None:
    project, _image = create_project_with_image(tmp_path)
    service = InferenceService()
    config = InferenceConfig.default()
    config.max_objects = 25

    service.save_config(project, config)
    loaded = service.load_config(project)

    assert loaded.max_objects == 25
    assert (project.root / "configs/infer_config.json").is_file()


def test_inference_service_runs_single_image_and_writes_result(tmp_path: Path) -> None:
    project, image = create_project_with_image(tmp_path)
    service = InferenceService()

    result = service.run_single(project, image, InferenceConfig.default())

    assert result.image_name == "a.png"
    assert result.result in {"OK", "NG"}
    assert result.inference_time_ms >= 0
    assert (project.root / "runs/infer_001/results/a.json").is_file()


def test_inference_service_runs_batch(tmp_path: Path) -> None:
    project, _image = create_project_with_image(tmp_path)

    results = InferenceService().run_batch(project, InferenceConfig.default())

    assert len(results) == 1
    assert results[0].image_name == "a.png"
