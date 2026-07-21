# AI Defect Studio

AI Defect Studio is a desktop-oriented AI image defect training and inference platform.

The current foundation implements the first backend slice for the product workflow:

- workspace initialization
- project creation and loading
- standard project directory layout
- image import into `images/raw`
- image index generation
- application context for workspace/project state
- PyQt5 main window with menus, persistent system/dark/light themes, workflow toolbar, and welcome page
- project manager dialog with workspace tree, project list, project creation, and project opening
- adaptive project workspace with an editable canvas, workflow-aware toolbars, image filters, and task panels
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
- ROI-aware annotation overlays that retain original-image coordinates while displaying locally
- explicit annotation save state with Ctrl+S, Ctrl+Z, Ctrl+Shift+Z, and Q/W image navigation
- per-module training and testing shortcuts in the workflow strip
- module-scoped manual train/test image assignment with unassigned-image exclusion
- deterministic dataset split assistant with ratio, count, and class-balanced strategies
- image-list context actions for batch train/test assignment and manual correction
- model assistant with complete training/inference parameters, dataset preflight, live logs, progress, and real metric curves
- training config persistence under `configs/train_config.json`
- dataset yaml generation under `configs/dataset.yaml`
- Ultralytics YOLO training adapter with background-process logs, metrics, `best.pt`, and `last.pt`
- inference config persistence under `configs/infer_config.json`
- Ultralytics YOLO inference runner with structured JSON results under `runs/infer_*`
- test-set batch inference that never feeds test images into training or validation
- inference model history, single/batch modes, class filters, and editable-threshold controls
- prediction overlays for boxes, masks, class names, and confidence values
- evaluation metrics for precision, recall, F1, and AP-based mAP50
- Ultralytics native validation metrics and plot artifacts
- confusion matrix export
- PR and F1 curve CSV export
- false positive, missed, low-confidence, and class-error sample reporting
- evaluation panel in the right-side workflow area
- ONNX model export into complete release packages under `exports/`
- generated Python SDK runtime under each model package
- command-line model package generation
- minimal command-line entry point for service verification
- persistent multi-branch workflows with module-scoped ROI, labels, datasets, models, and results
- composed ROI inputs for sequential modules and shared-source parallel branches
- single-GPU serialized scheduling for training, inference, evaluation, and full-workflow runs
- per-image workflow aggregation where any module NG makes the final result NG
- artifact revision tracking that invalidates stale datasets, models, and inference results
- abandoned-run recovery and explicit interrupted/failed module states

## Quick Start

Install the desktop UI dependencies first:

```powershell
python -m pip install -e .
```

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

The complete UI dependency, theme, token, and component guide is in
[`docs/UI_DESIGN_SYSTEM.md`](docs/UI_DESIGN_SYSTEM.md).

## Phase 1 Scope

This branch now completes the architecture, core-function, UI, integration, and
test-closure stages from the development plan. The functional slices below describe
the shipped implementation in more detail.

Phase 1 foundation:

- welcome page
- project management dialog
- workspace tree
- main menu bar
- top workflow toolbar
- left annotation toolbar
- right step panel
- adaptive industrial interface with system, dark, and light themes
- explicit empty, validation, running, success, and failure states across user workflows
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
- explicit training-image selection; only selected training images are split into internal train/validation subsets
- module-scoped `configs/dataset_assignments.json`; unassigned and test images are excluded from training
- Ultralytics training adapter runs after module data validation and deterministic dataset preparation
- real training runs in a background process with progress, logs, stop handling, and explicit errors

Phase 5 inference:

- inference parameter page matching the provided dark parameter-panel style
- default inference values from the reference screenshots
- infer config save/load
- single-image and batch inference through Ultralytics when `model_path` points to a real YOLO model
- batch testing restricted to the current module's explicitly selected test set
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

Phase 8 workflow integration:

- persist branch order, module identity, enabled state, and local ROI in `configs/workflow.json`
- compose downstream module ROI values into original-image coordinates
- execute modules in branch order while preserving logical parallel branches
- serialize GPU ownership across worker processes with stale-lock recovery
- aggregate every module result per source image and preserve module details
- overlay complete-workflow predictions with module-specific colors in the desktop UI
- run Ultralytics native validation in a background worker and retain its metrics and plots
- jump from evaluation error samples back to the corresponding source image
- invalidate trained artifacts after source-image, ROI, tag, or annotation changes
- recover abandoned training, inference, and workflow runs as interrupted

Phase 9 test closure:

- keep the fast automated regression suite for daily development
- cover workflow persistence, module isolation, composed ROI transforms, deterministic data splits, and annotation editing
- cover PyQt mouse-driven rectangle and polygon annotation workflows
- verify real stop handling and abandoned-run recovery
- train and infer Detect, Segment, and Classify models for one real Ultralytics epoch on CUDA
- export every trained model to ONNX and compare PyTorch and ONNX Runtime predictions
- retain the machine-readable acceptance result in `reports/stage5_acceptance_latest.json`

See [`docs/STAGE5_ACCEPTANCE.md`](docs/STAGE5_ACCEPTANCE.md) for the repeatable
commands and [`reports/STAGE5_ACCEPTANCE_SUMMARY.md`](reports/STAGE5_ACCEPTANCE_SUMMARY.md)
for the latest verified run.
