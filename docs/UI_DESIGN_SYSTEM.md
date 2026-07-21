# VisionDefect Studio UI Design System

## Dependencies

The UI stays on PyQt5 and uses two lightweight MIT-licensed packages:

- `PyQtDarkTheme-fork`: native Qt dark/light base styling and system appearance support.
- `QtAwesome`: Font Awesome icons for buttons, menus, and state indicators.

Install the application and UI dependencies with pip:

```powershell
cd "C:\Users\tsto\Documents\VisionDefect Studio"
python -m pip install -e .
python -m ai_defect_studio
```

For the configured YOLO Conda environment:

```powershell
conda activate yolo
python -m pip install -e .
python -m ai_defect_studio
```

To install only the new UI libraries:

```powershell
python -m pip install "PyQtDarkTheme-fork>=2.3.6,<3" "QtAwesome>=1.4,<2"
```

## Design Tokens

| Token | Value |
|---|---|
| Font family | Microsoft YaHei UI, Segoe UI, sans-serif |
| Body / auxiliary / panel / page | 13 / 12 / 15 / 20 px |
| Spacing scale | 4, 8, 12, 16, 24, 32 px |
| Radius | 4 px controls, 6 px panels, maximum 8 px |
| Control heights | 28, 32, 36 px; workflow nodes 40-44 px |
| State animation | 140 ms OutCubic |
| Drawer and fade animation | 180 ms OutCubic |
| Primary | `#3B82F6`; hover `#5794F7`; pressed `#2563D9` |
| Module active | `#20A7A0` |
| Success / warning / error | `#32A875` / `#D9972F` / `#D95561` |
| Dark surfaces | `#15181D`, `#1D2229`, `#252B34` |
| Light surfaces | `#F3F5F7`, `#FFFFFF`, `#F8FAFC` |
| Dark text / muted / border | `#EDF2F7` / `#A7B0BE` / `#343C47` |
| Light text / muted / border | `#17202B` / `#5E6978` / `#D6DCE5` |

The source of truth is `ai_defect_studio/ui/theme.py`. Do not add page-local hard-coded palettes when a semantic token already exists.

## Theme Behavior

The first launch follows the operating system. Users can select `跟随系统`, `深色`, or `浅色` from `设置(S) > 界面主题`. An explicit selection is persisted with:

- organization: `VisionDefect`
- application: `VisionDefectStudio`
- key: `ui/themeMode`

`ThemeManager` applies the theme to the complete `QApplication` and refreshes declared icons. New icon buttons should use `declare_icon()` from `ai_defect_studio/ui/icons.py` and include a tooltip when the symbol is not self-evident.

## Components And States

Shared components live in `ai_defect_studio/ui/widgets/design_components.py`:

- `set_button_variant`: `primary`, `danger`, and `ghost` command styles.
- `SectionHeader`: consistent section title and optional supporting text.
- `InlineBanner`: information, success, warning, and error feedback.
- `ContentStateView`: empty, loading, and error content states with an optional action.
- `ListPlaceholder`: empty state for list, tag, annotation, and error-sample views.
- `LoadingOverlay`: scoped blocking state for long-running operations.
- `Toast`: short non-blocking confirmation with a 140 ms fade.

Training and inference continue to run in `QProcess`; controls are disabled only within the current task panel, while the shared progress and log monitor remains visible from every model-assistant tab. Training metrics are drawn from Ultralytics `results.csv`, and inference overlays show the real class, confidence, box, and mask output.

The image query panel combines text search, current-module annotation status, and deterministic dataset split filters. The canvas toolbar and side rail share one active tool state; unsupported drawing tools are disabled according to the selected module type.

## Adaptive Layout

The minimum supported application size is `1024x700`.

| Window width | Image list | Right panel | Behavior |
|---|---:|---:|---|
| 1440 px and above | 220 px | 380 px | Full workbench |
| 1180-1439 px | 200 px | 340 px | Compact side panels |
| 1024-1179 px | hidden in module mode | 320 px | Canvas and task panel take priority |

In view mode the task panel is hidden and the image list remains available. The main workbench uses `QSplitter`, so users can resize visible areas. Long toolbars and workflow branches use horizontal scrolling instead of compressing controls or overlapping text.

## Verification

```powershell
$env:QT_QPA_PLATFORM="offscreen"
python -m pytest -q
python -m compileall -q ai_defect_studio
```

Visual checks cover dark and light themes at `1024x720`, `1366x768`, and `1920x1080`.
