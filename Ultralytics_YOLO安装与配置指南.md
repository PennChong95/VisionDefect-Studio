# Ultralytics YOLO 安装与配置指南

> 适用项目：AI 图像缺陷训练与推理软件  
> 推荐系统：Windows 10 / Windows 11 64 位  
> 推荐方式：Conda 独立环境 + PyTorch + Ultralytics YOLO  
> 主要用途：目标检测、图像分类、实例分割、语义分割、模型导出 ONNX / TensorRT

---

## 1. Ultralytics YOLO 是开源的吗？

Ultralytics YOLO 是开源项目，代码可以在 GitHub 上查看和使用，但它的开源许可证需要重点注意。

Ultralytics 官方当前采用：

```text
AGPL-3.0 开源许可证 + Ultralytics Enterprise License 商业许可证
```

简单理解：

```text
个人学习、研究、实验、开源项目：可以使用 AGPL-3.0 版本。
闭源商业软件、公司内部私有工具、收费产品、客户交付项目：需要重点评估企业授权。
```

如果你的软件后续要闭源交付或者商业化，建议在正式发布前确认授权问题。开发验证阶段可以先用 Ultralytics YOLO 快速跑通训练、推理和模型导出流程。

官方许可证页面：

```text
https://www.ultralytics.com/license
```

---

## 2. 推荐安装方式

建议使用 Conda 创建独立环境，不建议直接装到系统 Python 里。

推荐环境：

```text
Python：3.10 或 3.11
PyTorch：根据显卡和 CUDA 版本安装
Ultralytics：pip install -U ultralytics
OpenCV：由 ultralytics 依赖自动安装，必要时手动安装
```

官方文档说明，最新版 PyTorch 需要 Python 3.10 或更高版本。因此建议你的项目固定使用 Python 3.10 或 3.11。

---

## 3. 安装前准备

### 3.1 安装 Miniconda 或 Anaconda

推荐安装 Miniconda，体积较小。

下载地址：

```text
https://docs.conda.io/en/latest/miniconda.html
```

安装后打开：

```text
Anaconda Prompt
```

或者在 PowerShell / CMD 中使用 conda。

### 3.2 检查 Python / Conda

```bash
conda --version
python --version
```

### 3.3 检查 NVIDIA 显卡

如果你要用 GPU 训练，先检查显卡驱动是否正常：

```bash
nvidia-smi
```

如果能看到显卡名称、驱动版本、CUDA Version，说明驱动基本正常。

注意：

```text
nvidia-smi 显示的 CUDA Version 是驱动支持的最高 CUDA 运行能力，
不代表你电脑已经安装了完整 CUDA Toolkit。
使用 pip 安装 PyTorch CUDA 版本时，通常不需要单独安装 CUDA Toolkit。
```

---

## 4. 创建 YOLO 独立环境

建议环境名：

```text
yolo
```

创建环境：

```bash
conda create -n yolo python=3.10 -y
conda activate yolo
```

升级 pip：

```bash
python -m pip install --upgrade pip setuptools wheel
```

---

## 5. 安装 PyTorch

PyTorch 必须根据你的显卡、CUDA 和系统选择合适命令。

官方安装命令生成页面：

```text
https://pytorch.org/get-started/locally/
```

---

## 6. Windows + NVIDIA GPU 推荐安装方式

### 6.1 CUDA 11.8 版本示例

如果你的显卡驱动支持 CUDA 11.8，可以使用：

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

### 6.2 CUDA 12.x 版本示例

如果你的显卡驱动较新，可以到 PyTorch 官网选择 CUDA 12.x 对应命令。

示例形式通常类似：

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu126
```

或者：

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
```

具体以 PyTorch 官网当前生成的命令为准。

### 6.3 只使用 CPU 的安装方式

如果电脑没有 NVIDIA 显卡，或者只是开发 UI 和流程，可以先安装 CPU 版本：

```bash
pip install torch torchvision torchaudio
```

或者到 PyTorch 官网选择 CPU 版本命令。

---

