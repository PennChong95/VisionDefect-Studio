def test_project_manager_dialog_is_importable() -> None:
    from ai_defect_studio.ui.dialogs.project_manager_dialog import ProjectManagerDialog

    assert ProjectManagerDialog.__name__ == "ProjectManagerDialog"


def test_project_manager_dialog_exposes_workspace_tree_widget() -> None:
    from ai_defect_studio.ui.dialogs.project_manager_dialog import ProjectManagerDialog

    assert ProjectManagerDialog.workspace_tree_object_name == "WorkspaceTree"


def test_new_project_dialog_exposes_aidi_project_types() -> None:
    from PyQt5.QtWidgets import QApplication

    from ai_defect_studio.ui.dialogs.project_manager_dialog import NewProjectDialog

    app = QApplication.instance() or QApplication([])
    dialog = NewProjectDialog()

    assert dialog.name_input.objectName() == "NewProjectName"
    assert dialog.type_combo.objectName() == "NewProjectType"
    assert [dialog.type_combo.itemText(index) for index in range(dialog.type_combo.count())] == [
        "常规图工程",
        "带拼图工程",
        "混合图工程",
        "TIF工程",
    ]
    dialog.close()
    app.processEvents()
