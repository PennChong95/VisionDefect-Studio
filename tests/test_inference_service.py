from pathlib import Path
import json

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


def test_inference_service_rejects_single_image_without_model(tmp_path: Path) -> None:
    project, image = create_project_with_image(tmp_path)
    service = InferenceService()

    try:
        service.run_single(project, image, InferenceConfig.default())
    except FileNotFoundError as exc:
        assert "best.pt" in str(exc)
    else:
        raise AssertionError("Expected inference without a model to fail")


def test_inference_service_rejects_batch_without_model(tmp_path: Path) -> None:
    project, _image = create_project_with_image(tmp_path)

    try:
        InferenceService().run_batch(project, InferenceConfig.default())
    except FileNotFoundError as exc:
        assert "best.pt" in str(exc)
    else:
        raise AssertionError("Expected batch inference without a model to fail")


def test_inference_service_uses_ultralytics_model_when_model_path_is_configured(tmp_path: Path) -> None:
    project, image = create_project_with_image(tmp_path)
    model_path = tmp_path / "model.pt"
    model_path.write_text("fake-model\n", encoding="utf-8")
    calls: list[dict[str, object]] = []

    class FakeTensor:
        def __init__(self, values):
            self._values = values

        def cpu(self):
            return self

        def numpy(self):
            return self._values

        def tolist(self):
            return self._values

    class FakeBoxes:
        xyxy = FakeTensor([[10.2, 12.4, 42.8, 50.1]])
        conf = FakeTensor([0.93])
        cls = FakeTensor([0])

    class FakeResult:
        names = {0: "NG"}
        boxes = FakeBoxes()
        masks = None

    class FakeYOLO:
        def __init__(self, path: str) -> None:
            calls.append({"path": path})

        def predict(self, **kwargs):
            calls[-1]["predict_kwargs"] = kwargs
            return [FakeResult()]

    config = InferenceConfig.default()
    config.model_path = str(model_path)
    config.input_size = 64
    config.feature_threshold = 0.5
    config.device = "gpu"
    result = InferenceService(yolo_model_cls=FakeYOLO).run_single(project, image, config)

    assert calls[0]["path"] == str(model_path)
    predict_kwargs = calls[0]["predict_kwargs"]
    assert predict_kwargs["source"] == str(project.root / image.relative_path)
    assert predict_kwargs["imgsz"] == 64
    assert predict_kwargs["conf"] == 0.5
    assert predict_kwargs["device"] == "0"
    assert result.result == "NG"
    assert result.objects[0].class_name == "NG"
    assert result.objects[0].confidence == 0.93
    assert result.objects[0].bbox == {
        "x1": 10,
        "y1": 12,
        "x2": 43,
        "y2": 50,
        "width": 33,
        "height": 38,
    }


def test_batch_inference_reuses_one_model_and_persists_run_state(tmp_path: Path) -> None:
    project, _image = create_project_with_image(tmp_path)
    second_source = write_image(tmp_path / "source" / "b.png")
    Image.new("RGB", (100, 80), color="blue").save(second_source)
    ImageBrowserModel(project).import_files([second_source])
    model_path = tmp_path / "model.pt"
    model_path.write_text("fake-model\n", encoding="utf-8")
    model_instances: list[str] = []

    class FakeTensor:
        def __init__(self, values):
            self._values = values

        def cpu(self):
            return self

        def numpy(self):
            return self

        def tolist(self):
            return self._values

    class FakeBoxes:
        xyxy = FakeTensor([])
        conf = FakeTensor([])
        cls = FakeTensor([])

    class FakeResult:
        names = {0: "NG"}
        boxes = FakeBoxes()
        masks = None

    class FakeYOLO:
        def __init__(self, path: str) -> None:
            model_instances.append(path)

        def predict(self, **_kwargs):
            return [FakeResult()]

    config = InferenceConfig.default()
    config.model_path = str(model_path)
    progress: list[int] = []
    results = InferenceService(yolo_model_cls=FakeYOLO).run_batch(
        project,
        config,
        progress_callback=lambda percent, _message: progress.append(percent),
    )

    assert len(results) == 2
    assert model_instances == [str(model_path)]
    assert progress[-1] == 100
    state = json.loads((project.root / "runs/infer_001/run_state.json").read_text(encoding="utf-8"))
    assert state["status"] == "completed"
    assert state["image_count"] == 2

    selected_id = results[1].image_id
    selected_results = InferenceService(yolo_model_cls=FakeYOLO).run_batch(
        project,
        config,
        image_ids={selected_id},
    )

    assert [result.image_id for result in selected_results] == [selected_id]
    selected_state = json.loads(
        (project.root / "runs/infer_002/run_state.json").read_text(encoding="utf-8")
    )
    assert selected_state["image_count"] == 1


