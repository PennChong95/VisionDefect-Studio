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
    MenuDefinition("文件(F)", ("新建工作区", "打开工作区", "新建工程", "打开工程", "保存工程", "退出")),
    MenuDefinition("工程(P)", ("工程管理", "工程配置", "类别管理", "数据集划分")),
    MenuDefinition("图像(I)", ("导入图片", "导入文件夹", "删除图片", "图片筛选")),
    MenuDefinition("标注(A)", ("分类标注", "矩形框标注", "多边形标注", "导出标签")),
    MenuDefinition("训练(T)", ("训练参数", "开始训练", "停止训练", "查看训练日志")),
    MenuDefinition("推理(R)", ("选择模型", "单张推理", "批量推理", "导出推理结果")),
    MenuDefinition("模型(M)", ("模型管理", "模型评估", "导出 ONNX", "生成 SDK", "生成模型发布包")),
    MenuDefinition("工具(U)", ("标注格式转换", "缩略图缓存")),
    MenuDefinition("设置(S)", ("软件设置", "主题设置")),
    MenuDefinition("视图(V)", ("欢迎页", "工程视图", "训练视图")),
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
