import os

os.environ.setdefault("QT_QPA_PLATFORM", "minimal")

from pathlib import Path

from PIL import Image
from PyQt5.QtWidgets import QApplication, QGraphicsView, QPushButton

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.project import TaskType
from ai_defect_studio.services.project_service import ProjectService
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
    assert first_item.text().startswith("a.png")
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