def test_classification_inference_uses_threshold_and_full_image_geometry(tmp_path: Path) -> None:
    project, image = create_project_with_image(tmp_path)
    model_path = tmp_path / "classifier.pt"
    model_path.write_text("fake-model\n", encoding="utf-8")

    class FakeConfidence:
        def item(self):
            return 0.91

    class FakeProbabilities:
        top1 = 1
        top1conf = FakeConfidence()

    class FakeResult:
        names = {0: "NG", 1: "OK"}
        probs = FakeProbabilities()

    class FakeYOLO:
        def __init__(self, _path: str) -> None:
            pass

        def predict(self, **_kwargs):
            return [FakeResult()]

    config = InferenceConfig.default()
    config.model_path = str(model_path)
    config.feature_threshold = 0.9
    result = InferenceService(yolo_model_cls=FakeYOLO).run_single(
        project,
        image,
        config,
        task_type=TaskType.CLASSIFY,
    )

    assert result.result == "OK"
    assert result.objects[0].class_name == "OK"
    assert result.objects[0].bbox["width"] == 100
    assert result.objects[0].bbox["height"] == 80

    config.feature_threshold = 0.95
    filtered = InferenceService(yolo_model_cls=FakeYOLO).run_single(
        project,
        image,
        config,
        task_type=TaskType.CLASSIFY,
    )
    assert filtered.objects == []


def test_classification_inference_matches_ultralytics_folder_order(tmp_path: Path) -> None:
    project, image = create_project_with_image(tmp_path)
    module_id = "classify-module"
    from ai_defect_studio.services.tag_service import TagService

    TagService().add_tag(project, "ok", display_name="OK", module_id=module_id)
    TagService().add_tag(project, "ng", display_name="Defect", module_id=module_id)
    model_path = tmp_path / "classifier.pt"
    model_path.write_text("fake-model\n", encoding="utf-8")

    class FakeProbabilities:
        top1 = 0
        top1conf = 0.95

    class FakeResult:
        names = {0: "ng", 1: "ok"}
        probs = FakeProbabilities()

    class FakeYOLO:
        def __init__(self, _path: str) -> None:
            pass

        def predict(self, **_kwargs):
            return [FakeResult()]

    config = InferenceConfig.default()
    config.model_path = str(model_path)
    result = InferenceService(yolo_model_cls=FakeYOLO).run_single(
        project,
        image,
        config,
        module_id=module_id,
        task_type=TaskType.CLASSIFY,
    )

    assert result.objects[0].class_name == "ng"
    assert result.objects[0].display_name == "Defect"


def test_segmentation_inference_restores_roi_offset_for_box_and_polygon(tmp_path: Path) -> None:
    project, image = create_project_with_image(tmp_path)
    model_path = tmp_path / "segment.pt"
    model_path.write_text("fake-model\n", encoding="utf-8")

    class FakeTensor:
        def __init__(self, values):
            self._values = values

        def cpu(self):
            return self

        def numpy(self):
            return self

        def tolist(self):
            return self._values

    class FakeBoxes:
        xyxy = FakeTensor([[1, 2, 20, 15]])
        conf = FakeTensor([0.88])
        cls = FakeTensor([0])

    class FakeMasks:
        xy = [FakeTensor([[1, 2], [20, 2], [20, 15], [1, 15]])]

    class FakeResult:
        names = {0: "NG"}
        boxes = FakeBoxes()
        masks = FakeMasks()

    class FakeYOLO:
        def __init__(self, _path: str) -> None:
            pass

        def predict(self, **_kwargs):
            return [FakeResult()]

    config = InferenceConfig.default()
    config.model_path = str(model_path)
    result = InferenceService(yolo_model_cls=FakeYOLO).run_single(
        project,
        image,
        config,
        task_type=TaskType.SEGMENT,
        roi=(10, 5, 60, 50),
    )

    assert result.objects[0].bbox["x1"] == 11
    assert result.objects[0].bbox["y1"] == 7
    assert result.objects[0].polygon[0] == [11, 7]