## 7. 验证 PyTorch 是否安装成功

在命令行输入：

```bash
python
```

然后执行：

```python
import torch

print(torch.__version__)
print(torch.cuda.is_available())

if torch.cuda.is_available():
    print(torch.cuda.get_device_name(0))
```

如果输出：

```text
True
显卡名称
```

说明 PyTorch GPU 版本可用。

如果输出：

```text
False
```

说明当前环境没有识别到 CUDA GPU，可能是 PyTorch 版本、显卡驱动或安装命令不匹配。

---

## 8. 安装 Ultralytics YOLO

官方推荐使用 pip 安装：

```bash
pip install -U ultralytics
```

安装完成后检查：

```bash
yolo checks
```

也可以查看版本：

```bash
yolo version
```

或者：

```bash
python -c "import ultralytics; print(ultralytics.__version__)"
```

---

## 9. 使用国内镜像源安装，可选

如果下载速度慢，可以临时使用清华源：

```bash
pip install -U ultralytics -i https://pypi.tuna.tsinghua.edu.cn/simple
```

安装其他常用包：

```bash
pip install opencv-python pillow numpy pandas matplotlib pyqt5 pyyaml loguru -i https://pypi.tuna.tsinghua.edu.cn/simple
```

注意：

```text
PyTorch 不建议随便用普通 PyPI 镜像安装 GPU 版本。
GPU 版 PyTorch 建议优先使用 PyTorch 官网给出的 index-url 命令。
```

---

## 10. 安装项目开发常用依赖

你的 AI 缺陷训练与推理软件建议安装以下依赖：

```bash
pip install ultralytics opencv-python pillow numpy pandas matplotlib pyqt5 pyyaml loguru tqdm openpyxl onnx onnxruntime
```

如果需要 GPU ONNX Runtime：

```bash
pip install onnxruntime-gpu
```

如果只做 CPU 推理：

```bash
pip install onnxruntime
```

注意：

```text
onnxruntime 和 onnxruntime-gpu 通常不要在同一个环境中混装。
如果混装后出现异常，建议卸载后只保留一个版本。
```

---

## 11. 推荐 requirements.txt

可以在你的项目根目录创建：

```text
requirements.txt
```

内容示例：

```txt
ultralytics
opencv-python
pillow
numpy
pandas
matplotlib
pyqt5
pyyaml
loguru
tqdm
openpyxl
onnx
onnxruntime
```

GPU ONNX 推理版本可以改为：

```txt
onnxruntime-gpu
```

安装：

```bash
pip install -r requirements.txt
```

---

## 12. 推荐 environment.yml

如果希望用 Conda 统一创建环境，可以创建：

```text
environment.yml
```

内容示例：

```yaml
name: yolo
channels:
  - defaults
  - conda-forge
dependencies:
  - python=3.10
  - pip
  - pip:
      - ultralytics
      - opencv-python
      - pillow
      - numpy
      - pandas
      - matplotlib
      - pyqt5
      - pyyaml
      - loguru
      - tqdm
      - openpyxl
      - onnx
      - onnxruntime
```

创建环境：

```bash
conda env create -f environment.yml
conda activate yolo
```

说明：

```text
如果需要 GPU 训练，建议先手动按 PyTorch 官网命令安装 torch、torchvision、torchaudio，
再安装 requirements.txt 中的其他依赖。
```

---

## 13. YOLO 基础命令

Ultralytics YOLO 命令格式：

```bash
yolo TASK MODE ARGS
```

其中：

```text
TASK：detect / segment / classify / semantic / pose / obb
MODE：train / val / predict / export / track / benchmark
ARGS：参数，格式必须是 key=value
```

注意参数写法：

```bash
# 正确
yolo detect predict model=yolo11n.pt source=test.jpg imgsz=640 conf=0.25

# 错误，不要使用 --model 这种 argparse 风格
yolo detect predict --model yolo11n.pt --source test.jpg
```

---

## 14. 快速测试 YOLO 推理

下载或准备一张图片，例如：

```text
D:/test/test.jpg
```

