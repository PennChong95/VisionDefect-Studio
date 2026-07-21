from pathlib import Path
import importlib.util
import sys
import types

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.model_export_service import ExportConfig, ModelExportService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService


def create_project(tmp_path: Path):
    project = ProjectService().create_project(tmp_path / "workspace", "ExportProject", TaskType.DETECT)
    TagService().add_tag(project, name="scratch", display_name="Scratch", color="#FF5C7A")
    return project


def test_model_export_service_creates_complete_release_package(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    model_path = project.root / "models" / "best.pt"
    model_path.write_text("fake-pt\n", encoding="utf-8")
    calls: list[dict[str, object]] = []

    class FakeYOLO:
        def __init__(self, path: str) -> None:
            calls.append({"path": path})

        def export(self, **kwargs):
            calls[-1]["export_kwargs"] = kwargs
            onnx_path = model_path.with_suffix(".onnx")
            onnx_path.write_text("fake-onnx\n", encoding="utf-8")
            return str(onnx_path)

    package = ModelExportService(yolo_model_cls=FakeYOLO).create_release_package(
        project,
        ExportConfig(
            model_path=model_path,
            package_name="scratch_detector_v1",
            input_size=640,
            conf_threshold=0.35,
            iou_threshold=0.45,
            max_detections=300,
        ),
    )

    assert package.root == project.root / "exports" / "scratch_detector_v1"
    assert package.model_pt == package.root / "model.pt"
    assert package.model_onnx == package.root / "model.onnx"
    assert package.model_pt.read_text(encoding="utf-8") == "fake-pt\n"
    assert package.model_onnx.read_text(encoding="utf-8") == "fake-onnx\n"
    assert (package.root / "classes.json").is_file()
    assert (package.root / "model_info.json").is_file()
    assert (package.root / "preprocess.json").is_file()
    assert (package.root / "postprocess.json").is_file()
    assert (package.root / "runtime_config.json").is_file()
    assert (package.root / "README.md").is_file()
    assert (package.root / "examples" / "python" / "demo.py").is_file()
    assert (package.root / "sdk" / "python" / "ai_defect_runtime.py").is_file()
    assert calls[0]["path"] == str(model_path)
    assert calls[0]["export_kwargs"]["format"] == "onnx"
    assert calls[0]["export_kwargs"]["imgsz"] == 640
    assert calls[0]["export_kwargs"]["opset"] == 12


def test_model_export_service_writes_runtime_configuration(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    model_path = project.root / "models" / "best.pt"
    model_path.write_text("fake-pt\n", encoding="utf-8")

    class FakeYOLO:
        def __init__(self, _path: str) -> None:
            pass

        def export(self, **_kwargs):
            onnx_path = model_path.with_suffix(".onnx")
            onnx_path.write_text("fake-onnx\n", encoding="utf-8")
            return str(onnx_path)

    package = ModelExportService(yolo_model_cls=FakeYOLO).create_release_package(
        project,
        ExportConfig(model_path=model_path, package_name="runtime_config_check"),
    )

    model_info = package.read_json("model_info.json")
    preprocess = package.read_json("preprocess.json")
    postprocess = package.read_json("postprocess.json")
    runtime_config = package.read_json("runtime_config.json")

    assert model_info["model_name"] == "runtime_config_check"
    assert model_info["task_type"] == "detect"
    assert model_info["format"] == "onnx"
    assert model_info["framework"] == "Ultralytics YOLO"
    assert preprocess["resize_mode"] == "letterbox"
    assert preprocess["input_size"] == 640
    assert postprocess["conf_threshold"] == 0.25
    assert postprocess["return_bbox"] is True
    assert runtime_config["model"] == "model.onnx"
    assert runtime_config["classes"] == "classes.json"


def test_classification_export_uses_ultralytics_folder_class_order(tmp_path: Path) -> None:
    project = ProjectService().create_project(
        tmp_path / "workspace", "ClassOrder", TaskType.CLASSIFY
    )
    module_id = "classify-module"
    TagService().add_tag(project, name="ok", module_id=module_id)
    TagService().add_tag(project, name="ng", module_id=module_id)

    payload = ModelExportService().classes_payload(
        project,
        module_id=module_id,
        task_type="classify",
    )

    assert [(item["id"], item["name"]) for item in payload["classes"]] == [
        (0, "ng"),
        (1, "ok"),
    ]


def test_model_export_service_rejects_missing_model(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    missing_model = project.root / "models" / "missing.pt"

    try:
        ModelExportService().create_release_package(project, ExportConfig(model_path=missing_model))
    except FileNotFoundError as exc:
        assert "missing.pt" in str(exc)
    else:
        raise AssertionError("Expected missing model export to fail")


def test_generated_python_sdk_runs_detection_postprocess(tmp_path: Path, monkeypatch) -> None:
    project = create_project(tmp_path)
    model_path = project.root / "models" / "best.pt"
    model_path.write_text("fake-pt\n", encoding="utf-8")

    class FakeYOLO:
        def __init__(self, _path: str) -> None:
            pass

        def export(self, **_kwargs):
            onnx_path = model_path.with_suffix(".onnx")
            onnx_path.write_text("fake-onnx\n", encoding="utf-8")
            return str(onnx_path)

    package = ModelExportService(yolo_model_cls=FakeYOLO).create_release_package(
        project,
        ExportConfig(
            model_path=model_path,
            package_name="sdk_runtime_check",
            input_size=64,
            conf_threshold=0.25,
        ),
    )
    image_path = tmp_path / "part.png"
    from PIL import Image

    Image.new("RGB", (64, 64), color="white").save(image_path)

    class FakeInput:
        name = "images"

    class FakeSession:
        def __init__(self, _model_path: str) -> None:
            pass

        def get_inputs(self):
            return [FakeInput()]

        def run(self, _outputs, _inputs):
            import numpy as np

            return [np.array([[[32.0, 32.0, 20.0, 20.0, 0.9]]], dtype=np.float32)]

    fake_ort = types.SimpleNamespace(InferenceSession=FakeSession)
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort)

    sdk_path = package.root / "sdk" / "python" / "ai_defect_runtime.py"
    spec = importlib.util.spec_from_file_location("generated_ai_defect_runtime", sdk_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result = module.AiDefectRuntime(package.root).predict(image_path)

    assert result["result"] == "NG"
    assert result["objects"] == [
        {
            "class_id": 0,
            "class_name": "scratch",
            "display_name": "Scratch",
            "confidence": 0.9,
            "bbox": {
                "x1": 22,
                "y1": 22,
                "x2": 42,
                "y2": 42,
                "width": 20,
                "height": 20,
            },
        }
    ]


def test_generated_python_sdk_handles_channel_first_yolo_output(tmp_path: Path, monkeypatch) -> None:
    project = create_project(tmp_path)
    model_path = project.root / "models" / "best.pt"
    model_path.write_text("fake-pt\n", encoding="utf-8")

    class FakeYOLO:
        def __init__(self, _path: str) -> None:
            pass

        def export(self, **_kwargs):
            onnx_path = model_path.with_suffix(".onnx")
            onnx_path.write_text("fake-onnx\n", encoding="utf-8")
            return str(onnx_path)

    package = ModelExportService(yolo_model_cls=FakeYOLO).create_release_package(
        project,
        ExportConfig(
            model_path=model_path,
            package_name="sdk_channel_first_check",
            input_size=64,
            conf_threshold=0.25,
        ),
    )
    image_path = tmp_path / "part.png"
    from PIL import Image

    Image.new("RGB", (64, 64), color="white").save(image_path)

    class FakeInput:
        name = "images"

    class FakeSession:
        def __init__(self, _model_path: str) -> None:
            pass

        def get_inputs(self):
            return [FakeInput()]

        def run(self, _outputs, _inputs):
            import numpy as np

            return [np.array([[[32.0], [32.0], [20.0], [20.0], [0.9]]], dtype=np.float32)]

    fake_ort = types.SimpleNamespace(InferenceSession=FakeSession)
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort)

    sdk_path = package.root / "sdk" / "python" / "ai_defect_runtime.py"
    spec = importlib.util.spec_from_file_location("generated_ai_defect_runtime_channel_first", sdk_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result = module.AiDefectRuntime(package.root).predict(image_path)

    assert result["result"] == "NG"
    assert result["objects"][0]["class_name"] == "scratch"
    assert result["objects"][0]["bbox"]["width"] == 20


def test_generated_python_sdk_runs_classification_postprocess(tmp_path: Path, monkeypatch) -> None:
    project = ProjectService().create_project(
        tmp_path / "workspace", "ClassifyExport", TaskType.CLASSIFY
    )
    TagService().add_tag(project, name="NG", display_name="NG")
    TagService().add_tag(project, name="OK", display_name="OK")
    model_path = project.root / "models" / "best.pt"
    model_path.write_text("fake-pt\n", encoding="utf-8")

    class FakeYOLO:
        def __init__(self, _path: str) -> None:
            pass

        def export(self, **_kwargs):
            onnx_path = model_path.with_suffix(".onnx")
            onnx_path.write_text("fake-onnx\n", encoding="utf-8")
            return str(onnx_path)

    package = ModelExportService(yolo_model_cls=FakeYOLO).create_release_package(
        project,
        ExportConfig(
            model_path=model_path,
            package_name="classification_sdk_check",
            task_type="classify",
            input_size=64,
        ),
    )
    image_path = tmp_path / "part.png"
    from PIL import Image

    Image.new("RGB", (64, 64), color="white").save(image_path)

    class FakeInput:
        name = "images"

    class FakeSession:
        def __init__(self, _model_path: str) -> None:
            pass

        def get_inputs(self):
            return [FakeInput()]

        def run(self, _outputs, _inputs):
            import numpy as np

            return [np.array([[0.1, 0.9]], dtype=np.float32)]

    monkeypatch.setitem(
        sys.modules,
        "onnxruntime",
        types.SimpleNamespace(InferenceSession=FakeSession),
    )
    sdk_path = package.root / "sdk" / "python" / "ai_defect_runtime.py"
    spec = importlib.util.spec_from_file_location("generated_classification_runtime", sdk_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result = module.AiDefectRuntime(package.root).predict(image_path)

    assert result["task_type"] == "classify"
    assert result["result"] == "OK"
    assert result["objects"][0]["class_name"] == "OK"
    assert result["objects"][0]["confidence"] == 0.9


def test_generated_python_sdk_applies_and_restores_module_roi(
    tmp_path: Path, monkeypatch
) -> None:
    project = create_project(tmp_path)
    model_path = project.root / "models" / "best.pt"
    model_path.write_text("fake-pt\n", encoding="utf-8")

    class FakeYOLO:
        def __init__(self, _path: str) -> None:
            pass

        def export(self, **_kwargs):
            onnx_path = model_path.with_suffix(".onnx")
            onnx_path.write_text("fake-onnx\n", encoding="utf-8")
            return str(onnx_path)

    package = ModelExportService(yolo_model_cls=FakeYOLO).create_release_package(
        project,
        ExportConfig(
            model_path=model_path,
            package_name="roi_runtime_check",
            input_size=64,
            roi=(20, 10, 60, 60),
        ),
    )
    image_path = tmp_path / "part.png"
    from PIL import Image
    import numpy as np

    Image.new("RGB", (100, 90), color="white").save(image_path)

    class FakeInput:
        name = "images"

    class FakeSession:
        def __init__(self, _model_path: str) -> None:
            pass

        def get_inputs(self):
            return [FakeInput()]

        def run(self, _outputs, inputs):
            tensor = inputs["images"]
            assert tensor.shape == (1, 3, 64, 64)
            return [np.array([[[32.0, 32.0, 32.0, 32.0, 0.9]]], dtype=np.float32)]

    monkeypatch.setitem(
        sys.modules,
        "onnxruntime",
        types.SimpleNamespace(InferenceSession=FakeSession),
    )
    sdk_path = package.root / "sdk" / "python" / "ai_defect_runtime.py"
    spec = importlib.util.spec_from_file_location("generated_roi_runtime", sdk_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result = module.AiDefectRuntime(package.root).predict(image_path)

    bbox = result["objects"][0]["bbox"]
    assert bbox == {
        "x1": 35,
        "y1": 25,
        "x2": 65,
        "y2": 55,
        "width": 30,
        "height": 30,
    }


def test_generated_python_sdk_transposes_real_segment_channel_layout(
    tmp_path: Path, monkeypatch
) -> None:
    project = create_project(tmp_path)
    model_path = project.root / "models" / "best.pt"
    model_path.write_text("fake-pt\n", encoding="utf-8")

    class FakeYOLO:
        def __init__(self, _path: str) -> None:
            pass

        def export(self, **_kwargs):
            onnx_path = model_path.with_suffix(".onnx")
            onnx_path.write_text("fake-onnx\n", encoding="utf-8")
            return str(onnx_path)

    package = ModelExportService(yolo_model_cls=FakeYOLO).create_release_package(
        project,
        ExportConfig(
            model_path=model_path,
            package_name="segment_layout_check",
            task_type="segment",
            input_size=64,
        ),
    )
    image_path = tmp_path / "part.png"
    from PIL import Image
    import numpy as np

    Image.new("RGB", (64, 64), color="white").save(image_path)

    class FakeInput:
        name = "images"

    class FakeSession:
        def __init__(self, _model_path: str) -> None:
            pass

        def get_inputs(self):
            return [FakeInput()]

        def run(self, _outputs, _inputs):
            prediction = np.zeros((1, 37, 1), dtype=np.float32)
            prediction[0, :5, 0] = [32.0, 32.0, 30.0, 30.0, 0.9]
            prediction[0, 5, 0] = 8.0
            prototypes = np.zeros((1, 32, 16, 16), dtype=np.float32)
            prototypes[0, 0, 4:12, 4:12] = 1.0
            return [prediction, prototypes]

    monkeypatch.setitem(
        sys.modules,
        "onnxruntime",
        types.SimpleNamespace(InferenceSession=FakeSession),
    )
    sdk_path = package.root / "sdk" / "python" / "ai_defect_runtime.py"
    spec = importlib.util.spec_from_file_location("generated_segment_runtime", sdk_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result = module.AiDefectRuntime(package.root).predict(image_path)

    assert len(result["objects"]) == 1
    assert result["objects"][0]["class_name"] == "scratch"
    assert result["objects"][0]["bbox"]["width"] == 30
    assert result["objects"][0]["polygon"]
