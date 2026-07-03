from __future__ import annotations

import json
import time
from pathlib import Path

from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.domain.inference import InferenceConfig, InferenceObject, InferenceResult
from ai_defect_studio.domain.project import Project
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.tag_service import TagService


class InferenceService:
    def save_config(self, project: Project, config: InferenceConfig) -> None:
        path = self.config_path(project)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            json.dump(config.to_dict(), file, ensure_ascii=False, indent=2)
            file.write("\n")

    def load_config(self, project: Project) -> InferenceConfig:
        path = self.config_path(project)
        if not path.exists():
            return InferenceConfig.default()
        with path.open("r", encoding="utf-8") as file:
            return InferenceConfig.from_dict(json.load(file))

    def run_single(
        self,
        project: Project,
        image: ImageItem,
        config: InferenceConfig,
        run_dir: Path | None = None,
    ) -> InferenceResult:
        start = time.perf_counter()
        self.save_config(project, config)
        run_dir = run_dir or self.next_run_dir(project)
        results_dir = run_dir / "results"
        results_dir.mkdir(parents=True, exist_ok=True)

        tags = TagService().list_tags(project)
        objects: list[InferenceObject] = []
        if tags and config.max_objects > 0:
            tag = tags[0]
            width = image.width or 1
            height = image.height or 1
            x1 = max(0, width // 4)
            y1 = max(0, height // 4)
            x2 = min(width, x1 + max(1, width // 4))
            y2 = min(height, y1 + max(1, height // 4))
            objects.append(
                InferenceObject(
                    class_id=tag.id,
                    class_name=tag.name,
                    display_name=tag.display_name,
                    confidence=max(config.feature_threshold, 0.90),
                    bbox={
                        "x1": x1,
                        "y1": y1,
                        "x2": x2,
                        "y2": y2,
                        "width": x2 - x1,
                        "height": y2 - y1,
                    },
                    area=(x2 - x1) * (y2 - y1),
                    polygon=[],
                )
            )

        result = InferenceResult(
            task_type=project.task_type.value,
            result="NG" if objects else "OK",
            image_name=image.file_name,
            image_width=image.width or 0,
            image_height=image.height or 0,
            inference_time_ms=round((time.perf_counter() - start) * 1000, 3),
            objects=objects,
        )
        (results_dir / f"{image.image_id}.json").write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return result

    def run_batch(self, project: Project, config: InferenceConfig) -> list[InferenceResult]:
        run_dir = self.next_run_dir(project)
        images = DatasetService().load_index(project)
        return [self.run_single(project, image, config, run_dir=run_dir) for image in images]

    def config_path(self, project: Project) -> Path:
        return project.root / "configs" / "infer_config.json"

    def next_run_dir(self, project: Project) -> Path:
        runs_root = project.root / "runs"
        runs_root.mkdir(parents=True, exist_ok=True)
        existing = [
            int(path.name.removeprefix("infer_"))
            for path in runs_root.glob("infer_*")
            if path.name.removeprefix("infer_").isdigit()
        ]
        next_index = max(existing, default=0) + 1
        return runs_root / f"infer_{next_index:03d}"