运行检测：

```bash
yolo detect predict model=yolo11n.pt source=D:/test/test.jpg imgsz=640 conf=0.25
```

第一次运行会自动下载预训练模型。

推理结果默认保存到类似目录：

```text
runs/detect/predict
```

---

## 15. Python 调用测试

创建文件：

```text
test_yolo.py
```

内容：

```python
from ultralytics import YOLO

model = YOLO("yolo11n.pt")
results = model.predict(
    source="D:/test/test.jpg",
    imgsz=640,
    conf=0.25,
    save=True
)

print(results)
```

运行：

```bash
python test_yolo.py
```

---

## 16. 目标检测训练配置

### 16.1 YOLO 检测数据集结构

```text
dataset/
  images/
    train/
      001.jpg
      002.jpg
    val/
      101.jpg
  labels/
    train/
      001.txt
      002.txt
    val/
      101.txt
  dataset.yaml
```

### 16.2 YOLO 检测标签格式

每个图片对应一个同名 txt 文件。

```text
class_id center_x center_y width height
```

坐标全部是归一化坐标，范围为 0~1。

示例：

```txt
0 0.5123 0.4866 0.1200 0.0800
1 0.3320 0.6100 0.0500 0.0400
```

### 16.3 dataset.yaml 示例

```yaml
path: D:/AIProjects/ScratchDetect/dataset
train: images/train
val: images/val
test: images/test

names:
  0: scratch
  1: dirty
  2: dent
```

### 16.4 开始检测训练

```bash
yolo detect train data=D:/AIProjects/ScratchDetect/dataset/dataset.yaml model=yolo11n.pt imgsz=640 epochs=100 batch=8 device=0
```

如果使用 CPU：

```bash
yolo detect train data=D:/AIProjects/ScratchDetect/dataset/dataset.yaml model=yolo11n.pt imgsz=640 epochs=100 batch=4 device=cpu
```

---

## 17. 实例分割训练配置

### 17.1 YOLO Segment 标签格式

```text
class_id x1 y1 x2 y2 x3 y3 ...
```

其中 polygon 点坐标同样是归一化坐标。

示例：

```txt
1 0.421 0.315 0.480 0.330 0.502 0.390 0.438 0.410
```

### 17.2 开始实例分割训练

```bash
yolo segment train data=D:/AIProjects/DefectSegment/dataset/dataset.yaml model=yolo11n-seg.pt imgsz=640 epochs=100 batch=8 device=0
```

---

## 18. 图像分类训练配置

### 18.1 分类数据集结构

```text
classify_dataset/
  train/
    OK/
      001.jpg
    NG/
      002.jpg
    scratch/
      003.jpg
  val/
    OK/
      101.jpg
    NG/
      102.jpg
```

### 18.2 开始分类训练

```bash
yolo classify train data=D:/AIProjects/ClassifyDataset model=yolo11n-cls.pt imgsz=224 epochs=100 batch=16 device=0
```

---

## 19. 语义分割说明

如果你的软件第一版重点做分类、检测、实例分割，语义分割可以放在第二阶段。

语义分割通常需要：

```text
原图 image
对应的单通道 mask
mask 每个像素值代表 class_id
```

例如：

```text
0 = background
1 = product
2 = defect
```

后续如果要统一接入语义分割，建议软件内部先把 mask 保存为单通道 PNG，再根据所选训练框架转换成对应格式。

---

## 20. 模型验证

训练完成后，通常会生成：

```text
runs/detect/train/weights/best.pt
runs/detect/train/weights/last.pt
```

验证模型：

```bash
yolo detect val model=runs/detect/train/weights/best.pt data=D:/AIProjects/ScratchDetect/dataset/dataset.yaml imgsz=640 device=0
```

实例分割验证：

```bash
yolo segment val model=runs/segment/train/weights/best.pt data=D:/AIProjects/DefectSegment/dataset/dataset.yaml imgsz=640 device=0
```

分类验证：

```bash
yolo classify val model=runs/classify/train/weights/best.pt data=D:/AIProjects/ClassifyDataset device=0
```

