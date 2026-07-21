# 第五阶段验收摘要

验收时间：2026-07-20 18:50（Asia/Hong_Kong）
验收状态：通过
真实验收耗时：30.164 秒

第五阶段基线回归为 150 项；后续交互优化回归扩展为 156 项并全部通过。

## 运行环境

- Python 3.10.20
- PyTorch 2.11.0+cu128
- Ultralytics 8.4.86
- NVIDIA GeForce RTX 4070 Ti SUPER
- ONNX 1.22.0
- ONNX Runtime 1.23.2

## 真实三任务结果

| 任务 | 训练 | 批量推理 | PyTorch / ONNX 一致性 |
|---|---|---|---|
| Detect | 1 epoch，生成真实 `best.pt` | 8 张图片 | 通过，类别一致，置信度差 0，框 IoU 0.97256 |
| Segment | 1 epoch，生成真实 `best.pt` | 8 张图片 | 通过，类别和 mask 均存在，置信度差 0，框 IoU 0.981307 |
| Classify | 1 epoch，生成真实 `best.pt` | 8 张图片 | 通过，类别一致，置信度差 0.0005 |

完整工作流按单 GPU 串行调度三个逻辑模块，共汇总 8 张图片，三个模块全部执行完成。

## 状态与恢复

- 工程重开后，流程、模块 ID、ROI、标签、标注、数据集清单、模型和历史推理记录均恢复成功。
- 用户停止训练后运行状态正确记录为 `interrupted`。
- 异常退出遗留的运行记录可恢复为中断状态。
- 三个任务均生成 ONNX 模型和可运行的 Python ONNX Runtime SDK 发布包。

机器可读的完整证据位于 [`stage5_acceptance_latest.json`](stage5_acceptance_latest.json)。
大体积模型和临时训练工程保存在该报告的 `output_root` 中，不提交到仓库。
