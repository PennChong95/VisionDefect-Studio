import os

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from math import sin
from pathlib import Path

from PIL import Image
from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QMouseEvent, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QGraphicsView, QPushButton

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService
from ai_defect_studio.ui.widgets import image_canvas as image_canvas_module
from ai_defect_studio.ui.widgets.image_canvas import ImageCanvas
from ai_defect_studio.ui.widgets.image_list_panel import ImageListPanel


def application() -> QApplication:
    return QApplication.instance() or QApplication([])


def write_image(path: Path, size: tuple[int, int] = (60, 30), color: str = "red") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=color).save(path)
    return path


def test_image_canvas_loads_image_and_reports_size(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "canvas.png", size=(60, 30))
    canvas = ImageCanvas()

    canvas.load_image(image_path)

    assert canvas.current_image_path == image_path
    assert canvas.image_size == (60, 30)
    assert canvas.dragMode() == QGraphicsView.ScrollHandDrag
    assert canvas.describe_point(5, 6).endswith("x=5, y=6")
    assert len(canvas.scene().items()) == 1
    app.processEvents()


def test_image_canvas_releases_previous_scene_before_decoding_next_image(
    tmp_path: Path,
    monkeypatch,
) -> None:
    app = application()
    first = write_image(tmp_path / "first.png", size=(120, 80))
    second = write_image(tmp_path / "second.png", size=(120, 80), color="blue")
    canvas = ImageCanvas()
    canvas.load_image(first)
    real_qpixmap = image_canvas_module.QPixmap
    scene_was_empty: list[bool] = []

    def observed_qpixmap(path: str):
        scene_was_empty.append(canvas._pixmap_item is None and not canvas.scene().items())
        return real_qpixmap(path)

    monkeypatch.setattr(image_canvas_module, "QPixmap", observed_qpixmap)
    canvas.load_image(second)

    assert scene_was_empty == [True]
    assert canvas.current_image_path == second
    assert canvas.image_size == (120, 80)
    app.processEvents()


def test_image_canvas_creates_bbox_from_mouse_drag(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "bbox.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    canvas.set_drawing_mode("bbox")
    created: list[list[int]] = []
    canvas.bboxCreated.connect(created.append)
    app.processEvents()

    start = canvas.mapFromScene(QPointF(10, 12))
    end = canvas.mapFromScene(QPointF(60, 55))
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(canvas.viewport(), end)
    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=end)

    assert created == [[10, 12, 60, 55]]
    canvas.close()
    app.processEvents()