---

## 21. 自定义模型推理

检测模型推理：

```bash
yolo detect predict model=D:/models/best.pt source=D:/test/images imgsz=640 conf=0.25 save=True
```

实例分割模型推理：

```bash
yolo segment predict model=D:/models/best.pt source=D:/test/images imgsz=640 conf=0.25 save=True
```

分类模型推理：

```bash
yolo classify predict model=D:/models/best.pt source=D:/test/images imgsz=224 save=True
```

---

## 22. Python 中获取推理结果数据

### 22.1 检测结果解析

```python
from ultralytics import YOLO

model = YOLO("D:/models/best.pt")
results = model.predict("D:/test/001.jpg", conf=0.25)

for result in results:
    boxes = result.boxes
    if boxes is None:
        continue

    for box in boxes:
        cls_id = int(box.cls[0])
        conf = float(box.conf[0])
        x1, y1, x2, y2 = box.xyxy[0].tolist()

        print(cls_id, conf, x1, y1, x2, y2)
```

### 22.2 分割结果解析

```python
from ultralytics import YOLO

model = YOLO("D:/models/best_seg.pt")
results = model.predict("D:/test/001.jpg", conf=0.25)

for result in results:
    boxes = result.boxes
    masks = result.masks

    if boxes is not None:
        for i, box in enumerate(boxes):
            cls_id = int(box.cls[0])
            conf = float(box.conf[0])
            bbox = box.xyxy[0].tolist()
            polygon = []

            if masks is not None and masks.xy is not None:
                polygon = masks.xy[i].tolist()

            print(cls_id, conf, bbox, polygon)
```

### 22.3 分类结果解析

```python
from ultralytics import YOLO

model = YOLO("D:/models/best_cls.pt")
results = model.predict("D:/test/001.jpg")

for result in results:
    probs = result.probs
    top1_id = int(probs.top1)
    top1_conf = float(probs.top1conf)

    print(top1_id, top1_conf)
```

---

## 23. 导出 ONNX 模型

你的独立软件需要支持 C# / C++ / Python 调用，所以建议以 ONNX 作为主交付格式。

### 23.1 CLI 导出 ONNX

```bash
yolo export model=D:/models/best.pt format=onnx imgsz=640 opset=12 simplify=True
```

### 23.2 Python 导出 ONNX

```python
from ultralytics import YOLO

model = YOLO("D:/models/best.pt")
model.export(format="onnx", imgsz=640, opset=12, simplify=True)
```

### 23.3 动态尺寸 ONNX，可选

```bash
yolo export model=D:/models/best.pt format=onnx imgsz=640 dynamic=True simplify=True
```

说明：

```text
固定尺寸 ONNX 更简单，适合第一版 SDK。
动态尺寸 ONNX 更灵活，但 C# / C++ 前后处理和性能测试更复杂。
```

---

## 24. 导出 TensorRT Engine，可选

TensorRT 主要用于 NVIDIA GPU 高速推理。

### 24.1 CLI 导出

```bash
yolo export model=D:/models/best.pt format=engine imgsz=640 device=0
```

### 24.2 FP16 导出

```bash
yolo export model=D:/models/best.pt format=engine imgsz=640 device=0 half=True
```

注意：

```text
TensorRT Engine 与显卡、CUDA、TensorRT 版本强相关。
一个机器上导出的 engine 不一定适合另一台机器。
第一版软件建议优先支持 ONNX，TensorRT 作为高级选项。
```

---

## 25. Ultralytics 全局配置

Ultralytics 有自己的 settings，可以查看和修改默认目录。

### 25.1 查看配置

```bash
yolo settings
```

或者 Python：

```python
from ultralytics import settings
print(settings)
```

### 25.2 修改 runs 输出目录

```python
from ultralytics import settings

settings.update({"runs_dir": "D:/AIProjects/runs"})
```

### 25.3 修改数据集目录

```python
from ultralytics import settings

settings.update({"datasets_dir": "D:/AIProjects/datasets"})
```

