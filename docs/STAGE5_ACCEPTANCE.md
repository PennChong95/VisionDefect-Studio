# 第五阶段验收

第五阶段使用普通自动化测试和真实 Ultralytics 验收两层验证。

## 普通回归

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest -q
```

普通回归覆盖流程持久化、模块数据隔离、ROI 坐标转换、确定性数据划分、
鼠标标注与编辑、批量推理、任务失败和中断恢复。该测试集不下载模型，适合日常开发。

## 真实三任务验收

```powershell
conda activate yolo
python tools/stage5_acceptance.py --device gpu --epochs 1 --image-size 96
```

也可以复用已下载权重：

```powershell
python tools/stage5_acceptance.py `
  --device gpu `
  --epochs 1 `
  --image-size 96 `
  --weights-dir C:\path\to\weights `
  --report reports\stage5_acceptance_latest.json
```

验收工具会创建独立临时工程并完成：

1. 同一批图片的 Detect、Segment、Classify 模块级标签和标注。
2. 三类任务各一轮真实 Ultralytics 训练并生成 `best.pt`。
3. 三类任务真实批量推理和完整工作流结果汇总。
4. 三个模型分别导出 ONNX 和 Python ONNX Runtime SDK。
5. 对同一图片检查 PyTorch 与 ONNX 的结果、类别、置信度和框位置。
6. 关闭后重新加载工程，检查流程、ROI、标签、标注、数据集、模型和历史结果。
7. 检查用户停止训练状态和异常退出任务恢复状态。

只有报告顶层 `status` 为 `passed`，且三个任务的 `consistency.status` 均通过，
才视为第五阶段真实验收完成。大体积训练工程保留在报告中的 `output_root`，不会写入 Git。
