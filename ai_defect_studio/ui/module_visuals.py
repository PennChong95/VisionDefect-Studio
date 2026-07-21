from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModuleVisual:
    tone: str
    icon: str
    accent: str
    hover: str


MODULE_VISUALS: dict[str, ModuleVisual] = {
    "检测": ModuleVisual("detect", "module_detect", "#245FC7", "#2F6FED"),
    "分割": ModuleVisual("segment", "module_segment", "#0F766E", "#12867D"),
    "分类": ModuleVisual("classify", "module_classify", "#AD3F60", "#C04E70"),
    "定位": ModuleVisual("locate", "module_locate", "#6548B8", "#755CC7"),
    "非监督分割": ModuleVisual(
        "unsupervised-segment",
        "module_unsupervised_segment",
        "#276F7C",
        "#318491",
    ),
    "字符识别": ModuleVisual("ocr", "module_ocr", "#A95427", "#BD6637"),
    "非监督分类": ModuleVisual(
        "unsupervised-classify",
        "module_unsupervised_classify",
        "#8E3F75",
        "#A34F88",
    ),
    "装配检查": ModuleVisual(
        "assembly",
        "module_assembly",
        "#2F7951",
        "#3B8F63",
    ),
    "综合判定节点": ModuleVisual(
        "decision",
        "module_decision",
        "#4657B5",
        "#596AC8",
    ),
    "区域计算工具": ModuleVisual(
        "measurement",
        "module_measurement",
        "#89631C",
        "#9E762C",
    ),
    "区域建模": ModuleVisual(
        "region-model",
        "module_region_model",
        "#646B31",
        "#767E3B",
    ),
}

DEFAULT_MODULE_VISUAL = ModuleVisual(
    "generic",
    "module",
    "#5F6B7A",
    "#748091",
)


def module_visual(module_name: str) -> ModuleVisual:
    return MODULE_VISUALS.get(module_name, DEFAULT_MODULE_VISUAL)
