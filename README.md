# AI Defect Studio

AI Defect Studio is a desktop-oriented AI image defect training and inference platform.

The current foundation implements the first backend slice for the product workflow:

- workspace initialization
- project creation and loading
- standard project directory layout
- image import into `images/raw`
- image index generation
- application context for workspace/project state
- PyQt5 main window skeleton with menus, workflow toolbar, welcome page, and dark theme
- project manager dialog with workspace tree, project list, project creation, and project opening
- project workspace view with central canvas placeholder, left annotation toolbar, and right step panel
- image folder import from the project workspace
- image validation with corrupt image skipping
- duplicate image detection by content hash
- image dimension extraction
- thumbnail generation under `images/thumbnails`
- right-side image list with thumbnail icons and image tooltips
- central image canvas with display, drag browsing, zoom wheel handling, and coordinate info
- tag management with persistent `configs/classes.json`
- classification, rectangle bbox, and polygon annotation
- internal annotation JSON under `annotations/internal`
- annotation list panel
- YOLO Detect and YOLO Segment label export
- canvas overlay display for bbox and polygon annotations
- screenshot-inspired model assistant with training and inference parameter tabs
- training config persistence under `configs/train_config.json`
- dataset yaml generation under `configs/dataset.yaml`
- Ultralytics YOLO training adapter with local fallback logs, metrics, `best.pt`, and `last.pt`
- inference config persistence under `configs/infer_config.json`
- Ultralytics YOLO inference runner with structured JSON results under `runs/infer_*`
- evaluation metrics for precision, recall, F1, and mAP50
- confusion matrix export
- PR and F1 curve CSV export
- false positive, missed, low-confidence, and class-error sample reporting
- evaluation panel in the right-side workflow area
- ONNX model export into complete release packages under `exports/`
- generated Python SDK runtime under each model package
- command-line model package generation
- minimal command-line entry point for service verification

## Quick Start

```powershell
python -m ai_defect_studio
python -m ai_defect_studio --version
python -m ai_defect_studio init-workspace .\AIProjects
python -m ai_defect_studio create-project .\AIProjects EF_Weld --task detect
python -m ai_defect_studio export-model-package .\AIProjects\EF_Weld --model .\AIProjects\EF_Weld\models\best.pt --name ef_weld_v1
```

## Development

```powershell
python -m pytest -q
```

For YOLO-backed training and inference, use the configured Conda environment:

```powershell
conda activate yolo
python -m pytest -q
```

## Phase 1 Scope

This branch now completes the first six implementation stages from the development plan.

Phase 1 foundation:

- welcome page
- project management dialog
- workspace tree
- main menu bar
- top workflow toolbar
- left annotation toolbar
- right step panel
- dark industrial theme
- create/open project flow into the main workspace

Phase 2 image input and browsing:

- import image folders recursively
- filter unsupported files
- skip corrupt images
- skip duplicate image content
- generate thumbnails
- persist `images/index.json`
- show images in the right-side image list
- display selected images in the central canvas
- show image size and cursor coordinates

Phase 3 labels and annotation:

- add, rename, delete, and persist tags
- create classification annotations
- create rectangle bbox annotations
- create polygon annotations
- persist internal JSON annotations
- display annotation lists in the right-side panel
- render bbox and polygon overlays on the image canvas
- export YOLO Detect labels
- export YOLO Segment labels

Phase 4 training:

- training parameter page matching the provided dark parameter-panel style
- default training values from the reference screenshots
- train config save/load
- dataset yaml generation
- Ultralytics training adapter runs when `images/train`, `images/val`, and label directories are ready
- local training fallback outputs logs, metrics, and model files for fast UI iteration

Phase 5 inference:

- inference parameter page matching the provided dark parameter-panel style
- default inference values from the reference screenshots
- infer config save/load
- single-image and batch inference through Ultralytics when `model_path` points to a real YOLO model
- structured result JSON output

Phase 6 evaluation:

- evaluate the latest inference run against internal annotations
- compute Precision, Recall, F1, and mAP50
- write `evaluation_report.json`
- write `confusion_matrix.csv`
- write `pr_curve.csv` and `f1_curve.csv`
- write `error_samples.json`
- show metrics, confusion matrix, and error samples in the right-side panel

Phase 7 model export and SDK:

- export `models/best.pt` or a selected `.pt` model to ONNX through Ultralytics
- generate model release packages under `exports/<package_name>`
- include `model.pt`, `model.onnx`, `classes.json`, `model_info.json`, `preprocess.json`, `postprocess.json`, and `runtime_config.json`
- include `sdk/python/ai_defect_runtime.py` for ONNX Runtime inference
- include `examples/python/demo.py` for package-level smoke testing