def test_image_canvas_places_fixed_bbox_and_clamps_to_image(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "fixed_bbox.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    canvas.set_fixed_bbox_size(30, 20)
    canvas.set_drawing_mode("fixed_bbox")
    created: list[list[int]] = []
    canvas.bboxCreated.connect(created.append)
    app.processEvents()

    QTest.mouseClick(
        canvas.viewport(),
        Qt.LeftButton,
        pos=canvas.mapFromScene(QPointF(50, 40)),
    )
    QTest.mouseClick(
        canvas.viewport(),
        Qt.LeftButton,
        pos=canvas.mapFromScene(QPointF(2, 3)),
    )

    assert canvas.fixed_bbox_size() == (30, 20)
    assert created == [[35, 30, 65, 50], [0, 0, 30, 20]]
    canvas.close()
    app.processEvents()


def test_image_canvas_clears_preview_before_switching_images(tmp_path: Path) -> None:
    app = application()
    first = write_image(tmp_path / "first.png", size=(100, 80))
    second = write_image(tmp_path / "second.png", size=(100, 80), color="blue")
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(first)
    canvas.set_drawing_mode("fixed_bbox")
    app.processEvents()

    QTest.mouseMove(canvas.viewport(), canvas.mapFromScene(QPointF(50, 40)))
    assert canvas._preview_item is not None

    canvas.load_image(second)
    canvas.set_drawing_mode("bbox")

    assert canvas.current_image_path == second
    assert canvas._preview_item is None
    assert canvas.drawing_mode() == "bbox"
    canvas.close()
    app.processEvents()


def test_image_canvas_draws_and_clamps_roi(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "roi.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    canvas.set_drawing_mode("roi")
    changed: list[tuple[int, int, int, int]] = []
    canvas.roiChanged.connect(changed.append)
    app.processEvents()

    start = canvas.mapFromScene(QPointF(10, 12))
    end = canvas.mapFromScene(QPointF(60, 55))
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(canvas.viewport(), end)
    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=end)

    assert changed == [(10, 12, 50, 43)]
    assert canvas.current_roi() == (10, 12, 50, 43)

    canvas.set_roi((90, 70, 50, 50))
    assert canvas.current_roi() == (50, 30, 50, 50)
    canvas.close()
    app.processEvents()


def test_image_canvas_refits_image_when_viewport_resizes(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "responsive.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(300, 200)
    canvas.show()
    canvas.load_image(image_path)
    app.processEvents()
    initial_scale = canvas.transform().m11()

    canvas.resize(600, 400)
    app.processEvents()

    assert canvas.transform().m11() > initial_scale
    canvas.close()
    app.processEvents()


def test_image_canvas_creates_polygon_and_limits_editing_to_select_mode(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "polygon.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    canvas.set_drawing_mode("polygon")
    created: list[list[list[int]]] = []
    canvas.polygonCreated.connect(created.append)
    app.processEvents()

    for point in (QPointF(10, 10), QPointF(70, 10), QPointF(40, 60)):
        QTest.mouseClick(canvas.viewport(), Qt.LeftButton, pos=canvas.mapFromScene(point))

    assert canvas.cursor().shape() != Qt.CrossCursor
    assert len(canvas._polygon_vertex_items) == 3
    assert canvas._preview_item.pen().style() == Qt.SolidLine
    assert canvas._preview_item.brush().color().alpha() == 72
    assert "x:40" in canvas._tool_cursor_label_item.text()
    QTest.mouseClick(
        canvas.viewport(), Qt.RightButton, pos=canvas.mapFromScene(QPointF(40, 60))
    )

    assert created == [[[10, 10], [70, 10], [40, 60]]]
    canvas.add_polygon_overlay(created[0], annotation_id="polygon-1")
    overlay = canvas._overlay_items[0]
    assert not bool(overlay.flags() & overlay.ItemIsMovable)
    canvas.set_drawing_mode("select")
    assert bool(overlay.flags() & overlay.ItemIsMovable)
    assert bool(overlay.flags() & overlay.ItemIsSelectable)
    canvas.close()
    app.processEvents()


def test_image_canvas_creates_circle_as_segment_polygon(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "circle.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    canvas.set_drawing_mode("circle")
    created: list[list[list[int]]] = []
    canvas.polygonCreated.connect(created.append)
    app.processEvents()

    start = canvas.mapFromScene(QPointF(20, 10))
    end = canvas.mapFromScene(QPointF(80, 70))
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(canvas.viewport(), end)
    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=end)

    assert len(created) == 1
    assert len(created[0]) == 48
    assert min(point[0] for point in created[0]) == 20
    assert max(point[0] for point in created[0]) == 80
    assert min(point[1] for point in created[0]) == 10
    assert max(point[1] for point in created[0]) == 70
    canvas.close()
    app.processEvents()


def test_image_canvas_mask_brush_creates_trainable_polygon(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "brush.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    canvas.set_brush_size(20)
    canvas.set_drawing_mode("brush")
    created: list[list[list[int]]] = []
    canvas.polygonCreated.connect(created.append)
    app.processEvents()

    start = canvas.mapFromScene(QPointF(20, 40))
    end = canvas.mapFromScene(QPointF(80, 40))
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(canvas.viewport(), end)
    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=end)

    assert len(created) == 1
    assert len(created[0]) >= 4
    assert min(point[0] for point in created[0]) <= 20
    assert max(point[0] for point in created[0]) >= 80
    assert min(point[1] for point in created[0]) <= 30
    assert max(point[1] for point in created[0]) >= 50
    canvas.close()
    app.processEvents()


def test_image_canvas_simplifies_long_brush_strokes_before_export() -> None:
    application()
    canvas = ImageCanvas()
    canvas.set_brush_size(28)
    points = [
        QPointF(float(index), 500.0 + sin(index / 17.0) * 120.0)
        for index in range(5000)
    ]

    simplified = canvas._simplify_stroke_points(points)
    merged_path = canvas._stroke_fill_path(simplified, merge=True)
    polygons = canvas._path_polygons(merged_path)

    assert len(simplified) < 1000
    assert len(polygons) == 1
    assert len(polygons[0]) < 1500
    assert min(point[0] for point in polygons[0]) <= -10
    assert max(point[0] for point in polygons[0]) >= 5000
    for point in simplified[::50]:
        assert merged_path.contains(point)


def test_image_canvas_round_brush_cursor_matches_active_diameter(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "brush_cursor.png", size=(120, 100))
    canvas = ImageCanvas()
    canvas.resize(600, 500)
    canvas.show()
    canvas.load_image(image_path)
    canvas.set_brush_size(32)
    canvas.set_drawing_mode("brush")
    app.processEvents()

    target = canvas.mapFromScene(QPointF(60, 45))
    QTest.mouseMove(canvas.viewport(), target)

    cursor_rect = canvas._tool_cursor_item.rect()
    assert canvas.cursor().shape() == Qt.BlankCursor
    assert cursor_rect.width() == 32
    assert cursor_rect.height() == 32
    assert round(cursor_rect.center().x()) == 60
    assert round(cursor_rect.center().y()) == 45
    assert canvas._tool_cursor_item.pen().color().name() == "#20e3a2"
    assert "x:60" in canvas._tool_cursor_label_item.text()
    assert "y:45" in canvas._tool_cursor_label_item.text()
    assert "d:32" in canvas._tool_cursor_label_item.text()

    canvas.set_brush_size(44)
    assert canvas._tool_cursor_item.rect().width() == 44
    canvas.close()
    app.processEvents()


def test_image_canvas_zoom_keeps_scene_point_under_mouse(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "zoom_anchor.png", size=(1000, 800))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    app.processEvents()

    cursor = QPoint(360, 140)
    scene_before = canvas.mapToScene(cursor)
    scale_before = canvas.transform().m11()
    event = QWheelEvent(
        QPointF(cursor),
        QPointF(canvas.viewport().mapToGlobal(cursor)),
        QPoint(),
        QPoint(0, 120),
        Qt.NoButton,
        Qt.NoModifier,
        Qt.ScrollUpdate,
        False,
    )

    app.sendEvent(canvas.viewport(), event)
    app.processEvents()
    scene_after = canvas.mapToScene(cursor)

    assert event.isAccepted()
    assert canvas.transform().m11() > scale_before
    assert abs(scene_after.x() - scene_before.x()) <= 1.5
    assert abs(scene_after.y() - scene_before.y()) <= 1.5
    canvas.close()
    app.processEvents()


def test_image_canvas_line_brush_creates_fixed_width_segment(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "line_brush.png", size=(120, 100))
    canvas = ImageCanvas()
    canvas.resize(600, 500)
    canvas.show()
    canvas.load_image(image_path)
    canvas.set_brush_size(20)
    canvas.set_drawing_mode("line_brush")
    created: list[list[list[int]]] = []
    canvas.polygonCreated.connect(created.append)
    app.processEvents()

    start = canvas.mapFromScene(QPointF(20, 30))
    end = canvas.mapFromScene(QPointF(90, 70))
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=start)
    canvas.mouseMoveEvent(
        QMouseEvent(
            QEvent.MouseMove,
            end,
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
    )
    app.processEvents()

    preview_bounds = canvas._preview_item.path().boundingRect()
    cursor_center = canvas._tool_cursor_item.rect().center()
    assert preview_bounds.width() >= 88
    assert preview_bounds.height() >= 58
    assert round(cursor_center.x()) == 90
    assert round(cursor_center.y()) == 70
    assert canvas._preview_item.brush().color().alpha() == 84
    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=end)

    assert len(created) == 1
    assert len(created[0]) >= 4
    assert min(point[0] for point in created[0]) <= 12
    assert max(point[0] for point in created[0]) >= 98
    assert min(point[1] for point in created[0]) <= 22
    assert max(point[1] for point in created[0]) >= 78
    canvas.close()
    app.processEvents()


def test_image_canvas_eraser_subtracts_polygon_parts(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "eraser.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    canvas.add_polygon_overlay(
        [[10, 10], [90, 10], [90, 70], [10, 70]],
        annotation_id="mask-1",
    )
    canvas.set_brush_size(16)
    canvas.set_drawing_mode("eraser")
    changed = []
    canvas.annotationPartsChanged.connect(
        lambda annotation_id, polygons: changed.append((annotation_id, polygons))
    )
    app.processEvents()

    start = canvas.mapFromScene(QPointF(50, 5))
    end = canvas.mapFromScene(QPointF(50, 75))
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=start)
    QTest.mouseMove(canvas.viewport(), end)
    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=end)

    assert changed
    assert changed[0][0] == "mask-1"
    assert len(changed[0][1]) >= 1
    assert sum(canvas._polygon_area(points) for points in changed[0][1]) < 4800
    canvas.close()
    app.processEvents()


