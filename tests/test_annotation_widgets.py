import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from PIL import Image
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QApplication, QColorDialog

from ai_defect_studio.app.annotation_manager import AnnotationManagerModel
from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.ui.widgets.annotation_manager_panel import AnnotationManagerPanel
from ai_defect_studio.ui.widgets.tag_manager_panel import ColorPickerButton, TagManagerPanel


def application() -> QApplication:
    return QApplication.instance() or QApplication([])


def write_image(path: Path, size: tuple[int, int] = (100, 80)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color="red").save(path)
    return path


def create_model(tmp_path: Path) -> AnnotationManagerModel:
    source = tmp_path / "source"
    write_image(source / "a.png")
    project = ProjectService().create_project(tmp_path / "workspace", "WidgetProject", TaskType.DETECT)
    image = ImageBrowserModel(project).import_folder(source)[0]
    model = AnnotationManagerModel(project)
    model.select_image(image)
    return model


def test_tag_manager_panel_adds_tag(tmp_path: Path) -> None:
    app = application()
    model = create_model(tmp_path)
    panel = TagManagerPanel(model)
    panel.name_input.setText("scratch")
    panel.display_name_input.setText("划伤")

    panel.add_tag()

    assert panel.tag_list.count() == 1
    assert "scratch" in panel.tag_list.item(0).text()
    assert model.tags()[0].display_name == "划伤"
    app.processEvents()


def test_tag_manager_uses_visual_color_picker(tmp_path: Path, monkeypatch) -> None:
    app = application()
    model = create_model(tmp_path)
    panel = TagManagerPanel(model)
    changed: list[str] = []
    panel.color_input.colorChanged.connect(changed.append)
    monkeypatch.setattr(
        QColorDialog,
        "getColor",
        staticmethod(lambda *_args, **_kwargs: QColor("#16c79a")),
    )

    panel.color_input.click()

    assert isinstance(panel.color_input, ColorPickerButton)
    assert panel.color_input.text() == "#16C79A"
    assert not panel.color_input.icon().isNull()
    assert changed == ["#16C79A"]
    panel.name_input.setText("dent")
    panel.add_tag()
    assert model.tags()[0].color == "#16C79A"
    app.processEvents()


def test_visual_color_picker_keeps_color_when_dialog_is_cancelled(
    tmp_path: Path,
    monkeypatch,
) -> None:
    app = application()
    panel = TagManagerPanel(create_model(tmp_path))
    monkeypatch.setattr(
        QColorDialog,
        "getColor",
        staticmethod(lambda *_args, **_kwargs: QColor()),
    )

    panel.color_input.click()

    assert panel.color_input.text() == "#FF5C7A"
    app.processEvents()


def test_annotation_manager_panel_adds_bbox_and_polygon(tmp_path: Path) -> None:
    app = application()
    model = create_model(tmp_path)
    tag = model.add_tag("scratch", "划伤")
    panel = AnnotationManagerPanel(model)
    panel.refresh()
    panel.tag_select.setCurrentIndex(0)

    panel.add_bbox_from_fields(10, 12, 40, 36)
    panel.add_polygon_from_text("1,2;30,4;10,20")

    assert panel.annotation_list.count() == 2
    assert "bbox" in panel.annotation_list.item(0).text()
    assert "polygon" in panel.annotation_list.item(1).text()
    assert [annotation.class_id for annotation in model.annotations()] == [tag.id, tag.id]
    app.processEvents()


def test_annotation_panel_refresh_does_not_emit_rows_for_every_existing_annotation(
    tmp_path: Path,
) -> None:
    application()
    model = create_model(tmp_path)
    tag = model.add_tag("scratch", "划伤")
    for offset in range(4):
        model.add_bbox(tag, 5 + offset, 6 + offset, 30 + offset, 32 + offset)
    panel = AnnotationManagerPanel(model)
    inserted_ranges: list[tuple[int, int]] = []
    panel.annotation_list.model().rowsInserted.connect(
        lambda _parent, first, last: inserted_ranges.append((first, last))
    )

    panel.refresh()

    assert panel.annotation_list.count() == 4
    assert inserted_ranges == []


def test_annotation_manager_panel_adds_classification(tmp_path: Path) -> None:
    app = application()
    model = create_model(tmp_path)
    model.add_tag("ok", "良品")
    panel = AnnotationManagerPanel(model)
    panel.refresh()
    panel.tag_select.setCurrentIndex(0)

    panel.add_classification()

    assert panel.annotation_list.count() == 1
    assert "classification" in panel.annotation_list.item(0).text()
    assert model.annotations()[0].class_name == "ok"
    app.processEvents()


def test_annotation_manager_panel_exports_yolo_labels(tmp_path: Path) -> None:
    app = application()
    model = create_model(tmp_path)
    model.add_tag("scratch", "划伤")
    panel = AnnotationManagerPanel(model)
    panel.refresh()
    panel.tag_select.setCurrentIndex(0)
    panel.add_bbox_from_fields(10, 10, 40, 30)

    output_dir = panel.export_yolo_detect()

    assert (output_dir / "labels" / "a.txt").is_file()
    assert (output_dir / "dataset.yaml").is_file()
    app.processEvents()
