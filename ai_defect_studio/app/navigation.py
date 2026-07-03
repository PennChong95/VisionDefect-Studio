from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MenuDefinition:
    label: str
    actions: tuple[str, ...]


@dataclass(frozen=True)
class WorkflowStep:
    key: str
    label: str
    status: str = "未配置"


MAIN_MENUS: tuple[MenuDefinition, ...] = (
    MenuDefinition("文件(F)", ("工程管理", "新建工程", "打开工程", "保存工程", "退出")),
    MenuDefinition("版本(V)", ("当前版本更新说明", "检查更新")),
    MenuDefinition("工具(M)", ("快捷键学习", "标注格式转换", "缩略图缓存")),
    MenuDefinition("图像(P)", ("导入图片", "导入文件夹", "删除图片", "图片筛选")),
    MenuDefinition("训练推理(T)", ("训练参数", "开始训练", "选择模型", "批量推理")),
    MenuDefinition("模型(D)", ("模型管理", "模型评估", "导出 ONNX", "生成 SDK", "生成模型发布包")),
    MenuDefinition("设置(S)", ("软件设置", "主题设置", "配置首选项")),
    MenuDefinition("视窗(I)", ("欢迎页", "工程视图", "训练视图")),
    MenuDefinition("帮助(H)", ("使用文档", "开发文档", "关于")),
)


WORKFLOW_STEPS: tuple[WorkflowStep, ...] = (
    WorkflowStep("input", "输入"),
    WorkflowStep("view", "视图"),
    WorkflowStep("annotation", "标注"),
    WorkflowStep("training", "训练"),
    WorkflowStep("inference", "推理"),
    WorkflowStep("evaluate", "评估"),
    WorkflowStep("export", "导出"),
)