def test_image_canvas_eraser_shapes_have_matching_cursor_and_geometry(
    tmp_path: Path,
) -> None:
    app = application()
    image_path = write_image(tmp_path / "eraser_shapes.png", size=(120, 100))
    canvas = ImageCanvas()
    canvas.resize(600, 500)
    canvas.show()
    canvas.load_image(image_path)
    canvas.set_brush_size(24)
    canvas.set_drawing_mode("eraser")
    app.processEvents()

    center = QPointF(60, 50)
    target = canvas.mapFromScene(center)
    QTest.mouseMove(canvas.viewport(), target)
    circle_path = canvas._eraser_fill_path([center])

    assert canvas.eraser_shape() == "circle"
    assert canvas._tool_cursor_shape == "circle"
    assert canvas._tool_cursor_item.rect().width() == 24
    assert "d:24" in canvas._tool_cursor_label_item.text()
    assert not circle_path.contains(QPointF(70, 60))

    canvas.set_eraser_shape("rectangle")
    rectangle_path = canvas._eraser_fill_path([center])

    assert canvas.eraser_shape() == "rectangle"
    assert canvas._tool_cursor_shape == "rectangle"
    assert canvas._tool_cursor_item.rect().width() == 24
    assert "s:24" in canvas._tool_cursor_label_item.text()
    assert rectangle_path.contains(QPointF(70, 60))
    canvas.close()
    app.processEvents()


