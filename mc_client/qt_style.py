"""Qt Widgets stylesheet for the server workspace."""

STYLE = """
QMainWindow, QWidget#workspace, QDialog, QMenu { background: #0e1524; }
QWidget { color: #e5edf7; font: 13px "Segoe UI"; }
QWidget#header, QWidget#consoleHeader, QWidget#editorToolbar { background: #0e1524; }
QWidget#sidebar { background: #0c1320; border-right: 1px solid #202e42; }
QWidget#consoleHeader, QWidget#consoleForm, QWidget#editorToolbar { border-bottom: 1px solid #202e42; }
QWidget#statusBar, QPlainTextEdit#log, QWidget#consoleForm { background: #0b111d; }
QWidget#editorPanel, QTextEdit#editor {
    background: qlineargradient(x1:0, y1:0, x2:0.72, y2:1, stop:0 #142139,
        stop:0.48 #101a2d, stop:1 #141f33);
}
QLabel[muted="true"] { color: #a4b7cf; }
QLabel#title, QLabel#treeTitle, QLabel#consoleTitle { font-weight: 600; }
QLabel#conflict { color: #f3bc61; }
QWidget#conflictBar { background: #182437; }
QWidget#statusBar QLabel { font-size: 11px; }
QPlainTextEdit, QTextEdit { border: 0; selection-background-color: #294361; font: 14px "Consolas"; }
QDialog QPlainTextEdit { background: #101827; border: 1px solid #202e42; color: #e5edf7; }
QTableWidget#shortcutTable { background: #101827; border: 1px solid #202e42; gridline-color: #202e42; }
QTableWidget#shortcutTable QHeaderView::section {
    background: #182437; color: #e5edf7; border: 0;
    border-bottom: 1px solid #202e42; padding: 5px 8px; font-weight: 600;
}
QDialog QListWidget, QDialog QScrollArea, QDialog QScrollArea QWidget {
    background: #101827; border: 0;
}
QDialog QListWidget::item { padding: 5px 8px; }
QDialog QListWidget::item:selected { background: #28415c; }
QDialog QScrollArea QPushButton { background: #182437; border: 1px solid #202e42; }
QDialog QScrollArea QPushButton:hover { background: #233750; }
QPlainTextEdit#log { font: 12px "Consolas"; color: #a4b7cf; }
QTreeWidget { background: #0c1320; border: 0; outline: 0; color: #a4b7cf; }
QTreeWidget::item { height: 32px; border-radius: 5px; }
QTreeWidget::item:selected { background: #1b293c; color: #e5edf7; }
QLineEdit { background: #0b111d; border: 1px solid #202e42; border-radius: 4px; padding: 5px 8px; }
QWidget#assistantPanel {
    background: qlineargradient(x1:0, y1:0, x2:0.72, y2:1, stop:0 #17243a,
        stop:0.48 #101a2d, stop:1 #142036);
}
QWidget#assistantComposer { background: rgba(24, 36, 55, 189); border: 1px solid #202e42; border-radius: 9px; }
QPlainTextEdit#assistantTranscript, QPlainTextEdit#assistantInput {
    background: transparent; border: 0; color: #e5edf7; font: 13px "Segoe UI";
}
QToolButton#assistantActivityRow {
    background: transparent; border: 0; border-radius: 4px; padding: 3px 4px; color: #a4b7cf;
}
QToolButton#assistantActivityRow:hover { background: #182437; color: #e5edf7; }
QToolButton#assistantActivityRow:focus { border-bottom: 1px solid #6ccaff; color: #e5edf7; }
QTreeWidget#assistantActivityTree {
    background: rgba(24, 36, 55, 189); border: 0; border-radius: 8px; padding: 4px;
}
QPlainTextEdit#assistantTranscript { padding: 8px; }
QPlainTextEdit#assistantInput { padding: 2px 3px; }
QComboBox { background: #182437; border: 1px solid #202e42; border-radius: 5px; padding: 5px 8px; }
QComboBox QAbstractItemView { background: #182437; color: #e5edf7; selection-background-color: #294361; }
QLineEdit:focus { border-color: #4a7896; }
QTextEdit#commandLine { background: #0b111d; border: 1px solid #202e42;
    border-radius: 4px; padding: 6px 8px; }
QTextEdit#commandLine:focus { border-color: #4a7896; }
QPushButton, QToolButton { background: #182437; border: 1px solid #202e42; border-radius: 5px; padding: 5px 10px; }
QPushButton:hover, QToolButton:hover { background: #233750; }
QPushButton:disabled { color: #a4b7cf; }
QPushButton#send { background: #6ccaff; color: #081522; border: 0; font-weight: 600; }
QPushButton#send:hover { background: #97daff; }
QPushButton#send:disabled { background: #182437; color: #829ab7; }
QPushButton[flat="true"], QToolButton[flat="true"] { background: transparent; border: 0; color: #a4b7cf; }
QPushButton[flat="true"]:hover, QToolButton[flat="true"]:hover { background: #182437; }
QWidget#consoleHeader QPushButton { padding: 5px 5px; }
QTabBar::tab { background: #0d1423; color: #a4b7cf; border: 0; border-top: 2px solid #0d1423;
    border-bottom: 1px solid #202e42; min-width: 155px; padding: 10px 12px; }
QTabBar::tab:selected { background: #142139; color: #e5edf7; border-top-color: #55e5ca; }
QTabBar::base { border: 0; background: #202e42; }
QPushButton#closeTab { padding: 0 2px; min-width: 14px; }
QTabWidget::pane { border: 0; }
QMenu::item { padding: 6px 24px; }
QMenu::item:selected { background: #233750; }
QSplitter::handle { background: #202e42; }
QScrollBar:vertical {
    background: #0c1521;
    border: 0;
    margin: 0;
    width: 9px;
}
QScrollBar::handle:vertical {
    background: #386454;
    border-radius: 3px;
    margin: 1px 2px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: #508570; }
QScrollBar::handle:vertical:pressed { background: #619781; }
QScrollBar::handle:vertical:disabled { background: #253e38; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; border: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal {
    background: #0c1521;
    border: 0;
    margin: 0;
    height: 9px;
}
QScrollBar::handle:horizontal {
    background: #386454;
    border-radius: 3px;
    margin: 2px 1px;
    min-width: 28px;
}
QScrollBar::handle:horizontal:hover { background: #508570; }
QScrollBar::handle:horizontal:pressed { background: #619781; }
QScrollBar::handle:horizontal:disabled { background: #253e38; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; border: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QAbstractScrollArea::corner { background: #0c1521; }
"""