### 25.4 重置配置

```python
from ultralytics import settings
settings.reset()
```

---

## 26. 建议与你的软件集成的配置方式

你的 AI 缺陷训练软件不建议完全依赖 Ultralytics 默认目录，建议每个工程都生成自己的配置。

### 26.1 工程内 train_config.yaml

```yaml
task: detect
model: yolo11n.pt
data: D:/AIProjects/ScratchDetect/dataset/dataset.yaml
imgsz: 640
epochs: 100
batch: 8
device: 0
workers: 4
project: D:/AIProjects/ScratchDetect/runs
name: train_001
patience: 30
pretrained: true
```

### 26.2 由软件生成训练命令

检测：

```bash
yolo detect train data=D:/AIProjects/ScratchDetect/dataset/dataset.yaml model=yolo11n.pt imgsz=640 epochs=100 batch=8 device=0 project=D:/AIProjects/ScratchDetect/runs name=train_001
```

分割：

```bash
yolo segment train data=D:/AIProjects/DefectSegment/dataset/dataset.yaml model=yolo11n-seg.pt imgsz=640 epochs=100 batch=8 device=0 project=D:/AIProjects/DefectSegment/runs name=train_001
```

分类：

```bash
yolo classify train data=D:/AIProjects/ClassifyDataset model=yolo11n-cls.pt imgsz=224 epochs=100 batch=16 device=0 project=D:/AIProjects/ClassifyProject/runs name=train_001
```

---

## 27. 在 PyQt 软件中启动训练的建议

不要在 UI 主线程中直接调用 `model.train()`。

推荐方式：

```text
PyQt 主程序
  → subprocess 启动 yolo 命令
  → QTimer 定时读取日志
  → 训练完成后解析输出目录
```

示例：

```python
import subprocess

cmd = [
    "yolo", "detect", "train",
    "data=D:/AIProjects/ScratchDetect/dataset/dataset.yaml",
    "model=yolo11n.pt",
    "imgsz=640",
    "epochs=100",
    "batch=8",
    "device=0",
    "project=D:/AIProjects/ScratchDetect/runs",
    "name=train_001"
]

process = subprocess.Popen(
    cmd,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    encoding="utf-8",
    errors="ignore"
)

for line in process.stdout:
    print(line, end="")
```

好处：

```text
1. 训练不会卡死界面
2. 训练崩溃不会拖死主程序
3. 方便停止训练进程
4. 方便保存日志
```

---

## 28. 建议生成的模型发布包

你的软件导出模型时，建议生成完整模型包，而不是只导出一个 ONNX 文件。

```text
defect_model_v1/
  model.onnx
  model.pt
  classes.json
  model_info.json
  preprocess.json
  postprocess.json
  runtime_config.json
  README.md

  examples/
    python/demo.py
    csharp/Demo.cs
    cpp/demo.cpp

  sdk/
    python/ai_defect_runtime.py
    csharp/AiDefectRuntime/
    cpp/ai_defect_runtime.h
```

---

## 29. 推荐模型包配置文件

### 29.1 model_info.json

```json
{
  "model_name": "defect_detect_model",
  "version": "1.0.0",
  "task_type": "detect",
  "input_size": 640,
  "format": "onnx",
  "framework": "Ultralytics YOLO",
  "created_by": "DefectVision Studio"
}
```

### 29.2 classes.json

```json
{
  "classes": [
    {
      "id": 0,
      "name": "scratch",
      "display_name": "划伤",
      "color": "#FF5C7A"
    },
    {
      "id": 1,
      "name": "dirty",
      "display_name": "脏污",
      "color": "#FFAA00"
    }
  ]
}
```

### 29.3 preprocess.json

```json
{
  "input_size": 640,
  "resize_mode": "letterbox",
  "keep_ratio": true,
  "color_format": "RGB",
  "normalize": true,
  "mean": [0, 0, 0],
  "std": [255, 255, 255]
}
```

### 29.4 postprocess.json