def test_image_canvas_eraser_previews_the_actual_difference_while_pressed(
    tmp_path: Path,
) -> None:
    app = application()
    image_path = write_image(tmp_path / "eraser_live_preview.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    canvas.add_polygon_overlay(
        [[10, 10], [90, 10], [90, 70], [10, 70]],
        annotation_id="mask-live",
    )
    source_item = canvas._overlay_items[0]
    canvas.set_brush_size(20)
    canvas.set_drawing_mode("eraser")
    changed = []
    canvas.annotationPartsChanged.connect(
        lambda annotation_id, polygons: changed.append((annotation_id, polygons))
    )
    app.processEvents()

    center = QPointF(50, 40)
    center_in_view = canvas.mapFromScene(center)
    QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=center_in_view)
    app.processEvents()

    assert not source_item.isVisible()
    assert len(canvas._eraser_preview_items) == 1
    assert not canvas._eraser_preview_items[0].path().contains(center)
    assert canvas._preview_item is None

    end = canvas.mapFromScene(QPointF(70, 40))
    canvas.mouseMoveEvent(
        QMouseEvent(
            QEvent.MouseMove,
            end,
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
    )
    app.processEvents()
    assert not canvas._eraser_preview_items[0].path().contains(QPointF(60, 40))

    QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=end)

    assert changed
    assert changed[0][0] == "mask-live"
    assert source_item.isVisible()
    assert canvas._eraser_preview_items == []
    canvas.close()
    app.processEvents()


