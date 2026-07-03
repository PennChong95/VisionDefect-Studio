from ai_defect_studio.app.navigation import MAIN_MENUS, WORKFLOW_STEPS


def test_main_menu_configuration_matches_phase_one_modules() -> None:
    labels = [menu.label for menu in MAIN_MENUS]

    assert labels == [
        "文件(F)",
        "工程(P)",
        "图像(I)",
        "标注(A)",
        "训练(T)",
        "推理(R)",
        "模型(M)",
        "工具(U)",
        "设置(S)",
        "视图(V)",
        "帮助(H)",
    ]


def test_workflow_steps_define_primary_project_flow() -> None:
    assert [step.key for step in WORKFLOW_STEPS] == [
        "input",
        "view",
        "annotation",
        "training",
        "inference",
        "evaluate",
        "export",
    ]
    assert WORKFLOW_STEPS[0].label == "输入"
    assert WORKFLOW_STEPS[-1].label == "导出"
