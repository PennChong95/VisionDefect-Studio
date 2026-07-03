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

This branch now completes the first two implementation stages from the development plan.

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

The next implementation slice should begin phase 3: label management and basic
classification / rectangle / polygon annotation.