def test_image_canvas_emits_moved_geometry_and_delete_request(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "edit.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.resize(500, 400)
    canvas.show()
    canvas.load_image(image_path)
    canvas.add_bbox_overlay([10, 12, 40, 36], annotation_id="bbox-1")
    canvas.set_drawing_mode("select")
    geometry_changes = []
    deleted = []
    canvas.annotationGeometryChanged.connect(
        lambda annotation_id, geometry: geometry_changes.append((annotation_id, geometry))
    )
    canvas.annotationDeleteRequested.connect(deleted.append)
    overlay = canvas._overlay_items[0]
    overlay.setSelected(True)
    overlay.setPos(5, 7)

    canvas._emit_selected_geometry_changes()
    QTest.keyClick(canvas, Qt.Key_Delete)

    assert geometry_changes == [("bbox-1", [15, 19, 45, 43])]
    assert deleted == ["bbox-1"]
    canvas.close()
    app.processEvents()


def test_image_canvas_prediction_label_is_visible_but_not_editable(tmp_path: Path) -> None:
    app = application()
    image_path = write_image(tmp_path / "prediction.png", size=(100, 80))
    canvas = ImageCanvas()
    canvas.load_image(image_path)
    canvas.add_bbox_overlay([10, 12, 40, 36], color="#FFD166", label="划伤 92.0%")
    canvas.set_drawing_mode("select")

    overlay = canvas._overlay_items[0]
    assert len(canvas._overlay_label_items) == 1
    assert canvas._overlay_label_items[0].text() == "划伤 92.0%"
    assert not bool(overlay.flags() & overlay.ItemIsMovable)
    canvas.close()
    app.processEvents()


def test_image_list_panel_populates_from_model(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "a.png")
    write_image(source / "b.jpg", color="blue")
    project = ProjectService().create_project(tmp_path / "workspace", "PanelProject", TaskType.DETECT)
    model = ImageBrowserModel(project)
    model.import_folder(source)
    panel = ImageListPanel(model)

    panel.refresh()

    assert panel.list_widget.count() == 2
    first_item = panel.list_widget.item(0)
    assert "a.png" in first_item.text()
    assert not first_item.icon().isNull()
    assert "60x30" in first_item.toolTip()
    app.processEvents()


def test_image_list_panel_has_import_folder_button(tmp_path: Path) -> None:
    app = application()
    project = ProjectService().create_project(tmp_path / "workspace", "ImportPanel", TaskType.DETECT)
    panel = ImageListPanel(ImageBrowserModel(project))

    buttons = panel.findChildren(QPushButton)

    assert any(button.text() == "导入文件夹" for button in buttons)
    app.processEvents()


def test_image_list_panel_shows_module_annotation_status(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "a.png")
    write_image(source / "b.png", color="blue")
    project = ProjectService().create_project(tmp_path / "workspace", "StatusPanel", TaskType.DETECT)
    panel = ImageListPanel(ImageBrowserModel(project))
    panel.model.import_folder(source)
    panel.refresh()

    panel.set_annotation_status_provider(
        lambda image: "已标注" if image.file_name == "a.png" else "未标注"
    )

    assert panel.list_widget.item(0).text().startswith("●")
    assert panel.list_widget.item(1).text().startswith("○")
    assert panel.summary_label.text() == "图片：2  已标注：1"
    app.processEvents()


def test_image_list_panel_imports_mixed_paths_and_selects_first_new_image(tmp_path: Path) -> None:
    app = application()
    standalone = write_image(tmp_path / "standalone.png")
    folder = tmp_path / "folder"
    write_image(folder / "inside.jpg", color="blue")
    project = ProjectService().create_project(tmp_path / "workspace", "DropPanel", TaskType.DETECT)
    panel = ImageListPanel(ImageBrowserModel(project))
    selected = []
    panel.imageSelected.connect(selected.append)

    imported = panel.import_paths([standalone, folder])

    assert {item.file_name for item in imported} == {"standalone.png", "inside.jpg"}
    assert panel.list_widget.count() == 2
    assert panel.last_imported == imported
    assert selected[-1].image_id == imported[0].image_id
    app.processEvents()


def test_image_list_status_refresh_does_not_reemit_current_selection(tmp_path: Path) -> None:
    app = application()
    source = write_image(tmp_path / "source.png")
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "StableSelection",
        TaskType.DETECT,
    )
    panel = ImageListPanel(ImageBrowserModel(project))
    panel.model.import_files([source])
    panel.refresh()
    selected = []
    panel.imageSelected.connect(selected.append)
    panel.list_widget.setCurrentRow(0)
    selected.clear()

    panel.refresh_annotation_states()

    assert selected == []
    assert panel.list_widget.currentRow() == 0
    app.processEvents()


