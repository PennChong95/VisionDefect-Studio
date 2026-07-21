from __future__ import annotations

from pathlib import Path
from typing import Callable

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ai_defect_studio.app.image_browser import ImageBrowserModel
from ai_defect_studio.domain.image_item import ImageItem
from ai_defect_studio.ui.icons import declare_icon
from ai_defect_studio.ui.widgets.design_components import ListPlaceholder


class ImageListPanel(QWidget):
    imageSelected = pyqtSignal(object)
    imagesImported = pyqtSignal()
    datasetAssignmentRequested = pyqtSignal(str, object)
    annotationActionRequested = pyqtSignal(str, object)
    imageActionRequested = pyqtSignal(str, object)

    def __init__(self, model: ImageBrowserModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ImageListPanel")
        self.setAcceptDrops(True)
        self.model = model
        self.annotation_status_provider: Callable[[ImageItem], str] | None = None
        self.dataset_split_provider: Callable[[ImageItem], str] | None = None
        self.metadata_tag_provider: (
            Callable[[ImageItem], tuple[list[str], list[str]]] | None
        ) = None
        self._selection_in_progress = False
        self.last_imported: list[ImageItem] = []
        self.import_folder_button = QPushButton("导入文件夹")
        self.summary_label = QLabel("图片数量：0")
        self.list_widget = QListWidget()
        self.list_widget.setObjectName("ImageList")
        self.list_widget.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.empty_state = ListPlaceholder(self.list_widget, "暂无图片\n导入文件夹后将在此显示缩略图")
        declare_icon(self.import_folder_button, "import")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(self.import_folder_button)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.list_widget, 1)

        self.import_folder_button.clicked.connect(self.choose_and_import_folder)
        self.list_widget.currentRowChanged.connect(self._select_row)
        self.list_widget.customContextMenuRequested.connect(
            self._show_context_menu
        )

    def choose_and_import_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "导入图片文件夹")
        if not folder:
            return
        self.import_folder(Path(folder))

    def choose_and_import_files(self) -> list[ImageItem]:
        selected, _filter = QFileDialog.getOpenFileNames(
            self,
            "导入图片",
            "",
            "图片文件 (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp);;所有文件 (*)",
        )
        return self.import_files([Path(path) for path in selected]) if selected else []

    def import_folder(self, folder: Path) -> list[ImageItem]:
        imported = self.model.import_folder(folder, recursive=True)
        self._finish_import(imported)
        return imported

    def import_files(self, files: list[Path]) -> list[ImageItem]:
        imported = self.model.import_files(files)
        self._finish_import(imported)
        return imported

    def import_paths(self, paths: list[Path]) -> list[ImageItem]:
        files = [path for path in paths if path.is_file()]
        imported = self.model.import_files(files) if files else []
        for folder in (path for path in paths if path.is_dir()):
            imported.extend(self.model.import_folder(folder, recursive=True))
        self._finish_import(imported)
        return imported

    def _finish_import(self, imported: list[ImageItem]) -> None:
        self.last_imported = list(imported)
        self.refresh()
        if imported:
            target_id = imported[0].image_id
            for row in range(self.list_widget.count()):
                if str(self.list_widget.item(row).data(Qt.UserRole)) == target_id:
                    self.list_widget.setCurrentRow(row)
                    break
        self.imagesImported.emit()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dropEvent(self, event) -> None:
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.import_paths(paths)
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def refresh(self) -> None:
        current_id = ""
        current_item = self.list_widget.currentItem()
        if current_item is not None:
            current_id = str(current_item.data(Qt.UserRole))
        self.list_widget.clear()
        images = self.model.images()
        for image in images:
            item = QListWidgetItem()
            thumbnail_path = self.model.thumbnail_path(image)
            if thumbnail_path.is_file():
                item.setIcon(QIcon(str(thumbnail_path)))
            item.setData(Qt.UserRole, image.image_id)
            self._update_item(item, image)
            self.list_widget.addItem(item)
            if image.image_id == current_id:
                self.list_widget.setCurrentItem(item)
        self._update_summary(images)
        self.empty_state.set_empty(not images)

    def set_annotation_status_provider(
        self,
        provider: Callable[[ImageItem], str] | None,
    ) -> None:
        self.annotation_status_provider = provider
        self.refresh_annotation_states()

    def set_dataset_split_provider(
        self,
        provider: Callable[[ImageItem], str] | None,
    ) -> None:
        self.dataset_split_provider = provider
        self.refresh_annotation_states()

    def set_metadata_tag_provider(
        self,
        provider: Callable[[ImageItem], tuple[list[str], list[str]]] | None,
    ) -> None:
        self.metadata_tag_provider = provider
        self.refresh_annotation_states()

    def refresh_annotation_states(self) -> None:
        images = self.model.images()
        images_by_id = {image.image_id: image for image in images}
        signals_were_blocked = self.list_widget.blockSignals(True)
        try:
            for row in range(self.list_widget.count()):
                item = self.list_widget.item(row)
                image = images_by_id.get(str(item.data(Qt.UserRole)))
                if image is not None:
                    self._update_item(item, image)
            self._update_summary(images)
        finally:
            self.list_widget.blockSignals(signals_were_blocked)

    def _status_for(self, image: ImageItem) -> str:
        if self.annotation_status_provider is None:
            return "未标注"
        return self.annotation_status_provider(image)

    def _update_item(self, item: QListWidgetItem, image: ImageItem) -> None:
        status = self._status_for(image)
        split = (
            self.dataset_split_provider(image)
            if self.dataset_split_provider is not None
            else "unassigned"
        )
        split_label = {
            "train": "训练",
            "test": "测试",
            "unassigned": "未划分",
        }.get(split, "未划分")
        marker = {"已标注": "●", "OK": "✓"}.get(status, "○")
        item.setData(Qt.UserRole + 1, status)
        item.setData(Qt.UserRole + 2, split)
        item.setText(f"{marker} [{split_label}] {image.file_name}")
        image_tags: list[str] = []
        view_tags: list[str] = []
        if self.metadata_tag_provider is not None:
            image_tags, view_tags = self.metadata_tag_provider(image)
        tooltip_lines = [
            f"文件：{image.file_name}",
            f"尺寸：{image.width}x{image.height}",
            f"来源：{image.source_path}",
            f"当前模块：{status}",
            f"数据归属：{split_label}",
        ]
        if image_tags:
            tooltip_lines.append(f"图像 Tag：{'、'.join(image_tags)}")
        if view_tags:
            tooltip_lines.append(f"视图 Tag：{'、'.join(view_tags)}")
        item.setToolTip(
            "\n".join(tooltip_lines)
        )

    def _update_summary(self, images: list[ImageItem]) -> None:
        labeled = sum(1 for image in images if self._status_for(image) == "已标注")
        ok_count = sum(1 for image in images if self._status_for(image) == "OK")
        split_provider = self.dataset_split_provider
        if split_provider is None:
            ok_summary = f"  OK：{ok_count}" if ok_count else ""
            self.summary_label.setText(f"图片：{len(images)}  已标注：{labeled}{ok_summary}")
            return
        training = sum(
            1
            for image in images
            if split_provider(image) == "train"
        )
        testing = sum(
            1
            for image in images
            if split_provider(image) == "test"
        )
        ok_summary = f"  OK：{ok_count}" if ok_count else ""
        self.summary_label.setText(
            f"图片：{len(images)}  已标注：{labeled}{ok_summary}  "
            f"训练：{training}  测试：{testing}"
        )

    def _select_row(self, row: int) -> None:
        if row < 0 or self._selection_in_progress:
            return
        item = self.list_widget.item(row)
        if item is None:
            return
        self._selection_in_progress = True
        try:
            image = self.model.select_image(str(item.data(Qt.UserRole)))
            if image is not None:
                self.imageSelected.emit(image)
        finally:
            self._selection_in_progress = False

    def select_relative(self, step: int) -> bool:
        if step == 0 or self.list_widget.count() == 0:
            return False
        current = self.list_widget.currentRow()
        row = current + step if current >= 0 else (0 if step > 0 else self.list_widget.count() - 1)
        while 0 <= row < self.list_widget.count():
            if not self.list_widget.item(row).isHidden():
                self.list_widget.setCurrentRow(row)
                self.list_widget.scrollToItem(self.list_widget.item(row))
                return True
            row += step
        return False

    def _show_context_menu(self, position) -> None:
        clicked_item = self.list_widget.itemAt(position)
        if clicked_item is None:
            return
        if not clicked_item.isSelected():
            self.list_widget.clearSelection()
            clicked_item.setSelected(True)
            self.list_widget.setCurrentItem(clicked_item)
        image_ids = [
            str(item.data(Qt.UserRole))
            for item in self.list_widget.selectedItems()
        ]
        menu = self._build_context_menu(image_ids)
        selected_action = menu.exec_(
            self.list_widget.viewport().mapToGlobal(position)
        )
        self._dispatch_context_action(selected_action, image_ids)

    def _build_context_menu(self, image_ids: list[str]) -> QMenu:
        menu = QMenu(self)
        if self.dataset_split_provider is not None:
            selected_splits = {
                str(item.data(Qt.UserRole + 2) or "unassigned")
                for item in self.list_widget.selectedItems()
                if str(item.data(Qt.UserRole)) in image_ids
            }
            train_action = self._menu_action(
                menu,
                "加入训练集",
                "dataset:train",
                "training",
            )
            train_action.setEnabled(selected_splits != {"train"})
            test_action = self._menu_action(
                menu,
                "加入测试集",
                "dataset:test",
                "test",
            )
            test_action.setEnabled(selected_splits != {"test"})
            remove_label = {
                frozenset({"train"}): "移出训练集",
                frozenset({"test"}): "移出测试集",
            }.get(frozenset(selected_splits), "移出训练/测试集")
            remove_action = self._menu_action(
                menu,
                remove_label,
                "dataset:unassigned",
                "remove",
            )
            remove_action.setEnabled(bool(selected_splits & {"train", "test"}))
            menu.addSeparator()

        self._menu_action(menu, "保存当前标注", "image:save", "save")
        export_menu = menu.addMenu("导出选中内容")
        declare_icon(export_menu.menuAction(), "export")
        self._menu_action(export_menu, "导出选中图像", "image:export_images", "image")
        self._menu_action(
            export_menu,
            "导出选中标注",
            "image:export_annotations",
            "annotation",
        )
        self._menu_action(
            export_menu,
            "导出图像及标注",
            "image:export_all",
            "export",
        )
        self._menu_action(
            export_menu,
            "导出当前预处理视图",
            "image:export_views",
            "view",
        )
        menu.addSeparator()

        self._menu_action(menu, "从工程删除图像", "image:delete", "delete")
        self._menu_action(menu, "清空标注", "annotation:clear", "eraser")
        menu.addSeparator()

        self._menu_action(
            menu,
            "批量设置为 OK" if len(image_ids) > 1 else "设置为 OK 图",
            "annotation:mark_ok",
            "success",
        )
        self._menu_action(
            menu,
            "设置视图 Tag",
            "image:set_view_tags",
            "tag",
        )
        self._menu_action(
            menu,
            "设置图像 Tag",
            "image:set_image_tags",
            "tag",
        )
        rename_action = self._menu_action(
            menu,
            "修改图像名称",
            "image:rename",
            "rename",
        )
        rename_action.setEnabled(len(image_ids) == 1)
        menu.addSeparator()

        test_action = self._menu_action(
            menu,
            "测试当前视图",
            "image:test_current",
            "test",
        )
        test_action.setEnabled(len(image_ids) == 1)
        self._menu_action(
            menu,
            "将最近测试结果转化为标注",
            "image:predictions_to_annotations",
            "confirm",
        )
        return menu

    @staticmethod
    def _menu_action(
        menu: QMenu,
        text: str,
        command: str,
        icon: str,
    ):
        action = menu.addAction(text)
        action.setData(command)
        declare_icon(action, icon)
        return action

    def _dispatch_context_action(self, selected_action, image_ids: list[str]) -> None:
        if selected_action is None:
            return
        command = str(selected_action.data() or "")
        namespace, _separator, action = command.partition(":")
        if namespace == "dataset":
            self.datasetAssignmentRequested.emit(action, image_ids)
        elif namespace == "annotation":
            self.annotationActionRequested.emit(action, image_ids)
        elif namespace == "image":
            self.imageActionRequested.emit(action, image_ids)
