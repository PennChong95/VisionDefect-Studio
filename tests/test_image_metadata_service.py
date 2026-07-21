from pathlib import Path

from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.image_metadata_service import ImageMetadataService
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.services.workflow_service import WorkflowService


def test_image_tags_are_global_and_view_tags_are_module_specific(tmp_path: Path) -> None:
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "MetadataTags",
        TaskType.DETECT,
    )
    workflow = WorkflowService().load_or_create(project)
    first_module = workflow.branches[0].modules[0]
    second_module = WorkflowService().add_module(
        project,
        workflow,
        0,
        "分割",
    )
    service = ImageMetadataService()

    image_tags = service.set_image_tags(
        project,
        ["image-a", "image-b"],
        ["批次-A", "批次-A", "  划伤  "],
    )
    view_tags = service.set_view_tags(
        project,
        first_module.id,
        ["image-a"],
        ["反光", "边缘"],
    )

    assert image_tags == ["批次-A", "划伤"]
    assert view_tags == ["反光", "边缘"]
    assert service.image_tags(project, "image-a") == ["批次-A", "划伤"]
    assert service.image_tags(project, "image-b") == ["批次-A", "划伤"]
    assert service.view_tags(project, first_module.id, "image-a") == ["反光", "边缘"]
    assert service.view_tags(project, second_module.id, "image-a") == []

    service.remove_images(project, ["image-a"])

    assert service.image_tags(project, "image-a") == []
    assert service.image_tags(project, "image-b") == ["批次-A", "划伤"]
    assert service.view_tags(project, first_module.id, "image-a") == []
