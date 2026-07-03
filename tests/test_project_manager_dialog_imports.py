def test_project_manager_dialog_is_importable() -> None:
    from ai_defect_studio.ui.dialogs.project_manager_dialog import ProjectManagerDialog

    assert ProjectManagerDialog.__name__ == "ProjectManagerDialog"


def test_project_manager_dialog_exposes_workspace_tree_widget() -> None:
    from ai_defect_studio.ui.dialogs.project_manager_dialog import ProjectManagerDialog

    assert ProjectManagerDialog.workspace_tree_object_name == "WorkspaceTree"