```json
{
  "conf_threshold": 0.25,
  "iou_threshold": 0.45,
  "max_detections": 300,
  "nms": true,
  "return_bbox": true,
  "return_polygon": true
}
```

---

## 30. 常见问题与解决方式

### 30.1 pip 安装速度慢

使用镜像源：

```bash
pip install -U ultralytics -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 30.2 torch.cuda.is_available() 是 False

可能原因：

```text
1. 安装了 CPU 版 PyTorch
2. NVIDIA 驱动太旧
3. PyTorch CUDA 版本和驱动不匹配
4. 当前电脑没有 NVIDIA 显卡
5. 使用了错误的 Python 环境
```

排查：

```bash
where python
where pip
python -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"
nvidia-smi
```

### 30.3 yolo 命令找不到

检查当前环境：

```bash
conda activate yolo
python -c "import ultralytics; print(ultralytics.__version__)"
```

也可以用 Python 模块方式运行：

```bash
python -m ultralytics yolo checks
```

如果仍然不行，重新安装：

```bash
pip uninstall ultralytics -y
pip install -U ultralytics
```

### 30.4 OpenCV 相关 DLL 报错

重新安装 OpenCV：

```bash
pip uninstall opencv-python opencv-python-headless -y
pip install opencv-python
```

如果是服务器无界面环境，可以使用：

```bash
pip install ultralytics-opencv-headless
```

### 30.5 训练显存不足

降低参数：

```text
batch 减小，例如 16 → 8 → 4 → 2
imgsz 减小，例如 1280 → 1024 → 640
换 yolo11n / yolo11s 小模型
关闭其他占用 GPU 的程序
```

命令示例：

```bash
yolo detect train data=dataset.yaml model=yolo11n.pt imgsz=640 epochs=100 batch=4 device=0
```

### 30.6 中文路径问题

建议训练数据路径尽量不要包含中文和空格。

推荐：

```text
D:/AIProjects/ScratchDetect/dataset
```

不推荐：

```text
D:/视觉项目/划伤检测 数据集/dataset
```

### 30.7 Windows 多进程卡住

如果在 Python 代码中直接训练，Windows 下要注意：

```python
if __name__ == "__main__":
    # train code
```

但你的 PyQt 软件更推荐使用 subprocess 启动 CLI 命令。

---

## 31. 推荐开发环境最终检查清单

安装完成后，依次检查：

```bash
conda activate yolo
python --version
pip --version
python -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"
python -c "import ultralytics; print(ultralytics.__version__)"
yolo checks
```

快速推理：

```bash
yolo detect predict model=yolo11n.pt source=https://ultralytics.com/images/bus.jpg imgsz=640 conf=0.25
```

快速导出 ONNX：

```bash
yolo export model=yolo11n.pt format=onnx imgsz=640
```

---

## 32. 官方参考文档

Ultralytics 安装文档：

```text
https://docs.ultralytics.com/quickstart
```

Ultralytics 配置文档：

```text
https://docs.ultralytics.com/usage/cfg
```

Ultralytics 模型导出文档：

```text
https://docs.ultralytics.com/modes/export
```

Ultralytics TensorRT 文档：

```text
https://docs.ultralytics.com/integrations/tensorrt
```

PyTorch 安装文档：

```text
https://pytorch.org/get-started/locally/
```

Ultralytics 许可证说明：

```text
https://www.ultralytics.com/license
```

---

## 33. 推荐结论

你的 AI 缺陷训练与推理软件建议采用以下安装策略：

```text
开发验证环境：
Conda + Python 3.10 + PyTorch GPU + Ultralytics + PyQt

训练环境：
优先 NVIDIA GPU，使用 PyTorch CUDA 版本

通用模型导出：
优先 ONNX

高速推理导出：
TensorRT 作为高级选项

二次开发接口：
Python / C# / C++ 全部围绕 ONNX Runtime 封装统一结果格式
```

第一版最重要的是保证：

```text
安装环境稳定
训练命令可复现
模型导出格式统一
推理前后处理规则固定
SDK 调用结果一致
```
