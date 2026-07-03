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
- minimal command-line entry point for service verification

## Quick Start

```powershell
python -m ai_defect_studio
python -m ai_defect_studio --version
python -m ai_defect_studio init-workspace .\AIProjects
python -m ai_defect_studio create-project .\AIProjects EF_Weld --task detect
```

## Development

```powershell
python -m pytest -q
```

## Phase 1 Scope

This branch now completes the first three implementation stages from the development plan.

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

The next implementation slice should begin phase 4: YOLO training configuration,
dataset generation workflow, training process launch, and live training logs.