def test_image_list_context_menu_exposes_batch_workflow_actions(tmp_path: Path) -> None:
    app = application()
    source = tmp_path / "source"
    write_image(source / "train.png")
    write_image(source / "test.png", color="blue")
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "ContextMenu",
        TaskType.DETECT,
    )
    panel = ImageListPanel(ImageBrowserModel(project))
    panel.model.import_folder(source)
    panel.refresh()
    panel.set_dataset_split_provider(
        lambda image: "train" if image.file_name == "train.png" else "test"
    )
    panel.set_annotation_status_provider(lambda _image: "未标注")
    panel.list_widget.item(0).setSelected(True)
    panel.list_widget.item(1).setSelected(True)
    image_ids = [
        str(panel.list_widget.item(row).data(Qt.UserRole))
        for row in range(panel.list_widget.count())
    ]

    menu = panel._build_context_menu(image_ids)
    actions = _leaf_menu_actions(menu)
    by_command = {str(action.data() or ""): action for action in actions}

    assert {
        "dataset:train",
        "dataset:test",
        "dataset:unassigned",
        "image:save",
        "annotation:mark_ok",
        "image:export_images",
        "image:export_annotations",
        "image:export_all",
        "image:export_views",
        "annotation:clear",
        "image:set_view_tags",
        "image:set_image_tags",
        "image:delete",
        "image:rename",
        "image:test_current",
        "image:predictions_to_annotations",
    }.issubset(by_command)
    assert by_command["dataset:unassigned"].text() == "移出训练/测试集"
    assert by_command["annotation:mark_ok"].text() == "批量设置为 OK"
    assert not by_command["image:rename"].isEnabled()
    assert not by_command["image:test_current"].isEnabled()

    dataset_requests = []
    image_requests = []
    annotation_requests = []
    panel.datasetAssignmentRequested.connect(
        lambda action, ids: dataset_requests.append((action, list(ids)))
    )
    panel.imageActionRequested.connect(
        lambda action, ids: image_requests.append((action, list(ids)))
    )
    panel.annotationActionRequested.connect(
        lambda action, ids: annotation_requests.append((action, list(ids)))
    )
    panel._dispatch_context_action(by_command["dataset:train"], image_ids)
    panel._dispatch_context_action(by_command["image:export_all"], image_ids)
    panel._dispatch_context_action(by_command["annotation:clear"], image_ids)

    assert dataset_requests == [("train", image_ids)]
    assert image_requests == [("export_all", image_ids)]
    assert annotation_requests == [("clear", image_ids)]
    menu.close()
    panel.close()
    app.processEvents()


def test_image_list_tooltip_includes_image_and_view_tags(tmp_path: Path) -> None:
    app = application()
    source = write_image(tmp_path / "source.png")
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "MetadataTooltip",
        TaskType.DETECT,
    )
    panel = ImageListPanel(ImageBrowserModel(project))
    panel.model.import_files([source])
    panel.refresh()

    panel.set_metadata_tag_provider(
        lambda _image: (["批次-A"], ["反光区域"])
    )

    tooltip = panel.list_widget.item(0).toolTip()
    assert "图像 Tag：批次-A" in tooltip
    assert "视图 Tag：反光区域" in tooltip
    panel.close()
    app.processEvents()


def test_image_list_context_menu_keeps_image_actions_without_status_providers(
    tmp_path: Path,
) -> None:
    app = application()
    source = write_image(tmp_path / "source.png")
    project = ProjectService().create_project(
        tmp_path / "workspace",
        "ProviderFreeMenu",
        TaskType.DETECT,
    )
    panel = ImageListPanel(ImageBrowserModel(project))
    image = panel.model.import_files([source])[0]
    panel.refresh()

    menu = panel._build_context_menu([image.image_id])
    commands = {
        str(action.data() or "") for action in _leaf_menu_actions(menu)
    }

    assert "image:export_all" in commands
    assert "image:delete" in commands
    assert "dataset:train" not in commands
    menu.close()
    panel.close()
    app.processEvents()


def _leaf_menu_actions(menu):
    actions = []
    for action in menu.actions():
        submenu = action.menu()
        if submenu is not None:
            actions.extend(_leaf_menu_actions(submenu))
        elif not action.isSeparator():
            actions.append(action)
    return actions
