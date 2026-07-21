from __future__ import annotations

import json
import shutil
from pathlib import Path
from textwrap import dedent
from typing import Any

from ai_defect_studio.domain.model_export import ExportConfig, ModelPackage
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.tag_service import TagService


class ModelExportService:
    def __init__(self, yolo_model_cls: type | None = None) -> None:
        self.yolo_model_cls = yolo_model_cls

    def create_release_package(self, project: Project, config: ExportConfig) -> ModelPackage:
        model_path = Path(config.model_path)
        if not model_path.is_file():
            raise FileNotFoundError(f"Model file not found: {model_path}")

        package_name = config.package_name or self.default_package_name(project)
        package_root = self.next_package_dir(project, package_name)
        package_root.mkdir(parents=True, exist_ok=True)

        model_pt = package_root / "model.pt"
        model_onnx = package_root / "model.onnx"
        shutil.copy2(model_path, model_pt)
        exported_onnx = self.export_onnx(model_path, config)
        shutil.copy2(exported_onnx, model_onnx)

        self.write_json(
            package_root / "classes.json",
            self.classes_payload(
                project,
                module_id=config.module_id or None,
                task_type=config.task_type or project.task_type.value,
            ),
        )
        self.write_json(package_root / "model_info.json", self.model_info_payload(project, package_name, config))
        self.write_json(package_root / "preprocess.json", self.preprocess_payload(config))
        self.write_json(package_root / "postprocess.json", self.postprocess_payload(config))
        self.write_json(package_root / "runtime_config.json", self.runtime_config_payload())
        self.write_readme(package_root, project, package_name)
        self.write_python_sdk(package_root)
        self.write_python_demo(package_root)
        return ModelPackage(root=package_root, model_pt=model_pt, model_onnx=model_onnx)

    def export_onnx(self, model_path: Path, config: ExportConfig) -> Path:
        model_cls = self.resolve_yolo_model_cls()
        model = model_cls(str(model_path))
        exported = model.export(
            format="onnx",
            imgsz=config.input_size,
            opset=config.opset,
            simplify=config.simplify,
            dynamic=config.dynamic,
        )
        return Path(str(exported))

    def resolve_yolo_model_cls(self) -> type:
        if self.yolo_model_cls is not None:
            return self.yolo_model_cls
        from ultralytics import YOLO

        return YOLO

    def default_package_name(self, project: Project) -> str:
        existing = [
            int(path.name.removeprefix("model_package_"))
            for path in (project.root / "exports").glob("model_package_*")
            if path.name.removeprefix("model_package_").isdigit()
        ]
        return f"model_package_{max(existing, default=0) + 1:03d}"

    def next_package_dir(self, project: Project, package_name: str) -> Path:
        exports_root = project.root / "exports"
        exports_root.mkdir(parents=True, exist_ok=True)
        candidate = exports_root / package_name
        if not candidate.exists():
            return candidate

        counter = 2
        while True:
            numbered = exports_root / f"{package_name}_{counter:02d}"
            if not numbered.exists():
                return numbered
            counter += 1

    def classes_payload(
        self,
        project: Project,
        module_id: str | None = None,
        task_type: str = "",
    ) -> dict[str, Any]:
        tags = TagService().list_tags(project, module_id=module_id)
        if task_type == "classify":
            tags = sorted(tags, key=lambda item: item.name)
        return {
            "classes": [
                {**tag.to_dict(), "id": class_index}
                for class_index, tag in enumerate(tags)
            ]
        }

    def model_info_payload(self, project: Project, package_name: str, config: ExportConfig) -> dict[str, Any]:
        return {
            "model_name": package_name,
            "version": project.version,
            "task_type": config.task_type or project.task_type.value,
            "module_id": config.module_id,
            "roi": list(config.roi) if config.roi is not None else None,
            "input_size": config.input_size,
            "format": "onnx",
            "framework": "Ultralytics YOLO",
            "created_by": "AI Defect Studio",
        }

    def preprocess_payload(self, config: ExportConfig) -> dict[str, Any]:
        return {
            "input_size": config.input_size,
            "resize_mode": "letterbox",
            "keep_ratio": True,
            "color_format": "RGB",
            "normalize": True,
            "mean": [0, 0, 0],
            "std": [255, 255, 255],
        }

    def postprocess_payload(self, config: ExportConfig) -> dict[str, Any]:
        return {
            "conf_threshold": config.conf_threshold,
            "iou_threshold": config.iou_threshold,
            "max_detections": config.max_detections,
            "nms": True,
            "return_bbox": True,
            "return_polygon": True,
        }

    def runtime_config_payload(self) -> dict[str, Any]:
        return {
            "model": "model.onnx",
            "classes": "classes.json",
            "model_info": "model_info.json",
            "preprocess": "preprocess.json",
            "postprocess": "postprocess.json",
        }

    def write_json(self, path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def write_readme(self, package_root: Path, project: Project, package_name: str) -> None:
        content = f"""# {package_name}

AI Defect Studio model release package for `{project.name}`.

## Python demo

```powershell
python examples/python/demo.py path/to/image.jpg
```

The demo loads `model.onnx`, `classes.json`, `preprocess.json`, and `postprocess.json`
from this package and prints JSON detection results.
"""
        (package_root / "README.md").write_text(content, encoding="utf-8")

    def write_python_demo(self, package_root: Path) -> None:
        demo_path = package_root / "examples" / "python" / "demo.py"
        demo_path.parent.mkdir(parents=True, exist_ok=True)
        demo_path.write_text(
            dedent(
                '''
                from __future__ import annotations

                import json
                import sys
                from pathlib import Path

                PACKAGE_ROOT = Path(__file__).resolve().parents[2]
                sys.path.insert(0, str(PACKAGE_ROOT / "sdk" / "python"))

                from ai_defect_runtime import AiDefectRuntime


                def main() -> int:
                    if len(sys.argv) != 2:
                        print("Usage: python demo.py path/to/image.jpg")
                        return 2
                    runtime = AiDefectRuntime(PACKAGE_ROOT)
                    result = runtime.predict(sys.argv[1])
                    print(json.dumps(result, ensure_ascii=False, indent=2))
                    return 0


                if __name__ == "__main__":
                    raise SystemExit(main())
                '''
            ).lstrip(),
            encoding="utf-8",
        )

    def write_python_sdk(self, package_root: Path) -> None:
        sdk_path = package_root / "sdk" / "python" / "ai_defect_runtime.py"
        sdk_path.parent.mkdir(parents=True, exist_ok=True)
        sdk_path.write_text(PYTHON_SDK_SOURCE, encoding="utf-8")


PYTHON_SDK_SOURCE = dedent(
    r'''
    from __future__ import annotations

    import json
    from pathlib import Path
    from typing import Any

    import numpy as np
    from PIL import Image


    class AiDefectRuntime:
        def __init__(self, package_root: str | Path) -> None:
            self.package_root = Path(package_root)
            self.runtime_config = self._read_json("runtime_config.json")
            self.model_info = self._read_json(self.runtime_config["model_info"])
            self.classes = self._read_json(self.runtime_config["classes"]).get("classes", [])
            self.preprocess_config = self._read_json(self.runtime_config["preprocess"])
            self.postprocess_config = self._read_json(self.runtime_config["postprocess"])
            self.session = self._create_session()
            self.input_name = self.session.get_inputs()[0].name

        def predict(self, image_path: str | Path) -> dict[str, Any]:
            source_image = Image.open(image_path).convert("RGB")
            image, offset_x, offset_y = self._apply_roi(source_image)
            input_tensor, scale, pad_x, pad_y = self._preprocess(image)
            outputs = self.session.run(None, {self.input_name: input_tensor})
            task_type = self.model_info.get("task_type", "detect")
            if task_type == "classify":
                objects = self._postprocess_classification(outputs[0])
            else:
                prototypes = outputs[1] if task_type == "segment" and len(outputs) > 1 else None
                objects = self._postprocess(
                    outputs[0], image.size, scale, pad_x, pad_y, prototypes
                )
            self._restore_roi_offsets(objects, offset_x, offset_y)
            normal_names = {"ok", "good", "normal", "pass", "合格", "正常"}
            result_value = "NG" if objects else "OK"
            if task_type == "classify" and objects:
                result_value = (
                    "OK"
                    if objects[0]["class_name"].strip().lower() in normal_names
                    else "NG"
                )
            return {
                "image": str(image_path),
                "task_type": task_type,
                "objects": objects,
                "result": result_value,
            }

        def _apply_roi(self, image: Image.Image):
            roi = self.model_info.get("roi")
            if not isinstance(roi, list) or len(roi) != 4:
                return image, 0, 0
            image_width, image_height = image.size
            x = max(0, min(int(roi[0]), max(0, image_width - 1)))
            y = max(0, min(int(roi[1]), max(0, image_height - 1)))
            width = max(1, min(int(roi[2]), image_width - x))
            height = max(1, min(int(roi[3]), image_height - y))
            return image.crop((x, y, x + width, y + height)), x, y

        def _restore_roi_offsets(
            self, objects: list[dict[str, Any]], offset_x: int, offset_y: int
        ) -> None:
            if offset_x == 0 and offset_y == 0:
                return
            for item in objects:
                bbox = item.get("bbox")
                if isinstance(bbox, dict):
                    bbox["x1"] += offset_x
                    bbox["x2"] += offset_x
                    bbox["y1"] += offset_y
                    bbox["y2"] += offset_y
                polygon = item.get("polygon")
                if isinstance(polygon, list):
                    item["polygon"] = [
                        [int(point[0]) + offset_x, int(point[1]) + offset_y]
                        for point in polygon
                        if isinstance(point, (list, tuple)) and len(point) >= 2
                    ]

        def _create_session(self):
            try:
                import onnxruntime as ort
            except ImportError as exc:
                raise RuntimeError("onnxruntime is required: pip install onnxruntime") from exc
            return ort.InferenceSession(str(self.package_root / self.runtime_config["model"]))

        def _read_json(self, relative_path: str) -> dict[str, Any]:
            with (self.package_root / relative_path).open("r", encoding="utf-8") as file:
                return json.load(file)

        def _preprocess(self, image: Image.Image):
            input_size = int(self.preprocess_config.get("input_size", 640))
            width, height = image.size
            scale = min(input_size / width, input_size / height)
            resized_width = int(round(width * scale))
            resized_height = int(round(height * scale))
            resized = image.resize((resized_width, resized_height), Image.BILINEAR)
            canvas = Image.new("RGB", (input_size, input_size), (114, 114, 114))
            pad_x = (input_size - resized_width) // 2
            pad_y = (input_size - resized_height) // 2
            canvas.paste(resized, (pad_x, pad_y))
            array = np.asarray(canvas, dtype=np.float32) / 255.0
            array = np.transpose(array, (2, 0, 1))[None, ...]
            return array, scale, pad_x, pad_y

        def _postprocess_classification(self, output) -> list[dict[str, Any]]:
            scores = np.asarray(output, dtype=np.float32).reshape(-1)
            if scores.size == 0:
                return []
            if np.any(scores < 0) or not np.isclose(float(scores.sum()), 1.0, atol=0.02):
                scores = np.exp(scores - np.max(scores))
                scores = scores / max(float(scores.sum()), 1e-12)
            class_id = int(np.argmax(scores))
            class_info = self._class_info(class_id)
            return [
                {
                    "class_id": class_id,
                    "class_name": class_info.get("name", str(class_id)),
                    "display_name": class_info.get(
                        "display_name", class_info.get("name", str(class_id))
                    ),
                    "confidence": round(float(scores[class_id]), 4),
                    "bbox": None,
                }
            ]

        def _postprocess(
            self,
            output,
            image_size,
            scale: float,
            pad_x: int,
            pad_y: int,
            prototypes=None,
        ) -> list[dict[str, Any]]:
            predictions = np.asarray(output)
            if predictions.ndim == 3:
                predictions = predictions[0]
            if self._is_channel_first_output(predictions, prototypes):
                predictions = predictions.T

            boxes: list[list[float]] = []
            scores: list[float] = []
            class_ids: list[int] = []
            mask_coefficients: list[np.ndarray] = []
            conf_threshold = float(self.postprocess_config.get("conf_threshold", 0.25))
            max_detections = int(self.postprocess_config.get("max_detections", 300))
            class_count = max(1, len(self.classes))

            for row in predictions:
                if len(row) < 5:
                    continue
                class_scores = row[4 : 4 + class_count]
                class_id = int(np.argmax(class_scores))
                confidence = float(class_scores[class_id])
                if confidence < conf_threshold:
                    continue
                cx, cy, width, height = [float(value) for value in row[:4]]
                x1 = cx - width / 2
                y1 = cy - height / 2
                x2 = cx + width / 2
                y2 = cy + height / 2
                boxes.append([x1, y1, x2, y2])
                scores.append(confidence)
                class_ids.append(class_id)
                mask_coefficients.append(np.asarray(row[4 + class_count :], dtype=np.float32))

            keep = self._nms(boxes, scores, float(self.postprocess_config.get("iou_threshold", 0.45)))
            image_width, image_height = image_size
            detections: list[dict[str, Any]] = []
            for index in keep[:max_detections]:
                x1, y1, x2, y2 = boxes[index]
                x1 = max(0, min(image_width, (x1 - pad_x) / scale))
                y1 = max(0, min(image_height, (y1 - pad_y) / scale))
                x2 = max(0, min(image_width, (x2 - pad_x) / scale))
                y2 = max(0, min(image_height, (y2 - pad_y) / scale))
                class_id = class_ids[index]
                class_info = self._class_info(class_id)
                detection = {
                        "class_id": class_id,
                        "class_name": class_info.get("name", str(class_id)),
                        "display_name": class_info.get("display_name", class_info.get("name", str(class_id))),
                        "confidence": round(scores[index], 4),
                        "bbox": {
                            "x1": int(round(x1)),
                            "y1": int(round(y1)),
                            "x2": int(round(x2)),
                            "y2": int(round(y2)),
                            "width": int(round(max(0, x2 - x1))),
                            "height": int(round(max(0, y2 - y1))),
                        },
                    }
                if prototypes is not None and mask_coefficients[index].size:
                    detection["polygon"] = self._mask_polygon(
                        mask_coefficients[index],
                        prototypes,
                        boxes[index],
                        image_size,
                        scale,
                        pad_x,
                        pad_y,
                    )
                detections.append(detection)
            return detections

        def _mask_polygon(
            self, coefficients, prototypes, input_bbox, image_size, scale, pad_x, pad_y
        ) -> list[list[int]]:
            try:
                import cv2
            except ImportError:
                return []
            proto = np.asarray(prototypes, dtype=np.float32)
            if proto.ndim == 4:
                proto = proto[0]
            if proto.ndim != 3 or coefficients.size != proto.shape[0]:
                return []
            mask = coefficients @ proto.reshape(proto.shape[0], -1)
            mask = 1.0 / (1.0 + np.exp(-mask))
            mask = mask.reshape(proto.shape[1], proto.shape[2])
            input_size = int(self.preprocess_config.get("input_size", 640))
            mask = cv2.resize(mask, (input_size, input_size), interpolation=cv2.INTER_LINEAR)
            x1, y1, x2, y2 = [int(round(value)) for value in input_bbox]
            clipped = np.zeros_like(mask, dtype=np.uint8)
            x1 = max(0, min(input_size, x1))
            y1 = max(0, min(input_size, y1))
            x2 = max(0, min(input_size, x2))
            y2 = max(0, min(input_size, y2))
            clipped[y1:y2, x1:x2] = (mask[y1:y2, x1:x2] >= 0.5).astype(np.uint8)
            contours, _ = cv2.findContours(clipped, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not contours:
                return []
            contour = max(contours, key=cv2.contourArea).reshape(-1, 2)
            image_width, image_height = image_size
            return [
                [
                    int(round(max(0, min(image_width, (float(x) - pad_x) / scale)))),
                    int(round(max(0, min(image_height, (float(y) - pad_y) / scale)))),
                ]
                for x, y in contour
            ]

        def _is_channel_first_output(self, predictions, prototypes=None) -> bool:
            if predictions.ndim != 2:
                return False
            rows, columns = predictions.shape
            class_count = max(1, len(self.classes))
            if rows == class_count + 4:
                return True
            if prototypes is not None:
                proto = np.asarray(prototypes)
                if proto.ndim == 4:
                    mask_channels = int(proto.shape[1])
                elif proto.ndim == 3:
                    mask_channels = int(proto.shape[0])
                else:
                    mask_channels = 0
                if rows == class_count + 4 + mask_channels:
                    return True
            return 50 <= rows <= 256 and columns >= rows

        def _class_info(self, class_id: int) -> dict[str, Any]:
            for item in self.classes:
                if int(item.get("id", -1)) == class_id:
                    return item
            return {"id": class_id, "name": str(class_id), "display_name": str(class_id)}

        def _nms(self, boxes: list[list[float]], scores: list[float], iou_threshold: float) -> list[int]:
            if not boxes:
                return []
            order = list(np.argsort(scores)[::-1])
            keep: list[int] = []
            while order:
                current = int(order.pop(0))
                keep.append(current)
                order = [
                    candidate
                    for candidate in order
                    if self._iou(boxes[current], boxes[int(candidate)]) <= iou_threshold
                ]
            return keep

        def _iou(self, first: list[float], second: list[float]) -> float:
            x1 = max(first[0], second[0])
            y1 = max(first[1], second[1])
            x2 = min(first[2], second[2])
            y2 = min(first[3], second[3])
            intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
            first_area = max(0.0, first[2] - first[0]) * max(0.0, first[3] - first[1])
            second_area = max(0.0, second[2] - second[0]) * max(0.0, second[3] - second[1])
            union = first_area + second_area - intersection
            return intersection / union if union else 0.0
    '''
).lstrip()
