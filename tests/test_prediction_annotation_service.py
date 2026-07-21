import json
from pathlib import Path

from PIL import Image

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.annotation_review_service import AnnotationReviewService
from ai_defect_studio.services.annotation_service import AnnotationService
from ai_defect_studio.services.dataset_service import DatasetService
from ai_defect_studio.services.module_storage import module_path
from ai_defect_studio.services.prediction_annotation_service import (
    PredictionAnnotationService,
)
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.tag_service import TagService
from ai_defect_studio.services.workflow_service import WorkflowService


def write_image(path: Path, color: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (80, 50), color=color).save(path)
    return path


def test_latest_detect_results_can_replace_selected_annotations(tmp_path: Path) -> None:
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "PredictionConversion",
        TaskType.DETECT,
    )
    workflow = WorkflowService().load_or_create(project)
    module = workflow.branches[0].modules[0]
    images = DatasetService().import_files(
        project,
        [
            write_image(tmp_path / "source" / "ng.png", "red"),
            write_image(tmp_path / "source" / "ok.png", "green"),
        ],
    )
    tag = TagService().add_tag(
        project,
        "scratch",
        "划伤",
        module_id=module.id,
    )
    run_dir = module_path(project, module.id, "runs", "infer_20260721_120000")
    results_dir = run_dir / "results"
    results_dir.mkdir(parents=True)
    (results_dir / f"{images[0].image_id}.json").write_text(
        json.dumps(
            {
                "result": "NG",
                "objects": [
                    {
                        "class_id": 0,
                        "class_name": "scratch",
                        "display_name": "划伤",
                        "bbox": {"x1": 10, "y1": 8, "x2": 40, "y2": 30},
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (results_dir / f"{images[1].image_id}.json").write_text(
        json.dumps({"result": "OK", "objects": []}),
        encoding="utf-8",
    )

    result = PredictionAnnotationService().convert_latest(
        project,
        module.id,
        TaskType.DETECT,
        images,
    )

    annotations = AnnotationService().list_annotations(
        project,
        images[0],
        module_id=module.id,
    )
    assert result.converted_images == 2
    assert result.annotation_count == 1
    assert result.skipped_images == 0
    assert result.run_dir == run_dir
    assert annotations[0].class_id == tag.id
    assert annotations[0].bbox == [10, 8, 40, 30]
    assert AnnotationReviewService().status(
        project,
        images[1],
        module.id,
    ) == AnnotationReviewService.OK
