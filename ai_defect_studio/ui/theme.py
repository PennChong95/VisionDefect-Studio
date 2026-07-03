DARK_QSS = """
QMainWindow {
    background-color: #2f2f38;
}

QWidget {
    color: #ffffff;
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
}

QMenuBar {
    background-color: #303039;
    color: #ffffff;
    border: 0;
    padding: 0 4px;
}

QMenuBar::item {
    padding: 6px 12px;
}

QMenuBar::item:selected,
QMenu::item:selected {
    background-color: #4b4a56;
}

QMenu {
    background-color: #25252c;
    color: #ffffff;
    border: 1px solid #44434d;
}

QToolBar {
    background-color: #25252c;
    border: 0;
    spacing: 6px;
    padding: 6px;
}

QPushButton {
    background-color: #6c5ce7;
    border: 1px solid #7467f0;
    border-radius: 4px;
    padding: 6px 14px;
    color: #ffffff;
}

QPushButton:hover {
    background-color: #7d6cff;
}

QPushButton:disabled {
    background-color: #555460;
    border-color: #555460;
    color: #b8b8c8;
}

QLineEdit,
QComboBox,
QListWidget,
QTreeWidget,
QTableWidget,
QSpinBox,
QDoubleSpinBox {
    background-color: #202027;
    border: 1px solid #3f3e49;
    border-radius: 4px;
    padding: 6px 10px;
    color: #ffffff;
}

QLineEdit:focus,
QComboBox:focus {
    border-color: #7770f5;
}

QComboBox::drop-down {
    border: 0;
    width: 28px;
}

QComboBox QAbstractItemView {
    background-color: #5b5a65;
    border: 1px solid #858493;
    color: #ffffff;
    selection-background-color: #74737d;
    outline: 0;
}

QDialog#ProjectManagerDialog,
QDialog#NewProjectDialog {
    background-color: #303039;
    border: 1px solid #1f1f25;
    border-radius: 6px;
}

QLabel#DialogTitle {
    font-size: 14px;
    font-weight: 600;
}

QPushButton#DialogCloseButton,
QPushButton#LinkButton {
    background-color: transparent;
    border: 0;
    color: #aaa8b8;
    padding: 0;
}

QPushButton#LinkButton {
    color: #9b8cff;
}

QPushButton#DialogConfirmButton,
QPushButton#DialogCancelButton {
    background-color: #646371;
    border-color: #646371;
}

QPushButton#CreateProjectButton {
    background-color: #7564ee;
    border-color: #7564ee;
    font-weight: 600;
}

QPushButton#OpenAllProjectsButton {
    background-color: #656471;
    border-color: #656471;
    padding: 4px 10px;
}

QFrame#ProjectManagerLeftPanel {
    background-color: #42424c;
    border: 0;
    border-radius: 6px;
}

QFrame#ProjectManagerRightPanel {
    background-color: transparent;
}

QLabel#ProjectManagerSection,
QLabel#WorkspaceTitle,
QLabel#ProjectListTitle {
    font-weight: 600;
}

QTreeWidget#WorkspaceTree {
    background-color: #42424c;
    border: 0;
    padding: 0;
}

QTreeWidget#WorkspaceTree::item {
    height: 30px;
    border-radius: 4px;
    padding: 2px 6px;
}

QTreeWidget#WorkspaceTree::item:selected {
    background-color: #6c6b78;
}

QListWidget#ProjectList {
    background-color: transparent;
    border: 1px dashed #474651;
    border-radius: 4px;
}

QListWidget#ProjectList::item {
    height: 34px;
    padding: 0 12px;
}

QListWidget#ProjectList::item:selected {
    background-color: #44434d;
}

QFrame#WelcomeHero {
    background-color: #20242d;
    border-image: none;
}

QLabel#WelcomeTitle {
    font-size: 38px;
    font-weight: 700;
    letter-spacing: 0;
}

QPushButton#ProjectManagerButton {
    background-color: #7564ee;
    border-color: #7564ee;
    font-weight: 600;
}

QPushButton#WelcomeLinkButton {
    background-color: transparent;
    border: 0;
    color: #9c8cff;
    padding: 8px 0;
}

QLabel#WelcomeAiBadge {
    min-width: 230px;
    min-height: 150px;
    color: #6575ff;
    font-size: 90px;
    font-weight: 800;
    background-color: rgba(86, 98, 140, 90);
    border: 2px solid #8e93a6;
    border-radius: 18px;
}

QFrame#WelcomeProjectArea {
    background-color: #303039;
}

QTabWidget#WelcomeProjectTabs::pane {
    border: 0;
    background-color: transparent;
}

QTabWidget#WelcomeProjectTabs QTabBar::tab {
    min-width: 160px;
    background-color: #202027;
    color: #ffffff;
    padding: 8px 28px;
    border-radius: 4px;
}

QTabWidget#WelcomeProjectTabs QTabBar::tab:selected {
    background-color: #7564ee;
}

QPushButton#WelcomeProjectCard {
    background-color: #202027;
    border: 0;
    border-radius: 4px;
    padding-top: 104px;
    color: #ffffff;
}

QPushButton#WelcomeProjectCard:hover {
    background-color: #3a3944;
}

QLabel#TitleLabel {
    font-size: 24px;
    font-weight: 600;
}

QFrame#Panel {
    background-color: #3a3a44;
    border: 1px solid #4a4a55;
    border-radius: 6px;
}

QFrame#ImageCanvasPlaceholder {
    background-color: #202027;
    border: 1px solid #4a4a55;
    border-radius: 6px;
}

QDockWidget {
    background-color: #3a3a44;
    titlebar-close-icon: none;
    titlebar-normal-icon: none;
}

QStatusBar {
    background-color: #25252c;
    color: #b8b8c8;
}

QLabel#AssistantTitle {
    background-color: #777684;
    border-radius: 4px;
    padding: 8px;
    font-weight: 600;
}

QLabel#AssistantSection {
    color: #ffffff;
    font-weight: 600;
    margin-top: 6px;
}

QTabWidget::pane {
    border: 0;
    background-color: #303039;
}

QTabBar::tab {
    background-color: #202027;
    color: #b8b8c8;
    padding: 8px 24px;
    border-radius: 4px;
}

QTabBar::tab:selected {
    background-color: #777684;
    color: #ffffff;
}

QCheckBox {
    spacing: 8px;
}

QFrame#ProjectWorkspaceTopBar {
    background-color: #303039;
    border-bottom: 1px solid #45444e;
}

QFrame#WorkspaceWorkbench,
QFrame#WorkspaceMainArea,
QFrame#WorkspaceCanvasArea,
QFrame#WorkspaceCanvasFrame,
QFrame#CanvasStack {
    background-color: #202027;
    border: 0;
}

QFrame#WorkspaceModeToolbar,
QFrame#WorkspaceStatusBar {
    background-color: #303039;
    border-top: 1px solid #474651;
    border-bottom: 1px solid #474651;
}

QFrame#WorkspaceToolRail,
QFrame#WorkspaceImageQueryPanel,
QFrame#WorkspaceRightPanel,
QFrame#WorkspaceRightContent {
    background-color: #303039;
    border-left: 1px solid #45444e;
}

QFrame#WorkspaceImageQueryPanel {
    border-right: 1px solid #45444e;
}

QLabel#ImageInfoCard {
    background-color: #4c4b55;
    border-radius: 4px;
    padding: 16px;
    color: #ffffff;
    line-height: 20px;
}

QLabel#ModuleWorkPageTitle {
    background-color: #4c4b55;
    border-radius: 4px;
    padding: 16px;
    color: #ffffff;
    font-weight: 600;
}

QFrame#ViewWorkPage,
QFrame#ModuleWorkPage {
    background-color: #202027;
    border: 0;
}

QPushButton#IconToolButton,
QPushButton#RailToolButton,
QPushButton#RightIconButton {
    background-color: transparent;
    border: 0;
    color: #f4f3ff;
    padding: 0;
}

QPushButton#RailToolButton:checked,
QPushButton#RailToolButton:hover,
QPushButton#IconToolButton:hover {
    background-color: #6d5ff0;
}

QPushButton#InputModeButton,
QPushButton#ViewModeButton,
QPushButton#ModuleAddButton,
QPushButton#ApplyModuleButton {
    background-color: #6f61ee;
    border-color: #7567f1;
}

QPushButton#ActiveModuleButton {
    background-color: #56b7aa;
    border-color: #56b7aa;
}

QPushButton#ModuleStepButton {
    background-color: #555461;
    border-color: #555461;
    padding: 0;
}

QFrame#FlowModuleStrip,
QFrame#FlowModuleItem {
    background-color: transparent;
    border: 0;
}

QFrame#FlowBranchRow {
    background-color: transparent;
    border: 0;
}

QFrame#FlowConnector {
    background-color: transparent;
    border: 0;
}

QFrame#FlowBranchConnector {
    background-color: transparent;
    border: 0;
}

QPushButton#FlowModuleButton {
    background-color: #56b7aa;
    border-color: #56b7aa;
    border-radius: 0;
    padding: 0 10px;
}

QPushButton#FlowModuleButton:checked {
    background-color: #6f61ee;
    border-color: #6f61ee;
}

QPushButton#FlowViewButton {
    background-color: #555461;
    border-color: #555461;
    border-radius: 0;
}

QPushButton#FlowViewButton:checked {
    background-color: #6f61ee;
    border-color: #6f61ee;
}

QPushButton#FlowAddButton,
QPushButton#FlowRemoveButton {
    background-color: #555461;
    border-color: #555461;
    border-radius: 0;
    padding: 0;
    font-size: 15px;
}

QPushButton#FlowAddButton:hover,
QPushButton#FlowRemoveButton:hover {
    background-color: #6f61ee;
}

QPushButton#StageTabButton {
    background-color: #202027;
    border: 0;
    border-radius: 4px 0 0 4px;
    padding: 8px 4px;
}

QPushButton#StageTabButton:checked {
    background-color: #6f61ee;
}

QPushButton#RightSegmentActive {
    background-color: #7a7987;
    border-color: #7a7987;
}

QPushButton#RightSegmentButton {
    background-color: #202027;
    border-color: #202027;
}

QDialog#AddModuleDialog {
    background-color: #303039;
}

QFrame#DialogTitleBar {
    background-color: #303039;
    border-bottom: 1px solid #45444e;
}

QLabel#ModuleSectionTitle,
QLabel#ModulePreviewTitle {
    font-size: 16px;
    font-weight: 600;
}

QPushButton#ModuleCard {
    border: 0;
    border-radius: 4px;
    font-size: 16px;
    font-weight: 600;
    text-align: left;
    padding-left: 18px;
}

QPushButton#ModuleCard[tone="teal"] { background-color: #55aaa1; }
QPushButton#ModuleCard[tone="purple"] { background-color: #7658c6; }
QPushButton#ModuleCard[tone="rose"] { background-color: #c15f6d; }
QPushButton#ModuleCard[tone="orange"] { background-color: #c77b5f; }
QPushButton#ModuleCard[tone="magenta"] { background-color: #bd49c4; }
QPushButton#ModuleCard[tone="green"] { background-color: #55a46f; }
QPushButton#ModuleCard[tone="indigo"] { background-color: #6a61d8; }
QPushButton#ModuleCard[tone="gold"] { background-color: #c5b36a; }

QFrame#ModulePreviewPanel {
    background-color: #50505b;
    border: 0;
    border-radius: 4px;
}

QLabel#ModulePreviewImage {
    background-color: #050508;
    color: #8f9cff;
    font-size: 54px;
    font-weight: 800;
    border-radius: 4px;
}

QLabel#EvaluationInvalidLabel {
    color: #ffffff;
    font-weight: 600;
}
"""
