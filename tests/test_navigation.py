from ai_defect_studio.app.navigation import MAIN_MENUS, WORKFLOW_STEPS


def test_main_menu_configuration_matches_aidi_home_reference() -> None:
    labels = [menu.label for menu in MAIN_MENUS]

    assert labels == [
        "文件(F)",
        "版本(V)",
        "工具(M)",
        "图像(P)",
        "训练推理(T)",
        "模型(D)",
        "设置(S)",
        "视窗(I)",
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
